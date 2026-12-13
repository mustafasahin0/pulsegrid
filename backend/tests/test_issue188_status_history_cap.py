"""Issue #188: the public status history endpoints must bound their payload.

GET /api/v1/public/status/{slug}/history (and its /status/{slug}/history.json
mirror) is unauthenticated and, before the fix, loaded every org incident
inside the requested window (up to ``months=12``) plus every public timeline
update for those incidents, with no LIMIT anywhere in the chain. A visitor
could pull an unbounded payload from a large org and repeat the request to
multiply the load on the backend process.

The fix bounds each response at ``HISTORY_INCIDENT_LIMIT`` incidents and
``HISTORY_UPDATE_LIMIT`` public updates — newest kept, oldest dropped — and
reports ``truncated=true`` whenever entries were dropped. The public route
also gains the short ``Cache-Control`` the mirror/feed/badge already carry.

Covers:
- Incident cap: an org with more incidents than the cap returns exactly
  HISTORY_INCIDENT_LIMIT (newest first), truncated=true, oldest ids dropped
- Update cap: total public updates in the response stay within
  HISTORY_UPDATE_LIMIT with truncated=true; private (is_public=False) updates
  never appear or count toward the cap
- Boundary: exactly at the cap -> truncated=false and everything present;
  one incident over -> truncated=true with the cap still held
- Under the caps -> truncated=false (no false positive)
- Both entry points (public router + history.json mirror) enforce the cap;
  both carry the short Cache-Control header
"""
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.api.v1.status import HISTORY_INCIDENT_LIMIT, HISTORY_UPDATE_LIMIT
from app.core.database import AsyncSessionLocal
from app.models import Incident, IncidentUpdate, Organization

BASE = "/api/v1"


# --- Helpers ---------------------------------------------------------------------
async def _create_monitor(auth_client, name: str) -> dict:
    resp = await auth_client.post(
        f"{BASE}/monitors",
        json={"name": name, "url": f"https://{name.lower()}.test.io/health"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _org_id(slug: str) -> int:
    async with AsyncSessionLocal() as session:
        org = (
            await session.scalars(select(Organization).where(Organization.slug == slug))
        ).one()
        return org.id


async def _bulk_incidents(org_id: int, monitor_id: int, count: int) -> list[int]:
    """Insert ``count`` resolved incidents one minute apart, ending now.

    Returns the incident ids oldest-first. Direct DB writes keep the test
    fast (500+ API calls would also fire dispatch side effects this cap test
    does not exercise).
    """
    now = datetime.now(UTC)
    async with AsyncSessionLocal() as session:
        objs = [
            Incident(
                org_id=org_id,
                monitor_id=monitor_id,
                title=f"Bulk incident {i}",
                severity="major",
                status="resolved",
                started_at=now - timedelta(minutes=count - i),
                resolved_at=now - timedelta(minutes=count - i) + timedelta(minutes=5),
            )
            for i in range(count)
        ]
        session.add_all(objs)
        await session.flush()
        ids = [o.id for o in objs]
        await session.commit()
    return ids


async def _bulk_updates(incident_ids: list[int], per_incident: int, *, private: int = 0) -> None:
    """Attach ``per_incident`` public updates (one minute apart) to each incident."""
    base = datetime.now(UTC) - timedelta(hours=2)
    async with AsyncSessionLocal() as session:
        for inc_id in incident_ids:
            for j in range(per_incident):
                session.add(
                    IncidentUpdate(
                        incident_id=inc_id,
                        message=f"Update {inc_id}-{j}",
                        is_public=True,
                        status="resolved",
                        created_at=base + timedelta(minutes=j),
                    )
                )
            for j in range(private):
                session.add(
                    IncidentUpdate(
                        incident_id=inc_id,
                        message=f"PRIVATE {inc_id}-{j}",
                        is_public=False,
                        status="resolved",
                        created_at=base + timedelta(minutes=j),
                    )
                )
        await session.commit()


def _total_incidents(body: dict) -> int:
    return sum(len(m["incidents"]) for m in body["months"])


def _total_updates(body: dict) -> int:
    return sum(len(inc["updates"]) for m in body["months"] for inc in m["incidents"])


async def _fetch_history(client) -> dict:
    resp = await client.get(
        f"{BASE}/public/status/test-org/history", params={"months": 12}
    )
    assert resp.status_code == 200, resp.text
    return resp


# --- Incident cap -------------------------------------------------------------------
async def test_history_incident_cap_bounds_payload(auth_client, client):
    """More incidents than the cap -> exactly cap incidents, newest kept."""
    monitor = await _create_monitor(auth_client, "Bulk Monitor")
    org_id = await _org_id("test-org")
    ids = await _bulk_incidents(org_id, monitor["id"], HISTORY_INCIDENT_LIMIT + 50)

    # Public surface: drop the auth header.
    client.headers.pop("Authorization", None)
    body = (await _fetch_history(client)).json()

    assert body["truncated"] is True
    assert _total_incidents(body) == HISTORY_INCIDENT_LIMIT
    kept = {inc["id"] for m in body["months"] for inc in m["incidents"]}
    assert len(kept) == HISTORY_INCIDENT_LIMIT
    assert max(ids) in kept  # the newest incidents survive
    assert min(ids) not in kept  # the oldest are dropped


# --- Update cap ---------------------------------------------------------------------
async def test_history_update_cap_bounds_payload(auth_client, client):
    """A flood of public updates stays within the update cap; privates stay out."""
    monitor = await _create_monitor(auth_client, "Update Flood Monitor")
    org_id = await _org_id("test-org")
    ids = await _bulk_incidents(org_id, monitor["id"], 5)
    # 5 incidents x cap public updates = far more than the response may carry.
    await _bulk_updates(ids, HISTORY_UPDATE_LIMIT, private=3)

    client.headers.pop("Authorization", None)
    body = (await _fetch_history(client)).json()

    assert body["truncated"] is True
    assert 0 < _total_updates(body) <= HISTORY_UPDATE_LIMIT
    messages = [
        u["message"]
        for m in body["months"]
        for inc in m["incidents"]
        for u in inc["updates"]
    ]
    assert not any(msg.startswith("PRIVATE") for msg in messages)


# --- Cap boundary ---------------------------------------------------------------------
async def test_history_cap_boundary_exact_vs_one_over(auth_client, client):
    """Exactly at the cap is not truncation; one incident over is."""
    monitor = await _create_monitor(auth_client, "Boundary Monitor")
    org_id = await _org_id("test-org")
    await _bulk_incidents(org_id, monitor["id"], HISTORY_INCIDENT_LIMIT)

    client.headers.pop("Authorization", None)
    body = (await _fetch_history(client)).json()
    assert body["truncated"] is False  # nothing was dropped
    assert _total_incidents(body) == HISTORY_INCIDENT_LIMIT

    await _bulk_incidents(org_id, monitor["id"], 1)
    body = (await _fetch_history(client)).json()
    assert body["truncated"] is True  # the oldest incident was dropped
    assert _total_incidents(body) == HISTORY_INCIDENT_LIMIT


# --- No false positive under the caps ---------------------------------------------------
async def test_history_small_org_not_truncated(auth_client, client):
    """A small org's payload is complete and flagged truncated=false."""
    monitor = await _create_monitor(auth_client, "Small Monitor")
    org_id = await _org_id("test-org")
    ids = await _bulk_incidents(org_id, monitor["id"], 2)
    await _bulk_updates(ids[:1], 3)

    client.headers.pop("Authorization", None)
    body = (await _fetch_history(client)).json()

    assert body["truncated"] is False
    assert _total_incidents(body) == 2
    assert _total_updates(body) == 3


# --- Mirror + cache headers ---------------------------------------------------------------
async def test_history_json_mirror_bounded_and_cache_control(auth_client, client):
    """The history.json mirror caps too, and both routes carry short caching."""
    monitor = await _create_monitor(auth_client, "Mirror Monitor")
    org_id = await _org_id("test-org")
    await _bulk_incidents(org_id, monitor["id"], HISTORY_INCIDENT_LIMIT + 10)

    client.headers.pop("Authorization", None)
    resp = await client.get(
        f"{BASE}/status/test-org/history.json", params={"months": 12}
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["truncated"] is True
    assert _total_incidents(body) == HISTORY_INCIDENT_LIMIT
    assert resp.headers.get("cache-control") == "max-age=60"

    # The public route gains the same short cache as the mirror/feed/badge.
    resp = await _fetch_history(client)
    assert resp.headers.get("cache-control") == "max-age=60"
