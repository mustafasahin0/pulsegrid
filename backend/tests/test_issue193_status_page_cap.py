"""Issue #193: the public status page payload must bound its incident/update load.

GET /api/v1/status/{slug} is unauthenticated and, before the fix, loaded every
non-resolved incident the org ever opened (``status != "resolved"`` carries no
time bound) plus every incident resolved in the last 7 days, then every
``is_public`` IncidentUpdate for that whole set — with no LIMIT anywhere in the
chain. Manual incident creation and inbound auto-create are not deduped by the
worker, so the open set grows without bound and every visitor's page load
recomputed all of it.

The fix caps the payload at ``STATUS_PAGE_OPEN_INCIDENT_LIMIT`` open and
``STATUS_PAGE_RESOLVED_INCIDENT_LIMIT`` recently-resolved incidents — separate
budgets, so neither list can starve the other — and
``STATUS_PAGE_UPDATE_LIMIT`` public updates in total, reporting
``truncated=true`` whenever entries were dropped. The route also gains the
short ``Cache-Control`` the badge/feed/history routes already carry.

Covers:
- Open-incident cap: more open incidents than the cap -> exactly the cap
  (newest first), truncated=true, oldest ids dropped
- Recently-resolved cap: same for the 7-day resolved list
- Independent budgets: flooding BOTH lists still yields each list's own cap —
  a resolved flood cannot hide active outages, an open flood cannot hide the
  recently-resolved history
- Update cap: the public-update total stays within the cap with
  truncated=true; private (is_public=False) updates never appear and never
  count toward the cap
- Boundary: exactly at the caps -> truncated=false and everything present;
  one incident over -> truncated=true with the cap still held
- Small org: complete payload, truncated=false (no false positive)
- The route carries the short Cache-Control header
"""
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.api.v1.status import (
    STATUS_PAGE_OPEN_INCIDENT_LIMIT,
    STATUS_PAGE_RESOLVED_INCIDENT_LIMIT,
    STATUS_PAGE_UPDATE_LIMIT,
)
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


async def _bulk_incidents(
    org_id: int,
    monitor_id: int,
    count: int,
    *,
    status: str = "investigating",
    resolved: bool = False,
) -> list[int]:
    """Insert ``count`` incidents one minute apart, ending now.

    ``resolved=True`` stamps ``status="resolved"`` and a ``resolved_at`` a few
    minutes after ``started_at``, inside the 7-day window the page reports.
    Returns the incident ids oldest-first. Direct DB writes keep the test fast
    (hundreds of API calls would also fire dispatch side effects this cap test
    does not exercise).
    """
    now = datetime.now(UTC)
    async with AsyncSessionLocal() as session:
        objs = []
        for i in range(count):
            started_at = now - timedelta(minutes=count - i)
            objs.append(
                Incident(
                    org_id=org_id,
                    monitor_id=monitor_id,
                    title=f"Bulk incident {i}",
                    severity="major",
                    status="resolved" if resolved else status,
                    started_at=started_at,
                    resolved_at=started_at + timedelta(minutes=5) if resolved else None,
                )
            )
        session.add_all(objs)
        await session.flush()
        ids = [o.id for o in objs]
        await session.commit()
    return ids


async def _bulk_updates(
    incident_ids: list[int], per_incident: int, *, private: int = 0
) -> None:
    """Attach ``per_incident`` public updates (one minute apart) to each incident."""
    base = datetime.now(UTC) - timedelta(minutes=per_incident + 10)
    async with AsyncSessionLocal() as session:
        for inc_id in incident_ids:
            for j in range(per_incident):
                session.add(
                    IncidentUpdate(
                        incident_id=inc_id,
                        message=f"Update {inc_id}-{j}",
                        is_public=True,
                        status="investigating",
                        created_at=base + timedelta(minutes=j),
                    )
                )
            for j in range(private):
                session.add(
                    IncidentUpdate(
                        incident_id=inc_id,
                        message=f"PRIVATE {inc_id}-{j}",
                        is_public=False,
                        status="investigating",
                        created_at=base + timedelta(minutes=j),
                    )
                )
        await session.commit()


async def _fetch_status_page(client):
    """GET the public status page with the auth header dropped."""
    client.headers.pop("Authorization", None)
    resp = await client.get(f"{BASE}/status/test-org")
    assert resp.status_code == 200, resp.text
    return resp


def _all_incidents(body: dict) -> list[dict]:
    return [*body["open_incidents"], *body["recently_resolved_incidents"]]


def _total_updates(body: dict) -> int:
    return sum(len(inc["updates"]) for inc in _all_incidents(body))


# --- Open-incident cap -------------------------------------------------------------
async def test_status_page_open_incident_cap_bounds_payload(auth_client, client):
    """More open incidents than the cap -> exactly cap open incidents, newest kept."""
    monitor = await _create_monitor(auth_client, "Open Flood Monitor")
    org_id = await _org_id("test-org")
    ids = await _bulk_incidents(
        org_id, monitor["id"], STATUS_PAGE_OPEN_INCIDENT_LIMIT + 50
    )

    body = (await _fetch_status_page(client)).json()

    assert body["truncated"] is True
    assert len(body["open_incidents"]) == STATUS_PAGE_OPEN_INCIDENT_LIMIT
    kept = {inc["id"] for inc in body["open_incidents"]}
    assert len(kept) == STATUS_PAGE_OPEN_INCIDENT_LIMIT
    assert max(ids) in kept  # the newest open incidents survive
    assert min(ids) not in kept  # the oldest are dropped
    # Newest-first ordering is preserved for the survivors.
    started = [inc["started_at"] for inc in body["open_incidents"]]
    assert started == sorted(started, reverse=True)


# --- Recently-resolved cap -----------------------------------------------------------
async def test_status_page_resolved_incident_cap_bounds_payload(auth_client, client):
    """More incidents resolved in the last 7 days than the cap -> capped list."""
    monitor = await _create_monitor(auth_client, "Resolved Flood Monitor")
    org_id = await _org_id("test-org")
    ids = await _bulk_incidents(
        org_id,
        monitor["id"],
        STATUS_PAGE_RESOLVED_INCIDENT_LIMIT + 50,
        resolved=True,
    )

    body = (await _fetch_status_page(client)).json()

    assert body["truncated"] is True
    assert len(body["open_incidents"]) == 0
    assert (
        len(body["recently_resolved_incidents"]) == STATUS_PAGE_RESOLVED_INCIDENT_LIMIT
    )
    kept = {inc["id"] for inc in body["recently_resolved_incidents"]}
    assert max(ids) in kept and min(ids) not in kept


# --- Independent budgets ---------------------------------------------------------------
async def test_status_page_open_and_resolved_budgets_are_independent(
    auth_client, client
):
    """Flooding both lists yields each list's own cap — neither starves the other.

    A single shared cap ordered by ``started_at`` would let the newer of the
    two floods evict the other entirely; a long-running open incident (started
    long ago) could be dropped in favour of newer resolved ones, hiding an
    active outage from the public page.
    """
    monitor = await _create_monitor(auth_client, "Both Flood Monitor")
    org_id = await _org_id("test-org")
    open_ids = await _bulk_incidents(
        org_id, monitor["id"], STATUS_PAGE_OPEN_INCIDENT_LIMIT + 50
    )
    # Started interleaved with (and partly after) the open flood so a shared
    # started_at-ordered cap would evict one side.
    resolved_ids = await _bulk_incidents(
        org_id,
        monitor["id"],
        STATUS_PAGE_RESOLVED_INCIDENT_LIMIT + 50,
        resolved=True,
    )

    body = (await _fetch_status_page(client)).json()

    assert body["truncated"] is True
    assert len(body["open_incidents"]) == STATUS_PAGE_OPEN_INCIDENT_LIMIT
    assert (
        len(body["recently_resolved_incidents"])
        == STATUS_PAGE_RESOLVED_INCIDENT_LIMIT
    )
    # Both sides keep their newest entries despite the other side's flood.
    kept_open = {inc["id"] for inc in body["open_incidents"]}
    kept_resolved = {inc["id"] for inc in body["recently_resolved_incidents"]}
    assert max(open_ids) in kept_open
    assert max(resolved_ids) in kept_resolved
    assert kept_open.isdisjoint(kept_resolved)


# --- Update cap --------------------------------------------------------------------------
async def test_status_page_update_cap_bounds_payload(auth_client, client):
    """A public-update flood stays within the update cap; privates stay out."""
    monitor = await _create_monitor(auth_client, "Update Flood Monitor")
    org_id = await _org_id("test-org")
    ids = await _bulk_incidents(org_id, monitor["id"], 2)
    # Far more public updates than the response may carry, on two incidents so
    # the cap is genuinely global rather than per-incident.
    await _bulk_updates(ids, STATUS_PAGE_UPDATE_LIMIT, private=5)

    body = (await _fetch_status_page(client)).json()

    assert body["truncated"] is True
    assert 0 < _total_updates(body) <= STATUS_PAGE_UPDATE_LIMIT
    messages = [u["message"] for inc in _all_incidents(body) for u in inc["updates"]]
    assert not any(msg.startswith("PRIVATE") for msg in messages)
    # Newest updates survive, oldest are dropped.
    newest = f"Update {ids[-1]}-{STATUS_PAGE_UPDATE_LIMIT - 1}"
    oldest = f"Update {ids[0]}-0"
    assert newest in messages
    assert oldest not in messages


# --- Cap boundary --------------------------------------------------------------------------
async def test_status_page_cap_boundary_exact_vs_one_over(auth_client, client):
    """Exactly at the caps is not truncation; one incident over is."""
    monitor = await _create_monitor(auth_client, "Boundary Monitor")
    org_id = await _org_id("test-org")
    await _bulk_incidents(
        org_id, monitor["id"], STATUS_PAGE_OPEN_INCIDENT_LIMIT
    )
    await _bulk_incidents(
        org_id,
        monitor["id"],
        STATUS_PAGE_RESOLVED_INCIDENT_LIMIT,
        resolved=True,
    )

    body = (await _fetch_status_page(client)).json()
    assert body["truncated"] is False  # nothing was dropped
    assert len(body["open_incidents"]) == STATUS_PAGE_OPEN_INCIDENT_LIMIT
    assert (
        len(body["recently_resolved_incidents"]) == STATUS_PAGE_RESOLVED_INCIDENT_LIMIT
    )

    await _bulk_incidents(org_id, monitor["id"], 1)
    body = (await _fetch_status_page(client)).json()
    assert body["truncated"] is True  # the oldest open incident was dropped
    assert len(body["open_incidents"]) == STATUS_PAGE_OPEN_INCIDENT_LIMIT


# --- No false positive under the caps --------------------------------------------------------
async def test_status_page_small_org_not_truncated(auth_client, client):
    """A small org's payload is complete and flagged truncated=false."""
    monitor = await _create_monitor(auth_client, "Small Monitor")
    org_id = await _org_id("test-org")
    open_ids = await _bulk_incidents(org_id, monitor["id"], 2)
    await _bulk_incidents(org_id, monitor["id"], 1, resolved=True)
    await _bulk_updates(open_ids[:1], 3)

    body = (await _fetch_status_page(client)).json()

    assert body["truncated"] is False
    assert len(body["open_incidents"]) == 2
    assert len(body["recently_resolved_incidents"]) == 1
    assert _total_updates(body) == 3


# --- Cache header ----------------------------------------------------------------------------
async def test_status_page_carries_short_cache_control(auth_client, client):
    """The public route gains the badge/feed/history short cache (issue #193)."""
    monitor = await _create_monitor(auth_client, "Cache Monitor")
    org_id = await _org_id("test-org")
    await _bulk_incidents(org_id, monitor["id"], 1)

    resp = await _fetch_status_page(client)
    assert resp.headers.get("cache-control") == "max-age=60"
