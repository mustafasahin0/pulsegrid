"""Issue #119: passwords over bcrypt's 72-byte limit 500'd register/accept-invite.

Pydantic's ``max_length=128`` on ``RegisterRequest.password`` /
``AcceptInviteRequest.password`` counts *characters*, but bcrypt only accepts
up to 72 **bytes** of UTF-8 and raises ``ValueError`` beyond that. A password
like 40 ``é`` characters (40 chars, 80 bytes — the issue's reproduction) or
73 ASCII characters passed schema validation, then crashed ``hash_password``
inside the handler: neither call site caught the error, so ``/auth/register``
and the new-user ``/auth/accept-invite`` path returned HTTP 500 instead of a
422 policy error, and the user could never create an account with that
password. Login already failed closed (``verify_password`` catches the
ValueError → 401).

The fix enforces the 72-byte UTF-8 limit at the schema boundary for both
request schemas. Per the issue's regression requirement, these tests pin:
over-limit passwords (73-byte ASCII and multibyte) are rejected with 422 on
register and accept-invite; the 72-byte boundary itself (ASCII and multibyte)
still registers and logs in; and normal passwords still register/log in.
"""
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.core.database import engine
from app.main import app
from app.models import Base

BASE = "/api/v1"
NORMAL_PASSWORD = "supersecret1"  # 12 bytes — the everyday case


@pytest_asyncio.fixture
async def client():
    """Fresh schema + ASGI client that renders handler crashes as HTTP 500.

    ``raise_app_exceptions=False`` (the pattern ``test_issue94`` uses) is the
    point of shadowing conftest's ``client`` here: pre-fix, an over-limit
    password escaped ``hash_password`` as a ``ValueError`` through the default
    transport; with this setting it surfaces as the 500 response the bug
    produced in production, so the assertions below fail on status codes
    instead of tearing the test down.
    """
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


def _register_payload(email: str, password: str) -> dict:
    return {
        "email": email,
        "password": password,
        "full_name": "Byte Limit",
        "org_name": "Byte Limit Workspace",
    }


def _anonymous_client() -> AsyncClient:
    """Unauthenticated client (the new-user accept-invite path)."""
    return AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://testserver",
    )


async def _owner_with_invite(client: AsyncClient, invited_email: str) -> str:
    """Register the org owner on ``client`` and invite ``invited_email``.

    Returns the pending invite's token.
    """
    reg = await client.post(
        f"{BASE}/auth/register",
        json=_register_payload("owner@test.io", NORMAL_PASSWORD),
    )
    assert reg.status_code == 201, reg.text
    client.headers["Authorization"] = f"Bearer {reg.json()['access_token']}"
    created = await client.post(
        f"{BASE}/orgs/invites", json={"email": invited_email, "role": "member"}
    )
    assert created.status_code == 201, created.text
    return created.json()["token"]


# --- /auth/register: over-limit passwords are 422, not 500 ------------------


async def test_register_rejects_73_byte_ascii_password(client):
    """73 ASCII characters = 73 bytes: one byte past bcrypt's limit."""
    resp = await client.post(
        f"{BASE}/auth/register", json=_register_payload("long@test.io", "a" * 73)
    )
    assert resp.status_code == 422, resp.text


async def test_register_rejects_multibyte_passwords_over_72_bytes(client):
    """Multibyte passwords past the byte limit, in two encodings.

    40 ``é`` characters are the issue's exact shape (40 chars — schema-legal
    under ``max_length=128`` — but 80 UTF-8 bytes); 25 ``中`` characters are
    3-byte UTF-8 (75 bytes). Both 500'd pre-fix.
    """
    for label, password in (("é x40 (80 bytes)", "é" * 40), ("中 x25 (75 bytes)", "中" * 25)):
        resp = await client.post(
            f"{BASE}/auth/register", json=_register_payload("mb@test.io", password)
        )
        assert resp.status_code == 422, (label, resp.status_code, resp.text)


# --- The 72-byte boundary itself still works --------------------------------


async def test_register_accepts_exactly_72_ascii_bytes_and_login_round_trips(client):
    """The limit is inclusive: 72 bytes hashes, and the account can log in."""
    resp = await client.post(
        f"{BASE}/auth/register", json=_register_payload("edge@test.io", "a" * 72)
    )
    assert resp.status_code == 201, resp.text
    login = await client.post(
        f"{BASE}/auth/login", json={"email": "edge@test.io", "password": "a" * 72}
    )
    assert login.status_code == 200, login.text


async def test_register_accepts_exactly_72_multibyte_bytes_and_login_round_trips(client):
    """36 ``é`` characters = 72 bytes exactly; the bound is on bytes, not chars."""
    resp = await client.post(
        f"{BASE}/auth/register", json=_register_payload("mbedge@test.io", "é" * 36)
    )
    assert resp.status_code == 201, resp.text
    login = await client.post(
        f"{BASE}/auth/login", json={"email": "mbedge@test.io", "password": "é" * 36}
    )
    assert login.status_code == 200, login.text


# --- /auth/accept-invite (new-user path) gets the same bound ----------------


async def test_accept_invite_rejects_over_limit_passwords_without_consuming(client):
    """The new-user path hashes the password too, so it must 422 the same way.

    Rejection happens at the schema boundary — before the handler — so the
    invite must still be pending afterwards.
    """
    token = await _owner_with_invite(client, "newbie@test.io")
    async with _anonymous_client() as anon:
        for label, password in (
            ("73-byte ASCII", "a" * 73),
            ("80-byte multibyte", "é" * 40),
        ):
            resp = await anon.post(
                f"{BASE}/auth/accept-invite",
                json={"token": token, "password": password, "name": "New Bee"},
            )
            assert resp.status_code == 422, (label, resp.status_code, resp.text)
    members = await client.get(f"{BASE}/orgs/members")
    assert members.status_code == 200, members.text
    pending = [i["email"] for i in members.json()["pending_invites"]]
    assert pending == ["newbie@test.io"]


async def test_accept_invite_normal_password_still_creates_account_and_logs_in(client):
    """The everyday invite flow is untouched by the new bound."""
    token = await _owner_with_invite(client, "newbie@test.io")
    async with _anonymous_client() as anon:
        resp = await anon.post(
            f"{BASE}/auth/accept-invite",
            json={"token": token, "password": NORMAL_PASSWORD, "name": "New Bee"},
        )
        assert resp.status_code == 200, resp.text
        pair = resp.json()
        assert pair["access_token"] and pair["refresh_token"]
    async with _anonymous_client() as login_client:
        login = await login_client.post(
            f"{BASE}/auth/login",
            json={"email": "newbie@test.io", "password": NORMAL_PASSWORD},
        )
        assert login.status_code == 200, login.text


# --- Login fails closed on over-limit passwords (pre-existing, pinned) ------


async def test_login_with_over_limit_password_fails_closed_not_500(client):
    """``LoginRequest`` carries no length bound by design: login must 401.

    ``verify_password`` catches bcrypt's ValueError and returns False, so an
    over-limit password presented against a real account fails closed with
    401 — never 500. The issue notes this side already fails closed; this
    pins it so the schema fix cannot regress it.
    """
    resp = await client.post(
        f"{BASE}/auth/register",
        json=_register_payload("closed@test.io", NORMAL_PASSWORD),
    )
    assert resp.status_code == 201, resp.text
    login = await client.post(
        f"{BASE}/auth/login", json={"email": "closed@test.io", "password": "a" * 73}
    )
    assert login.status_code == 401, login.text
