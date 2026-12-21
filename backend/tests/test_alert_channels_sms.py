"""SMS (Twilio-compatible REST) alert channel.

Covers create/update config validation (422 on missing or malformed
credentials, non-E.164 numbers, missing consent, bad body_template
placeholders), Fernet encryption at rest in ``secrets_json`` (never
``config_json``, never any read response, never the delivery ledger),
PATCH preserve-if-absent semantics, the worker dispatch payloads the
Twilio-compatible Messages API receives (monkeypatched httpx — URL,
form body, Basic auth, one POST per recipient, template rendering),
retry stability (a retry re-sends only the stored recipient_index),
the ``POST /alert-channels/{id}/test`` endpoint (RBAC, foreign-org
isolation, one POST per recipient, ``alert_channel.test`` audit row),
and escalation-step delivery.
"""
import base64
import json
from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse

import httpx
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app import worker
from app.core.channel_secrets import decrypt_channel_secret, decrypt_stored_secrets
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import AlertChannel, AuditLog, NotificationDelivery
from app.worker import (
    CheckEvents,
    _send_channel_message,
    deliver_alert_notification,
    dispatch_alerts,
    retry_due_notifications,
)

CHANNELS = "/api/v1/alert-channels"
ACCOUNT_SID = "AC0123456789abcdef0123456789abcdefSECRET"
ACCOUNT_SID_2 = "ACfedcba9876543210fedcba98765432ROTATED"
AUTH_TOKEN = "twilio-auth-token-0123456789SECRET"
AUTH_TOKEN_2 = "twilio-auth-token-ROTATED-0123456789"
FROM_NUMBER = "+15551234567"
RECIPIENTS = ["+15559876543", "+442071234567"]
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
RESOLVED_PAYLOAD = {
    "event": "incident.resolved",
    "incident": {
        "id": 7,
        "title": "API is down",
        "severity": "critical",
        "status": "resolved",
        "monitor": {"id": 3, "name": "API Prod"},
    },
}
EXPECTED_TEXT = (
    "[PulseGrid] Incident OPENED: API is down "
    "(severity: critical, monitor: API Prod)"
)
EXPECTED_DEFAULT_BODY = f"API Prod is critical: {EXPECTED_TEXT}"
SECRETS = (ACCOUNT_SID, ACCOUNT_SID_2, AUTH_TOKEN, AUTH_TOKEN_2)


def _config(**overrides):
    config = {
        "account_sid": ACCOUNT_SID,
        "auth_token": AUTH_TOKEN,
        "from_number": FROM_NUMBER,
        "recipients": list(RECIPIENTS),
        "consent_confirmed": True,
    }
    config.update(overrides)
    return config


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


async def _make_member_client(auth_client, email: str) -> AsyncClient:
    resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": "member"}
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


async def _create_channel(auth_client, config: dict) -> dict:
    resp = await auth_client.post(CHANNELS, json={"type": "sms", "config": config})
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
    """Replace httpx.AsyncClient.post with a recording fake (url/data/auth)."""

    async def fake_post(self, url, json=None, data=None, auth=None, **kwargs):
        calls.append(
            {
                "url": str(url),
                "json": json,
                "data": data,
                "auth": auth,
                "headers": kwargs.get("headers") or {},
            }
        )
        return httpx.Response(statuses.pop(0))

    return fake_post


def _httpx_capture_delegating(calls: list, statuses: list):
    """Capture Twilio sends but delegate testserver (ASGI) calls to the real post."""

    original_post = httpx.AsyncClient.post

    async def fake_post(self, url, json=None, data=None, auth=None, **kwargs):
        if not str(url).startswith("https://"):
            return await original_post(self, url, json=json, data=data, auth=auth, **kwargs)
        calls.append(
            {
                "url": str(url),
                "json": json,
                "data": data,
                "auth": auth,
                "headers": kwargs.get("headers") or {},
            }
        )
        return httpx.Response(statuses.pop(0))

    return fake_post


def _basic_auth_header(auth) -> str:
    # httpx.BasicAuth stores only the computed header; a plain tuple also works.
    if isinstance(auth, httpx.BasicAuth):
        return auth._auth_header
    username, password = auth
    return "Basic " + base64.b64encode(f"{username}:{password}".encode()).decode()


async def _deliver(channel_id: int, event_type="incident.opened", payload=None):
    async with AsyncSessionLocal() as db:
        row = await db.get(AlertChannel, channel_id)
        return await deliver_alert_notification(
            db,
            row,
            event_type,
            payload
            or worker.build_slack_payload(event_type, INCIDENT_PAYLOAD),
            incident_id=7,
        )


def _assert_no_secret_or_number_in_ledger(rows: list[NotificationDelivery]) -> None:
    for row in rows:
        for secret in SECRETS:
            assert secret not in row.payload_json, row.payload_json
            assert secret not in (row.error_message or "")
        for number in RECIPIENTS + [FROM_NUMBER]:
            assert number not in row.payload_json, row.payload_json


# --- Create & validation -----------------------------------------------------------


async def test_create_sms_channel(auth_client):
    channel = await _create_channel(
        auth_client, _config(body_template="{monitor_name} is {severity}: {text}")
    )
    # Public fields echo back; the credentials never appear, even on create.
    assert channel["type"] == "sms"
    assert channel["config"] == {
        "from_number": FROM_NUMBER,
        "recipients": RECIPIENTS,
        "body_template": "{monitor_name} is {severity}: {text}",
        "consent_confirmed": True,
    }
    assert ACCOUNT_SID not in json.dumps(channel)
    assert AUTH_TOKEN not in json.dumps(channel)


async def test_create_sms_channel_deduplicates_recipients(auth_client):
    channel = await _create_channel(
        auth_client,
        _config(recipients=[RECIPIENTS[0], RECIPIENTS[1], RECIPIENTS[0]]),
    )
    assert channel["config"]["recipients"] == RECIPIENTS


async def test_create_sms_channel_validation_422(auth_client):
    bad_configs = [
        {},  # everything missing
        _config(account_sid="short"),
        _config(account_sid="has space in it"),
        _config(auth_token="short"),
        _config(auth_token="has space in it"),
        _config(from_number="15551234567"),  # no leading +
        _config(from_number="+05551234567"),  # leading 0
        _config(from_number="+1-555-123-4567"),  # dashes
        _config(from_number=15551234567),  # not a string
        _config(recipients=[]),
        _config(recipients=["555-123-4567"]),
        _config(recipients=["+05551234567"]),
        _config(recipients=["+15551234567"] * 21),  # over the 20 cap
        _config(recipients="+15551234567"),  # not a list
        _config(recipients=["+15551234567", 15551234567]),  # non-string entry
        _config(consent_confirmed=False),
        _config(consent_confirmed="yes"),
        {k: v for k, v in _config().items() if k != "consent_confirmed"},
        _config(body_template="{unknown}"),
        _config(body_template=""),
        _config(body_template="x" * 501),
        _config(body_template="unbalanced {"),
        _config(body_template="unbalanced }"),
    ]
    for config in bad_configs:
        resp = await auth_client.post(
            CHANNELS, json={"type": "sms", "config": config}
        )
        assert resp.status_code == 422, (config, resp.text)


# --- Encryption at rest & read-side isolation ---------------------------------------


async def test_sms_secrets_encrypted_at_rest(auth_client):
    channel = await _create_channel(auth_client, _config())
    row = await _channel_row(channel["id"])
    assert row.config_json == json.dumps(
        {
            "from_number": FROM_NUMBER,
            "recipients": RECIPIENTS,
            "consent_confirmed": True,
        }
    )
    assert ACCOUNT_SID not in row.config_json
    assert AUTH_TOKEN not in row.config_json
    assert row.secrets_json is not None
    assert ACCOUNT_SID not in row.secrets_json
    assert AUTH_TOKEN not in row.secrets_json
    stored = json.loads(row.secrets_json)
    assert list(stored) == ["account_sid", "auth_token"]
    assert decrypt_channel_secret(stored["account_sid"]) == ACCOUNT_SID
    assert decrypt_channel_secret(stored["auth_token"]) == AUTH_TOKEN
    assert decrypt_stored_secrets("sms", row.secrets_json) == {
        "account_sid": ACCOUNT_SID,
        "auth_token": AUTH_TOKEN,
    }


async def test_no_secret_leakage_on_reads(auth_client):
    channel = await _create_channel(auth_client, _config())

    owner_list = await auth_client.get(CHANNELS)
    assert owner_list.status_code == 200
    for secret in (ACCOUNT_SID, AUTH_TOKEN):
        assert secret not in owner_list.text

    member = await _make_member_client(auth_client, "sms-read-member@test.io")
    try:
        member_list = await member.get(CHANNELS)
        assert member_list.status_code == 200
        for secret in (ACCOUNT_SID, AUTH_TOKEN):
            assert secret not in member_list.text
        by_id = {c["id"]: c["config"] for c in member_list.json()}
        assert by_id[channel["id"]] == {
            "from_number": FROM_NUMBER,
            "recipients": RECIPIENTS,
            "consent_confirmed": True,
        }
        # Members cannot write SMS channels at all.
        assert (await member.post(f"{CHANNELS}/{channel['id']}/test")).status_code == 403
    finally:
        await member.aclose()


# --- PATCH preserve-if-absent ---------------------------------------------------------


async def test_patch_preserves_secrets_when_absent_and_rotates_when_present(
    auth_client,
):
    channel = await _create_channel(auth_client, _config())
    before = (await _channel_row(channel["id"])).secrets_json

    patched = await auth_client.patch(
        f"{CHANNELS}/{channel['id']}",
        json={"config": {"from_number": FROM_NUMBER, "recipients": [RECIPIENTS[0]], "consent_confirmed": True}},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["config"]["recipients"] == [RECIPIENTS[0]]
    row = await _channel_row(channel["id"])
    # Fernet encryption is non-deterministic, so the ciphertext may differ;
    # what matters is the decrypted secrets are unchanged.
    assert decrypt_stored_secrets("sms", row.secrets_json) == {
        "account_sid": ACCOUNT_SID,
        "auth_token": AUTH_TOKEN,
    }
    assert row.secrets_json != "" and before != ""

    rotated = await auth_client.patch(
        f"{CHANNELS}/{channel['id']}",
        json={
            "config": _config(
                account_sid=ACCOUNT_SID_2, auth_token=AUTH_TOKEN_2
            )
        },
    )
    assert rotated.status_code == 200, rotated.text
    row = await _channel_row(channel["id"])
    assert row.secrets_json != before
    assert decrypt_stored_secrets("sms", row.secrets_json) == {
        "account_sid": ACCOUNT_SID_2,
        "auth_token": AUTH_TOKEN_2,
    }

    # A masked round-trip is refused, and the stored secrets survive.
    masked = await auth_client.patch(
        f"{CHANNELS}/{channel['id']}",
        json={"config": _config(auth_token="********")},
    )
    assert masked.status_code == 422, masked.text
    assert decrypt_stored_secrets(
        "sms", (await _channel_row(channel["id"])).secrets_json
    ) == {"account_sid": ACCOUNT_SID_2, "auth_token": AUTH_TOKEN_2}

    # PATCH validation still applies: non-E.164 recipient and a
    # body_template with an unknown placeholder are 422.
    bad = await auth_client.patch(
        f"{CHANNELS}/{channel['id']}",
        json={"config": _config(recipients=["555-123-4567"])},
    )
    assert bad.status_code == 422, bad.text
    bad_template = await auth_client.patch(
        f"{CHANNELS}/{channel['id']}",
        json={"config": _config(body_template="{nope}")},
    )
    assert bad_template.status_code == 422, bad_template.text


# --- Dispatch payloads (monkeypatched httpx) ----------------------------------------


async def test_sms_trigger_fans_out_one_post_per_recipient(auth_client, monkeypatch):
    channel = await _create_channel(auth_client, _config())
    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [201, 201]))
    first = await _deliver(channel["id"])
    assert first is not None
    assert first.status == "delivered"
    assert first.channel_type == "sms"
    assert first.response_status == 201

    assert len(calls) == 2
    for call, recipient in zip(calls, RECIPIENTS, strict=True):
        parsed = urlparse(call["url"])
        assert parsed.scheme == "https"
        assert parsed.hostname == "api.twilio.com"
        assert (
            parsed.path
            == f"/2010-04-01/Accounts/{ACCOUNT_SID}/Messages.json"
        )
        assert call["json"] is None  # form-encoded, not JSON
        assert call["data"] == {
            "From": FROM_NUMBER,
            "To": recipient,
            "Body": EXPECTED_DEFAULT_BODY,
        }
        assert _basic_auth_header(call["auth"]) == (
            "Basic "
            + base64.b64encode(f"{ACCOUNT_SID}:{AUTH_TOKEN}".encode()).decode()
        )

    rows = await _rows(channel["id"])
    assert [r.status for r in rows] == ["delivered", "delivered"]
    assert [json.loads(r.payload_json) for r in rows] == [
        {"text": EXPECTED_TEXT, "recipient_index": 0},
        {"text": EXPECTED_TEXT, "recipient_index": 1},
    ]
    _assert_no_secret_or_number_in_ledger(rows)


async def test_sms_custom_body_template(auth_client, monkeypatch):
    channel = await _create_channel(
        auth_client,
        _config(
            recipients=[RECIPIENTS[0]],
            body_template="[{severity}] {monitor_name}: {text}",
        ),
    )
    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [201]))
    await _deliver(channel["id"])
    assert calls[0]["data"]["Body"] == (
        f"[critical] API Prod: {EXPECTED_TEXT}"
    )


async def test_sms_resolve_renders_resolved_text(auth_client, monkeypatch):
    channel = await _create_channel(
        auth_client, _config(recipients=[RECIPIENTS[0]])
    )
    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [201]))
    delivery = await _deliver(
        channel["id"],
        event_type="incident.resolved",
        payload=worker.build_slack_payload("incident.resolved", RESOLVED_PAYLOAD),
    )
    assert delivery.status == "delivered"
    resolved_text = (
        "[PulseGrid] Incident RESOLVED: API is down "
        "(severity: critical, monitor: API Prod)"
    )
    assert calls[0]["data"]["Body"] == f"API Prod is critical: {resolved_text}"


async def test_sms_body_truncated_at_1600_chars(auth_client, monkeypatch):
    channel = await _create_channel(
        auth_client,
        _config(recipients=[RECIPIENTS[0]], body_template="{text}"),
    )
    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [201]))
    await _deliver(
        channel["id"],
        payload={"text": "x" * 2000},
    )
    body = calls[0]["data"]["Body"]
    assert len(body) == 1600
    assert body.endswith("…")
    assert body[:1599] == "x" * 1599


async def test_dispatch_alerts_fans_out_to_sms_channel(auth_client, monkeypatch):
    channel = await _create_channel(auth_client, _config())
    row = await _channel_row(channel["id"])
    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [201, 201]))
    async with AsyncSessionLocal() as db:
        await dispatch_alerts(
            db,
            row.org_id,
            CheckEvents(webhook_events=[("incident.opened", INCIDENT_PAYLOAD)]),
        )
    assert len(calls) == 2
    assert {c["data"]["To"] for c in calls} == set(RECIPIENTS)
    rows = await _rows(channel["id"])
    assert [r.status for r in rows] == ["delivered", "delivered"]
    _assert_no_secret_or_number_in_ledger(rows)


# --- Retry / terminal handling ------------------------------------------------------------


async def test_sms_500_retry_resends_only_stored_recipient(auth_client, monkeypatch):
    channel = await _create_channel(auth_client, _config())
    calls: list = []
    monkeypatch.setattr(
        httpx.AsyncClient, "post", _httpx_capture(calls, [201, 500, 201])
    )
    first = await _deliver(channel["id"])
    assert first.status == "delivered"  # first recipient
    rows = await _rows(channel["id"])
    assert [r.status for r in rows] == ["delivered", "retry_scheduled"]
    assert rows[1].response_status == 500
    assert rows[1].next_attempt_at is not None
    assert json.loads(rows[1].payload_json) == {
        "text": EXPECTED_TEXT,
        "recipient_index": 1,
    }
    _assert_no_secret_or_number_in_ledger(rows)

    await _make_due()
    async with AsyncSessionLocal() as db:
        assert await retry_due_notifications(db, now=NOW) == 1
    rows = await _rows(channel["id"])
    assert [r.status for r in rows] == [
        "delivered",
        "retry_scheduled",
        "delivered",
    ]
    assert rows[2].group_id == rows[1].group_id
    assert len(calls) == 3
    assert calls[2]["data"]["To"] == RECIPIENTS[1]  # only the failed recipient
    assert calls[2]["data"]["Body"] == calls[1]["data"]["Body"]
    _assert_no_secret_or_number_in_ledger(rows)


async def test_sms_400_is_terminal_failed(auth_client, monkeypatch):
    channel = await _create_channel(
        auth_client, _config(recipients=[RECIPIENTS[0]])
    )
    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [400]))
    delivery = await _deliver(channel["id"])
    assert delivery.status == "failed"
    assert delivery.response_status == 400
    assert delivery.next_attempt_at is None
    _assert_no_secret_or_number_in_ledger([delivery])


async def test_sms_removed_recipient_retry_dead_letters(auth_client, monkeypatch):
    channel = await _create_channel(auth_client, _config())
    calls: list = []
    monkeypatch.setattr(
        httpx.AsyncClient, "post", _httpx_capture(calls, [201, 500])
    )
    await _deliver(channel["id"])
    # Shrink the recipient list so the stored index 1 no longer exists.
    patched = await auth_client.patch(
        f"{CHANNELS}/{channel['id']}",
        json={"config": _config(recipients=[RECIPIENTS[0]])},
    )
    assert patched.status_code == 200, patched.text
    await _make_due()
    async with AsyncSessionLocal() as db:
        assert await retry_due_notifications(db, now=NOW) == 1
    assert len(calls) == 2  # no re-send to the removed recipient
    rows = await _rows(channel["id"])
    assert rows[-1].status == "dead"
    assert rows[-1].error_message == "channel configuration invalid"


# --- Test endpoint -----------------------------------------------------------------------


async def test_alert_channel_test_endpoint_sends_one_sms_per_recipient(
    auth_client, monkeypatch
):
    channel = await _create_channel(auth_client, _config())
    calls: list = []
    monkeypatch.setattr(
        httpx.AsyncClient,
        "post",
        _httpx_capture_delegating(calls, [201, 201]),
    )
    resp = await auth_client.post(f"{CHANNELS}/{channel['id']}/test")
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"delivered": True, "status_code": 201, "error": None}
    assert len(calls) == 2
    assert {c["data"]["To"] for c in calls} == set(RECIPIENTS)
    assert "PulseGrid test alert" in calls[0]["data"]["Body"]

    rows = await _rows(channel["id"])
    assert [r.event_type for r in rows] == ["alert_channel.test"] * 2
    assert all(r.next_attempt_at is None for r in rows)
    _assert_no_secret_or_number_in_ledger(rows)

    async with AsyncSessionLocal() as db:
        audit_rows = (
            await db.scalars(
                select(AuditLog).where(AuditLog.action == "alert_channel.test")
            )
        ).all()
    assert len(audit_rows) == 1
    metadata = json.loads(audit_rows[0].metadata_json or "{}")
    assert metadata == {"type": "sms"}
    assert AUTH_TOKEN not in (audit_rows[0].metadata_json or "")


async def test_alert_channel_test_foreign_org_404_and_member_403(auth_client):
    channel = await _create_channel(auth_client, _config())
    member = await _make_member_client(auth_client, "sms-test-member@test.io")
    try:
        assert (await member.post(f"{CHANNELS}/{channel['id']}/test")).status_code == 403
    finally:
        await member.aclose()

    other = await _register_extra_client("sms-test-other@test.io", "SMS Other")
    try:
        assert (await other.post(f"{CHANNELS}/{channel['id']}/test")).status_code == 404
    finally:
        await other.aclose()


async def test_alert_channel_test_rejects_legacy_types(auth_client):
    slack = await auth_client.post(
        CHANNELS,
        json={
            "type": "slack",
            "config": {
                "webhook_url": "https://hooks.slack.com/services/T00000000/B00000000/secret"
            },
        },
    )
    assert slack.status_code == 201, slack.text
    assert (
        await auth_client.post(f"{CHANNELS}/{slack.json()['id']}/test")
    ).status_code == 422


# --- Escalation ----------------------------------------------------------------------------


async def test_escalation_sends_template_rendered_body(auth_client, monkeypatch):
    channel = await _create_channel(auth_client, _config())
    row = await _channel_row(channel["id"])
    body_text = (
        '[PulseGrid] Escalation step 1/2 (On-call): incident "API is down" '
        'is still open and unacknowledged (monitor: API Prod, severity: '
        "critical)."
    )
    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [201, 201]))
    async with AsyncSessionLocal() as db:
        await _send_channel_message(
            db, row, "Escalation", body_text, incident_id=7
        )
    assert len(calls) == 2
    for call in calls:
        assert call["data"]["Body"] == f"API Prod is critical: {body_text}"
    rows = await _rows(channel["id"])
    assert [r.event_type for r in rows] == ["incident.escalated"] * 2
    _assert_no_secret_or_number_in_ledger(rows)
