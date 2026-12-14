"""Issue #350 regression tests: the snapshot list carries the true total.

The issue body states two consequences of #208's pagination landing without
a frontend update:

1. The config page's "Snapshots" KPI renders ``snapshots.length`` — the
   loaded page length (at most 50) — as "applied imports recorded". For any
   org with more than 50 snapshots the KPI silently under-reports.

2. History beyond the newest 50 is unreachable in the UI: the response
   carries no total, so the client cannot know more history exists.

The fix wraps the bare list in a ``ConfigSnapshotListResponse`` envelope
(``items`` / ``total`` / ``limit`` / ``offset``), mirroring
``AuditLogListResponse``, so the client can report the org's true count and
paginate through the full history.

Assertions are derived from the ISSUE BODY, not from the implementation.
The load-bearing guard is: ``total`` must equal the org's true snapshot
count, not the page length.  This fails on the pre-fix head (which returned
a bare list with no total at all) and passes post-fix.
"""
import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models import ConfigSnapshot, Organization

BASE = "/api/v1/config"

#: Seeded history: more than one default page, so total != page length.
SEED_COUNT = 55
DEFAULT_LIMIT = 50

BASE_TIME = datetime(2026, 12, 1, 12, 0, 0, tzinfo=UTC)


async def _org_id(name: str) -> int:
    async with AsyncSessionLocal() as db:
        return (
            await db.scalars(select(Organization.id).where(Organization.name == name))
        ).one()


def _payload(index: int) -> str:
    return json.dumps(
        {
            "version": 1,
            "monitors": [
                {
                    "name": f"API-{index}",
                    "url": "https://api.test.io/health",
                    "request_headers": {},
                    "request_body": "{}",
                }
            ],
            "slos": [],
        }
    )


async def _seed_snapshots(org_id: int, count: int = SEED_COUNT) -> None:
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
        await db.commit()


# --- The envelope carries the true total, not the page length -------------------


async def test_total_reflects_true_count_not_page_length(auth_client):
    """The issue's core complaint: total must be the org's true count.

    With 55 seeded snapshots and a default limit of 50, the response's
    ``total`` must be 55 (the true count), not 50 (the page length).
    Pre-fix the response was a bare list with no total at all.
    """
    org_id = await _org_id("Test Org")
    await _seed_snapshots(org_id)

    resp = await auth_client.get(f"{BASE}/snapshots")
    assert resp.status_code == 200, resp.text
    body = resp.json()

    # The envelope shape: items, total, limit, offset.
    assert "items" in body, f"response is not an envelope: {list(body.keys())}"
    assert "total" in body
    assert "limit" in body
    assert "offset" in body

    # The load-bearing assertion: total is the TRUE count, not the page length.
    assert body["total"] == SEED_COUNT, (
        f"total={body['total']} must equal the org's true snapshot count "
        f"({SEED_COUNT}), not the page length ({len(body['items'])})"
    )
    # The page is still bounded.
    assert len(body["items"]) == DEFAULT_LIMIT
    assert body["total"] > len(body["items"]), (
        "total must exceed the page length when history spans multiple pages"
    )


async def test_envelope_echoes_request_parameters(auth_client):
    """limit and offset in the response echo the request."""
    org_id = await _org_id("Test Org")
    await _seed_snapshots(org_id)

    resp = await auth_client.get(f"{BASE}/snapshots", params={"limit": 10, "offset": 20})
    assert resp.status_code == 200, resp.text
    body = resp.json()

    assert body["limit"] == 10
    assert body["offset"] == 20
    assert body["total"] == SEED_COUNT
    assert len(body["items"]) == 10


async def test_total_is_zero_for_empty_history(auth_client):
    """An org with no snapshots reports total=0, not a missing field."""
    # Use a fresh org with no snapshots.
    import httpx
    from httpx import ASGITransport

    from app.main import app

    ac = httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    resp = await ac.post(
        "/api/v1/auth/register",
        json={
            "email": "empty350@test.io",
            "password": "supersecret1",
            "full_name": "Empty Org",
            "org_name": "Empty Org 350",
        },
    )
    assert resp.status_code == 201, resp.text
    ac.headers["Authorization"] = f"Bearer {resp.json()['access_token']}"
    try:
        snap_resp = await ac.get(f"{BASE}/snapshots")
        assert snap_resp.status_code == 200, snap_resp.text
        body = snap_resp.json()
        assert body["total"] == 0
        assert body["items"] == []
    finally:
        await ac.aclose()


async def test_pagination_reaches_history_beyond_first_page(auth_client):
    """The issue's second consequence: history past page 1 is reachable.

    With the envelope's total, a client can compute how many pages exist
    and request them.  This test proves the API supports reaching the oldest
    snapshots via offset paging.
    """
    org_id = await _org_id("Test Org")
    await _seed_snapshots(org_id)

    # First page: newest 25.
    resp1 = await auth_client.get(f"{BASE}/snapshots", params={"limit": 25, "offset": 0})
    assert resp1.status_code == 200
    body1 = resp1.json()
    assert body1["total"] == SEED_COUNT
    first_names = [s["name"] for s in body1["items"]]
    assert first_names[0] == "apply-54"  # newest

    # Second page: next 25.
    resp2 = await auth_client.get(f"{BASE}/snapshots", params={"limit": 25, "offset": 25})
    assert resp2.status_code == 200
    body2 = resp2.json()
    second_names = [s["name"] for s in body2["items"]]
    assert second_names[0] == "apply-29"

    # Third page: the oldest 5.
    resp3 = await auth_client.get(f"{BASE}/snapshots", params={"limit": 25, "offset": 50})
    assert resp3.status_code == 200
    body3 = resp3.json()
    third_names = [s["name"] for s in body3["items"]]
    assert third_names[-1] == "apply-00"  # oldest

    # All three pages together cover the full history, no overlaps.
    all_names = first_names + second_names + third_names
    assert len(all_names) == SEED_COUNT
    assert len(set(all_names)) == SEED_COUNT
