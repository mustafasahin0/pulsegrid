"""Incident comments API: CRUD, RBAC, soft-delete, pagination, isolation."""
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import AuditLog, Organization


async def _create_monitor(auth_client, name="Website"):
    resp = await auth_client.post(
        "/api/v1/monitors",
        json={"name": name, "url": "https://example.com", "monitor_type": "http"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_incident(auth_client, monitor_id, title="DB down", severity="major"):
    resp = await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor_id, "title": title, "severity": severity},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _register_extra_client(email, org_name):
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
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


async def _make_member(auth_client, email, name):
    resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": "member"}
    )
    assert resp.status_code == 201, resp.text
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    accept = await ac.post(
        "/api/v1/auth/accept-invite",
        json={"token": resp.json()["token"], "password": "teammatepass1", "name": name},
    )
    assert accept.status_code == 200, accept.text
    ac.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    me = await ac.get("/api/v1/auth/me")
    assert me.status_code == 200, me.text
    return ac, me.json()["user"]["id"]


async def _make_admin(auth_client, email, name):
    resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": "admin"}
    )
    assert resp.status_code == 201, resp.text
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    accept = await ac.post(
        "/api/v1/auth/accept-invite",
        json={"token": resp.json()["token"], "password": "teammatepass1", "name": name},
    )
    assert accept.status_code == 200, accept.text
    ac.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    return ac


async def _owner_id(auth_client):
    me = await auth_client.get("/api/v1/auth/me")
    return me.json()["user"]["id"]


async def _setup(auth_client):
    monitor = await _create_monitor(auth_client)
    incident = await _create_incident(auth_client, monitor["id"])
    return incident


async def _audit_actions(resource_type):
    async with AsyncSessionLocal() as db:
        org_id = await db.scalar(
            select(Organization.id).where(Organization.name == "Test Org")
        )
        rows = (
            await db.scalars(
                select(AuditLog.action)
                .where(AuditLog.resource_type == resource_type, AuditLog.org_id == org_id)
                .order_by(AuditLog.id)
            )
        ).all()
    return list(rows)


async def test_create_list_patch_delete_happy_path(auth_client):
    incident = await _setup(auth_client)
    owner_id = await _owner_id(auth_client)
    url = f"/api/v1/incidents/{incident['id']}/comments"
    resp = await auth_client.post(url, json={"body": "Investigating the DB now."})
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["author_id"] == owner_id
    assert data["body"] == "Investigating the DB now."
    assert data["mentioned_user_ids"] == []
    assert data["is_deleted"] is False
    assert data["edited_at"] is None

    listing = await auth_client.get(url)
    assert listing.status_code == 200, listing.text
    assert listing.json()["total"] == 1
    assert listing.json()["limit"] == 50
    assert listing.json()["offset"] == 0
    assert listing.json()["items"][0]["id"] == data["id"]

    patched = await auth_client.patch(
        f"{url}/{data['id']}", json={"body": "DB restarted; watching."}
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["body"] == "DB restarted; watching."
    assert patched.json()["edited_at"] is not None

    deleted = await auth_client.delete(f"{url}/{data['id']}")
    assert deleted.status_code == 204, deleted.text
    listing = await auth_client.get(url)
    item = listing.json()["items"][0]
    assert item["is_deleted"] is True
    assert item["body"] == ""
    assert item["mentioned_user_ids"] == []


async def test_validation_errors(auth_client):
    incident = await _setup(auth_client)
    url = f"/api/v1/incidents/{incident['id']}/comments"
    assert (await auth_client.post(url, json={"body": ""})).status_code == 422
    assert (await auth_client.post(url, json={"body": "   "})).status_code == 422
    assert (await auth_client.post(url, json={"body": "x" * 4001})).status_code == 422
    created = await auth_client.post(url, json={"body": "ok"})
    cid = created.json()["id"]
    await auth_client.delete(f"{url}/{cid}")
    assert (await auth_client.patch(f"{url}/{cid}", json={"body": "revive"})).status_code == 404
    assert (await auth_client.delete(f"{url}/{cid}")).status_code == 404


async def test_pagination_and_order(auth_client):
    incident = await _setup(auth_client)
    url = f"/api/v1/incidents/{incident['id']}/comments"
    for i in range(3):
        assert (await auth_client.post(url, json={"body": f"c{i}"})).status_code == 201
    page1 = await auth_client.get(url, params={"limit": 2, "offset": 0})
    assert [c["body"] for c in page1.json()["items"]] == ["c0", "c1"]
    assert page1.json()["total"] == 3
    page2 = await auth_client.get(url, params={"limit": 2, "offset": 2})
    assert [c["body"] for c in page2.json()["items"]] == ["c2"]


async def test_member_read_only_and_anonymous(auth_client):
    incident = await _setup(auth_client)
    url = f"/api/v1/incidents/{incident['id']}/comments"
    member, _ = await _make_member(auth_client, "member@test.io", "Member One")
    assert (await member.post(url, json={"body": "hi"})).status_code == 403
    assert (await member.get(url)).status_code == 200
    anon = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    assert (await anon.get(url)).status_code == 401
    assert (await anon.post(url, json={"body": "hi"})).status_code == 401


async def test_author_only_edit_admin_delete_rules(auth_client):
    incident = await _setup(auth_client)
    url = f"/api/v1/incidents/{incident['id']}/comments"
    admin = await _make_admin(auth_client, "admin@test.io", "Admin One")
    created = await auth_client.post(url, json={"body": "owner comment"})
    cid = created.json()["id"]
    assert (await admin.patch(f"{url}/{cid}", json={"body": "edited"})).status_code == 403
    assert (await admin.delete(f"{url}/{cid}")).status_code == 403
    assert (await auth_client.delete(f"{url}/{cid}")).status_code == 204

    created2 = await auth_client.post(url, json={"body": "second"})
    cid2 = created2.json()["id"]
    member, _ = await _make_member(auth_client, "member2@test.io", "Member Two")
    assert (await member.patch(f"{url}/{cid2}", json={"body": "x"})).status_code == 403
    assert (await member.delete(f"{url}/{cid2}")).status_code == 403


async def test_owner_can_delete_admin_comment(auth_client):
    incident = await _setup(auth_client)
    url = f"/api/v1/incidents/{incident['id']}/comments"
    admin = await _make_admin(auth_client, "admin2@test.io", "Admin Two")
    created = await admin.post(url, json={"body": "admin note"})
    assert created.status_code == 201, created.text
    assert (await auth_client.delete(f"{url}/{created.json()['id']}")).status_code == 204


async def test_api_key_read_only_and_human_only_write(auth_client):
    incident = await _setup(auth_client)
    url = f"/api/v1/incidents/{incident['id']}/comments"
    for scopes in (["read"], ["read", "write"]):
        resp = await auth_client.post("/api/v1/api-keys", json={"name": f"k-{scopes[0]}", "scopes": scopes})
        assert resp.status_code == 201, resp.text
        keyed = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
        keyed.headers["X-API-Key"] = resp.json()["key"]
        assert (await keyed.get(url)).status_code == 200
        assert (await keyed.post(url, json={"body": "key post"})).status_code == 403


async def test_cross_tenant_isolation(auth_client):
    incident = await _setup(auth_client)
    url = f"/api/v1/incidents/{incident['id']}/comments"
    created = await auth_client.post(url, json={"body": "secret"})
    cid = created.json()["id"]
    other = await _register_extra_client("other@test.io", "Other Org")
    assert (await other.get(url)).status_code == 404
    assert (await other.post(url, json={"body": "x"})).status_code == 404
    assert (await other.patch(f"{url}/{cid}", json={"body": "x"})).status_code == 404
    assert (await other.delete(f"{url}/{cid}")).status_code == 404


async def test_comment_under_wrong_incident_404(auth_client):
    monitor = await _create_monitor(auth_client)
    inc1 = await _create_incident(auth_client, monitor["id"], "First")
    inc2 = await _create_incident(auth_client, monitor["id"], "Second")
    created = await auth_client.post(
        f"/api/v1/incidents/{inc1['id']}/comments", json={"body": "on first"}
    )
    cid = created.json()["id"]
    assert (
        await auth_client.patch(
            f"/api/v1/incidents/{inc2['id']}/comments/{cid}", json={"body": "x"}
        )
    ).status_code == 404
    assert (
        await auth_client.delete(f"/api/v1/incidents/{inc2['id']}/comments/{cid}")
    ).status_code == 404
    assert (await auth_client.get("/api/v1/incidents/99999/comments")).status_code == 404


async def test_audit_actions_recorded(auth_client):
    incident = await _setup(auth_client)
    url = f"/api/v1/incidents/{incident['id']}/comments"
    created = await auth_client.post(url, json={"body": "audit me"})
    cid = created.json()["id"]
    await auth_client.patch(f"{url}/{cid}", json={"body": "audit me v2"})
    await auth_client.delete(f"{url}/{cid}")
    assert await _audit_actions("incident_comment") == [
        "incident_comment.create",
        "incident_comment.edit",
        "incident_comment.delete",
    ]
