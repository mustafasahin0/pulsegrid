"""Issue #98: public status-page subscribe must not defeat opt-out.

Issue text (abridged): "POST /status/{slug}/subscribe is unauthenticated
and takes any email with no confirmation/double-opt-in: a brand-new
subscription is created active immediately ..., and if the address
previously unsubscribed, the handler silently reactivates it keeping the
original token. Anyone ... can therefore subscribe arbitrary third-party
addresses to incident emails and, critically, undo a victim's
unsubscribe, defeating opt-out." Suggested fix direction: "require email
confirmation before activation (pending state + confirm token), and never
reactivate an unsubscribed address without that confirmation."

Every test here is derived from that issue text — not from the fix — and
fails at the merge base (5642624), where subscribe activates immediately
and silently reactivates unsubscribed rows.
"""
from sqlalchemy import select

from app import worker
from app.core.database import AsyncSessionLocal
from app.core.security import hash_unsubscribe_token
from app.models import StatusSubscriber, SubscriberNotification

LEGACY_SUBSCRIBE_URL = "/api/v1/status/test-org/subscribe"
LEGACY_UNSUBSCRIBE_URL = "/api/v1/status/test-org/unsubscribe"
CONFIRM_URL = "/api/v1/status/test-org/subscribe/confirm"
PUBLIC_SUBSCRIBE_URL = "/api/v1/public/status/test-org/subscribe"


# --- Helpers ---------------------------------------------------------------------
async def _get_subscriber(endpoint: str):
    async with AsyncSessionLocal() as db:
        return await db.scalar(
            select(StatusSubscriber).where(StatusSubscriber.endpoint == endpoint)
        )


async def _pin_unsubscribe_token(endpoint: str, plaintext: str) -> None:
    """Store the digest of a *known* plaintext for an API-created row.

    Since #418 ``unsubscribe_token`` holds only its SHA-256 digest, a test
    that must present a working unsubscribe token pins one directly instead
    of reading the column back (see ``test_issue418``).
    """
    async with AsyncSessionLocal() as db:
        sub = await db.scalar(
            select(StatusSubscriber).where(StatusSubscriber.endpoint == endpoint)
        )
        assert sub is not None
        sub.unsubscribe_token = hash_unsubscribe_token(plaintext)
        await db.commit()


async def _confirm(client, endpoint: str, token_for):
    """Follow the emailed double-opt-in link for *endpoint*.

    The token comes out of the captured mail, not out of
    ``StatusSubscriber.confirm_token``: since #403 that column holds only the
    SHA-256 digest of the token, so presenting its contents proves nothing and
    must never activate anything (asserted in
    ``test_issue403_token_hash_at_rest.py``). Walking the mail is what the real
    recipient does, so every test below keeps testing the same guarantee.
    """
    sub = await _get_subscriber(endpoint)
    assert sub is not None
    assert sub.confirm_token, "pending subscription must carry a confirm token"
    return await client.get(CONFIRM_URL, params={"token": token_for(endpoint)})


async def _create_monitor(client):
    resp = await client.post(
        "/api/v1/monitors",
        json={"name": "Website", "url": "https://example.com"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_incident(client, monitor_id, title="DB down"):
    resp = await client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor_id, "title": title, "severity": "major"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _notification_rows():
    async with AsyncSessionLocal() as db:
        return (
            await db.scalars(
                select(SubscriberNotification).order_by(SubscriberNotification.id)
            )
        ).all()


def _capture_sent(monkeypatch):
    """Capture the worker fan-out emails (monkeypatched on the module the
    worker itself resolves). The subscribe-side confirmation mail uses a
    direct import and runs the log-only dev fallback in tests, so it never
    lands in *sent*."""
    sent: list[tuple[list[str], str]] = []

    async def fake_send(to_addrs, subject, body):
        sent.append((list(to_addrs), subject))
        return True

    monkeypatch.setattr(worker, "send_email_alert", fake_send)
    return sent


# --- The issue's reproduction chain ----------------------------------------------
async def test_new_email_subscription_is_pending_until_confirmed(auth_client):
    """Issue: "a brand-new subscription is created active immediately"
    with "no confirmation email/token step anywhere". Expected: pending
    until the address owner proves ownership — on BOTH subscribe surfaces.
    """
    resp = await auth_client.post(
        LEGACY_SUBSCRIBE_URL, json={"email": "new@test.io"}
    )
    assert resp.status_code == 201
    assert resp.json()["status"] == "confirmation_sent"
    sub = await _get_subscriber("new@test.io")
    assert sub is not None
    assert sub.is_active is False, "brand-new subscribe must not be active"
    assert sub.confirm_token, "a confirmation token must be issued"
    assert sub.unsubscribe_token  # opt-out token still provisioned up front

    # The public channel-aware endpoint behaves the same for email.
    resp = await auth_client.post(
        PUBLIC_SUBSCRIBE_URL, json={"channel": "email", "endpoint": "pub@test.io"}
    )
    assert resp.status_code == 201
    assert resp.json()["status"] == "confirmation_sent"
    pub = await _get_subscriber("pub@test.io")
    assert pub.is_active is False
    assert pub.confirm_token


async def test_unsubscribed_address_is_not_reactivated_by_subscribe(
    auth_client, emailed_confirm_token
):
    """The issue's verbatim reproduction: "existing inactive subscriber +
    POST subscribe with that email -> is_active=True with no proof of
    address ownership". That silent reactivation defeats opt-out and must
    never happen: re-subscribing may only issue a fresh confirmation.
    """
    resp = await auth_client.post(
        LEGACY_SUBSCRIBE_URL, json={"email": "victim@test.io"}
    )
    assert resp.status_code == 201
    resp = await _confirm(auth_client, "victim@test.io", emailed_confirm_token)
    assert resp.status_code == 200
    sub = await _get_subscriber("victim@test.io")
    assert sub.is_active is True
    # #418: the column holds a digest — pin a known plaintext to present.
    plaintext = "victim-unsubscribe-plaintext"
    await _pin_unsubscribe_token("victim@test.io", plaintext)
    stored = (await _get_subscriber("victim@test.io")).unsubscribe_token
    assert stored == hash_unsubscribe_token(plaintext)

    # The victim exercises their opt-out.
    resp = await auth_client.get(
        LEGACY_UNSUBSCRIBE_URL, params={"token": plaintext}
    )
    assert resp.status_code == 200
    assert (await _get_subscriber("victim@test.io")).is_active is False

    # An attacker re-subscribes the victim's address: opt-out must hold.
    resp = await auth_client.post(
        LEGACY_SUBSCRIBE_URL, json={"email": "victim@test.io"}
    )
    assert resp.status_code == 201
    assert resp.json()["status"] == "confirmation_sent"
    sub = await _get_subscriber("victim@test.io")
    assert sub.is_active is False, "subscribe must not reactivate an opt-out"
    assert sub.unsubscribe_token == stored  # same row, digest kept
    assert sub.confirm_token  # fresh confirmation required

    # Same guarantee on the public channel-aware endpoint.
    resp = await auth_client.post(
        PUBLIC_SUBSCRIBE_URL, json={"channel": "email", "endpoint": "victim@test.io"}
    )
    assert resp.status_code == 201
    assert resp.json()["status"] == "confirmation_sent"
    assert (await _get_subscriber("victim@test.io")).is_active is False


async def test_confirm_activates_and_is_single_use(auth_client, emailed_confirm_token):
    """The confirmation link is the only path to activation, and the token
    is consumed on success — a replay can never reactivate anything."""
    await auth_client.post(
        LEGACY_SUBSCRIBE_URL, json={"email": "confirm@test.io"}
    )
    sub = await _get_subscriber("confirm@test.io")
    assert sub.is_active is False
    token = emailed_confirm_token("confirm@test.io")

    resp = await auth_client.get(CONFIRM_URL, params={"token": token})
    assert resp.status_code == 200
    assert resp.json()["status"] == "confirmed"
    sub = await _get_subscriber("confirm@test.io")
    assert sub.is_active is True
    assert sub.confirm_token is None  # consumed

    # Replaying the consumed token 404s and changes nothing.
    resp = await auth_client.get(CONFIRM_URL, params={"token": token})
    assert resp.status_code == 404
    assert (await _get_subscriber("confirm@test.io")).is_active is True


async def test_invalid_confirm_token_is_rejected(auth_client):
    """A guessed/unknown token activates nothing."""
    await auth_client.post(
        LEGACY_SUBSCRIBE_URL, json={"email": "bogus@test.io"}
    )
    assert (await _get_subscriber("bogus@test.io")).is_active is False

    resp = await auth_client.get(CONFIRM_URL, params={"token": "not-a-real-token"})
    assert resp.status_code == 404
    assert (await _get_subscriber("bogus@test.io")).is_active is False


async def test_unsubscribe_invalidates_pending_confirmation(
    auth_client, emailed_confirm_token
):
    """Opt-out must also kill a pending confirmation link, so a stale
    emailed token can never reactivate the address later."""
    await auth_client.post(
        LEGACY_SUBSCRIBE_URL, json={"email": "pending@test.io"}
    )
    token = emailed_confirm_token("pending@test.io")
    assert token

    # #418: present a pinned plaintext, not the stored digest.
    await _pin_unsubscribe_token("pending@test.io", "pending-unsubscribe-plaintext")
    resp = await auth_client.get(
        LEGACY_UNSUBSCRIBE_URL, params={"token": "pending-unsubscribe-plaintext"}
    )
    assert resp.status_code == 200

    resp = await auth_client.get(CONFIRM_URL, params={"token": token})
    assert resp.status_code == 404
    assert (await _get_subscriber("pending@test.io")).is_active is False


async def test_pending_subscriber_gets_no_incident_email(auth_client, monkeypatch):
    """"Anyone ... can subscribe arbitrary third-party addresses to incident
    emails" — an unconfirmed address must receive nothing: no broadcast
    row, no incident email."""
    sent = _capture_sent(monkeypatch)

    await auth_client.post(LEGACY_SUBSCRIBE_URL, json={"email": "quiet@test.io"})
    mon = await _create_monitor(auth_client)
    await _create_incident(auth_client, mon["id"])

    assert await _notification_rows() == []
    assert not any(
        "OPENED" in subject or "DB down" in subject for _, subject in sent
    )


async def test_confirmed_subscriber_gets_incident_email(
    auth_client, monkeypatch, emailed_confirm_token
):
    """After the owner confirms, the address is a normal active subscriber
    again: incident fan-out emails and stamps a delivered row."""
    sent = _capture_sent(monkeypatch)

    await auth_client.post(LEGACY_SUBSCRIBE_URL, json={"email": "loud@test.io"})
    resp = await _confirm(auth_client, "loud@test.io", emailed_confirm_token)
    assert resp.status_code == 200
    assert resp.json()["status"] == "confirmed"

    mon = await _create_monitor(auth_client)
    await _create_incident(auth_client, mon["id"])

    rows = await _notification_rows()
    assert len(rows) == 1
    assert rows[0].status == "sent"  # email rows stamped after delivery
    assert any("OPENED" in subject and "DB down" in subject for _, subject in sent)


# --- Scope guard -------------------------------------------------------------------
async def test_webhook_subscription_behavior_unchanged(auth_client):
    """Issue #98 is about the EMAIL opt-out. Webhook subscribers (the
    subscriber's own URL receives the org's public status data) keep the
    historical immediate-activation behavior — an over-fix guard."""
    resp = await auth_client.post(
        PUBLIC_SUBSCRIBE_URL,
        json={"channel": "webhook", "endpoint": "https://hooks.test.io/p"},
    )
    assert resp.status_code == 201
    assert resp.json()["status"] == "subscribed"
    sub = await _get_subscriber("https://hooks.test.io/p")
    assert sub.is_active is True
    assert sub.confirm_token is None

    # Duplicate webhook subscribe -> 200 already_subscribed (unchanged).
    resp = await auth_client.post(
        PUBLIC_SUBSCRIBE_URL,
        json={"channel": "webhook", "endpoint": "https://hooks.test.io/p"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "already_subscribed"
