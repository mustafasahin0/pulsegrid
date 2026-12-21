"""Cross-tenant isolation for billing (Phase 1).

A verified webhook event for Org A must never touch Org B's plan or
billing row; checkouts are org-scoped and member-gated per org.
"""
import hashlib
import hmac
import json
import time

import httpx
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.api.v1 import billing as billing_module
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import Membership, Organization, OrgBilling

SECRET = "whsec_test_fake"


async def _register_extra_client(email: str, org_name: str) -> AsyncClient:
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    resp = await ac.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "supersecret1",
            "full_name": "Other Owner",
            "org_name": org_name,
        },
    )
    assert resp.status_code == 201, resp.text
    ac.headers["Authorization"] = f"Bearer {resp.json()['access_token']}"
    return ac


async def _org_id(name: str) -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(Organization.id).where(Organization.name == name))


async def _billing_row(org_id: int):
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(OrgBilling).where(OrgBilling.org_id == org_id))


async def _org_state(org_id: int):
    async with AsyncSessionLocal() as db:
        org = await db.get(Organization, org_id)
        return org.plan, org.max_monitors


async def test_webhook_for_org_a_leaves_org_b_untouched(auth_client, monkeypatch):
    monkeypatch.setattr(settings, "stripe_webhook_secret", SECRET)
    monkeypatch.setattr(settings, "stripe_price_pro_monthly", "price_pro_1")
    other = await _register_extra_client("other@test.io", "Other Org")
    org_a_id = await _org_id("Test Org")
    org_b_id = await _org_id("Other Org")

    payload = {
        "id": "sub_a",
        "object": "subscription",
        "status": "active",
        "customer": "cus_a",
        "items": {
            "data": [
                {
                    "price": {"id": "price_pro_1"},
                    "quantity": 1,
                    "current_period_end": int(time.time()) + 86400,
                }
            ]
        },
        "metadata": {"org_id": str(org_a_id)},
    }
    body = json.dumps(
        {
            "id": "evt_a_1",
            "type": "customer.subscription.created",
            "created": int(time.time()),
            "data": {"object": payload},
        }
    ).encode()
    ts = int(time.time())
    digest = hmac.new(
        SECRET.encode(), str(ts).encode() + b"." + body, hashlib.sha256
    ).hexdigest()
    resp = await auth_client.post(
        "/api/v1/billing/webhook",
        content=body,
        headers={"stripe-signature": f"t={ts},v1={digest}"},
    )
    assert resp.status_code == 200, resp.text

    assert await _org_state(org_a_id) == ("pro", 25)
    assert await _org_state(org_b_id) == ("free", 3)
    assert await _billing_row(org_b_id) is None

    view = await other.get("/api/v1/billing/subscription")
    assert view.status_code == 200, view.text
    assert view.json()["org_id"] == org_b_id
    assert view.json()["status"] == "none"


async def test_checkout_by_org_b_does_not_touch_org_a(auth_client, monkeypatch):
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test_fake")
    monkeypatch.setattr(settings, "stripe_price_pro_monthly", "price_pro_1")

    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/v1/customers":
            return httpx.Response(200, json={"id": "cus_b", "object": "customer"})
        return httpx.Response(
            200,
            json={
                "id": "cs_b",
                "object": "checkout.session",
                "url": "https://checkout.stripe.test/cs_b",
            },
        )

    from app.core.stripe_client import StripeClient

    monkeypatch.setattr(
        billing_module,
        "_build_stripe_client",
        lambda: StripeClient(
            "sk_test_fake", transport=httpx.MockTransport(handler)
        ),
    )

    other = await _register_extra_client("other@test.io", "Other Org")
    org_a_id = await _org_id("Test Org")
    org_b_id = await _org_id("Other Org")
    resp = await other.post("/api/v1/billing/checkout", json={"plan_id": "pro"})
    assert resp.status_code == 200, resp.text

    row_b = await _billing_row(org_b_id)
    assert row_b is not None and row_b.stripe_customer_id == "cus_b"
    assert await _billing_row(org_a_id) is None
    assert await _org_state(org_a_id) == ("free", 3)


async def test_member_of_org_b_cannot_checkout(auth_client, monkeypatch):
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test_fake")
    monkeypatch.setattr(settings, "stripe_price_pro_monthly", "price_pro_1")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"id": "cus_x", "object": "customer"})

    from app.core.stripe_client import StripeClient

    monkeypatch.setattr(
        billing_module,
        "_build_stripe_client",
        lambda: StripeClient(
            "sk_test_fake", transport=httpx.MockTransport(handler)
        ),
    )

    invite = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": "member@test.io", "role": "member"}
    )
    assert invite.status_code == 201, invite.text
    member = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    accept = await member.post(
        "/api/v1/auth/accept-invite",
        json={
            "token": invite.json()["token"],
            "password": "teammatepass1",
            "name": "Member",
        },
    )
    assert accept.status_code == 200, accept.text
    member.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    resp = await member.post("/api/v1/billing/checkout", json={"plan_id": "pro"})
    assert resp.status_code == 403


async def test_portal_for_org_b_uses_only_org_b_customer(auth_client, monkeypatch):
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test_fake")
    monkeypatch.setattr(settings, "stripe_price_pro_monthly", "price_pro_1")
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200, json={"id": "bps_1", "object": "billing_portal.session",
                       "url": "https://billing.stripe.test/portal_1"}
        )

    from app.core.stripe_client import StripeClient

    monkeypatch.setattr(
        billing_module,
        "_build_stripe_client",
        lambda: StripeClient("sk_test_fake", transport=httpx.MockTransport(handler)),
    )
    other = await _register_extra_client("other@test.io", "Other Org")
    org_a_id = await _org_id("Test Org")
    org_b_id = await _org_id("Other Org")
    async with AsyncSessionLocal() as db:
        db.add(OrgBilling(org_id=org_a_id, stripe_customer_id="cus_a_only"))
        db.add(OrgBilling(org_id=org_b_id, stripe_customer_id="cus_b_only"))
        await db.commit()

    resp = await other.post("/api/v1/billing/portal")
    assert resp.status_code == 200, resp.text
    assert "cus_a_only" not in resp.text
    assert len(seen) == 1
    form = dict(httpx.QueryParams(seen[0].content.decode()).multi_items())
    assert form["customer"] == "cus_b_only"


async def test_removing_member_of_org_a_from_org_b_is_404(auth_client):
    other = await _register_extra_client("other@test.io", "Other Org")
    org_a_id = await _org_id("Test Org")
    org_b_id = await _org_id("Other Org")
    async with AsyncSessionLocal() as db:
        owner_a = await db.scalar(
            select(Membership).where(
                Membership.org_id == org_a_id, Membership.role == "owner"
            )
        )
        member_a_id = owner_a.user_id
        assert await db.scalar(
            select(Membership).where(Membership.org_id == org_b_id)
        ) is not None

    resp = await other.delete(f"/api/v1/orgs/members/{member_a_id}")
    assert resp.status_code == 404, resp.text

    async with AsyncSessionLocal() as db:
        assert await db.scalar(
            select(Membership).where(
                Membership.user_id == member_a_id, Membership.org_id == org_a_id
            )
        ) is not None
