"""POST /api/v1/billing/portal (Phase 2) — MockTransport, no live Stripe.

Asserts the form body / headers sent upstream (no Idempotency-Key), RBAC
gates, fail-closed 503, no-customer 409, generic 502 on Stripe errors,
and the audit row.
"""

import httpx
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.api.v1 import billing as billing_module
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import AuditLog, Organization, OrgBilling


def _configure(monkeypatch):
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test_fake")
    monkeypatch.setattr(settings, "stripe_webhook_secret", "whsec_test_fake")
    monkeypatch.setattr(settings, "stripe_price_pro_monthly", "price_pro_1")
    monkeypatch.setattr(settings, "stripe_price_enterprise_monthly", "")
    monkeypatch.setattr(settings, "stripe_price_pro_per_seat_monthly", "")
    monkeypatch.setattr(settings, "stripe_price_enterprise_per_seat_monthly", "")
    monkeypatch.setattr(settings, "stripe_trial_days", 0)


class _Recorder:
    def __init__(
        self, *, status=200, url="https://billing.stripe.test/portal_1", raise_transport=False
    ):
        self.requests = []
        self.status = status
        self.url = url
        self.raise_transport = raise_transport

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.raise_transport:
            raise httpx.ConnectError("simulated outage", request=request)
        if self.status != 200:
            return httpx.Response(
                self.status, json={"error": {"message": "internal secret detail"}}
            )
        return httpx.Response(
            200, json={"id": "bps_1", "object": "billing_portal.session", "url": self.url}
        )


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


async def _seed_customer(org_id: int, customer_id: str | None = "cus_portal_1"):
    async with AsyncSessionLocal() as db:
        row = await db.scalar(select(OrgBilling).where(OrgBilling.org_id == org_id))
        if row is None:
            row = OrgBilling(org_id=org_id)
            db.add(row)
        row.stripe_customer_id = customer_id
        await db.commit()


async def test_owner_gets_portal_url_only(auth_client, monkeypatch):
    _configure(monkeypatch)
    recorder = _Recorder()
    _patch_client(monkeypatch, recorder)
    await _seed_customer(await _org_id())

    resp = await auth_client.post("/api/v1/billing/portal")
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"url": "https://billing.stripe.test/portal_1"}
    assert "cus_portal_1" not in resp.text
    assert "sk_test_fake" not in resp.text

    req = recorder.requests[0]
    assert req.url.path == "/v1/billing_portal/sessions"
    assert req.headers["Authorization"] == "Bearer sk_test_fake"
    assert req.headers["Stripe-Version"] == "2026-12-16.endive"
    assert "Idempotency-Key" not in req.headers
    form = dict(httpx.QueryParams(req.content.decode()).multi_items())
    assert form["customer"] == "cus_portal_1"
    assert form["return_url"].endswith("/dashboard/settings?billing=portal")

    async with AsyncSessionLocal() as db:
        audit = await db.scalar(
            select(AuditLog).where(AuditLog.action == "billing.portal_opened")
        )
        assert audit is not None
        assert audit.metadata_json in (None, "{}")


async def test_portal_unconfigured_is_503(auth_client):
    resp = await auth_client.post("/api/v1/billing/portal")
    assert resp.status_code == 503


async def test_portal_no_billing_row_is_409(auth_client, monkeypatch):
    _configure(monkeypatch)
    _patch_client(monkeypatch, _Recorder())
    resp = await auth_client.post("/api/v1/billing/portal")
    assert resp.status_code == 409


async def test_portal_row_without_customer_id_is_409(auth_client, monkeypatch):
    _configure(monkeypatch)
    _patch_client(monkeypatch, _Recorder())
    await _seed_customer(await _org_id(), customer_id=None)
    resp = await auth_client.post("/api/v1/billing/portal")
    assert resp.status_code == 409


async def test_portal_stripe_error_is_generic_502(auth_client, monkeypatch):
    _configure(monkeypatch)
    _patch_client(monkeypatch, _Recorder(status=500))
    await _seed_customer(await _org_id())
    resp = await auth_client.post("/api/v1/billing/portal")
    assert resp.status_code == 502, resp.text
    assert "secret detail" not in resp.text


async def test_portal_transport_error_is_generic_502(auth_client, monkeypatch):
    _configure(monkeypatch)
    _patch_client(monkeypatch, _Recorder(raise_transport=True))
    await _seed_customer(await _org_id())
    resp = await auth_client.post("/api/v1/billing/portal")
    assert resp.status_code == 502, resp.text
    assert "simulated outage" not in resp.text


async def test_portal_requires_authentication(client):
    resp = await client.post("/api/v1/billing/portal")
    assert resp.status_code == 401


async def _make_member(auth_client, email: str) -> AsyncClient:
    invite = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": "member"}
    )
    assert invite.status_code == 201, invite.text
    member = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    accept = await member.post(
        "/api/v1/auth/accept-invite",
        json={"token": invite.json()["token"], "password": "teammatepass1", "name": "Member"},
    )
    assert accept.status_code == 200, accept.text
    member.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    return member


async def test_member_cannot_open_portal(auth_client, monkeypatch):
    _configure(monkeypatch)
    _patch_client(monkeypatch, _Recorder())
    await _seed_customer(await _org_id())
    member = await _make_member(auth_client, "member@test.io")
    resp = await member.post("/api/v1/billing/portal")
    assert resp.status_code == 403


async def test_api_key_principal_cannot_open_portal(auth_client, monkeypatch):
    _configure(monkeypatch)
    _patch_client(monkeypatch, _Recorder())
    await _seed_customer(await _org_id())
    created = await auth_client.post(
        "/api/v1/api-keys", json={"name": "portal key", "scopes": ["write"]}
    )
    assert created.status_code == 201, created.text
    keyed = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    keyed.headers["X-API-Key"] = created.json()["key"]
    resp = await keyed.post("/api/v1/billing/portal")
    assert resp.status_code == 403
