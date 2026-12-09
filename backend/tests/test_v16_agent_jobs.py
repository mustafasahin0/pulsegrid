"""V16.2: monitor assignment & agent job polling.

Covers probe_agent_id assignment validation on monitor create/update
(foreign/missing agent 404, DNS assignment 422 — including effective
type/agent combinations on PATCH, explicit-null clearing), deleted-
agent SET NULL unassignment, the assigned_monitors count on agent
reads, agent job polling (due/not-due/never-checked selection,
nulls-first ordering, limit bounds, payload shape, read-only
polling, org isolation, inactive/bad-token 401s), and the cloud
worker's due selection excluding agent-assigned monitors.
"""
from datetime import UTC, datetime, timedelta

from httpx import ASGITransport, AsyncClient

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import Monitor, Organization
from app.worker import cloud_monitor_is_due, monitor_is_due

AGENTS = "/api/v1/probe-agents"
JOBS = "/api/v1/probe-agents/me/jobs"
MONITORS = "/api/v1/monitors"


# --- Helpers ---------------------------------------------------------------------


def _anon_client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")


async def _register_extra_client(email: str, org_name: str) -> AsyncClient:
    ac = _anon_client()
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


async def _raise_quota(auth_client) -> None:
    """Direct DB write (#61): plan/quota are billing-owned, no longer
    tenant-writable via PATCH /orgs/current (422 extra_forbidden)."""
    org_id = (await auth_client.get("/api/v1/orgs/current")).json()["id"]
    async with AsyncSessionLocal() as db:
        org = await db.get(Organization, org_id)
        org.max_monitors = 100
        await db.commit()


async def _create_agent(auth_client, name: str = "Office runner") -> dict:
    resp = await auth_client.post(AGENTS, json={"name": name})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_monitor(auth_client, **overrides) -> dict:
    payload = {"name": "API", "url": "https://api.example.com/health"}
    payload.update(overrides)
    resp = await auth_client.post(MONITORS, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _set_last_checked(monitor_id: int, when: datetime | None) -> None:
    async with AsyncSessionLocal() as db:
        monitor = await db.get(Monitor, monitor_id)
        monitor.last_checked_at = when
        await db.commit()


async def _jobs(token: str, limit: int | None = None):
    params = {"limit": limit} if limit is not None else {}
    async with _anon_client() as ac:
        ac.headers["X-Agent-Token"] = token
        return await ac.get(JOBS, params=params)


async def _job_ids(token: str, limit: int | None = None) -> list[int]:
    resp = await _jobs(token, limit)
    assert resp.status_code == 200, resp.text
    return [j["monitor_id"] for j in resp.json()]


# --- Assignment on create -----------------------------------------------------------


async def test_create_monitor_assigns_agent_and_reads_expose_name(auth_client):
    agent = await _create_agent(auth_client)
    created = await _create_monitor(
        auth_client, probe_agent_id=agent["id"], name="Assigned API"
    )
    assert created["probe_agent_id"] == agent["id"]
    assert created["probe_agent_name"] == "Office runner"

    # Cloud monitors read back with nulls.
    plain = await _create_monitor(auth_client, name="Cloud API")
    assert plain["probe_agent_id"] is None
    assert plain["probe_agent_name"] is None

    # Single read + list both expose the assignment.
    single = await auth_client.get(f"{MONITORS}/{created['id']}")
    assert single.json()["probe_agent_name"] == "Office runner"
    listed = await auth_client.get(MONITORS)
    by_id = {m["id"]: m for m in listed.json()}
    assert by_id[created["id"]]["probe_agent_id"] == agent["id"]
    assert by_id[plain["id"]]["probe_agent_name"] is None

    # TCP monitors may be assigned too.
    tcp = await _create_monitor(
        auth_client,
        name="DB",
        url="db.example.com:5432",
        monitor_type="tcp",
        probe_agent_id=agent["id"],
    )
    assert tcp["probe_agent_id"] == agent["id"]


async def test_create_monitor_foreign_or_missing_agent_404(auth_client):
    foreign = await _register_extra_client("v162-foreign@test.io", "V162 Foreign")
    foreign_agent = await _create_agent(foreign, name="Foreign runner")

    resp = await auth_client.post(
        MONITORS,
        json={
            "name": "Hijack",
            "url": "https://api.example.com/health",
            "probe_agent_id": foreign_agent["id"],
        },
    )
    assert resp.status_code == 404, resp.text

    resp = await auth_client.post(
        MONITORS,
        json={
            "name": "Ghost",
            "url": "https://api.example.com/health",
            "probe_agent_id": 99999,
        },
    )
    assert resp.status_code == 404, resp.text


async def test_create_dns_monitor_with_agent_422(auth_client):
    agent = await _create_agent(auth_client)
    resp = await auth_client.post(
        MONITORS,
        json={
            "name": "DNS check",
            "url": "example.com",
            "monitor_type": "dns",
            "probe_agent_id": agent["id"],
        },
    )
    assert resp.status_code == 422, resp.text

    # …while an unassigned DNS monitor still creates fine.
    ok = await _create_monitor(
        auth_client, name="DNS ok", url="example.com", monitor_type="dns"
    )
    assert ok["probe_agent_id"] is None


# --- Assignment on update --------------------------------------------------------------


async def test_patch_assign_clear_and_foreign(auth_client):
    agent = await _create_agent(auth_client)
    foreign = await _register_extra_client("v162-patch@test.io", "V162 Patch")
    foreign_agent = await _create_agent(foreign, name="Foreign runner")

    monitor = await _create_monitor(auth_client, name="Patch me")

    assigned = await auth_client.patch(
        f"{MONITORS}/{monitor['id']}", json={"probe_agent_id": agent["id"]}
    )
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["probe_agent_id"] == agent["id"]
    assert assigned.json()["probe_agent_name"] == "Office runner"

    # Foreign / missing agents -> 404; assignment untouched.
    assert (
        await auth_client.patch(
            f"{MONITORS}/{monitor['id']}",
            json={"probe_agent_id": foreign_agent["id"]},
        )
    ).status_code == 404
    assert (
        await auth_client.patch(
            f"{MONITORS}/{monitor['id']}", json={"probe_agent_id": 99999}
        )
    ).status_code == 404
    current = await auth_client.get(f"{MONITORS}/{monitor['id']}")
    assert current.json()["probe_agent_id"] == agent["id"]

    # Explicit null clears back to PulseGrid cloud.
    cleared = await auth_client.patch(
        f"{MONITORS}/{monitor['id']}", json={"probe_agent_id": None}
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["probe_agent_id"] is None
    assert cleared.json()["probe_agent_name"] is None

    # Omitting the field leaves the assignment unchanged.
    reassigned = await auth_client.patch(
        f"{MONITORS}/{monitor['id']}", json={"probe_agent_id": agent["id"]}
    )
    assert reassigned.status_code == 200
    renamed = await auth_client.patch(
        f"{MONITORS}/{monitor['id']}", json={"name": "Still assigned"}
    )
    assert renamed.json()["probe_agent_id"] == agent["id"]


async def test_patch_dns_assignment_rules(auth_client):
    agent = await _create_agent(auth_client)

    # Stored DNS monitor cannot gain an agent.
    dns = await _create_monitor(
        auth_client, name="DNS", url="example.com", monitor_type="dns"
    )
    resp = await auth_client.patch(
        f"{MONITORS}/{dns['id']}", json={"probe_agent_id": agent["id"]}
    )
    assert resp.status_code == 422, resp.text

    # Assigned http monitor cannot switch to DNS…
    http = await _create_monitor(
        auth_client, name="Web", probe_agent_id=agent["id"]
    )
    resp = await auth_client.patch(
        f"{MONITORS}/{http['id']}",
        json={"monitor_type": "dns", "url": "example.com"},
    )
    assert resp.status_code == 422, resp.text

    # …unless the same patch clears the assignment.
    ok = await auth_client.patch(
        f"{MONITORS}/{http['id']}",
        json={"monitor_type": "dns", "url": "example.com", "probe_agent_id": None},
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["monitor_type"] == "dns"
    assert ok.json()["probe_agent_id"] is None

    # http -> tcp while assigned stays valid.
    web = await _create_monitor(
        auth_client, name="Web2", probe_agent_id=agent["id"]
    )
    switched = await auth_client.patch(
        f"{MONITORS}/{web['id']}",
        json={"monitor_type": "tcp", "url": "db.example.com:5432"},
    )
    assert switched.status_code == 200, switched.text
    assert switched.json()["probe_agent_id"] == agent["id"]


async def test_assignment_is_revision_tracked(auth_client):
    agent = await _create_agent(auth_client)
    monitor = await _create_monitor(auth_client, name="Revisioned")
    await auth_client.patch(
        f"{MONITORS}/{monitor['id']}", json={"probe_agent_id": agent["id"]}
    )
    resp = await auth_client.get(f"{MONITORS}/{monitor['id']}/revisions")
    assert resp.status_code == 200, resp.text
    latest = resp.json()[0]
    assert latest["snapshot"]["probe_agent_id"] == agent["id"]
    assert "probe_agent_id" in latest["change_summary"]


# --- Deletion unassigns; counts ---------------------------------------------------------


async def test_deleted_agent_unassigns_monitors(auth_client):
    agent = await _create_agent(auth_client)
    monitor = await _create_monitor(
        auth_client, name="Orphan-to-be", probe_agent_id=agent["id"]
    )

    deleted = await auth_client.delete(f"{AGENTS}/{agent['id']}")
    assert deleted.status_code == 204, deleted.text

    # The monitor survives, unassigned (back to the cloud worker).
    resp = await auth_client.get(f"{MONITORS}/{monitor['id']}")
    assert resp.status_code == 200, resp.text
    assert resp.json()["probe_agent_id"] is None
    assert resp.json()["probe_agent_name"] is None


async def test_agent_read_includes_assigned_count(auth_client):
    await _raise_quota(auth_client)
    agent = await _create_agent(auth_client)

    listed = await auth_client.get(AGENTS)
    entry = next(a for a in listed.json() if a["id"] == agent["id"])
    assert entry["assigned_monitors"] == 0

    m1 = await _create_monitor(
        auth_client, name="One", probe_agent_id=agent["id"]
    )
    await _create_monitor(auth_client, name="Two", probe_agent_id=agent["id"])
    await _create_monitor(auth_client, name="Cloud")  # unassigned

    listed = await auth_client.get(AGENTS)
    entry = next(a for a in listed.json() if a["id"] == agent["id"])
    assert entry["assigned_monitors"] == 2

    # PATCH responses carry the count too; unassigning decrements it.
    patched = await auth_client.patch(
        f"{MONITORS}/{m1['id']}", json={"probe_agent_id": None}
    )
    assert patched.status_code == 200
    patched_agent = await auth_client.patch(
        f"{AGENTS}/{agent['id']}", json={"name": "Office runner 2"}
    )
    assert patched_agent.json()["assigned_monitors"] == 1


# --- Job polling --------------------------------------------------------------------------


async def test_jobs_due_selection_ordering_and_payload(auth_client):
    await _raise_quota(auth_client)
    agent = await _create_agent(auth_client)
    other_agent = await _create_agent(auth_client, name="Second runner")

    headers = '{"X-API-Key": "s3cret"}'
    # Created first (lower id) but checked long ago -> due, after nulls.
    old = await _create_monitor(
        auth_client,
        name="Old",
        probe_agent_id=agent["id"],
        request_headers_json=headers,
        keyword="healthy",
        regions=["eu-west", "ap-south"],
    )
    await _set_last_checked(old["id"], datetime.now(UTC) - timedelta(minutes=10))
    # Never checked -> due, nulls first regardless of higher id.
    never = await _create_monitor(
        auth_client, name="Never", probe_agent_id=agent["id"]
    )
    # Checked just now -> not due (interval 60s).
    fresh = await _create_monitor(
        auth_client, name="Fresh", probe_agent_id=agent["id"]
    )
    await _set_last_checked(fresh["id"], datetime.now(UTC) - timedelta(seconds=10))
    # Paused assigned monitor -> not due.
    await _create_monitor(
        auth_client, name="Paused", probe_agent_id=agent["id"], is_active=False
    )
    # Unassigned and other-agent monitors -> not this agent's jobs.
    await _create_monitor(auth_client, name="Cloudy")
    theirs = await _create_monitor(
        auth_client, name="Theirs", probe_agent_id=other_agent["id"]
    )

    resp = await _jobs(agent["token"])
    assert resp.status_code == 200, resp.text
    jobs = resp.json()
    # Exactly one job per due monitor — regions are ignored for
    # agent-assigned monitors (single execution by the agent), even
    # though "Old" declares two regions.
    assert [j["monitor_id"] for j in jobs] == [never["id"], old["id"]]

    by_id = {j["monitor_id"]: j for j in jobs}
    old_job = by_id[old["id"]]
    assert old_job["name"] == "Old"
    assert old_job["monitor_type"] == "http"
    assert old_job["url"] == "https://api.example.com/health"
    assert old_job["method"] == "GET"
    assert old_job["interval_seconds"] == 60
    assert old_job["timeout_ms"] == 10000
    assert old_job["expected_status"] == 200
    assert old_job["keyword"] == "healthy"
    # Trusted runners receive custom headers in order to execute
    # authenticated checks (values must simply never be logged).
    assert old_job["request_headers_json"] == headers
    assert old_job["request_body"] is None
    assert old_job["json_path_assertion"] is None
    assert old_job["degraded_threshold_ms"] is None
    assert "regions" not in old_job

    # The second agent sees only its own assignment.
    assert await _job_ids(other_agent["token"]) == [theirs["id"]]


async def test_jobs_limit_bounds_and_slicing(auth_client):
    await _raise_quota(auth_client)
    agent = await _create_agent(auth_client)
    ids = []
    for i in range(3):
        m = await _create_monitor(
            auth_client, name=f"Job {i}", probe_agent_id=agent["id"]
        )
        ids.append(m["id"])

    # Default limit returns all three (never-checked, id order).
    assert await _job_ids(agent["token"]) == ids
    # Explicit limit slices in order.
    assert await _job_ids(agent["token"], limit=2) == ids[:2]
    assert await _job_ids(agent["token"], limit=1) == ids[:1]
    assert await _job_ids(agent["token"], limit=100) == ids
    # Bounds are enforced by the query schema.
    assert (await _jobs(agent["token"], limit=0)).status_code == 422
    assert (await _jobs(agent["token"], limit=101)).status_code == 422
    assert (await _jobs(agent["token"], limit=-5)).status_code == 422


async def test_jobs_polling_does_not_mutate_last_checked(auth_client):
    await _raise_quota(auth_client)
    agent = await _create_agent(auth_client)
    monitor = await _create_monitor(
        auth_client, name="Watched", probe_agent_id=agent["id"]
    )
    checked_at = datetime.now(UTC) - timedelta(minutes=5)
    await _set_last_checked(monitor["id"], checked_at)

    before = (await auth_client.get(f"{MONITORS}/{monitor['id']}")).json()
    assert before["last_checked_at"] is not None

    assert await _job_ids(agent["token"]) == [monitor["id"]]
    assert await _job_ids(agent["token"]) == [monitor["id"]]  # still due

    after = (await auth_client.get(f"{MONITORS}/{monitor['id']}")).json()
    assert after["last_checked_at"] == before["last_checked_at"]

    # …while the agent's own last_seen is stamped by agent auth.
    listed = await auth_client.get(AGENTS)
    entry = next(a for a in listed.json() if a["id"] == agent["id"])
    assert entry["last_seen_at"] is not None
    assert entry["is_online"] is True


async def test_jobs_org_isolation_and_token_failures(auth_client):
    await _raise_quota(auth_client)
    agent = await _create_agent(auth_client)
    await _create_monitor(
        auth_client, name="Mine", probe_agent_id=agent["id"]
    )

    # A foreign org's agent never sees this org's assigned monitors.
    foreign = await _register_extra_client("v162-jobs@test.io", "V162 Jobs")
    foreign_agent = await _create_agent(foreign, name="Foreign runner")
    assert await _job_ids(foreign_agent["token"]) == []

    # Bad / missing tokens -> 401 (also for the heartbeat-adjacent route).
    assert (await _jobs("pg_agent_totally-invalid")).status_code == 401
    async with _anon_client() as anon:
        assert (await anon.get(JOBS)).status_code == 401

    # Inactive agent -> 401 on jobs; re-enabling restores polling.
    patched = await auth_client.patch(
        f"{AGENTS}/{agent['id']}", json={"is_active": False}
    )
    assert patched.status_code == 200
    assert (await _jobs(agent["token"])).status_code == 401
    await auth_client.patch(f"{AGENTS}/{agent['id']}", json={"is_active": True})
    assert (await _jobs(agent["token"])).status_code == 200


# --- Cloud worker due selection (pure helpers) ---------------------------------------------


def _fabricated_monitor(**overrides) -> Monitor:
    base = dict(
        id=1,
        org_id=1,
        name="M",
        url="https://example.com",
        method="GET",
        interval_seconds=60,
        timeout_ms=10000,
        expected_status=200,
        monitor_type="http",
        is_active=True,
        probe_agent_id=None,
        last_checked_at=None,
    )
    base.update(overrides)
    return Monitor(**base)


def test_cloud_due_selection_excludes_assigned_monitors():
    now = datetime(2026, 12, 9, 12, 0, 0, tzinfo=UTC)
    old = now - timedelta(minutes=10)
    fresh = now - timedelta(seconds=10)

    # Unassigned cloud monitors follow the classic due rules.
    assert cloud_monitor_is_due(_fabricated_monitor(), now) is True
    assert cloud_monitor_is_due(_fabricated_monitor(last_checked_at=old), now) is True
    assert cloud_monitor_is_due(_fabricated_monitor(last_checked_at=fresh), now) is False
    assert cloud_monitor_is_due(_fabricated_monitor(is_active=False), now) is False

    # Assigned monitors are never cloud-due, however stale — even
    # while their agent is offline, they wait for the agent (V16).
    assert cloud_monitor_is_due(_fabricated_monitor(probe_agent_id=7), now) is False
    assert (
        cloud_monitor_is_due(
            _fabricated_monitor(probe_agent_id=7, last_checked_at=old), now
        )
        is False
    )

    # The shared timing predicate itself is assignment-agnostic and
    # tolerates naive SQLite timestamps.
    assigned = _fabricated_monitor(probe_agent_id=7, last_checked_at=old)
    assert monitor_is_due(assigned, now) is True
    naive_old = _fabricated_monitor(
        last_checked_at=datetime(2026, 12, 9, 11, 0, 0)  # naive == UTC
    )
    assert monitor_is_due(naive_old, now) is True
    assert cloud_monitor_is_due(naive_old, now) is True
