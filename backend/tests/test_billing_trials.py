"""Trials (Phase 2): first-checkout trial_period_days, trialing grant.

MockTransport for checkout; signed webhook payloads for the trialing
state machine (mirrors test_billing_webhook.py patterns).
"""
import hashlib
import hmac
import json
import time
from datetime import UTC, datetime

import httpx
from sqlalchemy import select

from app.api.v1 import billing as billing_module
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.stripe_client import StripeClient
from app.models import Organization, OrgBilling


def _configure(monkeypatch, *, trial_days=14):
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test_fake")
    monkeypatch.setattr(settings, "stripe_webhook_secret", "whsec_test_fake")
    monkeypatch.setattr(settings, "stripe_price_pro_monthly", "price_pro_1")
    monkeypatch.setattr(settings, "stripe_price_enterprise_monthly", "")
    monkeypatch.setattr(settings, "stripe_price_pro_per_seat_monthly", "")
    monkeypatch.setattr(settings, "stripe_price_enterprise_per_seat_monthly", "")
    monkeypatch.setattr(settings, "stripe_trial_days", trial_days)


class _Recorder:
    def __init__(self):
        self.requests = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path == "/v1/customers":
            return httpx.Response(200, json={"id": "cus_test_1", "object": "customer"})
        return httpx.Response(
            200, json={"id": "cs_1", "object": "checkout.session", "url": "https://checkout.stripe.test/cs_1"}
        )


def _patch_client(monkeypatch, recorder):
    monkeypatch.setattr(
        billing_module,
        "_build_stripe_client",
        lambda: StripeClient(
            "sk_test_fake",
            api_version=settings.stripe_api_version,
            transport=httpx.MockTransport(recorder.handler),
        ),
    )


def _form(request):
    return dict(httpx.QueryParams(request.content.decode()).multi_items())


async def _org_id():
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(Organization.id).where(Organization.name == "Test Org"))


async def test_first_checkout_includes_trial(auth_client, monkeypatch):
    _configure(monkeypatch, trial_days=14)
    recorder = _Recorder()
    _patch_client(monkeypatch, recorder)
    resp = await auth_client.post("/api/v1/billing/checkout", json={"plan_id": "pro"})
    assert resp.status_code == 200, resp.text
    req = [r for r in recorder.requests if r.url.path == "/v1/checkout/sessions"][0]
    assert _form(req)["subscription_data[trial_period_days]"] == "14"


async def test_second_checkout_omits_trial(auth_client, monkeypatch):
    _configure(monkeypatch, trial_days=14)
    recorder = _Recorder()
    _patch_client(monkeypatch, recorder)
    resp = await auth_client.post("/api/v1/billing/checkout", json={"plan_id": "pro"})
    assert resp.status_code == 200, resp.text
    # Simulate the completed checkout linking the subscription id.
    async with AsyncSessionLocal() as db:
        row = await db.scalar(select(OrgBilling).where(OrgBilling.org_id == await _org_id()))
        row.stripe_subscription_id = "sub_existing"
        await db.commit()
    resp = await auth_client.post("/api/v1/billing/checkout", json={"plan_id": "pro"})
    assert resp.status_code == 200, resp.text
    reqs = [r for r in recorder.requests if r.url.path == "/v1/checkout/sessions"]
    assert "subscription_data[trial_period_days]" not in _form(reqs[-1])


async def test_trial_days_zero_omits_trial(auth_client, monkeypatch):
    _configure(monkeypatch, trial_days=0)
    recorder = _Recorder()
    _patch_client(monkeypatch, recorder)
    resp = await auth_client.post("/api/v1/billing/checkout", json={"plan_id": "pro"})
    assert resp.status_code == 200, resp.text
    req = [r for r in recorder.requests if r.url.path == "/v1/checkout/sessions"][0]
    assert "subscription_data[trial_period_days]" not in _form(req)


async def test_plans_surface_trial_days(auth_client, monkeypatch):
    _configure(monkeypatch, trial_days=14)
    plans = {p["plan_id"]: p for p in (await auth_client.get("/api/v1/billing/plans")).json()}
    assert plans["pro"]["trial_days"] == 14
    _configure(monkeypatch, trial_days=0)
    plans = {p["plan_id"]: p for p in (await auth_client.get("/api/v1/billing/plans")).json()}
    assert plans["pro"]["trial_days"] is None


async def _send_subscription(auth_client, *, status, trial_end=None, cancel=False,
                             event_id="evt_trial_1"):
    secret = "whsec_test_fake"
    payload = {
        "id": "sub_trial_1",
        "object": "subscription",
        "status": status,
        "customer": "cus_trial_1",
        "items": {
            "data": [
                {
                    "price": {"id": "price_pro_1"},
                    "quantity": 1,
                    "current_period_end": int(time.time()) + 86400 * 30,
                }
            ]
        },
        "metadata": {"org_id": str(await _org_id())},
    }
    if trial_end is not None:
        payload["trial_end"] = trial_end
    payload["cancel_at_period_end"] = cancel
    body = json.dumps(
        {
            "id": event_id,
            "type": "customer.subscription.updated",
            "created": int(time.time()),
            "data": {"object": payload},
        }
    ).encode()
    ts = int(time.time())
    digest = hmac.new(secret.encode(), str(ts).encode() + b"." + body, hashlib.sha256).hexdigest()
    return await auth_client.post(
        "/api/v1/billing/webhook",
        content=body,
        headers={"stripe-signature": f"t={ts},v1={digest}"},
    )


async def test_trialing_webhook_grants_pro_and_stores_trial_end(auth_client, monkeypatch):
    _configure(monkeypatch, trial_days=14)
    trial_epoch = int(time.time()) + 86400 * 14
    resp = await _send_subscription(auth_client, status="trialing", trial_end=trial_epoch)
    assert resp.status_code == 200, resp.text
    async with AsyncSessionLocal() as db:
        org = await db.get(Organization, await _org_id())
        assert (org.plan, org.max_monitors) == ("pro", 25)
        row = await db.scalar(select(OrgBilling).where(OrgBilling.org_id == org.id))
        assert row.status == "trialing"
        assert row.trial_end.replace(tzinfo=UTC) == datetime.fromtimestamp(trial_epoch, tz=UTC)
    view = await auth_client.get("/api/v1/billing/subscription")
    assert view.json()["status"] == "trialing"
    assert view.json()["trial_end"] is not None


async def test_trialing_cancel_at_period_end_persists(auth_client, monkeypatch):
    _configure(monkeypatch, trial_days=14)
    trial_epoch = int(time.time()) + 86400 * 14
    resp = await _send_subscription(
        auth_client, status="trialing", trial_end=trial_epoch, cancel=True,
        event_id="evt_trial_cancel",
    )
    assert resp.status_code == 200, resp.text
    async with AsyncSessionLocal() as db:
        row = await db.scalar(select(OrgBilling).where(OrgBilling.org_id == await _org_id()))
        assert row.cancel_at_period_end is True
    view = await auth_client.get("/api/v1/billing/subscription")
    assert view.json()["cancel_at_period_end"] is True
