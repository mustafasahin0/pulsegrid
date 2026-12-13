"""Regression tests for #162: the impact report priced incidents off the
last-created profile per service instead of the highest-cost one.

``downtime_impact`` documents worst-case pricing — an incident is priced
by the highest ``cost_per_minute_usd`` among its monitor's linked
services (ties → lowest id) — but it collapsed all org profiles into a
``{service_id: profile}`` dict built from an id-ascending query, so only
the most recently created profile per service survived; every earlier
profile was silently discarded before ``_match_profile`` ever compared
costs. Duplicate profiles per service are freely creatable (no unique
constraint or duplicate check), so an org with a $500/min profile
shadowed by a later $1/min profile saw a 10-minute incident reported at
$10 instead of the documented $5,000. PATCH re-pricing reordered which
profile won the same way.

The fix keeps ALL profiles per service and lets the existing
``min(candidates, key=(-cost, id))`` selection run over the full set,
matching the documented semantics. No race is involved — the collapse is
deterministic for sequentially created profiles, so these tests need no
blinding: they fail at the unfixed head whenever the pricier profile is
not the last-created one, and pass at every fixed head regardless of
creation order.

Covers:
- two profiles on one service: the report prices at the higher rate
  regardless of creation order (both orders, against a cheap org-wide
  fallback that must stay unused once a service profile matches)
- PATCH re-pricing: after re-pricing a profile the report tracks the
  true highest rate across all of the service's profiles
"""
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models import Incident, Organization

BASE = "/api/v1/cost-profiles"


# --- Helpers (same shapes as tests/test_v10_downtime_impact.py) ----------------
async def _create_monitor(auth_client, name: str) -> dict:
    resp = await auth_client.post(
        "/api/v1/monitors",
        json={"name": name, "url": f"https://{name.lower()}.test.io/health"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_service(auth_client, name: str) -> dict:
    resp = await auth_client.post("/api/v1/services", json={"name": name})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _link_monitor(auth_client, service_id: int, monitor_id: int) -> None:
    resp = await auth_client.post(f"/api/v1/services/{service_id}/monitors/{monitor_id}")
    assert resp.status_code == 201, resp.text


async def _create_profile(auth_client, name: str, **overrides) -> dict:
    payload = {"name": name}
    payload.update(overrides)
    resp = await auth_client.post(BASE, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _impact(auth_client, days: int = 30) -> dict:
    resp = await auth_client.get(f"{BASE}/impact", params={"days": days})
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _seed_incident(
    *,
    monitor_id: int | None = None,
    title: str = "Seed outage",
    severity: str = "major",
    started_minutes_ago: float = 20.0,
    duration_minutes: float = 10.0,
) -> int:
    """Insert a resolved incident with exact timestamps directly."""
    started = datetime.now(UTC) - timedelta(minutes=started_minutes_ago)
    resolved = started + timedelta(minutes=duration_minutes)
    async with AsyncSessionLocal() as db:
        org_id = await db.scalar(
            select(Organization.id).where(Organization.name == "Test Org")
        )
        incident = Incident(
            org_id=org_id,
            monitor_id=monitor_id,
            title=title,
            severity=severity,
            status="resolved",
            started_at=started,
            resolved_at=resolved,
        )
        db.add(incident)
        await db.commit()
        await db.refresh(incident)
        return incident.id


async def _setup_linked_service(auth_client) -> tuple[dict, dict]:
    """Cheap org-wide fallback + one service + one monitor linked to it."""
    await _create_profile(auth_client, "Fallback", cost_per_minute_usd=5.0)
    svc = await _create_service(auth_client, "Checkout")
    monitor = await _create_monitor(auth_client, "Checkout-api")
    await _link_monitor(auth_client, svc["id"], monitor["id"])
    return svc, monitor


# --- Tests ---------------------------------------------------------------------
@pytest.mark.parametrize(
    "first_rate,second_rate",
    [(500.0, 1.0), (1.0, 500.0)],
)
async def test_impact_prices_highest_profile_regardless_of_creation_order(
    auth_client, first_rate: float, second_rate: float
):
    svc, monitor = await _setup_linked_service(auth_client)
    await _create_profile(
        auth_client, "Early", service_id=svc["id"], cost_per_minute_usd=first_rate
    )
    await _create_profile(
        auth_client, "Later", service_id=svc["id"], cost_per_minute_usd=second_rate
    )
    await _seed_incident(monitor_id=monitor["id"])

    report = await _impact(auth_client)
    assert report["incident_count"] == 1
    assert report["total_downtime_minutes"] == 10.0
    # Worst case: the HIGHER of the two rates prices the incident, no
    # matter which one was created last. At the unfixed head the
    # (500, 1) order reports 10 × $1 = $10 instead of $5,000.
    assert report["total_cost_usd"] == max(first_rate, second_rate) * 10.0
    # The org-wide $5/min fallback must not apply once a service profile
    # matches (10 × $5 = $50 would also mean the wrong profile won).
    assert report["total_sla_penalty_usd"] == 0.0


async def test_impact_repricing_tracks_highest_profile_after_patch(auth_client):
    svc, monitor = await _setup_linked_service(auth_client)
    high = await _create_profile(
        auth_client, "High", service_id=svc["id"], cost_per_minute_usd=500.0
    )
    await _create_profile(
        auth_client, "Low", service_id=svc["id"], cost_per_minute_usd=1.0
    )
    await _seed_incident(monitor_id=monitor["id"])

    # At the unfixed head "Low" (created last) shadows "High": $10, not
    # the documented worst case $5,000.
    report = await _impact(auth_client)
    assert report["total_cost_usd"] == 5000.0

    # Re-price "High" below its original rate but still above "Low".
    resp = await auth_client.patch(
        f"{BASE}/{high['id']}", json={"cost_per_minute_usd": 2.0}
    )
    assert resp.status_code == 200, resp.text
    report = await _impact(auth_client)
    # Highest across ALL of the service's profiles is now $2/min ($2 > $1).
    assert report["total_cost_usd"] == 20.0
