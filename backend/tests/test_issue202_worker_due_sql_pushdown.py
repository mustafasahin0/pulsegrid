"""Issue #202 — the worker's due-ness selection is pushed into SQL and must
stay exactly equivalent to the Python filter it replaced.

The pre-fix cycles hydrated EVERY active monitor / heartbeat / workflow
(including heavy columns like ``Monitor.request_headers_json`` and
``SyntheticWorkflow.steps_json``) and discarded most rows in Python. The
fix case-splits the due comparison into bound cutoffs over the DISTINCT
interval values — see the issue-#202 section banner in ``app/worker.py``
for the dialect analysis (why ``julianday`` arithmetic and SQLite
``datetime()`` modifiers are NOT exact here, and why the Python predicate
is re-applied to whatever SQL returns).

What these tests pin:

* Differential probe — the OLD selection (load all active rows + the
  shared Python predicate, reconstructed verbatim) runs beside the NEW
  SQL-side helper over a randomized, deliberately tie-heavy corpus:
  never-run rows, exact boundary ties, ±1µs offsets, mixed 19/26-char
  SQLite timestamp widths, rows sharing one timestamp across different
  intervals, inactive rows and agent-assigned monitors. The selected id
  sets must be identical — the rewrite may not SKIP a due check (a
  missed page) nor fire one twice.
* Boundary direction — ``<=`` for monitors/workflows (an exact tie is
  due) and strict ``<`` for heartbeats (a deadline landing exactly on
  ``now`` is NOT overdue), plus the mixed-width tie that only the
  Python re-filter can drop.
* Bounded queries — ``before_cursor_execute`` capture proves the cycle
  hydrates entities only through the pushed-down WHERE (no unbounded
  "every active row" select remains) and reads intervals through a
  cheap DISTINCT projection.
* Escalation N+1 — steps load once per DISTINCT policy instead of once
  per open incident, and every incident still advances.
"""
import random
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import event, select, text

from app import worker
from app.core.database import AsyncSessionLocal, engine
from app.models import (
    Heartbeat,
    Incident,
    Monitor,
    Organization,
    SyntheticWorkflow,
)

# Fixed sweep clock. Second-aligned (µs=0) so ``now - interval`` cutoffs are
# exact ties against stored values, and shared by every corpus row.
NOW = datetime(2026, 12, 13, 12, 0, 0, tzinfo=UTC)
MICROSECOND = timedelta(microseconds=1)
RNG_SEED = 2020202  # deterministic corpus — the assertions are exact
PUBLIC_URL = "https://example.com/health"


# --- Helpers ---------------------------------------------------------------------
async def _create_monitor(client, name, **overrides) -> dict:
    payload = {"name": name, "url": PUBLIC_URL, **overrides}
    resp = await client.post("/api/v1/monitors", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_heartbeat(client, name, **overrides) -> dict:
    payload = {
        "name": name,
        "expected_interval_seconds": 3600,
        "grace_seconds": 60,
        **overrides,
    }
    resp = await client.post("/api/v1/heartbeats", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_workflow(client, name, **overrides) -> dict:
    payload = {
        "name": name,
        "interval_seconds": 300,
        "steps": [{"name": "probe", "method": "GET", "url": "https://svc.test/ping"}],
        **overrides,
    }
    resp = await client.post("/api/v1/workflows", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_agent(client, name) -> dict:
    resp = await client.post("/api/v1/probe-agents", json={"name": name})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _raise_monitor_limit(client, n: int = 200) -> None:
    """The free plan caps at 3 monitors — the corpus needs far more.

    Same approach as ``tests/test_v6_monitor_groups.py``: plan/quota are
    billing-owned (not tenant-writable), so the limit is raised with a direct
    DB write the way billing would.
    """
    org_id = (await client.get("/api/v1/orgs/current")).json()["id"]
    async with AsyncSessionLocal() as db:
        org = await db.get(Organization, org_id)
        org.plan = "pro"
        org.max_monitors = n
        await db.commit()


async def _write_orm_datetime(model, row_id: int, column: str, when) -> None:
    """Write *when* through the ORM (SQLite strips tz — store naive UTC,
    which is also the 26-char microsecond format the worker itself writes).
    ``None`` clears the column."""
    async with AsyncSessionLocal() as db:
        row = await db.get(model, row_id)
        setattr(row, column, None if when is None else when.replace(tzinfo=None))
        await db.commit()


async def _write_raw_datetime(
    table: str, column: str, row_id: int, when: datetime
) -> None:
    """Write a second-truncated (19-char) timestamp via raw SQL — the shape
    SQLite's ``server_default CURRENT_TIMESTAMP`` produces. Used to probe the
    mixed-width TEXT comparison artifact documented in the worker banner: a
    19-char value is a prefix of, and sorts before, the 26-char bound at the
    same instant."""
    assert when.microsecond == 0, "raw-19 probes need second-aligned instants"
    value = when.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S")
    async with AsyncSessionLocal() as db:
        await db.execute(
            text(f"UPDATE {table} SET {column} = :v WHERE id = :id"),
            {"v": value, "id": row_id},
        )
        await db.commit()


async def _set_active(model, row_id: int, active: bool) -> None:
    async with AsyncSessionLocal() as db:
        row = await db.get(model, row_id)
        row.is_active = active
        await db.commit()


# --- OLD selection, reconstructed verbatim (the pre-fix code) ----------------------
async def _old_monitor_ids() -> list[int]:
    async with AsyncSessionLocal() as db:
        monitors = (
            await db.scalars(select(Monitor).where(Monitor.is_active.is_(True)))
        ).all()
        due = [m for m in monitors if worker.cloud_monitor_is_due(m, NOW)]
    return [m.id for m in due]


async def _old_heartbeat_ids() -> list[int]:
    async with AsyncSessionLocal() as db:
        heartbeats = (
            await db.scalars(select(Heartbeat).where(Heartbeat.is_active.is_(True)))
        ).all()
        overdue = [hb for hb in heartbeats if worker.heartbeat_is_overdue(hb, NOW)]
    return [hb.id for hb in overdue]


async def _old_workflow_ids() -> list[int]:
    async with AsyncSessionLocal() as db:
        workflows = (
            await db.scalars(
                select(SyntheticWorkflow).where(SyntheticWorkflow.is_active.is_(True))
            )
        ).all()
        due = [w for w in workflows if worker.workflow_is_due(w, NOW)]
    return [w.id for w in due]


# --- NEW selection (SQL-side helpers) ----------------------------------------------
async def _new_monitor_ids() -> list[int]:
    async with AsyncSessionLocal() as db:
        due = await worker._due_cloud_monitors(db, NOW)
    return [m.id for m in due]


async def _new_heartbeat_ids() -> list[int]:
    async with AsyncSessionLocal() as db:
        overdue = await worker._overdue_heartbeats(db, NOW)
    return [hb.id for hb in overdue]


async def _new_workflow_ids() -> list[int]:
    async with AsyncSessionLocal() as db:
        due = await worker._due_workflows(db, NOW)
    return [w.id for w in due]


# --- Randomized, tie-heavy corpus timings ------------------------------------------
def _elapsed_timing(rng: random.Random, cutoff: datetime, strict: bool):
    """Return ``(when, expected_due)`` for a due/overdue comparison whose
    cutoff is *cutoff*. ``strict`` mirrors the heartbeat predicate
    (``deadline < now``: an exact tie is NOT due); ``<=`` mirrors the
    monitor/workflow predicates (an exact tie IS due). Roughly a third of
    rows land exactly on the cutoff so the tie-break really runs."""
    roll = rng.random()
    if roll < 0.30:
        return cutoff, not strict  # exact tie
    if roll < 0.40:
        return cutoff - MICROSECOND, True  # just past the cutoff
    if roll < 0.50:
        return cutoff + MICROSECOND, False  # just inside it
    if roll < 0.65:
        # strictly older than the cutoff by a random amount
        return (
            cutoff
            - timedelta(
                seconds=rng.randint(1, 7200), microseconds=rng.randrange(0, 1_000_000)
            ),
            True,
        )
    if roll < 0.75:
        return None, True  # never run / never pinged (handled by caller)
    # fresh: within the last 10s, far inside any allowed interval (>= 30s)
    return NOW - timedelta(seconds=rng.randint(0, 10)), False


MONITOR_INTERVALS = [30, 60, 120, 300, 600, 3600, 86400]
WORKFLOW_INTERVALS = [60, 120, 300, 600, 3600, 86400]
HEARTBEAT_SPANS = [(30, 0), (60, 30), (300, 60), (3600, 60), (86400, 3600)]


# --- Differential probe: monitors --------------------------------------------------
async def test_differential_probe_monitors(auth_client):
    await _raise_monitor_limit(auth_client)
    agent = await _create_agent(auth_client, "Office runner")
    expected_due: list[int] = []
    expected_not_due: list[int] = []
    excluded: list[int] = []

    # Deliberate rows.
    m = await _create_monitor(auth_client, "m-never", interval_seconds=60)
    expected_due.append(m["id"])
    m = await _create_monitor(auth_client, "m-tie", interval_seconds=300)
    await _write_orm_datetime(Monitor, m["id"], "last_checked_at", NOW - timedelta(seconds=300))
    expected_due.append(m["id"])
    m = await _create_monitor(auth_client, "m-after", interval_seconds=300)
    await _write_orm_datetime(
        Monitor, m["id"], "last_checked_at", NOW - timedelta(seconds=300) + MICROSECOND
    )
    expected_not_due.append(m["id"])
    m = await _create_monitor(auth_client, "m-before", interval_seconds=120)
    await _write_orm_datetime(
        Monitor, m["id"], "last_checked_at", NOW - timedelta(seconds=120) - MICROSECOND
    )
    expected_due.append(m["id"])
    # One shared timestamp, two intervals: due for the 60s row only. The
    # case-split must apply each row's OWN interval cutoff.
    shared = NOW - timedelta(seconds=60)
    m60 = await _create_monitor(auth_client, "m-shared-60", interval_seconds=60)
    m300 = await _create_monitor(auth_client, "m-shared-300", interval_seconds=300)
    await _write_orm_datetime(Monitor, m60["id"], "last_checked_at", shared)
    await _write_orm_datetime(Monitor, m300["id"], "last_checked_at", shared)
    expected_due.append(m60["id"])
    expected_not_due.append(m300["id"])
    # 19-char raw value at the cutoff instant (defensive: ORM writes always
    # produce 26-char, but a server-default-width value must not under-select).
    m = await _create_monitor(auth_client, "m-raw19", interval_seconds=120)
    await _write_raw_datetime(
        "monitors", "last_checked_at", m["id"], NOW - timedelta(seconds=120)
    )
    expected_due.append(m["id"])
    # Inactive and agent-assigned rows are never due for the cloud worker.
    m = await _create_monitor(auth_client, "m-inactive", interval_seconds=30)
    await _write_orm_datetime(Monitor, m["id"], "last_checked_at", NOW - timedelta(hours=1))
    await _set_active(Monitor, m["id"], False)
    excluded.append(m["id"])
    m = await _create_monitor(
        auth_client, "m-agent", interval_seconds=30, probe_agent_id=agent["id"]
    )
    excluded.append(m["id"])

    # Randomized rows.
    rng = random.Random(RNG_SEED)
    for i in range(35):
        interval = rng.choice(MONITOR_INTERVALS)
        inactive = rng.random() < 0.15
        m = await _create_monitor(auth_client, f"m-rand-{i}", interval_seconds=interval)
        when, due = _elapsed_timing(rng, NOW - timedelta(seconds=interval), strict=False)
        if when is not None:
            await _write_orm_datetime(Monitor, m["id"], "last_checked_at", when)
        if inactive:
            await _set_active(Monitor, m["id"], False)
            excluded.append(m["id"])
        elif due:
            expected_due.append(m["id"])
        else:
            expected_not_due.append(m["id"])

    old = await _old_monitor_ids()
    new = await _new_monitor_ids()
    assert sorted(old) == sorted(new), (old, new)
    assert len(new) == len(set(new)), "a due monitor must fire at most once"
    assert set(expected_due) <= set(new), "SQL pushdown skipped a due monitor"
    assert not set(expected_not_due) & set(new), "pushdown selected a fresh monitor"
    assert not set(excluded) & set(new), "pushdown selected inactive/agent monitor"
    assert len(expected_due) >= 10, "corpus must not be vacuous"


# --- Differential probe: heartbeats -------------------------------------------------
async def test_differential_probe_heartbeats(auth_client):
    expected_due: list[int] = []
    expected_not_due: list[int] = []
    excluded: list[int] = []

    # Deliberate rows. ``baseline`` is whichever of last_ping_at / created_at
    # the row actually carries; ``span`` is expected_interval + grace.
    hb = await _create_heartbeat(
        auth_client, "hb-never", expected_interval_seconds=3600, grace_seconds=60
    )
    await _write_orm_datetime(
        Heartbeat, hb["id"], "created_at", NOW - timedelta(seconds=3660 + 5)
    )
    expected_due.append(hb["id"])
    # Exact tie on a never-pinged baseline: deadline == now, strict '<' -> not.
    hb = await _create_heartbeat(
        auth_client, "hb-tie", expected_interval_seconds=3600, grace_seconds=60
    )
    await _write_orm_datetime(
        Heartbeat, hb["id"], "created_at", NOW - timedelta(seconds=3660)
    )
    expected_not_due.append(hb["id"])
    hb = await _create_heartbeat(auth_client, "hb-ping-1us", expected_interval_seconds=60, grace_seconds=0)
    await _write_orm_datetime(
        Heartbeat, hb["id"], "last_ping_at", NOW - timedelta(seconds=60) - MICROSECOND
    )
    await _write_orm_datetime(Heartbeat, hb["id"], "created_at", NOW - timedelta(days=5))
    expected_due.append(hb["id"])
    hb = await _create_heartbeat(auth_client, "hb-ping-after", expected_interval_seconds=60, grace_seconds=0)
    await _write_orm_datetime(
        Heartbeat, hb["id"], "last_ping_at", NOW - timedelta(seconds=60) + MICROSECOND
    )
    await _write_orm_datetime(Heartbeat, hb["id"], "created_at", NOW - timedelta(days=5))
    expected_not_due.append(hb["id"])
    # One shared baseline, two (expected, grace) pairs: overdue for the
    # (30, 0) row only. The case-split must apply each row's OWN pair.
    shared = NOW - timedelta(seconds=100)
    hba = await _create_heartbeat(auth_client, "hb-shared-30", expected_interval_seconds=30, grace_seconds=0)
    hbb = await _create_heartbeat(auth_client, "hb-shared-3600", expected_interval_seconds=3600, grace_seconds=60)
    for row in (hba, hbb):
        await _write_orm_datetime(Heartbeat, row["id"], "last_ping_at", shared)
        await _write_orm_datetime(Heartbeat, row["id"], "created_at", shared)
    expected_due.append(hba["id"])
    expected_not_due.append(hbb["id"])
    # Mixed-width artifact rows (production-reachable: created_at is filled by
    # server_default CURRENT_TIMESTAMP, i.e. 19 chars, while ORM writes are
    # 26 chars). At the exact-tie instant the 19-char value sorts BEFORE the
    # 26-char bound, so SQL alone would over-select; the Python re-filter must
    # drop it — a strict '<' deadline tie is NOT overdue.
    hb = await _create_heartbeat(auth_client, "hb-raw19-created", expected_interval_seconds=60, grace_seconds=0)
    await _write_raw_datetime("heartbeats", "created_at", hb["id"], NOW - timedelta(seconds=60))
    expected_not_due.append(hb["id"])
    hb = await _create_heartbeat(auth_client, "hb-raw19-pinged", expected_interval_seconds=60, grace_seconds=0)
    await _write_raw_datetime("heartbeats", "last_ping_at", hb["id"], NOW - timedelta(seconds=60))
    expected_not_due.append(hb["id"])
    # Inactive row that would otherwise be overdue.
    hb = await _create_heartbeat(auth_client, "hb-inactive", expected_interval_seconds=30, grace_seconds=0)
    await _write_orm_datetime(Heartbeat, hb["id"], "created_at", NOW - timedelta(days=1))
    await _set_active(Heartbeat, hb["id"], False)
    excluded.append(hb["id"])

    # Randomized rows: half carry the baseline in created_at (never pinged),
    # half in last_ping_at (pinged) — both coalesce branches.
    rng = random.Random(RNG_SEED + 1)
    for i in range(35):
        expected, grace = rng.choice(HEARTBEAT_SPANS)
        hb = await _create_heartbeat(
            auth_client,
            f"hb-rand-{i}",
            expected_interval_seconds=expected,
            grace_seconds=grace,
        )
        baseline, due = _elapsed_timing(
            rng, NOW - timedelta(seconds=expected + grace), strict=True
        )
        if baseline is None:
            # Never pinged: the coalesce baseline falls back to created_at,
            # which is NOT NULL — an old created_at means overdue.
            await _write_orm_datetime(Heartbeat, hb["id"], "last_ping_at", None)
            await _write_orm_datetime(
                Heartbeat, hb["id"], "created_at", NOW - timedelta(days=5)
            )
            due = True
        else:
            await _write_orm_datetime(
                Heartbeat, hb["id"], "created_at", NOW - timedelta(days=5)
            )
            if rng.random() < 0.5:
                await _write_orm_datetime(Heartbeat, hb["id"], "last_ping_at", baseline)
            else:
                # The baseline rides in created_at instead.
                await _write_orm_datetime(Heartbeat, hb["id"], "last_ping_at", None)
                await _write_orm_datetime(Heartbeat, hb["id"], "created_at", baseline)
        if rng.random() < 0.1:
            await _set_active(Heartbeat, hb["id"], False)
            excluded.append(hb["id"])
        elif due:
            expected_due.append(hb["id"])
        else:
            expected_not_due.append(hb["id"])

    old = await _old_heartbeat_ids()
    new = await _new_heartbeat_ids()
    assert sorted(old) == sorted(new), (old, new)
    assert len(new) == len(set(new)), "an overdue heartbeat must fire at most once"
    assert set(expected_due) <= set(new), "SQL pushdown skipped an overdue heartbeat"
    assert not set(expected_not_due) & set(new), "pushdown selected a healthy heartbeat"
    assert not set(excluded) & set(new), "pushdown selected an inactive heartbeat"
    assert len(expected_due) >= 10, "corpus must not be vacuous"


# --- Differential probe: workflows ---------------------------------------------------
async def test_differential_probe_workflows(auth_client):
    expected_due: list[int] = []
    expected_not_due: list[int] = []
    excluded: list[int] = []

    w = await _create_workflow(auth_client, "wf-never", interval_seconds=60)
    expected_due.append(w["id"])
    w = await _create_workflow(auth_client, "wf-tie", interval_seconds=300)
    await _write_orm_datetime(SyntheticWorkflow, w["id"], "last_run_at", NOW - timedelta(seconds=300))
    expected_due.append(w["id"])
    w = await _create_workflow(auth_client, "wf-after", interval_seconds=300)
    await _write_orm_datetime(
        SyntheticWorkflow, w["id"], "last_run_at", NOW - timedelta(seconds=300) + MICROSECOND
    )
    expected_not_due.append(w["id"])
    w = await _create_workflow(auth_client, "wf-before", interval_seconds=120)
    await _write_orm_datetime(
        SyntheticWorkflow, w["id"], "last_run_at", NOW - timedelta(seconds=120) - MICROSECOND
    )
    expected_due.append(w["id"])
    shared = NOW - timedelta(seconds=60)
    w60 = await _create_workflow(auth_client, "wf-shared-60", interval_seconds=60)
    w300 = await _create_workflow(auth_client, "wf-shared-300", interval_seconds=300)
    await _write_orm_datetime(SyntheticWorkflow, w60["id"], "last_run_at", shared)
    await _write_orm_datetime(SyntheticWorkflow, w300["id"], "last_run_at", shared)
    expected_due.append(w60["id"])
    expected_not_due.append(w300["id"])
    w = await _create_workflow(auth_client, "wf-raw19", interval_seconds=120)
    await _write_raw_datetime(
        "synthetic_workflows", "last_run_at", w["id"], NOW - timedelta(seconds=120)
    )
    expected_due.append(w["id"])
    w = await _create_workflow(auth_client, "wf-inactive", interval_seconds=60)
    await _write_orm_datetime(SyntheticWorkflow, w["id"], "last_run_at", NOW - timedelta(hours=1))
    await _set_active(SyntheticWorkflow, w["id"], False)
    excluded.append(w["id"])

    rng = random.Random(RNG_SEED + 2)
    for i in range(30):
        interval = rng.choice(WORKFLOW_INTERVALS)
        inactive = rng.random() < 0.15
        w = await _create_workflow(auth_client, f"wf-rand-{i}", interval_seconds=interval)
        when, due = _elapsed_timing(rng, NOW - timedelta(seconds=interval), strict=False)
        if when is not None:
            await _write_orm_datetime(SyntheticWorkflow, w["id"], "last_run_at", when)
        if inactive:
            await _set_active(SyntheticWorkflow, w["id"], False)
            excluded.append(w["id"])
        elif due:
            expected_due.append(w["id"])
        else:
            expected_not_due.append(w["id"])

    old = await _old_workflow_ids()
    new = await _new_workflow_ids()
    assert sorted(old) == sorted(new), (old, new)
    assert len(new) == len(set(new)), "a due workflow must run at most once"
    assert set(expected_due) <= set(new), "SQL pushdown skipped a due workflow"
    assert not set(expected_not_due) & set(new), "pushdown selected a fresh workflow"
    assert not set(excluded) & set(new), "pushdown selected an inactive workflow"
    assert len(expected_due) >= 10, "corpus must not be vacuous"


# --- Boundary directions (named, beyond the randomized corpus) ----------------------
async def test_monitor_exact_interval_boundary_is_due(auth_client):
    await _raise_monitor_limit(auth_client)
    m = await _create_monitor(auth_client, "b-tie", interval_seconds=60)
    await _write_orm_datetime(Monitor, m["id"], "last_checked_at", NOW - timedelta(seconds=60))
    async with AsyncSessionLocal() as db:
        due = await worker._due_cloud_monitors(db, NOW)
    assert [row.id for row in due] == [m["id"]]
    # One microsecond fresher -> inside the interval -> not due.
    await _write_orm_datetime(
        Monitor, m["id"], "last_checked_at", NOW - timedelta(seconds=60) + MICROSECOND
    )
    async with AsyncSessionLocal() as db:
        due = await worker._due_cloud_monitors(db, NOW)
    assert due == []


async def test_heartbeat_exact_deadline_is_not_overdue(auth_client):
    hb = await _create_heartbeat(
        auth_client, "b-tie", expected_interval_seconds=60, grace_seconds=30
    )
    # deadline == NOW exactly -> strict '<' -> not overdue.
    await _write_orm_datetime(Heartbeat, hb["id"], "created_at", NOW - timedelta(seconds=90))
    async with AsyncSessionLocal() as db:
        overdue = await worker._overdue_heartbeats(db, NOW)
    assert overdue == []
    # One microsecond older baseline -> deadline just past -> overdue.
    await _write_orm_datetime(
        Heartbeat, hb["id"], "created_at", NOW - timedelta(seconds=90) - MICROSECOND
    )
    async with AsyncSessionLocal() as db:
        overdue = await worker._overdue_heartbeats(db, NOW)
    assert [row.id for row in overdue] == [hb["id"]]


async def test_second_truncated_tie_does_not_fire_early_incident(auth_client):
    """The mixed-width tie the re-filter exists for.

    ``created_at`` written by SQLite's second-truncated ``server_default``
    stores as 19 chars; at an exact-tie instant it is a TEXT prefix of, and
    sorts before, the 26-char bound cutoff — so the SQL clause alone
    over-selects the row. :func:`heartbeat_is_overdue` (strict ``<``) says a
    deadline landing exactly on ``now`` is NOT overdue, and the re-filter must
    drop it: no false incident, no false page.
    """
    hb = await _create_heartbeat(
        auth_client, "artifact", expected_interval_seconds=60, grace_seconds=0
    )
    await _write_raw_datetime("heartbeats", "created_at", hb["id"], NOW - timedelta(seconds=60))
    # The probe is only meaningful if the stored value really is 19 chars.
    async with AsyncSessionLocal() as db:
        raw = (
            await db.execute(
                text("SELECT created_at FROM heartbeats WHERE id = :i"),
                {"i": hb["id"]},
            )
        ).scalar_one()
    assert len(raw) == 19 and "." not in raw, raw
    async with AsyncSessionLocal() as db:
        overdue = await worker._overdue_heartbeats(db, NOW)
    assert overdue == [], "exact-tie baseline must not open an incident"


async def test_workflow_exact_interval_boundary_is_due(auth_client):
    w = await _create_workflow(auth_client, "b-tie", interval_seconds=300)
    await _write_orm_datetime(SyntheticWorkflow, w["id"], "last_run_at", NOW - timedelta(seconds=300))
    async with AsyncSessionLocal() as db:
        due = await worker._due_workflows(db, NOW)
    assert [row.id for row in due] == [w["id"]]
    await _write_orm_datetime(
        SyntheticWorkflow, w["id"], "last_run_at", NOW - timedelta(seconds=300) + MICROSECOND
    )
    async with AsyncSessionLocal() as db:
        due = await worker._due_workflows(db, NOW)
    assert due == []


# --- Bounded queries: the cycle must not hydrate every active row --------------------
@pytest.fixture()
def captured_sql():
    statements: list[str] = []

    def _listen(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", _listen)
    yield statements
    event.remove(engine.sync_engine, "before_cursor_execute", _listen)


async def test_monitor_selection_query_is_bounded(auth_client, captured_sql):
    await _raise_monitor_limit(auth_client)
    due_ids = []
    for i in range(40):
        m = await _create_monitor(auth_client, f"fresh-{i}", interval_seconds=300)
        await _write_orm_datetime(
            Monitor, m["id"], "last_checked_at", NOW - timedelta(seconds=1)
        )
    for i, interval in enumerate([30, 60, 3600]):
        m = await _create_monitor(auth_client, f"due-{i}", interval_seconds=interval)
        await _write_orm_datetime(
            Monitor, m["id"], "last_checked_at", NOW - timedelta(seconds=interval)
        )
        due_ids.append(m["id"])

    captured_sql.clear()
    async with AsyncSessionLocal() as db:
        due = await worker._due_cloud_monitors(db, NOW)
    assert sorted(row.id for row in due) == sorted(due_ids)

    # Intervals come from a cheap DISTINCT projection, not entity hydration.
    assert any(
        "DISTINCT" in s and "monitors.interval_seconds" in s for s in captured_sql
    ), captured_sql
    # The ONLY hydration of monitor entities is the pushed-down query — the
    # unbounded "every active monitor" select is gone.
    hydration = [
        s for s in captured_sql if "FROM monitors" in s and "monitors.request_headers_json" in s
    ]
    assert len(hydration) == 1, hydration
    assert "monitors.last_checked_at <=" in hydration[0], hydration[0]
    assert "monitors.is_active" in hydration[0], hydration[0]
    assert "monitors.probe_agent_id IS NULL" in hydration[0], hydration[0]


async def test_heartbeat_selection_query_is_bounded(auth_client, captured_sql):
    due_ids = []
    for i in range(25):
        hb = await _create_heartbeat(
            auth_client, f"hb-fresh-{i}", expected_interval_seconds=3600, grace_seconds=60
        )
        await _write_orm_datetime(Heartbeat, hb["id"], "created_at", NOW - timedelta(seconds=1))
    for i, (expected, grace) in enumerate([(30, 0), (60, 60)]):
        hb = await _create_heartbeat(
            auth_client,
            f"hb-overdue-{i}",
            expected_interval_seconds=expected,
            grace_seconds=grace,
        )
        await _write_orm_datetime(
            Heartbeat, hb["id"], "created_at", NOW - timedelta(seconds=expected + grace + 5)
        )
        due_ids.append(hb["id"])

    captured_sql.clear()
    async with AsyncSessionLocal() as db:
        overdue = await worker._overdue_heartbeats(db, NOW)
    assert sorted(row.id for row in overdue) == sorted(due_ids)

    assert any(
        "DISTINCT" in s
        and "heartbeats.expected_interval_seconds, heartbeats.grace_seconds" in s
        for s in captured_sql
    ), captured_sql
    hydration = [
        s for s in captured_sql if "FROM heartbeats" in s and "heartbeats.token" in s
    ]
    assert len(hydration) == 1, hydration
    assert (
        "coalesce(heartbeats.last_ping_at, heartbeats.created_at) <" in hydration[0]
    ), hydration[0]
    assert "heartbeats.is_active" in hydration[0], hydration[0]


async def test_workflow_selection_query_is_bounded(auth_client, captured_sql):
    due_ids = []
    for i in range(30):
        w = await _create_workflow(auth_client, f"wf-fresh-{i}", interval_seconds=300)
        await _write_orm_datetime(
            SyntheticWorkflow, w["id"], "last_run_at", NOW - timedelta(seconds=1)
        )
    for i, interval in enumerate([60, 3600]):
        w = await _create_workflow(auth_client, f"wf-due-{i}", interval_seconds=interval)
        await _write_orm_datetime(
            SyntheticWorkflow, w["id"], "last_run_at", NOW - timedelta(seconds=interval)
        )
        due_ids.append(w["id"])

    captured_sql.clear()
    async with AsyncSessionLocal() as db:
        due = await worker._due_workflows(db, NOW)
    assert sorted(row.id for row in due) == sorted(due_ids)

    assert any(
        "DISTINCT" in s and "synthetic_workflows.interval_seconds" in s
        for s in captured_sql
    ), captured_sql
    hydration = [
        s
        for s in captured_sql
        if "FROM synthetic_workflows" in s and "synthetic_workflows.steps_json" in s
    ]
    assert len(hydration) == 1, hydration
    assert "synthetic_workflows.last_run_at <=" in hydration[0], hydration[0]
    assert "synthetic_workflows.is_active" in hydration[0], hydration[0]


# --- Escalation N+1 -------------------------------------------------------------------
async def test_escalation_steps_load_once_per_policy(auth_client, captured_sql):
    await _raise_monitor_limit(auth_client, 50)
    ch = await auth_client.post(
        "/api/v1/alert-channels",
        json={"type": "email", "config": {"emails": ["oncall@test.io"]}},
    )
    assert ch.status_code == 201, ch.text
    channel = ch.json()

    async def policy(name, delays):
        resp = await auth_client.post(
            "/api/v1/escalation-policies",
            json={
                "name": name,
                "steps": [
                    {"alert_channel_id": channel["id"], "delay_minutes": d}
                    for d in delays
                ],
            },
        )
        assert resp.status_code == 201, resp.text
        return resp.json()

    policy_a = await policy("A", [0, 60])
    policy_b = await policy("B", [0])
    monitor_ids = []
    for i, policy_row in enumerate([policy_a, policy_a, policy_b]):
        m = await _create_monitor(
            auth_client, f"esc-{i}", escalation_policy_id=policy_row["id"]
        )
        monitor_ids.append(m["id"])
    incident_ids = []
    for monitor_id in monitor_ids:
        resp = await auth_client.post(
            "/api/v1/incidents",
            json={"monitor_id": monitor_id, "title": "API down", "severity": "critical"},
        )
        assert resp.status_code == 201, resp.text
        incident_ids.append(resp.json()["id"])

    captured_sql.clear()
    async with AsyncSessionLocal() as db:
        results = await worker.escalate_incidents(db)

    # Three open incidents across TWO policies: steps must be loaded once per
    # DISTINCT policy (2 selects), not once per incident (3 selects).
    steps_selects = [s for s in captured_sql if "FROM escalation_steps" in s]
    assert len(steps_selects) == 2, steps_selects
    # And the cache must not change behaviour: every incident still advances.
    assert len(results) == 3, results
    async with AsyncSessionLocal() as db:
        for incident_id in incident_ids:
            row = await db.get(Incident, incident_id)
            assert row.current_escalation_step == 1, incident_id
            assert row.last_escalated_at is not None, incident_id
