"""Regression tests for #82: concurrent applies open duplicate incidents.

``apply_check_results`` — the shared convergence point of the check-now API,
the worker cycle and probe-agent result posts — opened a monitor incident
with a bare check-then-insert (SELECT "no open incident" → INSERT) and no
row lock or DB uniqueness backstop. On PostgreSQL (READ COMMITTED) two
concurrent applies for the same down monitor could each read "no open
incident" and then both insert: duplicate incidents, duplicate
pages/webhooks/subscriber fan-out and potentially double-fired remediation.

The fix serialises check application per monitor:

1. ``SELECT ... FOR UPDATE`` on the Monitor row at the top of
   ``apply_check_results``, held for the caller's transaction — a real row
   lock on PostgreSQL (the production engine); SQLAlchemy's SQLite dialect
   compiles it to a plain SELECT. The HTTP checks run before the call and
   both entry points commit right after it returns, so the lock is never
   held across network I/O.
2. A post-flush re-check safety net: when a competitor's open incident
   appeared between the check and the flush, the just-inserted incident is
   deleted and the apply stands down (no recurrence fingerprint, no update
   note, no opened events) — what catches a concurrent commit on engines
   without row locks. Same pattern as #78's quota re-count.

The suite runs on in-memory SQLite (tests/conftest.py), where ``FOR UPDATE``
is a no-op, so the race is reproduced deterministically with the
seam-injection pattern from test_issue78_monitor_quota_race.py: a patched
``_consecutive_down_cycles`` — it runs after the open-incident SELECT and
before the INSERT — commits a competitor open incident through the session,
exactly how a committed competitor appears to a lock-less re-check. The
``FOR UPDATE`` lock itself (the PostgreSQL-only mechanism) is guarded by a
statement-recording test through the check-now entry point.
"""
import socket
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import worker
from app.core.database import AsyncSessionLocal
from app.models import CheckResult, Incident, IncidentUpdate, Monitor

NOW = datetime.now(UTC)


def _is_monitor_row_lock(stmt) -> bool:
    """True for the ``SELECT monitors.id ... FOR UPDATE`` apply lock."""
    return getattr(stmt, "_for_update_arg", None) is not None


def _record_execute_statements(monkeypatch):
    """Record every statement passed to ``AsyncSession.execute``.

    ``db.scalar`` / ``db.scalars`` bypass ``AsyncSession.execute`` (they run
    through ``sync_session``), so this captures the apply lock — which is
    issued via ``db.execute`` — without touching any other query, and the
    original behaviour is preserved. Returns the list to inspect.
    """
    recorded: list = []
    real_execute = AsyncSession.execute

    async def recording_execute(self, statement, *args, **kwargs):
        recorded.append(statement)
        return await real_execute(self, statement, *args, **kwargs)

    monkeypatch.setattr(AsyncSession, "execute", recording_execute)
    return recorded


def _closed_port() -> int:
    """A TCP port nothing is listening on — an instant connection refused."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    return port


def _down_result(monitor_id: int) -> CheckResult:
    """One synthetic down cycle, straight through the worker (no HTTP)."""
    return CheckResult(
        monitor_id=monitor_id,
        status="down",
        latency_ms=10,
        error_message="connection refused",
        checked_at=NOW,
    )


async def _create_monitor(auth_client, name: str = "Racy", **extra) -> int:
    resp = await auth_client.post(
        "/api/v1/monitors",
        json={"name": name, "url": "https://racy.test.io/health", **extra},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def _open_incidents(monitor_id: int) -> list[Incident]:
    async with AsyncSessionLocal() as db:
        return list(
            (
                await db.scalars(
                    select(Incident).where(
                        Incident.monitor_id == monitor_id,
                        Incident.status != "resolved",
                    )
                )
            ).all()
        )


async def _incident_notes(monitor_id: int) -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(
            select(func.count())
            .select_from(IncidentUpdate)
            .join(Incident, IncidentUpdate.incident_id == Incident.id)
            .where(Incident.monitor_id == monitor_id)
        )


async def _stored_results(monitor_id: int) -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(
            select(func.count())
            .select_from(CheckResult)
            .where(CheckResult.monitor_id == monitor_id)
        )


def _competitor_racing_cycles(real_cycles, title: str, fired: list[bool]):
    """Build a ``_consecutive_down_cycles`` stand-in for the race window.

    The first call commits a competitor open incident (with its automated
    note) through the passed session — after the open-incident SELECT,
    before the INSERT — then delegates to the real function. ``fired`` records
    that the seam ran, so a test can tell "no duplicate" from "never raced".
    """

    async def racing_cycles(db, monitor):
        if not fired[0]:
            fired[0] = True
            competitor = Incident(
                org_id=monitor.org_id,
                monitor_id=monitor.id,
                title=title,
                severity="major",
                status="investigating",
                started_at=NOW,
            )
            db.add(competitor)
            await db.flush()
            db.add(
                IncidentUpdate(
                    incident_id=competitor.id,
                    message="Automated check detected DOWN: connection refused",
                    status="investigating",
                )
            )
            # The check results staged above are committed early by this —
            # they would be committed at the end of the apply anyway — and
            # the competitor row becomes visible to the post-flush re-check
            # exactly as a committed competitor would be on a lock-less
            # engine.
            await db.commit()
        return await real_cycles(db, monitor)

    return racing_cycles


# --------------------------------------------------------------------------
# Core safety net — the racy apply stands down (worker-style direct call)
# --------------------------------------------------------------------------


async def test_competitor_open_incident_blocks_duplicate(auth_client, monkeypatch):
    """A competitor committing an open incident between the open-incident
    SELECT and the INSERT must not stack a duplicate: the racy apply deletes
    its own incident and emits no opened events, so alerts, webhooks,
    subscriber fan-out and remediation fire exactly once (from the winner).

    On the buggy code (no safety net) this apply would insert a second
    incident, add a second note and emit ``incident.opened`` +
    ``check.status_changed`` webhook events.
    """
    monitor_id = await _create_monitor(auth_client)
    real_cycles = worker._consecutive_down_cycles
    fired = [False]
    monkeypatch.setattr(
        worker,
        "_consecutive_down_cycles",
        _competitor_racing_cycles(real_cycles, "competitor opened this", fired),
    )

    async with AsyncSessionLocal() as db:
        monitor = await db.get(Monitor, monitor_id)
        events = await worker.apply_check_results(
            db, monitor, [_down_result(monitor_id)]
        )
        await db.commit()

    assert fired[0], "race seam never fired"
    incidents = await _open_incidents(monitor_id)
    assert len(incidents) == 1, [i.title for i in incidents]
    assert incidents[0].title == "competitor opened this"
    # The loser stands down: no opened events, so nothing is double-dispatched.
    webhook_names = [name for name, _ in events.webhook_events]
    assert "incident.opened" not in webhook_names
    assert "check.status_changed" not in webhook_names
    # Standing down is not a loss: the check cycle still recorded, and the
    # only incident note is the winner's.
    assert await _stored_results(monitor_id) == 1
    assert await _incident_notes(monitor_id) == 1


async def test_single_apply_still_opens_with_events(auth_client):
    """Control: with no competitor the normal open path is unchanged — one
    incident, one automated note, and the opened + status_changed webhook
    events fire. The safety net must not false-fire here.
    """
    monitor_id = await _create_monitor(auth_client)
    async with AsyncSessionLocal() as db:
        monitor = await db.get(Monitor, monitor_id)
        events = await worker.apply_check_results(
            db, monitor, [_down_result(monitor_id)]
        )
        await db.commit()

    incidents = await _open_incidents(monitor_id)
    assert len(incidents) == 1
    assert incidents[0].title == "Racy is down"
    assert await _incident_notes(monitor_id) == 1
    webhook_names = [name for name, _ in events.webhook_events]
    assert "incident.opened" in webhook_names
    assert "check.status_changed" in webhook_names


# --------------------------------------------------------------------------
# The PostgreSQL mechanism — the row lock, asserted at the statement level
# --------------------------------------------------------------------------


async def test_check_now_takes_monitor_row_lock(auth_client, monkeypatch):
    """The check-now entry point named in the issue issues the ``FOR
    UPDATE`` Monitor-row lock that serialises incident opening on
    PostgreSQL. The lock is a no-op on the SQLite test engine, so it is
    asserted here at the statement level — same technique as #78's
    ``test_create_takes_org_row_lock``.
    """
    monitor_id = await _create_monitor(
        auth_client,
        name="Locked DB",
        url=f"127.0.0.1:{_closed_port()}",
        monitor_type="tcp",
    )
    recorded = _record_execute_statements(monkeypatch)
    resp = await auth_client.post(f"/api/v1/monitors/{monitor_id}/check-now")
    assert resp.status_code == 200, resp.text
    assert any(_is_monitor_row_lock(s) for s in recorded), (
        "check-now did not take the FOR UPDATE monitor-row lock"
    )


# --------------------------------------------------------------------------
# End to end — the issue's repro through the check-now API
# --------------------------------------------------------------------------


async def test_check_now_race_leaves_exactly_one_incident(auth_client, monkeypatch):
    """The issue's repro end to end: a check-now apply racing a concurrent
    (worker-side) apply for a down monitor leaves exactly one open incident
    and one dispatch — the loser stands down instead of stacking a duplicate
    incident, note and ``incident.opened`` / ``check.status_changed`` events.
    """
    monitor_id = await _create_monitor(
        auth_client,
        name="Race DB",
        url=f"127.0.0.1:{_closed_port()}",
        monitor_type="tcp",
    )
    real_cycles = worker._consecutive_down_cycles
    fired = [False]
    monkeypatch.setattr(
        worker,
        "_consecutive_down_cycles",
        _competitor_racing_cycles(real_cycles, "worker opened this", fired),
    )

    checked = await auth_client.post(f"/api/v1/monitors/{monitor_id}/check-now")
    assert checked.status_code == 200, checked.text
    assert checked.json()["status"] == "down"
    assert fired[0], "race seam never fired"

    incidents = await _open_incidents(monitor_id)
    assert len(incidents) == 1, [i.title for i in incidents]
    assert incidents[0].title == "worker opened this"
    # Exactly one note across the race: the winner's own — the loser added
    # none, so a single alert/webhook dispatch stands.
    assert await _incident_notes(monitor_id) == 1
