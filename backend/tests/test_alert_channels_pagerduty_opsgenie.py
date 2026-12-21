"""Native PagerDuty (Events API v2) and Opsgenie (API v2) alert channels.

Covers create/update config validation (422 on missing or malformed
credentials and enums), Fernet encryption at rest in ``secrets_json``
(never ``config_json``, never any read response, never the delivery
ledger), PATCH preserve-if-absent semantics, the worker dispatch
payloads each vendor receives (monkeypatched httpx — URL, headers,
body, stable dedup key / alias), retry stability (a retry re-sends the
same key and never pages a duplicate), the ``POST /alert-channels/{id}/
test`` endpoint (RBAC, foreign-org isolation, unique key per call,
``alert_channel.test`` audit row), and escalation-step delivery.
"""
import json
from datetime import UTC, datetime, timedelta
from urllib.parse import unquote, urlparse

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
PD_KEY = "pd-routing-key-0123456789abcdefSECRET"
PD_KEY_2 = "pd-routing-key-ROTATED-0123456789abcdef"
OG_KEY = "og-api-key-0123456789abcdefSECRET"
OG_KEY_2 = "og-api-key-ROTATED-0123456789abcdef"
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
SECRETS = (PD_KEY, PD_KEY_2, OG_KEY, OG_KEY_2)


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
    """Replace httpx.AsyncClient.post with a recording fake (url/json/headers)."""

    async def fake_post(self, url, json=None, **kwargs):
        calls.append(
            {"url": str(url), "json": json, "headers": kwargs.get("headers") or {}}
        )
        return httpx.Response(statuses.pop(0))

    return fake_post


def _httpx_capture_delegating(calls: list, statuses: list):
    """Capture vendor sends but delegate testserver (ASGI) calls to the real post.

    Needed for the HTTP ``/test`` endpoint: the fixture client itself uses
    ``AsyncClient.post``, so a bare replacement would swallow the request
    being exercised.
    """
    original_post = httpx.AsyncClient.post

    async def fake_post(self, url, json=None, **kwargs):
        # ASGI calls keep their relative path here; only absolute https
        # vendor URLs are captured.
        if not str(url).startswith("https://"):
            return await original_post(self, url, json=json, **kwargs)
        calls.append(
            {"url": str(url), "json": json, "headers": kwargs.get("headers") or {}}
        )
        return httpx.Response(statuses.pop(0))

    return fake_post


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


def _assert_no_secret_in_ledger(rows: list[NotificationDelivery]) -> None:
    for row in rows:
        for secret in SECRETS:
            assert secret not in row.payload_json, row.payload_json
            assert secret not in (row.error_message or "")


def _dedup_key(row: AlertChannel, incident_id: int = 7) -> str:
    return f"pulsegrid:{row.org_id}:{incident_id}"


# --- Create & validation -----------------------------------------------------------


async def test_create_pagerduty_opsgenie_channels(auth_client):
    pd = await _create_channel(
        auth_client,
        "pagerduty",
        {"routing_key": PD_KEY, "source": "PulseGrid", "service_id": "SVC123"},
    )
    # Public fields echo back; the routing key never appears, even on create.
    assert pd["type"] == "pagerduty"
    assert pd["config"] == {"source": "PulseGrid", "service_id": "SVC123"}
    assert PD_KEY not in json.dumps(pd)

    og = await _create_channel(
        auth_client,
        "opsgenie",
        {"api_key": OG_KEY, "region": "eu", "priority": "P2", "team_id": "TEAM1"},
    )
    assert og["type"] == "opsgenie"
    assert og["config"] == {"region": "eu", "priority": "P2", "team_id": "TEAM1"}
    assert OG_KEY not in json.dumps(og)

    minimal_pd = await _create_channel(
        auth_client, "pagerduty", {"routing_key": PD_KEY}
    )
    assert minimal_pd["config"] == {}
    minimal_og = await _create_channel(
        auth_client, "opsgenie", {"api_key": OG_KEY}
    )
    assert minimal_og["config"] == {}

    listed = await auth_client.get(CHANNELS)
    assert listed.status_code == 200
    assert {c["type"] for c in listed.json()} == {"pagerduty", "opsgenie"}


async def test_create_native_channel_validation_422(auth_client):
    bad_payloads = [
        # pagerduty: routing_key required, >= 8 chars, no whitespace
        {"type": "pagerduty", "config": {}},
        {"type": "pagerduty", "config": {"routing_key": "short"}},
        {"type": "pagerduty", "config": {"routing_key": "has space in it"}},
        {"type": "pagerduty", "config": {"routing_key": " " * 10}},
        {"type": "pagerduty", "config": {"routing_key": PD_KEY, "source": ""}},
        {"type": "pagerduty", "config": {"routing_key": PD_KEY, "source": "x" * 101}},
        {
            "type": "pagerduty",
            "config": {"routing_key": PD_KEY, "service_id": "x" * 129},
        },
        # opsgenie: api_key required, region us/eu only, priority P1-P5 only
        {"type": "opsgenie", "config": {}},
        {"type": "opsgenie", "config": {"api_key": "short"}},
        {"type": "opsgenie", "config": {"api_key": OG_KEY, "region": "apac"}},
        {"type": "opsgenie", "config": {"api_key": OG_KEY, "priority": "P9"}},
        {"type": "opsgenie", "config": {"api_key": OG_KEY, "team_id": ""}},
    ]
    for payload in bad_payloads:
        resp = await auth_client.post(CHANNELS, json=payload)
        assert resp.status_code == 422, (payload, resp.text)


# --- Encryption at rest & read-side isolation ---------------------------------------


async def test_secrets_encrypted_at_rest(auth_client):
    pd = await _create_channel(
        auth_client,
        "pagerduty",
        {"routing_key": PD_KEY, "source": "PulseGrid"},
    )
    row = await _channel_row(pd["id"])
    assert row.config_json == json.dumps({"source": "PulseGrid"})
    assert PD_KEY not in row.config_json
    assert row.secrets_json is not None
    assert PD_KEY not in row.secrets_json
    stored = json.loads(row.secrets_json)
    assert list(stored) == ["routing_key"]
    assert decrypt_channel_secret(stored["routing_key"]) == PD_KEY
    assert decrypt_stored_secrets("pagerduty", row.secrets_json) == {
        "routing_key": PD_KEY
    }

    og = await _create_channel(
        auth_client, "opsgenie", {"api_key": OG_KEY, "region": "us"}
    )
    row = await _channel_row(og["id"])
    assert row.config_json == json.dumps({"region": "us"})
    assert OG_KEY not in row.secrets_json
    assert decrypt_stored_secrets("opsgenie", row.secrets_json) == {"api_key": OG_KEY}


async def test_no_secret_leakage_on_reads(auth_client):
    pd = await _create_channel(
        auth_client, "pagerduty", {"routing_key": PD_KEY, "source": "PulseGrid"}
    )
    og = await _create_channel(
        auth_client, "opsgenie", {"api_key": OG_KEY, "region": "eu"}
    )

    owner_list = await auth_client.get(CHANNELS)
    assert owner_list.status_code == 200
    for secret in (PD_KEY, OG_KEY):
        assert secret not in owner_list.text

    member = await _make_member_client(auth_client, "native-read-member@test.io")
    try:
        member_list = await member.get(CHANNELS)
        assert member_list.status_code == 200
        for secret in (PD_KEY, OG_KEY):
            assert secret not in member_list.text
        by_id = {
            c["id"]: c["config"] for c in member_list.json()
        }
        assert by_id[pd["id"]] == {"source": "PulseGrid"}
        assert by_id[og["id"]] == {"region": "eu"}
        # Members cannot write native channels at all.
        assert (
            await member.post(
                f"{CHANNELS}/{pd['id']}/test"
            )
        ).status_code == 403
    finally:
        await member.aclose()

    # Read-scoped API key: same public-only view, no secret bytes.
    created = await auth_client.post(
        "/api/v1/api-keys", json={"name": "reader", "scopes": ["read"]}
    )
    assert created.status_code == 201, created.text
    keyed = AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    )
    keyed.headers["X-API-Key"] = created.json()["key"]
    try:
        keyed_list = await keyed.get(CHANNELS)
        assert keyed_list.status_code == 200, keyed_list.text
        for secret in (PD_KEY, OG_KEY):
            assert secret not in keyed_list.text
    finally:
        await keyed.aclose()


# --- PATCH preserve-if-absent ---------------------------------------------------------


async def test_patch_preserves_secret_when_absent_and_rotates_when_present(
    auth_client,
):
    pd = await _create_channel(
        auth_client,
        "pagerduty",
        {"routing_key": PD_KEY, "source": "old-source"},
    )
    before = (await _channel_row(pd["id"])).secrets_json

    patched = await auth_client.patch(
        f"{CHANNELS}/{pd['id']}", json={"config": {"source": "new-source"}}
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["config"] == {"source": "new-source"}
    row = await _channel_row(pd["id"])
    assert row.secrets_json == before  # ciphertext untouched
    assert decrypt_stored_secrets("pagerduty", row.secrets_json) == {
        "routing_key": PD_KEY
    }

    rotated = await auth_client.patch(
        f"{CHANNELS}/{pd['id']}",
        json={"config": {"source": "new-source", "routing_key": PD_KEY_2}},
    )
    assert rotated.status_code == 200, rotated.text
    row = await _channel_row(pd["id"])
    assert row.secrets_json != before
    assert decrypt_stored_secrets("pagerduty", row.secrets_json) == {
        "routing_key": PD_KEY_2
    }

    # A masked round-trip is refused, and the stored secret survives.
    masked = await auth_client.patch(
        f"{CHANNELS}/{pd['id']}",
        json={"config": {"routing_key": "********"}},
    )
    assert masked.status_code == 422, masked.text
    assert decrypt_stored_secrets(
        "pagerduty", (await _channel_row(pd["id"])).secrets_json
    ) == {"routing_key": PD_KEY_2}


async def test_patch_opsgenie_preserves_api_key(auth_client):
    og = await _create_channel(
        auth_client, "opsgenie", {"api_key": OG_KEY, "region": "us"}
    )
    before = (await _channel_row(og["id"])).secrets_json
    patched = await auth_client.patch(
        f"{CHANNELS}/{og['id']}", json={"config": {"region": "eu", "priority": "P1"}}
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["config"] == {"region": "eu", "priority": "P1"}
    row = await _channel_row(og["id"])
    assert row.secrets_json == before
    assert decrypt_stored_secrets("opsgenie", row.secrets_json) == {"api_key": OG_KEY}


# --- Dispatch payloads (monkeypatched httpx) ----------------------------------------


async def test_pagerduty_trigger_payload_and_ledger(auth_client, monkeypatch):
    channel = await _create_channel(
        auth_client,
        "pagerduty",
        {"routing_key": PD_KEY, "source": "PulseGrid", "service_id": "SVC123"},
    )
    row = await _channel_row(channel["id"])
    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [202]))
    delivery = await _deliver(channel["id"])
    assert delivery is not None
    assert delivery.status == "delivered"
    assert delivery.channel_type == "pagerduty"
    assert delivery.response_status == 202

    assert len(calls) == 1
    parsed = urlparse(calls[0]["url"])
    assert parsed.scheme == "https"
    assert parsed.hostname == "events.pagerduty.com"
    assert parsed.path == "/v2/enqueue"
    body = calls[0]["json"]
    assert body["routing_key"] == PD_KEY
    assert body["event_action"] == "trigger"
    assert body["dedup_key"] == _dedup_key(row)
    assert body["payload"]["summary"] == EXPECTED_TEXT
    assert body["payload"]["severity"] == "critical"
    assert body["payload"]["source"] == "PulseGrid"
    assert body["payload"]["details"] == {"text": EXPECTED_TEXT}
    assert body["service"] == {"id": "SVC123"}

    rows = await _rows(channel["id"])
    assert json.loads(rows[0].payload_json) == {
        "text": EXPECTED_TEXT,
        "dedup_key": _dedup_key(row),
    }
    _assert_no_secret_in_ledger(rows)


async def test_pagerduty_defaults_without_source_or_service(auth_client, monkeypatch):
    channel = await _create_channel(
        auth_client, "pagerduty", {"routing_key": PD_KEY}
    )
    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [202]))
    delivery = await _deliver(channel["id"])
    assert delivery.status == "delivered"
    body = calls[0]["json"]
    assert body["payload"]["source"] == "PulseGrid"
    assert "service" not in body


async def test_pagerduty_resolve_reuses_dedup_key(auth_client, monkeypatch):
    channel = await _create_channel(
        auth_client, "pagerduty", {"routing_key": PD_KEY}
    )
    row = await _channel_row(channel["id"])
    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [202]))
    delivery = await _deliver(
        channel["id"],
        event_type="incident.resolved",
        payload=worker.build_slack_payload("incident.resolved", RESOLVED_PAYLOAD),
    )
    assert delivery.status == "delivered"
    body = calls[0]["json"]
    assert body["event_action"] == "resolve"
    assert body["dedup_key"] == _dedup_key(row)
    assert body["payload"]["summary"].startswith("[PulseGrid] Incident RESOLVED:")


async def test_opsgenie_create_us_defaults(auth_client, monkeypatch):
    channel = await _create_channel(
        auth_client, "opsgenie", {"api_key": OG_KEY}
    )
    row = await _channel_row(channel["id"])
    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [202]))
    delivery = await _deliver(channel["id"])
    assert delivery.status == "delivered"

    assert len(calls) == 1
    parsed = urlparse(calls[0]["url"])
    assert parsed.scheme == "https"
    assert parsed.hostname == "api.opsgenie.com"
    assert parsed.path == "/v2/alerts"
    assert calls[0]["headers"].get("ApiKey") == OG_KEY
    body = calls[0]["json"]
    assert body["message"] == EXPECTED_TEXT[:130]
    assert body["alias"] == _dedup_key(row)
    assert body["priority"] == "P1"  # critical -> P1
    assert "responders" not in body

    rows = await _rows(channel["id"])
    assert json.loads(rows[0].payload_json) == {
        "text": EXPECTED_TEXT,
        "dedup_key": _dedup_key(row),
    }
    _assert_no_secret_in_ledger(rows)


async def test_opsgenie_create_eu_with_team_and_configured_priority(
    auth_client, monkeypatch
):
    channel = await _create_channel(
        auth_client,
        "opsgenie",
        {"api_key": OG_KEY, "region": "eu", "priority": "P2", "team_id": "TEAM1"},
    )
    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [202]))
    delivery = await _deliver(channel["id"])
    assert delivery.status == "delivered"
    parsed = urlparse(calls[0]["url"])
    assert parsed.hostname == "api.eu.opsgenie.com"
    assert parsed.path == "/v2/alerts"
    body = calls[0]["json"]
    assert body["priority"] == "P2"  # configured priority wins over severity map
    assert body["responders"] == [{"type": "team", "id": "TEAM1"}]


async def test_opsgenie_close_by_alias(auth_client, monkeypatch):
    channel = await _create_channel(
        auth_client, "opsgenie", {"api_key": OG_KEY}
    )
    row = await _channel_row(channel["id"])
    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [202]))
    delivery = await _deliver(
        channel["id"],
        event_type="incident.resolved",
        payload=worker.build_slack_payload("incident.resolved", RESOLVED_PAYLOAD),
    )
    assert delivery.status == "delivered"
    parsed = urlparse(calls[0]["url"])
    # The alias is URL-quoted into the path (colons -> %3A).
    assert unquote(parsed.path) == f"/v2/alerts/{_dedup_key(row)}/close"
    assert parsed.query == "identifierType=alias"
    assert calls[0]["headers"].get("ApiKey") == OG_KEY
    assert calls[0]["json"] == {}


async def test_dispatch_alerts_fans_out_to_native_channels(auth_client, monkeypatch):
    channel = await _create_channel(
        auth_client, "pagerduty", {"routing_key": PD_KEY}
    )
    row = await _channel_row(channel["id"])
    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [202]))
    async with AsyncSessionLocal() as db:
        await dispatch_alerts(
            db,
            row.org_id,
            CheckEvents(webhook_events=[("incident.opened", INCIDENT_PAYLOAD)]),
        )
    assert len(calls) == 1
    assert calls[0]["json"]["event_action"] == "trigger"
    assert calls[0]["json"]["dedup_key"] == _dedup_key(row)
    rows = await _rows(channel["id"])
    assert [r.status for r in rows] == ["delivered"]
    _assert_no_secret_in_ledger(rows)


# --- Retry / dedup stability ------------------------------------------------------------


async def test_pagerduty_500_retry_resends_same_dedup_key(auth_client, monkeypatch):
    channel = await _create_channel(
        auth_client, "pagerduty", {"routing_key": PD_KEY}
    )
    row = await _channel_row(channel["id"])
    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [500, 202]))
    first = await _deliver(channel["id"])
    assert first.status == "retry_scheduled"
    assert first.response_status == 500
    assert first.next_attempt_at is not None
    assert json.loads(first.payload_json)["dedup_key"] == _dedup_key(row)
    _assert_no_secret_in_ledger([first])

    await _make_due()
    async with AsyncSessionLocal() as db:
        assert await retry_due_notifications(db, now=NOW) == 1
    rows = await _rows(channel["id"])
    assert [r.status for r in rows] == ["retry_scheduled", "delivered"]
    assert rows[1].group_id == first.group_id
    assert len(calls) == 2
    assert calls[1]["json"]["dedup_key"] == calls[0]["json"]["dedup_key"]
    assert calls[1]["json"]["event_action"] == "trigger"
    _assert_no_secret_in_ledger(rows)


async def test_opsgenie_400_is_terminal_failed(auth_client, monkeypatch):
    channel = await _create_channel(
        auth_client, "opsgenie", {"api_key": OG_KEY}
    )
    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [400]))
    delivery = await _deliver(channel["id"])
    assert delivery.status == "failed"
    assert delivery.response_status == 400
    assert delivery.next_attempt_at is None
    _assert_no_secret_in_ledger([delivery])


# --- Test endpoint -----------------------------------------------------------------------


async def test_alert_channel_test_endpoint_fires_unique_triggers(auth_client, monkeypatch):
    channel = await _create_channel(
        auth_client, "pagerduty", {"routing_key": PD_KEY}
    )
    calls: list = []
    monkeypatch.setattr(
        httpx.AsyncClient,
        "post",
        _httpx_capture_delegating(calls, [202, 202]),
    )
    first = await auth_client.post(f"{CHANNELS}/{channel['id']}/test")
    assert first.status_code == 200, first.text
    assert first.json() == {
        "delivered": True,
        "status_code": 202,
        "error": None,
    }
    second = await auth_client.post(f"{CHANNELS}/{channel['id']}/test")
    assert second.status_code == 200, second.text
    assert second.json()["delivered"] is True

    assert len(calls) == 2
    assert calls[0]["json"]["event_action"] == "trigger"
    assert calls[0]["json"]["dedup_key"] != calls[1]["json"]["dedup_key"]
    assert calls[0]["json"]["payload"]["severity"] == "critical"

    rows = await _rows(channel["id"])
    assert [r.event_type for r in rows] == ["alert_channel.test", "alert_channel.test"]
    assert all(r.next_attempt_at is None for r in rows)
    _assert_no_secret_in_ledger(rows)

    async with AsyncSessionLocal() as db:
        audit_rows = (
            await db.scalars(
                select(AuditLog).where(AuditLog.action == "alert_channel.test")
            )
        ).all()
    assert len(audit_rows) == 2
    for audit_row in audit_rows:
        metadata = json.loads(audit_row.metadata_json or "{}")
        assert metadata == {"type": "pagerduty"}
        assert PD_KEY not in (audit_row.metadata_json or "")


async def test_alert_channel_test_foreign_org_404_and_member_403(auth_client):
    channel = await _create_channel(
        auth_client, "opsgenie", {"api_key": OG_KEY}
    )
    member = await _make_member_client(auth_client, "native-test-member@test.io")
    try:
        assert (
            await member.post(f"{CHANNELS}/{channel['id']}/test")
        ).status_code == 403
    finally:
        await member.aclose()

    other = await _register_extra_client("native-test-other@test.io", "Native Other")
    try:
        assert (
            await other.post(f"{CHANNELS}/{channel['id']}/test")
        ).status_code == 404
    finally:
        await other.aclose()


# --- Escalation ----------------------------------------------------------------------------


async def test_escalation_refires_pagerduty_trigger_with_incident_key(
    auth_client, monkeypatch
):
    channel = await _create_channel(
        auth_client, "pagerduty", {"routing_key": PD_KEY}
    )
    row = await _channel_row(channel["id"])
    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [202]))
    async with AsyncSessionLocal() as db:
        await _send_channel_message(
            db,
            row,
            "Escalation: API is down",
            "Escalating API is down to the next responder.",
            incident_id=7,
        )
    assert len(calls) == 1
    body = calls[0]["json"]
    assert body["event_action"] == "trigger"
    assert body["dedup_key"] == _dedup_key(row)
    assert body["payload"]["summary"] == "Escalating API is down to the next responder."
    # No "severity:" in the escalation text: neutral fallback.
    assert body["payload"]["severity"] == "warning"
    rows = await _rows(channel["id"])
    assert [r.event_type for r in rows] == ["incident.escalated"]
    _assert_no_secret_in_ledger(rows)


async def test_escalation_keeps_real_severity_from_escalation_body(
    auth_client, monkeypatch
):
    # Regression: the escalation sweep builds its body as
    # "... (monitor: {name}, severity: {severity})." — no parenthesis
    # before "severity:". The critical severity must reach the vendor
    # payload, not fall back to warning / P3.
    body_text = (
        '[PulseGrid] Escalation step 1/2 (On-call): incident "API is down" '
        'is still open and unacknowledged (monitor: API Prod, severity: '
        "critical)."
    )
    pd = await _create_channel(
        auth_client, "pagerduty", {"routing_key": PD_KEY}
    )
    pd_row = await _channel_row(pd["id"])
    og = await _create_channel(auth_client, "opsgenie", {"api_key": OG_KEY})
    og_row = await _channel_row(og["id"])

    calls: list = []
    monkeypatch.setattr(
        httpx.AsyncClient, "post", _httpx_capture(calls, [202, 202])
    )
    async with AsyncSessionLocal() as db:
        await _send_channel_message(db, pd_row, "Escalation", body_text, incident_id=7)
        await _send_channel_message(db, og_row, "Escalation", body_text, incident_id=7)

    assert len(calls) == 2
    assert calls[0]["json"]["payload"]["severity"] == "critical"
    assert calls[0]["json"]["dedup_key"] == _dedup_key(pd_row)
    assert calls[1]["json"]["priority"] == "P1"
    assert calls[1]["json"]["alias"] == _dedup_key(og_row)


async def test_alert_channel_test_rejects_legacy_types(auth_client):
    slack = await _create_channel(
        auth_client,
        "slack",
        {"webhook_url": "https://hooks.slack.com/services/T00000000/B00000000/secret"},
    )
    assert (await auth_client.post(f"{CHANNELS}/{slack['id']}/test")).status_code == 422
