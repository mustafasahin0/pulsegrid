"""V8.3 tests: inbound alert integrations & webhook ingestion.

Covers:
- CRUD: create 201 (generated ingest_token; defaults: source_type
  generic, default_severity warning, auto_create_incident/is_active
  true, events_received 0), list ordering, get, patch (name /
  source_type / default_severity / auto_create_incident / is_active,
  422 on explicit nulls), delete 204 + 404s, audit trail
  (inbound_integration.create/update/delete)
- Validation + RBAC: bad name/source_type/severity 422; member 403 on
  mutations but 200 on reads, anonymous 401
- Org isolation: fresh org sees [], cross-org 404s on every endpoint
- Public ingest: auto_create_incident=true opens an incident (severity
  mapping critical→critical, default warning→major, info→minor) and
  links it to the event; fallbacks for missing title/severity/
  external_id; events_received counter
- Ingest rejections: auto_create_incident=false records events without
  incidents, inactive integration 403, unknown token 404, non-JSON
  body stored raw; event listing newest first; delete cascades events
"""
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import (
    AuditLog,
    InboundEvent,
    Organization,
)

BASE = "/api/v1/inbound-integrations"
INGEST = "/api/v1/ingest"


# --- Helpers ---------------------------------------------------------------------
async def _create_integration(auth_client, name: str = "Sentry", **overrides):
    resp = await auth_client.post(BASE, json={"name": name, **overrides})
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


async def _ingest(
    token: str, *, json_body: dict | None = None, raw_body: bytes | None = None
):
    """POST to the public ingest URL (anonymous — the token is the auth)."""
    ac = AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    )
    url = f"{INGEST}/{token}"
    if raw_body is not None:
        return await ac.post(url, content=raw_body)
    return await ac.post(url, json=json_body if json_body is not None else {})


# --- CRUD + audit ------------------------------------------------------------------
async def test_integration_crud_and_audit(auth_client):
    # Create with defaults.
    integration = await _create_integration(auth_client, "Grafana Cloud")
    assert integration["name"] == "Grafana Cloud"
    assert integration["source_type"] == "generic"
    assert integration["default_severity"] == "warning"
    assert integration["auto_create_incident"] is True
    assert integration["is_active"] is True
    assert integration["events_received"] == 0
    assert isinstance(integration["ingest_token"], str)
    assert len(integration["ingest_token"]) >= 32

    # Tokens are unique per integration.
    other = await _create_integration(auth_client, "Sentry")
    assert other["ingest_token"] != integration["ingest_token"]

    # List is ordered by id.
    listed = (await auth_client.get(BASE)).json()
    assert [row["id"] for row in listed] == [integration["id"], other["id"]]

    # Get.
    fetched = await auth_client.get(f"{BASE}/{integration['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["name"] == "Grafana Cloud"

    # Patch everything, including toggles via explicit false.
    patched = await auth_client.patch(
        f"{BASE}/{integration['id']}",
        json={
            "name": "Grafana Prod",
            "source_type": "grafana",
            "default_severity": "critical",
            "auto_create_incident": False,
            "is_active": False,
        },
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["name"] == "Grafana Prod"
    assert body["source_type"] == "grafana"
    assert body["default_severity"] == "critical"
    assert body["auto_create_incident"] is False
    assert body["is_active"] is False

    # Explicit nulls on NOT NULL columns are rejected.
    null_resp = await auth_client.patch(
        f"{BASE}/{integration['id']}", json={"name": None}
    )
    assert null_resp.status_code == 422

    # Delete → 204, then 404.
    deleted = await auth_client.delete(f"{BASE}/{integration['id']}")
    assert deleted.status_code == 204
    gone = await auth_client.get(f"{BASE}/{integration['id']}")
    assert gone.status_code == 404

    # Audit trail: one create for the survivor + one for the deleted row.
    actions = await _audit_actions("inbound_integration")
    assert actions.count("inbound_integration.create") == 2
    assert actions.count("inbound_integration.update") == 1
    assert actions.count("inbound_integration.delete") == 1


# --- Validation + RBAC ----------------------------------------------------------------
async def test_integration_validation_and_rbac(auth_client):
    # Field validation on create.
    assert (await auth_client.post(BASE, json={"name": ""})).status_code == 422
    assert (
        await auth_client.post(BASE, json={"name": "x" * 121})
    ).status_code == 422
    assert (
        await auth_client.post(BASE, json={"name": "Ok", "source_type": ""})
    ).status_code == 422
    assert (
        await auth_client.post(
            BASE, json={"name": "Ok", "default_severity": "exploded"}
        )
    ).status_code == 422

    integration = await _create_integration(auth_client)

    # A member can read everything but not mutate.
    member = await _make_member(auth_client, "member3@test.io", "Member Three")
    assert (await member.get(BASE)).status_code == 200
    assert (await member.get(f"{BASE}/{integration['id']}")).status_code == 200
    assert (
        await member.get(f"{BASE}/{integration['id']}/events")
    ).status_code == 200
    assert (
        await member.post(BASE, json={"name": "Nope"})
    ).status_code == 403
    assert (
        await member.patch(f"{BASE}/{integration['id']}", json={"name": "Nope"})
    ).status_code == 403
    assert (
        await member.delete(f"{BASE}/{integration['id']}")
    ).status_code == 403

    # Anonymous: 401 on every CRUD endpoint (ingest is public, tested separately).
    anon = AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    )
    assert (await anon.get(BASE)).status_code == 401
    assert (
        await anon.post(BASE, json={"name": "Nope"})
    ).status_code == 401


# --- Org isolation ---------------------------------------------------------------------
async def test_integration_org_isolation(auth_client):
    integration = await _create_integration(auth_client, "Stripe Alerts")

    other = await _register_extra_client("other3@test.io", "Other Org 3")
    assert (await other.get(BASE)).json() == []

    for method in ("get", "patch", "delete"):
        # PATCH needs a body to reach the handler (else 422 at parsing).
        resp = await getattr(other, method)(
            f"{BASE}/{integration['id']}",
            **({"json": {"name": "Hijacked"}} if method == "patch" else {}),
        )
        assert resp.status_code == 404, f"{method} leaked cross-org"
    events = await other.get(f"{BASE}/{integration['id']}/events")
    assert events.status_code == 404

    # The owner's integration survived the probes.
    intact = await auth_client.get(f"{BASE}/{integration['id']}")
    assert intact.status_code == 200
    assert intact.json()["name"] == "Stripe Alerts"


# --- Public ingest: auto-create incidents + fallbacks -----------------------------------
async def test_ingest_auto_create_incident(auth_client):
    integration = await _create_integration(auth_client, "Datadog")
    token = integration["ingest_token"]

    # Full payload: critical severity maps to a critical incident.
    resp = await _ingest(
        token,
        json_body={
            "title": "API error spike",
            "severity": "critical",
            "external_id": "ext-42",
        },
    )
    assert resp.status_code == 200, resp.text
    first = resp.json()
    assert set(first) == {"received", "event_id", "incident_id"}
    assert first["received"] is True
    assert first["incident_id"] is not None

    # Empty body: fallback title + the integration's default severity.
    resp = await _ingest(token, json_body={})
    assert resp.status_code == 200, resp.text
    second = resp.json()
    assert second["incident_id"] is not None

    # info severity maps to a minor incident.
    resp = await _ingest(token, json_body={"title": "Disk 80%", "severity": "info"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["incident_id"] is not None

    # The three incidents exist with the mapped severities and titles.
    incidents = (await auth_client.get("/api/v1/incidents")).json()
    by_id = {inc["id"]: inc for inc in incidents}
    assert by_id[first["incident_id"]]["title"] == "API error spike"
    assert by_id[first["incident_id"]]["severity"] == "critical"
    assert by_id[first["incident_id"]]["status"] == "investigating"
    assert by_id[second["incident_id"]]["title"] == "Datadog alert"
    assert by_id[second["incident_id"]]["severity"] == "major"
    assert by_id[resp.json()["incident_id"]]["title"] == "Disk 80%"
    assert by_id[resp.json()["incident_id"]]["severity"] == "minor"

    # The counter advanced and the event carries the parsed fields.
    fetched = (await auth_client.get(f"{BASE}/{integration['id']}")).json()
    assert fetched["events_received"] == 3
    events = (await auth_client.get(f"{BASE}/{integration['id']}/events")).json()
    newest = events[0]
    assert newest["title"] == "Disk 80%"
    assert newest["severity"] == "info"
    assert newest["external_id"] is None
    assert newest["incident_id"] == resp.json()["incident_id"]
    oldest = events[-1]
    assert oldest["external_id"] == "ext-42"
    assert "API error spike" in oldest["payload_json"]


# --- Ingest without auto-incident, rejections, listing, cascade ---------------------------
async def test_ingest_no_auto_incident_rejections_and_cascade(auth_client):
    integration = await _create_integration(
        auth_client, "Cron Job", auto_create_incident=False, source_type="custom"
    )
    token = integration["ingest_token"]

    # auto_create_incident=false: events are recorded, no incidents.
    first = await _ingest(token, json_body={"title": "Job late", "severity": "warning"})
    assert first.status_code == 200, first.text
    assert first.json()["incident_id"] is None
    second = await _ingest(token, json_body={"title": "Job late again"})
    assert second.status_code == 200, second.text

    # Non-JSON body: still stored (raw), fallback title/severity.
    raw = await _ingest(token, raw_body=b"total chaos")
    assert raw.status_code == 200, raw.text
    assert raw.json()["incident_id"] is None

    assert (await auth_client.get("/api/v1/incidents")).json() == []

    # Listing: newest first, raw payload preserved.
    events = (await auth_client.get(f"{BASE}/{integration['id']}/events")).json()
    assert [event["title"] for event in events] == [
        "Cron Job alert",
        "Job late again",
        "Job late",
    ]
    assert events[0]["payload_json"] == "total chaos"
    assert events[2]["severity"] == "warning"  # parsed from the payload
    assert all(event["integration_id"] == integration["id"] for event in events)

    fetched = (await auth_client.get(f"{BASE}/{integration['id']}")).json()
    assert fetched["events_received"] == 3

    # Inactive integration: 403; unknown token: 404.
    deactivated = await auth_client.patch(
        f"{BASE}/{integration['id']}", json={"is_active": False}
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False
    rejected = await _ingest(token, json_body={"title": "Should not land"})
    assert rejected.status_code == 403
    unknown = await _ingest("no-such-token", json_body={"title": "Ghost"})
    assert unknown.status_code == 404

    # Nothing new was recorded for the rejected calls.
    refetched = (await auth_client.get(f"{BASE}/{integration['id']}")).json()
    assert refetched["events_received"] == 3

    # Delete cascades the events (SQLite tests rely on the ORM cascade).
    deleted = await auth_client.delete(f"{BASE}/{integration['id']}")
    assert deleted.status_code == 204
    async with AsyncSessionLocal() as db:
        leftovers = (
            await db.scalars(select(InboundEvent).where(
                InboundEvent.integration_id == integration["id"]
            ))
        ).all()
    assert leftovers == []

    actions = await _audit_actions("inbound_integration")
    assert "inbound_integration.delete" in actions
