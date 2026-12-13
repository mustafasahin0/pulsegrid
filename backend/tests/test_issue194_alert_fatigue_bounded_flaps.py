"""Issue #194 regression tests: alert-fatigue flap counting is bounded.

The noisy-monitor ranking in ``GET /analytics/alert-fatigue`` (and its CSV
export) used to load EVERY CheckResult row for every incident-bearing
monitor in the window — full ORM objects including ``error_message`` /
``assertion_error`` text — and count down/up transitions in Python. With
the 30s minimum probe interval and a window of up to 365 days that is
millions of rows per request, and check_results has no retention path, so
the load grows forever with history.

The fix counts transitions in SQL with a window LAG over the down-flag,
partitioned by monitor and ordered (checked_at, id) — the same order the
Python scan used — so the report receives at most one aggregated row per
monitor. These tests guard that invariant structurally (the captured
check_results query must be the lag/group-by aggregate and must never
project the full row) and behaviorally (flap semantics unchanged:
degraded counts as non-down, transitions across the window cutoff do not
count, and monitors partition independently under interleaved timestamps).
"""
import re
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import event

from app.core.database import AsyncSessionLocal, engine
from app.models import CheckResult

BASE = "/api/v1"

# Columns the old full-row load materialized; the bounded aggregate must
# never project them (issue #194 names error_message/assertion_error
# explicitly).
_HEAVY_COLUMNS = (
    "error_message",
    "assertion_error",
    "latency_ms",
    "status_code",
    "ssl_expiry_days",
    "region",
    "probe_agent_id",
)
# The only check_results columns the bounded query may reference.
_ALLOWED_COLUMNS = {"monitor_id", "status", "checked_at", "id"}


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


async def _add_checks_at(
    monitor_id: int, points: list[tuple[timedelta, str]]
) -> None:
    """Insert check rows at explicit ages-before-now (time-travel helper)."""
    now = datetime.now(UTC)
    async with AsyncSessionLocal() as session:
        for age, status in points:
            session.add(
                CheckResult(
                    monitor_id=monitor_id,
                    status=status,
                    checked_at=now - age,
                )
            )
        await session.commit()


@pytest.fixture
def captured_sql():
    """Record every SQL statement executed while the fixture is live."""
    statements: list[str] = []

    def _record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", _record)
    yield statements
    event.remove(engine.sync_engine, "before_cursor_execute", _record)


def _check_result_queries(statements: list[str]) -> list[str]:
    """Statements that actually read the check_results table.

    Filters out SQLAlchemy's first-use reflection PRAGMAs
    (``PRAGMA main.table_info("check_results")``), which mention the table
    without querying it.
    """
    return [s for s in statements if re.search(r"from\s+check_results\b", s, re.I)]


# --- Structural guard: the flap query is a bounded SQL aggregate -------------------
async def test_flap_query_is_bounded_sql_aggregate(auth_client, captured_sql):
    """The report's check_results query must be the LAG aggregate.

    Fails on the pre-fix code, which selected every CheckResult row as a
    full ORM object (projecting error_message/assertion_error text) and
    counted transitions in Python — the unbounded load issue #194 reports.
    """
    monitor = await _create_monitor(auth_client, "Noisy API")
    for i in range(3):
        await _create_incident(auth_client, monitor["id"], f"API is down {i}")
    statuses = ["up", "down", "up", "down", "up"]
    await _add_checks_at(
        monitor["id"],
        [
            (timedelta(minutes=len(statuses) - i), status)
            for i, status in enumerate(statuses)
        ],
    )

    captured_sql.clear()
    body = await _report(auth_client)
    # Sanity: the flap counter still agrees with the hand-computed value
    # (5 alternating statuses = 4 down/non-down transitions).
    assert body["noisiest_monitors"][0]["flap_count"] == 4

    queries = _check_result_queries(captured_sql)
    assert queries, "expected the report to query check_results"
    for sql in queries:
        lowered = sql.lower()
        assert "lag(" in lowered, f"flap query is not the window aggregate: {sql}"
        assert "group by" in lowered, f"flap query is not aggregated: {sql}"
        for column in _HEAVY_COLUMNS:
            assert column not in lowered, f"flap query projects {column}: {sql}"
        referenced = set(re.findall(r"check_results\.(\w+)", lowered))
        assert referenced <= _ALLOWED_COLUMNS, (
            "flap query references unexpected check_results columns "
            f"{sorted(referenced - _ALLOWED_COLUMNS)}: {sql}"
        )


# --- Behavioral guards: flap semantics unchanged ------------------------------------
async def test_flap_semantics_unchanged(auth_client):
    """Degraded counts as non-down; interleaved monitors partition cleanly.

    Flappy: up→degraded→down→degraded→up = 2 transitions between down and
    non-down (degraded is non-down). Steady's rows interleave with
    Flappy's in time — a global (unpartitioned) ordering would mix the
    monitors and miscount; PARTITION BY monitor_id must keep them apart.
    """
    flappy = await _create_monitor(auth_client, "Flappy")
    steady = await _create_monitor(auth_client, "Steady")
    for monitor in (flappy, steady):
        await _create_incident(auth_client, monitor["id"], f"{monitor['name']} is down")

    await _add_checks_at(
        flappy["id"],
        [
            (timedelta(minutes=50), "up"),
            (timedelta(minutes=40), "degraded"),
            (timedelta(minutes=30), "down"),
            (timedelta(minutes=20), "degraded"),
            (timedelta(minutes=10), "up"),
        ],
    )
    await _add_checks_at(
        steady["id"],
        [
            (timedelta(minutes=45), "up"),
            (timedelta(minutes=35), "down"),
            (timedelta(minutes=25), "up"),
        ],
    )

    body = await _report(auth_client)
    flaps = {m["name"]: m["flap_count"] for m in body["noisiest_monitors"]}
    assert flaps == {"Flappy": 2, "Steady": 2}


async def test_flaps_do_not_count_across_window_cutoff(auth_client):
    """A transition whose first row falls outside the window is not a flap.

    The old Python scan filtered rows by cutoff before counting, so a
    down→up flip straddling the boundary was never counted; the SQL
    rewrite must keep that (the window filter applies before the LAG).
    """
    monitor = await _create_monitor(auth_client, "Boundary")
    await _create_incident(auth_client, monitor["id"], "Boundary is down")
    await _add_checks_at(
        monitor["id"],
        [
            # 40 days ago — outside the default 30-day window.
            (timedelta(days=40), "down"),
            # In-window: up then down = 1 flap. The out-of-window "down"
            # must NOT create a second (down→up) transition.
            (timedelta(days=1), "up"),
            (timedelta(minutes=5), "down"),
        ],
    )

    body = await _report(auth_client)
    assert body["noisiest_monitors"][0]["flap_count"] == 1
