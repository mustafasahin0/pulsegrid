"""Issue #418: ``StatusSubscriber.unsubscribe_token`` hashed at rest.

``.claude/rules/security-and-tenancy.md`` §2 requires secrets hashed at rest
— never stored plaintext. #403/#405 fixed the invite and confirmation
token family (migration 0067); ``unsubscribe_token`` was left behind:
stored verbatim on both subscribe surfaces and matched by plaintext
equality on both unsubscribe surfaces, so a database read leaked every
subscriber's opt-out capability.

This file pins the invariant the same way ``test_issue403`` does, in both
directions for every behavioural case:

1. the plaintext the subscriber holds (the link printed in an incident
   email) still unsubscribes, so hashing did not merely break the flow;
   and
2. the value read back out of the column is an inert SHA-256 digest —
   presenting it matches nothing, so a DB read cannot unsubscribe anyone.

``secrets.token_urlsafe(32)`` renders to 43 characters; a hexdigest is
exactly 64 lowercase hex characters. The two forms are disjoint, so
``_DIGEST`` distinguishes them from the row alone.

The subscribe endpoints generate the unsubscribe token internally and
never return it, so round-trip tests seed a row exactly the way the
fixed code writes one (digest of a pinned plaintext) and present the
plaintext — the only place a real subscriber's value exists.
"""
import re

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.security import hash_confirmation_token, hash_unsubscribe_token
from app.models import Organization, StatusSubscriber

LEGACY_SUBSCRIBE_URL = "/api/v1/status/test-org/subscribe"
LEGACY_UNSUBSCRIBE_URL = "/api/v1/status/test-org/unsubscribe"
PUBLIC_SUBSCRIBE_URL = "/api/v1/public/status/test-org/subscribe"
PUBLIC_UNSUBSCRIBE_BASE = "/api/v1/public/status/test-org/unsubscribe"

#: A SHA-256 hexdigest: 64 lowercase hex characters, and nothing else.
_DIGEST = re.compile(r"^[0-9a-f]{64}$")

#: Pinned plaintext stand-ins for ``secrets.token_urlsafe(32)`` output.
_PLAINTEXT = "418-pinned-unsubscribe-plaintext"
_CONFIRM_PLAINTEXT = "418-pinned-confirm-plaintext"


async def _subscriber(endpoint: str) -> StatusSubscriber | None:
    async with AsyncSessionLocal() as db:
        return await db.scalar(
            select(StatusSubscriber).where(StatusSubscriber.endpoint == endpoint)
        )


async def _org_id() -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(
            select(Organization.id).where(Organization.slug == "test-org")
        )


async def _seed_subscriber(
    endpoint: str,
    *,
    channel: str = "email",
    is_active: bool = True,
    plaintext: str = _PLAINTEXT,
    confirm_plaintext: str | None = None,
) -> StatusSubscriber:
    """Insert a row exactly as the fixed code writes one: digest at rest."""
    async with AsyncSessionLocal() as db:
        sub = StatusSubscriber(
            org_id=await _org_id(),
            channel=channel,
            endpoint=endpoint,
            unsubscribe_token=hash_unsubscribe_token(plaintext),
            confirm_token=(
                hash_confirmation_token(confirm_plaintext)
                if confirm_plaintext is not None
                else None
            ),
            is_active=is_active,
        )
        db.add(sub)
        await db.commit()
        await db.refresh(sub)
        return sub


# --- Storage shape: new rows hold only a digest -----------------------------------
async def test_legacy_subscribe_stores_unsubscribe_digest(auth_client):
    resp = await auth_client.post(
        LEGACY_SUBSCRIBE_URL, json={"email": "legacy418@test.io"}
    )
    assert resp.status_code == 201, resp.text

    row = await _subscriber("legacy418@test.io")
    assert row is not None
    assert _DIGEST.match(row.unsubscribe_token), (
        "unsubscribe_token is stored in plaintext (#418)"
    )


async def test_public_subscribe_stores_unsubscribe_digest(auth_client):
    resp = await auth_client.post(
        PUBLIC_SUBSCRIBE_URL,
        json={"channel": "webhook", "endpoint": "https://hooks.test.io/418"},
    )
    assert resp.status_code == 201, resp.text

    row = await _subscriber("https://hooks.test.io/418")
    assert row is not None
    assert _DIGEST.match(row.unsubscribe_token), (
        "unsubscribe_token is stored in plaintext (#418)"
    )


# --- Direction 1: the plaintext the subscriber holds still works ------------------
async def test_seeded_plaintext_unsubscribes_via_legacy_endpoint(auth_client):
    """A digest-stored row unsubscribes by its plaintext, and the opt-out
    consumes any pending confirmation (#98), as before."""
    await _seed_subscriber(
        "legacy-unsub@test.io",
        is_active=False,
        confirm_plaintext=_CONFIRM_PLAINTEXT,
    )

    resp = await auth_client.get(
        LEGACY_UNSUBSCRIBE_URL, params={"token": _PLAINTEXT}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "unsubscribed"

    row = await _subscriber("legacy-unsub@test.io")
    assert row.is_active is False
    assert row.confirm_token is None, "unsubscribe must consume the confirm token"

    # A second unsubscribe with the raw token still works via digest lookup.
    resp = await auth_client.get(
        LEGACY_UNSUBSCRIBE_URL, params={"token": _PLAINTEXT}
    )
    assert resp.status_code == 200, resp.text


async def test_seeded_plaintext_unsubscribes_via_public_endpoint(auth_client):
    await _seed_subscriber(
        "public-unsub@test.io", channel="webhook", plaintext="418-public-plaintext"
    )

    resp = await auth_client.post(
        f"{PUBLIC_UNSUBSCRIBE_BASE}/418-public-plaintext"
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "unsubscribed"
    assert (await _subscriber("public-unsub@test.io")).is_active is False

    # Idempotent via the same digest lookup.
    resp = await auth_client.post(
        f"{PUBLIC_UNSUBSCRIBE_BASE}/418-public-plaintext"
    )
    assert resp.status_code == 200, resp.text


# --- Direction 2: a DB read yields an inert digest --------------------------------
async def test_stored_digest_does_not_unsubscribe_legacy(auth_client):
    """Presenting the column's contents matches nothing: lookup hashes the
    presented value, so a digest presented as a token hashes to a different
    digest and 404s."""
    sub = await _seed_subscriber("digest-leak-legacy@test.io")
    stored = sub.unsubscribe_token
    assert _DIGEST.match(stored)

    resp = await auth_client.get(LEGACY_UNSUBSCRIBE_URL, params={"token": stored})
    assert resp.status_code == 404, resp.text
    assert resp.json()["detail"] == "Invalid unsubscribe token"
    assert (await _subscriber("digest-leak-legacy@test.io")).is_active is True

    # The 404 is about the storage shape, not a dead row: the plaintext works.
    resp = await auth_client.get(
        LEGACY_UNSUBSCRIBE_URL, params={"token": _PLAINTEXT}
    )
    assert resp.status_code == 200, resp.text


async def test_stored_digest_does_not_unsubscribe_public(auth_client):
    sub = await _seed_subscriber(
        "digest-leak-public@test.io", channel="webhook"
    )
    resp = await auth_client.post(f"{PUBLIC_UNSUBSCRIBE_BASE}/{sub.unsubscribe_token}")
    assert resp.status_code == 404, resp.text
    assert (await _subscriber("digest-leak-public@test.io")).is_active is True


async def test_subscribed_row_digest_presented_back_fails(auth_client):
    """End-to-end on an API-created row: whatever the column holds after
    subscribe, presenting it must not unsubscribe — only the (unreturned)
    plaintext could."""
    await auth_client.post(
        PUBLIC_SUBSCRIBE_URL,
        json={"channel": "webhook", "endpoint": "https://hooks.test.io/418-leak"},
    )
    stored = (await _subscriber("https://hooks.test.io/418-leak")).unsubscribe_token
    assert _DIGEST.match(stored)

    resp = await auth_client.post(f"{PUBLIC_UNSUBSCRIBE_BASE}/{stored}")
    assert resp.status_code == 404, resp.text
    assert (await _subscriber("https://hooks.test.io/418-leak")).is_active is True


async def test_unsubscribe_token_column_is_sized_for_a_hexdigest():
    """The column must fit a 64-char hexdigest exactly — no truncation.

    Same pin as ``test_issue403``'s, extended to the column #418 claims:
    a truncated digest would still look hashed while collapsing the
    lookup space."""
    column = StatusSubscriber.__table__.c["unsubscribe_token"]
    assert column.type.length == 64, (
        "StatusSubscriber.unsubscribe_token cannot hold a digest"
    )
