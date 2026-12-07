"""V7.3 tests: incident roles & SLA metrics (MTTA / MTTR).

Covers:
- Incident role assignment: assign 201 (with joined user display fields),
  duplicate-role 409, same user in a second role 201, list ordering,
  remove 204 + re-remove 404, cross-incident role_id 404, audit trail
  (incident_role.assign/remove)
- Role validation: invalid role 422, non-member user 404, foreign
  incident 404, member (non-writer) 403, anonymous 401
- SLA policy CRUD: defaults 15/120, explicit targets, duplicate severity
  409, invalid severity / zero minutes 422, list ordering, patch +
  null-target 422, delete 204 + 404s, audit trail (sla_policy.*)
- SLA policy org isolation (cross-org 404s, empty list for a fresh org)
  and anonymous 401s
- Metrics: empty-org defaults (3 severity buckets, 15/120 targets, None
  rates), MTTA/MTTR averages over acked/resolved incidents, compliance
  counts + rates by severity against defaults, policy override changing
  targets/rates, route registered before /{incident_id}, org isolation
"""
from datetime import timedelta

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import AuditLog, Incident, Organization


# --- Helpers ---------------------------------------------------------------------
async def _create_monitor(auth_client, name: str = "Website"):
    resp = await auth_client.post(
        "/api/v1/monitors",
        json={"name": name, "url": "https://example.com", "monitor_type": "http"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_incident(auth_client, monitor_id: int, title: str, severity: str):
    resp = await auth_client.post(
        "/api/v1/incidents", json={"monitor_id": monitor_id, "title": title, "severity": severity}
    )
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


async def _make_member(auth_client, email: str, name: str) -> tuple[AsyncClient, int]:
    """Invite + accept as a plain member; returns (client, user_id)."""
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


async def _owner_user_id(auth_client) -> int:
    me = await auth_client.get("/api/v1/auth/me")
    assert me.status_code == 200, me.text
    return me.json()["user"]["id"]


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


async def _set_incident_times(
    incident_id: int,
    *,
    ack_minutes: float | None = None,
    resolve_minutes: float | None = None,
    status: str | None = None,
) -> None:
    """Backdate acknowledgement / resolution relative to started_at —
    the API never produces old timestamps in tests."""
    async with AsyncSessionLocal() as db:
        incident = await db.get(Incident, incident_id)
        started = incident.started_at
        assert started is not None
        if ack_minutes is not None:
            incident.acknowledged_at = started + timedelta(minutes=ack_minutes)
        if resolve_minutes is not None:
            incident.resolved_at = started + timedelta(minutes=resolve_minutes)
        if status is not None:
            incident.status = status
        await db.commit()


async def _metrics(client) -> dict:
    resp = await client.get("/api/v1/incidents/metrics")
    assert resp.status_code == 200, resp.text
    return resp.json()


def _severity(metrics: dict, name: str) -> dict:
    return next(row for row in metrics["by_severity"] if row["severity"] == name)


# --- Incident roles ----------------------------------------------------------------
async def test_incident_role_assign_list_remove_and_audit(auth_client):
    owner_id = await _owner_user_id(auth_client)
    _, teammate_id = await _make_member(auth_client, "responder@test.io", "Teammate T")

    monitor = await _create_monitor(auth_client)
    incident_a = await _create_incident(auth_client, monitor["id"], "Outage A", "critical")
    incident_b = await _create_incident(auth_client, monitor["id"], "Outage B", "minor")

    # Assign the teammate as commander.
    resp = await auth_client.post(
        f"/api/v1/incidents/{incident_a['id']}/roles",
        json={"user_id": teammate_id, "role": "commander"},
    )
    assert resp.status_code == 201, resp.text
    commander = resp.json()
    assert commander["incident_id"] == incident_a["id"]
    assert commander["user_id"] == teammate_id
    assert commander["role"] == "commander"
    assert commander["user_email"] == "responder@test.io"
    assert commander["user_name"] == "Teammate T"
    assert commander["assigned_at"]

    # The same role on the same incident is a conflict.
    resp = await auth_client.post(
        f"/api/v1/incidents/{incident_a['id']}/roles",
        json={"user_id": owner_id, "role": "commander"},
    )
    assert resp.status_code == 409
    assert "already assigned" in resp.json()["detail"]

    # The same user *may* hold a second role.
    resp = await auth_client.post(
        f"/api/v1/incidents/{incident_a['id']}/roles",
        json={"user_id": teammate_id, "role": "responder"},
    )
    assert resp.status_code == 201, resp.text
    responder = resp.json()

    # Listing shows both, ordered by assignment time.
    resp = await auth_client.get(f"/api/v1/incidents/{incident_a['id']}/roles")
    assert resp.status_code == 200
    roles = resp.json()
    assert [r["role"] for r in roles] == ["commander", "responder"]

    # A role_id from another incident does not delete through this path.
    resp = await auth_client.delete(f"/api/v1/incidents/{incident_b['id']}/roles/{commander['id']}")
    assert resp.status_code == 404

    resp = await auth_client.delete(f"/api/v1/incidents/{incident_a['id']}/roles/{commander['id']}")
    assert resp.status_code == 204
    # Re-removing is a 404.
    resp = await auth_client.delete(f"/api/v1/incidents/{incident_a['id']}/roles/{commander['id']}")
    assert resp.status_code == 404

    resp = await auth_client.get(f"/api/v1/incidents/{incident_a['id']}/roles")
    assert [r["id"] for r in resp.json()] == [responder["id"]]

    assert await _audit_actions("incident_role") == [
        "incident_role.assign",
        "incident_role.assign",
        "incident_role.remove",
    ]


async def test_incident_role_validation_and_rbac(auth_client):
    owner_id = await _owner_user_id(auth_client)
    other = await _register_extra_client(" outsider@test.io", "Outside Org")
    other_monitor = await _create_monitor(other, name="Outside Site")
    other_incident = await _create_incident(other, other_monitor["id"], "Theirs", "major")

    monitor = await _create_monitor(auth_client)
    incident = await _create_incident(auth_client, monitor["id"], "Ours", "major")

    # Invalid role -> 422 (Literal validation).
    resp = await auth_client.post(
        f"/api/v1/incidents/{incident['id']}/roles",
        json={"user_id": owner_id, "role": "boss"},
    )
    assert resp.status_code == 422

    # A user outside the org cannot be assigned -> 404.
    other_me = await other.get("/api/v1/auth/me")
    resp = await auth_client.post(
        f"/api/v1/incidents/{incident['id']}/roles",
        json={"user_id": other_me.json()["user"]["id"], "role": "comms"},
    )
    assert resp.status_code == 404
    assert resp.json()["detail"] == "User not found"

    # An incident from another org -> 404.
    resp = await auth_client.post(
        f"/api/v1/incidents/{other_incident['id']}/roles",
        json={"user_id": owner_id, "role": "scribe"},
    )
    assert resp.status_code == 404
    resp = await auth_client.get(f"/api/v1/incidents/{other_incident['id']}/roles")
    assert resp.status_code == 404

    # A plain member may list but not assign (writer-gated).
    member, _ = await _make_member(auth_client, "lurker@test.io", "Lurker")
    resp = await member.get(f"/api/v1/incidents/{incident['id']}/roles")
    assert resp.status_code == 200
    resp = await member.post(
        f"/api/v1/incidents/{incident['id']}/roles",
        json={"user_id": owner_id, "role": "commander"},
    )
    assert resp.status_code == 403
    resp = await member.delete(f"/api/v1/incidents/{incident['id']}/roles/1")
    assert resp.status_code == 403

    # Anonymous -> 401.
    anon = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    resp = await anon.get(f"/api/v1/incidents/{incident['id']}/roles")
    assert resp.status_code == 401


# --- SLA policies -------------------------------------------------------------------
async def test_sla_policy_crud_and_audit(auth_client):
    # Defaults: 15 min ack / 120 min resolve.
    resp = await auth_client.post(
        "/api/v1/sla-policies", json={"severity": "critical"}
    )
    assert resp.status_code == 201, resp.text
    critical = resp.json()
    assert critical["severity"] == "critical"
    assert critical["ack_target_minutes"] == 15
    assert critical["resolve_target_minutes"] == 120

    resp = await auth_client.post(
        "/api/v1/sla-policies",
        json={"severity": "major", "ack_target_minutes": 5, "resolve_target_minutes": 30},
    )
    assert resp.status_code == 201, resp.text
    major = resp.json()

    # One policy per severity per org.
    resp = await auth_client.post("/api/v1/sla-policies", json={"severity": "critical"})
    assert resp.status_code == 409
    assert "already exists" in resp.json()["detail"]

    # Invalid severity / out-of-range minutes -> 422.
    resp = await auth_client.post("/api/v1/sla-policies", json={"severity": "page"})
    assert resp.status_code == 422
    resp = await auth_client.post(
        "/api/v1/sla-policies", json={"severity": "minor", "ack_target_minutes": 0}
    )
    assert resp.status_code == 422

    # List is ordered by severity; single get works.
    resp = await auth_client.get("/api/v1/sla-policies")
    assert [p["severity"] for p in resp.json()] == ["critical", "major"]
    resp = await auth_client.get(f"/api/v1/sla-policies/{critical['id']}")
    assert resp.status_code == 200
    assert resp.json()["id"] == critical["id"]

    # Patch changes only the sent fields; explicit null is a 422.
    resp = await auth_client.patch(
        f"/api/v1/sla-policies/{major['id']}", json={"ack_target_minutes": 10}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["ack_target_minutes"] == 10
    assert resp.json()["resolve_target_minutes"] == 30
    resp = await auth_client.patch(
        f"/api/v1/sla-policies/{major['id']}", json={"ack_target_minutes": None}
    )
    assert resp.status_code == 422

    resp = await auth_client.delete(f"/api/v1/sla-policies/{major['id']}")
    assert resp.status_code == 204
    resp = await auth_client.get(f"/api/v1/sla-policies/{major['id']}")
    assert resp.status_code == 404
    resp = await auth_client.delete(f"/api/v1/sla-policies/{major['id']}")
    assert resp.status_code == 404

    assert await _audit_actions("sla_policy") == [
        "sla_policy.create",
        "sla_policy.create",
        "sla_policy.update",
        "sla_policy.delete",
    ]


async def test_sla_policy_org_isolation_and_anon(auth_client):
    resp = await auth_client.post("/api/v1/sla-policies", json={"severity": "minor"})
    assert resp.status_code == 201, resp.text
    policy = resp.json()

    other = await _register_extra_client("outsider2@test.io", "Outside Org")
    # A fresh org sees no policies ...
    resp = await other.get("/api/v1/sla-policies")
    assert resp.status_code == 200
    assert resp.json() == []
    # ... and cannot touch another org's policy by id.
    resp = await other.get(f"/api/v1/sla-policies/{policy['id']}")
    assert resp.status_code == 404
    resp = await other.patch(
        f"/api/v1/sla-policies/{policy['id']}", json={"ack_target_minutes": 1}
    )
    assert resp.status_code == 404
    resp = await other.delete(f"/api/v1/sla-policies/{policy['id']}")
    assert resp.status_code == 404
    # Its own policy works fine.
    resp = await other.post("/api/v1/sla-policies", json={"severity": "critical"})
    assert resp.status_code == 201, resp.text

    # Anonymous -> 401.
    anon = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    resp = await anon.get("/api/v1/sla-policies")
    assert resp.status_code == 401

    # Members are read-only on policies (writer-gated).
    member, _ = await _make_member(auth_client, "viewer@test.io", "Viewer")
    resp = await member.get("/api/v1/sla-policies")
    assert resp.status_code == 200
    resp = await member.post("/api/v1/sla-policies", json={"severity": "critical"})
    assert resp.status_code == 403


# --- Metrics -------------------------------------------------------------------------
async def test_incident_metrics_empty_org_defaults(auth_client):
    metrics = await _metrics(auth_client)
    assert metrics["total_incidents"] == 0
    assert metrics["acknowledged_incidents"] == 0
    assert metrics["resolved_incidents"] == 0
    assert metrics["mtta_minutes"] is None
    assert metrics["mttr_minutes"] is None
    # All three severities are always present, with the default targets.
    assert [row["severity"] for row in metrics["by_severity"]] == [
        "critical",
        "major",
        "minor",
    ]
    for row in metrics["by_severity"]:
        assert row["total_incidents"] == 0
        assert row["ack_target_minutes"] == 15
        assert row["resolve_target_minutes"] == 120
        assert row["ack_compliance_rate"] is None
        assert row["resolve_compliance_rate"] is None


async def test_incident_metrics_mtta_mttr_and_compliance(auth_client):
    monitor = await _create_monitor(auth_client)
    c1 = await _create_incident(auth_client, monitor["id"], "Critical one", "critical")
    c2 = await _create_incident(auth_client, monitor["id"], "Critical two", "critical")
    await _create_incident(auth_client, monitor["id"], "Major one", "major")
    n1 = await _create_incident(auth_client, monitor["id"], "Minor one", "minor")

    # c1: acked in 10 min, resolved in 60 — compliant on both (15/120).
    await _set_incident_times(
        c1["id"], ack_minutes=10, resolve_minutes=60, status="resolved"
    )
    # c2: acked in 30, resolved in 200 — violations on both.
    await _set_incident_times(
        c2["id"], ack_minutes=30, resolve_minutes=200, status="resolved"
    )
    # m1: never acked, never resolved — no samples in either rate.
    # n1: acked in 5, resolved in 30 — compliant on both.
    await _set_incident_times(
        n1["id"], ack_minutes=5, resolve_minutes=30, status="resolved"
    )

    metrics = await _metrics(auth_client)
    assert metrics["total_incidents"] == 4
    assert metrics["acknowledged_incidents"] == 3
    assert metrics["resolved_incidents"] == 3
    # MTTA = (10 + 30 + 5) / 3 = 15.0; MTTR = (60 + 200 + 30) / 3 = 96.7.
    assert metrics["mtta_minutes"] == 15.0
    assert metrics["mttr_minutes"] == 96.7

    critical = _severity(metrics, "critical")
    assert critical["total_incidents"] == 2
    assert critical["ack_target_minutes"] == 15
    assert critical["ack_compliant"] == 1
    assert critical["ack_violations"] == 1
    assert critical["ack_compliance_rate"] == 50.0
    assert critical["resolve_compliant"] == 1
    assert critical["resolve_violations"] == 1
    assert critical["resolve_compliance_rate"] == 50.0

    major = _severity(metrics, "major")
    assert major["total_incidents"] == 1
    assert major["ack_compliant"] == 0
    assert major["ack_violations"] == 0
    assert major["ack_compliance_rate"] is None
    assert major["resolve_compliance_rate"] is None

    minor = _severity(metrics, "minor")
    assert minor["ack_compliance_rate"] == 100.0
    assert minor["resolve_compliance_rate"] == 100.0

    # A policy overrides the defaults for its severity: critical now has
    # 60/600 targets, making both incidents compliant.
    resp = await auth_client.post(
        "/api/v1/sla-policies",
        json={"severity": "critical", "ack_target_minutes": 60, "resolve_target_minutes": 600},
    )
    assert resp.status_code == 201, resp.text
    metrics = await _metrics(auth_client)
    critical = _severity(metrics, "critical")
    assert critical["ack_target_minutes"] == 60
    assert critical["resolve_target_minutes"] == 600
    assert critical["ack_compliant"] == 2
    assert critical["ack_violations"] == 0
    assert critical["ack_compliance_rate"] == 100.0
    assert critical["resolve_compliant"] == 2
    assert critical["resolve_violations"] == 0
    assert critical["resolve_compliance_rate"] == 100.0
    # Other severities keep the defaults.
    assert _severity(metrics, "major")["ack_target_minutes"] == 15

    # Org isolation: the second org has no incidents at all.
    other = await _register_extra_client("metrics-outsider@test.io", "Metrics Outside")
    other_metrics = await _metrics(other)
    assert other_metrics["total_incidents"] == 0
    assert other_metrics["mtta_minutes"] is None

    # Anonymous -> 401 (and "metrics" is never parsed as an incident_id).
    anon = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    resp = await anon.get("/api/v1/incidents/metrics")
    assert resp.status_code == 401
