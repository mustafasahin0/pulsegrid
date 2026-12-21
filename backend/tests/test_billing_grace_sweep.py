"""Worker billing dunning sweep (Phase 3)."""
import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app import worker
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models import AuditLog, Membership, Organization, OrgBilling, User


async def _make_org(plan="pro", max_monitors=25, slug="sweep-org"):
    async with AsyncSessionLocal() as db:
        org = Organization(name="Sweep Org", slug=slug, plan=plan, max_monitors=max_monitors)
        db.add(org)
        await db.flush()
        org_id = org.id
        await db.commit()
    return org_id


async def _make_billing(org_id, **kwargs):
    async with AsyncSessionLocal() as db:
        db.add(OrgBilling(org_id=org_id, **kwargs))
        await db.commit()


async def _add_member(org_id, email, role):
    async with AsyncSessionLocal() as db:
        user = User(email=email, hashed_password="x")
        db.add(user)
        await db.flush()
        db.add(Membership(user_id=user.id, org_id=org_id, role=role))
        await db.commit()


async def _state(org_id):
    async with AsyncSessionLocal() as db:
        org = await db.get(Organization, org_id)
        row = await db.scalar(select(OrgBilling).where(OrgBilling.org_id == org_id))
        return (org.plan, org.max_monitors), row


async def test_expired_grace_downgrades(client):
    org_id = await _make_org()
    now = datetime.now(UTC)
    await _make_billing(
        org_id, status="past_due", plan_tier="pro",
        grace_until=now - timedelta(hours=1),
    )
    async with AsyncSessionLocal() as db:
        assert await worker.downgrade_expired_grace(db, now=now) == 1
    (plan, max_monitors), row = await _state(org_id)
    assert (plan, max_monitors) == ("free", 3)
    assert row.plan_tier == "free" and row.grace_until is None
    # Terminal status so the API/banner stop reporting a dunning episode.
    assert row.status == "canceled"
    assert row.grace_reminder_sent_at is None
    async with AsyncSessionLocal() as db:
        audit = await db.scalar(
            select(AuditLog).where(AuditLog.action == "billing.grace_expired")
        )
        assert audit is not None
        assert json.loads(audit.metadata_json)["plan_tier"] == "pro"


async def test_future_grace_no_downgrade(client):
    org_id = await _make_org()
    now = datetime.now(UTC)
    await _make_billing(
        org_id, status="past_due", plan_tier="pro",
        grace_until=now + timedelta(days=1),
    )
    async with AsyncSessionLocal() as db:
        assert await worker.downgrade_expired_grace(db, now=now) == 0
    (plan, _), _ = await _state(org_id)
    assert plan == "pro"


async def test_null_grace_backfill(client):
    org_id = await _make_org()
    now = datetime.now(UTC)
    await _make_billing(org_id, status="unpaid", plan_tier="pro", grace_until=None)
    async with AsyncSessionLocal() as db:
        assert await worker.downgrade_expired_grace(db, now=now) == 0
    (_, _), row = await _state(org_id)
    assert row.grace_until is not None


async def test_grace_reminder_once_and_failure_retry(client, monkeypatch):
    org_id = await _make_org()
    await _add_member(org_id, "owner@test.io", "owner")
    await _add_member(org_id, "member@test.io", "member")
    now = datetime.now(UTC)
    await _make_billing(
        org_id, status="past_due", plan_tier="pro",
        grace_until=now + timedelta(days=2),
    )
    sent = []

    async def ok_send(to_addrs, subject, body):
        sent.append((to_addrs, subject))
        return True

    monkeypatch.setattr(worker, "send_email_alert", ok_send)
    async with AsyncSessionLocal() as db:
        assert await worker.send_grace_reminders(db, now=now) == 1
    assert len(sent) == 1 and sent[0][0] == ["owner@test.io"]
    (_, _), row = await _state(org_id)
    assert row.grace_reminder_sent_at is not None
    async with AsyncSessionLocal() as db:
        assert await worker.send_grace_reminders(db, now=now) == 0

    # Failure leaves the stamp NULL, so a retry sends again.
    org2 = await _make_org(plan="pro", slug="sweep-org-2")
    await _add_member(org2, "owner2@test.io", "owner")
    await _make_billing(
        org2, status="past_due", plan_tier="pro",
        grace_until=now + timedelta(days=2),
    )

    async def fail_send(to_addrs, subject, body):
        return False

    monkeypatch.setattr(worker, "send_email_alert", fail_send)
    async with AsyncSessionLocal() as db:
        assert await worker.send_grace_reminders(db, now=now) == 0
    (_, _), row2 = await _state(org2)
    assert row2.grace_reminder_sent_at is None
    monkeypatch.setattr(worker, "send_email_alert", ok_send)
    async with AsyncSessionLocal() as db:
        assert await worker.send_grace_reminders(db, now=now) == 1


async def test_trial_reminder_window(client, monkeypatch):
    org_id = await _make_org()
    await _add_member(org_id, "owner@test.io", "owner")
    now = datetime.now(UTC)
    await _make_billing(
        org_id, status="trialing", plan_tier="pro", trial_end=now + timedelta(hours=48)
    )
    sent = []

    async def ok_send(to_addrs, subject, body):
        sent.append(to_addrs)
        return True

    monkeypatch.setattr(worker, "send_email_alert", ok_send)
    async with AsyncSessionLocal() as db:
        assert await worker.send_trial_end_reminders(db, now=now) == 1
    assert sent == [["owner@test.io"]]
    async with AsyncSessionLocal() as db:
        assert await worker.send_trial_end_reminders(db, now=now) == 0


async def test_reminder_no_recipients_not_stamped(client, monkeypatch):
    """No owner/admin -> no stamp, so the sweep retries once membership
    changes; the reminder is not silently considered delivered."""
    org_id = await _make_org()
    now = datetime.now(UTC)
    await _make_billing(
        org_id, status="past_due", plan_tier="pro",
        grace_until=now + timedelta(days=2),
    )
    sent = []

    async def ok_send(to_addrs, subject, body):
        sent.append(to_addrs)
        return True

    monkeypatch.setattr(worker, "send_email_alert", ok_send)
    async with AsyncSessionLocal() as db:
        assert await worker.send_grace_reminders(db, now=now) == 0
    assert sent == []
    (_, _), row = await _state(org_id)
    assert row.grace_reminder_sent_at is None


async def test_reminder_partial_failure_not_stamped(client, monkeypatch):
    """Stamp only when every recipient succeeded; a partial failure
    keeps the stamp NULL so the missing recipients get a retry."""
    org_id = await _make_org()
    await _add_member(org_id, "owner@test.io", "owner")
    await _add_member(org_id, "admin@test.io", "admin")
    now = datetime.now(UTC)
    await _make_billing(
        org_id, status="past_due", plan_tier="pro",
        grace_until=now + timedelta(days=2),
    )
    attempted = []

    async def partial_send(to_addrs, subject, body):
        attempted.append(to_addrs[0])
        return to_addrs[0] == "admin@test.io"

    monkeypatch.setattr(worker, "send_email_alert", partial_send)
    async with AsyncSessionLocal() as db:
        assert await worker.send_grace_reminders(db, now=now) == 0
    # All recipients are attempted even after a failure.
    assert sorted(attempted) == ["admin@test.io", "owner@test.io"]
    (_, _), row = await _state(org_id)
    assert row.grace_reminder_sent_at is None


async def test_throttle(monkeypatch):
    monkeypatch.setattr(worker, "_last_billing_dunning_attempt", None)
    now = datetime.now(UTC)
    assert worker._billing_dunning_due(now) is True
    monkeypatch.setattr(worker, "_last_billing_dunning_attempt", now)
    assert worker._billing_dunning_due(now) is False
    assert worker._billing_dunning_due(
        now + timedelta(seconds=settings.billing_dunning_interval_seconds)
    ) is True
