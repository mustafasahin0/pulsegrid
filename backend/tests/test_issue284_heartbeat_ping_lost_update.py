"""Issue #284 — the worker's overdue scan and the public ping endpoint are
two independent writers of the same ``heartbeats`` row.

``check_heartbeats`` loads the overdue rows in one query, mutates them in
Python, and commits once at the end of the sweep. ``heartbeat_ping`` runs in
the API process with its own session and commits ``last_ping_at``/
``status='up'`` (plus the auto-resolve of any open incident). When a ping
lands in that window the worker's in-memory copy is stale, and because
SQLAlchemy only emits the columns whose in-memory value differs from the
loaded snapshot, the commit flushes a column-scoped
``UPDATE heartbeats SET status='down' WHERE heartbeats.id = ?``: the ping's
fresh ``last_ping_at`` survives while its ``status='up'`` is clobbered. The
open-incident dedupe is defeated the same way — the ping resolved the
incident before the worker's dedupe query ran, so the worker opens a second
one for a job that just reported healthy.

The tests below force the interleaving deterministically instead of racing
two processes (see ``_race_a_ping``, and the SQLite note in
``test_issue155_postmortem_upsert_race.py``): they wrap the selection helper
so a real, committed ping lands between the selection and the transition.
All three fail against the unfixed head.
"""
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app import worker
from app.core.database import AsyncSessionLocal
from app.models import Heartbeat, Incident


async def _create_heartbeat(client, name="Nightly backup", **kwargs):
    resp = await client.post("/api/v1/heartbeats", json={"name": name, **kwargs})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _set_last_ping(heartbeat_id: int, when: datetime) -> None:
    """Push a heartbeat's last ping into the past (naive UTC — SQLite strips tz)."""
    async with AsyncSessionLocal() as db:
        hb = await db.get(Heartbeat, heartbeat_id)
        hb.last_ping_at = when.replace(tzinfo=None)
        await db.commit()


async def _get_row(heartbeat_id: int) -> tuple[str, datetime | None]:
    """Read the committed ``(status, last_ping_at)`` in a fresh session."""
    async with AsyncSessionLocal() as db:
        row = (
            await db.execute(
                select(Heartbeat.status, Heartbeat.last_ping_at).where(
                    Heartbeat.id == heartbeat_id
                )
            )
        ).first()
        return row[0], row[1]


async def _get_incidents(heartbeat_id: int) -> list[Incident]:
    async with AsyncSessionLocal() as db:
        return list(
            (
                await db.scalars(
                    select(Incident).where(Incident.heartbeat_id == heartbeat_id)
                )
            ).all()
        )


def _race_a_ping(monkeypatch, client, token, heartbeat_id, landed: dict) -> None:
    """Commit a real ping between the worker's selection and its transition.

    ``_overdue_heartbeats`` is the seam: everything it returns has already
    been loaded into the scan's identity map, so a ping committed after this
    point leaves those objects stale exactly as a live cron race would. The
    ping goes through the public endpoint rather than a hand-written UPDATE,
    so the test also exercises the auto-resolve that defeats the dedupe.
    """
    real = worker._overdue_heartbeats

    async def racing(db, now):
        selected = await real(db, now)
        resp = await client.get(f"/api/v1/ping/{token}")
        assert resp.status_code == 200, resp.text
        landed["status"], landed["last_ping_at"] = await _get_row(heartbeat_id)
        return selected

    monkeypatch.setattr(worker, "_overdue_heartbeats", racing)


async def test_ping_landing_mid_scan_is_not_clobbered(auth_client, monkeypatch):
    """A check-in that lands after selection must win, not be overwritten."""
    hb = await _create_heartbeat(
        auth_client,
        name="Racing job",
        expected_interval_seconds=3600,
        grace_seconds=60,
    )
    stale_baseline = datetime.now(UTC) - timedelta(hours=2)
    await _set_last_ping(hb["id"], stale_baseline)

    landed: dict = {}
    _race_a_ping(monkeypatch, auth_client, hb["token"], hb["id"], landed)

    async with AsyncSessionLocal() as db:
        results = await worker.check_heartbeats(db)

    # The job reported healthy mid-scan: no outage was ever owed.
    assert results == []
    status, last_ping_at = await _get_row(hb["id"])
    # Unfixed: the loaded copy still said 'pending', so the end-of-sweep flush
    # emitted ``UPDATE heartbeats SET status='down'`` and clobbered the ping.
    assert status == "up", f"the ping's status was clobbered to {status!r}"
    # The ping's own write is what survives, and it is the fresh one.
    assert last_ping_at == landed["last_ping_at"]
    assert last_ping_at > stale_baseline.replace(tzinfo=None)
    # No incident, and no derived event, for a job that just checked in.
    assert await _get_incidents(hb["id"]) == []


async def test_ping_landing_mid_scan_does_not_duplicate_a_resolved_incident(
    auth_client, monkeypatch
):
    """The incident the ping auto-resolved must not be re-opened by the scan."""
    hb = await _create_heartbeat(
        auth_client,
        name="Recurring job",
        expected_interval_seconds=3600,
        grace_seconds=60,
    )
    await _set_last_ping(hb["id"], datetime.now(UTC) - timedelta(hours=5))

    async with AsyncSessionLocal() as db:
        first = await worker.check_heartbeats(db)
    assert [org_id for org_id, _ in first] == [hb["org_id"]]
    assert (await _get_row(hb["id"]))[0] == "down"
    incidents = await _get_incidents(hb["id"])
    assert len(incidents) == 1
    assert incidents[0].status == "investigating"

    # Second sweep: still overdue, so it is selected again — and this time the
    # cron reports healthy in the gap between selection and transition.
    landed: dict = {}
    _race_a_ping(monkeypatch, auth_client, hb["token"], hb["id"], landed)

    async with AsyncSessionLocal() as db:
        second = await worker.check_heartbeats(db)

    # Unfixed: the ping resolved the only open incident, so the dedupe finds
    # nothing and a second incident opens for a job that just recovered.
    assert second == []
    incidents = await _get_incidents(hb["id"])
    assert len(incidents) == 1, f"a duplicate incident was opened: {len(incidents)}"
    assert incidents[0].status == "resolved"
    status, last_ping_at = await _get_row(hb["id"])
    assert status == "up", f"the ping's status was clobbered to {status!r}"
    assert last_ping_at == landed["last_ping_at"]


async def test_race_guard_leaves_other_overdue_heartbeats_alone(
    auth_client, monkeypatch
):
    """Skipping a raced row must not disturb the rest of the sweep."""
    raced = await _create_heartbeat(
        auth_client,
        name="Racing job",
        expected_interval_seconds=3600,
        grace_seconds=60,
    )
    stale = await _create_heartbeat(
        auth_client,
        name="Genuinely stale job",
        expected_interval_seconds=3600,
        grace_seconds=60,
    )
    cutoff = datetime.now(UTC) - timedelta(hours=2)
    await _set_last_ping(raced["id"], cutoff)
    await _set_last_ping(stale["id"], cutoff)

    landed: dict = {}
    _race_a_ping(monkeypatch, auth_client, raced["token"], raced["id"], landed)

    async with AsyncSessionLocal() as db:
        results = await worker.check_heartbeats(db)

    assert [org_id for org_id, _ in results] == [raced["org_id"]]
    events = results[0][1]
    assert [name for name, _ in events.live_events] == [
        "heartbeat.down",
        "incident.opened",
    ]
    assert events.live_events[0][1]["heartbeat"]["id"] == stale["id"]

    raced_status, raced_ping = await _get_row(raced["id"])
    assert raced_status == "up"
    assert raced_ping == landed["last_ping_at"]
    assert (await _get_row(stale["id"]))[0] == "down"

    assert await _get_incidents(raced["id"]) == []
    stale_incidents = await _get_incidents(stale["id"])
    assert len(stale_incidents) == 1
    assert stale_incidents[0].heartbeat_id == stale["id"]
