"""V11.1 tests: monitor configuration revisions — history, diff & restore.

Covers:
- Create records revision v1 ("Initial configuration", full config
  snapshot, attributed to the acting user)
- Update records the next revision with a "Changed: <fields>" summary;
  a no-op PATCH (identical values) records nothing
- Diff endpoint: field-level from/to values, direction, identical
  versions → empty changes, unknown version → 404
- Single-revision GET: snapshot round-trips; unknown id → 404
- Restore: applies the snapshot, records a "Restored from vN"
  revision, writes a ``monitor.restore`` audit row
- RBAC: member 403 on restore (reads stay open to members), admin
  allowed, anonymous 401 everywhere
- Tenant isolation: another org sees 404 on list/get/diff/restore and
  never observes the first org's revisions
- Dangling FK guard: restoring a snapshot whose group was deleted
  since → 400 (never a dangling group id)
"""
from httpx import ASGITransport, AsyncClient

from app.main import app

BASE = "/api/v1/monitors"


# --- Helpers ---------------------------------------------------------------------
async def _create_monitor(auth_client, name: str, **overrides) -> dict:
    payload = {"name": name, "url": f"https://{name.lower()}.test.io/health"}
    payload.update(overrides)
    resp = await auth_client.post(f"{BASE}", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _list_revisions(auth_client, monitor_id: int) -> list[dict]:
    resp = await auth_client.get(f"{BASE}/{monitor_id}/revisions")
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _get_revision(auth_client, monitor_id: int, rev_id: int):
    return await auth_client.get(f"{BASE}/{monitor_id}/revisions/{rev_id}")


async def _diff(auth_client, monitor_id: int, from_v: int, to_v: int):
    return await auth_client.get(
        f"{BASE}/{monitor_id}/revisions/diff", params={"from": from_v, "to": to_v}
    )


async def _restore(auth_client, monitor_id: int, rev_id: int):
    return await auth_client.post(f"{BASE}/{monitor_id}/revisions/{rev_id}/restore")


async def _me_id(auth_client) -> int:
    resp = await auth_client.get("/api/v1/auth/me")
    assert resp.status_code == 200, resp.text
    return resp.json()["user"]["id"]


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


async def _make_teammate(auth_client, email: str, name: str, role: str) -> AsyncClient:
    """Invite + accept as the given role; returns the client."""
    resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": role}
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


# --- Create / update recording -----------------------------------------------------
async def test_create_records_initial_revision(auth_client):
    owner_id = await _me_id(auth_client)
    monitor = await _create_monitor(
        auth_client, "API", interval_seconds=120, tags=["core"]
    )
    revisions = await _list_revisions(auth_client, monitor["id"])
    assert len(revisions) == 1
    rev = revisions[0]
    assert rev["version"] == 1
    assert rev["change_summary"] == "Initial configuration"
    assert rev["changed_by_id"] == owner_id
    assert rev["monitor_id"] == monitor["id"]
    snap = rev["snapshot"]
    assert snap["name"] == "API"
    assert snap["url"] == "https://api.test.io/health"
    assert snap["interval_seconds"] == 120
    assert snap["tags"] == ["core"]
    assert snap["regions"] == ["us-east"]
    assert snap["is_active"] is True
    # Runtime/state fields are not part of a config snapshot.
    assert "last_status" not in snap and "created_at" not in snap


async def test_update_records_revision_with_changed_fields(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    resp = await auth_client.patch(
        f"{BASE}/{monitor['id']}",
        json={"interval_seconds": 300, "timeout_ms": 5000},
    )
    assert resp.status_code == 200, resp.text
    revisions = await _list_revisions(auth_client, monitor["id"])
    # Newest first.
    assert [r["version"] for r in revisions] == [2, 1]
    v2 = revisions[0]
    assert v2["change_summary"] == "Changed: interval_seconds, timeout_ms"
    assert v2["snapshot"]["interval_seconds"] == 300
    assert v2["snapshot"]["timeout_ms"] == 5000
    # v1 is untouched by the update.
    assert revisions[1]["snapshot"]["interval_seconds"] == 60


async def test_noop_update_records_no_revision(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    # Same values as the create defaults — nothing actually changed.
    resp = await auth_client.patch(
        f"{BASE}/{monitor['id']}",
        json={"interval_seconds": 60, "timeout_ms": 10000},
    )
    assert resp.status_code == 200, resp.text
    revisions = await _list_revisions(auth_client, monitor["id"])
    assert len(revisions) == 1


async def test_versions_increment_per_monitor(auth_client):
    a = await _create_monitor(auth_client, "A")
    b = await _create_monitor(auth_client, "B")
    for i in range(3):
        # Distinct value each time — a no-op PATCH records nothing.
        resp = await auth_client.patch(f"{BASE}/{a['id']}", json={"name": f"A{i + 1}"})
        assert resp.status_code == 200, resp.text
    assert [r["version"] for r in await _list_revisions(auth_client, a["id"])] == [
        4, 3, 2, 1
    ]
    # B's history is independent.
    assert [r["version"] for r in await _list_revisions(auth_client, b["id"])] == [1]


# --- Diff ---------------------------------------------------------------------------
async def test_diff_reports_field_changes(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    resp = await auth_client.patch(
        f"{BASE}/{monitor['id']}",
        json={"interval_seconds": 300, "tags": ["prod", "eu"]},
    )
    assert resp.status_code == 200, resp.text
    resp = await _diff(auth_client, monitor["id"], 1, 2)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["monitor_id"] == monitor["id"]
    assert body["from_version"] == 1 and body["to_version"] == 2
    changes = {c["field"]: c for c in body["changes"]}
    assert set(changes) == {"interval_seconds", "tags"}
    assert changes["interval_seconds"]["from_value"] == 60
    assert changes["interval_seconds"]["to_value"] == 300
    assert changes["tags"]["from_value"] == []
    assert changes["tags"]["to_value"] == ["prod", "eu"]
    # Unchanged fields are not listed.
    assert "name" not in changes and "url" not in changes


async def test_diff_direction_and_identity(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    resp = await auth_client.patch(
        f"{BASE}/{monitor['id']}", json={"interval_seconds": 300}
    )
    assert resp.status_code == 200, resp.text
    # Reversed direction swaps from/to values.
    resp = await _diff(auth_client, monitor["id"], 2, 1)
    assert resp.status_code == 200, resp.text
    changes = {c["field"]: c for c in resp.json()["changes"]}
    assert changes["interval_seconds"]["from_value"] == 300
    assert changes["interval_seconds"]["to_value"] == 60
    # Identical versions → no changes.
    resp = await _diff(auth_client, monitor["id"], 1, 1)
    assert resp.status_code == 200, resp.text
    assert resp.json()["changes"] == []
    # Unknown version → 404.
    resp = await _diff(auth_client, monitor["id"], 1, 99)
    assert resp.status_code == 404


# --- Single revision ------------------------------------------------------------------
async def test_get_single_revision_round_trips_snapshot(auth_client):
    monitor = await _create_monitor(
        auth_client, "API", request_headers_json='{"X-Env": "prod"}'
    )
    revisions = await _list_revisions(auth_client, monitor["id"])
    resp = await _get_revision(auth_client, monitor["id"], revisions[0]["id"])
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["id"] == revisions[0]["id"]
    assert body["snapshot"]["request_headers_json"] == '{"X-Env": "prod"}'
    # Unknown id (and an id belonging to another monitor) → 404.
    resp = await _get_revision(auth_client, monitor["id"], 9999)
    assert resp.status_code == 404


# --- Restore ---------------------------------------------------------------------------
async def test_restore_applies_snapshot_and_records_revision(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    resp = await auth_client.patch(
        f"{BASE}/{monitor['id']}",
        json={"interval_seconds": 300, "expected_status": 201},
    )
    assert resp.status_code == 200, resp.text
    revisions = await _list_revisions(auth_client, monitor["id"])
    v1 = next(r for r in revisions if r["version"] == 1)

    resp = await _restore(auth_client, monitor["id"], v1["id"])
    assert resp.status_code == 200, resp.text
    restored = resp.json()
    assert restored["interval_seconds"] == 60
    assert restored["expected_status"] == 200

    revisions = await _list_revisions(auth_client, monitor["id"])
    assert [r["version"] for r in revisions] == [3, 2, 1]
    v3 = revisions[0]
    assert v3["change_summary"] == "Restored from v1"
    assert v3["snapshot"]["interval_seconds"] == 60

    # The restore is audited.
    resp = await auth_client.get(
        "/api/v1/audit-logs", params={"action": "monitor.restore"}
    )
    assert resp.status_code == 200, resp.text
    items = resp.json()["items"]
    assert len(items) == 1
    assert items[0]["resource_id"] == str(monitor["id"])
    assert items[0]["metadata"]["restored_from_version"] == 1


async def test_restore_rbac(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    revisions = await _list_revisions(auth_client, monitor["id"])
    v1 = revisions[0]

    member = await _make_teammate(
        auth_client, "member@test.io", "Member User", "member"
    )
    admin = await _make_teammate(
        auth_client, "admin@test.io", "Admin User", "admin"
    )
    try:
        # Members may read the history but not restore.
        resp = await member.get(f"{BASE}/{monitor['id']}/revisions")
        assert resp.status_code == 200, resp.text
        resp = await _restore(member, monitor["id"], v1["id"])
        assert resp.status_code == 403

        # Admin+ may restore.
        resp = await _restore(admin, monitor["id"], v1["id"])
        assert resp.status_code == 200, resp.text
    finally:
        await member.aclose()
        await admin.aclose()


async def test_anonymous_gets_401(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    revisions = await _list_revisions(auth_client, monitor["id"])
    v1 = revisions[0]
    anon = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    try:
        for resp in (
            await anon.get(f"{BASE}/{monitor['id']}/revisions"),
            await anon.get(f"{BASE}/{monitor['id']}/revisions/{v1['id']}"),
            await anon.get(
                f"{BASE}/{monitor['id']}/revisions/diff",
                params={"from": 1, "to": 1},
            ),
            await anon.post(f"{BASE}/{monitor['id']}/revisions/{v1['id']}/restore"),
        ):
            assert resp.status_code == 401
    finally:
        await anon.aclose()


# --- Tenant isolation -------------------------------------------------------------------
async def test_tenant_isolation(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    resp = await auth_client.patch(
        f"{BASE}/{monitor['id']}", json={"interval_seconds": 300}
    )
    assert resp.status_code == 200, resp.text
    revisions = await _list_revisions(auth_client, monitor["id"])
    v1 = revisions[-1]

    other = await _register_extra_client("other@test.io", "Other Org")
    try:
        # The other org's monitor list is empty — the first org's monitor
        # is invisible, and every revision endpoint 404s on it.
        listed = await other.get(f"{BASE}")
        assert listed.status_code == 200
        assert listed.json() == []
        for resp in (
            await other.get(f"{BASE}/{monitor['id']}/revisions"),
            await other.get(f"{BASE}/{monitor['id']}/revisions/{v1['id']}"),
            await other.get(
                f"{BASE}/{monitor['id']}/revisions/diff",
                params={"from": 1, "to": 2},
            ),
            await other.post(f"{BASE}/{monitor['id']}/revisions/{v1['id']}/restore"),
        ):
            assert resp.status_code == 404

        # The other org's own monitor gets its own independent history.
        their_monitor = await _create_monitor(other, "Other")
        their_revisions = await _list_revisions(other, their_monitor["id"])
        assert len(their_revisions) == 1
        assert their_revisions[0]["version"] == 1
    finally:
        await other.aclose()


# --- Dangling FK guard -------------------------------------------------------------------
async def test_restore_rejects_deleted_group(auth_client):
    resp = await auth_client.post(
        "/api/v1/monitor-groups", json={"name": "Prod", "slug": "prod"}
    )
    assert resp.status_code == 201, resp.text
    group = resp.json()
    monitor = await _create_monitor(auth_client, "API", group_id=group["id"])
    revisions = await _list_revisions(auth_client, monitor["id"])
    v1 = revisions[0]
    assert v1["snapshot"]["group_id"] == group["id"]

    # Deleting the group ungroups the monitor (group_id → NULL) but the
    # v1 snapshot still references it.
    resp = await auth_client.delete(f"/api/v1/monitor-groups/{group['id']}")
    assert resp.status_code == 204, resp.text

    resp = await _restore(auth_client, monitor["id"], v1["id"])
    assert resp.status_code == 400
    assert "group" in resp.json()["detail"].lower()
    # Nothing was restored — the monitor stays ungrouped, no new revision.
    resp = await auth_client.get(f"{BASE}/{monitor['id']}")
    assert resp.status_code == 200
    assert resp.json()["group_id"] is None
    assert len(await _list_revisions(auth_client, monitor["id"])) == 1
