"""V6.3 tests: status page subscribers & incident broadcasts.

Covers:
- Public channel-aware subscribe (email + webhook): email is double
  opt-in pending until confirmed (issue #98), webhook stays immediate,
  validation 422s, unknown slug 404
- New token-path unsubscribe (POST /public/status/{slug}/unsubscribe/{token})
  plus the legacy V3.3 email endpoint still working on the evolved table
- Auth: subscriber list (never leaks the unsubscribe token), org isolation,
  delete (204 + audit row, 404 cross-org/unknown, notifications cascade)
- Broadcast fan-out: incident open queues one row per active subscriber
  (email rows stamped sent/failed by delivery, webhook rows stay queued),
  public incident updates fan out, private updates and resolved events don't,
  inactive subscribers get nothing
- Rate limiting covers the new public paths (and spares everything else)
"""
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app import worker
from app.core import ratelimit
from app.core.database import AsyncSessionLocal
from app.core.security import hash_unsubscribe_token
from app.main import app
from app.models import AuditLog, Incident, StatusSubscriber, SubscriberNotification
from tests.conftest import REGISTER_PAYLOAD

SUBSCRIBE_URL = "/api/v1/public/status/test-org/subscribe"
UNSUBSCRIBE_URL = "/api/v1/public/status/test-org/unsubscribe"
CONFIRM_URL = "/api/v1/status/test-org/subscribe/confirm"


# --- Helpers ---------------------------------------------------------------------
async def _subscribe(client, endpoint, channel=None):
    body = {"endpoint": endpoint}
    if channel is not None:
        body["channel"] = channel
    return await client.post(SUBSCRIBE_URL, json=body)


async def _confirm(client, endpoint: str, token_for):
    """Follow the emailed double-opt-in link (issue #98) so an email row
    activates — needed whenever a test expects fan-out to a subscriber.

    ``token_for`` is the conftest ``emailed_confirm_token`` capture: since #403
    ``confirm_token`` holds only a SHA-256 digest, so the token a test may
    present is the one that was mailed, never the column's contents.
    """
    sub = await _get_subscriber(endpoint)
    assert sub is not None
    resp = await client.get(CONFIRM_URL, params={"token": token_for(endpoint)})
    assert resp.status_code == 200, resp.text
    return resp


async def _register_org(client):
    """Create the 'test-org' tenant on an unauthenticated client (public
    subscribe/unsubscribe need the slug to exist, but no auth header)."""
    resp = await client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)
    assert resp.status_code == 201


async def _get_subscriber(endpoint: str):
    async with AsyncSessionLocal() as db:
        return await db.scalar(
            select(StatusSubscriber).where(StatusSubscriber.endpoint == endpoint)
        )


async def _pin_unsubscribe_token(endpoint: str, plaintext: str) -> None:
    """Store the digest of a *known* plaintext for an API-created row.

    Since #418 ``unsubscribe_token`` holds only its SHA-256 digest and the
    subscribe endpoints never return the plaintext, a test that must present
    a working unsubscribe token pins one directly — the same shape the API
    writes — instead of reading the column back (presenting the column's
    contents must 404; see ``test_issue418``).
    """
    async with AsyncSessionLocal() as db:
        sub = await db.scalar(
            select(StatusSubscriber).where(StatusSubscriber.endpoint == endpoint)
        )
        assert sub is not None
        sub.unsubscribe_token = hash_unsubscribe_token(plaintext)
        await db.commit()


async def _create_monitor(client, name="Website", url="https://example.com"):
    resp = await client.post("/api/v1/monitors", json={"name": name, "url": url})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_incident(client, monitor_id, title="DB down"):
    resp = await client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor_id, "title": title, "severity": "major"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _notifications():
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(select(SubscriberNotification).order_by(SubscriberNotification.id))
        ).all()
        return [(r.subscriber_id, r.incident_id, r.status) for r in rows]


# --- Public subscribe -------------------------------------------------------------
async def test_public_subscribe_email_and_webhook(client, emailed_confirm_token):
    await _register_org(client)

    # Unknown slug -> 404.
    resp = await client.post(
        "/api/v1/public/status/nope/subscribe",
        json={"channel": "email", "endpoint": "sub@test.io"},
    )
    assert resp.status_code == 404

    # Validation: bad email, scheme-less webhook, blank endpoint -> 422.
    for body in (
        {"channel": "email", "endpoint": "not-an-email"},
        {"channel": "webhook", "endpoint": "hooks.test.io/x"},
        {"channel": "webhook", "endpoint": "   "},
        {"channel": "sms", "endpoint": "+15551234567"},
    ):
        resp = await client.post(SUBSCRIBE_URL, json=body)
        assert resp.status_code == 422, body

    # Email subscribe -> 201, endpoint lowercased, channel 'email', and
    # PENDING until confirmed (issue #98 double opt-in).
    resp = await _subscribe(client, " Sub@Test.io ")
    assert resp.status_code == 201
    assert resp.json()["status"] == "confirmation_sent"
    sub = await _get_subscriber("sub@test.io")
    assert sub is not None
    assert sub.channel == "email"
    assert sub.is_active is False
    assert sub.confirm_token
    assert sub.unsubscribe_token

    # Channel defaults to email when omitted (pending like any email row).
    resp = await client.post(SUBSCRIBE_URL, json={"endpoint": "ops@test.io"})
    assert resp.status_code == 201
    assert (await _get_subscriber("ops@test.io")).channel == "email"

    # Confirm via the emailed link, then duplicate -> 200 already_subscribed
    # (no second row).
    await _confirm(client, "sub@test.io", emailed_confirm_token)
    resp = await _subscribe(client, "sub@test.io")
    assert resp.status_code == 200
    assert resp.json()["status"] == "already_subscribed"

    # Webhook subscribe -> 201 on the same org.
    resp = await _subscribe(client, "https://hooks.test.io/pulse", channel="webhook")
    assert resp.status_code == 201
    wh = await _get_subscriber("https://hooks.test.io/pulse")
    assert wh is not None
    assert wh.channel == "webhook"

    # A URL is not a valid email endpoint (channel validation holds).
    resp = await _subscribe(client, "https://hooks.test.io/pulse", channel="email")
    assert resp.status_code == 422

    # Duplicate webhook subscribe -> 200 already_subscribed.
    resp = await _subscribe(client, "https://hooks.test.io/pulse", channel="webhook")
    assert resp.status_code == 200
    assert resp.json()["status"] == "already_subscribed"


async def test_public_subscribe_does_not_reactivate_without_confirmation(
    client, emailed_confirm_token
):
    """Issue #98: re-subscribing an unsubscribed (or pending) address must
    NOT silently reactivate it — opt-out can only be undone by the
    confirmation link emailed to the address. Replaces the former
    'reactivates_with_same_token' test, which pinned the bug: it asserted
    `is_active is True` straight after re-subscribing an unsubscribed row,
    i.e. that anyone who knew an address could defeat that address's
    opt-out without any proof of ownership. The same row and the same
    unsubscribe token are kept (deactivation never deletes), but the row
    stays pending with a fresh confirm token."""
    await _register_org(client)
    resp = await _subscribe(client, "again@test.io")
    assert resp.status_code == 201
    # #418: the column holds a digest, so pin a known plaintext to present.
    plaintext = "again-unsubscribe-plaintext"
    await _pin_unsubscribe_token("again@test.io", plaintext)
    stored = (await _get_subscriber("again@test.io")).unsubscribe_token
    assert stored == hash_unsubscribe_token(plaintext)

    resp = await client.post(UNSUBSCRIBE_URL + f"/{plaintext}")
    assert resp.status_code == 200

    # Re-subscribe: same row, digest kept — but NOT active (#98).
    resp = await _subscribe(client, "again@test.io")
    assert resp.status_code == 201
    assert resp.json()["status"] == "confirmation_sent"
    sub = await _get_subscriber("again@test.io")
    assert sub.is_active is False
    assert sub.unsubscribe_token == stored
    assert sub.confirm_token

    # The owner confirms via the emailed link -> active; already active ->
    # 200 already_subscribed.
    await _confirm(client, "again@test.io", emailed_confirm_token)
    resp = await _subscribe(client, "again@test.io")
    assert resp.status_code == 200
    assert resp.json()["status"] == "already_subscribed"


# --- Unsubscribe -------------------------------------------------------------------
async def test_public_unsubscribe_token_path(client):
    await _register_org(client)
    await _subscribe(client, "bye@test.io")
    # #418: present a pinned plaintext, not the stored digest.
    await _pin_unsubscribe_token("bye@test.io", "bye-unsubscribe-plaintext")

    # Unknown token -> 404.
    resp = await client.post(UNSUBSCRIBE_URL + "/bogus")
    assert resp.status_code == 404

    resp = await client.post(UNSUBSCRIBE_URL + "/bye-unsubscribe-plaintext")
    assert resp.status_code == 200
    assert (await _get_subscriber("bye@test.io")).is_active is False

    # Idempotent.
    resp = await client.post(UNSUBSCRIBE_URL + "/bye-unsubscribe-plaintext")
    assert resp.status_code == 200


async def test_legacy_email_endpoint_still_works(auth_client):
    """The V3.3 email-only endpoint writes channel='email' rows and its
    tokens work on the new path-based unsubscribe too."""
    resp = await auth_client.post(
        "/api/v1/status/test-org/subscribe", json={"email": "Old@test.io"}
    )
    assert resp.status_code == 201
    sub = await _get_subscriber("old@test.io")
    assert sub is not None
    assert sub.channel == "email"

    # New POST unsubscribe path honours the legacy row's token (#418: pin a
    # known plaintext — the column only ever holds its digest).
    await _pin_unsubscribe_token("old@test.io", "old-unsubscribe-plaintext")
    resp = await auth_client.post(
        "/api/v1/public/status/test-org/unsubscribe/old-unsubscribe-plaintext"
    )
    assert resp.status_code == 200
    assert (await _get_subscriber("old@test.io")).is_active is False

    # The legacy GET unsubscribe keeps working as well.
    await auth_client.post(
        "/api/v1/status/test-org/subscribe", json={"email": "legacy2@test.io"}
    )
    await _get_subscriber("legacy2@test.io")
    await _pin_unsubscribe_token("legacy2@test.io", "legacy2-unsubscribe-plaintext")
    resp = await auth_client.get(
        "/api/v1/status/test-org/unsubscribe",
        params={"token": "legacy2-unsubscribe-plaintext"},
    )
    assert resp.status_code == 200
    assert (await _get_subscriber("legacy2@test.io")).is_active is False


# --- Auth: list / delete -------------------------------------------------------------
async def test_subscriber_list_never_leaks_tokens(auth_client):
    # Unauthenticated -> 401.
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as anon:
        assert (await anon.get("/api/v1/status-subscribers")).status_code == 401

    await _subscribe(auth_client, "listed@test.io")
    await _subscribe(auth_client, "https://hooks.test.io/l", channel="webhook")

    resp = await auth_client.get("/api/v1/status-subscribers")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 2
    for row in body:
        assert set(row) == {"id", "org_id", "channel", "endpoint", "is_active", "created_at"}
    assert {row["channel"] for row in body} == {"email", "webhook"}


async def test_subscriber_delete_org_isolation_and_audit(auth_client):
    await _subscribe(auth_client, "mine@test.io")

    # A second org subscribes to its own status page.
    other_payload = dict(REGISTER_PAYLOAD, email="other@test.io", org_name="Other Org")
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as other:
        resp = await other.post("/api/v1/auth/register", json=other_payload)
        assert resp.status_code == 201
        token = resp.json()["access_token"]
        other.headers["Authorization"] = f"Bearer {token}"
        resp = await other.post(
            "/api/v1/public/status/other-org/subscribe",
            json={"channel": "email", "endpoint": "theirs@test.io"},
        )
        assert resp.status_code == 201
        their_sub = await _get_subscriber("theirs@test.io")
        their_id = their_sub.id

    # Owner sees only their own org's subscribers.
    body = (await auth_client.get("/api/v1/status-subscribers")).json()
    assert [row["endpoint"] for row in body] == ["mine@test.io"]
    mine_id = body[0]["id"]

    # Cross-org and unknown ids -> 404.
    assert (
        await auth_client.delete(f"/api/v1/status-subscribers/{their_id}")
    ).status_code == 404
    assert (
        await auth_client.delete("/api/v1/status-subscribers/999999")
    ).status_code == 404

    # Delete own -> 204, gone from the list, audited.
    assert (
        await auth_client.delete(f"/api/v1/status-subscribers/{mine_id}")
    ).status_code == 204
    body = (await auth_client.get("/api/v1/status-subscribers")).json()
    assert body == []
    async with AsyncSessionLocal() as db:
        audit = await db.scalar(
            select(AuditLog).where(AuditLog.action == "status_subscriber.delete")
        )
        assert audit is not None
        assert audit.resource_type == "status_subscriber"
        assert audit.resource_id == str(mine_id)


async def test_delete_subscriber_removes_notifications(auth_client):
    await _subscribe(auth_client, "cascade@test.io")
    sub = await _get_subscriber("cascade@test.io")

    # Seed an incident + a queued broadcast row for the subscriber directly.
    async with AsyncSessionLocal() as db:
        incident = Incident(org_id=sub.org_id, title="Seed outage", severity="major")
        db.add(incident)
        await db.commit()
        db.add(
            SubscriberNotification(subscriber_id=sub.id, incident_id=incident.id)
        )
        await db.commit()

    listed = (await auth_client.get("/api/v1/status-subscribers")).json()
    assert (
        await auth_client.delete(f"/api/v1/status-subscribers/{listed[0]['id']}")
    ).status_code == 204

    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(select(SubscriberNotification))
        ).all()
        assert rows == []


# --- Fan-out -------------------------------------------------------------------------
async def test_incident_open_fans_out_to_subscribers(
    auth_client, monkeypatch, emailed_confirm_token
):
    sent: list[tuple[list[str], str]] = []

    async def fake_send(to_addrs, subject, body):
        sent.append((list(to_addrs), subject))
        return True

    monkeypatch.setattr(worker, "send_email_alert", fake_send)

    await _subscribe(auth_client, "ops@test.io")
    await _confirm(auth_client, "ops@test.io", emailed_confirm_token)  # #98
    await _subscribe(auth_client, "https://hooks.test.io/p", channel="webhook")
    mon = await _create_monitor(auth_client)
    inc = await _create_incident(auth_client, mon["id"])

    # One queued row per active subscriber; email stamped 'sent' after
    # delivery, webhook rows stay 'queued' (HTTP delivery is a later milestone).
    async with AsyncSessionLocal() as db:
        rows = (
            await db.execute(
                select(
                    SubscriberNotification,
                    StatusSubscriber.endpoint,
                    StatusSubscriber.channel,
                ).join(
                    StatusSubscriber,
                    SubscriberNotification.subscriber_id == StatusSubscriber.id,
                )
            )
        ).all()
    assert len(rows) == 2
    assert all(n.incident_id == inc["id"] for n, _, _ in rows)
    statuses = {endpoint: n.status for n, endpoint, _ in rows}
    assert statuses == {"ops@test.io": "sent", "https://hooks.test.io/p": "queued"}
    channels = {channel for _, _, channel in rows}
    assert channels == {"email", "webhook"}
    assert any("OPENED" in s and "DB down" in s for _, s in sent)

    # The dashboard log shows both rows with joined context.
    resp = await auth_client.get("/api/v1/status-subscribers/notifications")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 2
    for row in body:
        assert row["incident_id"] == inc["id"]
        assert row["incident_title"] == "DB down"
    assert {row["channel"] for row in body} == {"email", "webhook"}

    # Resolving does NOT fan out again (rows are only queued on open).
    resp = await auth_client.patch(
        f"/api/v1/incidents/{inc['id']}", json={"status": "resolved"}
    )
    assert resp.status_code == 200
    assert len(await _notifications()) == 2


async def test_fan_out_marks_failed_when_email_fails(
    auth_client, monkeypatch, emailed_confirm_token
):
    async def fail_send(to_addrs, subject, body):
        return False

    monkeypatch.setattr(worker, "send_email_alert", fail_send)

    await _subscribe(auth_client, "ops@test.io")
    await _confirm(auth_client, "ops@test.io", emailed_confirm_token)  # #98
    mon = await _create_monitor(auth_client)
    await _create_incident(auth_client, mon["id"])

    rows = await _notifications()
    assert len(rows) == 1
    assert rows[0][2] == "failed"


async def test_fan_out_skips_inactive_subscribers(auth_client, monkeypatch):
    async def never_send(to_addrs, subject, body):
        raise AssertionError("no email should go out with no active subscribers")

    monkeypatch.setattr(worker, "send_email_alert", never_send)

    await _subscribe(auth_client, "gone@test.io")
    # #418: present a pinned plaintext, not the stored digest.
    await _pin_unsubscribe_token("gone@test.io", "gone-unsubscribe-plaintext")
    resp = await auth_client.post(
        "/api/v1/public/status/test-org/unsubscribe/gone-unsubscribe-plaintext"
    )
    assert resp.status_code == 200

    mon = await _create_monitor(auth_client)
    await _create_incident(auth_client, mon["id"])
    assert await _notifications() == []


async def _true_send(to_addrs, subject, body):
    return True


async def test_public_update_fans_out_private_does_not(
    auth_client, monkeypatch, emailed_confirm_token
):
    monkeypatch.setattr(worker, "send_email_alert", _true_send)

    await _subscribe(auth_client, "ops@test.io")
    await _confirm(auth_client, "ops@test.io", emailed_confirm_token)  # #98
    mon = await _create_monitor(auth_client)
    inc = await _create_incident(auth_client, mon["id"])
    assert len(await _notifications()) == 1  # from the open

    # Public update -> one more row for the same incident.
    resp = await auth_client.post(
        f"/api/v1/incidents/{inc['id']}/updates",
        json={"message": "Still down", "is_public": True},
    )
    assert resp.status_code == 201
    rows = await _notifications()
    assert len(rows) == 2
    assert all(row[1] == inc["id"] for row in rows)

    # Private update -> no new rows.
    resp = await auth_client.post(
        f"/api/v1/incidents/{inc['id']}/updates",
        json={"message": "internal note", "is_public": False},
    )
    assert resp.status_code == 201
    assert len(await _notifications()) == 2


# --- Rate limiting --------------------------------------------------------------------
async def test_public_status_endpoints_rate_limited(monkeypatch, client):
    monkeypatch.setattr(
        ratelimit, "_limiter", ratelimit.InMemoryRateLimiter(limit=2, window_seconds=60)
    )
    # Freeze time mid-sequence: the limiter uses epoch-aligned fixed
    # windows, so requests straddling a minute boundary reset the
    # counter and the 429 never fires (flaky on slow CI). A frozen
    # instant (window-aligned) keeps every hit in one window.
    monkeypatch.setattr(ratelimit.time, "time", lambda: 1_700_000_100.0)
    # Reads under the public prefix stay unlimited.
    for _ in range(4):
        assert (
            await client.get("/api/v1/public/status/test-org/page-data")
        ).status_code == 404

    # Subscribe is limited: third hit in the window -> 429.
    codes = [(await _subscribe(client, "x@y.io")).status_code for _ in range(3)]
    assert codes == [404, 404, 429]

    # Unsubscribe (token in the path) shares the same counter bucket.
    monkeypatch.setattr(
        ratelimit, "_limiter", ratelimit.InMemoryRateLimiter(limit=2, window_seconds=60)
    )
    codes = [
        (await client.post(f"{UNSUBSCRIBE_URL}/tok")).status_code for _ in range(3)
    ]
    assert codes == [404, 404, 429]
