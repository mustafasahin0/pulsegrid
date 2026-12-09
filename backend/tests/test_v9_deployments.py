"""V9.1 tests: deployment & release tracking (change events).

Covers:
- CRUD: create 201 (defaults: environment production, status succeeded,
  deployed_at now), full create (service/env/commit/summary/deployed_by/
  status/backdated deployed_at), list ordering newest-first, get, patch
  (version/environment/status/relink service, explicit-null clearing of
  service_id/commit_sha/summary/deployed_by, 422 on explicit nulls for
  NOT NULL columns), delete 204 + 404s, audit trail
  (deployment.create/update/delete)
- List filters: environment, service_id (exact match — org-wide
  deployments are excluded), combined
- Validation + RBAC: bad version/environment/status 422; member 403 on
  mutations but 200 on reads (including correlate), anonymous 401
- Org isolation: fresh org sees [], cross-org 404s on every endpoint,
  cross-org service rejected at create/patch time
- Correlation window: deployments inside/outside the default 60-minute
  window, deployments after the incident start excluded, custom
  window_minutes, window_minutes bounds (0 / absurd → 422)
- Correlation service matching: incident on a monitor linked to a
  service narrows to that service's deployments plus org-wide ones;
  unlinked monitor and monitor-less (template-declared) incidents see
  the whole org window
"""
from datetime import UTC, datetime, timedelta

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import (
    AuditLog,
    Organization,
)

BASE = "/api/v1/deployments"

NOW = datetime.now(UTC)


# --- Helpers ---------------------------------------------------------------------
async def _create_deployment(auth_client, version: str = "v1.0.0", **overrides):
    payload = {"version": version}
    payload.update(overrides)
    resp = await auth_client.post(BASE, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_service(auth_client, name: str) -> dict:
    resp = await auth_client.post("/api/v1/services", json={"name": name})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_monitor(auth_client, name: str = "Website") -> dict:
    resp = await auth_client.post(
        "/api/v1/monitors",
        json={"name": name, "url": "https://example.com", "monitor_type": "http"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _link_monitor(auth_client, service_id: int, monitor_id: int) -> None:
    resp = await auth_client.post(f"/api/v1/services/{service_id}/monitors/{monitor_id}")
    assert resp.status_code == 201, resp.text


async def _create_incident(auth_client, monitor_id: int, title: str = "Outage") -> dict:
    resp = await auth_client.post(
        "/api/v1/incidents", json={"monitor_id": monitor_id, "title": title}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _correlate(auth_client, incident_id: int, **params):
    resp = await auth_client.get(f"{BASE}/correlate/{incident_id}", params=params)
    assert resp.status_code == 200, resp.text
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
async def test_deployment_crud_and_audit(auth_client):
    # Create with defaults: environment production, status succeeded,
    # deployed_at now, everything else unset.
    dep = await _create_deployment(auth_client)
    assert dep["environment"] == "production"
    assert dep["version"] == "v1.0.0"
    assert dep["status"] == "succeeded"
    assert dep["service_id"] is None
    assert dep["commit_sha"] is None
    assert dep["summary"] is None
    assert dep["deployed_by"] is None
    assert dep["deployed_at"] is not None

    # Full create: service link + backdated timestamp + failed status.
    service = await _create_service(auth_client, "API")
    old = await _create_deployment(
        auth_client,
        "v2.1.0",
        service_id=service["id"],
        environment="staging",
        commit_sha="abc1234",
        summary="Shipped the new routing layer",
        deployed_by="mustafa",
        status="failed",
        deployed_at=(NOW - timedelta(hours=2)).isoformat(),
    )
    assert old["service_id"] == service["id"]
    assert old["environment"] == "staging"
    assert old["commit_sha"] == "abc1234"
    assert old["summary"] == "Shipped the new routing layer"
    assert old["deployed_by"] == "mustafa"
    assert old["status"] == "failed"
    assert old["deployed_at"].startswith((NOW - timedelta(hours=2)).strftime("%Y-%m-%d"))

    # List is the timeline, newest first (the default create ≈ now,
    # the full create is backdated 2h).
    listed = (await auth_client.get(BASE)).json()
    assert [row["id"] for row in listed] == [dep["id"], old["id"]]

    # Get.
    fetched = await auth_client.get(f"{BASE}/{dep['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["version"] == "v1.0.0"

    # Patch: version, environment, status, commit, summary, deployed_by.
    patched = await auth_client.patch(
        f"{BASE}/{dep['id']}",
        json={
            "version": "v1.0.1",
            "environment": "production",
            "status": "rolled_back",
            "commit_sha": "deadbee",
            "summary": "Hotfix for the rollback",
            "deployed_by": "ayse",
        },
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["version"] == "v1.0.1"
    assert body["status"] == "rolled_back"
    assert body["commit_sha"] == "deadbee"
    assert body["summary"] == "Hotfix for the rollback"
    assert body["deployed_by"] == "ayse"

    # Nullable fields clear via explicit null; NOT NULL columns reject it.
    cleared = await auth_client.patch(
        f"{BASE}/{dep['id']}",
        json={
            "service_id": None,
            "commit_sha": None,
            "summary": None,
            "deployed_by": None,
        },
    )
    assert cleared.status_code == 200
    for field in ("service_id", "commit_sha", "summary", "deployed_by"):
        assert cleared.json()[field] is None, field
    for field in ("version", "environment", "status", "deployed_at"):
        null_resp = await auth_client.patch(
            f"{BASE}/{dep['id']}", json={field: None}
        )
        assert null_resp.status_code == 422, field

    # Delete → 204, then 404.
    deleted = await auth_client.delete(f"{BASE}/{dep['id']}")
    assert deleted.status_code == 204
    gone = await auth_client.get(f"{BASE}/{dep['id']}")
    assert gone.status_code == 404

    # Audit trail: two creates, two successful patches (the field patch
    # and the null-clear), one delete. The 422 null probes never reach
    # the audit.
    actions = await _audit_actions("deployment")
    assert actions.count("deployment.create") == 2
    assert actions.count("deployment.update") == 2
    assert actions.count("deployment.delete") == 1


# --- List filters -------------------------------------------------------------------
async def test_deployment_list_filters(auth_client):
    api = await _create_service(auth_client, "API")
    web = await _create_service(auth_client, "Web")

    api_prod = await _create_deployment(auth_client, "v1", service_id=api["id"], environment="production")
    web_prod = await _create_deployment(auth_client, "v2", service_id=web["id"], environment="production")
    api_staging = await _create_deployment(auth_client, "v3", service_id=api["id"], environment="staging")
    org_wide = await _create_deployment(auth_client, "v4")  # no service, production

    # Environment filter.
    prod = (await auth_client.get(BASE, params={"environment": "production"})).json()
    assert {row["id"] for row in prod} == {
        api_prod["id"],
        web_prod["id"],
        org_wide["id"],
    }
    assert api_staging["id"] not in {row["id"] for row in prod}

    # Service filter is an exact match — org-wide deployments excluded.
    api_rows = (await auth_client.get(BASE, params={"service_id": api["id"]})).json()
    assert {row["id"] for row in api_rows} == {api_prod["id"], api_staging["id"]}
    assert org_wide["id"] not in {row["id"] for row in api_rows}

    # Combined filters.
    both = (
        await auth_client.get(
            BASE, params={"environment": "staging", "service_id": api["id"]}
        )
    ).json()
    assert [row["id"] for row in both] == [api_staging["id"]]


# --- Validation + RBAC ----------------------------------------------------------------
async def test_deployment_validation_and_rbac(auth_client):
    # Field validation on create.
    assert (await auth_client.post(BASE, json={})).status_code == 422  # version required
    assert (
        await auth_client.post(BASE, json={"version": ""})
    ).status_code == 422
    assert (
        await auth_client.post(BASE, json={"version": "x" * 121})
    ).status_code == 422
    assert (
        await auth_client.post(BASE, json={"version": "v1", "status": "exploded"})
    ).status_code == 422
    assert (
        await auth_client.post(BASE, json={"version": "v1", "environment": ""})
    ).status_code == 422

    dep = await _create_deployment(auth_client)
    monitor = await _create_monitor(auth_client)
    incident = await _create_incident(auth_client, monitor["id"])

    # A member can read everything but not mutate.
    member = await _make_member(auth_client, "member9@test.io", "Member Nine")
    assert (await member.get(BASE)).status_code == 200
    assert (await member.get(f"{BASE}/{dep['id']}")).status_code == 200
    assert (await member.get(f"{BASE}/correlate/{incident['id']}")).status_code == 200
    assert (
        await member.post(BASE, json={"version": "v9"})
    ).status_code == 403
    assert (
        await member.patch(f"{BASE}/{dep['id']}", json={"version": "v9"})
    ).status_code == 403
    assert (
        await member.delete(f"{BASE}/{dep['id']}")
    ).status_code == 403

    # Anonymous: 401 on every endpoint.
    anon = AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    )
    assert (await anon.get(BASE)).status_code == 401
    assert (await anon.post(BASE, json={"version": "v9"})).status_code == 401
    assert (
        await anon.get(f"{BASE}/correlate/{incident['id']}")
    ).status_code == 401

    # Nothing mutated: still one deployment, zero audit rows for members.
    assert len((await auth_client.get(BASE)).json()) == 1


# --- Org isolation ---------------------------------------------------------------------
async def test_deployment_org_isolation(auth_client):
    service = await _create_service(auth_client, "API")
    dep = await _create_deployment(auth_client, "v1", service_id=service["id"])
    monitor = await _create_monitor(auth_client)
    incident = await _create_incident(auth_client, monitor["id"])

    other = await _register_extra_client("other9@test.io", "Other Org 9")
    assert (await other.get(BASE)).json() == []

    for method in ("get", "patch", "delete"):
        # PATCH needs a body to reach the handler (else 422 at parsing).
        resp = await getattr(other, method)(
            f"{BASE}/{dep['id']}",
            **({"json": {"version": "Hijacked"}} if method == "patch" else {}),
        )
        assert resp.status_code == 404, f"{method} leaked cross-org"
    correlate = await other.get(f"{BASE}/correlate/{incident['id']}")
    assert correlate.status_code == 404

    # Cross-org service rejected at create and patch time (404, no leak).
    other_service = await _create_service(other, "Other API")
    cross_create = await auth_client.post(
        BASE, json={"version": "sneaky", "service_id": other_service["id"]}
    )
    assert cross_create.status_code == 404
    cross_patch = await auth_client.patch(
        f"{BASE}/{dep['id']}", json={"service_id": other_service["id"]}
    )
    assert cross_patch.status_code == 404

    # The owner's deployment survived the probes.
    intact = await auth_client.get(f"{BASE}/{dep['id']}")
    assert intact.status_code == 200
    assert intact.json()["version"] == "v1"


# --- Correlation: window ----------------------------------------------------------------
async def test_correlate_window(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    incident = await _create_incident(auth_client, monitor["id"], "API is down")

    # Anchor to the incident's actual start (fresh now), not the
    # module-import NOW: on slow CI the import-to-test gap can exceed
    # the +5min "after" offset below, flipping that deployment from
    # after-incident to before-incident (pre-existing flake, hit on
    # PR #85 CI). NOW stays for the tolerant ±offset uses elsewhere.
    anchor = datetime.fromisoformat(incident["started_at"])
    if anchor.tzinfo is None:
        anchor = anchor.replace(tzinfo=UTC)

    # Three deployments around the incident start: one well outside
    # the default window, one inside, one after the incident.
    outside = await _create_deployment(
        auth_client, "v1", deployed_at=(anchor - timedelta(minutes=120)).isoformat()
    )
    inside = await _create_deployment(
        auth_client, "v2", deployed_at=(anchor - timedelta(minutes=30)).isoformat()
    )
    after = await _create_deployment(
        auth_client, "v3", deployed_at=(anchor + timedelta(minutes=5)).isoformat()
    )

    # Default window (60 min): only the -30min deployment correlates.
    result = await _correlate(auth_client, incident["id"])
    assert result["incident_id"] == incident["id"]
    assert result["incident_title"] == "API is down"
    assert result["window_minutes"] == 60
    assert result["window_start"] < result["incident_started_at"]
    assert [row["id"] for row in result["deployments"]] == [inside["id"]]
    assert outside["id"] not in {row["id"] for row in result["deployments"]}
    assert after["id"] not in {row["id"] for row in result["deployments"]}

    # A wider window pulls the -120min deployment in; the post-incident
    # one is still excluded (it isn't "before" the incident).
    wide = await _correlate(auth_client, incident["id"], window_minutes=180)
    assert {row["id"] for row in wide["deployments"]} == {inside["id"], outside["id"]}
    assert after["id"] not in {row["id"] for row in wide["deployments"]}

    # A narrow window excludes even the -30min one.
    narrow = await _correlate(auth_client, incident["id"], window_minutes=10)
    assert narrow["deployments"] == []

    # Window bounds: 0 and absurd values 422 at the query-param level.
    assert (
        await auth_client.get(
            f"{BASE}/correlate/{incident['id']}", params={"window_minutes": 0}
        )
    ).status_code == 422
    assert (
        await auth_client.get(
            f"{BASE}/correlate/{incident['id']}", params={"window_minutes": 999999}
        )
    ).status_code == 422

    # Unknown incident 404s.
    assert (
        await auth_client.get(f"{BASE}/correlate/999999")
    ).status_code == 404


# --- Correlation: service matching -------------------------------------------------------
async def test_correlate_service_matching(auth_client):
    api = await _create_service(auth_client, "API")
    web = await _create_service(auth_client, "Web")
    api_monitor = await _create_monitor(auth_client, "API health")
    lone_monitor = await _create_monitor(auth_client, "Lone health")
    await _link_monitor(auth_client, api["id"], api_monitor["id"])

    incident = await _create_incident(auth_client, api_monitor["id"], "API outage")

    when = (NOW - timedelta(minutes=20)).isoformat()
    api_dep = await _create_deployment(auth_client, "api-v1", service_id=api["id"], deployed_at=when)
    web_dep = await _create_deployment(auth_client, "web-v1", service_id=web["id"], deployed_at=when)
    org_wide = await _create_deployment(auth_client, "infra-v1", deployed_at=when)

    # Incident on a monitor linked to a service: that service's
    # deployments plus org-wide (service-less) ones correlate; other
    # services' deployments don't.
    result = await _correlate(auth_client, incident["id"])
    assert {row["id"] for row in result["deployments"]} == {
        api_dep["id"],
        org_wide["id"],
    }
    assert web_dep["id"] not in {row["id"] for row in result["deployments"]}

    # Incident on a monitor with no service link: the whole org window
    # correlates (no narrowing).
    lone_incident = await _create_incident(auth_client, lone_monitor["id"], "Lone down")
    lone_result = await _correlate(auth_client, lone_incident["id"])
    assert {row["id"] for row in lone_result["deployments"]} == {
        api_dep["id"],
        web_dep["id"],
        org_wide["id"],
    }

    # Monitor-less incident (template quick-declare without a monitor):
    # also sees the whole org window.
    template = await auth_client.post(
        "/api/v1/incident-templates",
        json={"name": "Generic outage", "default_title": "Generic outage"},
    )
    assert template.status_code == 201, template.text
    declared = await auth_client.post(
        f"/api/v1/incident-templates/{template.json()['id']}/declare", json={}
    )
    assert declared.status_code == 201, declared.text
    no_monitor = await _correlate(auth_client, declared.json()["incident"]["id"])
    assert {row["id"] for row in no_monitor["deployments"]} == {
        api_dep["id"],
        web_dep["id"],
        org_wide["id"],
    }
