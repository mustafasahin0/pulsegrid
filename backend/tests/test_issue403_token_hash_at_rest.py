"""Issue #403: invite and status-confirmation tokens are hashed at rest.

Issue text (abridged): "``.claude/rules/security-and-tenancy.md:15`` states the
P0 invariant: **Hash at rest**: Passwords, API keys, refresh tokens, invite
tokens, and confirmation tokens must be hashed at rest — never store plaintext
secrets in the database. ... Three of the five named categories comply ... The
other two are stored verbatim and matched by plaintext equality." The
observable consequence: "Any read path to the ``pulsegrid`` database — a read
replica, a ``pg_dump`` backup, a leaked read-only DB credential, or any future
debug or admin surface that serialises rows — yields live, replayable
credentials rather than inert digests: A pending invite token redeems through
``POST /api/v1/auth/accept-invite`` ... A pending confirmation token activates
through ``GET /api/v1/status/{slug}/subscribe/confirm``, completing double
opt-in for an address the caller does not control — defeating the #98
guarantee that the address owner proves ownership."

The invariant this file pins is the one the issue is actually about, stated the
way ``models.py:133-135`` states it for ``RefreshToken`` — *"a DB read must not
hand out a replayable credential"*. Every behavioural test asserts BOTH
directions, because either half alone is satisfiable by a broken fix:

1. the plaintext its recipient holds — the one-time creation response for an
   invite, the confirmation mail body for a subscriber — still redeems, so the
   fix did not merely break the flow; and
2. the value read back out of the column does NOT redeem, so the stored secret
   is inert. A test asserting only (2) would also pass on a fix that stopped
   issuing tokens at all.

**How the storage shape is observable without knowing the plaintext.**
``secrets.token_urlsafe(32)`` renders to 43 characters over a 64-symbol
alphabet; a SHA-256 hexdigest is exactly 64 lowercase hex characters. The two
forms are disjoint, so ``_DIGEST`` distinguishes them from the row alone — the
same seam the issue's own three-direction mutation table used.

Scope: the issue names exactly two categories ("Adjacent, explicitly NOT
claimed" lists four more bearer secrets it does *not* claim, and two plaintext
secrets that "must stay plaintext"). :func:`test_unsubscribe_token_stays_out_of_scope`
pins that boundary so a later "widen the fix" change has to fail here first.
"""
import re

from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.core.database import AsyncSessionLocal
from app.core.security import hash_confirmation_token, hash_invite_token
from app.main import app
from app.models import OrgInvite, StatusSubscriber, User

LEGACY_SUBSCRIBE_URL = "/api/v1/status/test-org/subscribe"
CONFIRM_URL = "/api/v1/status/test-org/subscribe/confirm"
UNSUBSCRIBE_URL = "/api/v1/status/test-org/unsubscribe"
PUBLIC_SUBSCRIBE_URL = "/api/v1/public/status/test-org/subscribe"

#: A SHA-256 hexdigest: 64 lowercase hex characters, and nothing else.
_DIGEST = re.compile(r"^[0-9a-f]{64}$")


# --- Helpers ---------------------------------------------------------------------
async def _invite_row(email: str) -> OrgInvite | None:
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(OrgInvite).where(OrgInvite.email == email))


async def _subscriber(email: str) -> StatusSubscriber | None:
    async with AsyncSessionLocal() as db:
        return await db.scalar(
            select(StatusSubscriber).where(StatusSubscriber.endpoint == email)
        )


async def _user_count() -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(func.count()).select_from(User))


async def _invite(auth_client, email: str, role: str = "admin") -> str:
    """Create an invite and return the plaintext its invitee is mailed."""
    resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": role}
    )
    assert resp.status_code == 201, resp.text
    plaintext = resp.json()["token"]
    assert plaintext, "the creation response must carry the token once (#75)"
    return plaintext


async def _subscribe(client, url: str, body: dict) -> None:
    resp = await client.post(url, json=body)
    assert resp.status_code == 201, resp.text
    assert resp.json()["status"] == "confirmation_sent", resp.text


# --- Invite tokens ----------------------------------------------------------------
async def test_invite_token_is_stored_as_a_digest(auth_client):
    """``OrgInvite.token`` holds a digest; the plaintext exists only in the reply."""
    plaintext = await _invite(auth_client, "hashed-invitee@test.io")

    row = await _invite_row("hashed-invitee@test.io")
    assert row is not None
    assert _DIGEST.match(row.token), "invite token is stored in plaintext (#403)"
    assert row.token != plaintext
    # Linkage: ``orgs.py`` owns this column through ``hash_invite_token``. The
    # load-bearing assertions are the two above plus
    # ``test_digest_read_from_the_column_does_not_redeem_an_invite``; this one
    # exists so that changing the helper (a salt, a different width) has to
    # revisit the write and the lookup together.
    assert row.token == hash_invite_token(plaintext)


async def test_invite_plaintext_still_mints_a_membership(auth_client):
    """Direction 1: hashing at rest did not break the flow it protects."""
    plaintext = await _invite(auth_client, "still-works@test.io")

    # The invitee is a different person, so accept unauthenticated.
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as invitee:
        accept = await invitee.post(
            "/api/v1/auth/accept-invite",
            json={"token": plaintext, "password": "inviteepass1", "name": "Invitee"},
        )
        assert accept.status_code == 200, accept.text
        invitee.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
        members = await invitee.get("/api/v1/orgs/members")
        assert members.status_code == 200
        roles = {m["email"]: m["role"] for m in members.json()["members"]}

    assert roles["still-works@test.io"] == "admin", "the invited role was not honoured"


async def test_digest_read_from_the_column_does_not_redeem_an_invite(auth_client):
    """Direction 2 — the issue's consequence: a DB read yields an inert digest."""
    await _invite(auth_client, "leaky-invitee@test.io")
    stored = (await _invite_row("leaky-invitee@test.io")).token
    users_before = await _user_count()

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as reader:
        resp = await reader.post(
            "/api/v1/auth/accept-invite",
            json={"token": stored, "password": "readerpass1"},
        )

    assert resp.status_code == 404, resp.text
    assert resp.json()["detail"] == "Invite not found"
    # Nothing was minted by the attempt: no account, and the real invite is
    # still outstanding for its invitee.
    assert await _user_count() == users_before
    row = await _invite_row("leaky-invitee@test.io")
    assert row is not None and row.accepted_at is None


# --- Confirmation tokens: legacy subscribe surface --------------------------------
async def test_confirmation_token_is_stored_as_a_digest(auth_client, emailed_confirm_token):
    """``StatusSubscriber.confirm_token`` holds a digest; the mail carries the plaintext."""
    await _subscribe(auth_client, LEGACY_SUBSCRIBE_URL, {"email": "legacy-hash@test.io"})
    emailed = emailed_confirm_token("legacy-hash@test.io")

    row = await _subscriber("legacy-hash@test.io")
    assert row is not None
    assert row.is_active is False, "a fresh email row starts pending (#98)"
    assert _DIGEST.match(row.confirm_token), "confirm token is stored in plaintext (#403)"
    assert row.confirm_token != emailed
    assert row.confirm_token == hash_confirmation_token(emailed)


async def test_emailed_confirmation_plaintext_activates_once(auth_client, emailed_confirm_token):
    """Direction 1: the link the subscriber actually receives still works."""
    await _subscribe(auth_client, LEGACY_SUBSCRIBE_URL, {"email": "confirm-ok@test.io"})
    emailed = emailed_confirm_token("confirm-ok@test.io")

    resp = await auth_client.get(CONFIRM_URL, params={"token": emailed})
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "confirmed"

    row = await _subscriber("confirm-ok@test.io")
    assert row.is_active is True
    assert row.confirm_token is None, "the token is consumed on success (#98)"

    replay = await auth_client.get(CONFIRM_URL, params={"token": emailed})
    assert replay.status_code == 404


async def test_confirmation_digest_read_from_the_column_does_not_activate(
    auth_client, emailed_confirm_token
):
    """Direction 2 — a DB read cannot complete double opt-in for someone else."""
    await _subscribe(auth_client, LEGACY_SUBSCRIBE_URL, {"email": "legacy-leak@test.io"})
    emailed = emailed_confirm_token("legacy-leak@test.io")
    stored = (await _subscriber("legacy-leak@test.io")).confirm_token

    resp = await auth_client.get(CONFIRM_URL, params={"token": stored})
    assert resp.status_code == 404, resp.text
    assert resp.json()["detail"] == "Invalid confirmation token"
    # The #98 guarantee is intact: the address stays unconfirmed.
    row = await _subscriber("legacy-leak@test.io")
    assert row.is_active is False

    # The 404 is about the storage shape, not about the row being dead.
    ok = await auth_client.get(CONFIRM_URL, params={"token": emailed})
    assert ok.status_code == 200


# --- Confirmation tokens: public subscribe surface --------------------------------
async def test_public_subscribe_confirmation_is_hashed_too(
    auth_client, emailed_confirm_token
):
    """Both writers named by the issue store a digest, and both mail the plaintext."""
    await _subscribe(
        auth_client,
        PUBLIC_SUBSCRIBE_URL,
        {"channel": "email", "endpoint": "public-hash@test.io"},
    )
    emailed = emailed_confirm_token("public-hash@test.io")

    row = await _subscriber("public-hash@test.io")
    assert _DIGEST.match(row.confirm_token), "confirm token is stored in plaintext (#403)"
    assert row.confirm_token != emailed

    denied = await auth_client.get(CONFIRM_URL, params={"token": row.confirm_token})
    assert denied.status_code == 404

    ok = await auth_client.get(CONFIRM_URL, params={"token": emailed})
    assert ok.status_code == 200


async def test_rotated_confirmation_digest_kills_the_stale_link(
    auth_client, emailed_confirm_token
):
    """The #98 rotation path (#98 re-subscribe) rotates the digest, not the plaintext.

    ``apply_existing_subscription`` mints a fresh token for an inactive email
    row and hands the plaintext to the mailer directly. Both the old mailed
    token and the old digest must be dead afterwards, and the new one live.
    """
    await _subscribe(auth_client, LEGACY_SUBSCRIBE_URL, {"email": "rotate@test.io"})
    stale_emailed = emailed_confirm_token("rotate@test.io")
    stale_digest = (await _subscriber("rotate@test.io")).confirm_token

    # Re-subscribe the still-pending address: rotation, never reactivation.
    resp = await auth_client.post(
        LEGACY_SUBSCRIBE_URL, json={"email": "rotate@test.io"}
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["status"] == "confirmation_sent"

    fresh = emailed_confirm_token("rotate@test.io")
    assert fresh != stale_emailed
    row = await _subscriber("rotate@test.io")
    assert _DIGEST.match(row.confirm_token)
    assert row.confirm_token != stale_digest
    assert row.is_active is False

    for dead in (stale_emailed, stale_digest):
        gone = await auth_client.get(CONFIRM_URL, params={"token": dead})
        assert gone.status_code == 404, "a rotated token still redeemed"

    ok = await auth_client.get(CONFIRM_URL, params={"token": fresh})
    assert ok.status_code == 200


# --- Scope guard ------------------------------------------------------------------
async def test_unsubscribe_token_stays_out_of_scope(auth_client, emailed_confirm_token):
    """#403 claims two categories; ``unsubscribe_token`` is one it does not.

    The issue lists it under "Adjacent, explicitly NOT claimed" (as are
    ``Heartbeat.token``, ``InboundIntegration.ingest_token`` and
    ``CustomDashboard.share_token``), and the frontend contract carries no
    field for any of them — hashing one would widen the blast radius into
    ``frontend/src/lib/types.ts`` for no gain this issue asked for. This test
    is the tripwire: a change that hashes the unsubscribe token fails here,
    so widening becomes a decision that has to be made on purpose.
    """
    await _subscribe(auth_client, LEGACY_SUBSCRIBE_URL, {"email": "scope@test.io"})
    resp = await auth_client.get(
        CONFIRM_URL, params={"token": emailed_confirm_token("scope@test.io")}
    )
    assert resp.status_code == 200

    row = await _subscriber("scope@test.io")
    assert row.is_active is True
    assert not _DIGEST.match(row.unsubscribe_token), (
        "unsubscribe_token was hashed — that is outside #403's claim"
    )

    out = await auth_client.get(UNSUBSCRIBE_URL, params={"token": row.unsubscribe_token})
    assert out.status_code == 200, out.text
    assert out.json()["status"] == "unsubscribed"


async def test_digest_columns_are_sized_for_a_hexdigest():
    """Both columns must fit a 64-char hexdigest exactly — no truncation.

    A silent truncation would still look like "hashed at rest" while collapsing
    the lookup space (and colliding on the unique index), so the model
    definitions are pinned here rather than left to the migration story: this
    is why #403 needs a data-only migration and no column change.
    """
    for model, field in ((OrgInvite, "token"), (StatusSubscriber, "confirm_token")):
        column = model.__table__.c[field]
        assert column.type.length == 64, f"{model.__name__}.{field} cannot hold a digest"
