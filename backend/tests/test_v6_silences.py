"""V6.1 tests: alert silences & notification suppression.

Covers:
- CRUD round trips (create / list / patch / expire / delete), validation
  422s (bad window, bad severity), monitor-ownership 404s, org isolation
- GET /active: window + is_active filtering
- worker.is_alert_silenced matching: org-wide vs monitor-scoped,
  severity-scoped, inactive, out-of-window, other-org, first-match-wins
- end-to-end dispatch suppression: silenced incident.opened /
  incident.resolved events bump suppressed_count and never reach the
  Slack channel; mismatched silences don't suppress; expiring a silence
  resumes delivery
- audit trail (silence.create / silence.update / silence.expire /
  silence.delete)

Seed convention: windows straddle ``datetime.now(UTC)`` at module import
(SQLite returns naive UTC on read — the router/helper treat naive as UTC).
"""
from datetime import UTC, datetime, timedelta

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app import worker
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import AuditLog, Membership, User
from app.worker import is_alert_silenced

NOW = datetime.now(UTC)


# --- Helpers ---------------------------------------------------------------------
def _window(start_h: float = -1, end_h: float = 1) -> dict[str, str]:
    return {
        "starts_at": (NOW + timedelta(hours=start_h)).isoformat(),
        "ends_at": (NOW + timedelta(hours=end_h)).isoformat(),
    }


async def _create_silence(auth_client, **overrides):
    payload = {"name": "Deploy freeze", **_window()}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/silences", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_monitor(auth_client, name: str = "Silenced DB"):
    resp = await auth_client.post(
        "/api/v1/monitors",
        json={"name": name, "url": "https://example.com", "monitor_type": "http"},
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


async def _owner_org_id() -> int:
    """The fixture owner's org id (owner@test.io registers on first use)."""
    async with AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == "owner@test.io"))
        member = await db.scalar(
            select(Membership).where(Membership.user_id == user.id)
        )
        return member.org_id


async def _silenced(
    org_id: int, monitor_id: int | None, severity: str | None
) -> bool:
    async with AsyncSessionLocal() as db:
        return (
            await is_alert_silenced(db, org_id, monitor_id, severity)
        ) is not None


# --- CRUD ---------------------------------------------------------------------------
async def test_crud_round_trip(auth_client):
    created = await _create_silence(
        auth_client, match_severity="critical", reason="Database migration"
    )
    assert created["is_active"] is True
    assert created["suppressed_count"] == 0
    assert created["monitor_id"] is None
    assert created["match_severity"] == "critical"
    assert created["reason"] == "Database migration"
    assert created["created_by_id"] is not None

    listed = (await auth_client.get("/api/v1/silences")).json()
    assert [row["id"] for row in listed] == [created["id"]]

    patched = await auth_client.patch(
        f"/api/v1/silences/{created['id']}",
        json={"name": "Renamed", "reason": None, "is_active": True},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["name"] == "Renamed"
    assert patched.json()["reason"] is None

    expired = await auth_client.post(
        f"/api/v1/silences/{created['id']}/expire"
    )
    assert expired.status_code == 200, expired.text
    assert expired.json()["is_active"] is False

    deleted = await auth_client.delete(f"/api/v1/silences/{created['id']}")
    assert deleted.status_code == 204
    assert (await auth_client.get("/api/v1/silences")).json() == []


async def test_create_validation_422(auth_client):
    # ends_at must be after starts_at.
    bad = await auth_client.post(
        "/api/v1/silences",
        json={
            "name": "Inverted",
            "starts_at": (NOW + timedelta(hours=1)).isoformat(),
            "ends_at": NOW.isoformat(),
        },
    )
    assert bad.status_code == 422

    # match_severity is a closed literal.
    sev = await auth_client.post(
        "/api/v1/silences",
        json={"name": "Bad sev", "match_severity": "bogus", **_window()},
    )
    assert sev.status_code == 422

    # Empty name rejected.
    name = await auth_client.post(
        "/api/v1/silences", json={"name": "", **_window()}
    )
    assert name.status_code == 422


async def test_monitor_scope_404(auth_client):
    # Unknown monitor.
    missing = await auth_client.post(
        "/api/v1/silences", json={"name": "Ghost", "monitor_id": 9999, **_window()}
    )
    assert missing.status_code == 404

    # Another org's monitor.
    other = await _register_extra_client("ghost@test.io", "Ghost Org")
    other_monitor = await _create_monitor(other, name="Ghost DB")
    scoped = await auth_client.post(
        "/api/v1/silences",
        json={
            "name": "Cross-org",
            "monitor_id": other_monitor["id"],
            **_window(),
        },
    )
    assert scoped.status_code == 404

    # Patching onto another org's monitor is rejected too.
    ok = await _create_silence(auth_client)
    repatch = await auth_client.patch(
        f"/api/v1/silences/{ok['id']}",
        json={"monitor_id": other_monitor["id"]},
    )
    assert repatch.status_code == 404


async def test_patch_window_validation(auth_client):
    created = await _create_silence(auth_client)  # NOW-1h .. NOW+1h
    # Shrinking the window so ends_at lands before the existing starts_at.
    bad = await auth_client.patch(
        f"/api/v1/silences/{created['id']}",
        json={"ends_at": (NOW - timedelta(hours=2)).isoformat()},
    )
    assert bad.status_code == 422

    # The rejected patch left the row untouched (session rolled back).
    after = await auth_client.get("/api/v1/silences")
    row = after.json()[0]
    assert row["ends_at"] == created["ends_at"]

    # Explicit null on a required bound is a no-op, not a wipe.
    noop = await auth_client.patch(
        f"/api/v1/silences/{created['id']}", json={"starts_at": None}
    )
    assert noop.status_code == 200
    assert noop.json()["starts_at"] == created["starts_at"]


async def test_active_endpoint_filters(auth_client):
    covering = await _create_silence(auth_client, name="Covering")
    future = await _create_silence(
        auth_client, name="Future", **_window(start_h=2, end_h=4)
    )
    past = await _create_silence(
        auth_client, name="Past", **_window(start_h=-4, end_h=-2)
    )
    disabled = await _create_silence(auth_client, name="Disabled")
    expired = await auth_client.post(f"/api/v1/silences/{disabled['id']}/expire")
    assert expired.status_code == 200

    active = (await auth_client.get("/api/v1/silences/active")).json()
    assert [row["id"] for row in active] == [covering["id"]]
    # All four still exist (the full list is unfiltered).
    assert len((await auth_client.get("/api/v1/silences")).json()) == 4
    assert {future["name"], past["name"]} <= {
        row["name"] for row in (await auth_client.get("/api/v1/silences")).json()
    }


async def test_org_isolation(auth_client):
    mine = await _create_silence(auth_client)
    other = await _register_extra_client("other@test.io", "Other Org")
    assert (await other.get("/api/v1/silences")).json() == []
    assert (await other.get("/api/v1/silences/active")).json() == []
    resp = await other.patch(f"/api/v1/silences/{mine['id']}", json={"name": "hijack"})
    assert resp.status_code == 404
    resp = await other.delete(f"/api/v1/silences/{mine['id']}")
    assert resp.status_code == 404
    resp = await other.post(f"/api/v1/silences/{mine['id']}/expire")
    assert resp.status_code == 404
    # Unaffected: still active for its own org.
    assert (await auth_client.get("/api/v1/silences/active")).json()[0]["id"] == mine["id"]


async def test_audit_trail(auth_client):
    created = await _create_silence(auth_client, name="Audited")
    assert (
        await auth_client.patch(
            f"/api/v1/silences/{created['id']}", json={"name": "Audited 2"}
        )
    ).status_code == 200
    assert (
        await auth_client.post(f"/api/v1/silences/{created['id']}/expire")
    ).status_code == 200
    assert (
        await auth_client.delete(f"/api/v1/silences/{created['id']}")
    ).status_code == 204

    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(AuditLog).where(
                    AuditLog.action.in_(
                        [
                            "silence.create",
                            "silence.update",
                            "silence.expire",
                            "silence.delete",
                        ]
                    )
                )
            )
        ).all()
    by_action = {row.action: row for row in rows}
    assert set(by_action) == {
        "silence.create",
        "silence.update",
        "silence.expire",
        "silence.delete",
    }
    assert all(row.resource_type == "alert_silence" for row in rows)
    # resource_id is a String column — record_audit stores str(pk).
    assert all(row.resource_id == str(created["id"]) for row in rows)


# --- worker.is_alert_silenced matching ----------------------------------------------
async def test_is_alert_silenced_scope_and_severity(auth_client):
    org_id = await _owner_org_id()
    monitor = await _create_monitor(auth_client, name="Primary DB")
    other_monitor = await _create_monitor(auth_client, name="Cache")

    scoped = await _create_silence(
        auth_client, name="Scoped", monitor_id=monitor["id"]
    )
    # Monitor-scoped silence matches its monitor only — not other monitors,
    # not monitor-less (heartbeat-style) alerts.
    assert await _silenced(org_id, monitor["id"], "minor")
    assert not await _silenced(org_id, other_monitor["id"], "minor")
    assert not await _silenced(org_id, None, "minor")

    # Org-wide silence (NULL scope, NULL severity) matches everything.
    org_wide = await _create_silence(auth_client, name="Org-wide")
    assert await _silenced(org_id, other_monitor["id"], "major")
    assert await _silenced(org_id, None, "critical")
    assert (
        await auth_client.patch(
            f"/api/v1/silences/{org_wide['id']}", json={"is_active": False}
        )
    ).status_code == 200
    assert not await _silenced(org_id, other_monitor["id"], "major")

    # Severity matching: NULL covers everything, a value covers only itself.
    only_crit = await _create_silence(
        auth_client,
        name="Only-crit scoped",
        monitor_id=other_monitor["id"],
        match_severity="critical",
    )
    assert not await _silenced(org_id, other_monitor["id"], "major")
    assert await _silenced(org_id, other_monitor["id"], "critical")
    assert only_crit["match_severity"] == "critical"
    assert scoped["monitor_id"] == monitor["id"]


async def test_is_alert_silenced_window_and_state(auth_client):
    org_id = await _owner_org_id()
    future = await _create_silence(
        auth_client, name="Future", **_window(start_h=2, end_h=4)
    )
    past = await _create_silence(
        auth_client, name="Past", **_window(start_h=-4, end_h=-2)
    )
    disabled = await _create_silence(auth_client, name="Disabled")
    assert (
        await auth_client.post(f"/api/v1/silences/{disabled['id']}/expire")
    ).status_code == 200

    assert not await _silenced(org_id, None, "major")  # none apply
    # Re-activating the disabled one makes it match again.
    assert (
        await auth_client.patch(
            f"/api/v1/silences/{disabled['id']}", json={"is_active": True}
        )
    ).status_code == 200
    assert await _silenced(org_id, None, "major")
    assert future["name"] == "Future" and past["name"] == "Past"


async def test_is_alert_silenced_other_org_and_first_match(auth_client):
    org_id = await _owner_org_id()
    other = await _register_extra_client("iso@test.io", "Iso Org")
    other_silence = await _create_silence(other, name="Other org silence")
    # Another org's silence never suppresses this org's alerts.
    assert not await _silenced(org_id, None, "major")
    assert other_silence["org_id"] != org_id

    # Two matching silences: the lowest id wins.
    first = await _create_silence(auth_client, name="First")
    await _create_silence(auth_client, name="Second")
    async with AsyncSessionLocal() as db:
        hit = await is_alert_silenced(db, org_id, None, "critical")
    assert hit is not None and hit.id == first["id"]


# --- End-to-end dispatch suppression -------------------------------------------------
async def _capture_slack(auth_client, monkeypatch):
    sent: list[tuple[str, dict]] = []

    async def fake_send(url, payload):
        sent.append((url, payload))
        return True

    monkeypatch.setattr(worker, "send_slack_alert", fake_send)
    channel = await auth_client.post(
        "/api/v1/alert-channels",
        json={
            "type": "slack",
            "config": {"webhook_url": "https://hooks.slack.com/services/TEST"},
        },
    )
    assert channel.status_code == 201, channel.text
    return sent


async def test_dispatch_suppressed_while_silenced(auth_client, monkeypatch):
    sent = await _capture_slack(auth_client, monkeypatch)
    monitor = await _create_monitor(auth_client, name="Silenced DB")
    silence = await _create_silence(auth_client, name="Freeze")

    # Incident opened while the silence covers now -> no Slack alert, but
    # the incident itself is still created.
    opened = await auth_client.post(
        "/api/v1/incidents",
        json={
            "monitor_id": monitor["id"],
            "title": "DB on fire",
            "severity": "critical",
        },
    )
    assert opened.status_code == 201, opened.text
    assert sent == []
    rows = (await auth_client.get("/api/v1/silences")).json()
    assert rows[0]["suppressed_count"] == 1

    # Resolving it is suppressed too (counter keeps climbing).
    resolved = await auth_client.patch(
        f"/api/v1/incidents/{opened.json()['id']}", json={"status": "resolved"}
    )
    assert resolved.status_code == 200
    assert sent == []
    rows = (await auth_client.get("/api/v1/silences")).json()
    assert rows[0]["suppressed_count"] == 2

    # Expiring the silence resumes delivery immediately.
    expired = await auth_client.post(
        f"/api/v1/silences/{silence['id']}/expire"
    )
    assert expired.status_code == 200
    reopened = await auth_client.post(
        "/api/v1/incidents",
        json={
            "monitor_id": monitor["id"],
            "title": "DB on fire again",
            "severity": "critical",
        },
    )
    assert reopened.status_code == 201
    assert len(sent) == 1
    assert "OPENED" in sent[0][1]["text"]
    rows = (await auth_client.get("/api/v1/silences")).json()
    assert rows[0]["suppressed_count"] == 2  # unchanged


async def test_dispatch_scope_mismatch_not_suppressed(auth_client, monkeypatch):
    sent = await _capture_slack(auth_client, monkeypatch)
    monitor = await _create_monitor(auth_client, name="Scoped DB")
    other_monitor = await _create_monitor(auth_client, name="Other DB")
    scoped = await _create_silence(
        auth_client, name="Only this monitor", monitor_id=monitor["id"]
    )

    # A different monitor's incident is NOT suppressed by the scoped silence.
    await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": other_monitor["id"], "title": "Elsewhere down"},
    )
    assert len(sent) == 1

    # The scoped monitor's incident IS.
    await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor["id"], "title": "Here down"},
    )
    assert len(sent) == 1
    rows = {row["id"]: row for row in (await auth_client.get("/api/v1/silences")).json()}
    assert rows[scoped["id"]]["suppressed_count"] == 1


async def test_dispatch_severity_mismatch_not_suppressed(auth_client, monkeypatch):
    sent = await _capture_slack(auth_client, monkeypatch)
    monitor = await _create_monitor(auth_client, name="Sev DB")
    crit_silence = await _create_silence(
        auth_client, name="Critical only", match_severity="critical"
    )

    # A major incident slips past a critical-only silence.
    await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor["id"], "title": "Minor wobble", "severity": "major"},
    )
    assert len(sent) == 1

    # A critical incident is suppressed.
    await auth_client.post(
        "/api/v1/incidents",
        json={
            "monitor_id": monitor["id"],
            "title": "Full outage",
            "severity": "critical",
        },
    )
    assert len(sent) == 1
    rows = (await auth_client.get("/api/v1/silences")).json()
    assert rows[0]["suppressed_count"] == 1
    assert crit_silence["match_severity"] == "critical"
