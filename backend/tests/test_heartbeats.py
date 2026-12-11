"""V4.1 heartbeat / cron-job monitoring tests: public ping ingestion
(GET/POST), authenticated CRUD, overdue detection in the worker, incident
creation and auto-resolution on the recovery ping."""
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app import worker
from app.core.database import AsyncSessionLocal
from app.models import Heartbeat, Incident, MaintenanceWindow


async def _create_heartbeat(client, name="Nightly backup", **kwargs):
    resp = await client.post("/api/v1/heartbeats", json={"name": name, **kwargs})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _get_heartbeat(heartbeat_id: int) -> Heartbeat | None:
    async with AsyncSessionLocal() as db:
        return await db.get(Heartbeat, heartbeat_id)


async def _set_last_ping(heartbeat_id: int, when: datetime) -> None:
    """Push a heartbeat's last ping into the past (naive UTC — SQLite strips tz)."""
    async with AsyncSessionLocal() as db:
        hb = await db.get(Heartbeat, heartbeat_id)
        hb.last_ping_at = when.replace(tzinfo=None)
        await db.commit()


async def _open_incidents(heartbeat_id: int) -> list[Incident]:
    async with AsyncSessionLocal() as db:
        return list(
            (
                await db.scalars(
                    select(Incident).where(Incident.heartbeat_id == heartbeat_id)
                )
            ).all()
        )


async def _open_org_wide_window(client, title="Org-wide drain") -> int:
    """Active org-wide window (``monitor_id`` omitted => NULL) right now."""
    now = datetime.now(UTC)
    resp = await client.post(
        "/api/v1/maintenance-windows",
        json={
            "title": title,
            "starts_at": (now - timedelta(hours=1)).isoformat(),
            "ends_at": (now + timedelta(hours=1)).isoformat(),
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def _expire_window(window_id: int) -> None:
    """End a window by moving ``ends_at`` into the past (naive UTC — SQLite
    strips tz).

    Written on the row directly, like ``_set_last_ping``, rather than through
    ``PATCH /maintenance-windows/{id}``: ``_org_wide_maintenance_active``
    reads only ``starts_at``/``ends_at``, and re-scheduling through the API
    would also re-materialize occurrences and re-plan notices that have
    nothing to do with the heartbeat path under test.
    """
    async with AsyncSessionLocal() as db:
        window = await db.get(MaintenanceWindow, window_id)
        window.ends_at = (datetime.now(UTC) - timedelta(minutes=1)).replace(
            tzinfo=None
        )
        await db.commit()


# --- Ping ingestion (public, no auth) ------------------------------------------
async def test_ping_get_records_checkin(auth_client):
    hb = await _create_heartbeat(auth_client)
    resp = await auth_client.get(
        f"/api/v1/ping/{hb['token']}", headers={"X-Forwarded-For": "203.0.113.9"}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"status": "ok", "name": "Nightly backup"}

    row = await _get_heartbeat(hb["id"])
    assert row.status == "up"
    assert row.last_ping_at is not None
    # The spoofed X-Forwarded-For value is ignored: the direct peer is not
    # a configured trusted proxy, so the recorded ping IP is the peer
    # (issue #68 — previously the left-most XFF value was trusted verbatim).
    assert row.last_ping_ip != "203.0.113.9"
    assert row.last_ping_ip in {"127.0.0.1", "testclient"}


async def test_ping_post_stores_body_snippet(auth_client):
    hb = await _create_heartbeat(auth_client)
    resp = await auth_client.post(
        f"/api/v1/ping/{hb['token']}", content=b"job=backup status=ok"
    )
    assert resp.status_code == 200, resp.text

    row = await _get_heartbeat(hb["id"])
    assert row.status == "up"
    assert row.last_payload == "job=backup status=ok"


async def test_ping_unknown_token_404(auth_client):
    resp = await auth_client.get("/api/v1/ping/does-not-exist")
    assert resp.status_code == 404


async def test_ping_inactive_token_404(auth_client):
    hb = await _create_heartbeat(auth_client)
    resp = await auth_client.patch(
        f"/api/v1/heartbeats/{hb['id']}", json={"is_active": False}
    )
    assert resp.status_code == 200, resp.text
    resp = await auth_client.get(f"/api/v1/ping/{hb['token']}")
    assert resp.status_code == 404


# --- CRUD -------------------------------------------------------------------------
async def test_heartbeat_crud(auth_client):
    created = await _create_heartbeat(auth_client, name="ETL run", expected_interval_seconds=600)
    assert created["status"] == "pending"
    assert created["token"]
    assert created["expected_interval_seconds"] == 600
    assert created["grace_seconds"] == 60

    # List shows it.
    listed = await auth_client.get("/api/v1/heartbeats")
    assert listed.status_code == 200
    assert [h["id"] for h in listed.json()] == [created["id"]]

    # Patch name + interval + pause.
    resp = await auth_client.patch(
        f"/api/v1/heartbeats/{created['id']}",
        json={"name": "ETL run v2", "expected_interval_seconds": 1200, "is_active": False},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["name"] == "ETL run v2"
    assert body["expected_interval_seconds"] == 1200
    assert body["is_active"] is False

    # Delete -> 204, gone from the list.
    resp = await auth_client.delete(f"/api/v1/heartbeats/{created['id']}")
    assert resp.status_code == 204
    listed = await auth_client.get("/api/v1/heartbeats")
    assert listed.json() == []

    # Ping after deletion -> 404.
    resp = await auth_client.get(f"/api/v1/ping/{created['token']}")
    assert resp.status_code == 404


async def test_heartbeat_crud_requires_auth(client):
    assert (await client.get("/api/v1/heartbeats")).status_code == 401
    assert (
        await client.post("/api/v1/heartbeats", json={"name": "Nope"})
    ).status_code == 401


async def test_heartbeat_create_validation(auth_client):
    # Interval below the 30s floor is rejected.
    resp = await auth_client.post(
        "/api/v1/heartbeats", json={"name": "Fast", "expected_interval_seconds": 10}
    )
    assert resp.status_code == 422


async def test_heartbeat_audit_actions_recorded(auth_client):
    created = await _create_heartbeat(auth_client, name="Audit target")
    await auth_client.delete(f"/api/v1/heartbeats/{created['id']}")
    logs = await auth_client.get("/api/v1/audit-logs", params={"limit": 10})
    assert logs.status_code == 200
    actions = {item["action"] for item in logs.json()["items"]}
    assert "heartbeat.create" in actions
    assert "heartbeat.delete" in actions


# --- Worker: overdue detection + incident lifecycle --------------------------------
async def test_worker_flags_overdue_and_opens_incident(auth_client):
    hb = await _create_heartbeat(
        auth_client, name="Stale job", expected_interval_seconds=3600, grace_seconds=60
    )
    # Last ping two hours ago: past interval + grace.
    await _set_last_ping(hb["id"], datetime.now(UTC) - timedelta(hours=2))

    async with AsyncSessionLocal() as db:
        results = await worker.check_heartbeats(db)

    assert [org_id for org_id, _ in results] == [hb["org_id"]]
    events = results[0][1]
    assert [name for name, _ in events.live_events] == [
        "heartbeat.down",
        "incident.opened",
    ]
    # V5.3: webhook_events also carries the dedicated heartbeat.missed event.
    assert [name for name, _ in events.webhook_events] == [
        "incident.opened",
        "heartbeat.missed",
    ]
    opened = events.webhook_events[0][1]
    assert opened["incident"]["monitor"] is None
    assert opened["incident"]["heartbeat"] == {"id": hb["id"], "name": "Stale job"}

    row = await _get_heartbeat(hb["id"])
    assert row.status == "down"

    incidents = await _open_incidents(hb["id"])
    assert len(incidents) == 1
    assert incidents[0].monitor_id is None
    assert incidents[0].heartbeat_id == hb["id"]
    assert incidents[0].status == "investigating"
    assert incidents[0].title == "Stale job missed its check-in"


async def test_worker_ignores_healthy_and_pending_within_window(auth_client):
    hb = await _create_heartbeat(
        auth_client, name="Fresh job", expected_interval_seconds=3600, grace_seconds=60
    )
    # Pinged one minute ago — well inside interval + grace.
    await _set_last_ping(hb["id"], datetime.now(UTC) - timedelta(minutes=1))
    # Never-pinged heartbeat: created just now, still within its window.

    async with AsyncSessionLocal() as db:
        results = await worker.check_heartbeats(db)
    assert results == []
    assert await _open_incidents(hb["id"]) == []


async def test_worker_dedupes_open_incident(auth_client):
    hb = await _create_heartbeat(auth_client, name="Twice stale")
    await _set_last_ping(hb["id"], datetime.now(UTC) - timedelta(hours=5))

    async with AsyncSessionLocal() as db:
        await worker.check_heartbeats(db)
        results = await worker.check_heartbeats(db)  # second scan

    # Second scan found the open incident and skipped it.
    assert results == []
    assert len(await _open_incidents(hb["id"])) == 1


async def test_worker_does_not_reemit_heartbeat_down_during_maintenance(auth_client):
    """Issue #121: an overdue heartbeat under an active org-wide maintenance
    window flips to ``down`` and emits ``heartbeat.down`` exactly once — every
    later cycle inside the window must stay silent and still open no incident.

    The open-incident dedupe cannot cover this path: maintenance suppresses
    incident creation, so ``open_incident_id`` is always None and each scan
    re-emitted the live event for the whole window.
    """
    hb = await _create_heartbeat(
        auth_client,
        name="Draining job",
        expected_interval_seconds=3600,
        grace_seconds=60,
    )
    # Last ping two hours ago: past interval + grace.
    await _set_last_ping(hb["id"], datetime.now(UTC) - timedelta(hours=2))
    await _open_org_wide_window(auth_client)

    async with AsyncSessionLocal() as db:
        first = await worker.check_heartbeats(db)

    # First cycle: the state flips and the down event is emitted once...
    assert [org_id for org_id, _ in first] == [hb["org_id"]]
    assert [name for name, _ in first[0][1].live_events] == ["heartbeat.down"]
    assert [name for name, _ in first[0][1].webhook_events] == []
    row = await _get_heartbeat(hb["id"])
    assert row.status == "down"
    assert await _open_incidents(hb["id"]) == []

    # ...and every later cycle inside the window emits nothing at all.
    for _ in range(3):
        async with AsyncSessionLocal() as db:
            again = await worker.check_heartbeats(db)
        assert again == [], again
    assert await _open_incidents(hb["id"]) == []


async def test_worker_opens_incident_once_maintenance_window_ends(auth_client):
    """Issue #121 guard: the in-window dedupe must not leak past the window.

    The heartbeat goes down *inside* an active org-wide window (one
    ``heartbeat.down``, no incident, later cycles silent), the window then
    ends, and the next cycle must still open the incident — followed by the
    ordinary open-incident dedupe on the cycle after that.

    This is what makes the guard safe to add: a condition that suppressed on
    ``heartbeat.status == "down"`` alone would leak past the window and return
    ``[]`` on the third scan below, opening no incident ever.
    """
    hb = await _create_heartbeat(
        auth_client,
        name="Post-window job",
        expected_interval_seconds=3600,
        grace_seconds=60,
    )
    await _set_last_ping(hb["id"], datetime.now(UTC) - timedelta(hours=2))
    window_id = await _open_org_wide_window(auth_client)

    # Scan 1 — inside the window: the state flips, the down event fires once,
    # and maintenance suppresses the incident.
    async with AsyncSessionLocal() as db:
        inside = await worker.check_heartbeats(db)
    assert [org_id for org_id, _ in inside] == [hb["org_id"]]
    assert [name for name, _ in inside[0][1].live_events] == ["heartbeat.down"]
    assert (await _get_heartbeat(hb["id"])).status == "down"
    assert await _open_incidents(hb["id"]) == []

    # Scan 2 — still inside the window: silent (the #121 fix itself).
    async with AsyncSessionLocal() as db:
        quiet = await worker.check_heartbeats(db)
    assert quiet == [], quiet

    # The window ends.
    await _expire_window(window_id)

    # Scan 3 — outside the window: the incident opens, so a guard that leaked
    # past the window would fail right here.
    async with AsyncSessionLocal() as db:
        after = await worker.check_heartbeats(db)
    assert [org_id for org_id, _ in after] == [hb["org_id"]]
    assert [name for name, _ in after[0][1].live_events] == [
        "heartbeat.down",
        "incident.opened",
    ]
    incidents = await _open_incidents(hb["id"])
    assert len(incidents) == 1
    assert incidents[0].status == "investigating"

    # Scan 4 — the incident is open now, so the ordinary dedupe takes over.
    async with AsyncSessionLocal() as db:
        settled = await worker.check_heartbeats(db)
    assert settled == [], settled


async def test_recovery_ping_resolves_incident(auth_client):
    hb = await _create_heartbeat(
        auth_client, name="Recovering job", expected_interval_seconds=3600
    )
    await _set_last_ping(hb["id"], datetime.now(UTC) - timedelta(hours=3))
    async with AsyncSessionLocal() as db:
        await worker.check_heartbeats(db)
    incidents = await _open_incidents(hb["id"])
    assert len(incidents) == 1
    assert incidents[0].status == "investigating"

    # The cron job comes back and pings (the endpoint ignores auth headers,
    # so reusing the authenticated client here is fine).
    resp = await auth_client.get(f"/api/v1/ping/{hb['token']}")
    assert resp.status_code == 200

    row = await _get_heartbeat(hb["id"])
    assert row.status == "up"
    incident = (await _open_incidents(hb["id"]))[0]
    assert incident.status == "resolved"
    assert incident.resolved_at is not None

    # A later scan no longer flags it.
    async with AsyncSessionLocal() as db:
        results = await worker.check_heartbeats(db)
    assert results == []
