"""V7.2 tests: service catalog & dependency graph.

Covers:
- Service CRUD round trips (create / list / get / patch / delete), slug
  derivation + collision 409s, tier ordering, audit trail
  (service.create/update/delete)
- Validation 422s (empty name, un-derivable slug, oversized fields,
  invalid tier, null name / slug / tier on patch)
- Monitor links: link 201 + duplicate 409 + foreign 404, unlink 204 +
  re-unlink 404, audit trail (service.monitor.link/unlink)
- Dependencies: create 201 (default hard), self 422, foreign 404,
  duplicate 409, direct + indirect cycle 422s, delete 204 + 404s,
  audit trail (service.dependency.create/delete)
- Graph: computed health from linked active monitors (unknown / up /
  degraded / down), nodes + edges, transitive impacted services for
  unhealthy nodes
- Service deletion removes monitor links and dependency edges (as
  either endpoint) while leaving monitors themselves intact
- Org isolation and anonymous 401s
"""
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, update

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import AuditLog, Monitor, Organization


# --- Helpers ---------------------------------------------------------------------
async def _create_service(auth_client, name: str = "Checkout API", **overrides):
    payload = {"name": name}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/services", json=payload)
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


async def _audit_actions(resource_type: str) -> list[str]:
    """Audit actions for the test org only (extra-org rows are ignored)."""
    async with AsyncSessionLocal() as db:
        org_id = await db.scalar(
            select(Organization.id).where(Organization.name == "Test Org")
        )
        rows = (
            await db.scalars(
                select(AuditLog.action)
                .where(
                    AuditLog.resource_type == resource_type,
                    AuditLog.org_id == org_id,
                )
                .order_by(AuditLog.id)
            )
        ).all()
    return list(rows)


async def _set_monitor_status(
    monitor_id: int, last_status: str | None, is_active: bool = True
) -> None:
    """Simulate check results the API never produces in tests."""
    async with AsyncSessionLocal() as db:
        monitor = await db.get(Monitor, monitor_id)
        monitor.last_status = last_status
        monitor.is_active = is_active
        await db.commit()


async def _raise_monitor_limit() -> None:
    """Simulate a paid plan so health tests can link more than 3 monitors."""
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(Organization).where(Organization.name == "Test Org").values(
                max_monitors=100
            )
        )
        await db.commit()


# --- CRUD --------------------------------------------------------------------------
async def test_service_crud_flow_and_audit(auth_client):
    created = await _create_service(
        auth_client,
        owner_email="platform@test.io",
        repo_url="https://github.com/acme/checkout",
        description="Customer checkout flow",
        tier="tier1",
    )
    assert created["name"] == "Checkout API"
    # Slug derived from the name; tier1 kept explicit.
    assert created["slug"] == "checkout-api"
    assert created["tier"] == "tier1"
    assert created["owner_email"] == "platform@test.io"
    assert created["repo_url"] == "https://github.com/acme/checkout"
    assert created["description"] == "Customer checkout flow"

    # Default tier is tier2 when omitted.
    other = await _create_service(auth_client, name="Billing")
    assert other["slug"] == "billing"
    assert other["tier"] == "tier2"

    # List ordered by tier, then name.
    resp = await auth_client.get("/api/v1/services")
    assert resp.status_code == 200
    listed = resp.json()
    assert [s["slug"] for s in listed] == ["checkout-api", "billing"]

    # Get one.
    resp = await auth_client.get(f"/api/v1/services/{created['id']}")
    assert resp.status_code == 200
    assert resp.json()["name"] == "Checkout API"

    # Patch: rename, clear optional fields with null, change tier.
    resp = await auth_client.patch(
        f"/api/v1/services/{created['id']}",
        json={"name": "Checkout", "owner_email": None, "tier": "tier3"},
    )
    assert resp.status_code == 200
    patched = resp.json()
    assert patched["name"] == "Checkout"
    assert patched["owner_email"] is None
    assert patched["tier"] == "tier3"
    assert patched["repo_url"] == "https://github.com/acme/checkout"

    # Delete.
    resp = await auth_client.delete(f"/api/v1/services/{other['id']}")
    assert resp.status_code == 204
    resp = await auth_client.get(f"/api/v1/services/{other['id']}")
    assert resp.status_code == 404

    assert await _audit_actions("service") == [
        "service.create",
        "service.create",
        "service.update",
        "service.delete",
    ]


async def test_service_slug_rules(auth_client):
    # Explicit slug accepted.
    created = await _create_service(auth_client, name="Auth", slug="auth-service")
    assert created["slug"] == "auth-service"

    # Duplicate slug (derived or explicit) → 409.
    resp = await auth_client.post(
        "/api/v1/services", json={"name": "Auth!", "slug": "auth-service"}
    )
    assert resp.status_code == 409
    assert resp.json()["detail"] == "Slug already in use"

    # Patching to the service's own slug is fine (exclude_id).
    resp = await auth_client.patch(
        f"/api/v1/services/{created['id']}", json={"slug": "auth-service"}
    )
    assert resp.status_code == 200

    # Explicit slug that violates the pattern → 422.
    resp = await auth_client.post(
        "/api/v1/services", json={"name": "X", "slug": "Bad Slug!"}
    )
    assert resp.status_code == 422

    # Name from which no slug can be derived → 422 unless a slug is given.
    resp = await auth_client.post("/api/v1/services", json={"name": "!!!"})
    assert resp.status_code == 422
    resp = await auth_client.post(
        "/api/v1/services", json={"name": "!!!", "slug": "excl-mark"}
    )
    assert resp.status_code == 201

    # Empty name → 422.
    resp = await auth_client.post("/api/v1/services", json={"name": ""})
    assert resp.status_code == 422


async def test_service_field_validation(auth_client):
    # Oversized owner_email / description, invalid tier.
    resp = await auth_client.post(
        "/api/v1/services",
        json={"name": "A", "owner_email": "x" * 251 + "@test.io"},
    )
    assert resp.status_code == 422
    resp = await auth_client.post(
        "/api/v1/services", json={"name": "A", "description": "d" * 501}
    )
    assert resp.status_code == 422
    resp = await auth_client.post("/api/v1/services", json={"name": "A", "tier": "tier9"})
    assert resp.status_code == 422

    created = await _create_service(auth_client, name="Gateway")
    # Non-clearable fields reject explicit nulls on patch.
    for field in ("name", "slug", "tier"):
        resp = await auth_client.patch(
            f"/api/v1/services/{created['id']}", json={field: None}
        )
        assert resp.status_code == 422, field
    # Clearable fields accept null.
    resp = await auth_client.patch(
        f"/api/v1/services/{created['id']}",
        json={"owner_email": None, "repo_url": None, "description": None},
    )
    assert resp.status_code == 200
    assert resp.json()["owner_email"] is None


# --- Monitor links -------------------------------------------------------------------
async def test_monitor_link_unlink_and_audit(auth_client):
    service = await _create_service(auth_client)
    monitor = await _create_monitor(auth_client, name="API health")

    resp = await auth_client.post(
        f"/api/v1/services/{service['id']}/monitors/{monitor['id']}"
    )
    assert resp.status_code == 201
    linked = resp.json()
    assert linked["id"] == monitor["id"]
    assert linked["name"] == "API health"
    assert linked["url"] == "https://example.com"
    assert linked["is_active"] is True
    assert linked["last_status"] is None
    assert linked["last_checked_at"] is None

    # Duplicate link → 409.
    resp = await auth_client.post(
        f"/api/v1/services/{service['id']}/monitors/{monitor['id']}"
    )
    assert resp.status_code == 409
    assert resp.json()["detail"] == "Monitor already linked to this service"

    # Unknown / foreign monitor → 404.
    resp = await auth_client.post(
        f"/api/v1/services/{service['id']}/monitors/99999"
    )
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Monitor not found"
    other = await _register_extra_client("svc-other@test.io", "Svc Other Org")
    foreign_monitor = await _create_monitor(other, name="Foreign")
    resp = await auth_client.post(
        f"/api/v1/services/{service['id']}/monitors/{foreign_monitor['id']}"
    )
    assert resp.status_code == 404

    # Unlink, then unlink again → 404.
    resp = await auth_client.delete(
        f"/api/v1/services/{service['id']}/monitors/{monitor['id']}"
    )
    assert resp.status_code == 204
    resp = await auth_client.delete(
        f"/api/v1/services/{service['id']}/monitors/{monitor['id']}"
    )
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Monitor is not linked to this service"

    assert await _audit_actions("service") == [
        "service.create",
        "service.monitor.link",
        "service.monitor.unlink",
    ]


# --- Dependencies ---------------------------------------------------------------------
async def test_dependency_rules(auth_client):
    a = await _create_service(auth_client, name="Frontend")
    b = await _create_service(auth_client, name="API")
    c = await _create_service(auth_client, name="Database")

    # Frontend depends on API (default relationship hard).
    resp = await auth_client.post(
        f"/api/v1/services/{a['id']}/dependencies",
        json={"depends_on_service_id": b["id"]},
    )
    assert resp.status_code == 201
    edge = resp.json()
    assert edge["service_id"] == a["id"]
    assert edge["service_name"] == "Frontend"
    assert edge["depends_on_service_id"] == b["id"]
    assert edge["depends_on_name"] == "API"
    assert edge["relationship_type"] == "hard"

    # Explicit soft relationship.
    resp = await auth_client.post(
        f"/api/v1/services/{b['id']}/dependencies",
        json={"depends_on_service_id": c["id"], "relationship_type": "soft"},
    )
    assert resp.status_code == 201
    assert resp.json()["relationship_type"] == "soft"

    # Duplicate edge → 409.
    resp = await auth_client.post(
        f"/api/v1/services/{a['id']}/dependencies",
        json={"depends_on_service_id": b["id"]},
    )
    assert resp.status_code == 409
    assert resp.json()["detail"] == "Dependency already exists"

    # Self-dependency → 422.
    resp = await auth_client.post(
        f"/api/v1/services/{a['id']}/dependencies",
        json={"depends_on_service_id": a["id"]},
    )
    assert resp.status_code == 422
    assert resp.json()["detail"] == "A service cannot depend on itself"

    # Foreign / missing target → 404.
    other = await _register_extra_client("svc-dep@test.io", "Svc Dep Org")
    foreign_service = await _create_service(other, name="Foreign")
    resp = await auth_client.post(
        f"/api/v1/services/{a['id']}/dependencies",
        json={"depends_on_service_id": foreign_service["id"]},
    )
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Service not found"
    resp = await auth_client.post(
        f"/api/v1/services/{a['id']}/dependencies",
        json={"depends_on_service_id": 99999},
    )
    assert resp.status_code == 404

    # Direct cycle: API → Frontend would close Frontend → API → Frontend.
    resp = await auth_client.post(
        f"/api/v1/services/{b['id']}/dependencies",
        json={"depends_on_service_id": a["id"]},
    )
    assert resp.status_code == 422
    assert resp.json()["detail"] == "This dependency would create a cycle"

    # Indirect cycle: Database → Frontend (Frontend → API → Database).
    resp = await auth_client.post(
        f"/api/v1/services/{c['id']}/dependencies",
        json={"depends_on_service_id": a["id"]},
    )
    assert resp.status_code == 422
    assert resp.json()["detail"] == "This dependency would create a cycle"

    # Only the two successful dependency creates were audited (on top of
    # the three service creates).
    assert await _audit_actions("service") == [
        "service.create",
        "service.create",
        "service.create",
        "service.dependency.create",
        "service.dependency.create",
    ]


async def test_dependency_delete(auth_client):
    a = await _create_service(auth_client, name="Web")
    b = await _create_service(auth_client, name="Queue")
    c = await _create_service(auth_client, name="Cache")

    resp = await auth_client.post(
        f"/api/v1/services/{a['id']}/dependencies",
        json={"depends_on_service_id": b["id"]},
    )
    dep_id = resp.json()["id"]
    resp = await auth_client.post(
        f"/api/v1/services/{c['id']}/dependencies",
        json={"depends_on_service_id": b["id"]},
    )
    other_dep_id = resp.json()["id"]

    # Delete one edge of the pair; the other survives.
    resp = await auth_client.delete(
        f"/api/v1/services/{a['id']}/dependencies/{dep_id}"
    )
    assert resp.status_code == 204
    # Deleting again → 404.
    resp = await auth_client.delete(
        f"/api/v1/services/{a['id']}/dependencies/{dep_id}"
    )
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Dependency not found"
    # The edge belongs to another service → 404 via that service's path.
    resp = await auth_client.delete(
        f"/api/v1/services/{b['id']}/dependencies/{other_dep_id}"
    )
    assert resp.status_code == 404
    # …and via the owning service it still exists on the graph.
    resp = await auth_client.get("/api/v1/services/graph")
    edges = resp.json()["edges"]
    assert [(e["service_id"], e["depends_on_service_id"]) for e in edges] == [
        (c["id"], b["id"])
    ]

    assert await _audit_actions("service") == [
        "service.create",
        "service.create",
        "service.create",
        "service.dependency.create",
        "service.dependency.create",
        "service.dependency.delete",
    ]


# --- Graph & health ---------------------------------------------------------------------
async def test_graph_health_computation(auth_client):
    # Five monitors exceed the free-plan cap — simulate a paid plan.
    await _raise_monitor_limit()
    await _create_service(auth_client, name="Ghost")
    healthy = await _create_service(auth_client, name="Healthy")
    degraded = await _create_service(auth_client, name="Degraded")
    down = await _create_service(auth_client, name="Down")
    inactive = await _create_service(auth_client, name="Inactive")

    m_healthy = await _create_monitor(auth_client, name="H1")
    m_deg1 = await _create_monitor(auth_client, name="D1")
    m_deg2 = await _create_monitor(auth_client, name="D2")
    m_down = await _create_monitor(auth_client, name="X1")
    m_inactive = await _create_monitor(auth_client, name="I1")

    for service, monitor in [
        (healthy, m_healthy),
        (degraded, m_deg1),
        (degraded, m_deg2),
        (down, m_down),
        (inactive, m_inactive),
    ]:
        resp = await auth_client.post(
            f"/api/v1/services/{service['id']}/monitors/{monitor['id']}"
        )
        assert resp.status_code == 201

    await _set_monitor_status(m_healthy["id"], "up")
    await _set_monitor_status(m_deg1["id"], "degraded")
    await _set_monitor_status(m_deg2["id"], "up")
    await _set_monitor_status(m_down["id"], "down")
    # An inactive monitor never contributes a signal, even when it read "down".
    await _set_monitor_status(m_inactive["id"], "down", is_active=False)

    resp = await auth_client.get("/api/v1/services/graph")
    assert resp.status_code == 200
    graph = resp.json()
    by_name = {node["name"]: node for node in graph["nodes"]}
    assert graph["edges"] == []

    assert by_name["Ghost"]["health"]["status"] == "unknown"
    assert by_name["Ghost"]["health"]["monitors"] == []
    assert by_name["Healthy"]["health"]["status"] == "up"
    # Worst signal wins: degraded beats up.
    assert by_name["Degraded"]["health"]["status"] == "degraded"
    assert len(by_name["Degraded"]["health"]["monitors"]) == 2
    assert by_name["Down"]["health"]["status"] == "down"
    # Inactive monitor is listed but does not affect health.
    assert by_name["Inactive"]["health"]["status"] == "unknown"
    assert len(by_name["Inactive"]["health"]["monitors"]) == 1
    assert by_name["Inactive"]["health"]["monitors"][0]["is_active"] is False


async def test_graph_dependencies_and_impact(auth_client):
    # Chain: Frontend depends on API, API depends on Database.
    frontend = await _create_service(auth_client, name="Frontend")
    api = await _create_service(auth_client, name="API")
    database = await _create_service(auth_client, name="Database")
    for source, target in ((frontend, api), (api, database)):
        resp = await auth_client.post(
            f"/api/v1/services/{source['id']}/dependencies",
            json={"depends_on_service_id": target["id"]},
        )
        assert resp.status_code == 201

    m_database = await _create_monitor(auth_client, name="DB probe")
    resp = await auth_client.post(
        f"/api/v1/services/{database['id']}/monitors/{m_database['id']}"
    )
    assert resp.status_code == 201

    # Healthy: edges present, no impact anywhere.
    resp = await auth_client.get("/api/v1/services/graph")
    graph = resp.json()
    by_name = {node["name"]: node for node in graph["nodes"]}
    assert by_name["Frontend"]["dependencies"] == [api["id"]]
    assert by_name["Frontend"]["dependents"] == []
    assert by_name["Database"]["dependents"] == [api["id"]]
    assert by_name["Frontend"]["impacted_services"] == []
    assert {(e["service_id"], e["depends_on_service_id"]) for e in graph["edges"]} == {
        (frontend["id"], api["id"]),
        (api["id"], database["id"]),
    }

    # Database down → impact propagates transitively up the dependents.
    await _set_monitor_status(m_database["id"], "down")
    resp = await auth_client.get("/api/v1/services/graph")
    by_name = {node["name"]: node for node in resp.json()["nodes"]}
    assert by_name["Database"]["health"]["status"] == "down"
    assert sorted(by_name["Database"]["impacted_services"]) == sorted(
        [frontend["id"], api["id"]]
    )
    assert by_name["API"]["impacted_services"] == []
    assert by_name["Frontend"]["impacted_services"] == []


async def test_service_delete_cleans_links_and_dependencies(auth_client):
    frontend = await _create_service(auth_client, name="Frontend")
    api = await _create_service(auth_client, name="API")
    monitor = await _create_monitor(auth_client, name="FE probe")
    resp = await auth_client.post(
        f"/api/v1/services/{frontend['id']}/monitors/{monitor['id']}"
    )
    assert resp.status_code == 201
    resp = await auth_client.post(
        f"/api/v1/services/{frontend['id']}/dependencies",
        json={"depends_on_service_id": api["id"]},
    )
    assert resp.status_code == 201

    # Deleting the *target* removes the incoming edge; the source keeps
    # its monitor link.
    resp = await auth_client.delete(f"/api/v1/services/{api['id']}")
    assert resp.status_code == 204
    resp = await auth_client.get("/api/v1/services/graph")
    graph = resp.json()
    assert [node["name"] for node in graph["nodes"]] == ["Frontend"]
    assert graph["nodes"][0]["dependencies"] == []
    assert graph["edges"] == []
    assert [m["id"] for m in graph["nodes"][0]["health"]["monitors"]] == [
        monitor["id"]
    ]

    # Deleting the *source* removes its monitor links; the monitor itself
    # survives.
    resp = await auth_client.delete(f"/api/v1/services/{frontend['id']}")
    assert resp.status_code == 204
    resp = await auth_client.get("/api/v1/services/graph")
    assert resp.json() == {"nodes": [], "edges": []}
    resp = await auth_client.get(f"/api/v1/monitors/{monitor['id']}")
    assert resp.status_code == 200


# --- Isolation & auth ---------------------------------------------------------------------
async def test_org_isolation_and_anon(auth_client):
    service = await _create_service(auth_client, name="Shared name")
    monitor = await _create_monitor(auth_client, name="M1")
    resp = await auth_client.post(
        f"/api/v1/services/{service['id']}/monitors/{monitor['id']}"
    )
    assert resp.status_code == 201

    other = await _register_extra_client("svc-iso@test.io", "Svc Iso Org")
    # The other org sees only its own (empty) catalog.
    resp = await other.get("/api/v1/services")
    assert resp.status_code == 200
    assert resp.json() == []
    resp = await other.get("/api/v1/services/graph")
    assert resp.status_code == 200
    assert resp.json() == {"nodes": [], "edges": []}
    # Cross-org access 404s everywhere (PATCH needs a JSON body to get
    # past request validation and reach the org check).
    for method in ("get", "patch", "delete"):
        kwargs = {"json": {}} if method == "patch" else {}
        resp = await getattr(other, method)(
            f"/api/v1/services/{service['id']}", **kwargs
        )
        assert resp.status_code == 404, method
    other_service = await _create_service(other, name="Theirs")
    resp = await other.post(
        f"/api/v1/services/{other_service['id']}/monitors/{monitor['id']}"
    )
    assert resp.status_code == 404  # monitor belongs to the first org
    resp = await other.post(
        f"/api/v1/services/{other_service['id']}/dependencies",
        json={"depends_on_service_id": service["id"]},
    )
    assert resp.status_code == 404

    # Anonymous → 401.
    anon = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    for path in ("/api/v1/services", "/api/v1/services/graph"):
        resp = await anon.get(path)
        assert resp.status_code == 401, path
    resp = await anon.post("/api/v1/services", json={"name": "Nope"})
    assert resp.status_code == 401
