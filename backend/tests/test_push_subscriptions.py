"""Web Push (VAPID) alert channel: subscriptions + worker fan-out.

Covers the subscription endpoints (VAPID public-key surface, subscribe
upsert/refresh, cross-user 409, own-only list/delete, host-only reads,
Fernet encryption at rest for ``auth``), webpush channel config
validation (no config allowed), the worker fan-out (one encrypted POST
per org subscription, VAPID headers, ledger rows carrying only
``{"text", "subscription_id"}``, last_used_at stamping), prune on
410/404, retry stability (a retry re-sends only the stored
subscription), decrypt-failure skip, unconfigured-key skip, the
``POST /alert-channels/{id}/test`` endpoint (all subscriptions,
``no push subscriptions`` when empty), dispatch/escalation fan-out,
and cross-tenant isolation. Push POSTs are captured by monkeypatching
``httpx.AsyncClient.post`` — the SSRF pin is a no-op under the
test-suite ``SSRF_ALLOW_PRIVATE_TARGETS`` opt-in.
"""
import json
from datetime import UTC, datetime, timedelta

import httpx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app import worker
from app.core.channel_secrets import decrypt_channel_secret, encrypt_channel_secret
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.webpush import b64url_decode, b64url_encode, public_key_b64url
from app.main import app
from app.models import AlertChannel, AuditLog, NotificationDelivery, PushSubscription
from app.worker import (
    CheckEvents,
    _send_channel_message,
    deliver_alert_notification,
    dispatch_alerts,
    retry_due_notifications,
)

CHANNELS = "/api/v1/alert-channels"
PUSH = "/api/v1/push-subscriptions"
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
AUTH_SECRET_1 = bytes(range(16))
AUTH_SECRET_2 = bytes(range(16, 32))


def _vapid_keypair() -> tuple[str, str]:
    """Fresh VAPID keypair as (private scalar, public point) base64url."""
    key = ec.generate_private_key(ec.SECP256R1())
    private_scalar = key.private_numbers().private_value.to_bytes(32, "big")
    return b64url_encode(private_scalar), public_key_b64url(key)


def _user_keypair() -> str:
    """A browser subscription's p256dh (uncompressed point, base64url)."""
    key = ec.generate_private_key(ec.SECP256R1())
    return b64url_encode(
        key.public_key().public_bytes(
            serialization.Encoding.X962,
            serialization.PublicFormat.UncompressedPoint,
        )
    )


def _configure_vapid(monkeypatch, private: str, public: str) -> None:
    monkeypatch.setattr(settings, "vapid_private_key", private)
    monkeypatch.setattr(settings, "vapid_public_key", public)
    monkeypatch.setattr(settings, "vapid_subject", "mailto:alerts@example.com")


def _subscription_payload(
    endpoint: str, *, auth: bytes = AUTH_SECRET_1, p256dh: str | None = None
) -> dict:
    return {
        "endpoint": endpoint,
        "p256dh": p256dh or _user_keypair(),
        "auth": b64url_encode(auth),
    }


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


async def _create_webpush_channel(auth_client) -> dict:
    resp = await auth_client.post(CHANNELS, json={"type": "webpush", "config": {}})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _subscribe(client, endpoint: str, **kwargs) -> dict:
    resp = await client.post(PUSH, json=_subscription_payload(endpoint, **kwargs))
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _channel_row(channel_id: int) -> AlertChannel:
    async with AsyncSessionLocal() as db:
        return await db.get(AlertChannel, channel_id)


async def _org_id_for(channel_id: int) -> int:
    return (await _channel_row(channel_id)).org_id


async def _rows(channel_id: int) -> list[NotificationDelivery]:
    async with AsyncSessionLocal() as db:
        stmt = (
            select(NotificationDelivery)
            .where(NotificationDelivery.channel_id == channel_id)
            .order_by(NotificationDelivery.id)
        )
        return list((await db.scalars(stmt)).all())


async def _all_subscriptions(org_id: int | None = None) -> list[PushSubscription]:
    async with AsyncSessionLocal() as db:
        stmt = select(PushSubscription).order_by(PushSubscription.id)
        if org_id is not None:
            stmt = stmt.where(PushSubscription.org_id == org_id)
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
    """Replace httpx.AsyncClient.post with a recording fake (url/content)."""

    async def fake_post(self, url, json=None, data=None, content=None, auth=None, **kwargs):
        calls.append(
            {
                "url": str(url),
                "json": json,
                "data": data,
                "content": content,
                "auth": auth,
                "headers": kwargs.get("headers") or {},
            }
        )
        return httpx.Response(statuses.pop(0))

    return fake_post


def _httpx_capture_delegating(calls: list, statuses: list):
    """Capture push-service sends but delegate ASGI (testserver) calls."""

    original_post = httpx.AsyncClient.post

    async def fake_post(self, url, json=None, data=None, content=None, auth=None, **kwargs):
        if not str(url).startswith("https://"):
            return await original_post(
                self, url, json=json, data=data, content=content, auth=auth, **kwargs
            )
        calls.append(
            {
                "url": str(url),
                "json": json,
                "data": data,
                "content": content,
                "auth": auth,
                "headers": kwargs.get("headers") or {},
            }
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


def _assert_no_auth_or_endpoint_in_ledger(rows: list[NotificationDelivery]) -> None:
    for row in rows:
        assert b64url_encode(AUTH_SECRET_1) not in row.payload_json, row.payload_json
        assert b64url_encode(AUTH_SECRET_2) not in row.payload_json, row.payload_json
        assert "push.example.com" not in row.payload_json, row.payload_json
        assert "push.other.example.com" not in row.payload_json, row.payload_json
        assert b64url_encode(AUTH_SECRET_1) not in (row.error_message or "")


# --- VAPID public key ------------------------------------------------------------


async def test_vapid_public_key_returns_configured(auth_client, monkeypatch):
    private, public = _vapid_keypair()
    _configure_vapid(monkeypatch, private, public)
    resp = await auth_client.get(f"{PUSH}/vapid-public-key")
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"public_key": public}


async def test_vapid_public_key_empty_string_in_development(auth_client, monkeypatch):
    monkeypatch.setattr(settings, "environment", "development")
    monkeypatch.setattr(settings, "vapid_public_key", "")
    resp = await auth_client.get(f"{PUSH}/vapid-public-key")
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"public_key": ""}


async def test_vapid_public_key_503_in_production_when_unconfigured(
    auth_client, monkeypatch
):
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "vapid_public_key", "")
    resp = await auth_client.get(f"{PUSH}/vapid-public-key")
    assert resp.status_code == 503, resp.text


# --- Subscription endpoints ------------------------------------------------------


async def test_subscribe_creates_and_lists_host_only(auth_client):
    created = await _subscribe(auth_client, "https://push.example.com/sub/abc123")
    assert set(created) == {"id", "endpoint_host", "created_at", "last_used_at"}
    assert created["endpoint_host"] == "push.example.com"
    assert created["last_used_at"] is not None  # stamped on subscribe
    assert "push.example.com/sub/abc123" not in json.dumps(created)
    assert "p256dh" not in created and "auth" not in created

    listed = await auth_client.get(PUSH)
    assert listed.status_code == 200, listed.text
    assert listed.json() == [created]

    # auth is Fernet-encrypted at rest and decrypts to the submitted secret.
    (row,) = await _all_subscriptions()
    assert row.auth_encrypted != b64url_encode(AUTH_SECRET_1)
    assert (
        decrypt_channel_secret(row.auth_encrypted) == b64url_encode(AUTH_SECRET_1)
    )


async def test_resubscribe_refreshes_same_user(auth_client):
    first = await _subscribe(auth_client, "https://push.example.com/sub/dup")
    second = await auth_client.post(
        PUSH,
        json=_subscription_payload(
            "https://push.example.com/sub/dup", auth=AUTH_SECRET_2
        ),
    )
    assert second.status_code == 200, second.text
    assert second.json()["id"] == first["id"]
    rows = await _all_subscriptions()
    assert len(rows) == 1
    assert decrypt_channel_secret(rows[0].auth_encrypted) == b64url_encode(
        AUTH_SECRET_2
    )


async def test_subscribe_cross_user_conflict_409(auth_client):
    await _subscribe(auth_client, "https://push.example.com/sub/shared")
    member = await _make_member_client(auth_client, "push-conflict@test.io")
    try:
        resp = await member.post(
            PUSH,
            json=_subscription_payload("https://push.example.com/sub/shared"),
        )
        assert resp.status_code == 409, resp.text
    finally:
        await member.aclose()
    assert len(await _all_subscriptions()) == 1


async def test_subscribe_cross_org_conflict_409(auth_client):
    await _subscribe(auth_client, "https://push.example.com/sub/cross-org")
    other = await _register_extra_client("push-other@test.io", "Push Other")
    try:
        resp = await other.post(
            PUSH,
            json=_subscription_payload("https://push.example.com/sub/cross-org"),
        )
        assert resp.status_code == 409, resp.text
    finally:
        await other.aclose()
    assert len(await _all_subscriptions()) == 1


async def test_subscribe_validation_422(auth_client):
    bad = [
        _subscription_payload("http://push.example.com/sub/insecure"),
        _subscription_payload("not-a-url"),
        _subscription_payload("https://push.example.com/sub/short-auth", auth=b"short"),
        _subscription_payload(
            "https://push.example.com/sub/bad-key", p256dh="aGVsbG8"  # b"hello"
        ),
        {"endpoint": "https://push.example.com/sub/missing"},
    ]
    for payload in bad:
        resp = await auth_client.post(PUSH, json=payload)
        assert resp.status_code == 422, (payload, resp.text)
    assert await _all_subscriptions() == []


async def test_list_shows_only_own_subscriptions(auth_client):
    await _subscribe(auth_client, "https://push.example.com/sub/owner")
    member = await _make_member_client(auth_client, "push-list@test.io")
    try:
        await _subscribe(member, "https://push.example.com/sub/member")
        owner_list = (await auth_client.get(PUSH)).json()
        member_list = (await member.get(PUSH)).json()
    finally:
        await member.aclose()
    assert [s["endpoint_host"] for s in owner_list] == ["push.example.com"]
    assert len(owner_list) == 1 and len(member_list) == 1
    assert owner_list[0]["id"] != member_list[0]["id"]


async def test_delete_own_and_foreign_404(auth_client):
    created = await _subscribe(auth_client, "https://push.example.com/sub/del")
    member = await _make_member_client(auth_client, "push-delete@test.io")
    try:
        # A foreign id is 404 (not 403), matching the channel convention.
        assert (await member.delete(f"{PUSH}/{created['id']}")).status_code == 404
        assert (await auth_client.delete(f"{PUSH}/99999")).status_code == 404
    finally:
        await member.aclose()
    assert (await auth_client.delete(f"{PUSH}/{created['id']}")).status_code == 200
    assert (await auth_client.get(PUSH)).json() == []
    # Deleting again is still 404.
    assert (await auth_client.delete(f"{PUSH}/{created['id']}")).status_code == 404


async def test_create_webpush_channel_takes_no_config(auth_client):
    channel = await _create_webpush_channel(auth_client)
    assert channel["type"] == "webpush"
    assert channel["config"] == {}
    resp = await auth_client.post(
        CHANNELS, json={"type": "webpush", "config": {"unexpected": "value"}}
    )
    assert resp.status_code == 422, resp.text
    resp = await auth_client.patch(
        f"{CHANNELS}/{channel['id']}", json={"config": {"unexpected": "value"}}
    )
    assert resp.status_code == 422, resp.text


# --- Worker fan-out ---------------------------------------------------------------


async def test_webpush_fanout_one_post_per_subscription(auth_client, monkeypatch):
    private, public = _vapid_keypair()
    _configure_vapid(monkeypatch, private, public)
    channel = await _create_webpush_channel(auth_client)
    owner_sub = await _subscribe(auth_client, "https://push.example.com/sub/one")
    member = await _make_member_client(auth_client, "push-fanout@test.io")
    try:
        member_sub = await _subscribe(
            member, "https://push.other.example.com/sub/two", auth=AUTH_SECRET_2
        )
    finally:
        await member.aclose()

    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [201, 201]))
    delivery = await _deliver(channel["id"])

    assert delivery is not None and delivery.status == "delivered"
    assert [c["url"] for c in calls] == [
        "https://push.example.com/sub/one",
        "https://push.other.example.com/sub/two",
    ]
    for call in calls:
        assert isinstance(call["content"], bytes) and call["content"]
        headers = call["headers"]
        assert headers["Content-Encoding"] == "aes128gcm"
        assert headers["TTL"] == "3600"
        assert headers["Urgency"] == "high"
        assert headers["Authorization"].startswith("vapid t=")
        assert headers["Authorization"].endswith(f", k={public}")
        assert "push.example.com" not in headers["Authorization"]

    rows = await _rows(channel["id"])
    assert [r.status for r in rows] == ["delivered", "delivered"]
    assert [json.loads(r.payload_json) for r in rows] == [
        {"text": EXPECTED_TEXT, "subscription_id": owner_sub["id"]},
        {"text": EXPECTED_TEXT, "subscription_id": member_sub["id"]},
    ]
    _assert_no_auth_or_endpoint_in_ledger(rows)

    subs = await _all_subscriptions()
    assert all(s.last_used_at is not None for s in subs)


async def test_webpush_zero_subscriptions_returns_none(auth_client, monkeypatch):
    private, public = _vapid_keypair()
    _configure_vapid(monkeypatch, private, public)
    channel = await _create_webpush_channel(auth_client)
    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [201]))
    assert await _deliver(channel["id"]) is None
    assert calls == []
    assert await _rows(channel["id"]) == []


async def test_webpush_unconfigured_key_skips_no_row(auth_client, monkeypatch):
    monkeypatch.setattr(settings, "vapid_private_key", "")
    channel = await _create_webpush_channel(auth_client)
    await _subscribe(auth_client, "https://push.example.com/sub/nokey")
    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [201]))
    assert await _deliver(channel["id"]) is None
    assert calls == []
    assert await _rows(channel["id"]) == []


async def test_webpush_invalid_key_skips_no_row(auth_client, monkeypatch):
    monkeypatch.setattr(settings, "vapid_private_key", "not-a-key")
    channel = await _create_webpush_channel(auth_client)
    await _subscribe(auth_client, "https://push.example.com/sub/badkey")
    assert await _deliver(channel["id"]) is None
    assert await _rows(channel["id"]) == []


async def test_webpush_undecryptable_auth_skips_no_row(auth_client, monkeypatch):
    private, public = _vapid_keypair()
    _configure_vapid(monkeypatch, private, public)
    channel = await _create_webpush_channel(auth_client)
    org_id = await _org_id_for(channel["id"])
    async with AsyncSessionLocal() as db:
        db.add(
            PushSubscription(
                org_id=org_id,
                user_id=1,
                endpoint="https://push.example.com/sub/corrupt",
                p256dh=_user_keypair(),
                auth_encrypted="not-fernet-ciphertext",
            )
        )
        await db.commit()
    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [201]))
    assert await _deliver(channel["id"]) is None
    assert calls == []
    assert await _rows(channel["id"]) == []


async def test_webpush_410_prunes_subscription(auth_client, monkeypatch):
    private, public = _vapid_keypair()
    _configure_vapid(monkeypatch, private, public)
    channel = await _create_webpush_channel(auth_client)
    sub = await _subscribe(auth_client, "https://push.example.com/sub/gone")
    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [410]))
    delivery = await _deliver(channel["id"])
    assert delivery.status == "failed"
    assert delivery.response_status == 410
    assert delivery.next_attempt_at is None  # terminal: no retry
    assert await _all_subscriptions() == []
    # The pruned subscription receives nothing on the next dispatch.
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [201]))
    assert await _deliver(channel["id"]) is None
    assert len(calls) == 1
    assert json.loads(delivery.payload_json)["subscription_id"] == sub["id"]


async def test_webpush_404_prunes_subscription(auth_client, monkeypatch):
    private, public = _vapid_keypair()
    _configure_vapid(monkeypatch, private, public)
    channel = await _create_webpush_channel(auth_client)
    await _subscribe(auth_client, "https://push.example.com/sub/missing")
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture([], [404]))
    delivery = await _deliver(channel["id"])
    assert delivery.status == "failed"
    assert delivery.response_status == 404
    assert await _all_subscriptions() == []


async def test_webpush_500_retry_resends_only_stored_subscription(
    auth_client, monkeypatch
):
    private, public = _vapid_keypair()
    _configure_vapid(monkeypatch, private, public)
    channel = await _create_webpush_channel(auth_client)
    first_sub = await _subscribe(auth_client, "https://push.example.com/sub/one")
    second_sub = await _subscribe(
        auth_client, "https://push.example.com/sub/two", auth=AUTH_SECRET_2
    )
    calls: list = []
    monkeypatch.setattr(
        httpx.AsyncClient, "post", _httpx_capture(calls, [201, 500, 201])
    )
    first = await _deliver(channel["id"])
    assert first.status == "delivered"
    rows = await _rows(channel["id"])
    assert [r.status for r in rows] == ["delivered", "retry_scheduled"]
    assert rows[1].response_status == 500
    assert json.loads(rows[0].payload_json)["subscription_id"] == first_sub["id"]
    assert json.loads(rows[1].payload_json)["subscription_id"] == second_sub["id"]

    await _make_due()
    async with AsyncSessionLocal() as db:
        assert await retry_due_notifications(db, now=NOW) == 1
    assert len(calls) == 3
    assert calls[2]["url"] == "https://push.example.com/sub/two"
    rows = await _rows(channel["id"])
    assert [r.status for r in rows] == [
        "delivered",
        "retry_scheduled",
        "delivered",
    ]
    assert rows[2].group_id == rows[1].group_id
    _assert_no_auth_or_endpoint_in_ledger(rows)


async def test_dispatch_alerts_fans_out_to_webpush_channel(auth_client, monkeypatch):
    private, public = _vapid_keypair()
    _configure_vapid(monkeypatch, private, public)
    channel = await _create_webpush_channel(auth_client)
    await _subscribe(auth_client, "https://push.example.com/sub/dispatch")
    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [201]))
    async with AsyncSessionLocal() as db:
        await dispatch_alerts(
            db,
            (await _channel_row(channel["id"])).org_id,
            CheckEvents(webhook_events=[("incident.opened", INCIDENT_PAYLOAD)]),
        )
    assert len(calls) == 1
    assert calls[0]["url"] == "https://push.example.com/sub/dispatch"
    rows = await _rows(channel["id"])
    assert [r.status for r in rows] == ["delivered"]


async def test_escalation_sends_webpush(auth_client, monkeypatch):
    private, public = _vapid_keypair()
    _configure_vapid(monkeypatch, private, public)
    channel = await _create_webpush_channel(auth_client)
    await _subscribe(auth_client, "https://push.example.com/sub/escalation")
    calls: list = []
    monkeypatch.setattr(httpx.AsyncClient, "post", _httpx_capture(calls, [201]))
    async with AsyncSessionLocal() as db:
        await _send_channel_message(
            db,
            await _channel_row(channel["id"]),
            "Escalation",
            "[PulseGrid] Escalation step 1/2 (On-call): incident is still open.",
            incident_id=7,
        )
    assert len(calls) == 1
    rows = await _rows(channel["id"])
    assert [r.event_type for r in rows] == ["incident.escalated"]


# --- Test endpoint -----------------------------------------------------------------


async def test_alert_channel_test_endpoint_webpush(auth_client, monkeypatch):
    private, public = _vapid_keypair()
    _configure_vapid(monkeypatch, private, public)
    channel = await _create_webpush_channel(auth_client)
    await _subscribe(auth_client, "https://push.example.com/sub/test-one")
    await _subscribe(
        auth_client, "https://push.example.com/sub/test-two", auth=AUTH_SECRET_2
    )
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
    rows = await _rows(channel["id"])
    assert [r.event_type for r in rows] == ["alert_channel.test"] * 2
    _assert_no_auth_or_endpoint_in_ledger(rows)

    async with AsyncSessionLocal() as db:
        audit_rows = (
            await db.scalars(
                select(AuditLog).where(AuditLog.action == "alert_channel.test")
            )
        ).all()
    assert len(audit_rows) == 1
    metadata = json.loads(audit_rows[0].metadata_json or "{}")
    assert metadata == {"type": "webpush"}


async def test_alert_channel_test_endpoint_webpush_no_subscriptions(
    auth_client, monkeypatch
):
    private, public = _vapid_keypair()
    _configure_vapid(monkeypatch, private, public)
    channel = await _create_webpush_channel(auth_client)
    resp = await auth_client.post(f"{CHANNELS}/{channel['id']}/test")
    assert resp.status_code == 200, resp.text
    assert resp.json() == {
        "delivered": False,
        "status_code": None,
        "error": "no push subscriptions",
    }


async def test_alert_channel_test_webpush_member_403_foreign_404(auth_client):
    channel = await _create_webpush_channel(auth_client)
    member = await _make_member_client(auth_client, "push-test-member@test.io")
    try:
        assert (await member.post(f"{CHANNELS}/{channel['id']}/test")).status_code == 403
    finally:
        await member.aclose()
    other = await _register_extra_client("push-test-other@test.io", "Push Test Other")
    try:
        assert (await other.post(f"{CHANNELS}/{channel['id']}/test")).status_code == 404
    finally:
        await other.aclose()


# --- Misc ---------------------------------------------------------------------------


def test_is_retryable_410_and_404_are_terminal():
    from app.core.delivery import is_retryable

    assert is_retryable(410) is False
    assert is_retryable(404) is False


def test_encrypt_channel_secret_round_trip():
    assert decrypt_channel_secret(
        encrypt_channel_secret(b64url_encode(AUTH_SECRET_1))
    ) == b64url_encode(AUTH_SECRET_1)
    assert b64url_decode(b64url_encode(AUTH_SECRET_1)) == AUTH_SECRET_1


# --- Web Push deep links --------------------------------------------------------


def _send_webpush_capture(calls: list):
    """Replace worker.send_webpush_message with a recording fake (201)."""

    async def fake_send(**kwargs):
        calls.append(kwargs)
        return 201

    return fake_send


async def test_webpush_deep_link_with_incident_id(auth_client, monkeypatch):
    private, public = _vapid_keypair()
    _configure_vapid(monkeypatch, private, public)
    channel = await _create_webpush_channel(auth_client)
    sub = await _subscribe(auth_client, "https://push.example.com/sub/deep-link")

    calls: list = []
    monkeypatch.setattr(worker, "send_webpush_message", _send_webpush_capture(calls))
    delivery = await _deliver(channel["id"])  # _deliver uses incident_id=7

    assert delivery is not None and delivery.status == "delivered"
    assert len(calls) == 1
    sent = calls[0]
    assert sent["endpoint"] == "https://push.example.com/sub/deep-link"
    assert sent["payload"] == {
        "title": "PulseGrid",
        "body": EXPECTED_TEXT,
        "url": "/dashboard/incidents?incident=7",
        "tag": "pulsegrid-incident-7",
    }
    # The ledger still carries only text + subscription_id; the URL
    # and tag are recomputed from incident_id on every attempt.
    rows = await _rows(channel["id"])
    assert [json.loads(r.payload_json) for r in rows] == [
        {"text": EXPECTED_TEXT, "subscription_id": sub["id"]}
    ]
    _assert_no_auth_or_endpoint_in_ledger(rows)


async def test_webpush_no_incident_falls_back_to_dashboard(auth_client, monkeypatch):
    private, public = _vapid_keypair()
    _configure_vapid(monkeypatch, private, public)
    channel = await _create_webpush_channel(auth_client)
    await _subscribe(auth_client, "https://push.example.com/sub/no-incident")

    calls: list = []
    monkeypatch.setattr(worker, "send_webpush_message", _send_webpush_capture(calls))
    async with AsyncSessionLocal() as db:
        row = await db.get(AlertChannel, channel["id"])
        delivery = await deliver_alert_notification(
            db,
            row,
            "alert_channel.test",
            worker.build_slack_payload("incident.opened", INCIDENT_PAYLOAD),
            incident_id=None,
            schedule_retry=False,
            respect_active_hours=False,
        )

    assert delivery is not None and delivery.status == "delivered"
    assert len(calls) == 1
    assert calls[0]["payload"] == {
        "title": "PulseGrid",
        "body": EXPECTED_TEXT,
        "url": "/dashboard",
    }
    assert "tag" not in calls[0]["payload"]


async def test_webpush_bool_incident_id_falls_back_to_dashboard(auth_client, monkeypatch):
    private, public = _vapid_keypair()
    _configure_vapid(monkeypatch, private, public)
    channel = await _create_webpush_channel(auth_client)
    await _subscribe(auth_client, "https://push.example.com/sub/bool-incident")

    calls: list = []
    monkeypatch.setattr(worker, "send_webpush_message", _send_webpush_capture(calls))
    async with AsyncSessionLocal() as db:
        row = await db.get(AlertChannel, channel["id"])
        delivery = await deliver_alert_notification(
            db,
            row,
            "incident.opened",
            worker.build_slack_payload("incident.opened", INCIDENT_PAYLOAD),
            incident_id=True,
        )

    assert delivery is not None and delivery.status == "delivered"
    assert calls[0]["payload"]["url"] == "/dashboard"
    assert "tag" not in calls[0]["payload"]
