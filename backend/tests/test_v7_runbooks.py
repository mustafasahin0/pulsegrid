"""V7.1 tests: incident runbooks & checklist execution.

Covers:
- Runbook CRUD round trips (create / list / get / patch / delete), slug
  derivation + collision 409s, step checklist round trip, trigger monitor
  validation, audit trail (runbook.create/update/delete)
- Validation 422s (empty step title, >50 steps, oversized description,
  null name / null slug / null auto_attach on patch)
- Incident runs: attach 201 + duplicate 409, list with live steps,
  step check-off, auto-complete-all stamps completed_at, explicit status
  transitions (completed / in_progress / abandoned), out-of-range index
  422s, audit trail (runbook.attach / runbook_run.update)
- Auto-attach on manual incident creation for the trigger monitor
  (and the negatives: other monitor, auto_attach off)
- Org isolation and anonymous 401s; deleting a runbook removes its runs
"""
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import AuditLog

STEPS = [
    {"title": "Acknowledge the incident"},
    {"title": "Check database replicas", "description": "Look at replication lag"},
    {"title": "Failover if needed"},
]


# --- Helpers ---------------------------------------------------------------------
async def _create_runbook(auth_client, **overrides):
    payload = {"name": "Database outage", "steps": STEPS}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/runbooks", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_monitor(auth_client, name: str = "Website", **overrides):
    payload = {"name": name, "url": "https://example.com", "monitor_type": "http"}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/monitors", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_incident(auth_client, monitor_id: int, **overrides):
    payload = {"monitor_id": monitor_id, "title": "DB is down", "severity": "critical"}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/incidents", json=payload)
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
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(AuditLog.action)
                .where(AuditLog.resource_type == resource_type)
                .order_by(AuditLog.id)
            )
        ).all()
    return list(rows)


# --- CRUD --------------------------------------------------------------------------
async def test_runbook_crud_flow_and_audit(auth_client):
    created = await _create_runbook(
        auth_client, description="For database incidents"
    )
    assert created["name"] == "Database outage"
    # Slug derived from the name.
    assert created["slug"] == "database-outage"
    assert created["description"] == "For database incidents"
    assert created["steps"] == [
        {"title": "Acknowledge the incident", "description": None},
        {
            "title": "Check database replicas",
            "description": "Look at replication lag",
        },
        {"title": "Failover if needed", "description": None},
    ]
    assert created["trigger_monitor_id"] is None
    assert created["auto_attach"] is False
    assert created["created_by_id"] is not None

    # List + get round trip.
    listed = (await auth_client.get("/api/v1/runbooks")).json()
    assert [r["id"] for r in listed] == [created["id"]]
    fetched = await auth_client.get(f"/api/v1/runbooks/{created['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["slug"] == "database-outage"

    # Patch: rename, clear description, replace the checklist.
    patched = await auth_client.patch(
        f"/api/v1/runbooks/{created['id']}",
        json={"name": "DB outage runbook", "description": None, "steps": [{"title": "Page the DBA"}]},
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["name"] == "DB outage runbook"
    assert body["description"] is None
    assert body["steps"] == [{"title": "Page the DBA", "description": None}]
    # Slug survives a rename unless explicitly changed.
    assert body["slug"] == "database-outage"

    # Delete.
    deleted = await auth_client.delete(f"/api/v1/runbooks/{created['id']}")
    assert deleted.status_code == 204
    gone = await auth_client.get(f"/api/v1/runbooks/{created['id']}")
    assert gone.status_code == 404

    assert await _audit_actions("runbook") == [
        "runbook.create",
        "runbook.update",
        "runbook.delete",
    ]


async def test_runbook_slug_rules(auth_client):
    # Explicit slug is kept as-is.
    created = await _create_runbook(auth_client, name="Network issue", slug="net-issue")
    assert created["slug"] == "net-issue"

    # Collision within the org → 409 (both on create and patch).
    dup = await auth_client.post(
        "/api/v1/runbooks", json={"name": "Whatever", "slug": "net-issue"}
    )
    assert dup.status_code == 409
    second = await _create_runbook(auth_client, name="Second runbook")
    collide = await auth_client.patch(
        f"/api/v1/runbooks/{second['id']}", json={"slug": "net-issue"}
    )
    assert collide.status_code == 409
    # Patching with its own slug is fine (exclude_id).
    same = await auth_client.patch(
        f"/api/v1/runbooks/{second['id']}", json={"slug": "second-runbook"}
    )
    assert same.status_code == 200, same.text

    # Invalid explicit slug → 422 (pattern), name without alphanumerics → 422.
    bad = await auth_client.post(
        "/api/v1/runbooks", json={"name": "X", "slug": "Bad Slug!"}
    )
    assert bad.status_code == 422
    undashable = await auth_client.post("/api/v1/runbooks", json={"name": "!!!"})
    assert undashable.status_code == 422

    # Empty name → 422.
    empty = await auth_client.post("/api/v1/runbooks", json={"name": ""})
    assert empty.status_code == 422


async def test_runbook_step_and_field_validation(auth_client):
    # Step without a title → 422.
    no_title = await auth_client.post(
        "/api/v1/runbooks", json={"name": "A", "steps": [{"description": "x"}]}
    )
    assert no_title.status_code == 422
    # More than 50 steps → 422.
    many = await auth_client.post(
        "/api/v1/runbooks",
        json={"name": "A", "steps": [{"title": f"Step {i}"} for i in range(51)]},
    )
    assert many.status_code == 422
    # Oversized runbook description → 422.
    long_desc = await auth_client.post(
        "/api/v1/runbooks", json={"name": "A", "description": "x" * 501}
    )
    assert long_desc.status_code == 422
    # Null name / null slug / null auto_attach on patch → 422.
    created = await _create_runbook(auth_client)
    for field in ("name", "slug", "auto_attach"):
        resp = await auth_client.patch(f"/api/v1/runbooks/{created['id']}", json={field: None})
        assert resp.status_code == 422, field


async def test_runbook_trigger_monitor_validation(auth_client):
    other = await _register_extra_client("other-rb@test.io", "Other Org")
    try:
        foreign_monitor = await _create_monitor(other, name="Foreign")

        # Trigger monitor outside the org → 404 on create and patch.
        bad = await auth_client.post(
            "/api/v1/runbooks",
            json={"name": "A", "trigger_monitor_id": foreign_monitor["id"]},
        )
        assert bad.status_code == 404
        created = await _create_runbook(auth_client)
        bad_patch = await auth_client.patch(
            f"/api/v1/runbooks/{created['id']}",
            json={"trigger_monitor_id": foreign_monitor["id"]},
        )
        assert bad_patch.status_code == 404

        # Own monitor: set, then clear with null.
        monitor = await _create_monitor(auth_client, name="Primary DB")
        patched = await auth_client.patch(
            f"/api/v1/runbooks/{created['id']}",
            json={"trigger_monitor_id": monitor["id"], "auto_attach": True},
        )
        assert patched.status_code == 200, patched.text
        assert patched.json()["trigger_monitor_id"] == monitor["id"]
        assert patched.json()["auto_attach"] is True
        cleared = await auth_client.patch(
            f"/api/v1/runbooks/{created['id']}", json={"trigger_monitor_id": None}
        )
        assert cleared.status_code == 200
        assert cleared.json()["trigger_monitor_id"] is None
    finally:
        await other.aclose()


# --- Org isolation --------------------------------------------------------------------
async def test_runbook_org_isolation(auth_client):
    created = await _create_runbook(auth_client)
    other = await _register_extra_client("other-iso@test.io", "Isolated Org")
    try:
        # The other org cannot see, patch or delete this runbook.
        listed = (await other.get("/api/v1/runbooks")).json()
        assert listed == []
        assert (await other.get(f"/api/v1/runbooks/{created['id']}")).status_code == 404
        assert (
            await other.patch(f"/api/v1/runbooks/{created['id']}", json={"name": "X"})
        ).status_code == 404
        assert (
            await other.delete(f"/api/v1/runbooks/{created['id']}")
        ).status_code == 404
        # The other org can create its own runbook.
        own = await _create_runbook(other, name="Their runbook")
        assert own["org_id"] != created["org_id"]
    finally:
        await other.aclose()

    # Anonymous access is rejected everywhere.
    anon = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    try:
        assert (await anon.get("/api/v1/runbooks")).status_code == 401
        assert (
            await anon.post("/api/v1/runbooks", json={"name": "A"})
        ).status_code == 401
        assert (
            await anon.get("/api/v1/incidents/1/runbooks")
        ).status_code == 401
    finally:
        await anon.aclose()


# --- Incident runs ---------------------------------------------------------------------
async def test_attach_and_checkoff_flow(auth_client):
    runbook = await _create_runbook(auth_client)
    monitor = await _create_monitor(auth_client)
    incident = await _create_incident(auth_client, monitor["id"])

    # Attach → 201, in_progress, nothing completed, live steps embedded.
    attached = await auth_client.post(
        f"/api/v1/incidents/{incident['id']}/runbooks/{runbook['id']}/attach"
    )
    assert attached.status_code == 201, attached.text
    run = attached.json()
    assert run["incident_id"] == incident["id"]
    assert run["runbook_id"] == runbook["id"]
    assert run["runbook_name"] == "Database outage"
    assert run["status"] == "in_progress"
    assert run["completed_steps"] == []
    assert run["completed_at"] is None
    assert len(run["steps"]) == 3
    assert run["started_at"] is not None

    # Listing shows the run.
    listed = (
        await auth_client.get(f"/api/v1/incidents/{incident['id']}/runbooks")
    ).json()
    assert [r["id"] for r in listed] == [run["id"]]

    # Check off one step (dedup happens server-side).
    partial = await auth_client.patch(
        f"/api/v1/incidents/{incident['id']}/runbooks/{run['id']}",
        json={"completed_steps": [0, 0]},
    )
    assert partial.status_code == 200, partial.text
    assert partial.json()["completed_steps"] == [0]
    assert partial.json()["status"] == "in_progress"

    # Complete every step → auto-completes and stamps completed_at.
    done = await auth_client.patch(
        f"/api/v1/incidents/{incident['id']}/runbooks/{run['id']}",
        json={"completed_steps": [2, 1, 0]},
    )
    assert done.status_code == 200, done.text
    body = done.json()
    assert body["completed_steps"] == [0, 1, 2]
    assert body["status"] == "completed"
    assert body["completed_at"] is not None

    # attach is audited under resource_type "runbook_run" too.
    assert await _audit_actions("runbook_run") == [
        "runbook.attach",
        "runbook_run.update",
        "runbook_run.update",
    ]


async def test_attach_conflicts_and_404s(auth_client):
    runbook = await _create_runbook(auth_client)
    monitor = await _create_monitor(auth_client)
    incident = await _create_incident(auth_client, monitor["id"])

    attached = await auth_client.post(
        f"/api/v1/incidents/{incident['id']}/runbooks/{runbook['id']}/attach"
    )
    assert attached.status_code == 201
    run_id = attached.json()["id"]

    # Duplicate attach → 409.
    dup = await auth_client.post(
        f"/api/v1/incidents/{incident['id']}/runbooks/{runbook['id']}/attach"
    )
    assert dup.status_code == 409

    # Cross-org / unknown references → 404.
    other = await _register_extra_client("other-att@test.io", "Attach Org")
    try:
        other_runbook = await _create_runbook(other, name="Theirs")
        assert (
            await auth_client.post(
                f"/api/v1/incidents/{incident['id']}/runbooks/{other_runbook['id']}/attach"
            )
        ).status_code == 404
        assert (
            await other.post(
                f"/api/v1/incidents/{incident['id']}/runbooks/{runbook['id']}/attach"
            )
        ).status_code == 404
        # Patching the run under a different incident → 404.
        other_monitor = await _create_monitor(other, name="Theirs too")
        other_incident = await _create_incident(other, other_monitor["id"])
        assert (
            await auth_client.patch(
                f"/api/v1/incidents/{other_incident['id']}/runbooks/{run_id}",
                json={"completed_steps": [0]},
            )
        ).status_code == 404
    finally:
        await other.aclose()

    # Unknown run id under a valid incident → 404.
    assert (
        await auth_client.patch(
            f"/api/v1/incidents/{incident['id']}/runbooks/9999",
            json={"completed_steps": [0]},
        )
    ).status_code == 404
    # Listing runs of an unknown / foreign incident → 404.
    assert (
        await auth_client.get("/api/v1/incidents/9999/runbooks")
    ).status_code == 404


async def test_completed_step_index_validation(auth_client):
    runbook = await _create_runbook(auth_client)
    monitor = await _create_monitor(auth_client)
    incident = await _create_incident(auth_client, monitor["id"])
    attached = await auth_client.post(
        f"/api/v1/incidents/{incident['id']}/runbooks/{runbook['id']}/attach"
    )
    run_id = attached.json()["id"]
    url = f"/api/v1/incidents/{incident['id']}/runbooks/{run_id}"

    # Index >= step count → 422; negative → 422; status stays untouched.
    assert (await auth_client.patch(url, json={"completed_steps": [3]})).status_code == 422
    assert (await auth_client.patch(url, json={"completed_steps": [-1]})).status_code == 422
    current = (await auth_client.get(f"/api/v1/incidents/{incident['id']}/runbooks")).json()[0]
    assert current["completed_steps"] == []
    assert current["status"] == "in_progress"


async def test_run_status_transitions(auth_client):
    runbook = await _create_runbook(auth_client)
    monitor = await _create_monitor(auth_client)
    incident = await _create_incident(auth_client, monitor["id"])
    attached = await auth_client.post(
        f"/api/v1/incidents/{incident['id']}/runbooks/{runbook['id']}/attach"
    )
    run_id = attached.json()["id"]
    url = f"/api/v1/incidents/{incident['id']}/runbooks/{run_id}"

    # Explicit completion with partial steps stamps completed_at.
    completed = await auth_client.patch(url, json={"status": "completed"})
    assert completed.status_code == 200, completed.text
    assert completed.json()["status"] == "completed"
    assert completed.json()["completed_at"] is not None

    # Moving back to in_progress clears the stamp.
    reopened = await auth_client.patch(url, json={"status": "in_progress"})
    assert reopened.json()["status"] == "in_progress"
    assert reopened.json()["completed_at"] is None

    # Abandoned clears it too, and invalid statuses are rejected.
    abandoned = await auth_client.patch(url, json={"status": "abandoned"})
    assert abandoned.json()["status"] == "abandoned"
    assert abandoned.json()["completed_at"] is None
    assert (await auth_client.patch(url, json={"status": "done"})).status_code == 422

    # Un-checking a step on a completed run does not silently reopen it,
    # but auto-complete only fires from in_progress.
    done_again = await auth_client.patch(
        url, json={"status": "completed", "completed_steps": [0, 1, 2]}
    )
    assert done_again.json()["status"] == "completed"


async def test_auto_attach_on_manual_incident(auth_client):
    monitor = await _create_monitor(auth_client, name="Primary DB")
    other_monitor = await _create_monitor(auth_client, name="Cache")

    # Auto-attach runbook tied to `monitor`.
    auto = await _create_runbook(
        auth_client,
        name="DB auto runbook",
        trigger_monitor_id=monitor["id"],
        auto_attach=True,
    )
    # Manual-only runbook tied to the same monitor.
    manual = await _create_runbook(
        auth_client,
        name="DB manual runbook",
        trigger_monitor_id=monitor["id"],
        auto_attach=False,
    )

    incident = await _create_incident(auth_client, monitor["id"])
    runs = (
        await auth_client.get(f"/api/v1/incidents/{incident['id']}/runbooks")
    ).json()
    assert [r["runbook_id"] for r in runs] == [auto["id"]]
    assert runs[0]["status"] == "in_progress"

    # An incident on a different monitor does not trigger it.
    other_incident = await _create_incident(
        auth_client, other_monitor["id"], title="Cache is down"
    )
    other_runs = (
        await auth_client.get(f"/api/v1/incidents/{other_incident['id']}/runbooks")
    ).json()
    assert other_runs == []

    # The manual runbook is never auto-attached — but can still be attached.
    attached = await auth_client.post(
        f"/api/v1/incidents/{incident['id']}/runbooks/{manual['id']}/attach"
    )
    assert attached.status_code == 201


async def test_delete_runbook_removes_runs(auth_client):
    runbook = await _create_runbook(auth_client)
    monitor = await _create_monitor(auth_client)
    incident = await _create_incident(auth_client, monitor["id"])
    attached = await auth_client.post(
        f"/api/v1/incidents/{incident['id']}/runbooks/{runbook['id']}/attach"
    )
    assert attached.status_code == 201

    # Deleting the runbook removes its runs (SQLite has no FK CASCADE).
    assert (
        await auth_client.delete(f"/api/v1/runbooks/{runbook['id']}")
    ).status_code == 204
    runs = (
        await auth_client.get(f"/api/v1/incidents/{incident['id']}/runbooks")
    ).json()
    assert runs == []
    assert (await auth_client.get(f"/api/v1/runbooks/{runbook['id']}")).status_code == 404
