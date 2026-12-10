"""Issue #64: API keys must be a dedicated principal with explicit scopes.

Regression coverage: keys used to resolve to the org's first member
(owner), so a leaked key wielded full owner privileges (create/delete
monitors and other API keys, PATCH org, invite members), audit rows
were attributed to that human, and removing the first member silently
rebound every key to a different person.

Expected behaviour after the fix:
- Keys are created read-only by default (``scopes == ["read"]``).
- A read key can GET org resources but every mutation is 403.
- A write-scoped key (``["read", "write"]``) can perform member-level
  and writer-level resource mutations, but credential/team-admin
  endpoints (mint/revoke API keys, invites, org PATCH, probe agents,
  ``/auth/me``, personal saved searches, webhook secret reveal) stay
  human-JWT-only.
- Audit rows written under an API key have ``actor_user_id is None``.
- A key keeps working for its org even if the org's first member is
  removed (the org comes from the key, never from a membership).
- Unknown/empty scope lists are rejected with 422.
"""
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import AuditLog, Membership, Organization

MONITOR_PAYLOAD = {"name": "Key Monitor", "url": "https://example.com"}


async def _create_key(auth_client, name="CI key", scopes=None):
    payload = {"name": name}
    if scopes is not None:
        payload["scopes"] = scopes
    resp = await auth_client.post("/api/v1/api-keys", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _keyed_client(raw_key):
    client = AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    )
    client.headers["X-API-Key"] = raw_key
    return client


async def test_default_key_is_read_only_and_not_the_owner(auth_client):
    created = await _create_key(auth_client)
    assert created["scopes"] == ["read"]

    async with await _keyed_client(created["key"]) as keyed:
        # Reads work.
        monitors = await keyed.get("/api/v1/monitors")
        assert monitors.status_code == 200, monitors.text

        # /me must not hand back the owner's identity.
        me = await keyed.get("/api/v1/auth/me")
        assert me.status_code == 403, me.text

        # Mutations are denied (previously acted as the owner).
        create = await keyed.post("/api/v1/monitors", json=MONITOR_PAYLOAD)
        assert create.status_code == 403, create.text

        patch_org = await keyed.patch(
            "/api/v1/orgs/current", json={"name": "Pwned"}
        )
        assert patch_org.status_code == 403, patch_org.text

        invite = await keyed.post(
            "/api/v1/orgs/invites",
            json={"email": "victim@test.io", "role": "admin"},
        )
        assert invite.status_code == 403, invite.text

        mint = await keyed.post("/api/v1/api-keys", json={"name": "escape"})
        assert mint.status_code == 403, mint.text

        revoke = await keyed.delete(f"/api/v1/api-keys/{created['id']}")
        assert revoke.status_code == 403, revoke.text

    # The org was untouched and the key still exists.
    org = await auth_client.get("/api/v1/orgs/current")
    assert org.json()["name"] != "Pwned"
    listed = await auth_client.get("/api/v1/api-keys")
    assert [k["id"] for k in listed.json()] == [created["id"]]


async def test_write_scoped_key_writes_but_cannot_mint_credentials(auth_client):
    created = await _create_key(auth_client, scopes=["read", "write"])
    assert created["scopes"] == ["read", "write"]

    async with await _keyed_client(created["key"]) as keyed:
        # Resource mutations are allowed for an explicitly write-scoped key.
        create = await keyed.post("/api/v1/monitors", json=MONITOR_PAYLOAD)
        assert create.status_code == 201, create.text

        # Credential/team administration stays human-only even with write.
        mint = await keyed.post("/api/v1/api-keys", json={"name": "escape"})
        assert mint.status_code == 403, mint.text

        revoke = await keyed.delete(f"/api/v1/api-keys/{created['id']}")
        assert revoke.status_code == 403, revoke.text

        invite = await keyed.post(
            "/api/v1/orgs/invites",
            json={"email": "victim@test.io", "role": "admin"},
        )
        assert invite.status_code == 403, invite.text

        patch_org = await keyed.patch(
            "/api/v1/orgs/current", json={"name": "Pwned"}
        )
        assert patch_org.status_code == 403, patch_org.text

        agent = await keyed.post(
            "/api/v1/probe-agents", json={"name": "rogue agent"}
        )
        assert agent.status_code == 403, agent.text

        me = await keyed.get("/api/v1/auth/me")
        assert me.status_code == 403, me.text

    # Audit rows from the API-key request are not attributed to the owner.
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(AuditLog).where(AuditLog.action == "monitor.create")
            )
        ).all()
    assert rows, "expected a monitor.create audit row"
    assert all(row.actor_user_id is None for row in rows)


async def test_write_only_scope_still_reads(auth_client):
    # ``write`` implies ``read``: a write-only key must not be locked out
    # of safe methods entirely.
    created = await _create_key(auth_client, scopes=["write"])
    assert set(created["scopes"]) == {"read", "write"}

    async with await _keyed_client(created["key"]) as keyed:
        monitors = await keyed.get("/api/v1/monitors")
        assert monitors.status_code == 200, monitors.text


async def test_key_creation_rejects_unknown_and_empty_scopes(auth_client):
    bad = await auth_client.post(
        "/api/v1/api-keys", json={"name": "x", "scopes": ["root"]}
    )
    assert bad.status_code == 422, bad.text

    empty = await auth_client.post(
        "/api/v1/api-keys", json={"name": "x", "scopes": []}
    )
    assert empty.status_code == 422, empty.text


async def test_key_survives_removal_of_first_member(auth_client):
    created = await _create_key(auth_client)

    async with AsyncSessionLocal() as db:
        org = await db.scalar(select(Organization))
        assert org is not None
        await db.execute(
            delete(Membership).where(Membership.org_id == org.id)
        )
        await db.commit()

    async with await _keyed_client(created["key"]) as keyed:
        monitors = await keyed.get("/api/v1/monitors")
        assert monitors.status_code == 200, monitors.text


async def test_write_scoped_key_cannot_reveal_webhook_secret(auth_client):
    created = await _create_key(auth_client, scopes=["read", "write"])

    hook = await auth_client.post(
        "/api/v1/webhooks",
        json={
            "url": "https://example.com/hook",
            "name": "key-scope hook",
            "secret": "whsec_test-secret-value",
        },
    )
    assert hook.status_code == 201, hook.text
    hook_id = hook.json()["id"]

    # The human owner can still reveal the secret on demand.
    reveal = await auth_client.get(f"/api/v1/webhooks/{hook_id}/secret")
    assert reveal.status_code == 200, reveal.text
    assert reveal.json()["secret"] == "whsec_test-secret-value"

    # A write-scoped key must not harvest stored signing secrets.
    async with await _keyed_client(created["key"]) as keyed:
        denied = await keyed.get(f"/api/v1/webhooks/{hook_id}/secret")
        assert denied.status_code == 403, denied.text


async def test_api_key_cannot_use_personal_saved_searches(auth_client):
    created = await _create_key(auth_client, scopes=["read", "write"])

    async with await _keyed_client(created["key"]) as keyed:
        create = await keyed.post(
            "/api/v1/search/saved",
            json={"name": "mine", "query": "down"},
        )
        assert create.status_code == 403, create.text
