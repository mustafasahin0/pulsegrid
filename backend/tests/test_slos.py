"""V5.2 tests: SLOs, error budgets & burn-rate status.

Covers:
- CRUD round trip (create defaults, list with monitor_name, patch incl.
  monitor reassignment, delete) and org/monitor 404s
- exact error-budget math on seeded CheckResult rows: warning at
  burn == threshold, exhausted when physical downtime eats the budget,
  healthy on target
- degraded checks count as good; checks outside window_days are excluded
- validation bounds (target_pct, window_days, burn_rate_threshold, name)
- audit trail (slo.create / slo.delete) and monitor-delete cascade

Seed math (interval 300s, target 99.9%, window 30d): total budget
30 * 1440 * 0.1% = 43.2 min; each down check costs 300/60 = 5 min.
"""
from datetime import UTC, datetime, timedelta

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import AuditLog, CheckResult

NOW = datetime.now(UTC)


# --- Helpers ---------------------------------------------------------------------
async def _create_monitor(auth_client, **payload):
    resp = await auth_client.post("/api/v1/monitors", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_slo(auth_client, monitor_id: int, **overrides):
    payload = {"name": "API SLO", "monitor_id": monitor_id, "target_pct": 99.9}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/slos", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _seed_checks(
    monitor_id: int, up: int, down: int = 0, degraded: int = 0
) -> None:
    """Bulk-insert check results spread over recent hours inside any window.

    Naive UTC — SQLite strips tz on bind (same pattern as test_regions).
    """
    rows = []
    i = 0
    for status, count in (("up", up), ("down", down), ("degraded", degraded)):
        for _ in range(count):
            rows.append(
                CheckResult(
                    monitor_id=monitor_id,
                    status=status,
                    latency_ms=10,
                    status_code=200 if status != "down" else None,
                    checked_at=(NOW - timedelta(minutes=i)).replace(tzinfo=None),
                )
            )
            i += 1
    async with AsyncSessionLocal() as db:
        db.add_all(rows)
        await db.commit()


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


# --- CRUD ------------------------------------------------------------------------
async def test_slo_crud_round_trip(auth_client):
    monitor = await _create_monitor(auth_client, name="CRUD", url="https://a.example")

    created = await _create_slo(auth_client, monitor["id"])
    assert created["name"] == "API SLO"
    assert created["monitor_id"] == monitor["id"]
    assert created["monitor_name"] == "CRUD"
    assert created["target_pct"] == 99.9
    # Schema defaults.
    assert created["window_days"] == 30
    assert created["burn_rate_threshold"] == 2.0
    # No checks in the window yet: full budget left, nothing burned.
    assert created["current_uptime_pct"] is None
    assert created["error_budget_total_minutes"] == 43.2
    assert created["error_budget_remaining_minutes"] == 43.2
    assert created["error_budget_remaining_pct"] == 100.0
    assert created["burn_rate"] == 0.0
    assert created["status"] == "healthy"

    listed = await auth_client.get("/api/v1/slos")
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    # Patch fields — shrinking the window shrinks the total budget.
    patched = await auth_client.patch(
        f"/api/v1/slos/{created['id']}",
        json={"name": "Renamed", "window_days": 7},
    )
    assert patched.status_code == 200
    body = patched.json()
    assert body["name"] == "Renamed"
    assert body["window_days"] == 7
    assert body["error_budget_total_minutes"] == 10.08

    # Reassignment to another monitor of the same org follows through.
    other = await _create_monitor(auth_client, name="Other", url="https://b.example")
    moved = await auth_client.patch(
        f"/api/v1/slos/{created['id']}", json={"monitor_id": other["id"]}
    )
    assert moved.status_code == 200
    assert moved.json()["monitor_id"] == other["id"]
    assert moved.json()["monitor_name"] == "Other"

    assert (
        await auth_client.delete(f"/api/v1/slos/{created['id']}")
    ).status_code == 204
    assert (await auth_client.get("/api/v1/slos")).json() == []

    # Unknown ids 404 on every mutating route.
    assert (
        await auth_client.patch("/api/v1/slos/99999", json={"name": "x"})
    ).status_code == 404
    assert (
        await auth_client.delete("/api/v1/slos/99999")
    ).status_code == 404


async def test_monitor_delete_cascades_slo(auth_client):
    monitor = await _create_monitor(auth_client, name="Doomed", url="https://c.example")
    await _create_slo(auth_client, monitor["id"])
    assert len((await auth_client.get("/api/v1/slos")).json()) == 1

    assert (
        await auth_client.delete(f"/api/v1/monitors/{monitor['id']}")
    ).status_code == 204
    assert (await auth_client.get("/api/v1/slos")).json() == []


# --- Error-budget math -----------------------------------------------------------
async def test_burn_rate_warning_at_threshold(auth_client):
    """998/1000 up on a 99.9% target burns exactly 2x → warning, budget left."""
    monitor = await _create_monitor(
        auth_client, name="Warn", url="https://warn.example", interval_seconds=300
    )
    await _create_slo(auth_client, monitor["id"])  # target 99.9, window 30, thr 2.0
    await _seed_checks(monitor["id"], up=998, down=2)

    body = (await auth_client.get("/api/v1/slos")).json()[0]
    # uptime = 998/1000; downtime = 2 * 300s = 10 min of the 43.2 min budget.
    assert body["current_uptime_pct"] == 99.8
    assert body["error_budget_total_minutes"] == 43.2
    assert body["error_budget_remaining_minutes"] == 33.2
    assert body["error_budget_remaining_pct"] == 76.85
    assert body["burn_rate"] == 2.0
    assert body["status"] == "warning"


async def test_budget_exhausted_when_downtime_exceeds_it(auth_client):
    """9 down checks = 45 min of downtime vs a 43.2 min budget → exhausted."""
    monitor = await _create_monitor(
        auth_client, name="Burned", url="https://burned.example", interval_seconds=300
    )
    await _create_slo(auth_client, monitor["id"])
    await _seed_checks(monitor["id"], up=991, down=9)

    body = (await auth_client.get("/api/v1/slos")).json()[0]
    assert body["current_uptime_pct"] == 99.1
    assert body["error_budget_remaining_minutes"] == -1.8
    assert body["error_budget_remaining_pct"] == -4.17
    assert body["burn_rate"] == 9.0
    # Exhausted wins even though the burn rate is also over threshold.
    assert body["status"] == "exhausted"


async def test_on_target_is_healthy(auth_client):
    """Exactly on target (burn 1.0) with budget left → healthy."""
    monitor = await _create_monitor(
        auth_client, name="Fine", url="https://fine.example", interval_seconds=300
    )
    await _create_slo(auth_client, monitor["id"])
    await _seed_checks(monitor["id"], up=999, down=1)

    body = (await auth_client.get("/api/v1/slos")).json()[0]
    assert body["current_uptime_pct"] == 99.9
    assert body["error_budget_remaining_minutes"] == 38.2
    assert body["error_budget_remaining_pct"] == 88.43
    assert body["burn_rate"] == 1.0
    assert body["status"] == "healthy"


async def test_degraded_counts_as_good(auth_client):
    """Degraded checks keep the SLO at 100% uptime (V3.4 report convention)."""
    monitor = await _create_monitor(
        auth_client, name="Deg", url="https://deg.example", interval_seconds=300
    )
    await _create_slo(auth_client, monitor["id"])
    await _seed_checks(monitor["id"], up=99, degraded=1)

    body = (await auth_client.get("/api/v1/slos")).json()[0]
    assert body["current_uptime_pct"] == 100.0
    assert body["burn_rate"] == 0.0
    assert body["error_budget_remaining_minutes"] == 43.2
    assert body["error_budget_remaining_pct"] == 100.0
    assert body["status"] == "healthy"


async def test_window_excludes_old_checks(auth_client):
    """Checks older than window_days do not touch the budget."""
    monitor = await _create_monitor(auth_client, name="Old", url="https://old.example")
    await _create_slo(auth_client, monitor["id"], target_pct=99.0)  # budget 432 min
    async with AsyncSessionLocal() as db:
        db.add_all(
            [
                CheckResult(
                    monitor_id=monitor["id"],
                    status="down",
                    checked_at=(NOW - timedelta(days=45)).replace(tzinfo=None),
                ),
                CheckResult(
                    monitor_id=monitor["id"],
                    status="up",
                    checked_at=(NOW - timedelta(hours=1)).replace(tzinfo=None),
                ),
            ]
        )
        await db.commit()

    body = (await auth_client.get("/api/v1/slos")).json()[0]
    # The 45-day-old down check is outside the 30-day window.
    assert body["current_uptime_pct"] == 100.0
    assert body["error_budget_remaining_minutes"] == 432.0
    assert body["status"] == "healthy"


# --- Validation & auth ------------------------------------------------------------
async def test_validation_bounds(auth_client):
    monitor = await _create_monitor(auth_client, name="Bounds", url="https://bnd.example")
    base = {"name": "X", "monitor_id": monitor["id"], "target_pct": 99.9}

    async def post(**overrides):
        payload = {**base, **overrides}
        return await auth_client.post("/api/v1/slos", json=payload)

    assert (await post(target_pct=89.9)).status_code == 422
    assert (await post(target_pct=100.0)).status_code == 422
    assert (await post(window_days=0)).status_code == 422
    assert (await post(window_days=366)).status_code == 422
    assert (await post(burn_rate_threshold=0.5)).status_code == 422
    assert (await post(name="")).status_code == 422
    # Upper bounds are inclusive.
    assert (await post(target_pct=99.999)).status_code == 201


async def test_unknown_monitor_404(auth_client):
    resp = await auth_client.post(
        "/api/v1/slos",
        json={"name": "Ghost", "monitor_id": 99999, "target_pct": 99.9},
    )
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Monitor not found"


async def test_cross_org_monitor_and_slo_isolation(auth_client):
    monitor = await _create_monitor(auth_client, name="Mine", url="https://mine.example")
    other = await _register_extra_client("slo-other@test.io", "SLO Other Org")
    try:
        # The other org cannot reference our monitor...
        resp = await other.post(
            "/api/v1/slos",
            json={"name": "Steal", "monitor_id": monitor["id"], "target_pct": 99.9},
        )
        assert resp.status_code == 404
        # ...and cannot see or touch our SLOs.
        assert (await other.get("/api/v1/slos")).json() == []
        assert (await other.delete("/api/v1/slos/1")).status_code == 404
        assert (
            await other.patch("/api/v1/slos/1", json={"name": "x"})
        ).status_code == 404
    finally:
        await other.aclose()


async def test_unauthenticated_requests_rejected(client):
    assert (await client.get("/api/v1/slos")).status_code == 401
    assert (
        await client.post(
            "/api/v1/slos",
            json={"name": "X", "monitor_id": 1, "target_pct": 99.9},
        )
    ).status_code == 401


# --- Audit trail -------------------------------------------------------------------
async def test_audit_trail(auth_client):
    monitor = await _create_monitor(auth_client, name="Audited", url="https://aud.example")
    slo = await _create_slo(auth_client, monitor["id"], name="Tracked SLO")
    assert (await auth_client.delete(f"/api/v1/slos/{slo['id']}")).status_code == 204

    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(AuditLog).where(
                    AuditLog.action.in_(["slo.create", "slo.delete"])
                )
            )
        ).all()
    by_action = {row.action: row for row in rows}
    assert set(by_action) == {"slo.create", "slo.delete"}
    assert by_action["slo.create"].resource_type == "slo"
    assert by_action["slo.delete"].resource_type == "slo"
