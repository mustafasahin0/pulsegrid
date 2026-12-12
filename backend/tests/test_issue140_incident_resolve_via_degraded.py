"""Regression tests for #140: an incident opened on down never auto-resolves
when the monitor recovers via ``degraded``.

``apply_check_results`` captures ``previous_status`` from
``monitor.last_status`` and then overwrites ``monitor.last_status`` with the
new aggregate status on EVERY cycle. Incident lifecycle used to react only to
a direct down->up transition, so two sequences left an incident open forever
while the monitor was healthy — escalating, paging, and skewing MTTR for an
outage that had already ended:

* down -> degraded -> up: the degraded cycle overwrites ``last_status``
  without touching the open incident (degraded neither opens nor resolves
  one), so the up cycle sees ``previous_status == "degraded"`` and the old
  resolve gate (``previous_status == "down"``) never fires again;
* down -> recovery swallowed by a maintenance window -> up (the second
  trigger recorded in #140's comments): during the window ``suppressed``
  skips the resolve, but ``last_status`` is still overwritten to "up", so
  every post-window up cycle sees ``previous_status == "up"``.

The fix resolves an open worker-opened incident whenever the aggregate is up,
regardless of the previous cycle. These tests pin both triggers, keep
``degraded`` outside the incident lifecycle entirely, and — because this is an
alerting path where the original defect is *under*-delivery — prove the fix
cannot flip into *over*-delivery: a still-down monitor keeps its incident
open, and an operator-declared incident is never silently closed by an
unrelated healthy check.
"""
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app import worker
from app.core.database import AsyncSessionLocal
from app.models import CheckResult, Incident, IncidentUpdate, Monitor

# A distinct, monotonically increasing stamp per cycle:
# ``_consecutive_down_cycles`` groups recent rows on distinct ``checked_at``
# values, so reusing one stamp would collapse several cycles into one.
_BASE = datetime.now(UTC) - timedelta(minutes=10)

_AUTO_RESOLVE_MESSAGE = "Monitor recovered; incident auto-resolved."


def _at(minutes: int) -> datetime:
    return _BASE + timedelta(minutes=minutes)


async def _create_monitor(auth_client, name: str) -> dict:
    resp = await auth_client.post(
        "/api/v1/monitors",
        json={
            "name": name,
            "url": f"https://{name.lower().replace(' ', '-')}.test/health",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _run_cycle(monitor_id: int, status: str, minute: int):
    """One synthetic cycle straight through the worker (no HTTP involved)."""
    async with AsyncSessionLocal() as db:
        monitor = await db.get(Monitor, monitor_id)
        result = CheckResult(
            monitor_id=monitor_id,
            status=status,
            latency_ms=10,
            error_message="connection refused" if status == "down" else None,
            checked_at=_at(minute),
        )
        events = await worker.apply_check_results(db, monitor, [result])
        await db.commit()
        return events


async def _incidents(monitor_id: int) -> list[Incident]:
    async with AsyncSessionLocal() as db:
        return list(
            (await db.scalars(select(Incident).where(
                Incident.monitor_id == monitor_id
            ))).all()
        )


async def _auto_resolve_count(monitor_id: int) -> int:
    async with AsyncSessionLocal() as db:
        rows = (
            await db.execute(
                select(IncidentUpdate.message)
                .join(Incident, Incident.id == IncidentUpdate.incident_id)
                .where(Incident.monitor_id == monitor_id)
            )
        ).all()
    return sum(1 for (message,) in rows if message == _AUTO_RESOLVE_MESSAGE)


def _lifecycle(events) -> list[str]:
    return [name for name, _ in events.webhook_events if name.startswith("incident.")]


# --- The reported bug: recovery through a degraded cycle -------------------------


async def test_incident_resolves_after_degraded_recovery(auth_client):
    """#140's sequence: down -> degraded -> up must auto-resolve the incident."""
    monitor = await _create_monitor(auth_client, "Degraded Recovery")

    down = await _run_cycle(monitor["id"], "down", 0)
    assert "incident.opened" in _lifecycle(down)
    opened = await _incidents(monitor["id"])
    assert len(opened) == 1
    assert opened[0].status == "investigating"
    assert opened[0].resolved_at is None

    # A slow-but-healthy cycle: degraded neither opens nor resolves.
    degraded = await _run_cycle(monitor["id"], "degraded", 1)
    assert _lifecycle(degraded) == []
    assert (await _incidents(monitor["id"]))[0].status == "investigating"

    # The monitor is healthy again, but previous_status is now "degraded"
    # rather than "down" — exactly the transition the old gate required.
    up = await _run_cycle(monitor["id"], "up", 2)

    resolved = await _incidents(monitor["id"])
    assert len(resolved) == 1, "recovery must not stack a second incident"
    assert resolved[0].status == "resolved", (
        "incident stuck open: previous_status was 'degraded', so the old "
        "'previous_status == down' resolve gate never fired"
    )
    assert resolved[0].resolved_at is not None
    assert await _auto_resolve_count(monitor["id"]) == 1
    assert _lifecycle(up) == ["incident.resolved"]
    assert any(name == "incident.resolved" for name, _ in up.live_events)


async def test_plain_down_up_transition_is_unchanged(auth_client):
    """The historical direct transition keeps its exact event shape."""
    monitor = await _create_monitor(auth_client, "Direct Recovery")

    down = await _run_cycle(monitor["id"], "down", 0)
    assert "incident.opened" in _lifecycle(down)

    up = await _run_cycle(monitor["id"], "up", 1)
    assert [name for name, _ in up.webhook_events] == [
        "incident.resolved",
        "check.status_changed",
    ]
    rows = await _incidents(monitor["id"])
    assert rows[0].status == "resolved"
    assert rows[0].resolved_at is not None


# --- The second trigger from #140's comments: a maintenance window ---------------


async def test_incident_resolves_after_window_swallows_recovery(auth_client):
    """A window that swallows the up cycle must not strand the incident."""
    monitor = await _create_monitor(auth_client, "Window Recovery")

    await _run_cycle(monitor["id"], "down", 0)
    opened = await _incidents(monitor["id"])
    assert len(opened) == 1
    assert opened[0].status == "investigating"

    now = datetime.now(UTC)
    window = await auth_client.post(
        "/api/v1/maintenance-windows",
        json={
            "title": "Failover drill",
            "monitor_id": monitor["id"],
            "starts_at": (now - timedelta(hours=1)).isoformat(),
            "ends_at": (now + timedelta(hours=1)).isoformat(),
        },
    )
    assert window.status_code == 201, window.text

    # The monitor recovers DURING the window: suppression skips the resolve,
    # but ``last_status`` is overwritten to "up" regardless.
    during = await _run_cycle(monitor["id"], "up", 1)
    assert _lifecycle(during) == []
    assert (await _incidents(monitor["id"]))[0].status == "investigating"

    # The window ends. Every later up cycle now sees previous_status == "up",
    # which the old gate also refused to resolve on.
    ended = await auth_client.delete(
        f"/api/v1/maintenance-windows/{window.json()['id']}"
    )
    assert ended.status_code < 300, ended.text

    up = await _run_cycle(monitor["id"], "up", 2)

    resolved = await _incidents(monitor["id"])
    assert len(resolved) == 1
    assert resolved[0].status == "resolved", (
        "incident stranded open after the window ended: previous_status was "
        "'up', so the old resolve gate never fired"
    )
    assert resolved[0].resolved_at is not None
    assert _lifecycle(up) == ["incident.resolved"]


# --- Over-resolution guards (this is an alerting path) ---------------------------


async def test_still_down_monitor_keeps_its_incident_open(auth_client):
    """Recovery is only ever recorded for a monitor that just checked healthy."""
    monitor = await _create_monitor(auth_client, "Still Down")

    await _run_cycle(monitor["id"], "down", 0)
    await _run_cycle(monitor["id"], "down", 1)
    up = await _run_cycle(monitor["id"], "down", 2)

    rows = await _incidents(monitor["id"])
    assert len(rows) == 1
    assert rows[0].status == "investigating"
    assert rows[0].resolved_at is None
    assert _lifecycle(up) == []


async def test_manual_incident_survives_an_unrelated_up_cycle(auth_client):
    """An operator-declared incident must not be silently auto-closed."""
    monitor = await _create_monitor(auth_client, "Manual Stays")

    # Healthy monitor with no worker incident: previous_status becomes "up".
    await _run_cycle(monitor["id"], "up", 0)

    created = await auth_client.post(
        "/api/v1/incidents",
        json={
            "monitor_id": monitor["id"],
            "title": "Payment provider outage (declared manually)",
            "severity": "critical",
        },
    )
    assert created.status_code == 201, created.text

    # The next automated check is also up. It must NOT close the operator's
    # incident — that would drop a real declared outage.
    await _run_cycle(monitor["id"], "up", 1)

    rows = await _incidents(monitor["id"])
    assert len(rows) == 1
    assert rows[0].status == "investigating"
    assert rows[0].resolved_at is None
    assert await _auto_resolve_count(monitor["id"]) == 0


async def test_ssl_incident_is_not_resolved_by_a_down_up_cycle(auth_client):
    """SSL warnings stay owned by ``_apply_ssl_warning`` (no resolve/reopen churn)."""
    monitor = await _create_monitor(auth_client, "SSL Owner")
    await _run_cycle(monitor["id"], "down", 0)

    async with AsyncSessionLocal() as db:
        row = await db.get(Monitor, monitor["id"])
        row.ssl_expiry_warn_days = 30
        await db.commit()

    async def _up_cycle(minute: int):
        async with AsyncSessionLocal() as db:
            row = await db.get(Monitor, monitor["id"])
            result = CheckResult(
                monitor_id=monitor["id"],
                status="up",
                latency_ms=10,
                ssl_expiry_days=5,
                checked_at=_at(minute),
            )
            events = await worker.apply_check_results(db, row, [result])
            await db.commit()
            return events

    # First up cycle: the down incident resolves and the TLS warning opens.
    await _up_cycle(1)
    titles = sorted(i.title for i in await _incidents(monitor["id"]))
    assert titles == [
        "SSL Owner is down",
        "SSL Owner: SSL certificate expiring soon",
    ]
    down_rows = [
        i for i in await _incidents(monitor["id"]) if i.title == "SSL Owner is down"
    ]
    assert down_rows[0].status == "resolved"

    # Second up cycle, certificate still expiring: the TLS warning must stay
    # open. The auto-resolve query excludes it by title — otherwise every
    # healthy cycle would resolve and immediately re-open it.
    second = await _up_cycle(2)
    ssl_rows = [
        i
        for i in await _incidents(monitor["id"])
        if i.title == "SSL Owner: SSL certificate expiring soon"
    ]
    assert len(ssl_rows) == 1
    assert ssl_rows[0].status == "investigating"
    assert _lifecycle(second) == []


async def test_steady_healthy_cycle_emits_no_webhook_events(auth_client):
    """Broadening the branch must not spam ``check.status_changed`` per cycle."""
    monitor = await _create_monitor(auth_client, "Steady Up")

    await _run_cycle(monitor["id"], "up", 0)
    second = await _run_cycle(monitor["id"], "up", 1)
    third = await _run_cycle(monitor["id"], "up", 2)

    assert second.webhook_events == []
    assert third.webhook_events == []
    assert await _incidents(monitor["id"]) == []


async def test_degraded_alone_neither_opens_nor_resolves(auth_client):
    """#140 keeps ``degraded`` outside the incident lifecycle entirely."""
    monitor = await _create_monitor(auth_client, "Degraded Only")

    events = await _run_cycle(monitor["id"], "degraded", 0)
    assert await _incidents(monitor["id"]) == []
    assert _lifecycle(events) == []

    # And a degraded cycle after an open incident does not resolve it either.
    await _run_cycle(monitor["id"], "down", 1)
    after = await _run_cycle(monitor["id"], "degraded", 2)
    rows = await _incidents(monitor["id"])
    assert len(rows) == 1
    assert rows[0].status == "investigating"
    assert rows[0].resolved_at is None
    assert _lifecycle(after) == []
