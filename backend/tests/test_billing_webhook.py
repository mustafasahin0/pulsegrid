"""POST /api/v1/billing/webhook (Phase 1) — HMAC-signed ingestion.

Signs payloads locally with a test ``whsec_`` secret (no live Stripe).
Covers the state machine grants/holds/reverts, signature failure
modes, the 256 KiB body cap, event-id dedupe, and out-of-order
protection.
"""
import hashlib
import hmac
import json
import time

import pytest
from sqlalchemy import func, select

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models import AuditLog, Organization, OrgBilling, StripeWebhookEvent

SECRET = "whsec_test_fake"


def _configure(monkeypatch):
    monkeypatch.setattr(settings, "stripe_webhook_secret", SECRET)
    monkeypatch.setattr(settings, "stripe_price_pro_monthly", "price_pro_1")
    monkeypatch.setattr(settings, "stripe_price_enterprise_monthly", "price_ent_1")


def _sign(body: bytes, *, timestamp: int | None = None, secret: str = SECRET) -> str:
    ts = int(time.time()) if timestamp is None else timestamp
    signed = str(ts).encode("ascii") + b"." + body
    digest = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
    return f"t={ts},v1={digest}"


def _subscription_payload(
    org_id: int,
    *,
    sub_id="sub_test_1",
    customer_id="cus_test_1",
    status="active",
    price_id="price_pro_1",
    period_end=None,
    cancel_at_period_end=False,
) -> dict:
    return {
        "id": sub_id,
        "object": "subscription",
        "status": status,
        "customer": customer_id,
        "cancel_at_period_end": cancel_at_period_end,
        "items": {
            "data": [
                {
                    "price": {"id": price_id},
                    "quantity": 1,
                    "current_period_end": period_end or int(time.time()) + 86400,
                }
            ]
        },
        "metadata": {"org_id": str(org_id)},
    }


def _event(event_type, obj, *, event_id="evt_test_1", created=None) -> bytes:
    return json.dumps(
        {
            "id": event_id,
            "type": event_type,
            "created": int(time.time()) if created is None else created,
            "data": {"object": obj},
        }
    ).encode()


async def _org_id(name="Test Org"):
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(Organization.id).where(Organization.name == name))


async def _org_state(org_id):
    async with AsyncSessionLocal() as db:
        org = await db.get(Organization, org_id)
        row = await db.scalar(select(OrgBilling).where(OrgBilling.org_id == org_id))
        return (org.plan, org.max_monitors), row


async def _post(client, body: bytes, header: str | None = None):
    headers = {}
    if header is not None:
        headers["stripe-signature"] = header
    return await client.post(
        "/api/v1/billing/webhook", content=body, headers=headers
    )


async def test_active_subscription_grants_pro(auth_client, monkeypatch):
    _configure(monkeypatch)
    org_id = await _org_id()
    body = _event(
        "customer.subscription.created",
        _subscription_payload(org_id),
    )
    resp = await _post(auth_client, body, _sign(body))
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"received": "true"}

    (plan, max_monitors), row = await _org_state(org_id)
    assert (plan, max_monitors) == ("pro", 25)
    assert row is not None
    assert row.stripe_subscription_id == "sub_test_1"
    assert row.status == "active"
    assert row.plan_tier == "pro"
    assert row.current_period_end is not None
    assert row.last_event_created is not None

    async with AsyncSessionLocal() as db:
        audit = await db.scalar(
            select(AuditLog).where(
                AuditLog.action == "billing.subscription_updated"
            )
        )
        assert audit is not None
        assert json.loads(audit.metadata_json)["status"] == "active"


async def test_deleted_subscription_reverts_to_free(auth_client, monkeypatch):
    _configure(monkeypatch)
    org_id = await _org_id()
    created = int(time.time()) - 3600
    body = _event(
        "customer.subscription.created",
        _subscription_payload(org_id, status="active"),
        event_id="evt_1",
        created=created,
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    body = _event(
        "customer.subscription.deleted",
        _subscription_payload(org_id, status="canceled"),
        event_id="evt_2",
        created=int(time.time()),
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    (plan, max_monitors), row = await _org_state(org_id)
    assert (plan, max_monitors) == ("free", 3)
    assert row.status == "canceled"


async def test_past_due_holds_current_plan(auth_client, monkeypatch):
    _configure(monkeypatch)
    org_id = await _org_id()
    t0 = int(time.time()) - 3600
    body = _event(
        "customer.subscription.created",
        _subscription_payload(org_id, status="active"),
        event_id="evt_1",
        created=t0,
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    body = _event(
        "customer.subscription.updated",
        _subscription_payload(org_id, status="past_due"),
        event_id="evt_2",
        created=int(time.time()),
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    (plan, max_monitors), row = await _org_state(org_id)
    assert (plan, max_monitors) == ("pro", 25)
    assert row.status == "past_due"


async def test_bad_signature_is_400_and_no_state_change(auth_client, monkeypatch):
    _configure(monkeypatch)
    org_id = await _org_id()
    body = _event(
        "customer.subscription.created", _subscription_payload(org_id)
    )
    resp = await _post(auth_client, body, _sign(body, secret="whsec_wrong"))
    assert resp.status_code == 400
    (plan, max_monitors), row = await _org_state(org_id)
    assert (plan, max_monitors) == ("free", 3)
    assert row is None


async def test_tampered_body_is_400(auth_client, monkeypatch):
    _configure(monkeypatch)
    org_id = await _org_id()
    body = _event(
        "customer.subscription.created", _subscription_payload(org_id)
    )
    header = _sign(body)
    tampered = body.replace(b'"status": "active"', b'"status": "canceled"')
    assert tampered != body
    resp = await _post(auth_client, tampered, header)
    assert resp.status_code == 400
    (plan, _), _row = await _org_state(org_id)
    assert plan == "free"


async def test_missing_signature_header_is_400(auth_client, monkeypatch):
    _configure(monkeypatch)
    org_id = await _org_id()
    body = _event(
        "customer.subscription.created", _subscription_payload(org_id)
    )
    assert (await _post(auth_client, body, header=None)).status_code == 400


async def test_stale_timestamp_is_400(auth_client, monkeypatch):
    _configure(monkeypatch)
    org_id = await _org_id()
    body = _event(
        "customer.subscription.created", _subscription_payload(org_id)
    )
    header = _sign(body, timestamp=int(time.time()) - 301)
    assert (await _post(auth_client, body, header)).status_code == 400


async def test_oversized_body_is_413(auth_client, monkeypatch):
    _configure(monkeypatch)
    body = b" " * (256 * 1024 + 1)
    resp = await _post(auth_client, body, _sign(body))
    assert resp.status_code == 413


async def test_unconfigured_webhook_secret_is_503(auth_client):
    org_id = await _org_id()
    body = _event(
        "customer.subscription.created", _subscription_payload(org_id)
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 503


async def test_duplicate_event_id_is_noop(auth_client, monkeypatch):
    _configure(monkeypatch)
    org_id = await _org_id()
    body = _event(
        "customer.subscription.created",
        _subscription_payload(org_id, status="active"),
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    # Re-delivery with an older created timestamp would downgrade if
    # re-applied; the ledger must prevent any effect.
    body2 = _event(
        "customer.subscription.created",
        _subscription_payload(org_id, status="canceled"),
        event_id="evt_test_1",
        created=int(time.time()) - 7200,
    )
    assert (await _post(auth_client, body2, _sign(body2))).status_code == 200
    (plan, max_monitors), _row = await _org_state(org_id)
    assert (plan, max_monitors) == ("pro", 25)
    async with AsyncSessionLocal() as db:
        count = await db.scalar(
            select(func.count())
            .select_from(StripeWebhookEvent)
            .where(StripeWebhookEvent.stripe_event_id == "evt_test_1")
        )
        assert count == 1


async def test_unknown_event_type_is_200_noop(auth_client, monkeypatch):
    _configure(monkeypatch)
    body = _event("invoice.payment_failed", {"id": "in_1"}, event_id="evt_inv_1")
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    async with AsyncSessionLocal() as db:
        row = await db.scalar(
            select(StripeWebhookEvent).where(
                StripeWebhookEvent.stripe_event_id == "evt_inv_1"
            )
        )
        assert row is not None
        assert row.event_type == "invoice.payment_failed"


async def test_out_of_order_event_is_ignored(auth_client, monkeypatch):
    _configure(monkeypatch)
    org_id = await _org_id()
    now = int(time.time())
    body = _event(
        "customer.subscription.updated",
        _subscription_payload(org_id, status="active"),
        event_id="evt_new",
        created=now,
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    body = _event(
        "customer.subscription.updated",
        _subscription_payload(org_id, status="canceled"),
        event_id="evt_old",
        created=now - 1000,
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    (plan, max_monitors), _row = await _org_state(org_id)
    assert (plan, max_monitors) == ("pro", 25)


async def test_unknown_price_leaves_plan_unchanged(auth_client, monkeypatch):
    _configure(monkeypatch)
    org_id = await _org_id()
    body = _event(
        "customer.subscription.created",
        _subscription_payload(org_id, price_id="price_unmapped"),
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    (plan, max_monitors), row = await _org_state(org_id)
    assert (plan, max_monitors) == ("free", 3)
    # Identity is still recorded for reconciliation.
    assert row is not None and row.price_id == "price_unmapped"


async def test_checkout_completed_links_ids_without_granting(auth_client, monkeypatch):
    _configure(monkeypatch)
    org_id = await _org_id()
    session_obj = {
        "id": "cs_test_1",
        "object": "checkout.session",
        "customer": "cus_test_1",
        "subscription": "sub_test_1",
        "metadata": {"org_id": str(org_id)},
        "subscription_data": {"metadata": {"org_id": str(org_id), "plan_id": "pro"}},
    }
    body = _event("checkout.session.completed", session_obj, event_id="evt_cs_1")
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    (plan, max_monitors), row = await _org_state(org_id)
    assert (plan, max_monitors) == ("free", 3)
    assert row is not None
    assert row.stripe_customer_id == "cus_test_1"
    assert row.stripe_subscription_id == "sub_test_1"
    async with AsyncSessionLocal() as db:
        audit = await db.scalar(
            select(AuditLog).where(
                AuditLog.action == "billing.checkout_completed"
            )
        )
        assert audit is not None
        assert json.loads(audit.metadata_json) == {"plan_id": "pro"}


async def test_resolve_by_customer_id_without_metadata(auth_client, monkeypatch):
    _configure(monkeypatch)
    org_id = await _org_id()
    async with AsyncSessionLocal() as db:
        db.add(OrgBilling(org_id=org_id, stripe_customer_id="cus_known"))
        await db.commit()
    payload = _subscription_payload(org_id, customer_id="cus_known")
    payload["metadata"] = {}
    body = _event(
        "customer.subscription.created", payload, event_id="evt_cust_1"
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    (plan, max_monitors), _row = await _org_state(org_id)
    assert (plan, max_monitors) == ("pro", 25)


@pytest.mark.asyncio
async def test_underscore_timestamp_is_400(auth_client, monkeypatch):
    # int() accepts "1_700_000_000"; only strict ASCII digits may verify.
    _configure(monkeypatch)
    org_id = await _org_id()
    body = _event(
        "customer.subscription.created", _subscription_payload(org_id)
    )
    resp = await _post(auth_client, body, f"t=1_700_000_000,v1={'0' * 64}")
    assert resp.status_code == 400
    (plan, _), row = await _org_state(org_id)
    assert plan == "free" and row is None


def test_verify_signature_rejects_non_ascii_tokens():
    # Regression: int() accepts Unicode decimal digits (e.g. Arabic-Indic),
    # so a non-ASCII timestamp used to raise UnicodeEncodeError (500) on
    # the unauthenticated webhook instead of returning False (400).
    # Tested directly: httpx refuses non-ASCII header values client-side.
    from app.core.stripe_client import verify_webhook_signature

    body = b'{"id": "evt_1"}'
    ts = int(time.time())
    unicode_ts = str(ts).translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))
    assert not verify_webhook_signature(
        body, f"t={unicode_ts},v1={'0' * 64}", SECRET
    )
    assert not verify_webhook_signature(
        body, f"t={ts},v1={'é' * 64}", SECRET
    )


async def test_verify_signature_rejects_v0_and_secret_entries():
    from app.core.stripe_client import verify_webhook_signature

    body = b'{"id": "evt_1"}'
    ts = int(time.time())
    header = f"t={ts},v0=deadbeef,secret=whsec_test_fake"
    assert not verify_webhook_signature(body, header, SECRET)
    header = f"t={ts},v1={hmac.new(SECRET.encode(), str(ts).encode() + b'.' + body, hashlib.sha256).hexdigest()}"
    assert verify_webhook_signature(body, header, SECRET)
