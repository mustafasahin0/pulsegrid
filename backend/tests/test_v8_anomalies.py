"""V8.1 tests: anomaly detection & latency baseline alerts.

Covers:
- Rule CRUD: create 201 (defaults: metric latency_ms, threshold 3.0,
  window 24h, is_active true), list ordering, get, patch (threshold /
  window / is_active) + explicit-null 422, delete 204 + 404s, audit
  trail (anomaly_rule.create/update/delete), foreign-monitor 404
- Validation: bad metric / threshold / window 422; RBAC: member 403 on
  mutations but 200 on reads, anonymous 401
- Org isolation: fresh org sees [], cross-org 404s on every endpoint
- Evaluation: anomaly raised when abs(z) >= threshold (event persisted
  with baseline stats, status open), below-threshold evaluation stays
  silent, insufficient samples (<2) and zero-variance baselines never
  raise, baseline window excludes stale samples, observed value
  fallback (last_latency_ms → newest check), rule_id targeting,
  inactive rules skipped, audit trail (anomaly.evaluate)
- Events: listing with status / monitor_id filters, ack flips status to
  acknowledged (idempotent), cross-org ack 404, bad status filter 422
"""
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import (
    AnomalyEvent,
    AnomalyRule,
    AuditLog,
    CheckResult,
    Monitor,
    Organization,
)


# --- Helpers ---------------------------------------------------------------------
async def _create_monitor(auth_client, name: str = "Website"):
    resp = await auth_client.post(
        "/api/v1/monitors",
        json={"name": name, "url": "https://example.com", "monitor_type": "http"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_rule(
    auth_client,
    monitor_id: int,
    *,
    metric: str = "latency_ms",
    z_score_threshold: float = 3.0,
    baseline_window_hours: int = 24,
):
    resp = await auth_client.post(
        "/api/v1/anomalies/rules",
        json={
            "monitor_id": monitor_id,
            "metric": metric,
            "z_score_threshold": z_score_threshold,
            "baseline_window_hours": baseline_window_hours,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _register_extra_client(email: str, org_name: str) -> AsyncClient:
    """A second authenticated client (different user/org) for isolation tests."""
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    resp = await ac.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "supersecret1",
            "full_name": "Other Owner",
            "org_name": org_name,
        },
    )
    assert resp.status_code == 201, resp.text
    ac.headers["Authorization"] = f"Bearer {resp.json()['access_token']}"
    return ac


async def _make_member(auth_client, email: str, name: str) -> AsyncClient:
    """Invite + accept as a plain member; returns the client."""
    resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": "member"}
    )
    assert resp.status_code == 201, resp.text
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    accept = await ac.post(
        "/api/v1/auth/accept-invite",
        json={"token": resp.json()["token"], "password": "teammatepass1", "name": name},
    )
    assert accept.status_code == 200, accept.text
    ac.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    return ac


async def _seed_latency_checks(
    monitor_id: int, latencies: list[float], *, age_hours: float = 1.0
) -> None:
    """Insert check results with the given latencies inside the baseline
    window (``age_hours`` old; newest first in the list)."""
    from datetime import UTC, datetime, timedelta

    now = datetime.now(UTC).replace(tzinfo=None)
    rows = [
        CheckResult(
            monitor_id=monitor_id,
            status="up",
            latency_ms=int(value),
            status_code=200,
            checked_at=now - timedelta(hours=age_hours, minutes=i),
        )
        for i, value in enumerate(latencies)
    ]
    async with AsyncSessionLocal() as db:
        db.add_all(rows)
        await db.commit()


async def _set_monitor_latency(monitor_id: int, latency_ms: int) -> None:
    async with AsyncSessionLocal() as db:
        monitor = await db.get(Monitor, monitor_id)
        assert monitor is not None
        monitor.last_latency_ms = latency_ms
        await db.commit()


async def _audit_actions(resource_type: str) -> list[str]:
    """Audit actions for the test org only (extra-org rows are ignored)."""
    async with AsyncSessionLocal() as db:
        org_id = await db.scalar(
            select(Organization.id).where(Organization.name == "Test Org")
        )
        rows = (
            await db.scalars(
                select(AuditLog.action)
                .where(
                    AuditLog.resource_type == resource_type,
                    AuditLog.org_id == org_id,
                )
                .order_by(AuditLog.id)
            )
        ).all()
    return list(rows)


# --- CRUD + audit ------------------------------------------------------------------
async def test_rule_crud_and_audit(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    other = await _create_monitor(auth_client, "Web")

    created = await _create_rule(
        auth_client, monitor["id"], z_score_threshold=2.5, baseline_window_hours=12
    )
    assert created["id"] > 0
    assert created["org_id"] > 0
    assert created["monitor_id"] == monitor["id"]
    assert created["metric"] == "latency_ms"
    assert created["z_score_threshold"] == 2.5
    assert created["baseline_window_hours"] == 12
    assert created["is_active"] is True
    assert created["created_at"] is not None

    # Defaults when omitted.
    defaulted = await auth_client.post(
        "/api/v1/anomalies/rules", json={"monitor_id": other["id"]}
    )
    assert defaulted.status_code == 201, defaulted.text
    body = defaulted.json()
    assert body["metric"] == "latency_ms"
    assert body["z_score_threshold"] == 3.0
    assert body["baseline_window_hours"] == 24
    assert body["is_active"] is True

    listing = await auth_client.get("/api/v1/anomalies/rules")
    assert listing.status_code == 200, listing.text
    assert [r["id"] for r in listing.json()] == [created["id"], body["id"]]

    single = await auth_client.get(f"/api/v1/anomalies/rules/{created['id']}")
    assert single.status_code == 200, single.text
    assert single.json()["monitor_id"] == monitor["id"]

    # Patch: threshold, window and active flag.
    patched = await auth_client.patch(
        f"/api/v1/anomalies/rules/{created['id']}",
        json={"z_score_threshold": 4.0, "baseline_window_hours": 48, "is_active": False},
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["z_score_threshold"] == 4.0
    assert body["baseline_window_hours"] == 48
    assert body["is_active"] is False

    # Explicit null on any field is a 422 (all columns are NOT NULL).
    null_resp = await auth_client.patch(
        f"/api/v1/anomalies/rules/{created['id']}", json={"is_active": None}
    )
    assert null_resp.status_code == 422, null_resp.text

    # Delete: 204 then 404.
    deleted = await auth_client.delete(f"/api/v1/anomalies/rules/{body['id']}")
    assert deleted.status_code == 204, deleted.text
    gone = await auth_client.get(f"/api/v1/anomalies/rules/{body['id']}")
    assert gone.status_code == 404

    actions = await _audit_actions("anomaly_rule")
    assert "anomaly_rule.create" in actions
    assert actions.count("anomaly_rule.create") == 2
    assert "anomaly_rule.update" in actions
    assert "anomaly_rule.delete" in actions


async def test_rule_validation_and_rbac(auth_client):
    monitor = await _create_monitor(auth_client, "API")

    # Invalid metric / threshold / window / empty monitor id.
    for payload in (
        {"monitor_id": monitor["id"], "metric": "cpu"},
        {"monitor_id": monitor["id"], "z_score_threshold": 0},
        {"monitor_id": monitor["id"], "baseline_window_hours": 0},
        {"monitor_id": monitor["id"], "baseline_window_hours": 24 * 31},
    ):
        resp = await auth_client.post("/api/v1/anomalies/rules", json=payload)
        assert resp.status_code == 422, (payload, resp.text)

    # A monitor from another org (or nonexistent) is a 404, not a rule.
    other = await _register_extra_client("other81@test.io", "Other Org V81")
    foreign = await _create_monitor(other, "Foreign")
    resp = await auth_client.post(
        "/api/v1/anomalies/rules", json={"monitor_id": foreign["id"]}
    )
    assert resp.status_code == 404, resp.text
    resp = await auth_client.post(
        "/api/v1/anomalies/rules", json={"monitor_id": 999999}
    )
    assert resp.status_code == 404, resp.text

    rule = await _create_rule(auth_client, monitor["id"])
    member = await _make_member(auth_client, "member81@test.io", "Member")

    # Members may read but not mutate (create / patch / delete / evaluate / ack).
    assert (await member.get("/api/v1/anomalies/rules")).status_code == 200
    assert (
        await member.get(f"/api/v1/anomalies/rules/{rule['id']}")
    ).status_code == 200
    assert (await member.get("/api/v1/anomalies/events")).status_code == 200
    assert (
        await member.post(
            "/api/v1/anomalies/rules", json={"monitor_id": monitor["id"]}
        )
    ).status_code == 403
    assert (
        await member.patch(f"/api/v1/anomalies/rules/{rule['id']}", json={"is_active": False})
    ).status_code == 403
    assert (
        await member.delete(f"/api/v1/anomalies/rules/{rule['id']}")
    ).status_code == 403
    assert (
        await member.post(f"/api/v1/anomalies/evaluate/{monitor['id']}", json={})
    ).status_code == 403

    # Anonymous: 401 across the board.
    anon = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    assert (await anon.get("/api/v1/anomalies/rules")).status_code == 401
    assert (await anon.get("/api/v1/anomalies/events")).status_code == 401
    assert (
        await anon.post(f"/api/v1/anomalies/evaluate/{monitor['id']}", json={})
    ).status_code == 401


async def test_org_isolation(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    rule = await _create_rule(auth_client, monitor["id"])
    other = await _register_extra_client("other81b@test.io", "Other Org V81b")

    empty = await other.get("/api/v1/anomalies/rules")
    assert empty.status_code == 200
    assert empty.json() == []
    empty_events = await other.get("/api/v1/anomalies/events")
    assert empty_events.status_code == 200
    assert empty_events.json()["items"] == []

    foreign_id = rule["id"]
    assert (
        await other.get(f"/api/v1/anomalies/rules/{foreign_id}")
    ).status_code == 404
    assert (
        await other.patch(f"/api/v1/anomalies/rules/{foreign_id}", json={"is_active": False})
    ).status_code == 404
    assert (
        await other.delete(f"/api/v1/anomalies/rules/{foreign_id}")
    ).status_code == 404
    # The owning org's monitor is invisible to the other org.
    assert (
        await other.post(
            f"/api/v1/anomalies/evaluate/{monitor['id']}",
            json={"observed_value": 500},
        )
    ).status_code == 404

    # The owning org's rule is untouched.
    intact = await auth_client.get(f"/api/v1/anomalies/rules/{foreign_id}")
    assert intact.status_code == 200


# --- Evaluation -------------------------------------------------------------------
async def test_evaluate_triggers_anomaly(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    # Baseline: mean 100, population stddev ~6.32.
    await _seed_latency_checks(monitor["id"], [90, 100, 110, 100, 100])
    rule = await _create_rule(auth_client, monitor["id"], z_score_threshold=3.0)

    resp = await auth_client.post(
        f"/api/v1/anomalies/evaluate/{monitor['id']}",
        json={"observed_value": 200},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["monitor_id"] == monitor["id"]
    assert len(body["results"]) == 1
    result = body["results"][0]
    assert result["rule_id"] == rule["id"]
    assert result["metric"] == "latency_ms"
    assert result["observed_value"] == 200
    assert result["sample_count"] == 5
    assert result["baseline_mean"] == 100.0
    assert abs(result["baseline_stddev"] - 6.3246) < 0.001
    # z = (200 - 100) / 6.3246 ≈ 15.81 >= 3 → anomaly.
    assert result["z_score"] > 15
    assert result["is_anomaly"] is True
    assert result["event"] is not None
    assert result["event"]["status"] == "open"
    assert len(body["events"]) == 1
    assert body["events"][0]["id"] == result["event"]["id"]

    # The event is listed and persisted with the baseline statistics.
    events = await auth_client.get("/api/v1/anomalies/events")
    assert events.status_code == 200, events.text
    listed = events.json()["items"]
    assert len(listed) == 1
    assert listed[0]["id"] == body["events"][0]["id"]
    assert listed[0]["rule_id"] == rule["id"]
    assert listed[0]["monitor_id"] == monitor["id"]
    assert listed[0]["observed_value"] == 200
    assert listed[0]["status"] == "open"
    assert listed[0]["detected_at"] is not None

    async with AsyncSessionLocal() as db:
        stored = await db.get(AnomalyEvent, body["events"][0]["id"])
        assert isinstance(stored, AnomalyEvent)
        assert stored.org_id == listed[0]["org_id"]

    actions = await _audit_actions("anomaly_rule")
    assert "anomaly.evaluate" in actions


async def test_evaluate_below_threshold(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    await _seed_latency_checks(monitor["id"], [90, 100, 110, 100, 100])
    rule = await _create_rule(auth_client, monitor["id"], z_score_threshold=3.0)

    resp = await auth_client.post(
        f"/api/v1/anomalies/evaluate/{monitor['id']}",
        json={"observed_value": 105},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body["results"]) == 1
    result = body["results"][0]
    assert result["rule_id"] == rule["id"]
    # z = (105 - 100) / 6.3246 ≈ 0.79 < 3 → no anomaly, no event.
    assert 0 < result["z_score"] < 1
    assert result["is_anomaly"] is False
    assert result["event"] is None
    assert body["events"] == []

    events = await auth_client.get("/api/v1/anomalies/events")
    assert events.status_code == 200
    assert events.json()["items"] == []


async def test_evaluate_insufficient_and_flat_baseline(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    await _create_rule(auth_client, monitor["id"])

    # No samples at all: baseline statistics stay None, nothing raised.
    resp = await auth_client.post(
        f"/api/v1/anomalies/evaluate/{monitor['id']}",
        json={"observed_value": 500},
    )
    assert resp.status_code == 200, resp.text
    result = resp.json()["results"][0]
    assert result["sample_count"] == 0
    assert result["baseline_mean"] is None
    assert result["baseline_stddev"] is None
    assert result["z_score"] is None
    assert result["is_anomaly"] is False
    assert resp.json()["events"] == []

    # A single sample is not enough either.
    await _seed_latency_checks(monitor["id"], [100])
    resp = await auth_client.post(
        f"/api/v1/anomalies/evaluate/{monitor['id']}",
        json={"observed_value": 900},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["results"][0]["sample_count"] == 1
    assert resp.json()["events"] == []

    # Zero-variance baseline: z collapses to 0.0, never an anomaly.
    await _seed_latency_checks(monitor["id"], [100, 100, 100, 100])
    resp = await auth_client.post(
        f"/api/v1/anomalies/evaluate/{monitor['id']}",
        json={"observed_value": 900},
    )
    assert resp.status_code == 200, resp.text
    result = resp.json()["results"][0]
    assert result["sample_count"] == 5
    assert result["baseline_stddev"] == 0.0
    assert result["z_score"] == 0.0
    assert result["is_anomaly"] is False
    assert resp.json()["events"] == []


async def test_evaluate_respects_baseline_window(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    # Two fresh samples (mean 101, stddev 1) plus a stale spike 48h ago.
    await _seed_latency_checks(monitor["id"], [100, 102], age_hours=1.0)
    await _seed_latency_checks(monitor["id"], [5000], age_hours=48.0)
    await _create_rule(
        auth_client, monitor["id"], z_score_threshold=3.0, baseline_window_hours=24
    )

    resp = await auth_client.post(
        f"/api/v1/anomalies/evaluate/{monitor['id']}",
        json={"observed_value": 105},
    )
    assert resp.status_code == 200, resp.text
    result = resp.json()["results"][0]
    # The 48h-old spike is outside the 24h window: baseline is [100, 102].
    assert result["sample_count"] == 2
    assert result["baseline_mean"] == 101.0
    assert result["baseline_stddev"] == 1.0
    # z = (105 - 101) / 1 = 4 >= 3 → anomaly (would be ~-0.6 if the
    # stale spike were included in the baseline).
    assert result["z_score"] == 4.0
    assert result["is_anomaly"] is True
    assert len(resp.json()["events"]) == 1


async def test_evaluate_observed_value_fallbacks(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    # Oldest check 100ms, newest 400ms (seeded newest-first).
    await _seed_latency_checks(monitor["id"], [400, 100, 100, 100])
    await _create_rule(auth_client, monitor["id"], z_score_threshold=3.0)

    # No observed_value, no last_latency_ms → newest check latency (400).
    resp = await auth_client.post(
        f"/api/v1/anomalies/evaluate/{monitor['id']}", json={}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["results"][0]["observed_value"] == 400

    # An explicit observed_value wins over both sources.
    resp = await auth_client.post(
        f"/api/v1/anomalies/evaluate/{monitor['id']}",
        json={"observed_value": 200},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["results"][0]["observed_value"] == 200

    # last_latency_ms is used when no explicit value is given.
    await _set_monitor_latency(monitor["id"], 101)
    resp = await auth_client.post(
        f"/api/v1/anomalies/evaluate/{monitor['id']}", json={}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["results"][0]["observed_value"] == 101

    # A rule but nothing observable (no checks, no last_latency_ms) →
    # 400 asking for an explicit value.
    fresh = await _create_monitor(auth_client, "Fresh")
    await _create_rule(auth_client, fresh["id"])
    resp = await auth_client.post(
        f"/api/v1/anomalies/evaluate/{fresh['id']}", json={}
    )
    assert resp.status_code == 400, resp.text

    # A monitor without rules is a no-op, even without an observed value.
    empty = await _create_monitor(auth_client, "No rules")
    resp = await auth_client.post(
        f"/api/v1/anomalies/evaluate/{empty['id']}", json={}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"monitor_id": empty["id"], "results": [], "events": []}


async def test_evaluate_rule_targeting_and_inactive(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    await _seed_latency_checks(monitor["id"], [90, 100, 110, 100, 100])
    loose = await _create_rule(auth_client, monitor["id"], z_score_threshold=20.0)
    strict = await _create_rule(auth_client, monitor["id"], z_score_threshold=3.0)

    # Default: all active rules for the monitor, ordered by id.
    resp = await auth_client.post(
        f"/api/v1/anomalies/evaluate/{monitor['id']}",
        json={"observed_value": 200},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert [r["rule_id"] for r in body["results"]] == [loose["id"], strict["id"]]
    # Only the strict rule (z ≈ 15.8 >= 3) raises; the loose one (20) does not.
    assert [r["is_anomaly"] for r in body["results"]] == [False, True]
    assert len(body["events"]) == 1
    assert body["events"][0]["rule_id"] == strict["id"]

    # Explicit rule_id evaluates only that rule.
    resp = await auth_client.post(
        f"/api/v1/anomalies/evaluate/{monitor['id']}",
        json={"observed_value": 200, "rule_id": loose["id"]},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert [r["rule_id"] for r in body["results"]] == [loose["id"]]
    assert body["events"] == []

    # Unknown or wrong-monitor rule_id is a 404.
    web = await _create_monitor(auth_client, "Web")
    web_rule = await _create_rule(auth_client, web["id"])
    for bad_id in (999999, web_rule["id"]):
        resp = await auth_client.post(
            f"/api/v1/anomalies/evaluate/{monitor['id']}",
            json={"rule_id": bad_id},
        )
        assert resp.status_code == 404, (bad_id, resp.text)

    # Inactive rules are skipped by default evaluations (but still run
    # when targeted explicitly).
    patched = await auth_client.patch(
        f"/api/v1/anomalies/rules/{strict['id']}", json={"is_active": False}
    )
    assert patched.status_code == 200
    resp = await auth_client.post(
        f"/api/v1/anomalies/evaluate/{monitor['id']}",
        json={"observed_value": 200},
    )
    assert resp.status_code == 200
    assert [r["rule_id"] for r in resp.json()["results"]] == [loose["id"]]

    resp = await auth_client.post(
        f"/api/v1/anomalies/evaluate/{monitor['id']}",
        json={"observed_value": 200, "rule_id": strict["id"]},
    )
    assert resp.status_code == 200
    assert [r["rule_id"] for r in resp.json()["results"]] == [strict["id"]]


# --- Events listing + ack ----------------------------------------------------------
async def test_events_filters_and_ack(auth_client):
    api_monitor = await _create_monitor(auth_client, "API")
    web_monitor = await _create_monitor(auth_client, "Web")
    await _seed_latency_checks(api_monitor["id"], [90, 100, 110, 100, 100])
    await _seed_latency_checks(web_monitor["id"], [50, 52, 48, 50, 50])

    api_rule = await _create_rule(auth_client, api_monitor["id"])
    web_rule = await _create_rule(auth_client, web_monitor["id"])

    # One anomaly on each monitor.
    resp = await auth_client.post(
        f"/api/v1/anomalies/evaluate/{api_monitor['id']}",
        json={"observed_value": 200},
    )
    assert resp.status_code == 200, resp.text
    api_event_id = resp.json()["events"][0]["id"]
    resp = await auth_client.post(
        f"/api/v1/anomalies/evaluate/{web_monitor['id']}",
        json={"observed_value": 500},
    )
    assert resp.status_code == 200, resp.text
    web_event_id = resp.json()["events"][0]["id"]

    # Unfiltered listing: newest first.
    listing = await auth_client.get("/api/v1/anomalies/events")
    assert listing.status_code == 200, listing.text
    ids = [e["id"] for e in listing.json()["items"]]
    assert ids == [web_event_id, api_event_id]

    # status filter.
    open_only = await auth_client.get("/api/v1/anomalies/events?status=open")
    assert open_only.status_code == 200
    assert len(open_only.json()["items"]) == 2
    acked_only = await auth_client.get("/api/v1/anomalies/events?status=acknowledged")
    assert acked_only.status_code == 200
    assert acked_only.json()["items"] == []

    # monitor_id filter.
    api_only = await auth_client.get(
        f"/api/v1/anomalies/events?monitor_id={api_monitor['id']}"
    )
    assert api_only.status_code == 200
    assert [e["id"] for e in api_only.json()["items"]] == [api_event_id]
    assert api_only.json()["items"][0]["rule_id"] == api_rule["id"]

    # Bad status filter is a 422.
    bad = await auth_client.get("/api/v1/anomalies/events?status=resolved")
    assert bad.status_code == 422, bad.text

    # Ack flips the status; a second ack is idempotent.
    acked = await auth_client.post(f"/api/v1/anomalies/events/{api_event_id}/ack")
    assert acked.status_code == 200, acked.text
    assert acked.json()["status"] == "acknowledged"
    again = await auth_client.post(f"/api/v1/anomalies/events/{api_event_id}/ack")
    assert again.status_code == 200
    assert again.json()["status"] == "acknowledged"

    # Filters now reflect the ack.
    open_only = await auth_client.get("/api/v1/anomalies/events?status=open")
    assert [e["id"] for e in open_only.json()["items"]] == [web_event_id]
    acked_only = await auth_client.get(
        "/api/v1/anomalies/events?status=acknowledged"
    )
    assert [e["id"] for e in acked_only.json()["items"]] == [api_event_id]

    # Unknown event is a 404; the other org cannot ack ours.
    missing = await auth_client.post("/api/v1/anomalies/events/999999/ack")
    assert missing.status_code == 404
    other = await _register_extra_client("other81c@test.io", "Other Org V81c")
    foreign_ack = await other.post(f"/api/v1/anomalies/events/{web_event_id}/ack")
    assert foreign_ack.status_code == 404

    # The event is still open for its owner and the rule row is intact.
    intact = await auth_client.get("/api/v1/anomalies/events?status=open")
    assert [e["id"] for e in intact.json()["items"]] == [web_event_id]
    async with AsyncSessionLocal() as db:
        assert await db.get(AnomalyRule, web_rule["id"]) is not None

    actions = await _audit_actions("anomaly_event")
    assert actions.count("anomaly_event.ack") == 1
