"""Billing Phase 3 dunning: payment_failed, grace, trial_will_end."""
import importlib.util as _ilu
import time
from datetime import UTC, datetime
from pathlib import Path as _Path

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models import AuditLog, OrgBilling, StripeWebhookEvent

_spec = _ilu.spec_from_file_location(
    "test_billing_webhook", _Path(__file__).with_name("test_billing_webhook.py")
)
_wh = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_wh)
_configure = _wh._configure
_event = _wh._event
_org_id = _wh._org_id
_org_state = _wh._org_state
_post = _wh._post
_sign = _wh._sign
_subscription_payload = _wh._subscription_payload


async def _grant_pro(auth_client, org_id, *, event_id="evt_grant", created=None):
    body = _event(
        "customer.subscription.created",
        _subscription_payload(org_id, status="active"),
        event_id=event_id,
        created=created,
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200


async def _audit_action(org_id, action):
    async with AsyncSessionLocal() as db:
        return await db.scalar(
            select(AuditLog).where(
                AuditLog.org_id == org_id, AuditLog.action == action
            )
        )


async def test_payment_failed_sets_grace_first_wins(auth_client, monkeypatch):
    _configure(monkeypatch)
    org_id = await _org_id()
    await _grant_pro(auth_client, org_id, created=int(time.time()) - 7200)
    created = int(time.time())
    body = _event(
        "invoice.payment_failed",
        {"id": "in_1", "customer": "cus_test_1"},
        event_id="evt_pf_1",
        created=created,
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    (plan, _), row = await _org_state(org_id)
    assert plan == "pro"
    assert row.grace_until is not None
    grace = row.grace_until if row.grace_until.tzinfo else row.grace_until.replace(tzinfo=UTC)
    assert abs((grace - datetime.fromtimestamp(created, tz=UTC)).total_seconds() - 7 * 86400) < 5
    audit = await _audit_action(org_id, "billing.payment_failed")
    assert audit is not None
    assert "cus_test_1" not in (audit.metadata_json or "")
    assert "in_1" not in (audit.metadata_json or "")

    first = row.grace_until
    body = _event(
        "invoice.payment_failed",
        {"id": "in_2", "customer": "cus_test_1"},
        event_id="evt_pf_2",
        created=created + 3600,
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    (_, _), row2 = await _org_state(org_id)
    assert row2.grace_until == first


async def test_payment_failed_unknown_customer_noop(auth_client, monkeypatch):
    _configure(monkeypatch)
    body = _event(
        "invoice.payment_failed",
        {"id": "in_1", "customer": "cus_unknown"},
        event_id="evt_pf_unknown",
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    async with AsyncSessionLocal() as db:
        row = await db.scalar(
            select(StripeWebhookEvent).where(
                StripeWebhookEvent.stripe_event_id == "evt_pf_unknown"
            )
        )
        assert row is not None and row.org_id is None
        assert await db.scalar(select(OrgBilling)) is None


async def test_past_due_sets_grace_and_active_clears(auth_client, monkeypatch):
    _configure(monkeypatch)
    org_id = await _org_id()
    await _grant_pro(auth_client, org_id, created=int(time.time()) - 7200)
    body = _event(
        "customer.subscription.updated",
        _subscription_payload(org_id, status="past_due"),
        event_id="evt_pd",
        created=int(time.time()),
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    (plan, _), row = await _org_state(org_id)
    assert plan == "pro" and row.grace_until is not None
    body = _event(
        "customer.subscription.updated",
        _subscription_payload(org_id, status="active"),
        event_id="evt_active",
        created=int(time.time()) + 10,
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    (_, _), row = await _org_state(org_id)
    assert row.grace_until is None


async def test_unpaid_sets_grace(auth_client, monkeypatch):
    _configure(monkeypatch)
    org_id = await _org_id()
    await _grant_pro(auth_client, org_id, created=int(time.time()) - 7200)
    body = _event(
        "customer.subscription.updated",
        _subscription_payload(org_id, status="unpaid"),
        event_id="evt_unpaid",
        created=int(time.time()),
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    (_, _), row = await _org_state(org_id)
    assert row.grace_until is not None


async def test_trial_will_end_audits_only_when_trialing(auth_client, monkeypatch):
    _configure(monkeypatch)
    org_id = await _org_id()
    trial_end = int(time.time()) + 2 * 86400
    body = _event(
        "customer.subscription.created",
        _subscription_payload(org_id, status="trialing", period_end=trial_end),
        event_id="evt_trial",
        created=int(time.time()) - 3600,
    )
    # parse_subscription reads trial_end from the payload, not period_end;
    # add it explicitly via a second updated event below.
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    payload = _subscription_payload(org_id, status="trialing", period_end=trial_end)
    payload["trial_end"] = trial_end
    body = _event(
        "customer.subscription.updated",
        payload,
        event_id="evt_trial2",
        created=int(time.time()),
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    body = _event(
        "customer.subscription.trial_will_end",
        payload,
        event_id="evt_twe",
        created=int(time.time()),
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    audit = await _audit_action(org_id, "billing.trial_will_end")
    assert audit is not None
    (plan, _), row = await _org_state(org_id)
    assert row.status == "trialing"


async def test_trial_will_end_active_no_audit(auth_client, monkeypatch):
    _configure(monkeypatch)
    org_id = await _org_id()
    await _grant_pro(auth_client, org_id, created=int(time.time()) - 3600)
    payload = _subscription_payload(org_id, status="active")
    payload["trial_end"] = int(time.time()) + 86400
    body = _event(
        "customer.subscription.trial_will_end",
        payload,
        event_id="evt_twe_active",
        created=int(time.time()),
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    assert await _audit_action(org_id, "billing.trial_will_end") is None


async def test_payment_failed_free_org_no_grace(auth_client, monkeypatch):
    _configure(monkeypatch)
    org_id = await _org_id()
    async with AsyncSessionLocal() as db:
        db.add(OrgBilling(org_id=org_id, stripe_customer_id="cus_free", plan_tier="free"))
        await db.commit()
    body = _event(
        "invoice.payment_failed",
        {"id": "in_1", "customer": "cus_free"},
        event_id="evt_pf_free",
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    (_, _), row = await _org_state(org_id)
    assert row.grace_until is None


async def test_get_subscription_exposes_grace_until(auth_client, monkeypatch):
    _configure(monkeypatch)
    org_id = await _org_id()
    await _grant_pro(auth_client, org_id, created=int(time.time()) - 7200)
    body = _event(
        "customer.subscription.updated",
        _subscription_payload(org_id, status="past_due"),
        event_id="evt_pd2",
        created=int(time.time()),
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    resp = await auth_client.get("/api/v1/billing/subscription")
    assert resp.status_code == 200
    assert resp.json()["grace_until"] is not None
    assert resp.json()["status"] == "past_due"


async def test_stale_payment_failed_after_recovery_ignored(auth_client, monkeypatch):
    """A payment_failed older than the last subscription event must not
    re-set a grace deadline (out-of-order delivery regression)."""
    _configure(monkeypatch)
    org_id = await _org_id()
    now = int(time.time())
    await _grant_pro(auth_client, org_id, created=now - 7200)
    body = _event(
        "customer.subscription.updated",
        _subscription_payload(org_id, status="past_due"),
        event_id="evt_pd_stale",
        created=now - 3600,
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    (_, _), row = await _org_state(org_id)
    assert row.grace_until is not None
    # Recovery (active) clears grace and advances the monotonic guard.
    body = _event(
        "customer.subscription.updated",
        _subscription_payload(org_id, status="active"),
        event_id="evt_active_stale",
        created=now,
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    (_, _), row = await _org_state(org_id)
    assert row.grace_until is None
    assert row.last_event_created == now
    # Stale payment_failed (created between past_due and recovery) ignored:
    # no grace, no audit, guard untouched.
    body = _event(
        "invoice.payment_failed",
        {"id": "in_stale", "customer": "cus_test_1"},
        event_id="evt_pf_stale",
        created=now - 1800,
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    (_, _), row = await _org_state(org_id)
    assert row.grace_until is None
    assert row.last_event_created == now
    assert await _audit_action(org_id, "billing.payment_failed") is None
    # A fresh payment_failed still opens a grace episode.
    body = _event(
        "invoice.payment_failed",
        {"id": "in_fresh", "customer": "cus_test_1"},
        event_id="evt_pf_fresh",
        created=now + 10,
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    (_, _), row = await _org_state(org_id)
    assert row.grace_until is not None
    assert await _audit_action(org_id, "billing.payment_failed") is not None


async def test_canceled_clears_grace(auth_client, monkeypatch):
    _configure(monkeypatch)
    org_id = await _org_id()
    await _grant_pro(auth_client, org_id, created=int(time.time()) - 7200)
    body = _event(
        "customer.subscription.updated",
        _subscription_payload(org_id, status="past_due"),
        event_id="evt_pd_cancel",
        created=int(time.time()) - 3600,
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    (_, _), row = await _org_state(org_id)
    assert row.grace_until is not None
    body = _event(
        "customer.subscription.deleted",
        _subscription_payload(org_id, status="canceled"),
        event_id="evt_cancel",
        created=int(time.time()),
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    (plan, _), row = await _org_state(org_id)
    assert plan == "free"
    assert row.status == "canceled"
    assert row.grace_until is None
    assert row.grace_reminder_sent_at is None


async def test_incomplete_sets_grace(auth_client, monkeypatch):
    _configure(monkeypatch)
    org_id = await _org_id()
    await _grant_pro(auth_client, org_id, created=int(time.time()) - 7200)
    body = _event(
        "customer.subscription.updated",
        _subscription_payload(org_id, status="incomplete"),
        event_id="evt_incomplete",
        created=int(time.time()),
    )
    assert (await _post(auth_client, body, _sign(body))).status_code == 200
    (plan, _), row = await _org_state(org_id)
    assert plan == "pro" and row.grace_until is not None
