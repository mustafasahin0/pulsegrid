"""Regression tests for #280: renaming a monitor mid-incident must not strand
its worker-opened down incident, and must not resolve an operator's look-alike.

``apply_check_results`` opened the down incident with
``title=monitor_down_incident_title(monitor)`` — ``f"{monitor.name} is down"``
— stamped NO ``Incident.kind``, and the #140 auto-resolve guard then matched on
equality with that same title. ``PATCH /monitors/{id}`` renames without touching
incidents, and ``monitor.last_status`` is overwritten on every cycle, so a
rename while a down incident was open produced, at the merge-base:

* an incident that never auto-resolved — recovery does not arrive as a direct
  down->up cycle: a degraded cycle (or a recovery swallowed by a maintenance
  window) sits between the rename and the first up cycle, the guard builds the
  NEW name's title, matches nothing, and every later up cycle repeats the miss
  while the row escalates and skews MTTR;
* a masked page — the stranded row still satisfied the open path's "an incident
  is already open" test, so the monitor's NEXT genuine outage opened no incident
  at all: no ``incident.opened``, no webhook event, no escalation
  (``test_rename_strand_no_longer_masks_the_next_genuine_outage``);
* and a false resolution — that outage's recovery IS a direct down->up cycle, so
  the unguarded branch closed the stranded row, emitting an ``incident.resolved``
  for an outage that never had its own incident.

The fix makes provenance, not title, the identity. ``_worker_opened_down()``
matches a row that carries the ``monitor_down`` marker OR is unmarked but
carries the worker's own timeline note — the second arm covering the pre-fix
backlog with NO new migration and NO backfill — and the title is left as
display text only. Same treatment #142/PR #279 gave the SSL warning path, on
the column that migration already added.

Three properties beyond "the rename is handled" are pinned here, because this is
an alerting path where the original defect is *under*-delivery:

* the open path must still treat a ``monitor_down`` row as "an incident is
  already open". ``_not_ssl_warning()`` was deliberately left unchanged (a
  ``monitor_down`` row is neither NULL nor ``ssl_warning``); these tests are the
  proof that needs no change
  (``test_open_monitor_down_incident_still_blocks_a_duplicate``);
* an operator-declared incident titled exactly ``"<name> is down"`` must NOT be
  auto-resolved by the new kind guard. ``POST /incidents`` accepts any title and
  ``"<name> is down"`` is the most natural one to type, so a title-shape match —
  including a ``LIKE '% is down'`` backfill of the marker — would let the worker
  close a human's declaration on the monitor's behalf. That is a missed page,
  the worst direction here
  (``test_operator_declared_exact_down_title_is_not_auto_resolved``);
* narrowing the guard must not make a declared incident unresolvable forever:
  the unguarded ``previous_status == "down"`` branch still carries no title or
  kind filter, so it still closes one
  (``test_operator_declared_exact_down_title_is_still_resolved_by_a_direct_
  down_up_cycle``).

The behavioural tests identify incidents by TITLE and STATUS, not by the
``kind`` marker, so they run — and fail — unchanged at the merge-base as well
as at the fixed head. That is the mutation proof that these assertions have
teeth. Five tests touch ``kind`` and each says so where it
lives; they split into two kinds, and the split is why none of them can pass
vacuously. Two use it as an INPUT — ``_clear_marker`` simulates a row created
before the fix. Three assert on it as an OUTPUT (the precision guard pinning
``kind is None``, and the duplicate-block and marker/title tests pinning
``kind == "monitor_down"``); no unfixed row can satisfy an output assertion, so
those three fail at the merge-base too. Measured: 6 of the 9 tests in this file
fail with ``worker.py`` reverted to ``origin/main``.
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

#: The worker's own recovery timeline note — the signature of a row the
#: auto-resolve branch closed, as opposed to one an operator closed.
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


async def _rename(auth_client, monitor_id: int, new_name: str) -> dict:
    """The user action at the centre of #280: a plain name PATCH.

    The handler validates the new name is free and records a monitor revision;
    it has no incident awareness, and after this fix it needs none.
    """
    resp = await auth_client.patch(
        f"/api/v1/monitors/{monitor_id}", json={"name": new_name}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["name"] == new_name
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


async def _declare_incident(auth_client, monitor_id: int, title: str) -> dict:
    """An operator-declared incident, exactly as ``POST /incidents`` makes it.

    The endpoint stamps no ``kind``, so this is also how a legacy row looks.
    """
    resp = await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor_id, "title": title, "severity": "major"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _incidents(monitor_id: int) -> list[Incident]:
    async with AsyncSessionLocal() as db:
        return list(
            (await db.scalars(select(Incident).where(
                Incident.monitor_id == monitor_id
            ))).all()
        )


async def _get_incident(incident_id: int) -> Incident:
    async with AsyncSessionLocal() as db:
        return await db.get(Incident, incident_id)


async def _clear_marker(incident_id: int) -> None:
    """Simulate a row created before the fix: same row, no ``kind`` marker.

    Only the marker is touched, so the legacy row stays otherwise identical to
    a worker-produced one — title included — which is exactly the population
    the fix deliberately does NOT repair.
    """
    async with AsyncSessionLocal() as db:
        incident = await db.get(Incident, incident_id)
        incident.kind = None
        await db.commit()


def _open(rows: list[Incident]) -> list[Incident]:
    return [i for i in rows if i.status != "resolved"]


def _titles(rows: list[Incident]) -> list[tuple[str, str]]:
    return [(i.title, i.status) for i in rows]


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


def _lifecycle(events) -> list[str]:
    return [name for name, _ in events.webhook_events if name.startswith("incident.")]


# --- Control: the resolve machinery works, only the rename changes the outcome -----


async def test_control_down_degraded_up_auto_resolves_without_a_rename(auth_client):
    """The issue's control sequence, with no rename in it.

    ``down -> degraded -> up`` already auto-resolved at the merge-base (#140).
    This pin exists so that a failure below can be attributed to the rename and
    not to the resolve machinery: if this test ever fails, the guard is broken
    for everyone, renamed or not.
    """
    monitor = await _create_monitor(auth_client, "Control Site")

    down = await _run_cycle(monitor["id"], "down", 0)
    assert "incident.opened" in _lifecycle(down)

    degraded = await _run_cycle(monitor["id"], "degraded", 1)
    assert _lifecycle(degraded) == []

    up = await _run_cycle(monitor["id"], "up", 2)

    rows = await _incidents(monitor["id"])
    assert len(rows) == 1
    assert rows[0].status == "resolved", (
        f"control failed — the down incident did not resolve even without a "
        f"rename: {_titles(rows)}"
    )
    assert _lifecycle(up) == ["incident.resolved"]


# --- Harm 1 + 2: the rename strands the incident and masks the next outage ---------


async def test_rename_mid_incident_still_auto_resolves_exactly_one_incident(
    auth_client,
):
    """#280's core sequence: down -> rename -> degraded -> up.

    At the merge-base the up cycle's guard compared against the NEW name's
    down title, so the row opened under the OLD name matched nothing and stayed
    open while the monitor was healthy.
    """
    monitor = await _create_monitor(auth_client, "Alpha Site")

    down = await _run_cycle(monitor["id"], "down", 0)
    assert "incident.opened" in _lifecycle(down)
    opened = _open(await _incidents(monitor["id"]))
    assert len(opened) == 1
    assert opened[0].title == "Alpha Site is down"

    await _rename(auth_client, monitor["id"], "Beta Site")

    await _run_cycle(monitor["id"], "degraded", 1)
    up = await _run_cycle(monitor["id"], "up", 2)

    rows = await _incidents(monitor["id"])
    assert len(rows) == 1, "recovery must not stack a second incident"
    assert rows[0].status == "resolved", (
        "the rename stranded the down incident: the resolve guard compared "
        "against the NEW name's title, the row opened under the OLD name "
        "matched nothing, and it stays open while the monitor is healthy — "
        f"escalating and skewing MTTR. rows={_titles(rows)}"
    )
    assert rows[0].resolved_at is not None
    assert rows[0].title == "Alpha Site is down", (
        "the fix must not rewrite history: the row keeps the title it was "
        "opened with, and is found by its marker instead"
    )
    assert await _auto_resolve_count(monitor["id"]) == 1
    assert _lifecycle(up) == ["incident.resolved"], (
        "exactly one resolution event — the stranded row must not also be "
        "closed a second time by a later cycle"
    )


async def test_rename_strand_no_longer_masks_the_next_genuine_outage(auth_client):
    """#280's stage 2: the outage AFTER the rename must still open its own incident.

    This is the severe half of the issue. The stranded row satisfied the open
    path's "an incident is already open" test, so the monitor's next genuine
    outage produced no ``incident.opened``, no webhook event and no escalation —
    a silently untracked outage — and its recovery then mis-resolved the stale
    row, emitting an ``incident.resolved`` for an outage that never had its own
    incident.

    Full sequence: down -> rename -> degraded -> up -> down -> up.
    """
    monitor = await _create_monitor(auth_client, "Gamma Site")

    # Outage 1, interrupted by the rename.
    first = await _run_cycle(monitor["id"], "down", 0)
    assert "incident.opened" in _lifecycle(first)
    await _rename(auth_client, monitor["id"], "Delta Site")
    await _run_cycle(monitor["id"], "degraded", 1)
    await _run_cycle(monitor["id"], "up", 2)
    assert not _open(await _incidents(monitor["id"])), (
        "precondition: outage 1 must be fully closed before outage 2 starts"
    )

    # Outage 2 — the one the stranded row used to swallow.
    second = await _run_cycle(monitor["id"], "down", 3)

    opened_events = [name for name, _ in second.webhook_events]
    assert "incident.opened" in opened_events, (
        "the monitor's next genuine outage opened no incident: the stranded "
        "row from outage 1 still satisfied 'an incident is already open', so "
        "the outage was silently untracked"
    )

    all_rows = await _incidents(monitor["id"])
    assert len(all_rows) == 2, (
        "outage 2 must own its own incident row, not reuse the stranded one. "
        f"rows={_titles(all_rows)}"
    )
    outage2 = _open(all_rows)
    assert len(outage2) == 1
    assert outage2[0].title == "Delta Site is down", (
        "the incident opened for outage 2 must be the worker's own, built from "
        "the monitor's CURRENT name"
    )

    # And its recovery resolves exactly that one — not the stale row.
    third = await _run_cycle(monitor["id"], "up", 4)
    assert _lifecycle(third) == ["incident.resolved"]
    final = await _incidents(monitor["id"])
    assert len(final) == 2
    assert not _open(final), (
        f"both outages must end closed: {_titles(final)}"
    )
    assert await _auto_resolve_count(monitor["id"]) == 2, (
        "exactly two resolutions for exactly two real outages — a third would "
        "be the stranded row being mis-resolved by an outage that never had "
        "its own incident"
    )


# --- Harm 3 (the trap): never resolve an operator's look-alike ---------------------


async def test_operator_declared_exact_down_title_is_not_auto_resolved(auth_client):
    """THE TRAP TEST: ``kind``, not the title shape, is the identity.

    ``POST /incidents`` accepts any title, and ``"<monitor name> is down"`` is
    the most natural thing an operator types into it. At the merge-base that
    declared incident WAS auto-resolved by the title guard on a
    ``degraded -> up`` cycle — the over-resolution #140's comment says it
    prevents. Identifying the worker's incident by a title shape, or by
    backfilling ``kind`` from ``LIKE '% is down'``, would keep that bug (or
    reintroduce it): the worker would close a human's declaration on the
    monitor's behalf, dropping a real declared outage. A missed page is the
    worst direction on an alerting path, so the guard is deliberately narrower
    than the title it replaces for exactly this population.

    ``kind IS NULL`` on its own is NOT the discriminator, and this test would
    be misread if it were taken that way: legacy worker-opened rows are NULL
    too, and they ARE resolved, by the timeline-note arm of
    ``_worker_opened_down()`` (the two legacy tests below pin that). What
    excludes a declaration is the absence of BOTH the marker and the worker's
    own note.
    """
    monitor = await _create_monitor(auth_client, "Echo Site")

    # previous_status becomes "degraded", so the narrowed branch is the one
    # that would act on recovery — not the unguarded down->up branch.
    await _run_cycle(monitor["id"], "degraded", 0)
    declared = await _declare_incident(
        auth_client, monitor["id"], "Echo Site is down"
    )
    assert declared["title"] == "Echo Site is down"

    up = await _run_cycle(monitor["id"], "up", 1)

    row = await _get_incident(declared["id"])
    assert row.status == "investigating", (
        "the worker auto-resolved an operator-DECLARED incident because its "
        "title happened to match the monitor's down-title shape. A human's "
        f"declaration was dropped on the monitor's behalf. rows={_titles(await _incidents(monitor['id']))}"
    )
    assert row.resolved_at is None
    assert declared["id"] not in await _auto_resolved_ids(monitor["id"]), (
        "the declared row must not carry the worker's recovery message"
    )
    assert _lifecycle(up) == [], (
        "no incident.* event may be dispatched for a row the worker does not "
        "own"
    )
    # The reason this holds, pinned explicitly so the test cannot pass for the
    # wrong one: the guard excludes the row because ``kind`` IS NULL, not
    # because of anything about its title.
    assert row.kind is None, (
        "a declared incident must never carry the worker's marker — if this "
        "ever fails, the exclusion above is passing for the wrong reason"
    )


async def test_operator_declared_exact_down_title_is_still_resolved_by_a_direct_down_up_cycle(
    auth_client,
):
    """Narrowing the guard must not make a declared incident unresolvable forever.

    The ``previous_status == "down"`` branch carries no title or kind filter
    (that is #140's historical behaviour, left untouched), so a declared
    look-alike still closes on a real down->up recovery. This is the other half
    of the trap: stricter, yes — but not silent.
    """
    monitor = await _create_monitor(auth_client, "Foxtrot Site")

    declared = await _declare_incident(
        auth_client, monitor["id"], "Foxtrot Site is down"
    )
    await _run_cycle(monitor["id"], "down", 0)
    rows = await _incidents(monitor["id"])
    assert len(rows) == 1, (
        "the down cycle must not stack a second incident beside the declared "
        f"one, which is already open: {_titles(rows)}"
    )
    assert rows[0].id == declared["id"]

    up = await _run_cycle(monitor["id"], "up", 1)

    row = await _get_incident(declared["id"])
    assert row.status == "resolved", (
        "the down->up branch stopped resolving declared incidents entirely — "
        "the narrowing leaked past the guard it was meant to tighten"
    )
    assert row.resolved_at is not None
    assert _lifecycle(up) == ["incident.resolved"]


# --- No-regression pins -----------------------------------------------------------


async def test_open_monitor_down_incident_still_blocks_a_duplicate(auth_client):
    """Consequence 4: ``_not_ssl_warning()`` needed no change, and this proves it.

    The open path counts "an incident is already open" with
    ``_not_ssl_warning()`` — ``kind IS NULL OR kind != 'ssl_warning'``. A
    ``monitor_down`` row satisfies that (it is neither NULL nor the SSL
    marker), so stamping the new marker cannot make the open path *less*
    blocking. If anyone ever narrows that predicate to exclude the new kind,
    down cycles start stacking duplicates.
    """
    monitor = await _create_monitor(auth_client, "Golf Site")

    first = await _run_cycle(monitor["id"], "down", 0)
    assert "incident.opened" in _lifecycle(first)
    assert len(_open(await _incidents(monitor["id"]))) == 1

    # The marker is on the row, and a second down cycle — before and after a
    # rename — must not stack another incident beside it.
    marked = _open(await _incidents(monitor["id"]))[0]
    assert marked.kind == "monitor_down"

    second = await _run_cycle(monitor["id"], "down", 1)
    assert "incident.opened" not in _lifecycle(second)
    assert len(_open(await _incidents(monitor["id"]))) == 1

    await _rename(auth_client, monitor["id"], "Hotel Site")
    third = await _run_cycle(monitor["id"], "down", 2)
    assert "incident.opened" not in _lifecycle(third)
    rows = await _incidents(monitor["id"])
    assert len(rows) == 1, (
        f"the rename let a duplicate down incident stack: {_titles(rows)}"
    )
    assert rows[0].title == "Golf Site is down", (
        "the open incident keeps its original title — the rename neither "
        "rewrites nor re-matches it"
    )


async def test_worker_opened_down_incident_carries_the_marker_and_keeps_its_title(
    auth_client,
):
    """The positive contract: marker stamped, display title unchanged.

    The only test that reads ``kind`` to assert the stamp. Webhooks, dashboards
    and seed data all render ``title``, so the fix must add the marker WITHOUT
    changing the human-readable shape.
    """
    monitor = await _create_monitor(auth_client, "India Site")

    down = await _run_cycle(monitor["id"], "down", 0)
    assert "incident.opened" in _lifecycle(down)

    row = _open(await _incidents(monitor["id"]))[0]
    assert row.kind == "monitor_down"
    assert row.title == "India Site is down"
    assert row.severity == "major"
    assert row.status == "investigating"

    # The dispatched payload still carries the display title, not the marker.
    opened = next(
        payload for name, payload in down.webhook_events if name == "incident.opened"
    )
    assert opened["incident"]["title"] == "India Site is down"
    assert "kind" not in opened["incident"]


async def test_legacy_unmarked_row_is_resolved_name_independently(auth_client):
    """The pre-fix population is covered WITHOUT a title match and WITHOUT a backfill.

    Rows the worker opened before the marker existed are ``kind IS NULL``, and a
    title comparison cannot reach them once the monitor is renamed — the stored
    title is stale, which is exactly #280. ``_worker_opened_down()`` covers them
    through the worker's own timeline note instead, so this row resolves even
    though *both* title-based discriminators would miss it: the marker is absent
    and the title no longer matches the monitor's current name.

    That is the proof the legacy discriminator is name-independent, and it is
    why no migration and no backfill are needed: history does not have to be
    repaired, because nothing guesses at a title shape. A ``LIKE '% is down'``
    backfill would have had to guess, and guessing wrong stamps the marker onto
    an operator's declared outage and auto-resolves a real one.
    """
    monitor = await _create_monitor(auth_client, "Juliet Site")

    down = await _run_cycle(monitor["id"], "down", 0)
    assert "incident.opened" in _lifecycle(down)
    legacy_id = _open(await _incidents(monitor["id"]))[0].id
    await _clear_marker(legacy_id)  # <- the pre-fix population

    await _rename(auth_client, monitor["id"], "Kilo Site")
    await _run_cycle(monitor["id"], "degraded", 1)
    recovered = await _run_cycle(monitor["id"], "up", 2)

    row = await _get_incident(legacy_id)
    assert row.status == "resolved", (
        "a legacy worker-opened row was stranded. The pre-fix population must "
        "still auto-resolve: the open path's dedupe is kind-agnostic, so a row "
        "this branch refuses to close also blocks the monitor's next genuine "
        "outage"
    )
    assert "incident.resolved" in _lifecycle(recovered)

    # The stored title is stale (the monitor is now "Kilo Site"), so nothing
    # above could have matched on a current-name title comparison. This is the
    # mutation-proof half: at the merge-base the title the guard builds is
    # "Kilo Site is down", matches nothing, and this row stays open.
    assert row.title == "Juliet Site is down", (
        "the rename must not rewrite incident history"
    )


async def test_legacy_unrenamed_row_still_resolves_and_does_not_mask_the_next_outage(
    auth_client,
):
    """The pre-fix population must not regress when the monitor is NOT renamed.

    Review-found regression, and the reason the marker alone is not a sufficient
    identity for *legacy* rows. Narrowing the guard to ``kind`` also excludes
    rows the worker opened BEFORE the fix (``kind IS NULL``), while the open
    path's "an incident is already open" test stays kind-agnostic. So a legacy
    row the narrowed branch refuses to close keeps blocking the monitor's next
    genuine outage — and with the name unchanged that is a pure regression,
    because the title comparison this fix replaced DID resolve that row.

    The test above covers the legacy row whose name changed (stranded at the
    merge-base too). This one covers the legacy row whose name did NOT change,
    where the merge-base resolved it and the marker-only guard does not.

    Sequence (no rename): down -> degraded -> up -> down -> up.

    NOT a mutation proof: this passes at the merge-base, because the title
    comparison the fix replaced resolved an unrenamed legacy row. It is a
    regression pin aimed the other way — it fails on any version of the marker
    guard that drops the legacy population, which is the mistake the first cut
    of this fix made. Measured: 6 of the 9 tests in this file fail at
    ``origin/main`` with ``worker.py`` reverted; this one is not among them.
    """
    monitor = await _create_monitor(auth_client, "Lima Site")

    first = await _run_cycle(monitor["id"], "down", 0)
    assert "incident.opened" in _lifecycle(first)
    legacy_id = _open(await _incidents(monitor["id"]))[0].id
    await _clear_marker(legacy_id)  # <- the pre-fix population, name unchanged

    await _run_cycle(monitor["id"], "degraded", 1)
    recovered = await _run_cycle(monitor["id"], "up", 2)

    row = await _get_incident(legacy_id)
    assert row.status == "resolved", (
        "a legacy row whose monitor was NEVER renamed stopped auto-resolving: "
        "the marker-only guard excludes the pre-fix population, and because the "
        "open path's dedupe is kind-agnostic the strand then masks the next "
        f"genuine outage. rows={_titles(await _incidents(monitor['id']))}"
    )
    assert "incident.resolved" in _lifecycle(recovered)

    # Outage 2 must own its own incident. This half is the one that pages
    # someone: a swallowed outage is a missed page, not noise.
    second = await _run_cycle(monitor["id"], "down", 3)
    assert "incident.opened" in [name for name, _ in second.webhook_events], (
        "the monitor's next genuine outage opened no incident: the legacy row "
        "still satisfied 'an incident is already open'"
    )
    all_rows = await _incidents(monitor["id"])
    assert len(all_rows) == 2, f"outage 2 must own its own row. rows={_titles(all_rows)}"

    await _run_cycle(monitor["id"], "up", 4)
    final = await _incidents(monitor["id"])
    assert len(final) == 2
    assert not _open(final), f"both outages must end closed: {_titles(final)}"
