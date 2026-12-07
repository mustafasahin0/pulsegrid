"""V10.4 tests: unified global search & saved queries.

Covers:
- Search hits all five entity types (monitors, incidents, services,
  runbooks, deployments) with per-type display fields
- Case-insensitive matching (both directions)
- Type filtering: single type, multiple types, duplicates and
  surrounding whitespace tolerated; response contains only the
  requested groups
- Validation: missing/blank/overlong ``q`` 422; unknown/empty
  ``types`` 422; anonymous 401 on search and saved-search routes
- Org isolation: other orgs' monitors/incidents are invisible
- Saved CRUD: explicit + default entity types (deployments excluded
  from the default), alphabetical list, get, patch (name keeps
  query; entity_types replace), delete → 404 after, audit trail
  (saved_search.create/update/delete)
- Saved validation: blank/overlong name & query, empty/unknown/
  non-list entity types 422; patch rejects explicit nulls but
  accepts an empty patch
- User isolation: saved searches are personal — another user in the
  same org sees neither the list nor the row (404), yet plain
  members can fully CRUD their own (member-writable)
- Org isolation for saved searches: other org sees an empty list and
  404s on our rows
"""
from datetime import UTC, datetime, timedelta

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import (
    AuditLog,
    Incident,
    Organization,
)

SEARCH = "/api/v1/search"
SAVED = "/api/v1/search/saved"


# --- Helpers ---------------------------------------------------------------------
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


async def _make_member(auth_client, email: str, name: str) -> AsyncClient:
    """Invite + accept as a plain member; returns the client."""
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
    return ac


async def _create_monitor(auth_client, name: str, **overrides) -> dict:
    payload = {"name": name, "url": f"https://{name.lower()}.test.io/health"}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/monitors", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_service(auth_client, name: str) -> dict:
    resp = await auth_client.post("/api/v1/services", json={"name": name})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_runbook(auth_client, name: str) -> dict:
    resp = await auth_client.post("/api/v1/runbooks", json={"name": name})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_deployment(auth_client, version: str, **overrides) -> dict:
    payload = {"version": version}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/deployments", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _seed_incident(
    *,
    org_name: str = "Test Org",
    title: str = "Seed outage",
    severity: str = "major",
    incident_status: str = "investigating",
) -> int:
    """Insert an incident row directly (no monitor/heartbeat required)."""
    started = datetime.now(UTC) - timedelta(minutes=30)
    async with AsyncSessionLocal() as db:
        org_id = await db.scalar(
            select(Organization.id).where(Organization.name == org_name)
        )
        incident = Incident(
            org_id=org_id,
            title=title,
            severity=severity,
            status=incident_status,
            started_at=started,
        )
        db.add(incident)
        await db.commit()
        await db.refresh(incident)
        return incident.id


async def _search(auth_client, q: str, **params) -> dict:
    resp = await auth_client.get(SEARCH, params={"q": q, **params})
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _save(auth_client, name: str, query: str, **extra) -> dict:
    payload = {"name": name, "query": query}
    payload.update(extra)
    resp = await auth_client.post(SAVED, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _saved_list(auth_client) -> list[dict]:
    resp = await auth_client.get(SAVED)
    assert resp.status_code == 200, resp.text
    return resp.json()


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


# --- search ----------------------------------------------------------------------
async def test_search_hits_all_entity_types(auth_client):
    monitor = await _create_monitor(auth_client, "Zephyr API")
    incident_id = await _seed_incident(
        title="Zephyr checkout outage", severity="critical", incident_status="open"
    )
    service = await _create_service(auth_client, "Zephyr Payments")
    runbook = await _create_runbook(auth_client, "Zephyr Failover")
    deployment = await _create_deployment(
        auth_client, "v2.3.1-zephyr", summary="Shipped the zephyr rollout"
    )

    body = await _search(auth_client, "zephyr")
    assert body["query"] == "zephyr"
    assert set(body["results"]) == {
        "monitors",
        "incidents",
        "services",
        "runbooks",
        "deployments",
    }
    assert body["total"] == 5

    monitors = body["results"]["monitors"]
    assert monitors["count"] == 1
    item = monitors["items"][0]
    assert item["id"] == monitor["id"]
    assert item["title"] == "Zephyr API"
    assert item["subtitle"] == monitor["url"]

    incidents = body["results"]["incidents"]
    assert incidents["count"] == 1
    item = incidents["items"][0]
    assert item["id"] == incident_id
    assert item["title"] == "Zephyr checkout outage"
    assert item["severity"] == "critical"
    assert item["status"] == "open"

    services = body["results"]["services"]
    assert services["count"] == 1
    item = services["items"][0]
    assert item["id"] == service["id"]
    assert item["title"] == "Zephyr Payments"
    assert item["subtitle"] == service["tier"]

    runbooks = body["results"]["runbooks"]
    assert runbooks["count"] == 1
    item = runbooks["items"][0]
    assert item["id"] == runbook["id"]
    assert item["title"] == "Zephyr Failover"
    assert item["subtitle"] == runbook["slug"]

    deployments = body["results"]["deployments"]
    assert deployments["count"] == 1
    item = deployments["items"][0]
    assert item["id"] == deployment["id"]
    assert item["title"] == "v2.3.1-zephyr"
    assert item["status"] == "succeeded"


async def test_search_is_case_insensitive(auth_client):
    await _create_monitor(auth_client, "Payment Gateway")
    await _seed_incident(title="payment gateway latency spike")

    upper = await _search(auth_client, "PAYMENT")
    assert upper["results"]["monitors"]["count"] == 1
    assert upper["results"]["incidents"]["count"] == 1

    lower = await _search(auth_client, "gateway")
    assert lower["results"]["monitors"]["count"] == 1
    assert lower["results"]["incidents"]["count"] == 1

    # Substring inside a longer token matches too.
    mixed = await _search(auth_client, "Payment Gateway")
    assert mixed["total"] == 2


async def test_search_type_filtering(auth_client):
    await _create_monitor(auth_client, "Zephyr API")
    await _seed_incident(title="Zephyr outage")
    await _create_service(auth_client, "Zephyr Payments")

    only_monitors = await _search(auth_client, "zephyr", types="monitors")
    assert set(only_monitors["results"]) == {"monitors"}
    assert only_monitors["total"] == 1

    two_types = await _search(auth_client, "zephyr", types="services,incidents")
    assert set(two_types["results"]) == {"services", "incidents"}
    assert two_types["total"] == 2

    # Duplicates collapse; surrounding whitespace is tolerated.
    deduped = await _search(auth_client, "zephyr", types="monitors,monitors")
    assert set(deduped["results"]) == {"monitors"}
    spaced = await _search(auth_client, "zephyr", types=" monitors , incidents ")
    assert set(spaced["results"]) == {"monitors", "incidents"}


async def test_search_validation_and_anonymous(auth_client):
    # Missing / blank / whitespace-only / overlong query → 422.
    resp = await auth_client.get(SEARCH)
    assert resp.status_code == 422
    for bad_q in ("", "   ", "a" * 201):
        resp = await auth_client.get(SEARCH, params={"q": bad_q})
        assert resp.status_code == 422, bad_q

    # Unknown entity type / empty selection → 422.
    resp = await auth_client.get(SEARCH, params={"q": "x", "types": "widgets"})
    assert resp.status_code == 422
    resp = await auth_client.get(SEARCH, params={"q": "x", "types": ""})
    assert resp.status_code == 422

    # Anonymous → 401 on search and every saved-search route.
    anon = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    assert (await anon.get(SEARCH, params={"q": "x"})).status_code == 401
    assert (await anon.get(SAVED)).status_code == 401
    assert (
        await anon.post(SAVED, json={"name": "n", "query": "q"})
    ).status_code == 401


async def test_search_org_isolation(auth_client):
    await _create_monitor(auth_client, "Internal Only Monitor")
    await _seed_incident(title="Internal only outage")

    other = await _register_extra_client("other-search@test.io", "Search Other Org")
    body = await _search(other, "internal")
    assert body["total"] == 0
    assert all(group["count"] == 0 for group in body["results"].values())

    # The other org sees only its own rows.
    await _create_monitor(other, "Internal Other Monitor")
    await _seed_incident(
        org_name="Search Other Org", title="internal other org outage"
    )
    body = await _search(other, "internal")
    assert body["total"] == 2


# --- saved searches ---------------------------------------------------------------
async def test_saved_search_crud_and_audit(auth_client):
    created = await _save(
        auth_client,
        "beta query",
        "zephyr",
        entity_types=["monitors", "deployments"],
    )
    assert created["org_id"] > 0
    assert created["user_id"] > 0
    assert created["name"] == "beta query"
    assert created["query"] == "zephyr"
    assert created["entity_types"] == ["monitors", "deployments"]

    # Omitted entity_types → the four browseable types (no deployments).
    default = await _save(auth_client, "alpha query", "payments")
    assert default["entity_types"] == ["monitors", "incidents", "services", "runbooks"]

    # List is alphabetical by name.
    listed = await _saved_list(auth_client)
    assert [s["name"] for s in listed] == ["alpha query", "beta query"]

    fetched = await auth_client.get(f"{SAVED}/{created['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["query"] == "zephyr"

    patched = await auth_client.patch(
        f"{SAVED}/{default['id']}", json={"name": "alpha renamed"}
    )
    assert patched.status_code == 200
    assert patched.json()["name"] == "alpha renamed"
    assert patched.json()["query"] == "payments"  # untouched
    types_patched = await auth_client.patch(
        f"{SAVED}/{default['id']}", json={"entity_types": ["services"]}
    )
    assert types_patched.status_code == 200
    assert types_patched.json()["entity_types"] == ["services"]

    deleted = await auth_client.delete(f"{SAVED}/{created['id']}")
    assert deleted.status_code == 204
    gone = await auth_client.get(f"{SAVED}/{created['id']}")
    assert gone.status_code == 404

    assert await _audit_actions("saved_search") == [
        "saved_search.create",
        "saved_search.create",
        "saved_search.update",
        "saved_search.update",
        "saved_search.delete",
    ]


async def test_saved_search_validation(auth_client):
    # Name / query bounds and emptiness.
    for payload in (
        {"name": "", "query": "q"},
        {"name": "x" * 121, "query": "q"},
        {"name": "n", "query": ""},
        {"name": "n", "query": "q" * 501},
    ):
        resp = await auth_client.post(SAVED, json=payload)
        assert resp.status_code == 422, payload

    # Entity types: empty, unknown, wrong shape.
    for bad in ([], ["widgets"], "monitors"):
        resp = await auth_client.post(
            SAVED, json={"name": "n", "query": "q", "entity_types": bad}
        )
        assert resp.status_code == 422, bad

    created = await _save(auth_client, "patchable", "q")
    # Explicit nulls are rejected (NOT NULL columns)...
    for payload in ({"name": None}, {"query": None}, {"entity_types": None}):
        resp = await auth_client.patch(f"{SAVED}/{created['id']}", json=payload)
        assert resp.status_code == 422, payload
    # ...but an empty patch is a no-op success.
    resp = await auth_client.patch(f"{SAVED}/{created['id']}", json={})
    assert resp.status_code == 200
    assert resp.json()["name"] == "patchable"


async def test_saved_search_user_isolation_and_member_access(auth_client):
    mine = await _save(auth_client, "A query", "zephyr")

    member = await _make_member(auth_client, "search-member@test.io", "Search Member")
    # A fresh member starts with an empty list of their own...
    assert await _saved_list(member) == []
    # ...and cannot touch another user's row even in the same org.
    assert (await member.get(f"{SAVED}/{mine['id']}")).status_code == 404
    assert (
        await member.patch(f"{SAVED}/{mine['id']}", json={"name": "hijack"})
    ).status_code == 404
    assert (await member.delete(f"{SAVED}/{mine['id']}")).status_code == 404

    # Saved searches are member-writable: full CRUD on their own rows.
    theirs = await _save(member, "B query", "payments")
    listed = await _saved_list(member)
    assert [s["name"] for s in listed] == ["B query"]
    assert (await member.get(f"{SAVED}/{theirs['id']}")).status_code == 200
    patched = await member.patch(f"{SAVED}/{theirs['id']}", json={"query": "updated"})
    assert patched.status_code == 200
    assert patched.json()["query"] == "updated"
    assert (await member.delete(f"{SAVED}/{theirs['id']}")).status_code == 204

    # The owner's row is untouched throughout.
    assert await _saved_list(auth_client) != []
    assert (await auth_client.get(f"{SAVED}/{mine['id']}")).status_code == 200


async def test_saved_search_org_isolation(auth_client):
    mine = await _save(auth_client, "secret query", "zephyr")

    other = await _register_extra_client("other-saved@test.io", "Saved Other Org")
    assert await _saved_list(other) == []
    assert (await other.get(f"{SAVED}/{mine['id']}")).status_code == 404
    assert (
        await other.patch(f"{SAVED}/{mine['id']}", json={"name": "hijack"})
    ).status_code == 404
    assert (await other.delete(f"{SAVED}/{mine['id']}")).status_code == 404
