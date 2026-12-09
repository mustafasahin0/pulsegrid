"""V14.2: alert notification ledger & retries.

Covers the ``notification_deliveries`` ledger written by
``deliver_alert_notification``: Slack 500 -> retry_scheduled -> sweep ->
delivered (attempt chain, shared ``group_id``, URL re-read from channel
config at retry and never stored in the ledger), Slack 400 terminal,
email SMTP exception -> retry -> delivered (via the ``_send_smtp_email``
seam) plus the dev-fallback delivered path, exhaustion -> ``dead`` at
the constant cap of 4, invalid channel configs creating no row (the
decided current-skip behaviour), silenced incidents creating no rows,
channel deleted/inactive before retry -> ``dead``, the deliveries read
endpoint, and manual replay (success, 409 on non-terminal, 404
foreign, member 403).

HTTP/SMTP seams are mocked the way the existing suites do it:
``worker.send_slack_alert`` (fakes may return an HTTP status int — the
real implementation's contract — or a legacy bool) and
``worker._send_smtp_email`` behind ``send_email_alert``.
"""
import json
import socket
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app import worker
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import AlertChannel, NotificationDelivery
from app.worker import (
    deliver_alert_notification,
    retry_due_notifications,
)

SLACK_URL = "https://hooks.slack.com/services/T000TEST/SECRET-not-in-ledger"
NOW = datetime.now(UTC)
INCIDENT_PAYLOAD = {
    "event": "incident.opened",
    "incident": {
        "id": 7,
        "title": "API is down",
        "severity": "critical",
        "status": "investigating",
        "monitor": {"id": 3, "name": "API Prod"},
    },
}


# --- Helpers ---------------------------------------------------------------------


async def _create_channel(auth_client, **overrides) -> dict:
    payload = {"type": "slack", "config": {"webhook_url": SLACK_URL}}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/alert-channels", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_email_channel(auth_client) -> dict:
    return await _create_channel(
        auth_client,
        type="email",
        config={"emails": ["oncall@test.io"]},
    )


async def _channel_row(channel_id: int) -> AlertChannel:
    async with AsyncSessionLocal() as db:
        return await db.get(AlertChannel, channel_id)


async def _rows(channel_id: int | None = None) -> list[NotificationDelivery]:
    async with AsyncSessionLocal() as db:
        stmt = select(NotificationDelivery).order_by(NotificationDelivery.id)
        if channel_id is not None:
            stmt = stmt.where(NotificationDelivery.channel_id == channel_id)
        return list((await db.scalars(stmt)).all())


async def _make_due() -> None:
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(NotificationDelivery).where(
                    NotificationDelivery.next_attempt_at.is_not(None)
                )
            )
        ).all()
        for row in rows:
            row.next_attempt_at = (NOW - timedelta(seconds=1)).replace(tzinfo=None)
        await db.commit()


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


async def _make_teammate(auth_client, email: str, role: str = "member") -> AsyncClient:
    resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": role}
    )
    assert resp.status_code == 201, resp.text
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    accept = await ac.post(
        "/api/v1/auth/accept-invite",
        json={"token": resp.json()["token"], "password": "teammatepass1", "name": "T"},
    )
    assert accept.status_code == 200, accept.text
    ac.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    return ac


def _slack_fake(outcomes: list, calls: list):
    async def fake_send(url, payload):
        calls.append((url, payload))
        return outcomes.pop(0)

    return fake_send


# --- Slack: transient failure -> scheduled -> sweep -> delivered -------------------


async def test_slack_500_scheduled_then_sweep_delivered(auth_client, monkeypatch):
    calls: list = []
    monkeypatch.setattr(
        worker, "send_slack_alert", _slack_fake([500, 200], calls)
    )
    channel = await _create_channel(auth_client)
    row = await _channel_row(channel["id"])
    async with AsyncSessionLocal() as db:
        db.add(row)
        first = await deliver_alert_notification(
            db,
            row,
            "incident.opened",
            worker.build_slack_payload("incident.opened", INCIDENT_PAYLOAD),
            incident_id=7,
        )
    assert first is not None
    assert first.status == "retry_scheduled"
    assert first.attempt == 1
    assert first.response_status == 500
    assert first.channel_type == "slack"
    assert first.event_type == "incident.opened"
    assert first.incident_id == 7
    assert first.next_attempt_at is not None
    assert first.group_id
    # Sanitized payload: the Slack URL/secret is nowhere in the ledger row.
    assert SLACK_URL not in first.payload_json
    assert "SECRET-not-in-ledger" not in first.payload_json
    assert SLACK_URL not in (first.error_message or "")
    assert json.loads(first.payload_json) == {
        "text": "[PulseGrid] Incident OPENED: API is down "
        "(severity: critical, monitor: API Prod)"
    }

    # Sweep before due: nothing happens.
    async with AsyncSessionLocal() as db:
        assert await retry_due_notifications(db, now=NOW) == 0
    assert len(calls) == 1

    await _make_due()
    async with AsyncSessionLocal() as db:
        assert await retry_due_notifications(db, now=NOW) == 1
    rows = await _rows(channel["id"])
    assert len(rows) == 2
    second = rows[1]
    assert second.attempt == 2
    assert second.group_id == first.group_id
    assert second.status == "delivered"
    assert second.response_status == 200
    assert second.next_attempt_at is None
    assert second.payload_json == first.payload_json
    # The retry re-read the URL from the channel config but sent the
    # same sanitized message payload.
    assert calls[1][0] == SLACK_URL
    assert calls[1][1] == json.loads(first.payload_json)

    # Sweeping again is a no-op (scheduled row superseded).
    async with AsyncSessionLocal() as db:
        assert await retry_due_notifications(db, now=NOW) == 0
    assert len(await _rows(channel["id"])) == 2


async def test_slack_400_is_terminal_failed(auth_client, monkeypatch):
    calls: list = []
    monkeypatch.setattr(worker, "send_slack_alert", _slack_fake([400], calls))
    channel = await _create_channel(auth_client)
    async with AsyncSessionLocal() as db:
        row = await db.get(AlertChannel, channel["id"])
        delivery = await deliver_alert_notification(
            db, row, "incident.opened", {"text": "x"}, incident_id=7
        )
    assert delivery.status == "failed"
    assert delivery.response_status == 400
    assert delivery.next_attempt_at is None
    async with AsyncSessionLocal() as db:
        assert await retry_due_notifications(db, now=NOW + timedelta(days=1)) == 0
    assert len(await _rows(channel["id"])) == 1


async def test_slack_bool_fake_backcompat(auth_client, monkeypatch):
    # Legacy test doubles return a bare bool: True -> delivered,
    # False -> retryable failure.
    calls: list = []
    monkeypatch.setattr(worker, "send_slack_alert", _slack_fake([False, True], calls))
    channel = await _create_channel(auth_client)
    async with AsyncSessionLocal() as db:
        row = await db.get(AlertChannel, channel["id"])
        first = await deliver_alert_notification(
            db, row, "incident.opened", {"text": "x"}
        )
    assert first.status == "retry_scheduled"
    assert first.response_status is None
    await _make_due()
    async with AsyncSessionLocal() as db:
        assert await retry_due_notifications(db, now=NOW) == 1
    rows = await _rows(channel["id"])
    assert rows[1].status == "delivered"
    assert rows[1].attempt == 2


async def test_slack_exhaustion_dead_at_four(auth_client, monkeypatch):
    calls: list = []
    monkeypatch.setattr(
        worker, "send_slack_alert", _slack_fake([500, 500, 500, 500], calls)
    )
    channel = await _create_channel(auth_client)
    async with AsyncSessionLocal() as db:
        row = await db.get(AlertChannel, channel["id"])
        await deliver_alert_notification(db, row, "incident.opened", {"text": "x"})
    for expected_attempt in (2, 3, 4):
        await _make_due()
        async with AsyncSessionLocal() as db:
            assert await retry_due_notifications(db, now=NOW) == 1
        rows = await _rows(channel["id"])
        assert rows[-1].attempt == expected_attempt
    assert [r.status for r in rows] == [
        "retry_scheduled",
        "retry_scheduled",
        "retry_scheduled",
        "dead",
    ]
    assert rows[-1].next_attempt_at is None
    assert len({r.group_id for r in rows}) == 1


# --- Email: SMTP exception -> retry -> delivered; dev fallback ----------------------


async def test_email_smtp_exception_scheduled_then_delivered(
    auth_client, monkeypatch
):
    attempts: list = []

    def flaky_smtp(to_addrs, subject, body):
        attempts.append((to_addrs, subject, body))
        if len(attempts) == 1:
            raise RuntimeError("smtp connection refused")
        return True

    monkeypatch.setattr(worker.settings, "smtp_host", "smtp.test.io")
    monkeypatch.setattr(worker, "_send_smtp_email", flaky_smtp)
    channel = await _create_email_channel(auth_client)
    async with AsyncSessionLocal() as db:
        row = await db.get(AlertChannel, channel["id"])
        first = await deliver_alert_notification(
            db,
            row,
            "incident.opened",
            {"subject": "S", "body": "B"},
            incident_id=7,
        )
    assert first.status == "retry_scheduled"
    assert first.response_status is None
    assert first.error_message
    stored = json.loads(first.payload_json)
    assert stored == {"to": ["oncall@test.io"], "subject": "S", "body": "B"}
    assert attempts[0] == (["oncall@test.io"], "S", "B")

    await _make_due()
    async with AsyncSessionLocal() as db:
        assert await retry_due_notifications(db, now=NOW) == 1
    rows = await _rows(channel["id"])
    assert rows[1].status == "delivered"
    assert rows[1].attempt == 2
    assert rows[1].group_id == first.group_id
    assert attempts[1] == (["oncall@test.io"], "S", "B")


async def test_email_dev_fallback_counts_delivered(auth_client, monkeypatch):
    # No SMTP host configured: send_email_alert log-only fallback -> True.
    monkeypatch.setattr(worker.settings, "smtp_host", "")
    channel = await _create_email_channel(auth_client)
    async with AsyncSessionLocal() as db:
        row = await db.get(AlertChannel, channel["id"])
        delivery = await deliver_alert_notification(
            db, row, "incident.resolved", {"subject": "S", "body": "B"}
        )
    assert delivery.status == "delivered"
    assert delivery.next_attempt_at is None
    assert json.loads(delivery.payload_json)["to"] == ["oncall@test.io"]


async def test_email_bool_fake_failure_schedules(auth_client, monkeypatch):
    sent: list = []

    async def failing_send(to_addrs, subject, body):
        sent.append((to_addrs, subject, body))
        return False

    monkeypatch.setattr(worker, "send_email_alert", failing_send)
    channel = await _create_email_channel(auth_client)
    async with AsyncSessionLocal() as db:
        row = await db.get(AlertChannel, channel["id"])
        delivery = await deliver_alert_notification(
            db, row, "incident.opened", {"subject": "S", "body": "B"}
        )
    assert delivery.status == "retry_scheduled"
    assert sent == [(["oncall@test.io"], "S", "B")]


# --- Invalid config: no row (current skip behaviour, decided) -----------------------


async def test_invalid_config_creates_no_row(auth_client, monkeypatch):
    calls: list = []
    monkeypatch.setattr(worker, "send_slack_alert", _slack_fake([200], calls))
    channel = await _create_channel(auth_client)
    # Corrupt the stored config directly (the API rejects these shapes).
    async with AsyncSessionLocal() as db:
        row = await db.get(AlertChannel, channel["id"])
        row.config_json = "{not json"
        await db.commit()
    row = await _channel_row(channel["id"])
    async with AsyncSessionLocal() as db:
        assert (
            await deliver_alert_notification(db, row, "incident.opened", {"text": "x"})
            is None
        )
    assert calls == []
    assert await _rows(channel["id"]) == []

    # Slack config without a webhook_url, and email without recipients:
    # same skip, no row.
    async with AsyncSessionLocal() as db:
        row = await db.get(AlertChannel, channel["id"])
        row.config_json = "{}"
        await db.commit()
    row = await _channel_row(channel["id"])
    async with AsyncSessionLocal() as db:
        assert (
            await deliver_alert_notification(db, row, "incident.opened", {"text": "x"})
            is None
        )
    email_channel = await _create_email_channel(auth_client)
    async with AsyncSessionLocal() as db:
        erow = await db.get(AlertChannel, email_channel["id"])
        erow.config_json = "{}"
        await db.commit()
        assert (
            await deliver_alert_notification(
                db, erow, "incident.opened", {"subject": "S", "body": "B"}
            )
            is None
        )
    assert await _rows() == []


# --- Gating: silences create no rows (end-to-end) -----------------------------------


async def test_silenced_incident_creates_no_rows(auth_client, monkeypatch):
    calls: list = []
    monkeypatch.setattr(worker, "send_slack_alert", _slack_fake([200], calls))
    channel = await _create_channel(auth_client)
    monitor = await auth_client.post(
        "/api/v1/monitors",
        json={"name": "Silenced DB", "url": "https://example.com"},
    )
    assert monitor.status_code == 201, monitor.text
    window = {
        "starts_at": (NOW - timedelta(hours=1)).isoformat(),
        "ends_at": (NOW + timedelta(hours=1)).isoformat(),
    }
    silence = await auth_client.post(
        "/api/v1/silences", json={"name": "Freeze", **window}
    )
    assert silence.status_code == 201, silence.text

    opened = await auth_client.post(
        "/api/v1/incidents",
        json={
            "monitor_id": monitor.json()["id"],
            "title": "DB on fire",
            "severity": "critical",
        },
    )
    assert opened.status_code == 201, opened.text
    assert calls == []
    assert await _rows(channel["id"]) == []


async def test_dispatch_end_to_end_writes_ledger_rows(auth_client, monkeypatch):
    calls: list = []
    monkeypatch.setattr(worker, "send_slack_alert", _slack_fake([True], calls))
    slack = await _create_channel(auth_client)
    email = await _create_email_channel(auth_client)
    monkeypatch.setattr(worker.settings, "smtp_host", "")

    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    monitor = await auth_client.post(
        "/api/v1/monitors",
        json={"name": "Ledger DB", "url": f"127.0.0.1:{port}", "monitor_type": "tcp"},
    )
    assert monitor.status_code == 201, monitor.text
    checked = await auth_client.post(
        f"/api/v1/monitors/{monitor.json()['id']}/check-now"
    )
    assert checked.status_code == 200, checked.text
    assert checked.json()["status"] == "down"

    slack_rows = await _rows(slack["id"])
    assert len(slack_rows) == 1
    assert slack_rows[0].status == "delivered"
    assert slack_rows[0].event_type == "incident.opened"
    assert slack_rows[0].incident_id is not None
    assert SLACK_URL not in slack_rows[0].payload_json
    email_rows = await _rows(email["id"])
    assert len(email_rows) == 1
    assert email_rows[0].status == "delivered"
    assert json.loads(email_rows[0].payload_json)["to"] == ["oncall@test.io"]
    assert email_rows[0].incident_id == slack_rows[0].incident_id


# --- Sweep: channel deleted / inactive before retry -> dead -------------------------


async def test_channel_deleted_before_retry_goes_dead(auth_client, monkeypatch):
    calls: list = []
    monkeypatch.setattr(worker, "send_slack_alert", _slack_fake([500, 200], calls))
    channel = await _create_channel(auth_client)
    async with AsyncSessionLocal() as db:
        row = await db.get(AlertChannel, channel["id"])
        await deliver_alert_notification(db, row, "incident.opened", {"text": "x"})
    deleted = await auth_client.delete(f"/api/v1/alert-channels/{channel['id']}")
    assert deleted.status_code == 204, deleted.text
    await _make_due()
    async with AsyncSessionLocal() as db:
        assert await retry_due_notifications(db, now=NOW) == 1
    assert len(calls) == 1  # no second send attempted
    rows = await _rows()
    assert len(rows) == 2
    assert rows[1].status == "dead"
    assert rows[1].error_message == "channel deleted"
    assert rows[1].channel_id is None
    assert rows[1].group_id == rows[0].group_id


async def test_channel_inactive_before_retry_goes_dead(auth_client, monkeypatch):
    calls: list = []
    monkeypatch.setattr(worker, "send_slack_alert", _slack_fake([500, 200], calls))
    channel = await _create_channel(auth_client)
    async with AsyncSessionLocal() as db:
        row = await db.get(AlertChannel, channel["id"])
        await deliver_alert_notification(db, row, "incident.opened", {"text": "x"})
    patched = await auth_client.patch(
        f"/api/v1/alert-channels/{channel['id']}", json={"is_active": False}
    )
    assert patched.status_code == 200, patched.text
    await _make_due()
    async with AsyncSessionLocal() as db:
        assert await retry_due_notifications(db, now=NOW) == 1
    assert len(calls) == 1
    rows = await _rows(channel["id"])
    assert rows[1].status == "dead"
    assert rows[1].error_message == "channel inactive"
    assert rows[1].channel_id == channel["id"]


# --- Read endpoint + manual replay --------------------------------------------------


async def _failed_slack_row(auth_client, monkeypatch, outcomes):
    calls: list = []
    monkeypatch.setattr(worker, "send_slack_alert", _slack_fake(outcomes, calls))
    channel = await _create_channel(auth_client)
    async with AsyncSessionLocal() as db:
        row = await db.get(AlertChannel, channel["id"])
        delivery = await deliver_alert_notification(
            db, row, "incident.opened", {"text": "boom"}, incident_id=7
        )
    return channel, delivery, calls


async def test_list_deliveries_endpoint(auth_client, monkeypatch):
    channel, first, _calls = await _failed_slack_row(auth_client, monkeypatch, [400])
    resp = await auth_client.get(f"/api/v1/alert-channels/{channel['id']}/deliveries")
    assert resp.status_code == 200, resp.text
    rows = resp.json()
    assert len(rows) == 1
    row = rows[0]
    assert row["id"] == first.id
    assert row["org_id"] == first.org_id
    assert row["channel_id"] == channel["id"]
    assert row["incident_id"] == 7
    assert row["channel_type"] == "slack"
    assert row["event_type"] == "incident.opened"
    assert row["status"] == "failed"
    assert row["attempt"] == 1
    assert row["group_id"] == first.group_id
    assert row["next_attempt_at"] is None
    assert row["response_status"] == 400
    assert row["created_at"]
    assert SLACK_URL not in row["payload_json"]

    other = await _register_extra_client("v142-other@test.io", "V142 Other")
    try:
        assert (
            await other.get(f"/api/v1/alert-channels/{channel['id']}/deliveries")
        ).status_code == 404
    finally:
        await other.aclose()


async def test_replay_failed_row_succeeds(auth_client, monkeypatch):
    channel, first, calls = await _failed_slack_row(auth_client, monkeypatch, [400, 200])
    assert first.status == "failed"
    resp = await auth_client.post(f"/api/v1/alert-channels/deliveries/{first.id}/retry")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["attempt"] == 2
    assert body["status"] == "delivered"
    assert body["response_status"] == 200
    assert body["group_id"] == first.group_id
    assert body["payload_json"] == first.payload_json
    assert calls[1][0] == SLACK_URL


async def test_replay_dead_row_creates_next_attempt(auth_client, monkeypatch):
    channel, first, _calls = await _failed_slack_row(
        auth_client, monkeypatch, [500, 500, 200]
    )
    # Force a dead row: direct attempt at the cap via the helper.
    async with AsyncSessionLocal() as db:
        row = await db.get(AlertChannel, channel["id"])
        dead = await deliver_alert_notification(
            db,
            row,
            "incident.opened",
            {"text": "boom"},
            attempt=worker.NOTIFICATION_MAX_ATTEMPTS,
        )
    assert dead.status == "dead"
    resp = await auth_client.post(f"/api/v1/alert-channels/deliveries/{dead.id}/retry")
    assert resp.status_code == 200, resp.text
    assert resp.json()["attempt"] == worker.NOTIFICATION_MAX_ATTEMPTS + 1
    assert resp.json()["status"] == "delivered"
    assert resp.json()["group_id"] == dead.group_id


async def test_replay_scheduled_and_delivered_are_409(auth_client, monkeypatch):
    _channel, scheduled, _calls = await _failed_slack_row(
        auth_client, monkeypatch, [500]
    )
    assert scheduled.status == "retry_scheduled"
    resp = await auth_client.post(
        f"/api/v1/alert-channels/deliveries/{scheduled.id}/retry"
    )
    assert resp.status_code == 409

    _ch2, failed, _c2 = await _failed_slack_row(auth_client, monkeypatch, [400, 200])
    replay = await auth_client.post(
        f"/api/v1/alert-channels/deliveries/{failed.id}/retry"
    )
    assert replay.status_code == 200, replay.text
    again = await auth_client.post(
        f"/api/v1/alert-channels/deliveries/{replay.json()['id']}/retry"
    )
    assert again.status_code == 409  # the new row is delivered


async def test_replay_foreign_and_missing_are_404(auth_client, monkeypatch):
    _channel, failed, _calls = await _failed_slack_row(auth_client, monkeypatch, [400])
    other = await _register_extra_client("v142-foreign@test.io", "V142 Foreign")
    try:
        resp = await other.post(
            f"/api/v1/alert-channels/deliveries/{failed.id}/retry"
        )
        assert resp.status_code == 404
    finally:
        await other.aclose()
    resp = await auth_client.post("/api/v1/alert-channels/deliveries/999999/retry")
    assert resp.status_code == 404


async def test_replay_member_is_403_but_reads_ok(auth_client, monkeypatch):
    channel, failed, _calls = await _failed_slack_row(auth_client, monkeypatch, [400])
    member = await _make_teammate(auth_client, "v142-member@test.io")
    try:
        assert (
            await member.get(f"/api/v1/alert-channels/{channel['id']}/deliveries")
        ).status_code == 200
        resp = await member.post(
            f"/api/v1/alert-channels/deliveries/{failed.id}/retry"
        )
        assert resp.status_code == 403
    finally:
        await member.aclose()


@pytest.fixture(autouse=True)
def _reset_smtp_host(monkeypatch):
    # send_email_alert dev-fallback must stay the default unless a test
    # explicitly configures a host; guard against cross-test leakage.
    monkeypatch.setattr(worker.settings, "smtp_host", "", raising=False)
