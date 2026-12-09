"""V6.2 tests: monitor groups, tags & bulk operations.

Covers:
- Group CRUD round trips (create / list / get / patch / delete), slug
  auto-derivation, explicit-slug uniqueness (409), validation 422s
  (bad color / slug / blank name / null slug / null color), org isolation
- Monitor membership: create/update with group_id (400 for unknown or
  other-org groups), tags round trip with strip + dedupe, PATCH group_id
  null ungroups, PATCH tags null rejected (422)
- GET /monitors filters: group_id (SQL) and tag (exact, Python), combined
- Group delete ungroups its monitors (explicit UPDATE — never deletes)
- Bulk actions: pause / resume / assign_group / add_tag (merge, no dupes)
  / delete, id dedupe, org-scoped 404s (no partial application), 422s
  (empty ids, assign_group without group_id, add_tag without tags)
- Audit trail (monitor_group.create/update/delete, monitor.bulk)
"""
import json

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import AuditLog, Monitor, Organization


# --- Helpers ---------------------------------------------------------------------
async def _create_group(auth_client, **overrides):
    payload = {"name": "Production APIs"}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/monitor-groups", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_monitor(auth_client, name: str = "API Server", **overrides):
    payload = {"name": name, "url": "https://example.com", "monitor_type": "http"}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/monitors", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _register_extra_client(email: str, org_name: str) -> AsyncClient:
    """A second authenticated client (different user/org) for isolation tests."""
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


async def _raise_monitor_limit(auth_client, n: int = 10) -> None:
    """Free plan caps at 3 monitors — bulk tests need more headroom.

    Direct DB write (#61): plan/quota are no longer tenant-writable via
    PATCH /orgs/current, so tests raise the limit the way billing would.
    """
    org_id = (await auth_client.get("/api/v1/orgs/current")).json()["id"]
    async with AsyncSessionLocal() as db:
        org = await db.get(Organization, org_id)
        org.plan = "pro"
        org.max_monitors = n
        await db.commit()


# --- Group CRUD ---------------------------------------------------------------------
async def test_group_crud_round_trip(auth_client):
    created = await _create_group(auth_client, description="Everything customer-facing")
    assert created["name"] == "Production APIs"
    # Slug auto-derived from the name; color defaults to brand blue.
    assert created["slug"] == "production-apis"
    assert created["color"] == "#3b82f6"
    assert created["description"] == "Everything customer-facing"
    assert created["org_id"] > 0
    assert created["created_at"]

    listed = (await auth_client.get("/api/v1/monitor-groups")).json()
    assert [row["id"] for row in listed] == [created["id"]]

    fetched = await auth_client.get(f"/api/v1/monitor-groups/{created['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["slug"] == "production-apis"

    patched = await auth_client.patch(
        f"/api/v1/monitor-groups/{created['id']}",
        json={"name": "Prod", "description": None, "color": "#ef4444"},
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["name"] == "Prod"
    assert body["description"] is None
    assert body["color"] == "#ef4444"
    # Slug untouched by the patch.
    assert body["slug"] == "production-apis"

    assert (
        await auth_client.delete(f"/api/v1/monitor-groups/{created['id']}")
    ).status_code == 204
    gone = await auth_client.get(f"/api/v1/monitor-groups/{created['id']}")
    assert gone.status_code == 404
    assert gone.json()["detail"] == "Monitor group not found"


async def test_group_list_ordered_by_name(auth_client):
    await _create_group(auth_client, name="Zeta Infra")
    await _create_group(auth_client, name="Alpha Web")
    listed = (await auth_client.get("/api/v1/monitor-groups")).json()
    assert [row["name"] for row in listed] == ["Alpha Web", "Zeta Infra"]


async def test_group_slug_explicit_and_unique_per_org(auth_client):
    first = await _create_group(auth_client, name="Core", slug="core-services")
    assert first["slug"] == "core-services"

    clash = await auth_client.post(
        "/api/v1/monitor-groups", json={"name": "Core Two", "slug": "core-services"}
    )
    assert clash.status_code == 409
    assert clash.json()["detail"] == "Slug already in use"

    # Patching to another group's slug also 409s; to its own slug is fine.
    second = await _create_group(auth_client, name="Edge", slug="edge")
    taken = await auth_client.patch(
        f"/api/v1/monitor-groups/{second['id']}", json={"slug": "core-services"}
    )
    assert taken.status_code == 409
    same = await auth_client.patch(
        f"/api/v1/monitor-groups/{second['id']}", json={"slug": "edge"}
    )
    assert same.status_code == 200, same.text

    # Uniqueness is scoped per org — another org may reuse the slug.
    other = await _register_extra_client("groups-other@test.io", "Other Org")
    theirs = await other.post(
        "/api/v1/monitor-groups", json={"name": "Core", "slug": "core-services"}
    )
    assert theirs.status_code == 201, theirs.text


async def test_group_validation(auth_client):
    bad_color = await auth_client.post(
        "/api/v1/monitor-groups", json={"name": "X", "color": "blue"}
    )
    assert bad_color.status_code == 422

    bad_slug = await auth_client.post(
        "/api/v1/monitor-groups", json={"name": "X", "slug": "Bad Slug!"}
    )
    assert bad_slug.status_code == 422

    empty_name = await auth_client.post(
        "/api/v1/monitor-groups", json={"name": ""}
    )
    assert empty_name.status_code == 422

    # A name with no alphanumeric characters derives an empty slug.
    undecipherable = await auth_client.post(
        "/api/v1/monitor-groups", json={"name": "!!!"}
    )
    assert undecipherable.status_code == 422
    assert "slug" in undecipherable.json()["detail"].lower()

    group = await _create_group(auth_client, name="Patchable")
    null_slug = await auth_client.patch(
        f"/api/v1/monitor-groups/{group['id']}", json={"slug": None}
    )
    assert null_slug.status_code == 422
    null_color = await auth_client.patch(
        f"/api/v1/monitor-groups/{group['id']}", json={"color": None}
    )
    assert null_color.status_code == 422


async def test_group_org_isolation(auth_client):
    group = await _create_group(auth_client)
    other = await _register_extra_client("groups-iso@test.io", "Iso Org")

    assert (await other.get("/api/v1/monitor-groups")).json() == []
    url = f"/api/v1/monitor-groups/{group['id']}"
    assert (await other.get(url)).status_code == 404
    assert (await other.patch(url, json={"name": "Nope"})).status_code == 404
    assert (await other.delete(url)).status_code == 404
    # The owner's group survives the other org's attempts.
    assert (await auth_client.get("/api/v1/monitor-groups")).json() != []


# --- Monitor membership & tags --------------------------------------------------------
async def test_monitor_create_update_group_and_tags(auth_client):
    group = await _create_group(auth_client)
    monitor = await _create_monitor(
        auth_client, "Tagged API", group_id=group["id"], tags=[" prod ", "api", "prod"]
    )
    assert monitor["group_id"] == group["id"]
    # Tags are stripped and deduped (first occurrence wins).
    assert monitor["tags"] == ["prod", "api"]

    # Unknown group → 400 (mirrors the escalation-policy check).
    unknown = await auth_client.post(
        "/api/v1/monitors",
        json={
            "name": "Bad Group",
            "url": "https://example.com",
            "monitor_type": "http",
            "group_id": 999999,
        },
    )
    assert unknown.status_code == 400
    assert unknown.json()["detail"] == "Monitor group not found"

    # Another org's group → also 400.
    other = await _register_extra_client("groups-xorg@test.io", "X Org")
    their_group = await _create_group(other, name="Theirs")
    cross = await auth_client.post(
        "/api/v1/monitors",
        json={
            "name": "Cross Org",
            "url": "https://example.com",
            "monitor_type": "http",
            "group_id": their_group["id"],
        },
    )
    assert cross.status_code == 400

    # Update: replace tags, move group, then ungroup with explicit null.
    patched = await auth_client.patch(
        f"/api/v1/monitors/{monitor['id']}",
        json={"tags": ["canary"], "group_id": None},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["tags"] == ["canary"]
    assert patched.json()["group_id"] is None

    # An empty tag list clears; explicit null tags are rejected.
    cleared = await auth_client.patch(
        f"/api/v1/monitors/{monitor['id']}", json={"tags": []}
    )
    assert cleared.json()["tags"] == []
    null_tags = await auth_client.patch(
        f"/api/v1/monitors/{monitor['id']}", json={"tags": None}
    )
    assert null_tags.status_code == 422

    # Blank / oversized tag entries are rejected.
    blank = await auth_client.patch(
        f"/api/v1/monitors/{monitor['id']}", json={"tags": ["ok", "  "]}
    )
    assert blank.status_code == 422
    big = await auth_client.patch(
        f"/api/v1/monitors/{monitor['id']}", json={"tags": ["x" * 51]}
    )
    assert big.status_code == 422

    # PATCH moving into an unknown group → 400.
    bad_move = await auth_client.patch(
        f"/api/v1/monitors/{monitor['id']}", json={"group_id": 999999}
    )
    assert bad_move.status_code == 400

    # Tags default to an empty list on create.
    plain = await _create_monitor(auth_client, "Plain")
    assert plain["tags"] == []
    assert plain["group_id"] is None


async def test_list_group_and_tag_filters(auth_client):
    g1 = await _create_group(auth_client, name="One")
    g2 = await _create_group(auth_client, name="Two")
    a = await _create_monitor(auth_client, "A", group_id=g1["id"], tags=["prod", "api"])
    b = await _create_monitor(auth_client, "B", group_id=g2["id"], tags=["api"])
    c = await _create_monitor(auth_client, "C", tags=["staging"])

    only_g1 = (await auth_client.get("/api/v1/monitors", params={"group_id": g1["id"]})).json()
    assert [m["id"] for m in only_g1] == [a["id"]]

    tag_api = (await auth_client.get("/api/v1/monitors", params={"tag": "api"})).json()
    assert {m["id"] for m in tag_api} == {a["id"], b["id"]}

    # Tag matching is exact, not substring.
    tag_pro = (await auth_client.get("/api/v1/monitors", params={"tag": "pro"})).json()
    assert tag_pro == []

    combined = (
        await auth_client.get(
            "/api/v1/monitors", params={"group_id": g1["id"], "tag": "staging"}
        )
    ).json()
    assert combined == []
    combined2 = (
        await auth_client.get(
            "/api/v1/monitors", params={"group_id": g2["id"], "tag": "api"}
        )
    ).json()
    assert [m["id"] for m in combined2] == [b["id"]]

    # Unfiltered list returns everything, ungrouped monitors included.
    all_rows = (await auth_client.get("/api/v1/monitors")).json()
    assert {m["id"] for m in all_rows} == {a["id"], b["id"], c["id"]}

    # Filters never leak other orgs' monitors.
    other = await _register_extra_client("groups-filter@test.io", "Filter Org")
    assert (await other.get("/api/v1/monitors", params={"tag": "api"})).json() == []


async def test_group_delete_ungroups_but_keeps_monitors(auth_client):
    group = await _create_group(auth_client)
    m1 = await _create_monitor(auth_client, "M1", group_id=group["id"])
    m2 = await _create_monitor(auth_client, "M2", group_id=group["id"])

    assert (
        await auth_client.delete(f"/api/v1/monitor-groups/{group['id']}")
    ).status_code == 204

    for mid in (m1["id"], m2["id"]):
        resp = await auth_client.get(f"/api/v1/monitors/{mid}")
        assert resp.status_code == 200
        assert resp.json()["group_id"] is None


# --- Bulk operations --------------------------------------------------------------------
async def test_bulk_pause_resume(auth_client):
    await _raise_monitor_limit(auth_client)
    ids = [(await _create_monitor(auth_client, f"Bulk {i}"))["id"] for i in range(3)]

    # Duplicate ids are deduped — affected counts distinct monitors.
    paused = await auth_client.post(
        "/api/v1/monitors/bulk",
        json={"action": "pause", "monitor_ids": [ids[0], ids[0], ids[1], ids[2]]},
    )
    assert paused.status_code == 200, paused.text
    assert paused.json() == {"action": "pause", "affected": 3}
    listed = (await auth_client.get("/api/v1/monitors")).json()
    assert all(not m["is_active"] for m in listed)

    resumed = await auth_client.post(
        "/api/v1/monitors/bulk", json={"action": "resume", "monitor_ids": ids}
    )
    assert resumed.json() == {"action": "resume", "affected": 3}
    listed = (await auth_client.get("/api/v1/monitors")).json()
    assert all(m["is_active"] for m in listed)


async def test_bulk_assign_group(auth_client):
    await _raise_monitor_limit(auth_client)
    g1 = await _create_group(auth_client, name="G1")
    g2 = await _create_group(auth_client, name="G2")
    m1 = await _create_monitor(auth_client, "A1")
    m2 = await _create_monitor(auth_client, "A2", group_id=g2["id"])

    assigned = await auth_client.post(
        "/api/v1/monitors/bulk",
        json={"action": "assign_group", "monitor_ids": [m1["id"], m2["id"]], "group_id": g1["id"]},
    )
    assert assigned.status_code == 200, assigned.text
    assert assigned.json() == {"action": "assign_group", "affected": 2}
    listed = {m["id"]: m for m in (await auth_client.get("/api/v1/monitors")).json()}
    assert listed[m1["id"]]["group_id"] == g1["id"]
    assert listed[m2["id"]]["group_id"] == g1["id"]

    # Explicit null group_id ungroups (key present in the payload).
    ungrouped = await auth_client.post(
        "/api/v1/monitors/bulk",
        json={"action": "assign_group", "monitor_ids": [m1["id"]], "group_id": None},
    )
    assert ungrouped.status_code == 200
    listed = {m["id"]: m for m in (await auth_client.get("/api/v1/monitors")).json()}
    assert listed[m1["id"]]["group_id"] is None

    # Unknown group → 400, nothing applied.
    bad = await auth_client.post(
        "/api/v1/monitors/bulk",
        json={"action": "assign_group", "monitor_ids": [m2["id"]], "group_id": 999999},
    )
    assert bad.status_code == 400
    listed = {m["id"]: m for m in (await auth_client.get("/api/v1/monitors")).json()}
    assert listed[m2["id"]]["group_id"] == g1["id"]


async def test_bulk_add_tag_merges_without_dupes(auth_client):
    m1 = await _create_monitor(auth_client, "T1", tags=["prod"])
    m2 = await _create_monitor(auth_client, "T2")

    resp = await auth_client.post(
        "/api/v1/monitors/bulk",
        json={"action": "add_tag", "monitor_ids": [m1["id"], m2["id"]], "tags": ["prod", "eu"]},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"action": "add_tag", "affected": 2}

    listed = {m["id"]: m for m in (await auth_client.get("/api/v1/monitors")).json()}
    # m1 already had "prod" — merged once, existing tag first.
    assert listed[m1["id"]]["tags"] == ["prod", "eu"]
    assert listed[m2["id"]]["tags"] == ["prod", "eu"]


async def test_bulk_delete(auth_client):
    await _raise_monitor_limit(auth_client)
    keep = await _create_monitor(auth_client, "Keep")
    gone1 = await _create_monitor(auth_client, "Gone 1")
    gone2 = await _create_monitor(auth_client, "Gone 2", tags=["x"])

    resp = await auth_client.post(
        "/api/v1/monitors/bulk",
        json={"action": "delete", "monitor_ids": [gone1["id"], gone2["id"]]},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"action": "delete", "affected": 2}

    listed = (await auth_client.get("/api/v1/monitors")).json()
    assert [m["id"] for m in listed] == [keep["id"]]
    assert (await auth_client.get(f"/api/v1/monitors/{gone1['id']}")).status_code == 404

    async with AsyncSessionLocal() as db:
        remaining = (
            await db.scalars(select(Monitor).where(Monitor.id == gone2["id"]))
        ).all()
    assert remaining == []


async def test_bulk_validation_and_org_scope(auth_client):
    await _raise_monitor_limit(auth_client)
    mine = await _create_monitor(auth_client, "Mine")

    # Empty id list / bad action / missing payload fields → 422.
    assert (
        await auth_client.post(
            "/api/v1/monitors/bulk", json={"action": "pause", "monitor_ids": []}
        )
    ).status_code == 422
    assert (
        await auth_client.post(
            "/api/v1/monitors/bulk", json={"action": "explode", "monitor_ids": [mine["id"]]}
        )
    ).status_code == 422
    assert (
        await auth_client.post(
            "/api/v1/monitors/bulk", json={"action": "assign_group", "monitor_ids": [mine["id"]]}
        )
    ).status_code == 422
    assert (
        await auth_client.post(
            "/api/v1/monitors/bulk",
            json={"action": "add_tag", "monitor_ids": [mine["id"]], "tags": []},
        )
    ).status_code == 422
    assert (
        await auth_client.post(
            "/api/v1/monitors/bulk",
            json={"action": "add_tag", "monitor_ids": [mine["id"]]},
        )
    ).status_code == 422

    # Unknown id → 404 and nothing applied (no partial batch).
    unknown = await auth_client.post(
        "/api/v1/monitors/bulk",
        json={"action": "delete", "monitor_ids": [mine["id"], 999999]},
    )
    assert unknown.status_code == 404
    assert unknown.json()["detail"] == "Monitor not found"
    assert (await auth_client.get("/api/v1/monitors")).json() != []

    # Another org's monitor id → also 404, batch untouched.
    other = await _register_extra_client("groups-bulk@test.io", "Bulk Org")
    theirs = await _create_monitor(other, "Theirs")
    cross = await auth_client.post(
        "/api/v1/monitors/bulk",
        json={"action": "delete", "monitor_ids": [mine["id"], theirs["id"]]},
    )
    assert cross.status_code == 404
    listed = (await auth_client.get("/api/v1/monitors")).json()
    assert [m["id"] for m in listed] == [mine["id"]]
    # And the other org still owns theirs.
    assert len((await other.get("/api/v1/monitors")).json()) == 1


async def test_bulk_audit_trail(auth_client):
    group = await _create_group(auth_client)
    await _raise_monitor_limit(auth_client)
    ids = [(await _create_monitor(auth_client, f"Aud {i}"))["id"] for i in range(2)]

    resp = await auth_client.post(
        "/api/v1/monitors/bulk",
        json={"action": "assign_group", "monitor_ids": ids, "group_id": group["id"]},
    )
    assert resp.status_code == 200

    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(AuditLog).where(AuditLog.action == "monitor.bulk")
            )
        ).all()
    assert len(rows) == 1
    row = rows[0]
    assert row.resource_type == "monitor"
    # Bulk spans many resources — no single resource_id.
    assert row.resource_id is None
    meta = json.loads(row.metadata_json)
    assert meta["action"] == "assign_group"
    assert meta["count"] == 2
    assert sorted(meta["monitor_ids"]) == sorted(ids)
    assert meta["group_id"] == group["id"]


async def test_group_audit_trail(auth_client):
    group = await _create_group(auth_client, name="Audited", description="d")
    patched = await auth_client.patch(
        f"/api/v1/monitor-groups/{group['id']}", json={"name": "Audited 2"}
    )
    assert patched.status_code == 200
    assert (
        await auth_client.delete(f"/api/v1/monitor-groups/{group['id']}")
    ).status_code == 204

    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(AuditLog).where(
                    AuditLog.action.in_(
                        [
                            "monitor_group.create",
                            "monitor_group.update",
                            "monitor_group.delete",
                        ]
                    )
                )
            )
        ).all()
    by_action = {row.action: row for row in rows}
    assert set(by_action) == {
        "monitor_group.create",
        "monitor_group.update",
        "monitor_group.delete",
    }
    # resource_id is a String column — record_audit stores str(pk).
    assert all(row.resource_id == str(group["id"]) for row in rows)
    assert all(row.resource_type == "monitor_group" for row in rows)
    created_meta = json.loads(by_action["monitor_group.create"].metadata_json)
    assert created_meta["slug"] == "audited"
    update_meta = json.loads(by_action["monitor_group.update"].metadata_json)
    assert "name" in update_meta["changed"]
