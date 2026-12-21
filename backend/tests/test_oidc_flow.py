"""End-to-end OIDC SSO flows against a fake IdP.

The fake IdP serves discovery/JWKS/token endpoints through an
``httpx.MockTransport`` injected at ``app.core.oidc._make_client`` and
signs ``id_token``s with a per-test RSA keypair. The callback flow is
driven through the real HTTP surface: authorize redirect -> parse
state/nonce -> POST callback -> linked identity / challenge / link
completion through ``POST /auth/oidc/link``.
"""

import base64
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.core import oidc as oidc_core
from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.core.totp import totp_code
from app.models import (
    Membership,
    OidcLoginFlow,
    OidcPendingLink,
    User,
    UserOidcIdentity,
)
from tests.conftest import REGISTER_PAYLOAD

BASE = "/api/v1"
AUTH_OIDC = f"{BASE}/auth/oidc"
PROVIDERS = f"{BASE}/oidc-providers"
ISSUER = "https://idp.example"
CLIENT_ID = "pulsegrid-client"
KID = "test-key-1"
EMAIL = REGISTER_PAYLOAD["email"]
PASSWORD = REGISTER_PAYLOAD["password"]


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


class FakeIdP:
    """Discovery/JWKS/token server with configurable id_token claims."""

    def __init__(self):
        self.private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        numbers = self.private_key.public_key().public_numbers()
        self.jwk = {
            "kty": "RSA",
            "kid": KID,
            "n": _b64url(numbers.n.to_bytes((numbers.n.bit_length() + 7) // 8, "big")),
            "e": _b64url(numbers.e.to_bytes((numbers.e.bit_length() + 7) // 8, "big")),
        }
        self.claim_overrides: dict = {}
        self.token_status = 200
        self.token_requests: list[dict] = []

    def _discovery(self):
        return {
            "issuer": ISSUER,
            "authorization_endpoint": f"{ISSUER}/authorize",
            "token_endpoint": f"{ISSUER}/token",
            "jwks_uri": f"{ISSUER}/jwks.json",
            "response_types_supported": ["code"],
            "grant_types_supported": ["authorization_code"],
            "scopes_supported": ["openid", "email", "profile"],
            "token_endpoint_auth_methods_supported": ["client_secret_basic"],
        }

    def _sign_id_token(self, claims: dict) -> str:
        return jwt.encode(claims, self.private_key, algorithm="RS256", headers={"kid": KID})

    def handler(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == f"{ISSUER}/.well-known/openid-configuration":
            return httpx.Response(200, json=self._discovery())
        if url == f"{ISSUER}/jwks.json":
            return httpx.Response(200, json={"keys": [self.jwk]})
        if url == f"{ISSUER}/token":
            form = parse_qs(request.content.decode("utf-8"))
            self.token_requests.append(form)
            if self.token_status != 200:
                return httpx.Response(self.token_status, json={"error": "down"})
            # The router forwards the nonce only implicitly: it verifies the
            # id_token against the flow's stored nonce hash. The fake IdP
            # does not know the nonce, so the caller sets it via
            # ``idp.claim_overrides["nonce"]`` before the callback.
            now = datetime.now(UTC)
            claims = {
                "iss": ISSUER,
                "aud": CLIENT_ID,
                "sub": "subject-123",
                "exp": now + timedelta(minutes=5),
                "iat": now,
                "email": EMAIL,
                "email_verified": True,
                "name": "Test Owner",
            }
            claims.update(self.claim_overrides)
            return httpx.Response(200, json={"id_token": self._sign_id_token(claims)})
        return httpx.Response(404, json={"error": "unknown"})


@pytest.fixture
def idp(monkeypatch):
    fake = FakeIdP()

    def _make_client(timeout: float):
        return httpx.AsyncClient(
            timeout=max(1.0, float(timeout)),
            follow_redirects=False,
            transport=httpx.MockTransport(fake.handler),
        )

    monkeypatch.setattr(oidc_core, "_make_client", _make_client)
    oidc_core.clear_discovery_cache()
    yield fake
    oidc_core.clear_discovery_cache()


async def _org(auth_client) -> dict:
    resp = await auth_client.get(f"{BASE}/orgs/current")
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _create_provider(auth_client, slug="corporate", **overrides):
    payload = {
        "slug": slug,
        "display_name": "Corporate IdP",
        "issuer_url": ISSUER,
        "client_id": CLIENT_ID,
        "client_secret": "initial-secret",
        "scopes": "email profile",
        **overrides,
    }
    resp = await auth_client.post(PROVIDERS, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _anonymous():
    from httpx import ASGITransport, AsyncClient

    from app.main import app

    return AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")


async def _authorize(client, org_slug: str, provider_slug: str = "corporate"):
    return await client.get(
        f"{AUTH_OIDC}/{org_slug}/{provider_slug}/authorize",
        follow_redirects=False,
    )


def _redirect_params(location: str) -> dict:
    assert location.startswith(f"{ISSUER}/authorize"), location
    return {key: values[0] for key, values in parse_qs(urlparse(location).query).items()}


async def _authorize_and_get_state(client, org_slug: str, idp: FakeIdP):
    """Authorize, then prime the fake IdP with the flow's nonce."""
    resp = await _authorize(client, org_slug)
    assert resp.status_code == 302, resp.text
    params = _redirect_params(resp.headers["location"])
    assert params["response_type"] == "code"
    assert params["code_challenge_method"] == "S256"
    assert params["code_challenge"]
    assert "nonce" in params and "state" in params
    idp.claim_overrides["nonce"] = params["nonce"]
    return params["state"]


async def _callback(client, state: str, code: str = "auth-code"):
    return await client.post(f"{AUTH_OIDC}/callback", json={"code": code, "state": state})


async def _seed_identity(user_id: int, provider_id: int, subject: str = "subject-123"):
    async with AsyncSessionLocal() as db:
        db.add(
            UserOidcIdentity(
                user_id=user_id,
                provider_id=provider_id,
                issuer=ISSUER,
                subject=subject,
                email_at_link=EMAIL,
            )
        )
        await db.commit()


async def _owner_id() -> int:
    async with AsyncSessionLocal() as db:
        from sqlalchemy import select

        return await db.scalar(select(User.id).where(User.email == EMAIL))


# --- Public listing -------------------------------------------------------------------


async def test_public_providers_lists_enabled_only(auth_client, idp):
    await _create_provider(auth_client, slug="corporate")
    legacy = await _create_provider(auth_client, slug="legacy")
    disabled = await auth_client.patch(
        f"{PROVIDERS}/{legacy['id']}", json={"enabled": False}
    )
    assert disabled.status_code == 200, disabled.text
    org = await _org(auth_client)
    async with await _anonymous() as anon:
        resp = await anon.get(
            f"{AUTH_OIDC}/providers", params={"org_slug": org["slug"]}
        )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert [entry["provider_slug"] for entry in body] == ["corporate"]
    assert body[0]["org_slug"] == org["slug"]


async def test_public_providers_unknown_org_is_404(client, auth_client, idp):
    resp = await client.get(f"{AUTH_OIDC}/providers", params={"org_slug": "no-such-org"})
    assert resp.status_code == 404, resp.text


# --- Authorize ---------------------------------------------------------------------------


async def test_authorize_stores_flow_with_hashes_only(client, auth_client, idp):
    await _create_provider(auth_client)
    org = await _org(auth_client)
    state = await _authorize_and_get_state(client, org["slug"], idp)
    async with AsyncSessionLocal() as db:
        from sqlalchemy import select

        flow = await db.scalar(select(OidcLoginFlow))
        assert flow is not None
        assert flow.state_hash == oidc_core.hash_token(state)
        assert flow.state_hash != state
        assert flow.consumed_at is None
        assert flow.code_verifier_encrypted != ""
        # Verifier is encrypted, not stored in clear.
        assert oidc_core.decrypt_pkce_verifier(flow.code_verifier_encrypted)


async def test_authorize_unknown_or_disabled_provider_is_indistinguishable_404(
    auth_client, idp
):
    disabled_one = await _create_provider(auth_client, slug="disabled-one")
    patched = await auth_client.patch(
        f"{PROVIDERS}/{disabled_one['id']}", json={"enabled": False}
    )
    assert patched.status_code == 200, patched.text
    org = await _org(auth_client)
    async with await _anonymous() as anon:
        unknown = await _authorize(anon, "no-such-org")
        assert unknown.status_code == 404, unknown.text
        disabled = await _authorize(anon, org["slug"], "disabled-one")
    assert disabled.status_code == 404, disabled.text
    assert unknown.json() == disabled.json()


# --- Callback: linked identity -------------------------------------------------------------


async def test_callback_linked_identity_returns_tokens(client, auth_client, idp):
    provider = await _create_provider(auth_client)
    await _seed_identity(await _owner_id(), provider["id"])
    org = await _org(auth_client)
    state = await _authorize_and_get_state(client, org["slug"], idp)
    resp = await _callback(client, state)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "authenticated"
    assert body["access_token"] and body["refresh_token"]
    # Access token is usable.
    me = await client.get(
        f"{BASE}/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"}
    )
    assert me.status_code == 200, me.text
    assert me.json()["user"]["email"] == EMAIL
    # PKCE verifier was actually sent to the token endpoint.
    assert idp.token_requests
    assert idp.token_requests[0]["code_verifier"]


async def test_callback_mfa_after_sso_when_totp_confirmed(client, auth_client, idp):
    provider = await _create_provider(auth_client)
    await _seed_identity(await _owner_id(), provider["id"])
    # Confirm TOTP enrollment on the owner.
    enroll = await auth_client.post(f"{BASE}/auth/mfa/enroll")
    assert enroll.status_code == 200, enroll.text
    secret = enroll.json()["secret"]
    confirm = await auth_client.post(
        f"{BASE}/auth/mfa/confirm", json={"code": totp_code(secret)}
    )
    assert confirm.status_code == 200, confirm.text

    org = await _org(auth_client)
    state = await _authorize_and_get_state(client, org["slug"], idp)
    resp = await _callback(client, state)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "login_challenge"
    assert body["challenge_token"]
    assert "access_token" not in body


# --- Callback: failure modes ----------------------------------------------------------------


async def test_callback_bad_state_is_401(client, auth_client, idp):
    await _create_provider(auth_client)
    resp = await _callback(client, "never-issued-state")
    assert resp.status_code == 401, resp.text


async def test_callback_state_is_single_use(client, auth_client, idp):
    provider = await _create_provider(auth_client)
    await _seed_identity(await _owner_id(), provider["id"])
    org = await _org(auth_client)
    state = await _authorize_and_get_state(client, org["slug"], idp)
    assert (await _callback(client, state)).status_code == 200
    replay = await _callback(client, state)
    assert replay.status_code == 401, replay.text


async def test_callback_expired_flow_is_401(client, auth_client, idp):
    await _create_provider(auth_client)
    org = await _org(auth_client)
    state = await _authorize_and_get_state(client, org["slug"], idp)
    async with AsyncSessionLocal() as db:
        from sqlalchemy import select

        flow = await db.scalar(select(OidcLoginFlow))
        flow.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await db.commit()
    resp = await _callback(client, state)
    assert resp.status_code == 401, resp.text


async def test_callback_token_exchange_failure_is_502(client, auth_client, idp):
    await _create_provider(auth_client)
    org = await _org(auth_client)
    state = await _authorize_and_get_state(client, org["slug"], idp)
    idp.token_status = 500
    resp = await _callback(client, state)
    assert resp.status_code == 502, resp.text


async def test_callback_wrong_nonce_is_401(client, auth_client, idp):
    await _create_provider(auth_client)
    org = await _org(auth_client)
    state = await _authorize_and_get_state(client, org["slug"], idp)
    # Corrupt the nonce the IdP will sign relative to the stored flow nonce.
    idp.claim_overrides["nonce"] = "a-different-nonce"
    resp = await _callback(client, state)
    assert resp.status_code == 401, resp.text


# --- Callback: account matching --------------------------------------------------------------


async def test_callback_unverified_email_is_never_linked(client, auth_client, idp):
    await _create_provider(auth_client)
    org = await _org(auth_client)
    idp.claim_overrides["email_verified"] = False
    state = await _authorize_and_get_state(client, org["slug"], idp)
    resp = await _callback(client, state)
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "unverified_email"
    async with AsyncSessionLocal() as db:
        from sqlalchemy import select

        assert await db.scalar(select(UserOidcIdentity)) is None
        assert await db.scalar(select(OidcPendingLink)) is None


async def test_callback_unknown_verified_email_is_no_account(client, auth_client, idp):
    await _create_provider(auth_client)
    org = await _org(auth_client)
    idp.claim_overrides["email"] = "stranger@test.io"
    state = await _authorize_and_get_state(client, org["slug"], idp)
    resp = await _callback(client, state)
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "no_account"


async def test_callback_link_required_then_authenticated_link_completes(
    client, auth_client, idp
):
    provider = await _create_provider(auth_client)
    org = await _org(auth_client)
    state = await _authorize_and_get_state(client, org["slug"], idp)
    resp = await _callback(client, state)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "link_required"
    assert body["link_token"] and body["expires_in"] > 0

    # Authenticated password session completes the link.
    link_resp = await auth_client.post(
        f"{AUTH_OIDC}/link", json={"link_token": body["link_token"]}
    )
    assert link_resp.status_code == 200, link_resp.text
    assert link_resp.json()["status"] == "linked"

    async with AsyncSessionLocal() as db:
        from sqlalchemy import select

        identity = await db.scalar(select(UserOidcIdentity))
        assert identity is not None
        assert identity.provider_id == provider["id"]
        assert identity.subject == "subject-123"

    # Reuse of the spent link token is 410.
    replay = await auth_client.post(
        f"{AUTH_OIDC}/link", json={"link_token": body["link_token"]}
    )
    assert replay.status_code == 410, replay.text


async def test_link_token_bound_to_claim_email(client, auth_client, idp):
    await _create_provider(auth_client)
    org = await _org(auth_client)
    async with await _anonymous() as anon:
        state = await _authorize_and_get_state(anon, org["slug"], idp)
        link_token = (await _callback(anon, state)).json()["link_token"]

    # A different (seeded member) user cannot complete the link.
    async with AsyncSessionLocal() as db:
        user = User(
            email="other-member@test.io",
            hashed_password=hash_password(PASSWORD),
            full_name="Other Member",
        )
        db.add(user)
        await db.flush()
        db.add(Membership(user_id=user.id, org_id=org["id"], role="member"))
        await db.commit()

    login = await client.post(
        f"{BASE}/auth/login",
        json={"email": "other-member@test.io", "password": PASSWORD},
    )
    assert login.status_code == 200, login.text
    resp = await client.post(
        f"{AUTH_OIDC}/link",
        json={"link_token": link_token},
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
    )
    assert resp.status_code == 403, resp.text


async def test_link_requires_authentication(auth_client, idp):
    await _create_provider(auth_client)
    org = await _org(auth_client)
    async with await _anonymous() as anon:
        state = await _authorize_and_get_state(anon, org["slug"], idp)
        link_token = (await _callback(anon, state)).json()["link_token"]
        resp = await anon.post(f"{AUTH_OIDC}/link", json={"link_token": link_token})
    assert resp.status_code == 401, resp.text


# --- Unlink ---------------------------------------------------------------------------------


async def test_list_and_unlink_identity(client, auth_client, idp):
    provider = await _create_provider(auth_client)
    await _seed_identity(await _owner_id(), provider["id"])

    listed = await auth_client.get(f"{AUTH_OIDC}/links")
    assert listed.status_code == 200, listed.text
    assert len(listed.json()) == 1
    assert listed.json()[0]["provider_slug"] == "corporate"
    assert listed.json()[0]["issuer"] == ISSUER

    deleted = await auth_client.delete(f"{AUTH_OIDC}/link/{provider['id']}")
    assert deleted.status_code == 204, deleted.text
    assert (await auth_client.get(f"{AUTH_OIDC}/links")).json() == []

    again = await auth_client.delete(f"{AUTH_OIDC}/link/{provider['id']}")
    assert again.status_code == 404, again.text


async def test_unlink_other_users_identity_is_404(client, auth_client, idp):
    provider = await _create_provider(auth_client)
    await _seed_identity(await _owner_id(), provider["id"])
    # A second user (own org) cannot unlink the owner's identity.
    resp = await client.post(
        f"{BASE}/auth/register",
        json={
            "email": "second@test.io",
            "password": PASSWORD,
            "full_name": "Second",
            "org_name": "Second Org",
        },
    )
    assert resp.status_code == 201, resp.text
    headers = {"Authorization": f"Bearer {resp.json()['access_token']}"}
    deleted = await client.delete(
        f"{AUTH_OIDC}/link/{provider['id']}", headers=headers
    )
    assert deleted.status_code == 404, deleted.text
    assert (await auth_client.get(f"{AUTH_OIDC}/links")).json() != []

