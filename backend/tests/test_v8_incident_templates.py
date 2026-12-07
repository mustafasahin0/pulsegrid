"""V8.4 tests: incident templates & quick-declare workflows.

Covers:
- CRUD: create 201 (slug derived from the name; defaults: severity
  major, is_public true, no message/runbook), explicit slug, 409 on
  duplicate slug, 422 on undivable/invalid slug, list ordering, get,
  patch (rename / slug / severity / message / is_public, explicit-null
  clearing of default_message & default_runbook_id, 422 on explicit
  nulls for NOT NULL columns), delete 204 + 404s, audit trail
  (incident_template.create/update/delete)
- Validation + RBAC: bad name/title/severity 422; member 403 on
  mutations (including declare) but 200 on reads, anonymous 401
- Org isolation: fresh org sees [], cross-org 404s on every endpoint,
  cross-org runbook/monitor rejected at create/declare time
- Quick-declare: defaults produce the incident + initial update;
  per-call overrides (title/severity/message/is_public/monitor_id);
  explicit null message declares without an initial update
- Runbook auto-attachment: default runbook starts an in-progress run
  (runbook_run_id in the response, visible under the incident's
  runbooks); a dangling runbook reference skips the attachment instead
  of failing the declare
"""
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import (
    AuditLog,
    Organization,
)

BASE = "/api/v1/incident-templates"

STEPS = [
    {"title": "Acknowledge the incident"},
    {"title": "Check database replicas"},
]


# --- Helpers ---------------------------------------------------------------------
async def _create_template(auth_client, name: str = "Database outage", **overrides):
    payload = {"name": name, "default_title": f"{name} — declared"}
    payload.update(overrides)
    resp = await auth_client.post(BASE, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_runbook(auth_client, name: str = "Database outage runbook"):
    resp = await auth_client.post(
        "/api/v1/runbooks", json={"name": name, "steps": STEPS}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_monitor(auth_client, name: str = "Website"):
    resp = await auth_client.post(
        "/api/v1/monitors",
        json={"name": name, "url": "https://example.com", "monitor_type": "http"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _declare(auth_client, template_id: int, **overrides):
    resp = await auth_client.post(f"{BASE}/{template_id}/declare", json=overrides)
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


# --- CRUD + audit ------------------------------------------------------------------
async def test_template_crud_and_audit(auth_client):
    me = (await auth_client.get("/api/v1/auth/me")).json()

    # Create with defaults: slug derived from the name.
    template = await _create_template(auth_client, "Database Outage!")
    assert template["name"] == "Database Outage!"
    assert template["slug"] == "database-outage"
    assert template["default_title"] == "Database Outage! — declared"
    assert template["default_severity"] == "major"
    assert template["default_message"] is None
    assert template["is_public"] is True
    assert template["default_runbook_id"] is None
    assert template["created_by_id"] == me["user"]["id"]

    # Explicit slug + full defaults.
    runbook = await _create_runbook(auth_client)
    explicit = await _create_template(
        auth_client,
        "Cache Stampede",
        slug="cache-stampede",
        default_severity="critical",
        default_message="Redis cluster overloaded",
        is_public=False,
        default_runbook_id=runbook["id"],
    )
    assert explicit["slug"] == "cache-stampede"
    assert explicit["default_severity"] == "critical"
    assert explicit["is_public"] is False
    assert explicit["default_runbook_id"] == runbook["id"]

    # Slug collisions 409; undivable / invalid slugs 422.
    clash = await auth_client.post(
        BASE,
        json={"name": "Other", "default_title": "t", "slug": "database-outage"},
    )
    assert clash.status_code == 409
    undivable = await auth_client.post(
        BASE, json={"name": "!!!", "default_title": "t"}
    )
    assert undivable.status_code == 422
    invalid = await auth_client.post(
        BASE,
        json={"name": "Ok", "default_title": "t", "slug": "Bad_Slug"},
    )
    assert invalid.status_code == 422

    # List is ordered by name (Cache Stampede before Database Outage!).
    listed = (await auth_client.get(BASE)).json()
    assert [row["name"] for row in listed] == ["Cache Stampede", "Database Outage!"]

    # Get.
    fetched = await auth_client.get(f"{BASE}/{template['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["slug"] == "database-outage"

    # Patch: rename, slug, severity, message, is_public, runbook.
    patched = await auth_client.patch(
        f"{BASE}/{template['id']}",
        json={
            "name": "DB Outage",
            "slug": "db-outage",
            "default_title": "Database outage declared",
            "default_severity": "minor",
            "default_message": "Primary unreachable",
            "is_public": False,
        },
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["name"] == "DB Outage"
    assert body["slug"] == "db-outage"
    assert body["default_title"] == "Database outage declared"
    assert body["default_severity"] == "minor"
    assert body["default_message"] == "Primary unreachable"
    assert body["is_public"] is False

    # Nullable fields clear via explicit null; NOT NULL columns reject it.
    cleared = await auth_client.patch(
        f"{BASE}/{template['id']}",
        json={"default_message": None, "default_runbook_id": None},
    )
    assert cleared.status_code == 200
    assert cleared.json()["default_message"] is None
    for field in ("name", "slug", "default_title", "default_severity", "is_public"):
        null_resp = await auth_client.patch(
            f"{BASE}/{template['id']}", json={field: None}
        )
        assert null_resp.status_code == 422, field

    # Slug uniqueness on patch (excluding self): colliding slug 409,
    # keeping the current slug is fine.
    collide = await auth_client.patch(
        f"{BASE}/{template['id']}", json={"slug": "cache-stampede"}
    )
    assert collide.status_code == 409
    keep = await auth_client.patch(
        f"{BASE}/{template['id']}", json={"slug": "db-outage"}
    )
    assert keep.status_code == 200

    # Delete → 204, then 404.
    deleted = await auth_client.delete(f"{BASE}/{template['id']}")
    assert deleted.status_code == 204
    gone = await auth_client.get(f"{BASE}/{template['id']}")
    assert gone.status_code == 404

    # Audit trail: two creates + one delete for the templates; three
    # successful updates (patch, null-clear, slug-keep) — the 422 null
    # probes and the 409 slug collision never reach the audit.
    actions = await _audit_actions("incident_template")
    assert actions.count("incident_template.create") == 2
    assert actions.count("incident_template.update") == 3
    assert actions.count("incident_template.delete") == 1


# --- Validation + RBAC ----------------------------------------------------------------
async def test_template_validation_and_rbac(auth_client):
    # Field validation on create.
    assert (
        await auth_client.post(BASE, json={"name": "", "default_title": "t"})
    ).status_code == 422
    assert (
        await auth_client.post(BASE, json={"name": "Ok"})
    ).status_code == 422  # default_title required
    assert (
        await auth_client.post(
            BASE, json={"name": "x" * 121, "default_title": "t"}
        )
    ).status_code == 422
    assert (
        await auth_client.post(
            BASE, json={"name": "Ok", "default_title": "t", "default_severity": "exploded"}
        )
    ).status_code == 422

    template = await _create_template(auth_client)

    # A member can read everything but not mutate — declare included.
    member = await _make_member(auth_client, "member4@test.io", "Member Four")
    assert (await member.get(BASE)).status_code == 200
    assert (await member.get(f"{BASE}/{template['id']}")).status_code == 200
    assert (
        await member.post(BASE, json={"name": "Nope", "default_title": "t"})
    ).status_code == 403
    assert (
        await member.patch(f"{BASE}/{template['id']}", json={"name": "Nope"})
    ).status_code == 403
    assert (
        await member.delete(f"{BASE}/{template['id']}")
    ).status_code == 403
    assert (
        await member.post(f"{BASE}/{template['id']}/declare", json={})
    ).status_code == 403

    # Anonymous: 401 on every endpoint.
    anon = AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    )
    assert (await anon.get(BASE)).status_code == 401
    assert (
        await anon.post(BASE, json={"name": "Nope", "default_title": "t"})
    ).status_code == 401
    assert (
        await anon.post(f"{BASE}/{template['id']}/declare", json={})
    ).status_code == 401

    # Nothing mutated: still one incident-free template.
    assert (await auth_client.get("/api/v1/incidents")).json() == []


# --- Org isolation ---------------------------------------------------------------------
async def test_template_org_isolation(auth_client):
    template = await _create_template(auth_client, "Stripe Outage")

    other = await _register_extra_client("other4@test.io", "Other Org 4")
    assert (await other.get(BASE)).json() == []

    for method in ("get", "patch", "delete"):
        # PATCH needs a body to reach the handler (else 422 at parsing).
        resp = await getattr(other, method)(
            f"{BASE}/{template['id']}",
            **({"json": {"name": "Hijacked"}} if method == "patch" else {}),
        )
        assert resp.status_code == 404, f"{method} leaked cross-org"
    declare = await other.post(f"{BASE}/{template['id']}/declare", json={})
    assert declare.status_code == 404
    assert (await other.get("/api/v1/incidents")).json() == []

    # Cross-org runbook at create time and cross-org monitor at declare
    # time are rejected (both 404, no leak of existence).
    other_runbook = await _create_runbook(other, "Other runbook")
    cross_runbook = await auth_client.post(
        BASE,
        json={
            "name": "Sneaky",
            "default_title": "t",
            "default_runbook_id": other_runbook["id"],
        },
    )
    assert cross_runbook.status_code == 404
    other_monitor = await _create_monitor(other, "Other site")
    cross_monitor = await auth_client.post(
        f"{BASE}/{template['id']}/declare", json={"monitor_id": other_monitor["id"]}
    )
    assert cross_monitor.status_code == 404
    assert (await auth_client.get("/api/v1/incidents")).json() == []

    # The owner's template survived the probes.
    intact = await auth_client.get(f"{BASE}/{template['id']}")
    assert intact.status_code == 200
    assert intact.json()["name"] == "Stripe Outage"


# --- Quick-declare: defaults & overrides ------------------------------------------------
async def test_declare_defaults_and_overrides(auth_client):
    template = await _create_template(
        auth_client,
        "Database Outage",
        default_title="Database outage",
        default_severity="major",
        default_message="DB primary unreachable",
    )

    # Declare with no overrides: defaults flow into the incident + update.
    declared = await _declare(auth_client, template["id"])
    incident = declared["incident"]
    assert declared["runbook_run_id"] is None
    assert incident["title"] == "Database outage"
    assert incident["severity"] == "major"
    assert incident["status"] == "investigating"
    updates = (await auth_client.get(f"/api/v1/incidents/{incident['id']}/updates")).json()
    assert len(updates) == 1
    assert updates[0]["message"] == "DB primary unreachable"
    assert updates[0]["is_public"] is True
    assert updates[0]["status"] == "investigating"

    # Every override wins; the monitor override links the incident.
    monitor = await _create_monitor(auth_client, "API")
    overridden = await _declare(
        auth_client,
        template["id"],
        title="Database outage — full failover",
        severity="critical",
        message="Failing over to replica-2",
        is_public=False,
        monitor_id=monitor["id"],
    )
    inc2 = overridden["incident"]
    assert inc2["title"] == "Database outage — full failover"
    assert inc2["severity"] == "critical"
    assert inc2["monitor_id"] == monitor["id"]
    updates2 = (await auth_client.get(f"/api/v1/incidents/{inc2['id']}/updates")).json()
    assert len(updates2) == 1
    assert updates2[0]["message"] == "Failing over to replica-2"
    assert updates2[0]["is_public"] is False

    # An explicit null message declares without an initial update.
    silent = await _declare(auth_client, template["id"], message=None)
    silent_updates = (
        await auth_client.get(f"/api/v1/incidents/{silent['incident']['id']}/updates")
    ).json()
    assert silent_updates == []

    # The incidents show up in the org's incident list.
    incidents = (await auth_client.get("/api/v1/incidents")).json()
    assert {inc["id"] for inc in incidents} == {
        incident["id"],
        inc2["id"],
        silent["incident"]["id"],
    }

    actions = await _audit_actions("incident_template")
    assert actions.count("incident_template.declare") == 3


# --- Runbook auto-attachment ---------------------------------------------------------------
async def test_declare_runbook_attachment(auth_client):
    runbook = await _create_runbook(auth_client, "DB failover runbook")
    template = await _create_template(
        auth_client,
        "Database Outage",
        default_runbook_id=runbook["id"],
    )

    # Declare: the default runbook starts an in-progress run.
    declared = await _declare(auth_client, template["id"])
    assert declared["runbook_run_id"] is not None
    runs = (
        await auth_client.get(f"/api/v1/incidents/{declared['incident']['id']}/runbooks")
    ).json()
    assert len(runs) == 1
    assert runs[0]["id"] == declared["runbook_run_id"]
    assert runs[0]["runbook_id"] == runbook["id"]
    assert runs[0]["runbook_name"] == "DB failover runbook"
    assert runs[0]["status"] == "in_progress"
    assert runs[0]["completed_steps"] == []

    # A template without a default runbook declares with runbook_run_id None.
    plain = await _create_template(auth_client, "Plain Outage")
    plain_declared = await _declare(auth_client, plain["id"])
    assert plain_declared["runbook_run_id"] is None

    # Dangling reference (runbook deleted after the template was saved):
    # the declare still succeeds, just without the attachment.
    deleted = await auth_client.delete(f"/api/v1/runbooks/{runbook['id']}")
    assert deleted.status_code == 204
    dangling = await _declare(auth_client, template["id"])
    assert dangling["runbook_run_id"] is None
    assert dangling["incident"]["title"] == "Database Outage — declared"
    dangling_runs = (
        await auth_client.get(f"/api/v1/incidents/{dangling['incident']['id']}/runbooks")
    ).json()
    assert dangling_runs == []

    actions = await _audit_actions("incident_template")
    assert actions.count("incident_template.declare") == 3
