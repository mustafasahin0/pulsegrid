"""Regression tests for #142: renaming a monitor must not strand, duplicate or
mask its SSL expiry warning incident.

``ssl_incident_title`` built the warning's title from the MUTABLE monitor name
and every lifecycle query for that incident then matched on the exact title.
``PATCH /monitors/{id}`` renames without touching incidents, so a rename while
a warning was open produced, at the merge-base:

* a SECOND warning — the next check's dedupe looked for the new name's title,
  found nothing, and opened another (``test_rename_does_not_stack_a_second_
  ssl_warning``);
* a warning that never auto-resolved — the renewal branch matched only the new
  name's title, so the row created under the old name stayed open forever,
  escalating and skewing MTTR (``test_renamed_ssl_warning_still_auto_resolves_
  on_renewal``);
* a masked page — the stale row still satisfied the down-incident bookkeeping's
  "an incident is already open" test, so a subsequent genuine down cycle opened
  nothing (``test_renamed_ssl_warning_does_not_mask_a_genuine_down``);
* and, on a down->up recovery, the stale row was closed by the resolve branch
  carrying ``"Monitor recovered; incident auto-resolved."`` — treated as the
  monitor's down incident (``test_recovery_cycle_does_not_resolve_the_stranded_
  warning_as_a_down``). That fourth harm is NARROWER than #142's body claims:
  Issue #140 added a ``previous_status != "down"`` guard that pins that branch
  to the worker's own ``"<name> is down"`` title, so a steady-healthy or
  degraded recovery no longer touches the stale row. It still fires on a real
  down->up transition, and it is now permanent rather than accidental — the
  guard that used to sweep it up is gone.

The fix makes ``Incident.kind`` the identity and leaves the title as display
text. Two properties beyond "the rename is handled" are worth pinning here,
because this is an alerting path where the original defect is *under*-delivery:

* an operator-declared incident whose title merely LOOKS like the warning must
  not be mistaken for it — ``POST /incidents`` accepts any title, and a
  title-shape match would let the renewal branch resolve a human's declaration
  on the monitor's behalf
  (``test_operator_lookalike_incident_is_never_resolved_by_the_worker``);
* nothing here may resolve/reopen churn: a warning that stays below threshold
  keeps its single row open across cycles.

Every test identifies the warning by its title SUFFIX, never by a full title
and never by the ``kind`` marker the fix introduces, so this file runs — and
fails — unchanged at the merge-base as well as at the fixed head. That is the
mutation proof that these assertions have teeth.
"""
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app import worker
from app.core.database import AsyncSessionLocal
from app.models import CheckResult, Incident, IncidentUpdate, Monitor

# A distinct, monotonically increasing stamp per cycle:
# ``_consecutive_down_cycles`` groups recent rows on distinct ``checked_at``
# values, so reusing one stamp would collapse several cycles into one.
_BASE = datetime.now(UTC) - timedelta(minutes=20)

#: The worker's SSL warning title shape. A suffix, not a full title, so the
#: tests can find the warning the same way before and after the fix.
_SSL_TITLE_SUFFIX = ": SSL certificate expiring soon"

_AUTO_RESOLVE_MESSAGE = "Monitor recovered; incident auto-resolved."


def _at(minutes: int) -> datetime:
    return _BASE + timedelta(minutes=minutes)


def _is_ssl_warning(incident: Incident) -> bool:
    return incident.title.endswith(_SSL_TITLE_SUFFIX)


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


async def _rename(auth_client, monitor_id: int, new_name: str) -> dict:
    """The user action at the centre of #142: a plain name PATCH."""
    resp = await auth_client.patch(
        f"/api/v1/monitors/{monitor_id}", json={"name": new_name}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["name"] == new_name
    return resp.json()


async def _cycle(
    monitor_id: int,
    status: str,
    minute: int,
    ssl_expiry_days: int | None = None,
):
    """One synthetic cycle straight through the worker (no HTTP involved)."""
    async with AsyncSessionLocal() as db:
        monitor = await db.get(Monitor, monitor_id)
        result = CheckResult(
            monitor_id=monitor_id,
            status=status,
            latency_ms=10,
            error_message="connection refused" if status == "down" else None,
            ssl_expiry_days=ssl_expiry_days,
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


def _ssl_warnings(rows: list[Incident]) -> list[Incident]:
    return [i for i in rows if _is_ssl_warning(i)]


def _open_ssl_warnings(rows: list[Incident]) -> list[Incident]:
    return [i for i in _ssl_warnings(rows) if i.status != "resolved"]


def _titles(rows: list[Incident]) -> list[tuple[str, str]]:
    return [(i.title, i.status) for i in rows]


async def _auto_resolved_ids(monitor_id: int) -> set[int]:
    """Ids closed by the worker's recovery branch (its own resolve message)."""
    async with AsyncSessionLocal() as db:
        rows = (
            await db.execute(
                select(IncidentUpdate.incident_id)
                .join(Incident, Incident.id == IncidentUpdate.incident_id)
                .where(
                    Incident.monitor_id == monitor_id,
                    IncidentUpdate.message == _AUTO_RESOLVE_MESSAGE,
                )
            )
        ).all()
    return {incident_id for (incident_id,) in rows}


# --- Harm 1: the rename stacks a second warning ----------------------------------


async def test_rename_does_not_stack_a_second_ssl_warning(auth_client):
    """One warning per monitor, across a rename, however many cycles follow."""
    monitor = await _create_monitor(auth_client, "Alpha Site")

    await _cycle(monitor["id"], "up", 0, ssl_expiry_days=5)
    before = _open_ssl_warnings(await _incidents(monitor["id"]))
    assert len(before) == 1, f"precondition: exactly one warning open: {_titles(before)}"

    await _rename(auth_client, monitor["id"], "Beta Site")

    # The certificate is still inside the warning window, so the worker keeps
    # tracking the same warning on every later cycle.
    await _cycle(monitor["id"], "up", 1, ssl_expiry_days=5)
    await _cycle(monitor["id"], "up", 2, ssl_expiry_days=4)

    rows = await _incidents(monitor["id"])
    assert len(_open_ssl_warnings(rows)) == 1, (
        "the rename stranded the warning: the dedupe query built its title from "
        "the NEW name, found nothing, and stacked a second warning beside it. "
        f"rows={_titles(rows)}"
    )


# --- Harm 1b: the stranded warning never auto-resolves ---------------------------


async def test_renamed_ssl_warning_still_auto_resolves_on_renewal(auth_client):
    """Renewal must close the warning even though its title is now stale."""
    monitor = await _create_monitor(auth_client, "Gamma Site")

    await _cycle(monitor["id"], "up", 0, ssl_expiry_days=5)
    await _rename(auth_client, monitor["id"], "Delta Site")

    # Certificate renewed: validity climbs back past the 14-day default warn.
    await _cycle(monitor["id"], "up", 1, ssl_expiry_days=90)

    rows = await _incidents(monitor["id"])
    assert _open_ssl_warnings(rows) == [], (
        "the warning opened under the old name never auto-resolved: the resolve "
        "branch matched only the new name's title, so it stays open forever, "
        f"escalating and skewing MTTR. rows={_titles(rows)}"
    )


# --- Harm 2: the stranded warning masks a genuine down ---------------------------


async def test_renamed_ssl_warning_does_not_mask_a_genuine_down(auth_client):
    """A down after a rename must still open its own incident."""
    monitor = await _create_monitor(auth_client, "Echo Site")

    await _cycle(monitor["id"], "up", 0, ssl_expiry_days=5)
    await _rename(auth_client, monitor["id"], "Foxtrot Site")

    down = await _cycle(monitor["id"], "down", 1)

    rows = await _incidents(monitor["id"])
    down_rows = [i for i in rows if i.title == "Foxtrot Site is down"]
    assert down_rows, (
        "a genuine down opened no incident: the warning stranded under the old "
        "name still satisfied 'an incident is already open', so the down cycle "
        f"was swallowed. rows={_titles(rows)}"
    )
    assert down_rows[0].status == "investigating"
    assert "incident.opened" in [name for name, _ in down.webhook_events], (
        "the down incident must still dispatch — under-delivery is a missed page"
    )


# --- Harm 3: the recovery cycle closes the warning as if it were a down ---------


async def test_recovery_cycle_does_not_resolve_the_stranded_warning_as_a_down(
    auth_client,
):
    """A down->up recovery must not sweep the warning up as a down incident."""
    monitor = await _create_monitor(auth_client, "Golf Site")

    await _cycle(monitor["id"], "up", 0, ssl_expiry_days=5)
    warning_id = _open_ssl_warnings(await _incidents(monitor["id"]))[0].id
    await _rename(auth_client, monitor["id"], "Hotel Site")

    await _cycle(monitor["id"], "down", 1)
    await _cycle(monitor["id"], "up", 2, ssl_expiry_days=5)

    rows = await _incidents(monitor["id"])
    warning = next(i for i in rows if i.id == warning_id)
    assert warning.status == "investigating", (
        "the recovery cycle auto-resolved the SSL warning as though it were the "
        "monitor's down incident: the resolve branch excluded only the CURRENT "
        f"name's warning title, so the stale row matched it. rows={_titles(rows)}"
    )
    assert warning_id not in await _auto_resolved_ids(monitor["id"]), (
        "the warning must not carry the worker's recovery resolve message"
    )


# --- Precision guard: the marker, not the title shape ----------------------------


async def test_operator_lookalike_incident_is_never_resolved_by_the_worker(
    auth_client,
):
    """The worker must never close an incident it did not open.

    ``POST /incidents`` accepts any title, so identifying the warning by title
    SHAPE (a ``LIKE '%: SSL certificate expiring soon'``) would mistake an
    operator-declared incident for the worker's automated TLS reading — and the
    renewal branch would then resolve a human's declaration on the monitor's
    behalf. Keying on ``Incident.kind`` instead means only incidents the worker
    actually opened from the TLS path carry the marker, so a look-alike is
    invisible to both the dedupe and the resolve.
    """
    monitor = await _create_monitor(auth_client, "India Site")
    resp = await auth_client.post(
        "/api/v1/incidents",
        json={
            "monitor_id": monitor["id"],
            "title": f"India Site{_SSL_TITLE_SUFFIX}",
            "severity": "minor",
        },
    )
    assert resp.status_code == 201, resp.text
    declared_id = resp.json()["id"]

    # Inside the warning window, then renewed: the worker tracks and resolves
    # only its own warning, and never touches the operator's row.
    await _cycle(monitor["id"], "up", 0, ssl_expiry_days=5)
    await _cycle(monitor["id"], "up", 1, ssl_expiry_days=90)

    rows = await _incidents(monitor["id"])
    declared = next(i for i in rows if i.id == declared_id)
    assert declared.status == "investigating", (
        "the worker resolved an operator-declared incident on the monitor's "
        f"behalf: rows={_titles(rows)}"
    )
