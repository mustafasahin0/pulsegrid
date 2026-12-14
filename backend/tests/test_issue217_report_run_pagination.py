"""Issue #217 regression tests: the scheduled-report runs list is a bounded page.

``GET /scheduled-reports/{report_id}/runs`` used to select EVERY ``ReportRun``
row for the report with no ``LIMIT``. Runs are append-only — one row per
manual run, and one per cadence tick once scheduled delivery lands (#126) —
and nothing in ``backend/app`` prunes them (only the parent report's
``ON DELETE CASCADE`` removes any). Each row also carries ``summary_json``,
the whole rendered digest (per-monitor uptime stats, incident counts, SLO
compliance), so a single drawer open cost the sum of every historical digest
re-serialized in full, bounded only by total run volume.

The fix pages the list with ``limit`` / ``offset`` mirroring ``GET
/audit-logs`` and #208's config-snapshot list: same parameter names, same
default 50 and maximum 200, and the same ``created_at`` desc + ``id`` desc
ordering that ``offset`` pages through.

Two deliberate rejections of the issue's alternatives, both pinned here:

* The default is 50, not the tighter 20/100 shape ``list_workflow_runs``
  uses, because the reports-page drawer has no pagination UI — a small
  default would silently hide history users can see today.
  ``test_default_limit_is_50_not_20`` pins the choice.
* ``summary_json`` stays on the row. The issue's second suggestion
  (metadata-only list, digest fetched per run on open) is a response-schema
  change with a far wider blast radius than the defect requires, and #208 is
  the in-repo precedent for why it is unsafe: #117's credential-redaction
  test reads the payload field off the LIST endpoint.
  ``test_every_row_keeps_summary`` pins that the field survives the cap.

The load-bearing guard is structural, not behavioural: a
``before_cursor_execute`` listener asserts the ISSUED SQL carries a LIMIT
(fails on the pre-fix head, which issued none and returned all 55 seeded
rows), alongside the page-shape assertions. The suite is SQLite-forced
(in-memory engine, StaticPool), so every assertion holds on SQLite.
"""
import json
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, select

from app.core.database import AsyncSessionLocal, engine
from app.main import app
from app.models import ReportRun

BASE = "/api/v1/scheduled-reports"

#: The bounds mirror ``GET /audit-logs`` (``backend/app/api/v1/audit.py``)
#: and #208's snapshot list — 50 default, 200 maximum.
DEFAULT_LIMIT = 50
MAX_LIMIT = 200
#: Seeded history: more runs than one default page, so the cap bites.
SEED_COUNT = 55

#: Distinct base timestamp; every seeded run is a minute apart so the
#: ``created_at`` ordering is deterministic and independent of the id
#: tie-break (which same-second applies rely on — see #112's history test).
BASE_TIME = datetime(2026, 12, 2, 9, 0, 0, tzinfo=UTC)


# --- SQL capture (same technique as the #208 / #195 / #194 tests) --------------


@pytest.fixture
def captured_sql():
    """Record every statement the app engine executes during the test."""
    statements: list[str] = []

    def _record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", _record)
    yield statements
    event.remove(engine.sync_engine, "before_cursor_execute", _record)


def _run_reads(statements: list[str]) -> list[str]:
    """The SELECT statements that read ``report_runs``.

    Seeding INSERTs, the report lookup and the auth/org queries do not match,
    so only real reads of the run-history table are judged. ``REPORT_RUNS``
    is a substring of no other table name in the schema (the parent is
    ``SCHEDULED_REPORTS``), so the filter is precise.
    """
    return [
        s
        for s in statements
        if s.strip().upper().startswith("SELECT") and "REPORT_RUNS" in s.upper()
    ]


# --- Helpers ------------------------------------------------------------------


def _digest(index: int) -> str:
    """A stored digest shaped exactly like ``compute_report_digest`` writes.

    Distinct per row (``monitor_id`` encodes the seeded index) so paging
    disjointness is provable from the payload, not just from ids.
    """
    return json.dumps(
        {
            "monitor_count": 1,
            "total_checks": 10,
            "avg_uptime_percent": 80.0 + index,
            "total_downtime_minutes": 2.0,
            "total_incidents": index % 3,
            "monitors": [
                {
                    "monitor_id": 1000 + index,
                    "name": f"API-{index}",
                    "uptime_percent": 80.0 + index,
                    "downtime_minutes": 2.0,
                    "incident_count": index % 3,
                }
            ],
        }
    )


async def _create_report(auth_client, name: str = "Daily uptime") -> dict:
    resp = await auth_client.post(
        BASE,
        json={
            "name": name,
            "cadence": "daily",
            "report_type": "uptime_summary",
            "recipients": [],
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _seed_runs(report_id: int, count: int = SEED_COUNT) -> list[int]:
    """Seed ``count`` run rows, one minute apart, newest last.

    Direct DB writes: going through ``POST /{id}/run`` once per row would
    also email recipients, stamp ``last_sent_at`` and write audit rows, none
    of which the list endpoint reads.
    """
    async with AsyncSessionLocal() as db:
        rows = [
            ReportRun(
                report_id=report_id,
                period_start=BASE_TIME + timedelta(days=index),
                period_end=BASE_TIME + timedelta(days=index + 1),
                summary_json=_digest(index),
                status="completed",
                created_at=BASE_TIME + timedelta(minutes=index),
            )
            for index in range(count)
        ]
        db.add_all(rows)
        await db.flush()
        ids = [row.id for row in rows]
        await db.commit()
    return ids


async def _list_runs(client, report_id: int, **params):
    resp = await client.get(f"{BASE}/{report_id}/runs", params=params or None)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _ids(runs: list[dict]) -> list[int]:
    return [r["id"] for r in runs]


def _marker(run: dict) -> int:
    """The seeded index carried in the digest — identifies the row."""
    return run["summary"]["monitors"][0]["monitor_id"] - 1000


# --- The default request is one capped page, newest first ---------------------


async def test_default_request_returns_one_capped_page_newest_first(auth_client):
    """55 seeded runs; the unparametrised GET comes back with exactly one page."""
    report = await _create_report(auth_client)
    await _seed_runs(report["id"])

    runs = await _list_runs(auth_client, report["id"])

    assert len(runs) == DEFAULT_LIMIT
    assert len(runs) < SEED_COUNT
    # Newest first: the cap must keep the MOST RECENT 50, not the oldest 50.
    assert _ids(runs) == sorted(_ids(runs), reverse=True)
    assert _marker(runs[0]) == SEED_COUNT - 1
    assert _marker(runs[-1]) == SEED_COUNT - DEFAULT_LIMIT


async def test_default_limit_is_50_not_20(auth_client):
    """The drawer has no pagination UI, so the default must stay at 50.

    ``list_workflow_runs`` uses 20/100; this endpoint deliberately does not,
    because a 20-row default would silently hide history the reports drawer
    shows today. Guards the specific number the fix chose.
    """
    report = await _create_report(auth_client)
    await _seed_runs(report["id"], count=30)

    runs = await _list_runs(auth_client, report["id"])

    # 30 rows is above a 20 default and below 50: it must come back whole.
    assert len(runs) == 30, (
        "a 30-row history was truncated — the default limit is below 50 "
        f"(got {len(runs)}), which would hide history the drawer shows today"
    )


async def test_offset_beyond_the_end_is_an_empty_page_not_an_error(auth_client):
    """An out-of-range offset is an empty page, matching the audit list."""
    report = await _create_report(auth_client)
    await _seed_runs(report["id"])

    assert await _list_runs(auth_client, report["id"], limit=10, offset=1000) == []
    # The tail page past the default window still exists.
    tail = await _list_runs(auth_client, report["id"], limit=10, offset=50)
    assert len(tail) == 5
    assert _marker(tail[0]) == 4


# --- Offset paging is disjoint and complete -----------------------------------


async def test_offset_pages_are_disjoint_and_cover_the_history(auth_client):
    """Walking the history by offset yields every run exactly once."""
    report = await _create_report(auth_client)
    await _seed_runs(report["id"])

    page_size = 20
    seen: list[int] = []
    for offset in range(0, SEED_COUNT, page_size):
        page = await _list_runs(
            auth_client, report["id"], limit=page_size, offset=offset
        )
        seen.extend(_ids(page))

    assert len(seen) == SEED_COUNT
    assert len(set(seen)) == SEED_COUNT, "a run appeared on two pages"


async def test_second_page_is_the_next_distinct_block(auth_client):
    """The page after the default window continues, it does not repeat."""
    report = await _create_report(auth_client)
    await _seed_runs(report["id"])

    first = await _list_runs(auth_client, report["id"])
    second = await _list_runs(
        auth_client, report["id"], limit=DEFAULT_LIMIT, offset=DEFAULT_LIMIT
    )

    assert _ids(first) == sorted(_ids(first), reverse=True)
    assert set(_ids(first)).isdisjoint(_ids(second)), "pages overlap"
    # Newest-first ordering means page 2 is strictly older than page 1.
    assert max(_ids(second)) < min(_ids(first))


# --- summary_json survives the cap (guards the unsafe suggestion) --------------


async def _stored_digest(report_id: int, run_id: int) -> str:
    async with AsyncSessionLocal() as db:
        return (
            await db.scalars(
                select(ReportRun.summary_json).where(
                    ReportRun.id == run_id, ReportRun.report_id == report_id
                )
            )
        ).one()


async def test_every_row_keeps_summary(auth_client):
    """The digest payload is still projected on every row of every page.

    Rejects the issue's second suggestion (metadata-only list, ``summary_json``
    fetched per run on open). #208 is the precedent for why that is unsafe:
    a consumer reads the payload field off the LIST endpoint, so dropping it
    is a breaking response-schema change, not a bound on transfer.
    """
    report = await _create_report(auth_client)
    await _seed_runs(report["id"])

    for params in ({}, {"limit": 10}, {"limit": 10, "offset": 50}):
        runs = await _list_runs(auth_client, report["id"], **params)
        assert runs, f"empty page for {params}"
        for run in runs:
            # ``summary`` is the PARSED summary_json — the router still calls
            # json.loads on the stored column.
            assert isinstance(run["summary"], dict)
            assert run["summary"]["monitor_count"] == 1
            assert run["summary"]["monitors"][0]["name"].startswith("API-")
            # Round-trip: what was stored is what came back.
            stored = await _stored_digest(report["id"], run["id"])
            assert run["summary"] == json.loads(stored)


# --- The bound rejects an over-max limit the way audit.py does ------------------


async def test_over_max_limit_is_rejected_like_the_audit_list(auth_client):
    """``le=200`` / ``ge=1`` / ``ge=0`` are enforced by FastAPI, not ignored."""
    report = await _create_report(auth_client)
    await _seed_runs(report["id"], count=5)

    for query, why in (
        (f"limit={MAX_LIMIT + 1}", "limit above the 200 maximum"),
        ("limit=0", "limit below the minimum of 1"),
        ("limit=-1", "negative limit"),
        ("offset=-1", "negative offset"),
        ("limit=abc", "non-integer limit"),
    ):
        resp = await auth_client.get(f"{BASE}/{report['id']}/runs?{query}")
        assert resp.status_code == 422, f"{why} should 422, got {resp.status_code}"

    # The maximum itself is accepted.
    resp = await auth_client.get(f"{BASE}/{report['id']}/runs?limit={MAX_LIMIT}")
    assert resp.status_code == 200, resp.text


# --- Structural: the ISSUED SQL carries the LIMIT (fails pre-fix) ---------------


async def test_list_query_carries_a_limit_and_returns_one_page(
    auth_client, captured_sql
):
    """The load-bearing guard for issue #217 — measures the SQL, not the shape.

    Pre-fix this endpoint issued ``SELECT ... FROM report_runs WHERE
    report_id = ? ORDER BY created_at DESC, id DESC`` with NO LIMIT and
    returned all 55 seeded rows. Post-fix the same request must issue a
    LIMIT and return exactly one page.
    """
    report = await _create_report(auth_client)
    await _seed_runs(report["id"])
    # Judge only the endpoint's statements, not the seeding INSERTs.
    captured_sql.clear()

    runs = await _list_runs(auth_client, report["id"])

    reads = _run_reads(captured_sql)
    assert reads, "no query touched report_runs — SQL capture is broken"
    assert len(reads) == 1, f"expected exactly one history read, got {len(reads)}"
    query = reads[0].upper()
    assert "LIMIT" in query, f"the runs list issued no LIMIT (issue #217):\n{reads[0]}"
    assert "ORDER BY" in query
    # The digest payload is still selected — the bound did not drop the column.
    assert "SUMMARY_JSON" in query, f"summary_json is no longer projected:\n{reads[0]}"
    # The page actually bounded: 50 of the 55 seeded rows came back.
    assert len(runs) == DEFAULT_LIMIT
    assert len(runs) < SEED_COUNT


async def test_offset_page_query_carries_limit_and_offset(auth_client, captured_sql):
    """A non-zero offset pages through SQL too — both bounds are issued."""
    report = await _create_report(auth_client)
    await _seed_runs(report["id"])
    captured_sql.clear()

    runs = await _list_runs(auth_client, report["id"], limit=10, offset=40)

    reads = _run_reads(captured_sql)
    assert len(reads) == 1
    query = reads[0].upper()
    assert "LIMIT" in query and "OFFSET" in query, (
        f"the paged runs list did not issue both bounds:\n{reads[0]}"
    )
    assert len(runs) == 10
    assert _marker(runs[0]) == 14
    assert _marker(runs[-1]) == 5


# --- The tenant predicate is not weakened by the new parameters ----------------


async def test_tenant_isolation_holds_with_pagination_params(auth_client):
    """``limit``/``offset`` must not become a way around the org predicate.

    The new parameters sit ahead of the ``Depends`` in the signature, so this
    pins that a foreign ``report_id`` still 404s before any row is read, and
    that paging never crosses into another org's runs.
    """
    report = await _create_report(auth_client)
    await _seed_runs(report["id"])

    foreign = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    resp = await foreign.post(
        "/api/v1/auth/register",
        json={
            "email": "other217@test.io",
            "password": "supersecret1",
            "full_name": "Other Owner",
            "org_name": "Other Org 217",
        },
    )
    assert resp.status_code == 201, resp.text
    foreign.headers["Authorization"] = f"Bearer {resp.json()['access_token']}"

    # A foreign report_id 404s with AND without the new parameters.
    for query in ("", "?limit=10", "?limit=200&offset=0", "?offset=999999"):
        got = await foreign.get(f"{BASE}/{report['id']}/runs{query}")
        assert got.status_code == 404, (
            f"foreign report leaked with {query or 'no params'}: {got.status_code}"
        )

    # An over-max limit cannot be used to dump the table either: it is
    # rejected by validation before the handler runs, so it never reaches the
    # query at all (stronger than the 404 above).
    got = await foreign.get(f"{BASE}/{report['id']}/runs?limit=1000000")
    assert got.status_code == 422, got.status_code

    # The foreign org's own (empty) history stays empty, and paging cannot
    # reach across into this org's rows.
    own = await _create_report(foreign, name="Foreign daily")
    assert await _list_runs(foreign, own["id"]) == []
    assert await _list_runs(foreign, own["id"], limit=DEFAULT_LIMIT, offset=0) == []
    assert (
        await _list_runs(
            foreign, own["id"], limit=MAX_LIMIT, offset=SEED_COUNT * 10
        )
        == []
    )

    # The owning org still sees its whole bounded history afterwards.
    assert len(await _list_runs(auth_client, report["id"])) == DEFAULT_LIMIT
