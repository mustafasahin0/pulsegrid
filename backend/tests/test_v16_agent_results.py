"""V16.3: agent result ingestion into the check pipeline.

Covers POST /probe-agents/me/results: validation (foreign monitor
404, unassigned/other-agent monitor 403, checked_at naive/stale/
future 422, status vocabulary 422, bad/inactive token 401) and the
reused worker apply path — up-ingest records without incident,
down-ingest opens an incident at failure_threshold, a second down
opens no duplicate, recovery resolves, degraded is stored without
incident effects, maintenance windows suppress incidents, and
probe_agent_id + region=agent:<id> persist on the row. Ingestion
is at-least-once (no dedupe in V16): replays add rows.
"""
from datetime import UTC, datetime, timedelta

from httpx import ASGITransport, AsyncClient

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import CheckResult

AGENTS = "/api/v1/probe-agents"
RESULTS = "/api/v1/probe-agents/me/results"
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


async def _create_agent(auth_client, name: str = "Office runner") -> dict:
    resp = await auth_client.post(AGENTS, json={"name": name})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_monitor(auth_client, agent_id: int | None = None, **overrides) -> dict:
    payload = {"name": "API", "url": "https://api.example.com/health"}
    if agent_id is not None:
        payload["probe_agent_id"] = agent_id
    payload.update(overrides)
    resp = await auth_client.post(MONITORS, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _post_result(token: str, **overrides):
    payload = {
        "monitor_id": None,  # filled by caller via overrides
        "status": "up",
        "latency_ms": 42,
        "status_code": 200,
        "checked_at": datetime.now(UTC).isoformat(),
    }
    payload.update(overrides)
    async with _anon_client() as ac:
        ac.headers["X-Agent-Token"] = token
        return await ac.post(RESULTS, json=payload)


def _at(**kwargs) -> str:
    return (datetime.now(UTC) + timedelta(**kwargs)).isoformat()


async def _incidents(auth_client, monitor_id: int) -> list[dict]:
    resp = await auth_client.get(
        "/api/v1/incidents", params={"monitor_id": monitor_id}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _db_result(result_id: int) -> CheckResult:
    async with AsyncSessionLocal() as db:
        row = await db.get(CheckResult, result_id)
        assert row is not None
        # Detach scalar values before the session closes.
        return CheckResult(
            id=row.id,
            monitor_id=row.monitor_id,
            status=row.status,
            region=row.region,
            latency_ms=row.latency_ms,
            status_code=row.status_code,
            error_message=row.error_message,
            assertion_error=row.assertion_error,
            probe_agent_id=row.probe_agent_id,
            checked_at=row.checked_at,
        )


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


# --- Happy-path ingestion ------------------------------------------------------------


async def test_up_ingest_records_result_without_incident(auth_client):
    agent = await _create_agent(auth_client)
    monitor = await _create_monitor(auth_client, agent_id=agent["id"])

    checked_at = datetime.now(UTC) - timedelta(minutes=1)
    resp = await _post_result(
        agent["token"],
        monitor_id=monitor["id"],
        status="up",
        latency_ms=87,
        status_code=200,
        checked_at=checked_at.isoformat(),
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "up"
    assert _as_utc(datetime.fromisoformat(body["checked_at"])) == checked_at

    # probe_agent_id + region tag persist on the row.
    row = await _db_result(body["id"])
    assert row.probe_agent_id == agent["id"]
    assert row.region == f"agent:{agent['id']}"
    assert row.monitor_id == monitor["id"]
    assert row.latency_ms == 87
    assert row.status_code == 200
    assert _as_utc(row.checked_at) == checked_at

    # Monitor state advanced; no incident opened.
    current = await auth_client.get(f"{MONITORS}/{monitor['id']}")
    assert current.json()["last_status"] == "up"
    assert _as_utc(
        datetime.fromisoformat(current.json()["last_checked_at"])
    ) == checked_at
    assert await _incidents(auth_client, monitor["id"]) == []


async def test_down_ingest_opens_incident_no_duplicate_then_recovery_resolves(
    auth_client,
):
    agent = await _create_agent(auth_client)
    monitor = await _create_monitor(
        auth_client, agent_id=agent["id"], failure_threshold=1
    )
    t0 = datetime.now(UTC) - timedelta(minutes=3)

    down = await _post_result(
        agent["token"],
        monitor_id=monitor["id"],
        status="down",
        latency_ms=None,
        status_code=None,
        error_message="connection refused",
        checked_at=t0.isoformat(),
    )
    assert down.status_code == 201, down.text
    incidents = await _incidents(auth_client, monitor["id"])
    assert len(incidents) == 1
    assert incidents[0]["status"] == "investigating"
    current = await auth_client.get(f"{MONITORS}/{monitor['id']}")
    assert current.json()["last_status"] == "down"

    # Second down: still exactly one (open) incident.
    down2 = await _post_result(
        agent["token"],
        monitor_id=monitor["id"],
        status="down",
        error_message="connection refused",
        checked_at=(t0 + timedelta(seconds=60)).isoformat(),
    )
    assert down2.status_code == 201, down2.text
    incidents = await _incidents(auth_client, monitor["id"])
    assert len(incidents) == 1
    assert incidents[0]["status"] == "investigating"

    # Recovery resolves it.
    up = await _post_result(
        agent["token"],
        monitor_id=monitor["id"],
        status="up",
        checked_at=(t0 + timedelta(seconds=120)).isoformat(),
    )
    assert up.status_code == 201, up.text
    incidents = await _incidents(auth_client, monitor["id"])
    assert len(incidents) == 1
    assert incidents[0]["status"] == "resolved"
    assert incidents[0]["resolved_at"] is not None
    current = await auth_client.get(f"{MONITORS}/{monitor['id']}")
    assert current.json()["last_status"] == "up"


async def test_down_ingest_respects_failure_threshold(auth_client):
    agent = await _create_agent(auth_client)
    monitor = await _create_monitor(
        auth_client, agent_id=agent["id"], failure_threshold=2
    )
    t0 = datetime.now(UTC) - timedelta(minutes=2)

    first = await _post_result(
        agent["token"],
        monitor_id=monitor["id"],
        status="down",
        checked_at=t0.isoformat(),
    )
    assert first.status_code == 201, first.text
    assert await _incidents(auth_client, monitor["id"]) == []

    second = await _post_result(
        agent["token"],
        monitor_id=monitor["id"],
        status="down",
        checked_at=(t0 + timedelta(seconds=60)).isoformat(),
    )
    assert second.status_code == 201, second.text
    incidents = await _incidents(auth_client, monitor["id"])
    assert len(incidents) == 1
    assert incidents[0]["status"] == "investigating"


async def test_degraded_ingest_is_stored_without_incident(auth_client):
    agent = await _create_agent(auth_client)
    monitor = await _create_monitor(auth_client, agent_id=agent["id"])

    resp = await _post_result(
        agent["token"],
        monitor_id=monitor["id"],
        status="degraded",
        latency_ms=2500,
        status_code=200,
        checked_at=_at(minutes=-1),
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["status"] == "degraded"

    row = await _db_result(resp.json()["id"])
    assert row.status == "degraded"
    assert row.latency_ms == 2500
    assert row.probe_agent_id == agent["id"]

    current = await auth_client.get(f"{MONITORS}/{monitor['id']}")
    assert current.json()["last_status"] == "degraded"
    assert await _incidents(auth_client, monitor["id"]) == []


async def test_down_ingest_suppressed_during_maintenance(auth_client):
    agent = await _create_agent(auth_client)
    monitor = await _create_monitor(auth_client, agent_id=agent["id"])
    now = datetime.now(UTC)
    window = await auth_client.post(
        "/api/v1/maintenance-windows",
        json={
            "title": "Planned downtime",
            "monitor_id": monitor["id"],
            "starts_at": (now - timedelta(hours=1)).isoformat(),
            "ends_at": (now + timedelta(hours=1)).isoformat(),
        },
    )
    assert window.status_code == 201, window.text

    resp = await _post_result(
        agent["token"],
        monitor_id=monitor["id"],
        status="down",
        error_message="planned outage",
        checked_at=_at(seconds=-30),
    )
    assert resp.status_code == 201, resp.text
    # Result recorded, monitor state updated, but no incident opened.
    assert await _incidents(auth_client, monitor["id"]) == []
    current = await auth_client.get(f"{MONITORS}/{monitor['id']}")
    assert current.json()["last_status"] == "down"


# --- Validation -----------------------------------------------------------------------


async def test_result_for_unassigned_or_other_agent_monitor_403(auth_client):
    agent = await _create_agent(auth_client)
    other_agent = await _create_agent(auth_client, name="Second runner")
    cloud = await _create_monitor(auth_client, name="Cloud monitor")
    theirs = await _create_monitor(
        auth_client, agent_id=other_agent["id"], name="Theirs"
    )

    # Not assigned to any agent.
    resp = await _post_result(agent["token"], monitor_id=cloud["id"])
    assert resp.status_code == 403, resp.text
    # Assigned to a different agent in the same org.
    resp = await _post_result(agent["token"], monitor_id=theirs["id"])
    assert resp.status_code == 403, resp.text
    # …but that other agent can post for its own monitor.
    resp = await _post_result(other_agent["token"], monitor_id=theirs["id"])
    assert resp.status_code == 201, resp.text


async def test_result_for_foreign_or_missing_monitor_404(auth_client):
    agent = await _create_agent(auth_client)
    foreign = await _register_extra_client("v163-foreign@test.io", "V163 Foreign")
    foreign_agent = await _create_agent(foreign, name="Foreign runner")
    foreign_monitor = await _create_monitor(
        foreign, agent_id=foreign_agent["id"], name="Foreign monitor"
    )

    # Foreign-org monitor id -> 404 for this org's agent.
    resp = await _post_result(agent["token"], monitor_id=foreign_monitor["id"])
    assert resp.status_code == 404, resp.text
    # Nonexistent monitor -> 404.
    resp = await _post_result(agent["token"], monitor_id=99999)
    assert resp.status_code == 404, resp.text


async def test_result_checked_at_window_and_awareness(auth_client):
    agent = await _create_agent(auth_client)
    monitor = await _create_monitor(auth_client, agent_id=agent["id"])

    # Naive (no offset) -> 422.
    naive = datetime.now(UTC).replace(tzinfo=None).isoformat()
    resp = await _post_result(
        agent["token"], monitor_id=monitor["id"], checked_at=naive
    )
    assert resp.status_code == 422, resp.text

    # Future beyond +5min skew -> 422.
    resp = await _post_result(
        agent["token"], monitor_id=monitor["id"], checked_at=_at(hours=1)
    )
    assert resp.status_code == 422, resp.text

    # Older than 24h -> 422.
    resp = await _post_result(
        agent["token"], monitor_id=monitor["id"], checked_at=_at(hours=-25)
    )
    assert resp.status_code == 422, resp.text

    # Inside the window (and within future skew) -> accepted.
    resp = await _post_result(
        agent["token"], monitor_id=monitor["id"], checked_at=_at(hours=-23)
    )
    assert resp.status_code == 201, resp.text
    resp = await _post_result(
        agent["token"], monitor_id=monitor["id"], checked_at=_at(minutes=4)
    )
    assert resp.status_code == 201, resp.text


async def test_result_status_vocabulary_422(auth_client):
    agent = await _create_agent(auth_client)
    monitor = await _create_monitor(auth_client, agent_id=agent["id"])

    for bad in ("ok", "UP", "unknown", ""):
        resp = await _post_result(
            agent["token"], monitor_id=monitor["id"], status=bad
        )
        assert resp.status_code == 422, (bad, resp.text)


async def test_result_bad_or_inactive_token_401(auth_client):
    agent = await _create_agent(auth_client)
    monitor = await _create_monitor(auth_client, agent_id=agent["id"])

    resp = await _post_result(
        "pg_agent_totally-invalid", monitor_id=monitor["id"]
    )
    assert resp.status_code == 401, resp.text

    async with _anon_client() as anon:
        payload = {
            "monitor_id": monitor["id"],
            "status": "up",
            "checked_at": _at(minutes=-1),
        }
        assert (await anon.post(RESULTS, json=payload)).status_code == 401

    patched = await auth_client.patch(
        f"{AGENTS}/{agent['id']}", json={"is_active": False}
    )
    assert patched.status_code == 200
    resp = await _post_result(agent["token"], monitor_id=monitor["id"])
    assert resp.status_code == 401, resp.text
