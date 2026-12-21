"""Plan catalog + subscription reads (Phase 1 billing).

No Stripe configuration is needed for reads: the catalog and the
``none`` subscription state must work with billing unconfigured, and
``available`` must flip when a price ID is configured.
"""
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import settings
from app.main import app


async def _make_member(auth_client, email: str, name: str) -> AsyncClient:
    resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": "member"}
    )
    assert resp.status_code == 201, resp.text
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    accept = await ac.post(
        "/api/v1/auth/accept-invite",
        json={"token": resp.json()["token"], "password": "teammatepass1", "name": name},
    )
    assert accept.status_code == 200, accept.text
    ac.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    return ac


async def test_plans_unconfigured_marks_paid_unavailable(auth_client):
    resp = await auth_client.get("/api/v1/billing/plans")
    assert resp.status_code == 200, resp.text
    plans = {p["plan_id"]: p for p in resp.json()}
    assert set(plans) == {"free", "pro", "enterprise"}
    assert plans["free"] == {
        "plan_id": "free",
        "label": "Free",
        "max_monitors": 3,
        "seat_limit": None,
        "available": True,
        "trial_days": None,
    }
    assert plans["pro"]["max_monitors"] == 25
    assert plans["pro"]["available"] is False
    assert plans["enterprise"]["max_monitors"] == 100
    assert plans["enterprise"]["available"] is False
    # No Stripe secret leaks into the response.
    assert "sk_" not in resp.text and "whsec_" not in resp.text


async def test_plans_available_when_price_configured(auth_client, monkeypatch):
    monkeypatch.setattr(settings, "stripe_price_pro_monthly", "price_pro_1")
    resp = await auth_client.get("/api/v1/billing/plans")
    assert resp.status_code == 200, resp.text
    plans = {p["plan_id"]: p for p in resp.json()}
    assert plans["pro"]["available"] is True
    assert plans["enterprise"]["available"] is False


async def test_plans_require_authentication(client):
    resp = await client.get("/api/v1/billing/plans")
    assert resp.status_code == 401


async def test_member_can_read_plans_and_subscription(auth_client):
    member = await _make_member(auth_client, "member@test.io", "Member")
    resp = await member.get("/api/v1/billing/plans")
    assert resp.status_code == 200, resp.text

    sub = await member.get("/api/v1/billing/subscription")
    assert sub.status_code == 200, sub.text
    body = sub.json()
    # Fresh org: no billing row yet — plan falls back to the org row.
    assert body["status"] == "none"
    assert body["plan"] == "free"
    assert body["max_monitors"] == 3
    assert body["plan_tier"] == "free"
    assert body["seat_limit"] is None
    assert body["member_count"] == 2
    assert body["current_period_end"] is None


async def test_subscription_requires_authentication(client):
    resp = await client.get("/api/v1/billing/subscription")
    assert resp.status_code == 401


def test_catalog_matches_plan_limits():
    from app.core.billing import PLAN_CATALOG, plan_price

    assert PLAN_CATALOG["free"].max_monitors == 3
    assert PLAN_CATALOG["pro"].max_monitors == 25
    assert PLAN_CATALOG["enterprise"].max_monitors == 100
    # Free has no price; unconfigured paid plans have none either.
    assert plan_price(settings, "free") is None
    assert plan_price(settings, "pro") is None
    assert plan_price(settings, "unknown") is None


@pytest.mark.parametrize("status", ["active", "trialing", "canceled"])
def test_status_mapping_sets(status):
    from app.core.billing import DOWNGRADE_STATUSES, GRANT_STATUSES

    if status in ("active", "trialing"):
        assert status in GRANT_STATUSES
    else:
        assert status in DOWNGRADE_STATUSES
