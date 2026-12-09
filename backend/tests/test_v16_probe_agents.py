"""V16.1: probe agent registry & token auth.

Covers the token-once semantics (raw ``pg_agent_...`` token returned
only at creation, only its SHA-256 hash + prefix stored), CRUD with
owner/admin RBAC (member read-only, mirroring api keys), computed
``is_online``, agent-token heartbeat stamping ``last_seen_at``,
401s for unknown/inactive agent tokens, foreign-org isolation (404
on user CRUD, org-scoped list), anonymous 401s, and audit logging.
"""
from datetime import UTC, datetime, timedelta

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.security import hash_probe_agent_token
from app.main import app
from app.models import ProbeAgent

AGENTS = "/api/v1/probe-agents"


# --- Helpers ---------------------------------------------------------------------


def _anon_client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")


async def _register_extra_client(email: str, org_name: str) -> AsyncClient:
    ac = _anon_client()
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


async def _make_teammate(auth_client, email: str, role: str = "member") -> AsyncClient:
    resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": role}
    )
    assert resp.status_code == 201, resp.text
    ac = _anon_client()
    accept = await ac.post(
        "/api/v1/auth/accept-invite",
        json={"token": resp.json()["token"], "password": "teammatepass1", "name": "T"},
    )
    assert accept.status_code == 200, accept.text
    ac.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    return ac


async def _create_agent(auth_client, name: str = "Office runner") -> dict:
    resp = await auth_client.post(AGENTS, json={"name": name})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _agent_client(token: str) -> AsyncClient:
    ac = _anon_client()
    ac.headers["X-Agent-Token"] = token
    return ac


async def _heartbeat(token: str):
    async with await _agent_client(token) as ac:
        return await ac.post(f"{AGENTS}/me/heartbeat")


async def _listed(auth_client, agent_id: int) -> dict:
    resp = await auth_client.get(AGENTS)
    assert resp.status_code == 200, resp.text
    return next(a for a in resp.json() if a["id"] == agent_id)


# --- Create / token-once semantics -------------------------------------------------


async def test_create_shows_token_once_and_stores_only_hash(auth_client):
    created = await _create_agent(auth_client)
    raw_token = created["token"]
    assert raw_token.startswith("pg_agent_")
    assert created["name"] == "Office runner"
    assert created["org_id"] > 0
    assert created["is_active"] is True
    assert created["is_online"] is False  # never seen yet
    assert created["last_seen_at"] is None
    assert created["created_by_user_id"] is not None
    # No hash material in any response.
    assert "hashed_token" not in created

    # DB row: hash + prefix only, raw token nowhere.
    async with AsyncSessionLocal() as db:
        row = await db.get(ProbeAgent, created["id"])
        assert row is not None
        assert row.hashed_token == hash_probe_agent_token(raw_token)
        assert len(row.hashed_token) == 64
        assert row.token_prefix and raw_token.startswith(row.token_prefix)
        assert raw_token not in row.hashed_token
        assert raw_token not in row.token_prefix
        assert raw_token != row.name

    # List: prefix hint only, never the raw token or the hash.
    listed = await auth_client.get(AGENTS)
    assert listed.status_code == 200
    entries = listed.json()
    assert len(entries) == 1
    assert entries[0]["token_prefix"] == created["token_prefix"]
    assert "token" not in entries[0]
    assert "hashed_token" not in entries[0]
    assert raw_token not in listed.text
    assert hash_probe_agent_token(raw_token) not in listed.text


async def test_create_validation_rejects_empty_name(auth_client):
    resp = await auth_client.post(AGENTS, json={"name": ""})
    assert resp.status_code == 422
    resp = await auth_client.post(AGENTS, json={})
    assert resp.status_code == 422


# --- Heartbeat / agent auth ---------------------------------------------------------


async def test_heartbeat_stamps_last_seen_and_agent_comes_online(auth_client):
    created = await _create_agent(auth_client)
    resp = await _heartbeat(created["token"])
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"agent_id": created["id"], "ok": True}

    listed = await _listed(auth_client, created["id"])
    assert listed["last_seen_at"] is not None
    assert listed["is_online"] is True

    # Backdate last_seen beyond the 120s window -> offline again.
    async with AsyncSessionLocal() as db:
        row = await db.get(ProbeAgent, created["id"])
        row.last_seen_at = datetime.now(UTC) - timedelta(seconds=121)
        await db.commit()
    stale = await _listed(auth_client, created["id"])
    assert stale["is_online"] is False


async def test_heartbeat_unknown_or_bad_token_401(auth_client):
    await _create_agent(auth_client)
    assert (await _heartbeat("pg_agent_totally-invalid")).status_code == 401
    assert (await _heartbeat("not-a-token")).status_code == 401
    # No header at all.
    async with _anon_client() as anon:
        assert (await anon.post(f"{AGENTS}/me/heartbeat")).status_code == 401


async def test_inactive_agent_token_401(auth_client):
    created = await _create_agent(auth_client)
    assert (await _heartbeat(created["token"])).status_code == 200

    patched = await auth_client.patch(
        f"{AGENTS}/{created['id']}", json={"is_active": False}
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["is_active"] is False
    assert patched.json()["is_online"] is False

    assert (await _heartbeat(created["token"])).status_code == 401

    # Re-enabling restores agent auth.
    patched = await auth_client.patch(
        f"{AGENTS}/{created['id']}", json={"is_active": True}
    )
    assert patched.status_code == 200
    assert (await _heartbeat(created["token"])).status_code == 200


# --- Update / delete -------------------------------------------------------------------


async def test_patch_rename_and_delete(auth_client):
    created = await _create_agent(auth_client)

    renamed = await auth_client.patch(
        f"{AGENTS}/{created['id']}", json={"name": "Datacenter runner"}
    )
    assert renamed.status_code == 200, renamed.text
    body = renamed.json()
    assert body["name"] == "Datacenter runner"
    assert body["is_active"] is True  # untouched fields stay
    assert "token" not in body and "hashed_token" not in body

    # Empty PATCH is a no-op 200.
    noop = await auth_client.patch(f"{AGENTS}/{created['id']}", json={})
    assert noop.status_code == 200
    assert noop.json()["name"] == "Datacenter runner"

    deleted = await auth_client.delete(f"{AGENTS}/{created['id']}")
    assert deleted.status_code == 204, deleted.text
    assert (await auth_client.get(AGENTS)).json() == []

    # The deleted agent's token no longer authenticates.
    assert (await _heartbeat(created["token"])).status_code == 401

    # Deleting again / missing -> 404.
    assert (await auth_client.delete(f"{AGENTS}/{created['id']}")).status_code == 404
    assert (await auth_client.delete(f"{AGENTS}/99999")).status_code == 404
    assert (
        await auth_client.patch(f"{AGENTS}/99999", json={"name": "x"})
    ).status_code == 404


# --- RBAC: member is read-only (api_keys convention) ----------------------------------


async def test_member_read_only(auth_client):
    created = await _create_agent(auth_client)
    member = await _make_teammate(auth_client, "member161@test.io")

    # Members may list (and see online/last-seen state)…
    listed = await member.get(AGENTS)
    assert listed.status_code == 200, listed.text
    assert [a["id"] for a in listed.json()] == [created["id"]]

    # …but cannot create, rename/disable, or delete.
    assert (await member.post(AGENTS, json={"name": "Nope"})).status_code == 403
    assert (
        await member.patch(f"{AGENTS}/{created['id']}", json={"name": "Nope"})
    ).status_code == 403
    assert (
        await member.patch(
            f"{AGENTS}/{created['id']}", json={"is_active": False}
        )
    ).status_code == 403
    assert (await member.delete(f"{AGENTS}/{created['id']}")).status_code == 403

    # The agent is untouched and its token still works.
    assert (await _listed(auth_client, created["id"]))["name"] == "Office runner"
    assert (await _heartbeat(created["token"])).status_code == 200


async def test_admin_may_manage_agents(auth_client):
    admin = await _make_teammate(auth_client, "admin161@test.io", role="admin")
    created = await _create_agent(admin, name="Admin runner")
    assert created["token"].startswith("pg_agent_")

    patched = await admin.patch(
        f"{AGENTS}/{created['id']}", json={"name": "Renamed by admin"}
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["name"] == "Renamed by admin"
    assert (await admin.delete(f"{AGENTS}/{created['id']}")).status_code == 204


# --- Isolation & anonymous --------------------------------------------------------------


async def test_foreign_org_isolated(auth_client):
    created = await _create_agent(auth_client)
    other = await _register_extra_client("v161-foreign@test.io", "V161 Foreign")

    # Foreign org sees an empty registry.
    assert (await other.get(AGENTS)).json() == []

    # Foreign CRUD on the owner's agent is 404 (never 403/leaked).
    assert (
        await other.patch(f"{AGENTS}/{created['id']}", json={"name": "Hijack"})
    ).status_code == 404
    assert (await other.delete(f"{AGENTS}/{created['id']}")).status_code == 404

    # Owner's agent is unaffected; its token still heartbeats.
    assert (await _heartbeat(created["token"])).status_code == 200
    assert (await _listed(auth_client, created["id"]))["name"] == "Office runner"


async def test_anonymous_401(auth_client):
    created = await _create_agent(auth_client)
    async with _anon_client() as anon:
        assert (await anon.get(AGENTS)).status_code == 401
        assert (await anon.post(AGENTS, json={"name": "x"})).status_code == 401
        assert (
            await anon.patch(f"{AGENTS}/{created['id']}", json={"name": "x"})
        ).status_code == 401
        assert (await anon.delete(f"{AGENTS}/{created['id']}")).status_code == 401


# --- Audit logging -----------------------------------------------------------------------


async def test_mutations_are_audit_logged_without_token(auth_client):
    created = await _create_agent(auth_client)
    await auth_client.patch(f"{AGENTS}/{created['id']}", json={"is_active": False})
    await auth_client.delete(f"{AGENTS}/{created['id']}")

    resp = await auth_client.get(
        "/api/v1/audit-logs", params={"resource_type": "probe_agent", "limit": 100}
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    actions = [item["action"] for item in body["items"]]
    assert actions == [
        "probe_agent.delete",
        "probe_agent.update",
        "probe_agent.create",
    ]
    # Audit rows carry attribution + the agent id, never the token/hash.
    for item in body["items"]:
        assert item["resource_id"] == str(created["id"])
        assert item["actor_user_id"] is not None
        assert created["token"] not in str(item)
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(select(ProbeAgent))
        ).all()
        assert rows == []  # deleted for good


async def test_is_online_property_window():
    # Pure ORM property check: active && seen within 120s.
    now = datetime.now(UTC)
    fresh = ProbeAgent(
        org_id=1,
        name="x",
        token_prefix="pg_agent_x",
        hashed_token="0" * 64,
        is_active=True,
        last_seen_at=now - timedelta(seconds=119),
    )
    assert fresh.is_online is True
    fresh.last_seen_at = now - timedelta(seconds=121)
    assert fresh.is_online is False
    fresh.last_seen_at = now
    fresh.is_active = False
    assert fresh.is_online is False
    fresh.is_active = True
    fresh.last_seen_at = None
    assert fresh.is_online is False
