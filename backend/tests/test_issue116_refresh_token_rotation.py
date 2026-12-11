"""Issue #116: refresh tokens stay valid after rotation and can be replayed.

Held-out test derived from the issue text: POST /auth/refresh validates only
the JWT signature, expiry and type, then mints a brand-new pair including a
fresh refresh token. The presented token is never invalidated — tokens carry
no ``jti``, there is no server-side rotation record, and the handler does not
consult the database at all. So the same refresh token can be replayed any
number of times inside its 7-day window, every replay mints another usable
refresh token with a new 7-day expiry, and a single stolen token can be
chained indefinitely. Because the handler never looks the user up either, a
deleted account's tokens keep working.

The contract under test: **a refresh token is single-use.** Spending one
issues a replacement in the same rotation family; presenting an already-spent
(or revoked) token is a replay, and the whole family is revoked — so the
stolen token *and* everything minted from it stop working, and theft becomes
detectable instead of invisible.
"""
from datetime import UTC, datetime, timedelta

import jwt
from sqlalchemy import select

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models import User
from tests.conftest import REGISTER_PAYLOAD

REGISTER_URL = "/api/v1/auth/register"
LOGIN_URL = "/api/v1/auth/login"
REFRESH_URL = "/api/v1/auth/refresh"
ME_URL = "/api/v1/auth/me"


async def _register(client) -> dict:
    resp = await client.post(REGISTER_URL, json=REGISTER_PAYLOAD)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _refresh(client, token: str):
    return await client.post(REFRESH_URL, json={"refresh_token": token})


# --- The issue's own reproduction ---------------------------------------------
async def test_refresh_token_is_single_use(client):
    """Calling /auth/refresh twice with the same refresh_token must not
    succeed twice, and the rejected replay must not hand back another usable
    refresh token (the issue's reproduction evidence)."""
    tokens = await _register(client)
    original = tokens["refresh_token"]
    assert original

    first = await _refresh(client, original)
    assert first.status_code == 200, first.text
    rotated = first.json()["refresh_token"]
    assert rotated and rotated != original

    replay = await _refresh(client, original)
    assert replay.status_code == 401, (
        "a rotated-out refresh token was replayed successfully: "
        f"{replay.status_code} {replay.text}"
    )
    assert not replay.json().get("refresh_token"), (
        "the rejected replay still returned a usable refresh token"
    )


async def test_replaying_a_rotated_token_revokes_the_family(client):
    """Reuse detection: a spent token comes back, so the chain was replayed.
    Every token minted from it — including the legitimate newest one — must
    stop working, which forces a re-login instead of leaving attacker and
    victim chains both valid. A fresh login starts a new family and still
    works, so revocation stays per-chain."""
    tokens = await _register(client)
    spent = tokens["refresh_token"]

    first = await _refresh(client, spent)
    assert first.status_code == 200, first.text
    newest = first.json()["refresh_token"]

    # The stolen token is presented again after it was already rotated out.
    replay = await _refresh(client, spent)
    assert replay.status_code == 401, replay.text

    victim = await _refresh(client, newest)
    assert victim.status_code == 401, (
        "rotation family was not revoked after replay detection: "
        f"{victim.status_code} {victim.text}"
    )

    relogin = await client.post(
        LOGIN_URL,
        json={
            "email": REGISTER_PAYLOAD["email"],
            "password": REGISTER_PAYLOAD["password"],
        },
    )
    assert relogin.status_code == 200, relogin.text
    assert relogin.json()["refresh_token"]


# --- The legitimate client is not locked out -----------------------------------
async def test_sequential_rotation_chain_still_works(client):
    """A client that always presents the newest token and never replays one
    must keep working: each generation is spent exactly once and the chain
    rotates indefinitely, with each access token authenticating."""
    tokens = await _register(client)
    current = tokens["refresh_token"]

    for generation in range(4):
        resp = await _refresh(client, current)
        assert resp.status_code == 200, f"generation {generation}: {resp.text}"
        body = resp.json()
        assert body["access_token"], f"generation {generation}: no access token"
        nxt = body["refresh_token"]
        assert nxt and nxt != current, f"generation {generation}: token not rotated"

        me = await client.get(
            ME_URL, headers={"Authorization": f"Bearer {body['access_token']}"}
        )
        assert me.status_code == 200, f"generation {generation}: {me.text}"
        assert me.json()["user"]["email"] == REGISTER_PAYLOAD["email"]
        current = nxt


async def test_login_issued_refresh_token_is_single_use(client):
    """Every issuance point is covered, not just /auth/register: a token from
    /auth/login must be spent once like any other."""
    await _register(client)
    login = await client.post(
        LOGIN_URL,
        json={
            "email": REGISTER_PAYLOAD["email"],
            "password": REGISTER_PAYLOAD["password"],
        },
    )
    assert login.status_code == 200, login.text
    token = login.json()["refresh_token"]

    first = await _refresh(client, token)
    assert first.status_code == 200, first.text

    second = await _refresh(client, token)
    assert second.status_code == 401, (
        f"a /auth/login token was replayed successfully: {second.status_code}"
    )


# --- Fail-closed edges ---------------------------------------------------------
async def test_refresh_rejects_token_of_deleted_user(client):
    """The handler must verify the user still exists. Before the fix it never
    touched the database, so a deleted account's refresh tokens stayed valid
    for the rest of their 7-day window."""
    tokens = await _register(client)
    refresh = tokens["refresh_token"]

    async with AsyncSessionLocal() as db:
        user = await db.scalar(
            select(User).where(User.email == REGISTER_PAYLOAD["email"])
        )
        assert user is not None
        await db.delete(user)
        await db.commit()

    resp = await _refresh(client, refresh)
    assert resp.status_code == 401, (
        f"a deleted user's refresh token still rotated: {resp.status_code} {resp.text}"
    )


async def test_refresh_rejects_token_without_jti(client):
    """A refresh token minted without a ``jti`` (any token issued before
    rotation state existed, or one forged without a server-side record) can
    never be tied to a row, so it is rejected rather than replayed. This
    fails closed: it costs one re-login per already-signed-in session."""
    tokens = await _register(client)
    payload = jwt.decode(
        tokens["refresh_token"], settings.secret_key, algorithms=["HS256"]
    )
    payload.pop("jti", None)
    legacy = jwt.encode(payload, settings.secret_key, algorithm="HS256")

    resp = await _refresh(client, legacy)
    assert resp.status_code == 401, (
        f"a refresh token with no rotation record was accepted: "
        f"{resp.status_code} {resp.text}"
    )


async def test_refresh_rejects_an_access_token(client):
    """Type confusion stays closed: an access token is not a refresh token,
    and spending it must not mint a new pair."""
    tokens = await _register(client)
    resp = await _refresh(client, tokens["access_token"])
    assert resp.status_code == 401, resp.text


async def test_refresh_rejects_a_tampered_signature(client):
    """A modified refresh token (different subject, extended expiry) is
    rejected on signature validation before any rotation state is read."""
    tokens = await _register(client)
    payload = jwt.decode(
        tokens["refresh_token"], settings.secret_key, algorithms=["HS256"]
    )
    payload["sub"] = "999999"
    payload["exp"] = datetime.now(UTC) + timedelta(days=365)
    forged = jwt.encode(payload, "not-the-server-secret", algorithm="HS256")

    resp = await _refresh(client, forged)
    assert resp.status_code == 401, resp.text
