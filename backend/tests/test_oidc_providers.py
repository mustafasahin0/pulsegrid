"""Admin provider CRUD for OIDC SSO: RBAC, tenant isolation, show-once
secrets, sentinel rejection, and the discovery test endpoint."""

import httpx
import pytest

from app.core import oidc as oidc_core
from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.models import Membership, OidcProvider, User

BASE = "/api/v1"
PROVIDERS = f"{BASE}/oidc-providers"
ISSUER = "https://idp.example"

CREATE_PAYLOAD = {
    "slug": "corporate",
    "display_name": "Corporate IdP",
    "issuer_url": ISSUER,
    "client_id": "pulsegrid-client",
    "client_secret": "initial-secret",
    "scopes": "email profile",
}


def _install_transport(monkeypatch, handler):
    def _make_client(timeout: float):
        return httpx.AsyncClient(
            timeout=max(1.0, float(timeout)),
            follow_redirects=False,
            transport=httpx.MockTransport(handler),
        )

    monkeypatch.setattr(oidc_core, "_make_client", _make_client)


async def _create(auth_client, **overrides):
    payload = {**CREATE_PAYLOAD, **overrides}
    resp = await auth_client.post(PROVIDERS, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _seed_member(org_id: int, email: str = "member@test.io", password: str = "supersecret1"):
    async with AsyncSessionLocal() as db:
        user = User(email=email, hashed_password=hash_password(password), full_name="Org Member")
        db.add(user)
        await db.flush()
        db.add(Membership(user_id=user.id, org_id=org_id, role="member"))
        await db.commit()
        return user.id


async def _login_as(client, email: str, password: str = "supersecret1"):
    resp = await client.post(
        f"{BASE}/auth/login", json={"email": email, "password": password}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


async def _org_id(auth_client) -> int:
    resp = await auth_client.get(f"{BASE}/orgs/current")
    assert resp.status_code == 200, resp.text
    return resp.json()["id"]


# --- Create / reads ------------------------------------------------------------------


async def test_create_shows_secret_once_and_reads_hide_it(auth_client):
    created = await _create(auth_client)
    assert created["client_secret"] == "initial-secret"
    assert created["has_client_secret"] is True
    assert created["slug"] == "corporate"
    # scopes always include openid, forced first
    assert created["scopes"].split()[0] == "openid"

    provider_id = created["id"]
    got = await auth_client.get(f"{PROVIDERS}/{provider_id}")
    assert got.status_code == 200, got.text
    assert "client_secret" not in got.json()
    assert got.json()["has_client_secret"] is True

    listed = await auth_client.get(PROVIDERS)
    assert listed.status_code == 200, listed.text
    assert listed.json()["total"] == 1
    assert "client_secret" not in listed.json()["items"][0]


async def test_create_stores_secret_encrypted(auth_client):
    created = await _create(auth_client)
    async with AsyncSessionLocal() as db:
        row = await db.get(OidcProvider, created["id"])
        assert row.client_secret_encrypted != "initial-secret"
        assert oidc_core.decrypt_client_secret(row.client_secret_encrypted) == "initial-secret"


async def test_create_rejects_http_issuer(auth_client):
    resp = await auth_client.post(
        PROVIDERS, json={**CREATE_PAYLOAD, "issuer_url": "http://idp.example"}
    )
    assert resp.status_code == 422, resp.text


async def test_create_duplicate_slug_conflicts(auth_client):
    await _create(auth_client)
    resp = await auth_client.post(PROVIDERS, json=CREATE_PAYLOAD)
    assert resp.status_code == 409, resp.text


async def test_unauthenticated_create_is_rejected(client):
    resp = await client.post(PROVIDERS, json=CREATE_PAYLOAD)
    assert resp.status_code == 401, resp.text


# --- Update --------------------------------------------------------------------------


async def test_update_without_secret_keeps_stored_secret(auth_client):
    created = await _create(auth_client)
    resp = await auth_client.patch(
        f"{PROVIDERS}/{created['id']}", json={"display_name": "Renamed"}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["display_name"] == "Renamed"
    async with AsyncSessionLocal() as db:
        row = await db.get(OidcProvider, created["id"])
        assert oidc_core.decrypt_client_secret(row.client_secret_encrypted) == "initial-secret"


async def test_update_rotates_secret_without_echoing_it(auth_client):
    created = await _create(auth_client)
    resp = await auth_client.patch(
        f"{PROVIDERS}/{created['id']}", json={"client_secret": "rotated-secret"}
    )
    assert resp.status_code == 200, resp.text
    assert "client_secret" not in resp.json()
    async with AsyncSessionLocal() as db:
        row = await db.get(OidcProvider, created["id"])
        assert oidc_core.decrypt_client_secret(row.client_secret_encrypted) == "rotated-secret"


async def test_update_rejects_redacted_placeholder_secret(auth_client):
    created = await _create(auth_client)
    resp = await auth_client.patch(
        f"{PROVIDERS}/{created['id']}", json={"client_secret": "********"}
    )
    assert resp.status_code == 422, resp.text


async def test_update_rejects_http_issuer(auth_client):
    created = await _create(auth_client)
    resp = await auth_client.patch(
        f"{PROVIDERS}/{created['id']}", json={"issuer_url": "http://idp.example"}
    )
    assert resp.status_code == 422, resp.text


# --- Delete ----------------------------------------------------------------------------


async def test_delete_provider(auth_client):
    created = await _create(auth_client)
    resp = await auth_client.delete(f"{PROVIDERS}/{created['id']}")
    assert resp.status_code == 204, resp.text
    assert (await auth_client.get(f"{PROVIDERS}/{created['id']}")).status_code == 404


# --- RBAC / tenancy ----------------------------------------------------------------------


async def test_member_cannot_administer_providers(client, auth_client):
    org_id = await _org_id(auth_client)
    await _seed_member(org_id)
    member_token = await _login_as(client, "member@test.io")
    member_headers = {"Authorization": f"Bearer {member_token}"}

    assert (await client.get(PROVIDERS, headers=member_headers)).status_code == 403
    assert (
        await client.post(PROVIDERS, json=CREATE_PAYLOAD, headers=member_headers)
    ).status_code == 403


async def test_other_org_cannot_read_or_delete_provider(client, auth_client):
    created = await _create(auth_client)
    # Register a second user -> second org.
    resp = await client.post(
        f"{BASE}/auth/register",
        json={
            "email": "other@test.io",
            "password": "supersecret1",
            "full_name": "Other Owner",
            "org_name": "Other Org",
        },
    )
    assert resp.status_code == 201, resp.text
    other_headers = {"Authorization": f"Bearer {resp.json()['access_token']}"}

    assert (
        await client.get(f"{PROVIDERS}/{created['id']}", headers=other_headers)
    ).status_code == 404
    assert (
        await client.delete(f"{PROVIDERS}/{created['id']}", headers=other_headers)
    ).status_code == 404
    listed = await client.get(PROVIDERS, headers=other_headers)
    assert listed.status_code == 200, listed.text
    assert listed.json()["total"] == 0


# --- Test endpoint -------------------------------------------------------------------------


def _discovery_doc():
    return {
        "issuer": ISSUER,
        "authorization_endpoint": f"{ISSUER}/authorize",
        "token_endpoint": f"{ISSUER}/token",
        "jwks_uri": f"{ISSUER}/jwks.json",
        "response_types_supported": ["code"],
    }


async def test_provider_test_success_sets_discovery_verified_at(auth_client, monkeypatch):
    _install_transport(monkeypatch, lambda request: httpx.Response(200, json=_discovery_doc()))
    created = await _create(auth_client)
    resp = await auth_client.post(f"{PROVIDERS}/{created['id']}/test")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["ok"] is True
    assert body["issuer"] == ISSUER
    assert body["discovery_verified_at"] is not None

    async with AsyncSessionLocal() as db:
        row = await db.get(OidcProvider, created["id"])
        assert row.discovery_verified_at is not None


async def test_provider_test_failure_returns_sanitized_error(auth_client, monkeypatch):
    _install_transport(monkeypatch, lambda request: httpx.Response(503, text="boom"))
    created = await _create(auth_client)
    resp = await auth_client.post(f"{PROVIDERS}/{created['id']}/test")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["ok"] is False
    assert body["error"] == "discovery_unreachable"
    assert body["issuer"] is None
    assert "boom" not in resp.text  # upstream body must not leak

    async with AsyncSessionLocal() as db:
        row = await db.get(OidcProvider, created["id"])
        assert row.discovery_verified_at is None


@pytest.fixture(autouse=True)
def _clear_discovery_cache():
    oidc_core.clear_discovery_cache()
    yield
    oidc_core.clear_discovery_cache()
