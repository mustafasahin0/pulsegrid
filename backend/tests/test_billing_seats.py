"""Per-seat pricing, seat-quantity sync, member removal (Phase 2).

MockTransport recorders serve canned customer/checkout/subscription
JSON. Asserts checkout quantity from the membership count, price
resolution for both seat and flat prices, sync guards and request
shape, accept-invite / member-removal hooks, and removal RBAC.
"""
import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.api.v1 import billing as billing_module
from app.core.billing import (
    is_seat_price,
    plan_for_price_id,
    plan_price,
    seat_price,
    sync_seat_quantity,
)
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import Membership, Organization, OrgBilling, User


def _configure(monkeypatch, *, seat=True, flat=True):
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test_fake")
    monkeypatch.setattr(settings, "stripe_webhook_secret", "whsec_test_fake")
    monkeypatch.setattr(
        settings, "stripe_price_pro_monthly", "price_pro_flat" if flat else ""
    )
    monkeypatch.setattr(
        settings, "stripe_price_pro_per_seat_monthly", "price_pro_seat" if seat else ""
    )
    monkeypatch.setattr(settings, "stripe_price_enterprise_monthly", "")
    monkeypatch.setattr(settings, "stripe_price_enterprise_per_seat_monthly", "")
    monkeypatch.setattr(settings, "stripe_trial_days", 0)


class _Recorder:
    """Serves customers, checkout sessions, subscription GET/POST."""

    def __init__(self, *, subscription_status=200, item_id="si_test_1"):
        self.requests = []
        self.subscription_status = subscription_status
        self.item_id = item_id

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if path == "/v1/customers":
            return httpx.Response(200, json={"id": "cus_test_1", "object": "customer"})
        if path == "/v1/checkout/sessions":
            return httpx.Response(
                200, json={"id": "cs_1", "object": "checkout.session", "url": "https://checkout.stripe.test/cs_1"}
            )
        if path.startswith("/v1/subscriptions/"):
            if request.method == "GET":
                if self.subscription_status != 200:
                    return httpx.Response(
                        self.subscription_status,
                        json={"error": {"message": "boom"}},
                    )
                return httpx.Response(
                    200,
                    json={
                        "id": "sub_test_1",
                        "items": {"data": [{"id": self.item_id, "quantity": 1}]},
                    },
                )
            return httpx.Response(200, json={"id": "sub_test_1", "object": "subscription"})
        return httpx.Response(404, json={"error": {"message": "no such path"}})

    def subscription_posts(self):
        return [
            r for r in self.requests
            if r.method == "POST" and r.url.path.startswith("/v1/subscriptions/")
        ]


def _patch_client(monkeypatch, recorder: _Recorder, *, module=billing_module):
    from app.core.stripe_client import StripeClient

    monkeypatch.setattr(
        module,
        "_build_stripe_client",
        lambda: StripeClient(
            "sk_test_fake",
            api_version=settings.stripe_api_version,
            transport=httpx.MockTransport(recorder.handler),
        ),
    )


async def _org_id(name="Test Org"):
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(Organization.id).where(Organization.name == name))


async def _seed_memberships(org_id: int, count: int) -> list[int]:
    """Add ``count`` extra member users/memberships (owner already exists)."""
    ids = []
    async with AsyncSessionLocal() as db:
        for i in range(count):
            user = User(
                email=f"seed{i}@test.io", hashed_password="x", full_name=f"Seed {i}"
            )
            db.add(user)
            await db.flush()
            db.add(Membership(user_id=user.id, org_id=org_id, role="member"))
            ids.append(user.id)
        await db.commit()
    return ids


async def _seed_billing(org_id, *, price_id, status="active", quantity=1,
                        subscription_id="sub_test_1", customer_id="cus_test_1"):
    async with AsyncSessionLocal() as db:
        row = await db.scalar(select(OrgBilling).where(OrgBilling.org_id == org_id))
        if row is None:
            row = OrgBilling(org_id=org_id)
            db.add(row)
        row.stripe_customer_id = customer_id
        row.stripe_subscription_id = subscription_id
        row.price_id = price_id
        row.status = status
        row.quantity = quantity
        await db.commit()


def _form(request: httpx.Request):
    return dict(httpx.QueryParams(request.content.decode()).multi_items())


async def _checkout(auth_client, recorder, plan_id="pro"):
    resp = await auth_client.post("/api/v1/billing/checkout", json={"plan_id": plan_id})
    assert resp.status_code == 200, resp.text
    return [r for r in recorder.requests if r.url.path == "/v1/checkout/sessions"][0]


async def test_seat_price_checkout_uses_member_count(auth_client, monkeypatch):
    _configure(monkeypatch, seat=True, flat=True)
    recorder = _Recorder()
    _patch_client(monkeypatch, recorder)
    await _seed_memberships(await _org_id(), 2)  # owner + 2 = 3 members

    req = await _checkout(auth_client, recorder)
    form = _form(req)
    assert form["line_items[0][price]"] == "price_pro_seat"
    assert form["line_items[0][quantity]"] == "3"
    assert req.headers["Idempotency-Key"] == f"checkout:{await _org_id()}:pro:3"
    assert "subscription_data[trial_period_days]" not in form


async def test_flat_only_checkout_quantity_one(auth_client, monkeypatch):
    _configure(monkeypatch, seat=False, flat=True)
    recorder = _Recorder()
    _patch_client(monkeypatch, recorder)
    await _seed_memberships(await _org_id(), 2)

    req = await _checkout(auth_client, recorder)
    form = _form(req)
    assert form["line_items[0][price]"] == "price_pro_flat"
    assert form["line_items[0][quantity]"] == "1"
    assert req.headers["Idempotency-Key"] == f"checkout:{await _org_id()}:pro:1"


def test_price_resolution_seat_first_and_both_attrs(monkeypatch):
    _configure(monkeypatch, seat=True, flat=True)
    assert seat_price(settings, "pro") == "price_pro_seat"
    assert plan_price(settings, "pro") == "price_pro_seat"
    assert plan_for_price_id(settings, "price_pro_seat") == "pro"
    assert plan_for_price_id(settings, "price_pro_flat") == "pro"
    assert is_seat_price(settings, "price_pro_seat") is True
    assert is_seat_price(settings, "price_pro_flat") is False
    assert is_seat_price(settings, None) is False

    _configure(monkeypatch, seat=False, flat=True)
    assert seat_price(settings, "pro") is None
    assert plan_price(settings, "pro") == "price_pro_flat"
    assert plan_for_price_id(settings, "price_pro_flat") == "pro"
    assert plan_for_price_id(settings, "price_pro_seat") is None


async def _sync_with_client(org_id, recorder):
    from app.core.stripe_client import StripeClient

    client = StripeClient(
        "sk_test_fake", transport=httpx.MockTransport(recorder.handler)
    )
    async with AsyncSessionLocal() as db:
        return await sync_seat_quantity(db, org_id, settings=settings, client=client)


@pytest.mark.parametrize("kwargs", [
    {"price_id": "price_pro_seat", "status": "canceled"},
    {"price_id": "price_pro_seat", "status": "past_due"},
    {"price_id": "price_pro_flat", "status": "active"},
    {"price_id": "price_pro_seat", "status": "active", "quantity": 1},
])
async def test_sync_noops(auth_client, monkeypatch, kwargs):
    # quantity==1 case: org has only the owner, so target == stored.
    _configure(monkeypatch, seat=True, flat=True)
    org_id = await _org_id()
    await _seed_billing(org_id, **kwargs)
    recorder = _Recorder()
    result = await _sync_with_client(org_id, recorder)
    assert result is False
    assert recorder.requests == []


async def test_sync_noop_when_unconfigured_or_no_row(auth_client, monkeypatch):
    # Unconfigured: leave settings bare (conftest default).
    org_id = await _org_id()
    async with AsyncSessionLocal() as db:
        assert await sync_seat_quantity(db, org_id, settings=settings) is False
    _configure(monkeypatch, seat=True, flat=True)
    recorder = _Recorder()
    assert await _sync_with_client(org_id, recorder) is False
    assert recorder.requests == []


async def test_sync_updates_quantity_and_idempotency_key(auth_client, monkeypatch):
    _configure(monkeypatch, seat=True, flat=True)
    org_id = await _org_id()
    await _seed_memberships(org_id, 2)  # 3 members
    await _seed_billing(org_id, price_id="price_pro_seat", status="active", quantity=1)
    recorder = _Recorder()

    assert await _sync_with_client(org_id, recorder) is True

    gets = [r for r in recorder.requests if r.method == "GET"]
    assert len(gets) == 1 and gets[0].url.path == "/v1/subscriptions/sub_test_1"
    posts = recorder.subscription_posts()
    assert len(posts) == 1
    form = _form(posts[0])
    assert form["items[0][id]"] == "si_test_1"
    assert form["items[0][quantity]"] == "3"
    assert form["proration_behavior"] == "create_prorations"
    assert "price" not in form and "price_data" not in form
    assert posts[0].headers["Idempotency-Key"] == "seat-sync:sub_test_1:3"

    async with AsyncSessionLocal() as db:
        row = await db.scalar(select(OrgBilling).where(OrgBilling.org_id == org_id))
        assert row.quantity == 3


async def test_sync_stripe_error_returns_false(auth_client, monkeypatch):
    _configure(monkeypatch, seat=True, flat=True)
    org_id = await _org_id()
    await _seed_memberships(org_id, 1)
    await _seed_billing(org_id, price_id="price_pro_seat", status="trialing", quantity=1)
    recorder = _Recorder(subscription_status=500)
    assert await _sync_with_client(org_id, recorder) is False


async def test_sync_transport_error_returns_false(auth_client, monkeypatch):
    _configure(monkeypatch, seat=True, flat=True)
    org_id = await _org_id()
    await _seed_memberships(org_id, 1)
    await _seed_billing(org_id, price_id="price_pro_seat", status="trialing", quantity=1)

    def raising_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("simulated outage", request=request)

    from app.core.stripe_client import StripeClient

    client = StripeClient(
        "sk_test_fake", transport=httpx.MockTransport(raising_handler)
    )
    async with AsyncSessionLocal() as db:
        assert await sync_seat_quantity(db, org_id, settings=settings, client=client) is False


async def test_accept_invite_triggers_sync_after_commit(auth_client, monkeypatch):

    _configure(monkeypatch, seat=True, flat=True)
    org_id = await _org_id()
    await _seed_billing(org_id, price_id="price_pro_seat", status="active", quantity=1)
    recorder = _Recorder()
    # auth hook builds its own client from settings — patch the class
    # constructor path by patching _build via a fake StripeClient factory
    # is not available there; instead patch StripeClient used in billing core.
    from app.core import billing as billing_core

    orig = billing_core.StripeClient

    def factory(secret_key, api_version="2026-12-16.endive", **kw):
        return orig(
            secret_key,
            api_version=api_version,
            transport=httpx.MockTransport(recorder.handler),
        )

    monkeypatch.setattr(billing_core, "StripeClient", factory)

    invite = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": "joiner@test.io", "role": "member"}
    )
    assert invite.status_code == 201, invite.text
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    accept = await ac.post(
        "/api/v1/auth/accept-invite",
        json={
            "token": invite.json()["token"],
            "password": "teammatepass1",
            "name": "Joiner",
        },
    )
    assert accept.status_code == 200, accept.text
    assert len(recorder.subscription_posts()) == 1
    assert _form(recorder.subscription_posts()[0])["items[0][quantity]"] == "2"


async def test_accept_invite_succeeds_when_stripe_fails(auth_client, monkeypatch):
    from app.core import billing as billing_core

    _configure(monkeypatch, seat=True, flat=True)
    org_id = await _org_id()
    await _seed_billing(org_id, price_id="price_pro_seat", status="active", quantity=1)
    recorder = _Recorder(subscription_status=500)
    orig = billing_core.StripeClient

    def factory(secret_key, api_version="2026-12-16.endive", **kw):
        return orig(
            secret_key,
            api_version=api_version,
            transport=httpx.MockTransport(recorder.handler),
        )

    monkeypatch.setattr(billing_core, "StripeClient", factory)

    invite = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": "joiner2@test.io", "role": "member"}
    )
    assert invite.status_code == 201, invite.text
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    accept = await ac.post(
        "/api/v1/auth/accept-invite",
        json={
            "token": invite.json()["token"],
            "password": "teammatepass1",
            "name": "Joiner2",
        },
    )
    assert accept.status_code == 200, accept.text
    assert "access_token" in accept.json()


async def test_member_removal_decrements_quantity(auth_client, monkeypatch):
    _configure(monkeypatch, seat=True, flat=True)
    org_id = await _org_id()
    member_ids = await _seed_memberships(org_id, 1)
    await _seed_billing(org_id, price_id="price_pro_seat", status="active", quantity=2)
    from app.core import billing as billing_core

    recorder = _Recorder()
    orig = billing_core.StripeClient

    def factory(secret_key, api_version="2026-12-16.endive", **kw):
        return orig(
            secret_key,
            api_version=api_version,
            transport=httpx.MockTransport(recorder.handler),
        )

    monkeypatch.setattr(billing_core, "StripeClient", factory)

    resp = await auth_client.delete(f"/api/v1/orgs/members/{member_ids[0]}")
    assert resp.status_code == 204, resp.text
    assert resp.content == b""
    assert len(recorder.subscription_posts()) == 1
    assert _form(recorder.subscription_posts()[0])["items[0][quantity]"] == "1"
    async with AsyncSessionLocal() as db:
        assert await db.scalar(
            select(Membership).where(Membership.id.in_(member_ids))
        ) is None


async def test_member_removal_guards(auth_client, monkeypatch):
    _configure(monkeypatch, seat=True, flat=True)
    org_id = await _org_id()
    async with AsyncSessionLocal() as db:
        owner = await db.scalar(
            select(Membership).where(
                Membership.org_id == org_id, Membership.role == "owner"
            )
        )
        owner_id = owner.user_id
    # Self removal.
    assert (await auth_client.delete(f"/api/v1/orgs/members/{owner_id}")).status_code == 400
    # Unknown user.
    assert (await auth_client.delete("/api/v1/orgs/members/999999")).status_code == 404


async def test_member_role_cannot_remove(auth_client, monkeypatch):
    _configure(monkeypatch, seat=True, flat=True)
    invite = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": "peer@test.io", "role": "member"}
    )
    assert invite.status_code == 201, invite.text
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    accept = await ac.post(
        "/api/v1/auth/accept-invite",
        json={
            "token": invite.json()["token"],
            "password": "teammatepass1",
            "name": "Peer",
        },
    )
    assert accept.status_code == 200, accept.text
    ac.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    async with AsyncSessionLocal() as db:
        owner_id = await db.scalar(
            select(Membership.user_id).where(
                Membership.org_id == await _org_id(), Membership.role == "owner"
            )
        )
    assert (await ac.delete(f"/api/v1/orgs/members/{owner_id}")).status_code == 403
