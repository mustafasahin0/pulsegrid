"""V10.1 tests: chaos / GameDay drills & fault injection exercises.

Covers:
- CRUD: create 201 (defaults: drill_type failover, status planned,
  lifecycle fields null, created_by_id set), full create (service link /
  hypothesis / drill_type), list ordering newest-first, get, patch
  (name/drill_type/hypothesis/relink service, explicit-null clearing of
  service_id/hypothesis, 422 on explicit nulls for NOT NULL columns,
  PATCH cannot force lifecycle transitions), delete 204 + 404s, audit
  trail (chaos_drill.create/update/delete)
- List filter: ?status= exact match (planned/running/completed), unknown
  status → []
- Lifecycle: start planned→running (started_at stamped), 409 on
  re-start / on completed; complete running→completed (ended_at +
  passed + outcome_notes recorded), 409 on planned / on already
  completed, passed required (422), outcome_notes optional; audit trail
  (chaos_drill.start/complete)
- Summary: empty org → zeros + pass_rate None; mixed board → counts by
  status, passed/failed, pass_rate percent of completed (None when
  nothing completed)
- Validation + RBAC: bad name/drill_type 422; member 403 on mutations
  but 200 on reads (including summary), anonymous 401 everywhere
- Org isolation: fresh org sees [] + zero summary, cross-org 404s on
  every endpoint (incl. start/complete), cross-org service rejected at
  create/patch time
"""
import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.api.v1.chaos_drills import complete_drill, start_drill
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import (
    AuditLog,
    ChaosDrill,
    Organization,
)
from app.schemas import ChaosDrillCompleteRequest

BASE = "/api/v1/chaos-drills"


# --- Helpers ---------------------------------------------------------------------
async def _create_drill(auth_client, name: str = "Region failover", **overrides):
    payload = {"name": name}
    payload.update(overrides)
    resp = await auth_client.post(BASE, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_service(auth_client, name: str) -> dict:
    resp = await auth_client.post("/api/v1/services", json={"name": name})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _start(auth_client, drill_id: int):
    resp = await auth_client.post(f"{BASE}/{drill_id}/start")
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _complete(auth_client, drill_id: int, passed: bool = True, **body):
    resp = await auth_client.post(
        f"{BASE}/{drill_id}/complete", json={"passed": passed, **body}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _summary(auth_client):
    resp = await auth_client.get(f"{BASE}/summary")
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
async def test_drill_crud_and_audit(auth_client):
    # Create with defaults: drill_type failover, status planned, every
    # lifecycle field unset, created_by_id attributed to the owner.
    drill = await _create_drill(auth_client)
    assert drill["name"] == "Region failover"
    assert drill["drill_type"] == "failover"
    assert drill["status"] == "planned"
    assert drill["service_id"] is None
    assert drill["hypothesis"] is None
    assert drill["started_at"] is None
    assert drill["ended_at"] is None
    assert drill["outcome_notes"] is None
    assert drill["passed"] is None
    assert drill["created_by_id"] is not None
    assert drill["created_at"] is not None

    # Full create: service link + hypothesis + non-default drill type.
    service = await _create_service(auth_client, "Payments API")
    full = await _create_drill(
        auth_client,
        "Payment provider outage",
        service_id=service["id"],
        drill_type="dependency_failure",
        hypothesis="If the provider 500s, the circuit breaker holds checkout up.",
    )
    assert full["service_id"] == service["id"]
    assert full["drill_type"] == "dependency_failure"
    assert full["hypothesis"].startswith("If the provider 500s")

    # List is the board, newest first (id tie-breaks same-second creates).
    listed = (await auth_client.get(BASE)).json()
    assert [row["id"] for row in listed] == [full["id"], drill["id"]]

    # Get.
    fetched = await auth_client.get(f"{BASE}/{drill['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["name"] == "Region failover"

    # Patch: name, drill_type, hypothesis, relink service.
    patched = await auth_client.patch(
        f"{BASE}/{drill['id']}",
        json={
            "name": "Region failover (rerun)",
            "drill_type": "network_partition",
            "hypothesis": "The replica promotes within 30s.",
        },
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["name"] == "Region failover (rerun)"
    assert body["drill_type"] == "network_partition"
    assert body["hypothesis"] == "The replica promotes within 30s."
    assert body["status"] == "planned"  # untouched by PATCH

    # PATCH cannot force lifecycle transitions — status/passed/notes are
    # written exclusively by /start and /complete (extra fields ignored).
    forced = await auth_client.patch(
        f"{BASE}/{drill['id']}",
        json={"status": "completed", "passed": True, "started_at": "2020-01-01T00:00:00Z"},
    )
    assert forced.status_code == 200, forced.text
    assert forced.json()["status"] == "planned"
    assert forced.json()["passed"] is None
    assert forced.json()["started_at"] is None

    # Nullable fields clear via explicit null; NOT NULL columns reject it.
    cleared = await auth_client.patch(
        f"{BASE}/{drill['id']}",
        json={"service_id": None, "hypothesis": None},
    )
    assert cleared.status_code == 200
    assert cleared.json()["service_id"] is None
    assert cleared.json()["hypothesis"] is None
    for field in ("name", "drill_type"):
        null_resp = await auth_client.patch(f"{BASE}/{drill['id']}", json={field: None})
        assert null_resp.status_code == 422, field

    # Delete → 204, then 404.
    deleted = await auth_client.delete(f"{BASE}/{drill['id']}")
    assert deleted.status_code == 204
    gone = await auth_client.get(f"{BASE}/{drill['id']}")
    assert gone.status_code == 404

    # Audit trail: two creates, three successful patches (the field
    # patch, the forced-transition probe, and the null-clear), one
    # delete. The 422 null probes never reach the audit.
    actions = await _audit_actions("chaos_drill")
    assert actions.count("chaos_drill.create") == 2
    assert actions.count("chaos_drill.update") == 3
    assert actions.count("chaos_drill.delete") == 1


# --- List filter ---------------------------------------------------------------------
async def test_drill_list_status_filter(auth_client):
    planned = await _create_drill(auth_client, "Planned one")
    running = await _create_drill(auth_client, "Running one", drill_type="latency")
    await _start(auth_client, running["id"])
    completed = await _create_drill(auth_client, "Done one")
    await _start(auth_client, completed["id"])
    await _complete(auth_client, completed["id"], passed=True)

    # ?status= exact match (the Query alias, not the Python arg name).
    planned_rows = (await auth_client.get(BASE, params={"status": "planned"})).json()
    assert {row["id"] for row in planned_rows} == {planned["id"]}

    running_rows = (await auth_client.get(BASE, params={"status": "running"})).json()
    assert {row["id"] for row in running_rows} == {running["id"]}

    completed_rows = (
        await auth_client.get(BASE, params={"status": "completed"})).json()
    assert {row["id"] for row in completed_rows} == {completed["id"]}

    # Unknown status matches nothing; no filter lists everything.
    assert (await auth_client.get(BASE, params={"status": "bogus"})).json() == []
    assert len((await auth_client.get(BASE)).json()) == 3


# --- Lifecycle: start / complete --------------------------------------------------------
async def test_drill_lifecycle(auth_client):
    drill = await _create_drill(auth_client, "Cache stampede drill")

    # Complete before start: 409 — the exercise was never run.
    early = await auth_client.post(
        f"{BASE}/{drill['id']}/complete", json={"passed": True}
    )
    assert early.status_code == 409

    # Start: planned → running, started_at stamped.
    started = await _start(auth_client, drill["id"])
    assert started["status"] == "running"
    assert started["started_at"] is not None

    # Re-start while running: 409 — the start stamp must survive.
    again = await auth_client.post(f"{BASE}/{drill['id']}/start")
    assert again.status_code == 409
    assert (await auth_client.get(f"{BASE}/{drill['id']}")).json()["started_at"] == (
        started["started_at"]
    )

    # Complete: running → completed, ended_at + verdict recorded.
    done = await _complete(
        auth_client,
        drill["id"],
        passed=True,
        outcome_notes="Failover clean; p99 stayed under 400ms.",
    )
    assert done["status"] == "completed"
    assert done["ended_at"] is not None
    assert done["passed"] is True
    assert done["outcome_notes"] == "Failover clean; p99 stayed under 400ms."

    # Complete twice: 409 — the verdict of a closed drill must not be rewritten.
    twice = await auth_client.post(
        f"{BASE}/{drill['id']}/complete", json={"passed": False}
    )
    assert twice.status_code == 409
    assert (await auth_client.get(f"{BASE}/{drill['id']}")).json()["passed"] is True

    # Start on a completed drill: 409.
    late_start = await auth_client.post(f"{BASE}/{drill['id']}/start")
    assert late_start.status_code == 409

    # A failed drill records passed=false; outcome_notes is optional.
    failed = await _create_drill(auth_client, "DB connection exhaustion")
    await _start(auth_client, failed["id"])
    failed_done = await _complete(auth_client, failed["id"], passed=False)
    assert failed_done["passed"] is False
    assert failed_done["outcome_notes"] is None

    # `passed` is required on complete.
    planned2 = await _create_drill(auth_client, "No verdict")
    await _start(auth_client, planned2["id"])
    missing = await auth_client.post(f"{BASE}/{planned2['id']}/complete", json={})
    assert missing.status_code == 422

    # Audit trail: three successful starts (the 409 probes and the 422
    # complete never audit), two successful completes.
    actions = await _audit_actions("chaos_drill")
    assert actions.count("chaos_drill.start") == 3
    assert actions.count("chaos_drill.complete") == 2


# --- Concurrency: lifecycle transitions are atomic ---------------------------------
# The race is a read-check-write window: a request loads the drill, a
# concurrent request transitions it, then the stale request lands its
# write. SQLite serializes writes (a genuinely parallel test would pass
# even unfixed), so the window is reproduced deterministically instead:
# one session holds the pre-transition view (the identity map keeps it
# stale across the other session's commit — exactly what a real
# in-flight request holds), the transition commits via the API, and the
# stale session then runs its own transition.


async def test_drill_concurrent_start_race_loses_safely(auth_client):
    """Two concurrent starts: the loser 409s; the first started_at survives."""
    drill = await _create_drill(auth_client, "Race start drill")

    async with AsyncSessionLocal() as stale_db:
        row = await stale_db.get(ChaosDrill, drill["id"])
        org = await stale_db.get(Organization, row.org_id)
        assert row.status == "planned"

        # Operator B starts the drill first and commits.
        started = await _start(auth_client, drill["id"])

        # Operator A's stale request now runs its transition. The guard
        # must re-check the status at write time, so A loses with 409
        # instead of re-stamping started_at over B's.
        with pytest.raises(HTTPException) as exc_info:
            await start_drill(
                drill_id=drill["id"],
                org=org,
                _writer=None,
                actor_id=None,
                ip_addr=None,
                db=stale_db,
            )
        assert exc_info.value.status_code == 409

    final = (await auth_client.get(f"{BASE}/{drill['id']}")).json()
    assert final["status"] == "running"
    assert final["started_at"] == started["started_at"]
    # The loser never audits: exactly one start row for the drill.
    actions = await _audit_actions("chaos_drill")
    assert actions.count("chaos_drill.start") == 1


async def test_drill_concurrent_complete_race_keeps_first_verdict(auth_client):
    """Two concurrent completes: one 200, one 409 — the first verdict survives."""
    drill = await _create_drill(auth_client, "Race complete drill")
    await _start(auth_client, drill["id"])

    async with AsyncSessionLocal() as stale_db:
        row = await stale_db.get(ChaosDrill, drill["id"])
        org = await stale_db.get(Organization, row.org_id)
        assert row.status == "running"

        # Operator B completes the drill first, recording the verdict.
        done = await _complete(
            auth_client, drill["id"], passed=True, outcome_notes="first verdict"
        )

        # Operator A's stale request now tries to rewrite the verdict.
        with pytest.raises(HTTPException) as exc_info:
            await complete_drill(
                drill_id=drill["id"],
                body=ChaosDrillCompleteRequest(passed=False),
                org=org,
                _writer=None,
                actor_id=None,
                ip_addr=None,
                db=stale_db,
            )
        assert exc_info.value.status_code == 409

    final = (await auth_client.get(f"{BASE}/{drill['id']}")).json()
    assert final["status"] == "completed"
    assert final["passed"] is True
    assert final["outcome_notes"] == "first verdict"
    assert final["ended_at"] == done["ended_at"]
    # The loser never audits: exactly one complete row for the drill.
    actions = await _audit_actions("chaos_drill")
    assert actions.count("chaos_drill.complete") == 1


# --- Summary -----------------------------------------------------------------------------
async def test_drill_summary(auth_client):
    # Empty board: zeros, and no pass rate to report (None, not 0%).
    empty = await _summary(auth_client)
    assert empty == {
        "total": 0,
        "planned": 0,
        "running": 0,
        "completed": 0,
        "passed": 0,
        "failed": 0,
        "pass_rate": None,
    }

    # Two completed (one pass, one fail), one running, one planned.
    p1 = await _create_drill(auth_client, "Pass one")
    await _start(auth_client, p1["id"])
    await _complete(auth_client, p1["id"], passed=True)

    p2 = await _create_drill(auth_client, "Pass two")
    await _start(auth_client, p2["id"])
    await _complete(auth_client, p2["id"], passed=False)

    running = await _create_drill(auth_client, "Still running")
    await _start(auth_client, running["id"])

    await _create_drill(auth_client, "Still planned")

    summary = await _summary(auth_client)
    assert summary["total"] == 4
    assert summary["planned"] == 1
    assert summary["running"] == 1
    assert summary["completed"] == 2
    assert summary["passed"] == 1
    assert summary["failed"] == 1
    # 1 of 2 completed passed → 50.0%.
    assert summary["pass_rate"] == 50.0

    # A third completion (pass) moves the rate to 66.7%.
    p3 = await _create_drill(auth_client, "Pass three")
    await _start(auth_client, p3["id"])
    await _complete(auth_client, p3["id"], passed=True)
    summary = await _summary(auth_client)
    assert summary["completed"] == 3
    assert summary["passed"] == 2
    assert summary["pass_rate"] == 66.7


# --- Validation + RBAC --------------------------------------------------------------------
async def test_drill_validation_and_rbac(auth_client):
    # Field validation on create.
    assert (await auth_client.post(BASE, json={})).status_code == 422  # name required
    assert (await auth_client.post(BASE, json={"name": ""})).status_code == 422
    assert (
        await auth_client.post(BASE, json={"name": "x" * 121})
    ).status_code == 422
    assert (
        await auth_client.post(BASE, json={"name": "v1", "drill_type": "exploded"})
    ).status_code == 422
    assert (
        await auth_client.post(BASE, json={"name": "v1", "hypothesis": "x" * 4001})
    ).status_code == 422

    drill = await _create_drill(auth_client)

    # A member can read everything but not mutate (incl. lifecycle).
    member = await _make_member(auth_client, "member10@test.io", "Member Ten")
    assert (await member.get(BASE)).status_code == 200
    assert (await member.get(f"{BASE}/{drill['id']}")).status_code == 200
    assert (await member.get(f"{BASE}/summary")).status_code == 200
    assert (
        await member.post(BASE, json={"name": "sneaky"})
    ).status_code == 403
    assert (
        await member.patch(f"{BASE}/{drill['id']}", json={"name": "sneaky"})
    ).status_code == 403
    assert (
        await member.delete(f"{BASE}/{drill['id']}")
    ).status_code == 403
    assert (
        await member.post(f"{BASE}/{drill['id']}/start")
    ).status_code == 403
    assert (
        await member.post(f"{BASE}/{drill['id']}/complete", json={"passed": True})
    ).status_code == 403

    # Anonymous: 401 on every endpoint.
    anon = AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    )
    assert (await anon.get(BASE)).status_code == 401
    assert (await anon.get(f"{BASE}/summary")).status_code == 401
    assert (await anon.post(BASE, json={"name": "sneaky"})).status_code == 401
    assert (
        await anon.post(f"{BASE}/{drill['id']}/start")
    ).status_code == 401
    assert (
        await anon.post(f"{BASE}/{drill['id']}/complete", json={"passed": True})
    ).status_code == 401

    # Nothing mutated: still one planned drill, still zero member audit rows.
    assert len((await auth_client.get(BASE)).json()) == 1
    assert (await auth_client.get(f"{BASE}/{drill['id']}")).json()["status"] == "planned"


# --- Org isolation ---------------------------------------------------------------------------
async def test_drill_org_isolation(auth_client):
    service = await _create_service(auth_client, "API")
    drill = await _create_drill(auth_client, "API failover", service_id=service["id"])

    other = await _register_extra_client("other10@test.io", "Other Org 10")
    assert (await other.get(BASE)).json() == []
    # The other org's own summary is zeroed — no cross-org leakage.
    other_summary = await _summary(other)
    assert other_summary["total"] == 0
    assert other_summary["pass_rate"] is None

    for method in ("get", "patch", "delete"):
        # PATCH needs a body to reach the handler (else 422 at parsing).
        resp = await getattr(other, method)(
            f"{BASE}/{drill['id']}",
            **({"json": {"name": "Hijacked"}} if method == "patch" else {}),
        )
        assert resp.status_code == 404, f"{method} leaked cross-org"
    start = await other.post(f"{BASE}/{drill['id']}/start")
    assert start.status_code == 404
    complete = await other.post(
        f"{BASE}/{drill['id']}/complete", json={"passed": True}
    )
    assert complete.status_code == 404

    # Cross-org service rejected at create and patch time (404, no leak).
    other_service = await _create_service(other, "Other API")
    cross_create = await auth_client.post(
        BASE, json={"name": "sneaky", "service_id": other_service["id"]}
    )
    assert cross_create.status_code == 404
    cross_patch = await auth_client.patch(
        f"{BASE}/{drill['id']}", json={"service_id": other_service["id"]}
    )
    assert cross_patch.status_code == 404

    # The owner's drill survived the probes.
    intact = await auth_client.get(f"{BASE}/{drill['id']}")
    assert intact.status_code == 200
    assert intact.json()["name"] == "API failover"
    assert intact.json()["service_id"] == service["id"]
