"""Issue #235 regression tests: the anomaly events list is a bounded page.

``GET /api/v1/anomalies/events`` used to select EVERY ``AnomalyEvent`` row for
the org with no ``LIMIT``. Anomaly events are append-only (each rule trip
inserts a row) and nothing in ``backend/app`` prunes them, so the table grows
without bound for the life of the org. The anomalies dashboard calls this
endpoint on page load, so each view materialized the org's entire anomaly
history in backend memory and serialized it to the client.

The fix pages the list with ``limit`` / ``offset`` mirroring ``GET
/audit-logs`` and the #217/#208 paged lists: same parameter names, same
default 50 and maximum 200, and the same ``detected_at`` desc + ``id`` desc
ordering that ``offset`` pages through.

Issue #363 later wrapped this list in an ``AnomalyEventListResponse``
envelope (``items`` / ``total`` / ``limit`` / ``offset``, mirroring
``AuditLogListResponse``) so clients can report the org's true open-event
count; the helpers here unwrap ``items``. The bounding this file guards is
unchanged.

The load-bearing guard is structural: a ``before_cursor_execute`` listener
asserts the ISSUED SQL carries a LIMIT (fails on the pre-fix head, which
issued none and returned all seeded rows), alongside page-shape assertions.
The suite is SQLite-forced (in-memory engine, StaticPool), so every assertion
holds on SQLite.
"""
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, select

from app.core.database import AsyncSessionLocal, engine
from app.main import app
from app.models import AnomalyEvent, AnomalyRule, Monitor, Organization

BASE = "/api/v1/anomalies/events"

#: Bounds mirror ``GET /audit-logs`` / #217 / #208.
DEFAULT_LIMIT = 50
MAX_LIMIT = 200
#: More rows than one default page, so the cap bites.
SEED_COUNT = 55

#: Distinct timestamps so ordering is deterministic independent of id tie-break.
BASE_TIME = datetime(2026, 12, 10, 12, 0, 0, tzinfo=UTC)


# --- SQL capture (same technique as #217/#208) ---------------------------------


@pytest.fixture
def captured_sql():
    """Record every statement the app engine executes during the test."""
    statements: list[str] = []

    def _record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", _record)
    yield statements
    event.remove(engine.sync_engine, "before_cursor_execute", _record)


def _event_reads(statements: list[str]) -> list[str]:
    """SELECT statements that read ``anomaly_events`` (not auth/org lookups)."""
    return [
        s
        for s in statements
        if s.strip().upper().startswith("SELECT") and "ANOMALY_EVENTS" in s.upper()
    ]


# --- Helpers -------------------------------------------------------------------


async def _org_id(name: str) -> int:
    async with AsyncSessionLocal() as db:
        return (
            await db.scalars(select(Organization.id).where(Organization.name == name))
        ).one()


async def _seed_monitor_rule(org_id: int) -> tuple[int, int]:
    """Create one monitor + one anomaly rule for the org (FK targets)."""
    async with AsyncSessionLocal() as db:
        monitor = Monitor(
            org_id=org_id,
            name="latency-probe",
            url="https://api.test.io/health",
            method="GET",
            interval_seconds=60,
            timeout_ms=5000,
            expected_status=200,
        )
        db.add(monitor)
        await db.flush()
        rule = AnomalyRule(
            org_id=org_id,
            monitor_id=monitor.id,
            metric="latency_ms",
            z_score_threshold=2.0,
            baseline_window_hours=24,
            is_active=True,
        )
        db.add(rule)
        await db.flush()
        monitor_id, rule_id = monitor.id, rule.id
        await db.commit()
    return monitor_id, rule_id


async def _seed_events(
    org_id: int, monitor_id: int, rule_id: int, count: int = SEED_COUNT
) -> list[int]:
    """Seed ``count`` anomaly events, one minute apart, newest last.

    Direct DB writes: the evaluate endpoint would also need check-result
    history and would record audit rows; the list endpoint only reads
    ``anomaly_events``.
    """
    async with AsyncSessionLocal() as db:
        rows = [
            AnomalyEvent(
                org_id=org_id,
                rule_id=rule_id,
                monitor_id=monitor_id,
                observed_value=100.0 + index,
                baseline_mean=50.0,
                baseline_stddev=10.0,
                z_score=2.5 + (index * 0.01),
                status="open" if index % 2 == 0 else "acknowledged",
                detected_at=BASE_TIME + timedelta(minutes=index),
            )
            for index in range(count)
        ]
        db.add_all(rows)
        await db.flush()
        ids = [row.id for row in rows]
        await db.commit()
    return ids


async def _list_events(client, **params):
    resp = await client.get(BASE, params=params or None)
    assert resp.status_code == 200, resp.text
    return resp.json()["items"]


def _ids(events: list[dict]) -> list[int]:
    return [e["id"] for e in events]


# --- The default request is one capped page, newest first ----------------------


async def test_default_request_returns_one_capped_page_newest_first(auth_client):
    """55 seeded events; the unparametrised GET returns exactly one page."""
    org_id = await _org_id("Test Org")
    monitor_id, rule_id = await _seed_monitor_rule(org_id)
    await _seed_events(org_id, monitor_id, rule_id)

    events = await _list_events(auth_client)

    assert len(events) == DEFAULT_LIMIT
    assert len(events) < SEED_COUNT
    # Newest first: the cap keeps the MOST RECENT 50, not the oldest 50.
    assert _ids(events) == sorted(_ids(events), reverse=True)
    assert events[0]["observed_value"] == 100.0 + (SEED_COUNT - 1)
    assert events[-1]["observed_value"] == 100.0 + (SEED_COUNT - DEFAULT_LIMIT)


async def test_default_limit_is_50_not_20(auth_client):
    """The default stays at 50 — the repo's paged-list convention.

    ``list_workflow_runs`` uses 20/100; this endpoint deliberately mirrors the
    50/200 audit/list convention so a small default does not silently hide
    recent history. Issue #363 added dashboard pagination controls on top of
    the envelope, but the API default is unchanged.
    """
    org_id = await _org_id("Test Org")
    monitor_id, rule_id = await _seed_monitor_rule(org_id)
    await _seed_events(org_id, monitor_id, rule_id, count=30)

    events = await _list_events(auth_client)

    # 30 rows is above a 20 default and below 50: it must come back whole.
    assert len(events) == 30, (
        "a 30-row history was truncated — the default limit is below 50 "
        f"(got {len(events)}), which would hide history the dashboard shows today"
    )


async def test_offset_beyond_the_end_is_an_empty_page_not_an_error(auth_client):
    """An out-of-range offset is an empty page, matching the audit list."""
    org_id = await _org_id("Test Org")
    monitor_id, rule_id = await _seed_monitor_rule(org_id)
    await _seed_events(org_id, monitor_id, rule_id)

    assert await _list_events(auth_client, limit=10, offset=1000) == []
    # The tail page past the default window still exists.
    tail = await _list_events(auth_client, limit=10, offset=50)
    assert len(tail) == 5
    assert tail[0]["observed_value"] == 100.0 + 4
    assert tail[-1]["observed_value"] == 100.0 + 0


# --- Offset paging is disjoint and complete ------------------------------------


async def test_offset_pages_are_disjoint_and_cover_the_history(auth_client):
    """Walking the history by offset yields every event exactly once."""
    org_id = await _org_id("Test Org")
    monitor_id, rule_id = await _seed_monitor_rule(org_id)
    ids = await _seed_events(org_id, monitor_id, rule_id)

    page_size = 20
    seen: list[int] = []
    for offset in range(0, SEED_COUNT, page_size):
        page = await _list_events(auth_client, limit=page_size, offset=offset)
        seen.extend(_ids(page))

    assert len(seen) == len(ids)
    assert len(set(seen)) == len(ids), "an event appeared on two pages"
    assert set(seen) == set(ids)


async def test_second_page_is_the_next_distinct_block(auth_client):
    """The page after the default window continues, it does not repeat."""
    org_id = await _org_id("Test Org")
    monitor_id, rule_id = await _seed_monitor_rule(org_id)
    await _seed_events(org_id, monitor_id, rule_id)

    first = await _list_events(auth_client)
    second = await _list_events(auth_client, limit=DEFAULT_LIMIT, offset=DEFAULT_LIMIT)

    assert _ids(first) == sorted(_ids(first), reverse=True)
    assert set(_ids(first)).isdisjoint(_ids(second)), "pages overlap"
    # Newest-first ordering means page 2 is strictly older than page 1.
    assert max(_ids(second)) < min(_ids(first))


# --- Existing filters compose with pagination ----------------------------------


async def test_filters_compose_with_pagination(auth_client):
    """status and monitor_id filters still apply and the page is bounded."""
    org_id = await _org_id("Test Org")
    monitor_id, rule_id = await _seed_monitor_rule(org_id)
    await _seed_events(org_id, monitor_id, rule_id)

    # Only "open" events (every even index) — 28 of the 55.
    opens = await _list_events(auth_client, status="open", limit=10)
    assert len(opens) == 10
    assert all(e["status"] == "open" for e in opens)
    # Ordering preserved under the filter.
    assert _ids(opens) == sorted(_ids(opens), reverse=True)

    # The full filtered set is reachable by paging.
    seen: list[int] = []
    for offset in range(0, 40, 10):
        seen.extend(_ids(await _list_events(auth_client, status="open", limit=10, offset=offset)))
    assert len(seen) == 28
    assert len(set(seen)) == 28

    # monitor_id filter works (and still bounded).
    by_monitor = await _list_events(auth_client, monitor_id=monitor_id)
    assert len(by_monitor) == DEFAULT_LIMIT
    assert all(e["monitor_id"] == monitor_id for e in by_monitor)

    # A non-matching monitor_id is an empty page, not an error.
    assert await _list_events(auth_client, monitor_id=monitor_id + 9999) == []


# --- The bound rejects an over-max limit the way the audit list does -----------


async def test_over_max_limit_is_rejected_like_the_audit_list(auth_client):
    """``le=200`` / ``ge=1`` / ``ge=0`` are enforced by FastAPI, not ignored."""
    org_id = await _org_id("Test Org")
    monitor_id, rule_id = await _seed_monitor_rule(org_id)
    await _seed_events(org_id, monitor_id, rule_id, count=5)

    for query, why in (
        ({"limit": MAX_LIMIT + 1}, "limit above the 200 maximum"),
        ({"limit": 0}, "limit below the minimum of 1"),
        ({"limit": -1}, "negative limit"),
        ({"offset": -1}, "negative offset"),
        ({"limit": "abc"}, "non-integer limit"),
    ):
        resp = await auth_client.get(BASE, params=query)
        assert resp.status_code == 422, f"{why} should 422, got {resp.status_code}"

    # The maximum itself is accepted.
    resp = await auth_client.get(BASE, params={"limit": MAX_LIMIT})
    assert resp.status_code == 200, resp.text


# --- Structural: the ISSUED SQL carries the LIMIT (fails pre-fix) --------------


async def test_list_query_carries_a_limit_and_returns_one_page(
    auth_client, captured_sql
):
    """The load-bearing guard for issue #235 — measures the SQL, not the shape.

    Pre-fix this endpoint issued ``SELECT ... FROM anomaly_events WHERE
    org_id = ? ORDER BY detected_at DESC, id DESC`` with NO LIMIT and returned
    all 55 seeded rows. Post-fix the same request must issue a LIMIT and
    return exactly one page.

    Issue #363 added a COUNT query for the envelope's total, so the
    endpoint now issues two reads: a count and the bounded page.
    """
    org_id = await _org_id("Test Org")
    monitor_id, rule_id = await _seed_monitor_rule(org_id)
    await _seed_events(org_id, monitor_id, rule_id)
    # Judge only the endpoint's statements, not the seeding INSERTs.
    captured_sql.clear()

    events = await _list_events(auth_client)

    reads = _event_reads(captured_sql)
    assert reads, "no query touched anomaly_events — SQL capture is broken"
    # #363: count query + page query = 2 reads.
    assert len(reads) == 2, f"expected count + page reads, got {len(reads)}"
    # One of them must carry LIMIT (the page query).
    page_queries = [q for q in reads if "LIMIT" in q.upper()]
    assert len(page_queries) == 1, (
        f"expected exactly one LIMIT-carrying read, got {len(page_queries)}"
    )
    query = page_queries[0].upper()
    assert "ORDER BY" in query
    # The page actually bounded: 50 of the 55 seeded rows came back.
    assert len(events) == DEFAULT_LIMIT
    assert len(events) < SEED_COUNT


async def test_offset_page_query_carries_limit_and_offset(auth_client, captured_sql):
    """A non-zero offset pages through SQL too — both bounds are issued."""
    org_id = await _org_id("Test Org")
    monitor_id, rule_id = await _seed_monitor_rule(org_id)
    await _seed_events(org_id, monitor_id, rule_id)
    captured_sql.clear()

    events = await _list_events(auth_client, limit=10, offset=40)

    reads = _event_reads(captured_sql)
    # #363: count query + page query = 2 reads.
    assert len(reads) == 2
    # The page query must carry both LIMIT and OFFSET.
    page_queries = [
        q for q in reads if "LIMIT" in q.upper() and "OFFSET" in q.upper()
    ]
    assert len(page_queries) == 1, (
        f"the paged events list did not issue both bounds:\n{reads}"
    )
    assert len(events) == 10
    assert events[0]["observed_value"] == 100.0 + 14
    assert events[-1]["observed_value"] == 100.0 + 5


# --- The tenant predicate is not weakened by the new parameters -----------------


async def test_tenant_isolation_holds_with_pagination_params(auth_client):
    """``limit``/``offset`` must not become a way around the org predicate.

    A foreign org must not see this org's events regardless of pagination
    params, and paging cannot reach across into another org's rows.
    """
    org_id = await _org_id("Test Org")
    monitor_id, rule_id = await _seed_monitor_rule(org_id)
    await _seed_events(org_id, monitor_id, rule_id)

    foreign = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    resp = await foreign.post(
        "/api/v1/auth/register",
        json={
            "email": "other235@test.io",
            "password": "supersecret1",
            "full_name": "Other Owner",
            "org_name": "Other Org 235",
        },
    )
    assert resp.status_code == 201, resp.text
    foreign.headers["Authorization"] = f"Bearer {resp.json()['access_token']}"

    # Foreign org's own history is empty, and paging cannot reach across.
    assert await _list_events(foreign) == []
    assert await _list_events(foreign, limit=DEFAULT_LIMIT, offset=0) == []
    assert await _list_events(foreign, limit=MAX_LIMIT, offset=SEED_COUNT * 10) == []

    # An over-max limit is rejected by validation before the handler runs.
    got = await foreign.get(BASE, params={"limit": 1000000})
    assert got.status_code == 422, got.status_code

    # The owning org still sees its whole bounded history afterwards.
    assert len(await _list_events(auth_client)) == DEFAULT_LIMIT
