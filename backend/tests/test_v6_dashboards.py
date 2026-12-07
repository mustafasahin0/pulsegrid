"""V6.4 tests: custom dashboards & shareable views.

Covers:
- Dashboard CRUD round trips (create / list / get / patch / delete),
  widgets round trip, share_token generation, audit trail
  (dashboard.create/update/delete), empty-widget default
- Validation 422s (empty name, bad widget type, >24 widgets, oversized
  description, null name / null is_public on patch) and 404s for widget
  scope references (monitor/group outside the org)
- Org isolation and anonymous 401s
- Live data endpoint: all four widget types with seeded monitors/checks/
  incidents/SLOs/groups; widget scoping (monitor / group)
- Public share: private 404, is_public toggle 200 with org_name + live
  widget data, unknown token 404, deleted 404, response omits
  share_token/org_id, works unauthenticated
- Malformed stored widget specs are skipped at compute time
"""
import json
from datetime import UTC, datetime, timedelta

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import AuditLog, CheckResult, CustomDashboard, Monitor

NOW = datetime.now(UTC)


# --- Helpers ---------------------------------------------------------------------
async def _create_dashboard(auth_client, **overrides):
    payload = {
        "name": "Ops overview",
        "widgets": [
            {"type": "uptime_summary"},
            {"type": "open_incidents"},
        ],
    }
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/dashboards", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_monitor(auth_client, name: str = "Website", **overrides):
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


async def _seed_checks(monitor_id: int, up: int = 0, down: int = 0, degraded: int = 0):
    """Bulk-insert check results within the last 24h.

    Naive UTC — SQLite strips tz on bind (same pattern as test_slos).
    """
    rows = []
    i = 0
    for status, count in (("up", up), ("down", down), ("degraded", degraded)):
        for _ in range(count):
            rows.append(
                CheckResult(
                    monitor_id=monitor_id,
                    status=status,
                    latency_ms=10,
                    status_code=200 if status != "down" else None,
                    checked_at=(NOW - timedelta(minutes=5 + i)).replace(tzinfo=None),
                )
            )
            i += 1
    async with AsyncSessionLocal() as db:
        db.add_all(rows)
        await db.commit()


async def _set_last_status(monitor_id: int, status: str):
    async with AsyncSessionLocal() as db:
        monitor = await db.get(Monitor, monitor_id)
        monitor.last_status = status
        await db.commit()


# --- CRUD --------------------------------------------------------------------------
async def test_dashboard_crud_flow_and_audit(auth_client):
    created = await _create_dashboard(
        auth_client,
        description="Team view",
        widgets=[
            {"type": "uptime_summary", "title": "Uptime"},
            {"type": "monitor_group_status"},
        ],
    )
    assert created["name"] == "Ops overview"
    assert created["description"] == "Team view"
    assert created["is_public"] is False
    assert len(created["share_token"]) >= 20
    # Response serialization keeps unset optional fields as explicit nulls.
    assert created["widgets"] == [
        {
            "type": "uptime_summary",
            "title": "Uptime",
            "monitor_id": None,
            "group_id": None,
        },
        {
            "type": "monitor_group_status",
            "title": None,
            "monitor_id": None,
            "group_id": None,
        },
    ]

    listed = await auth_client.get("/api/v1/dashboards")
    assert listed.status_code == 200
    assert [d["id"] for d in listed.json()] == [created["id"]]

    fetched = await auth_client.get(f"/api/v1/dashboards/{created['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["name"] == "Ops overview"

    patched = await auth_client.patch(
        f"/api/v1/dashboards/{created['id']}",
        json={"name": "Renamed", "is_public": True, "description": None},
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["name"] == "Renamed"
    assert body["is_public"] is True
    assert body["description"] is None
    # widgets untouched by a patch that doesn't mention them
    assert body["widgets"] == created["widgets"]

    deleted = await auth_client.delete(f"/api/v1/dashboards/{created['id']}")
    assert deleted.status_code == 204
    assert (await auth_client.get("/api/v1/dashboards")).json() == []
    assert (
        await auth_client.get(f"/api/v1/dashboards/{created['id']}")
    ).status_code == 404

    async with AsyncSessionLocal() as db:
        actions = sorted(
            (
                await db.scalars(
                    select(AuditLog.action).where(
                        AuditLog.action.in_(
                            [
                                "dashboard.create",
                                "dashboard.update",
                                "dashboard.delete",
                            ]
                        )
                    )
                )
            ).all()
        )
    assert actions == ["dashboard.create", "dashboard.delete", "dashboard.update"]


async def test_dashboard_defaults_empty_widgets(auth_client):
    created = await _create_dashboard(auth_client, widgets=[])
    assert created["widgets"] == []
    resp = await auth_client.get(f"/api/v1/dashboards/{created['id']}/data")
    assert resp.status_code == 200
    assert resp.json()["widgets"] == []


# --- Validation ----------------------------------------------------------------------
async def test_dashboard_validation(auth_client):
    # empty name
    resp = await auth_client.post("/api/v1/dashboards", json={"name": ""})
    assert resp.status_code == 422
    # bad widget type
    resp = await auth_client.post(
        "/api/v1/dashboards", json={"name": "X", "widgets": [{"type": "nope"}]}
    )
    assert resp.status_code == 422
    # more than 24 widgets
    resp = await auth_client.post(
        "/api/v1/dashboards",
        json={"name": "X", "widgets": [{"type": "uptime_summary"}] * 25},
    )
    assert resp.status_code == 422
    # oversized description
    resp = await auth_client.post(
        "/api/v1/dashboards", json={"name": "X", "description": "d" * 501}
    )
    assert resp.status_code == 422
    # widget monitor_id outside the org
    resp = await auth_client.post(
        "/api/v1/dashboards",
        json={
            "name": "X",
            "widgets": [{"type": "uptime_summary", "monitor_id": 99999}],
        },
    )
    assert resp.status_code == 404
    # widget group_id outside the org
    resp = await auth_client.post(
        "/api/v1/dashboards",
        json={
            "name": "X",
            "widgets": [{"type": "monitor_group_status", "group_id": 99999}],
        },
    )
    assert resp.status_code == 404

    # PATCH: null name / null is_public rejected (NOT NULL columns),
    # widget scope refs validated on update too.
    created = await _create_dashboard(auth_client, widgets=[])
    resp = await auth_client.patch(
        f"/api/v1/dashboards/{created['id']}", json={"name": None}
    )
    assert resp.status_code == 422
    resp = await auth_client.patch(
        f"/api/v1/dashboards/{created['id']}", json={"is_public": None}
    )
    assert resp.status_code == 422
    resp = await auth_client.patch(
        f"/api/v1/dashboards/{created['id']}",
        json={"widgets": [{"type": "slo_summary", "monitor_id": 99999}]},
    )
    assert resp.status_code == 404


# --- Org isolation --------------------------------------------------------------------
async def test_dashboard_org_isolation(auth_client):
    created = await _create_dashboard(auth_client)
    other = await _register_extra_client("other2@test.io", "Other Org")
    anon = AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    )
    try:
        # anonymous cannot list or read data
        assert (await anon.get("/api/v1/dashboards")).status_code == 401
        assert (
            await anon.get(f"/api/v1/dashboards/{created['id']}/data")
        ).status_code == 401

        # other org cannot see, patch, delete or read data
        assert (await other.get("/api/v1/dashboards")).json() == []
        assert (
            await other.get(f"/api/v1/dashboards/{created['id']}")
        ).status_code == 404
        assert (
            await other.patch(
                f"/api/v1/dashboards/{created['id']}", json={"name": "X"}
            )
        ).status_code == 404
        assert (
            await other.delete(f"/api/v1/dashboards/{created['id']}")
        ).status_code == 404
        assert (
            await other.get(f"/api/v1/dashboards/{created['id']}/data")
        ).status_code == 404

        # ...but can create their own
        mine = await other.post("/api/v1/dashboards", json={"name": "Theirs"})
        assert mine.status_code == 201
    finally:
        await other.aclose()
        await anon.aclose()


# --- Live widget data --------------------------------------------------------------------
async def test_dashboard_widget_data(auth_client):
    # Two monitors: Website (up, in the Production group), API (down, ungrouped)
    website = await _create_monitor(auth_client, "Website")
    api = await _create_monitor(auth_client, "API Server")
    await _set_last_status(website["id"], "up")
    await _set_last_status(api["id"], "down")

    # Checks within 24h: Website 3 up + 1 down; API 1 up + 1 degraded
    await _seed_checks(website["id"], up=3, down=1)
    await _seed_checks(api["id"], up=1, degraded=1)

    # One open incident (Website, major) and one resolved (API, minor)
    inc = await auth_client.post(
        "/api/v1/incidents",
        json={
            "monitor_id": website["id"],
            "title": "Website down",
            "severity": "major",
        },
    )
    assert inc.status_code == 201, inc.text
    inc2 = await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": api["id"], "title": "API flaky", "severity": "minor"},
    )
    assert inc2.status_code == 201, inc2.text
    resolved = await auth_client.patch(
        f"/api/v1/incidents/{inc2.json()['id']}", json={"status": "resolved"}
    )
    assert resolved.status_code == 200, resolved.text

    # SLO on API Server (healthy — degraded counts as good)
    slo = await auth_client.post(
        "/api/v1/slos",
        json={"name": "API SLO", "monitor_id": api["id"], "target_pct": 99.9},
    )
    assert slo.status_code == 201, slo.text

    # Group containing only Website
    group = await auth_client.post(
        "/api/v1/monitor-groups", json={"name": "Production"}
    )
    assert group.status_code == 201, group.text
    assigned = await auth_client.patch(
        f"/api/v1/monitors/{website['id']}", json={"group_id": group.json()["id"]}
    )
    assert assigned.status_code == 200, assigned.text

    created = await _create_dashboard(
        auth_client,
        widgets=[
            {"type": "uptime_summary"},
            {"type": "open_incidents"},
            {"type": "slo_summary"},
            {"type": "monitor_group_status"},
        ],
    )

    resp = await auth_client.get(f"/api/v1/dashboards/{created['id']}/data")
    assert resp.status_code == 200, resp.text
    payload = resp.json()
    assert payload["dashboard_id"] == created["id"]
    widgets = payload["widgets"]
    assert [w["type"] for w in widgets] == [
        "uptime_summary",
        "open_incidents",
        "slo_summary",
        "monitor_group_status",
    ]
    assert widgets[0]["title"] == "Uptime summary"

    uptime = widgets[0]["data"]
    assert uptime["scope"] == "org"
    assert uptime["total_monitors"] == 2
    assert uptime["up_monitors"] == 1
    assert uptime["down_monitors"] == 1
    assert uptime["degraded_monitors"] == 0
    assert uptime["checks_24h"] == 6
    # degraded counts as good: 5 of 6 checks good
    assert uptime["uptime_pct_24h"] == 83.33

    incidents = widgets[1]["data"]
    assert incidents["open_count"] == 1
    assert incidents["by_severity"] == {"critical": 0, "major": 1, "minor": 0}
    assert len(incidents["incidents"]) == 1
    assert incidents["incidents"][0]["title"] == "Website down"
    assert incidents["incidents"][0]["severity"] == "major"

    slo_data = widgets[2]["data"]
    assert slo_data["slo_count"] == 1
    assert slo_data["healthy"] == 1
    assert slo_data["warning"] == 0
    assert slo_data["exhausted"] == 0
    assert slo_data["slos"][0]["monitor_name"] == "API Server"
    assert slo_data["slos"][0]["current_uptime_pct"] == 100.0
    assert slo_data["slos"][0]["status"] == "healthy"

    group_data = widgets[3]["data"]
    assert len(group_data["groups"]) == 1
    assert group_data["groups"][0]["name"] == "Production"
    assert group_data["groups"][0]["total"] == 1
    assert group_data["groups"][0]["up"] == 1
    assert group_data["ungrouped_monitors"] == 1


async def test_dashboard_widget_scoping(auth_client):
    website = await _create_monitor(auth_client, "Website")
    api = await _create_monitor(auth_client, "API Server")
    await _set_last_status(website["id"], "up")
    await _set_last_status(api["id"], "down")
    await _seed_checks(website["id"], up=2)
    await _seed_checks(api["id"], up=1, down=1)

    group = await auth_client.post("/api/v1/monitor-groups", json={"name": "Prod"})
    assert group.status_code == 201, group.text
    gid = group.json()["id"]
    assigned = await auth_client.patch(
        f"/api/v1/monitors/{website['id']}", json={"group_id": gid}
    )
    assert assigned.status_code == 200

    created = await _create_dashboard(
        auth_client,
        widgets=[
            {"type": "uptime_summary", "monitor_id": website["id"]},
            {"type": "uptime_summary", "group_id": gid},
            {"type": "monitor_group_status", "group_id": gid},
        ],
    )
    resp = await auth_client.get(f"/api/v1/dashboards/{created['id']}/data")
    assert resp.status_code == 200, resp.text
    widgets = resp.json()["widgets"]

    scoped_monitor = widgets[0]["data"]
    assert scoped_monitor["scope"] == "monitor"
    assert scoped_monitor["total_monitors"] == 1
    assert scoped_monitor["up_monitors"] == 1
    assert scoped_monitor["checks_24h"] == 2
    assert scoped_monitor["uptime_pct_24h"] == 100.0

    scoped_group = widgets[1]["data"]
    assert scoped_group["scope"] == "group"
    assert scoped_group["total_monitors"] == 1
    assert scoped_group["checks_24h"] == 2

    group_widget = widgets[2]["data"]
    assert len(group_widget["groups"]) == 1
    assert group_widget["groups"][0]["name"] == "Prod"
    # scoped widgets never expose the org-wide ungrouped tally
    assert "ungrouped_monitors" not in group_widget


# --- Public share ------------------------------------------------------------------------
async def test_public_share(auth_client):
    monitor = await _create_monitor(auth_client, "Website")
    await _set_last_status(monitor["id"], "up")
    await _seed_checks(monitor["id"], up=2)

    created = await _create_dashboard(
        auth_client,
        description="Status for everyone",
        widgets=[{"type": "uptime_summary"}],
    )
    token = created["share_token"]

    # private dashboard → 404; unknown token → the same 404
    assert (
        await auth_client.get(f"/api/v1/public/dashboards/{token}")
    ).status_code == 404
    assert (
        await auth_client.get("/api/v1/public/dashboards/does-not-exist")
    ).status_code == 404

    toggled = await auth_client.patch(
        f"/api/v1/dashboards/{created['id']}", json={"is_public": True}
    )
    assert toggled.status_code == 200, toggled.text
    assert toggled.json()["is_public"] is True

    public = await auth_client.get(f"/api/v1/public/dashboards/{token}")
    assert public.status_code == 200, public.text
    body = public.json()
    assert body["id"] == created["id"]
    assert body["name"] == "Ops overview"
    assert body["description"] == "Status for everyone"
    assert body["org_name"] == "Test Org"
    # the public payload never leaks the share token or the org id
    assert "share_token" not in body
    assert "org_id" not in body
    assert len(body["widgets"]) == 1
    widget = body["widgets"][0]
    assert widget["type"] == "uptime_summary"
    assert widget["title"] == "Uptime summary"
    assert widget["data"]["total_monitors"] == 1
    assert widget["data"]["uptime_pct_24h"] == 100.0

    # works unauthenticated
    anon = AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    )
    try:
        assert (
            await anon.get(f"/api/v1/public/dashboards/{token}")
        ).status_code == 200
    finally:
        await anon.aclose()

    # deleted dashboard → 404 again
    assert (
        await auth_client.delete(f"/api/v1/dashboards/{created['id']}")
    ).status_code == 204
    assert (
        await auth_client.get(f"/api/v1/public/dashboards/{token}")
    ).status_code == 404


# --- Defensive compute ---------------------------------------------------------------------
async def test_malformed_widget_spec_skipped(auth_client):
    created = await _create_dashboard(
        auth_client,
        widgets=[{"type": "uptime_summary"}, {"type": "open_incidents"}],
    )
    # Simulate a spec written by an older version: unknown type, a
    # non-dict entry and a scalar — all must be skipped, not crash.
    async with AsyncSessionLocal() as db:
        dashboard = await db.get(CustomDashboard, created["id"])
        dashboard.widgets_json = json.dumps(
            [
                {"type": "uptime_summary"},
                {"type": "ancient_widget"},
                "not-a-dict",
                42,
            ]
        )
        await db.commit()

    resp = await auth_client.get(f"/api/v1/dashboards/{created['id']}/data")
    assert resp.status_code == 200, resp.text
    widgets = resp.json()["widgets"]
    assert [w["type"] for w in widgets] == ["uptime_summary"]
