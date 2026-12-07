"""V11.3 tests: alert fatigue analytics (team health).

Covers:
- Empty org: zeroed report, null ratio/percentiles, the owner still listed
  with zero pages; ?days=0 rejected with 422
- Ack latency: nearest-rank p50/p90 over acknowledged incidents, window
  filter excludes older ones
- Pages & off-hours: on-call rotation (single participant → deterministic
  slot) assigns pages to the right user; the org on-call timezone drives
  the 22:00–07:00 off-hours window (UTC fallback for invalid zones)
- Noisiest monitors: incident counts rank monitors, flap counts come from
  check-result down/up flips, suggestions follow the volume/flap/silence
  rules and stay capped at 3
- Auto-resolve ratio: only "auto-resolved"-marker updates count, and only
  within five minutes of starting; manual fast resolves don't count
- CSV export: text/csv attachment with meta, monitor and user sections
- Tenant isolation: a second org sees an empty report and its CSV lacks
  the first org's data; anonymous access 401s on both endpoints
"""
from datetime import UTC, datetime, timedelta

from httpx import ASGITransport, AsyncClient

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import CheckResult, Incident, IncidentUpdate

BASE = "/api/v1"


# --- Helpers ---------------------------------------------------------------------
async def _create_monitor(auth_client, name: str) -> dict:
    resp = await auth_client.post(
        f"{BASE}/monitors",
        json={"name": name, "url": f"https://{name.lower()}.test.io/health"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_incident(auth_client, monitor_id: int, title: str) -> dict:
    resp = await auth_client.post(
        f"{BASE}/incidents",
        json={"monitor_id": monitor_id, "title": title, "severity": "major"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _report(auth_client, **params) -> dict:
    resp = await auth_client.get(f"{BASE}/analytics/alert-fatigue", params=params)
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _set_incident(incident_id: int, **fields) -> None:
    """Patch incident columns straight in the DB (time-travel helper)."""
    async with AsyncSessionLocal() as session:
        incident = await session.get(Incident, incident_id)
        assert incident is not None
        for key, value in fields.items():
            setattr(incident, key, value)
        await session.commit()


async def _add_update(incident_id: int, message: str) -> None:
    """Append an incident update row (mirrors worker-written messages)."""
    async with AsyncSessionLocal() as session:
        session.add(
            IncidentUpdate(
                incident_id=incident_id,
                message=message,
                is_public=True,
                status="resolved",
            )
        )
        await session.commit()


async def _add_checks(monitor_id: int, statuses: list[str]) -> None:
    """Insert a time-ordered check sequence, one minute apart, ending now."""
    now = datetime.now(UTC)
    async with AsyncSessionLocal() as session:
        for i, status in enumerate(statuses):
            session.add(
                CheckResult(
                    monitor_id=monitor_id,
                    status=status,
                    checked_at=now - timedelta(minutes=len(statuses) - i),
                )
            )
        await session.commit()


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


# --- Empty org ----------------------------------------------------------------------
async def test_empty_org_returns_zeroed_report(auth_client):
    body = await _report(auth_client)
    assert body["days"] == 30
    assert body["timezone"] == "UTC"  # no schedule yet → UTC fallback
    assert body["total_incidents"] == 0
    assert body["off_hours_incidents"] == 0
    assert body["resolved_count"] == 0
    assert body["auto_resolved_fast_count"] == 0
    assert body["auto_resolved_fast_ratio"] is None
    assert body["ack_latency"] == {
        "acknowledged_count": 0,
        "p50_minutes": None,
        "p90_minutes": None,
    }
    # The owner is still listed — with zero pages.
    assert len(body["users"]) == 1
    owner = body["users"][0]
    assert owner["email"] == "owner@test.io"
    assert owner["pages_received"] == 0
    assert owner["off_hours_pages"] == 0
    assert body["noisiest_monitors"] == []

    # Window sanity: ?days=0 is rejected.
    resp = await auth_client.get(f"{BASE}/analytics/alert-fatigue", params={"days": 0})
    assert resp.status_code == 422


# --- Ack latency percentiles ----------------------------------------------------------
async def test_ack_latency_percentiles_and_window_filter(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    acked = []
    for minutes in (1, 2, 10, 20):
        incident = await _create_incident(auth_client, monitor["id"], f"Down {minutes}")
        acked.append(incident)
    unacked = await _create_incident(auth_client, monitor["id"], "Never acked")
    stale = await _create_incident(auth_client, monitor["id"], "Ancient outage")

    now = datetime.now(UTC)
    for i, incident in enumerate(acked):
        started = now - timedelta(minutes=100 - i * 10)
        await _set_incident(
            incident["id"],
            started_at=started,
            acknowledged_at=started + timedelta(minutes=(1, 2, 10, 20)[i]),
        )
    # 40 days old — outside the default 30-day window.
    await _set_incident(
        stale["id"],
        started_at=now - timedelta(days=40),
        acknowledged_at=now - timedelta(days=40) + timedelta(minutes=5),
    )

    body = await _report(auth_client)
    assert body["total_incidents"] == 5  # stale incident excluded
    assert body["ack_latency"]["acknowledged_count"] == 4
    # Nearest rank over [1, 2, 10, 20]: p50 → rank 2, p90 → rank 4.
    assert body["ack_latency"]["p50_minutes"] == 2.0
    assert body["ack_latency"]["p90_minutes"] == 20.0
    assert unacked["id"]  # referenced for clarity; contributes no latency sample


# --- Pages & off-hours ------------------------------------------------------------------
async def test_pages_use_oncall_rotation_and_org_timezone(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    resp = await auth_client.post(
        f"{BASE}/oncall-schedules",
        json={
            "name": "Primary",
            "timezone": "America/New_York",
            "rotation_type": "weekly",
            "handoff_hour_utc": 9,
            "participants": [{"name": "Test Owner", "email": "owner@test.io"}],
        },
    )
    assert resp.status_code == 201, resp.text

    yesterday = datetime.now(UTC) - timedelta(days=1)
    # 03:30 UTC → 22:30/23:30 EST/EDT → off-hours in any season.
    night = await _create_incident(auth_client, monitor["id"], "Night page")
    await _set_incident(
        night["id"], started_at=yesterday.replace(hour=3, minute=30, second=0, microsecond=0)
    )
    # 17:00 UTC → midday Eastern → business hours.
    day = await _create_incident(auth_client, monitor["id"], "Day page")
    await _set_incident(
        day["id"], started_at=yesterday.replace(hour=17, minute=0, second=0, microsecond=0)
    )

    body = await _report(auth_client)
    assert body["timezone"] == "America/New_York"
    assert body["off_hours_incidents"] == 1
    owner = next(u for u in body["users"] if u["email"] == "owner@test.io")
    # Single participant → the rotation slot is always them.
    assert owner["pages_received"] == 2
    assert owner["off_hours_pages"] == 1


async def test_invalid_timezone_falls_back_to_utc(auth_client):
    resp = await auth_client.post(
        f"{BASE}/oncall-schedules",
        json={
            "name": "Primary",
            "timezone": "Not/AZone",
            "rotation_type": "daily",
            "handoff_hour_utc": 9,
            "participants": [{"name": "Test Owner", "email": "owner@test.io"}],
        },
    )
    assert resp.status_code == 201, resp.text
    body = await _report(auth_client)
    assert body["timezone"] == "UTC"


# --- Noisiest monitors --------------------------------------------------------------------
async def test_noisiest_monitors_flaps_and_suggestions(auth_client):
    noisy = await _create_monitor(auth_client, "Noisy API")
    for i in range(5):
        await _create_incident(auth_client, noisy["id"], f"API is down {i}")
    # up→down→up→down→up→down = 5 flips.
    await _add_checks(noisy["id"], ["up", "down", "up", "down", "up", "down"])

    quiet = await _create_monitor(auth_client, "Quiet DB")
    await _create_incident(auth_client, quiet["id"], "DB is down")
    # Never flips — 0 flaps.
    await _add_checks(quiet["id"], ["down", "down"])

    body = await _report(auth_client)
    assert len(body["noisiest_monitors"]) == 2
    top = body["noisiest_monitors"][0]
    assert top["name"] == "Noisy API"
    assert top["incident_count"] == 5
    assert top["flap_count"] == 5
    assert top["fast_auto_resolved_count"] == 0
    second = body["noisiest_monitors"][1]
    assert second["name"] == "Quiet DB"
    assert second["incident_count"] == 1
    assert second["flap_count"] == 0

    # Volume + flapping + missing-silence rules fire; capped at 3.
    assert len(top["suggestions"]) == 3
    assert any("threshold" in s for s in top["suggestions"])
    assert any("flap" in s for s in top["suggestions"])
    assert any("silence" in s for s in top["suggestions"])
    assert second["suggestions"] == []


async def test_flap_tiebreak_orders_monitors(auth_client):
    # Same incident count; the flappier monitor ranks first.
    a = await _create_monitor(auth_client, "Flappy")
    b = await _create_monitor(auth_client, "Steady")
    await _create_incident(auth_client, a["id"], "API is down")
    await _create_incident(auth_client, b["id"], "DB is down")
    await _add_checks(a["id"], ["down", "up", "down", "up", "down"])
    await _add_checks(b["id"], ["down", "up"])

    body = await _report(auth_client)
    assert [m["name"] for m in body["noisiest_monitors"]] == ["Flappy", "Steady"]
    assert body["noisiest_monitors"][0]["flap_count"] == 4
    assert body["noisiest_monitors"][1]["flap_count"] == 1


# --- Auto-resolved-within-5-min ratio -------------------------------------------------------
async def test_auto_resolved_fast_ratio(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    fast = await _create_incident(auth_client, monitor["id"], "Blip")
    slow = await _create_incident(auth_client, monitor["id"], "Outage")
    manual = await _create_incident(auth_client, monitor["id"], "Manual fix")

    now = datetime.now(UTC)
    # Fast auto-resolve: 2 minutes start→resolve, worker message.
    await _set_incident(
        fast["id"],
        started_at=now - timedelta(minutes=10),
        resolved_at=now - timedelta(minutes=8),
        status="resolved",
    )
    await _add_update(fast["id"], "Monitor recovered; incident auto-resolved.")
    # Slow auto-resolve: 30 minutes — auto, but not fast.
    await _set_incident(
        slow["id"],
        started_at=now - timedelta(minutes=60),
        resolved_at=now - timedelta(minutes=30),
        status="resolved",
    )
    await _add_update(slow["id"], "SSL warning cleared; incident auto-resolved.")
    # Manual fast resolve: quick, but not auto.
    await _set_incident(
        manual["id"],
        started_at=now - timedelta(minutes=5),
        resolved_at=now - timedelta(minutes=4),
        status="resolved",
    )
    await _add_update(manual["id"], "Incident status changed to resolved.")

    body = await _report(auth_client)
    assert body["resolved_count"] == 3
    assert body["auto_resolved_fast_count"] == 1
    assert abs(body["auto_resolved_fast_ratio"] - 1 / 3) < 1e-9
    assert body["noisiest_monitors"][0]["fast_auto_resolved_count"] == 1


# --- CSV export ------------------------------------------------------------------------------
async def test_csv_export(auth_client):
    monitor = await _create_monitor(auth_client, "Noisy API")
    await _create_incident(auth_client, monitor["id"], "API is down")

    resp = await auth_client.get(f"{BASE}/analytics/alert-fatigue/export.csv")
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("text/csv")
    disposition = resp.headers["content-disposition"]
    assert 'filename="alert-fatigue-' in disposition
    assert "-30d.csv" in disposition

    body = resp.text
    assert "alert_fatigue_report,Test Org" in body
    assert "timezone,UTC" in body
    assert "ack_latency_p50_minutes" in body
    assert "monitor_id,name,incident_count,flap_count,fast_auto_resolved_count,suggestions" in body
    assert "Noisy API" in body
    assert "owner@test.io" in body
    assert "pages_received,off_hours_pages" in body


# --- Tenant isolation & auth ---------------------------------------------------------------------
async def test_report_and_csv_are_tenant_isolated(auth_client):
    monitor = await _create_monitor(auth_client, "Noisy API")
    await _create_incident(auth_client, monitor["id"], "API is down")

    other = await _register_extra_client("other-fatigue@test.io", "Other Fatigue Org")
    body = await _report(other)
    assert body["total_incidents"] == 0
    assert body["noisiest_monitors"] == []
    assert [u["email"] for u in body["users"]] == ["other-fatigue@test.io"]

    resp = await other.get(f"{BASE}/analytics/alert-fatigue/export.csv")
    assert resp.status_code == 200, resp.text
    assert "Noisy API" not in resp.text
    assert "owner@test.io" not in resp.text
    # The first org's data is untouched.
    mine = await _report(auth_client)
    assert mine["total_incidents"] == 1


async def test_endpoints_require_authentication(client):
    for path in (
        f"{BASE}/analytics/alert-fatigue",
        f"{BASE}/analytics/alert-fatigue/export.csv",
    ):
        resp = await client.get(path)
        assert resp.status_code == 401, path
