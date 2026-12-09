"""V15.2: Telegram, Discord & Microsoft Teams alert channels.

Covers create/update config validation per type (422 on missing or
empty required keys), the worker dispatch payloads each service
receives (monkeypatched httpx — URL host/path shape, chat_id, body),
and the V14.2 ledger contract for the new types: a failed delivery
writes a retry payload containing **no** bot token or webhook URL,
and retries/replays re-read the destination from the channel's
current config. Also: escalation-step delivery to a Discord channel,
foreign-org isolation and anonymous 401s.
"""
import json
import socket
from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse

import httpx
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app import worker
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import AlertChannel, NotificationDelivery
from app.worker import deliver_alert_notification, retry_due_notifications

CHANNELS = "/api/v1/alert-channels"
TELEGRAM_TOKEN = "123456789:AAFakeTokenSECRET-not-in-ledger"
TELEGRAM_CHAT_ID = "-1001234567890"
DISCORD_URL = "https://discord.com/api/webhooks/1234567890/SECRET-not-in-ledger"
DISCORD_URL_2 = "https://discord.com/api/webhooks/9876543210/ROTATED-not-in-ledger"
TEAMS_URL = "https://outlook.office.com/webhook/SECRET-not-in-ledger/IncomingWebhook/abc"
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
EXPECTED_TEXT = (
    "[PulseGrid] Incident OPENED: API is down "
    "(severity: critical, monitor: API Prod)"
)
SECRETS = (TELEGRAM_TOKEN, DISCORD_URL, DISCORD_URL_2, TEAMS_URL)


# --- Helpers ---------------------------------------------------------------------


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


async def _create_channel(auth_client, channel_type: str, config: dict) -> dict:
    resp = await auth_client.post(
        CHANNELS, json={"type": channel_type, "config": config}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _channel_row(channel_id: int) -> AlertChannel:
    async with AsyncSessionLocal() as db:
        return await db.get(AlertChannel, channel_id)


async def _rows(channel_id: int) -> list[NotificationDelivery]:
    async with AsyncSessionLocal() as db:
        stmt = (
            select(NotificationDelivery)
            .where(NotificationDelivery.channel_id == channel_id)
            .order_by(NotificationDelivery.id)
        )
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


def _httpx_capture(calls: list, statuses: list):
    """Replace httpx.AsyncClient.post with a recording fake."""

    async def fake_post(self, url, json=None, **kwargs):
        calls.append({"url": str(url), "json": json})
        return httpx.Response(statuses.pop(0))

    return fake_post


async def _deliver(channel_id: int, payload=None):
    async with AsyncSessionLocal() as db:
        row = await db.get(AlertChannel, channel_id)
        return await deliver_alert_notification(
            db,
            row,
            "incident.opened",
            payload
            or worker.build_slack_payload("incident.opened", INCIDENT_PAYLOAD),
            incident_id=7,
        )


def _assert_no_secret_in_ledger(rows: list[NotificationDelivery]) -> None:
    for row in rows:
        for secret in SECRETS:
            assert secret not in row.payload_json, row.payload_json
            assert secret not in (row.error_message or "")


# --- Create & validation -----------------------------------------------------------


async def test_create_telegram_discord_teams_channels(auth_client):
    telegram = await _create_channel(
        auth_client,
        "telegram",
        {"bot_token": TELEGRAM_TOKEN, "chat_id": TELEGRAM_CHAT_ID},
    )
    # Read-back echoes the full config — the same convention Slack
    # webhook_url already follows on this endpoint.
    assert telegram["type"] == "telegram"
    assert telegram["config"] == {
        "bot_token": TELEGRAM_TOKEN,
        "chat_id": TELEGRAM_CHAT_ID,
    }
    # Integer chat ids (numeric Telegram ids) are accepted too.
    numeric = await _create_channel(
        auth_client, "telegram", {"bot_token": "t", "chat_id": -1001234567890}
    )
    assert numeric["config"]["chat_id"] == -1001234567890

    discord = await _create_channel(
        auth_client, "discord", {"webhook_url": DISCORD_URL}
    )
    assert discord["config"] == {"webhook_url": DISCORD_URL}
    teams = await _create_channel(auth_client, "teams", {"webhook_url": TEAMS_URL})
    assert teams["config"] == {"webhook_url": TEAMS_URL}

    listed = await auth_client.get(CHANNELS)
    assert listed.status_code == 200
    assert {c["type"] for c in listed.json()} == {"telegram", "discord", "teams"}


async def test_create_channel_validation_422(auth_client):
    bad_payloads = [
        # telegram: bot_token + chat_id both required, non-empty
        {"type": "telegram", "config": {"chat_id": TELEGRAM_CHAT_ID}},
        {"type": "telegram", "config": {"bot_token": " ", "chat_id": "1"}},
        {"type": "telegram", "config": {"bot_token": TELEGRAM_TOKEN}},
        {"type": "telegram", "config": {"bot_token": TELEGRAM_TOKEN, "chat_id": ""}},
        {"type": "telegram", "config": {"bot_token": TELEGRAM_TOKEN, "chat_id": True}},
        {"type": "telegram", "config": {"bot_token": TELEGRAM_TOKEN, "chat_id": ["x"]}},
        # discord / teams: https webhook_url required
        {"type": "discord", "config": {}},
        {"type": "discord", "config": {"webhook_url": ""}},
        {"type": "discord", "config": {"webhook_url": "http://discord.com/api/webhooks/x"}},
        {"type": "teams", "config": {}},
        {"type": "teams", "config": {"webhook_url": ""}},
        {"type": "teams", "config": {"webhook_url": "http://outlook.office.com/x"}},
        # unknown type entirely
        {"type": "pagerduty", "config": {"webhook_url": "https://example.com"}},
    ]
    for payload in bad_payloads:
        resp = await auth_client.post(CHANNELS, json=payload)
        assert resp.status_code == 422, (payload, resp.text)


async def test_patch_channel_config_validates_and_updates(auth_client):
    discord = await _create_channel(
        auth_client, "discord", {"webhook_url": DISCORD_URL}
    )
    cid = discord["id"]

    rotated = await auth_client.patch(
        f"{CHANNELS}/{cid}", json={"config": {"webhook_url": DISCORD_URL_2}}
    )
    assert rotated.status_code == 200, rotated.text
    assert rotated.json()["config"] == {"webhook_url": DISCORD_URL_2}

    for bad_config in ({}, {"webhook_url": ""}, {"webhook_url": "http://x"}, None):
        resp = await auth_client.patch(
            f"{CHANNELS}/{cid}", json={"config": bad_config}
        )
        assert resp.status_code == 422, (bad_config, resp.text)

    # The failed patches left the stored config untouched, and the
    # pre-existing is_active patch still works.
    current = await auth_client.get(CHANNELS)
    stored = [c for c in current.json() if c["id"] == cid][0]
    assert stored["config"] == {"webhook_url": DISCORD_URL_2}
    paused = await auth_client.patch(f"{CHANNELS}/{cid}", json={"is_active": False})
    assert paused.status_code == 200
    assert paused.json()["is_active"] is False

    telegram = await _create_channel(
        auth_client,
        "telegram",
        {"bot_token": TELEGRAM_TOKEN, "chat_id": TELEGRAM_CHAT_ID},
    )
    missing_chat = await auth_client.patch(
        f"{CHANNELS}/{telegram['id']}",
        json={"config": {"bot_token": TELEGRAM_TOKEN}},
    )
    assert missing_chat.status_code == 422, missing_chat.text


# --- Dispatch payloads (monkeypatched httpx) ----------------------------------------


async def test_telegram_dispatch_payload_and_ledger(auth_client, monkeypatch):
    channel = await _create_channel(
        auth_client,
        "telegram",
        {"bot_token": TELEGRAM_TOKEN, "chat_id": TELEGRAM_CHAT_ID},
    )
    calls: list = []
    # Patched after the API create: the fake must only see worker sends,
    # never the test client's own requests.
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [200]))
    delivery = await _deliver(channel["id"])
    assert delivery is not None
    assert delivery.status == "delivered"
    assert delivery.channel_type == "telegram"
    assert delivery.response_status == 200

    assert len(calls) == 1
    parsed = urlparse(calls[0]["url"])
    assert parsed.scheme == "https"
    assert parsed.hostname == "api.telegram.org"
    assert parsed.path == f"/bot{TELEGRAM_TOKEN}/sendMessage"
    # Text only: chat_id + text, no parse_mode or other surprises.
    assert calls[0]["json"] == {"chat_id": TELEGRAM_CHAT_ID, "text": EXPECTED_TEXT}

    rows = await _rows(channel["id"])
    assert json.loads(rows[0].payload_json) == {"text": EXPECTED_TEXT}
    _assert_no_secret_in_ledger(rows)


async def test_discord_dispatch_payload_and_ledger(auth_client, monkeypatch):
    channel = await _create_channel(
        auth_client, "discord", {"webhook_url": DISCORD_URL}
    )
    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [204]))
    delivery = await _deliver(channel["id"])
    assert delivery is not None
    assert delivery.status == "delivered"
    assert delivery.response_status == 204

    assert len(calls) == 1
    assert calls[0]["url"] == DISCORD_URL
    assert urlparse(calls[0]["url"]).hostname == "discord.com"
    assert calls[0]["json"] == {"content": EXPECTED_TEXT}

    rows = await _rows(channel["id"])
    assert json.loads(rows[0].payload_json) == {"text": EXPECTED_TEXT}
    _assert_no_secret_in_ledger(rows)


async def test_teams_dispatch_payload_and_ledger(auth_client, monkeypatch):
    channel = await _create_channel(
        auth_client, "teams", {"webhook_url": TEAMS_URL}
    )
    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [200]))
    delivery = await _deliver(channel["id"])
    assert delivery is not None
    assert delivery.status == "delivered"

    assert len(calls) == 1
    assert calls[0]["url"] == TEAMS_URL
    assert calls[0]["json"] == {"text": EXPECTED_TEXT}

    rows = await _rows(channel["id"])
    assert json.loads(rows[0].payload_json) == {"text": EXPECTED_TEXT}
    _assert_no_secret_in_ledger(rows)


# --- Ledger safety, retries, config re-read ------------------------------------------


async def test_telegram_500_schedules_retry_with_no_token_in_ledger(
    auth_client, monkeypatch
):
    channel = await _create_channel(
        auth_client,
        "telegram",
        {"bot_token": TELEGRAM_TOKEN, "chat_id": TELEGRAM_CHAT_ID},
    )
    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [500, 200]))
    first = await _deliver(channel["id"])
    assert first.status == "retry_scheduled"
    assert first.response_status == 500
    assert first.next_attempt_at is not None
    _assert_no_secret_in_ledger([first])

    await _make_due()
    async with AsyncSessionLocal() as db:
        assert await retry_due_notifications(db, now=NOW) == 1
    rows = await _rows(channel["id"])
    assert [r.status for r in rows] == ["retry_scheduled", "delivered"]
    assert rows[1].group_id == first.group_id
    assert len(calls) == 2
    _assert_no_secret_in_ledger(rows)


async def test_teams_400_is_terminal_failed(auth_client, monkeypatch):
    channel = await _create_channel(
        auth_client, "teams", {"webhook_url": TEAMS_URL}
    )
    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [400]))
    delivery = await _deliver(channel["id"])
    assert delivery.status == "failed"
    assert delivery.response_status == 400
    assert delivery.next_attempt_at is None
    async with AsyncSessionLocal() as db:
        assert await retry_due_notifications(db, now=NOW + timedelta(days=1)) == 0
    assert len(await _rows(channel["id"])) == 1
    _assert_no_secret_in_ledger(await _rows(channel["id"]))


async def test_retry_rereads_rotated_discord_config(auth_client, monkeypatch):
    calls: list = []

    async def fake_send(url, text):
        calls.append((url, text))
        return 500 if len(calls) == 1 else 200

    monkeypatch.setattr(worker, "send_discord_alert", fake_send)
    channel = await _create_channel(
        auth_client, "discord", {"webhook_url": DISCORD_URL}
    )
    first = await _deliver(channel["id"], {"text": "hello"})
    assert first.status == "retry_scheduled"
    assert calls[0][0] == DISCORD_URL

    # Rotate the webhook via the PATCH endpoint, then let the sweep
    # retry: the stored payload must be re-sent to the *new* URL.
    rotated = await auth_client.patch(
        f"{CHANNELS}/{channel['id']}",
        json={"config": {"webhook_url": DISCORD_URL_2}},
    )
    assert rotated.status_code == 200, rotated.text

    await _make_due()
    async with AsyncSessionLocal() as db:
        assert await retry_due_notifications(db, now=NOW) == 1
    rows = await _rows(channel["id"])
    assert [r.status for r in rows] == ["retry_scheduled", "delivered"]
    assert calls[1] == (DISCORD_URL_2, "hello")
    _assert_no_secret_in_ledger(rows)


async def test_invalid_channel_config_sends_nothing_and_ledgers_nothing(
    auth_client,
):
    # Rows written straight to the DB bypass API validation; the
    # worker must keep the pre-V14.2 skip behaviour (None, no row).
    async with AsyncSessionLocal() as db:
        org_channels = [
            AlertChannel(org_id=1, type="telegram", config_json="{}"),
            AlertChannel(org_id=1, type="discord", config_json="{}"),
            AlertChannel(org_id=1, type="teams", config_json="not json"),
        ]
        for row in org_channels:
            db.add(row)
        await db.commit()
        ids = [row.id for row in org_channels]

    for channel_id in ids:
        async with AsyncSessionLocal() as db:
            row = await db.get(AlertChannel, channel_id)
            result = await deliver_alert_notification(
                db, row, "incident.opened", {"text": "x"}
            )
        assert result is None
        assert await _rows(channel_id) == []


# --- End-to-end dispatch & escalation --------------------------------------------------


async def _closed_port() -> int:
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    return port


async def test_check_now_dispatches_to_discord_channel(auth_client, monkeypatch):
    calls: list = []

    async def fake_send(url, text):
        calls.append((url, text))
        return 200

    monkeypatch.setattr(worker, "send_discord_alert", fake_send)
    channel = await _create_channel(
        auth_client, "discord", {"webhook_url": DISCORD_URL}
    )
    port = await _closed_port()
    created = await auth_client.post(
        "/api/v1/monitors",
        json={"name": "Down DB", "url": f"127.0.0.1:{port}", "monitor_type": "tcp"},
    )
    assert created.status_code == 201, created.text

    resp = await auth_client.post(f"/api/v1/monitors/{created.json()['id']}/check-now")
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "down"

    assert len(calls) == 1
    assert calls[0][0] == DISCORD_URL
    assert "Down DB is down" in calls[0][1]
    rows = await _rows(channel["id"])
    assert len(rows) == 1
    assert rows[0].channel_type == "discord"
    assert rows[0].status == "delivered"
    _assert_no_secret_in_ledger(rows)


async def test_escalation_step_delivers_to_discord_channel(auth_client, monkeypatch):
    calls: list = []

    async def fake_send(url, text):
        calls.append((url, text))
        return 200

    monkeypatch.setattr(worker, "send_discord_alert", fake_send)
    channel = await _create_channel(
        auth_client, "discord", {"webhook_url": DISCORD_URL}
    )
    policy = await auth_client.post(
        "/api/v1/escalation-policies",
        json={
            "name": "Discord on-call",
            "steps": [{"alert_channel_id": channel["id"], "delay_minutes": 0}],
        },
    )
    assert policy.status_code == 201, policy.text
    monitor = await auth_client.post(
        "/api/v1/monitors",
        json={
            "name": "Esc API",
            "url": "https://example.com/health",
            "escalation_policy_id": policy.json()["id"],
        },
    )
    assert monitor.status_code == 201, monitor.text
    incident = await auth_client.post(
        "/api/v1/incidents",
        json={
            "monitor_id": monitor.json()["id"],
            "title": "Esc API down",
            "severity": "critical",
        },
    )
    assert incident.status_code == 201, incident.text

    async with AsyncSessionLocal() as db:
        await worker.escalate_incidents(db)

    # Creating the incident already dispatched incident.opened to the
    # channel (first call); the escalation sweep adds the second.
    escalated_calls = [c for c in calls if "still open and unacknowledged" in c[1]]
    assert len(escalated_calls) == 1
    assert escalated_calls[0][0] == DISCORD_URL
    assert "Esc API down" in escalated_calls[0][1]
    rows = await _rows(channel["id"])
    escalated = [r for r in rows if r.event_type == "incident.escalated"]
    assert len(escalated) == 1
    assert escalated[0].channel_type == "discord"
    assert escalated[0].status == "delivered"
    _assert_no_secret_in_ledger(rows)


# --- Isolation & auth ------------------------------------------------------------------


async def test_alert_channel_foreign_org_isolated(auth_client):
    channel = await _create_channel(
        auth_client, "discord", {"webhook_url": DISCORD_URL}
    )
    cid = channel["id"]
    other = await _register_extra_client("v152-foreign@test.io", "V152 Foreign")

    listed = await other.get(CHANNELS)
    assert listed.status_code == 200
    assert all(c["id"] != cid for c in listed.json())
    assert (
        await other.patch(
            f"{CHANNELS}/{cid}", json={"config": {"webhook_url": DISCORD_URL_2}}
        )
    ).status_code == 404
    assert (await other.delete(f"{CHANNELS}/{cid}")).status_code == 404
    assert (await other.get(f"{CHANNELS}/{cid}/deliveries")).status_code == 404

    # The owner's channel is untouched.
    mine = await auth_client.get(CHANNELS)
    stored = [c for c in mine.json() if c["id"] == cid][0]
    assert stored["config"] == {"webhook_url": DISCORD_URL}
    assert stored["is_active"] is True


async def test_alert_channel_anonymous_401(client):
    assert (await client.get(CHANNELS)).status_code == 401
    assert (
        await client.post(
            CHANNELS, json={"type": "discord", "config": {"webhook_url": DISCORD_URL}}
        )
    ).status_code == 401
