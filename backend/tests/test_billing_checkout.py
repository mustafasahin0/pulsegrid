"""POST /api/v1/billing/checkout (Phase 1) — MockTransport, no live Stripe.

Asserts the form body / headers / idempotency key sent upstream, the
RBAC gates (member 403, API-key 403), fail-closed 503s, and that a
Stripe error surfaces as a generic 502 without leaking the upstream
body.
"""
import json

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.api.v1 import billing as billing_module
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import AuditLog, Organization, OrgBilling


def _configure(monkeypatch, *, price_pro="price_pro_1"):
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test_fake")
    monkeypatch.setattr(settings, "stripe_webhook_secret", "whsec_test_fake")
    monkeypatch.setattr(settings, "stripe_price_pro_monthly", price_pro or "")
    monkeypatch.setattr(settings, "stripe_price_enterprise_monthly", "")


class _Recorder:
    """Captures Stripe requests; serves canned customer/session JSON."""

    def __init__(self, *, session_url="https://checkout.stripe.test/cs_test_1"):
        self.requests = []
        self.session_url = session_url
        self.customer_posts = 0

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path == "/v1/customers":
            self.customer_posts += 1
            return httpx.Response(
                200,
                json={"id": f"cus_test_{self.customer_posts}", "object": "customer"},
            )
        if request.url.path == "/v1/checkout/sessions":
            return httpx.Response(
                200, json={"id": "cs_test_1", "object": "checkout.session", "url": self.session_url}
            )
        return httpx.Response(404, json={"error": {"message": "no such path"}})


def _patch_client(monkeypatch, recorder: _Recorder):
    from app.core.stripe_client import StripeClient

    monkeypatch.setattr(
        billing_module,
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


async def test_owner_checkout_creates_session(auth_client, monkeypatch):
    _configure(monkeypatch)
    recorder = _Recorder()
    _patch_client(monkeypatch, recorder)

    resp = await auth_client.post("/api/v1/billing/checkout", json={"plan_id": "pro"})
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"url": "https://checkout.stripe.test/cs_test_1"}
    # Only the URL is exposed — no session object / secret.
    assert set(resp.json()) == {"url"}
    assert "sk_test_fake" not in resp.text
    assert '"object"' not in resp.text

    session_req = [
        r for r in recorder.requests if r.url.path == "/v1/checkout/sessions"
    ][0]
    assert session_req.headers["Authorization"] == "Bearer sk_test_fake"
    assert session_req.headers["Stripe-Version"] == "2026-12-16.endive"
    assert session_req.headers["Idempotency-Key"] == f"checkout:{await _org_id()}:pro:1"
    form = dict(httpx.QueryParams(session_req.content.decode()).multi_items())
    assert form["mode"] == "subscription"
    assert form["customer"] == "cus_test_1"
    assert form["line_items[0][price]"] == "price_pro_1"
    assert form["line_items[0][quantity]"] == "1"
    assert form["metadata[org_id]"] == str(await _org_id())
    assert form["subscription_data[metadata][org_id]"] == str(await _org_id())
    assert form["subscription_data[metadata][plan_id]"] == "pro"
    assert form["success_url"].endswith("/dashboard/settings?billing=success")
    assert form["cancel_url"].endswith("/dashboard/settings?billing=cancelled")

    customer_req = [r for r in recorder.requests if r.url.path == "/v1/customers"][0]
    customer_form = dict(
        httpx.QueryParams(customer_req.content.decode()).multi_items()
    )
    assert customer_form["metadata[org_id]"] == str(await _org_id())
    assert customer_form["email"] == "owner@test.io"

    async with AsyncSessionLocal() as db:
        row = await db.scalar(
            select(OrgBilling).where(OrgBilling.org_id == await _org_id())
        )
        assert row is not None and row.stripe_customer_id == "cus_test_1"
        audit = await db.scalar(
            select(AuditLog).where(AuditLog.action == "billing.checkout_started")
        )
        assert audit is not None
        assert json.loads(audit.metadata_json) == {"plan_id": "pro"}


async def test_second_checkout_reuses_customer(auth_client, monkeypatch):
    _configure(monkeypatch)
    recorder = _Recorder()
    _patch_client(monkeypatch, recorder)

    for _ in range(2):
        resp = await auth_client.post(
            "/api/v1/billing/checkout", json={"plan_id": "pro"}
        )
        assert resp.status_code == 200, resp.text
    assert recorder.customer_posts == 1


async def test_free_and_unknown_plan_are_400(auth_client, monkeypatch):
    _configure(monkeypatch)
    _patch_client(monkeypatch, _Recorder())
    for plan_id in ("free", "gold", ""):
        resp = await auth_client.post(
            "/api/v1/billing/checkout", json={"plan_id": plan_id}
        )
        if plan_id:
            assert resp.status_code == 400, resp.text
        else:
            # Empty string fails schema validation.
            assert resp.status_code == 422


async def test_unconfigured_stripe_is_503(auth_client):
    # conftest leaves STRIPE_* unset: fail closed, no other effect.
    resp = await auth_client.post("/api/v1/billing/checkout", json={"plan_id": "pro"})
    assert resp.status_code == 503


async def test_unconfigured_price_is_503(auth_client, monkeypatch):
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test_fake")
    monkeypatch.setattr(settings, "stripe_price_pro_monthly", "")
    resp = await auth_client.post("/api/v1/billing/checkout", json={"plan_id": "pro"})
    assert resp.status_code == 503


async def test_enterprise_without_price_is_503(auth_client, monkeypatch):
    _configure(monkeypatch)  # enterprise price left empty
    resp = await auth_client.post(
        "/api/v1/billing/checkout", json={"plan_id": "enterprise"}
    )
    assert resp.status_code == 503


async def test_stripe_error_is_generic_502(auth_client, monkeypatch):
    _configure(monkeypatch)

    def failing(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            500, json={"error": {"message": "internal secret detail sk_live_x"}}
        )

    from app.core.stripe_client import StripeClient

    monkeypatch.setattr(
        billing_module,
        "_build_stripe_client",
        lambda: StripeClient("sk_test_fake", transport=httpx.MockTransport(failing)),
    )
    resp = await auth_client.post("/api/v1/billing/checkout", json={"plan_id": "pro"})
    assert resp.status_code == 502, resp.text
    assert "secret detail" not in resp.text
    assert "sk_live" not in resp.text


async def test_member_cannot_checkout(auth_client, monkeypatch):
    _configure(monkeypatch)
    _patch_client(monkeypatch, _Recorder())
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


async def test_api_key_principal_cannot_checkout(auth_client, monkeypatch):
    _configure(monkeypatch)
    _patch_client(monkeypatch, _Recorder())
    created = await auth_client.post(
        "/api/v1/api-keys", json={"name": "billing key", "scopes": ["write"]}
    )
    assert created.status_code == 201, created.text
    keyed = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    keyed.headers["X-API-Key"] = created.json()["key"]
    resp = await keyed.post("/api/v1/billing/checkout", json={"plan_id": "pro"})
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_stripe_client_sends_version_and_raises_on_error():
    from app.core.stripe_client import StripeApiError, StripeClient

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Stripe-Version"] == "2026-12-16.endive"
        return httpx.Response(401, json={"error": {"message": "bad key"}})

    client = StripeClient("sk_test_x", transport=httpx.MockTransport(handler))
    with pytest.raises(StripeApiError) as exc_info:
        await client.create_customer(email=None, name=None, metadata={})
    assert exc_info.value.status_code == 401
