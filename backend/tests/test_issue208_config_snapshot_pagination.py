"""Issue #208 regression tests: the config snapshot list is a bounded page.

``GET /config/snapshots`` used to select EVERY ``config_snapshots`` row for
the org with no ``LIMIT``. Snapshots are append-only — one row per applied
import — and each row stores the whole import document in ``payload_json``
(every monitor spec including request headers and bodies, plus every SLO
spec), and nothing prunes them. One GET therefore cost the sum of every
historical import document, re-sent in full on each config page load, with
no bound the caller could control.

The fix pages the list with ``limit`` / ``offset`` mirroring ``GET
/audit-logs``: same parameter names, same default 50 and maximum 200, same
``created_at`` desc + ``id`` desc ordering that ``offset`` pages through.

``payload_json`` deliberately stays on the row. The issue's second
suggestion (metadata-only list, payload served from a single-snapshot
fetch) is wrong at this tip: the config page renders each snapshot's
payload through ``JSON.parse(snap.payload_json)`` ("Load into import"),
``test_v10_config_as_code`` parses ``payload_json`` off the LIST response,
and #117's redaction tests read it off the list too — dropping the field
would break all three. Bounding the transfer without dropping the field is
the resolution; ``test_every_row_keeps_payload_json`` pins that.

The load-bearing guard is structural, not behavioural: a
``before_cursor_execute`` listener asserts the ISSUED SQL carries a LIMIT
(fails on the pre-fix head, which issued none), alongside the page-shape
assertions. The suite is SQLite-forced (in-memory engine, StaticPool), so
every assertion holds on SQLite.
"""
import json
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, select

from app.core.database import AsyncSessionLocal, engine
from app.main import app
from app.models import ConfigSnapshot, Organization

BASE = "/api/v1/config"
#: The bounded list this fix mirrors (``APIRouter(prefix="/audit-logs")`` +
#: ``@router.get("")``).
AUDIT_BASE = "/api/v1/audit-logs"

#: The bounds mirror ``GET /audit/logs`` (``backend/app/api/v1/audit.py``).
DEFAULT_LIMIT = 50
MAX_LIMIT = 200
#: Seeded history: more snapshots than one default page, so the cap bites.
SEED_COUNT = 55

#: Distinct base timestamp; every seeded snapshot is a minute apart so the
#: ``created_at`` ordering is deterministic and independent of the id
#: tie-break (which same-second applies rely on — see #112's history test).
BASE_TIME = datetime(2026, 12, 1, 12, 0, 0, tzinfo=UTC)

SECRET = "sk-live-208PAGEDOUT"
#: The same key set masked — #117's member-facing convention.
MASK = "********"
EXPECTED_MASKED_HEADERS = {"X-API-Key": MASK}


# --- SQL capture (same technique as the #195 / #194 tests) ------------------


@pytest.fixture
def captured_sql():
    """Record every statement the app engine executes during the test."""
    statements: list[str] = []

    def _record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", _record)
    yield statements
    event.remove(engine.sync_engine, "before_cursor_execute", _record)


def _snapshot_reads(statements: list[str]) -> list[str]:
    """The SELECT statements that read ``config_snapshots``.

    Seeding INSERTs and the auth/org lookups do not match, so only real
    reads of the history table are judged.
    """
    return [
        s
        for s in statements
        if s.strip().upper().startswith("SELECT") and "CONFIG_SNAPSHOTS" in s.upper()
    ]


# --- Helpers ------------------------------------------------------------------


async def _org_id(name: str) -> int:
    async with AsyncSessionLocal() as db:
        return (
            await db.scalars(select(Organization.id).where(Organization.name == name))
        ).one()


def _payload(index: int) -> str:
    """A stored import document shaped exactly like ``import_config`` writes.

    Carries the #117 credential field so the masking guard runs against a
    realistic payload on every seeded row.
    """
    return json.dumps(
        {
            "version": 1,
            "monitors": [
                {
                    "name": f"API-{index}",
                    "url": "https://api.test.io/health",
                    "request_headers": {"X-API-Key": SECRET},
                    "request_body": '{"ping": true}',
                }
            ],
            "slos": [],
        }
    )


async def _seed_snapshots(org_id: int, count: int = SEED_COUNT) -> list[int]:
    """Seed ``count`` snapshot rows, one minute apart, newest last.

    Direct DB writes: going through ``POST /config/import`` once per row
    would also upsert monitors and audit rows, which this test does not
    need — the list endpoint only reads ``config_snapshots``.
    """
    async with AsyncSessionLocal() as db:
        rows = [
            ConfigSnapshot(
                org_id=org_id,
                name=f"apply-{index:02d}",
                format="json",
                payload_json=_payload(index),
                monitors_count=1,
                slos_count=0,
                created_at=BASE_TIME + timedelta(minutes=index),
            )
            for index in range(count)
        ]
        db.add_all(rows)
        await db.flush()
        ids = [row.id for row in rows]
        await db.commit()
    return ids


async def _list_snapshots(client, **params):
    resp = await client.get(f"{BASE}/snapshots", params=params or None)
    assert resp.status_code == 200, resp.text
    return resp.json()["items"]


async def _make_teammate(auth_client, email: str, role: str = "member") -> AsyncClient:
    """Invite + accept as the given role; returns an authenticated client."""
    resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": role}
    )
    assert resp.status_code == 201, resp.text
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    accept = await ac.post(
        "/api/v1/auth/accept-invite",
        json={"token": resp.json()["token"], "password": "teammatepass1", "name": "T"},
    )
    assert accept.status_code == 200, accept.text
    ac.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    return ac


def _names(snaps: list[dict]) -> list[str]:
    return [s["name"] for s in snaps]


# --- The default request is one capped page, newest first ---------------------


async def test_default_request_returns_one_capped_page_newest_first(auth_client):
    """55 seeded snapshots, default request: exactly one page of 50.

    Newest first (``created_at`` desc), and the 5 older rows are simply
    absent from a 200 response — not an error, not a truncated payload.
    """
    org_id = await _org_id("Test Org")
    await _seed_snapshots(org_id)

    snaps = await _list_snapshots(auth_client)
    assert len(snaps) == DEFAULT_LIMIT
    # apply-54 .. apply-05: the newest 50, in order.
    assert _names(snaps) == [f"apply-{i:02d}" for i in range(54, 4, -1)]
    # The omitted older rows are absent, not errored.
    listed = {s["name"] for s in snaps}
    assert not listed & {f"apply-{i:02d}" for i in range(5)}
    assert all(s["format"] == "json" for s in snaps)


async def test_offset_beyond_the_end_is_an_empty_page_not_an_error(auth_client):
    """An offset past the history returns 200 with no rows."""
    org_id = await _org_id("Test Org")
    await _seed_snapshots(org_id)

    assert await _list_snapshots(auth_client, limit=10, offset=1000) == []
    # The page before it is still the tail of the history.
    tail = await _list_snapshots(auth_client, limit=10, offset=50)
    assert _names(tail) == [f"apply-{i:02d}" for i in range(4, -1, -1)]


# --- Offset paging is disjoint and complete -----------------------------------


async def test_offset_pages_are_disjoint_and_cover_the_history(auth_client):
    """Pages tile the history exactly: no row on two pages, none lost."""
    org_id = await _org_id("Test Org")
    ids = await _seed_snapshots(org_id)

    page_size = 20
    seen: list[int] = []
    offset = 0
    while True:
        snaps = await _list_snapshots(auth_client, limit=page_size, offset=offset)
        if not snaps:
            break
        seen.extend(s["id"] for s in snaps)
        offset += page_size
    assert len(seen) == SEED_COUNT
    assert len(set(seen)) == SEED_COUNT, "a snapshot appeared on two pages"
    assert set(seen) == set(ids)
    # Newest first across the whole walk.
    assert seen == sorted(seen, reverse=True)


async def test_second_page_is_the_next_distinct_block(auth_client):
    """The explicit two-page case from the issue: page 2 is rows 51-55."""
    org_id = await _org_id("Test Org")
    await _seed_snapshots(org_id)

    first = await _list_snapshots(auth_client)
    second = await _list_snapshots(auth_client, limit=DEFAULT_LIMIT, offset=DEFAULT_LIMIT)
    assert len(first) == DEFAULT_LIMIT
    assert len(second) == SEED_COUNT - DEFAULT_LIMIT
    assert not {s["id"] for s in first} & {s["id"] for s in second}
    assert _names(second) == [f"apply-{i:02d}" for i in range(4, -1, -1)]
    assert _names(first)[0] == "apply-54"
    assert _names(second)[-1] == "apply-00"


# --- payload_json survives the cap (guards the unsafe suggestion) --------------


async def test_every_row_keeps_payload_json(auth_client):
    """Every row on a capped page still carries its full payload.

    This is the guard against the issue's second suggestion (metadata-only
    list) being reintroduced: the config page's "Load into import" viewer,
    ``test_v10_config_as_code``'s list assertions and #117's redaction
    tests all read ``payload_json`` off THIS response. Bounding the page
    must not bound the field away.
    """
    org_id = await _org_id("Test Org")
    await _seed_snapshots(org_id)

    for params in ({}, {"limit": 5, "offset": 50}):
        snaps = await _list_snapshots(auth_client, **params)
        assert snaps, "expected a non-empty page"
        for snap in snaps:
            payload = snap["payload_json"]
            assert isinstance(payload, str) and payload, (
                f"snapshot {snap['id']} lost payload_json on a capped page"
            )
            document = json.loads(payload)
            assert document["version"] == 1
            assert document["monitors"][0]["name"] == f"API-{int(snap['name'][6:])}"
            assert document["slos"] == []


# --- #117 masking still applies inside a capped page ---------------------------


async def test_member_reads_stay_masked_on_a_capped_page(auth_client):
    """The cap must not become a masking bypass.

    A member reading the capped page sees every row's header credential
    masked; the human writer reading the very same page sees them whole.
    """
    org_id = await _org_id("Test Org")
    await _seed_snapshots(org_id)

    member = await _make_teammate(auth_client, "pager208@test.io", role="member")
    try:
        resp = await member.get(f"{BASE}/snapshots")
        assert resp.status_code == 200, resp.text
        assert SECRET not in resp.text, "a member read leaked a header credential"
        snaps = resp.json()["items"]
        assert len(snaps) == DEFAULT_LIMIT
        for snap in snaps:
            headers = json.loads(snap["payload_json"])["monitors"][0]["request_headers"]
            assert headers == EXPECTED_MASKED_HEADERS
    finally:
        await member.aclose()

    # The writer sees the full stored document on the same capped page.
    owner_snaps = await _list_snapshots(auth_client)
    assert SECRET in json.dumps(owner_snaps)
    for snap in owner_snaps:
        headers = json.loads(snap["payload_json"])["monitors"][0]["request_headers"]
        assert headers == {"X-API-Key": SECRET}


# --- The bound rejects an over-max limit the way audit.py does ------------------


async def test_over_max_limit_is_rejected_like_the_audit_list(auth_client):
    """``limit``/``offset`` bounds match ``GET /audit/logs`` exactly.

    Both endpoints declare ``Query(default=50, ge=1, le=200)`` /
    ``Query(default=0, ge=0)``, so FastAPI rejects the same out-of-range
    values with the same 422 on both — pinned side by side so a future
    drift on either surface is visible here.
    """
    org_id = await _org_id("Test Org")
    await _seed_snapshots(org_id)

    for query in ("limit=201", "limit=0", "offset=-1"):
        resp = await auth_client.get(f"{BASE}/snapshots?{query}")
        assert resp.status_code == 422, f"{query} must be rejected: {resp.text}"
        audit_resp = await auth_client.get(f"{AUDIT_BASE}?{query}")
        assert audit_resp.status_code == 422, (
            f"audit baseline diverged on {query}: {audit_resp.status_code}"
        )

    # The boundaries themselves are accepted.
    assert (await auth_client.get(f"{BASE}/snapshots?limit={MAX_LIMIT}")).status_code == 200
    assert (await auth_client.get(f"{BASE}/snapshots?limit=1")).status_code == 200
    assert (await auth_client.get(f"{BASE}/snapshots?offset=0")).status_code == 200


# --- Structural: the ISSUED SQL carries the LIMIT (fails pre-fix) ---------------


async def test_list_query_carries_a_limit_and_returns_one_page(
    auth_client, captured_sql
):
    """The load-bearing guard for issue #208 — measures the SQL, not the shape.

    Pre-fix this endpoint issued ``SELECT ... FROM config_snapshots WHERE
    org_id = ? ORDER BY created_at DESC, id DESC`` with NO LIMIT and
    returned all 55 seeded rows. Post-fix the same request must issue a
    LIMIT and return exactly one page.

    Issue #350 added a COUNT query for the envelope's total, so the
    endpoint now issues two reads: a count and the bounded page.
    """
    org_id = await _org_id("Test Org")
    await _seed_snapshots(org_id)
    # Judge only the endpoint's statements, not the seeding INSERTs.
    captured_sql.clear()

    snaps = await _list_snapshots(auth_client)

    reads = _snapshot_reads(captured_sql)
    assert reads, "no query touched config_snapshots — SQL capture is broken"
    # #350: count query + page query = 2 reads.
    assert len(reads) == 2, f"expected count + page reads, got {len(reads)}"
    # One of them must carry LIMIT (the page query).
    page_queries = [q for q in reads if "LIMIT" in q.upper()]
    assert len(page_queries) == 1, (
        f"expected exactly one LIMIT-carrying read, got {len(page_queries)}"
    )
    query = page_queries[0].upper()
    assert "ORDER BY" in query
    # The page actually bounded: 50 of the 55 seeded rows came back.
    assert len(snaps) == DEFAULT_LIMIT
    assert len(snaps) < SEED_COUNT


async def test_offset_page_query_carries_limit_and_offset(auth_client, captured_sql):
    """A non-zero offset pages through SQL too — both bounds are issued."""
    org_id = await _org_id("Test Org")
    await _seed_snapshots(org_id)
    captured_sql.clear()

    snaps = await _list_snapshots(auth_client, limit=10, offset=40)

    reads = _snapshot_reads(captured_sql)
    # #350: count query + page query = 2 reads.
    assert len(reads) == 2
    # The page query must carry both LIMIT and OFFSET.
    page_queries = [
        q for q in reads if "LIMIT" in q.upper() and "OFFSET" in q.upper()
    ]
    assert len(page_queries) == 1, (
        f"the paged snapshot list did not issue both bounds:\n{reads}"
    )
    assert len(snaps) == 10
    assert _names(snaps) == [f"apply-{i:02d}" for i in range(14, 4, -1)]
