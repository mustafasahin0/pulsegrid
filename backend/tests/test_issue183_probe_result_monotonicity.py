"""Issue #183: monotonicity guard on probe-agent result ingestion.

POST /probe-agents/me/results must never apply a result older than the
monitor's last applied one. Ingestion is at-least-once, so an agent
retrying a delayed POST — or flushing a queued backlog out of order —
would otherwise overwrite ``last_status`` / ``last_latency_ms`` /
``last_checked_at`` with stale values, auto-resolve or re-open
incidents against the wrong point in time, and regress
``monitor_is_due`` so the monitor is immediately due again.

The guard (``probe_agents.post_probe_agent_result``):
- strictly older than the last applied result -> 409, nothing stored;
- exact retry of the last applied result -> idempotent 200 no-op
  returning the original row's identity (never an error that could
  break the agent's retry loop, never a duplicate row);
- genuinely newer -> applied exactly as before.

Both stamps come from the agent's own clock (check-now rejects
agent-assigned monitors and the cloud worker skips them), so the guard
only ever drops results the monitor state already superseded — on an
alerting path, under-delivery is a missed page.
"""
from datetime import UTC, datetime, timedelta, timezone

from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import CheckResult

AGENTS = "/api/v1/probe-agents"
RESULTS = "/api/v1/probe-agents/me/results"
MONITORS = "/api/v1/monitors"


# --- Helpers (same harness conventions as test_v16_agent_results) ---------


def _anon_client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")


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


async def _incidents(auth_client, monitor_id: int) -> list[dict]:
    resp = await auth_client.get(
        "/api/v1/incidents", params={"monitor_id": monitor_id}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


async def _result_count(monitor_id: int) -> int:
    async with AsyncSessionLocal() as db:
        return (
            await db.scalar(
                select(func.count())
                .select_from(CheckResult)
                .where(CheckResult.monitor_id == monitor_id)
            )
            or 0
        )


# --- The core regression: stale replay must not regress monitor state ------


async def test_stale_up_after_newer_down_rejected_state_preserved(auth_client):
    agent = await _create_agent(auth_client)
    monitor = await _create_monitor(
        auth_client, agent_id=agent["id"], failure_threshold=1
    )
    # R2 (down) lands first; R1 (up, checked earlier) is replayed late —
    # the exact scenario from issue #183.
    t_new = datetime.now(UTC) - timedelta(minutes=2)
    t_old = datetime.now(UTC) - timedelta(minutes=5)

    down = await _post_result(
        agent["token"],
        monitor_id=monitor["id"],
        status="down",
        error_message="connection refused",
        checked_at=t_new.isoformat(),
    )
    assert down.status_code == 201, down.text
    incidents = await _incidents(auth_client, monitor["id"])
    assert len(incidents) == 1
    assert incidents[0]["status"] == "investigating"

    stale = await _post_result(
        agent["token"],
        monitor_id=monitor["id"],
        status="up",
        latency_ms=10,
        status_code=200,
        checked_at=t_old.isoformat(),
    )
    assert stale.status_code == 409, stale.text
    assert "last applied" in stale.json()["detail"]

    # The stale up did NOT resolve the incident…
    incidents = await _incidents(auth_client, monitor["id"])
    assert len(incidents) == 1
    assert incidents[0]["status"] == "investigating"
    assert incidents[0]["resolved_at"] is None
    # …did not regress the monitor state…
    current = await auth_client.get(f"{MONITORS}/{monitor['id']}")
    assert current.json()["last_status"] == "down"
    assert (
        _as_utc(datetime.fromisoformat(current.json()["last_checked_at"]))
        == t_new
    )
    # …and stored nothing.
    assert await _result_count(monitor["id"]) == 1


async def test_newer_result_still_applied_after_stale_rejection(auth_client):
    # Mutation counterpart of the test above: the guard must reject the
    # stale up WITHOUT also suppressing the legitimate newer result that
    # follows — under-delivery on this path is a missed page.
    agent = await _create_agent(auth_client)
    monitor = await _create_monitor(
        auth_client, agent_id=agent["id"], failure_threshold=1
    )
    t_old = datetime.now(UTC) - timedelta(minutes=6)
    t_mid = datetime.now(UTC) - timedelta(minutes=2)
    t_new = datetime.now(UTC) - timedelta(seconds=30)

    down = await _post_result(
        agent["token"],
        monitor_id=monitor["id"],
        status="down",
        error_message="connection refused",
        checked_at=t_mid.isoformat(),
    )
    assert down.status_code == 201, down.text

    stale = await _post_result(
        agent["token"],
        monitor_id=monitor["id"],
        status="up",
        checked_at=t_old.isoformat(),
    )
    assert stale.status_code == 409, stale.text

    fresh = await _post_result(
        agent["token"],
        monitor_id=monitor["id"],
        status="up",
        latency_ms=55,
        status_code=200,
        checked_at=t_new.isoformat(),
    )
    assert fresh.status_code == 201, fresh.text
    incidents = await _incidents(auth_client, monitor["id"])
    assert len(incidents) == 1
    assert incidents[0]["status"] == "resolved"
    assert incidents[0]["resolved_at"] is not None
    current = await auth_client.get(f"{MONITORS}/{monitor['id']}")
    assert current.json()["last_status"] == "up"
    assert (
        _as_utc(datetime.fromisoformat(current.json()["last_checked_at"]))
        == t_new
    )
    assert await _result_count(monitor["id"]) == 2


# --- Exact retries are idempotent no-ops, not errors ------------------------


async def test_exact_retry_of_last_result_is_idempotent(auth_client):
    agent = await _create_agent(auth_client)
    monitor = await _create_monitor(auth_client, agent_id=agent["id"])
    t = datetime.now(UTC) - timedelta(minutes=1)

    first = await _post_result(
        agent["token"],
        monitor_id=monitor["id"],
        status="up",
        latency_ms=42,
        status_code=200,
        checked_at=t.isoformat(),
    )
    assert first.status_code == 201, first.text

    # Identical POST retried (e.g. the first response was lost in
    # flight): idempotent no-op answering with the original row.
    retry = await _post_result(
        agent["token"],
        monitor_id=monitor["id"],
        status="up",
        latency_ms=42,
        status_code=200,
        checked_at=t.isoformat(),
    )
    assert retry.status_code == 200, retry.text
    body = retry.json()
    assert body["id"] == first.json()["id"]
    assert body["status"] == "up"
    assert _as_utc(datetime.fromisoformat(body["checked_at"])) == t
    # No duplicate row, no state churn, no incident side effects.
    assert await _result_count(monitor["id"]) == 1
    current = await auth_client.get(f"{MONITORS}/{monitor['id']}")
    assert current.json()["last_status"] == "up"
    assert (
        _as_utc(datetime.fromisoformat(current.json()["last_checked_at"]))
        == t
    )
    assert await _incidents(auth_client, monitor["id"]) == []


async def test_exact_retry_of_down_result_no_duplicate_incident(auth_client):
    # The alerting-critical combination: retrying a DOWN result must not
    # stack a second incident or replay the transition.
    agent = await _create_agent(auth_client)
    monitor = await _create_monitor(
        auth_client, agent_id=agent["id"], failure_threshold=1
    )
    t = datetime.now(UTC) - timedelta(minutes=1)

    first = await _post_result(
        agent["token"],
        monitor_id=monitor["id"],
        status="down",
        error_message="connection refused",
        checked_at=t.isoformat(),
    )
    assert first.status_code == 201, first.text

    retry = await _post_result(
        agent["token"],
        monitor_id=monitor["id"],
        status="down",
        error_message="connection refused",
        checked_at=t.isoformat(),
    )
    assert retry.status_code == 200, retry.text
    assert retry.json()["id"] == first.json()["id"]
    assert await _result_count(monitor["id"]) == 1
    incidents = await _incidents(auth_client, monitor["id"])
    assert len(incidents) == 1
    assert incidents[0]["status"] == "investigating"


async def test_exact_retry_same_instant_different_offset_is_idempotent(
    auth_client,
):
    # The same instant expressed with a non-UTC offset must normalize to
    # the same stamp: the first response reports the UTC instant (SQLite
    # drops offsets on storage), and the retry hits the idempotent
    # no-op instead of creating a duplicate row or 409ing.
    agent = await _create_agent(auth_client)
    monitor = await _create_monitor(auth_client, agent_id=agent["id"])
    t_utc = datetime.now(UTC) - timedelta(minutes=1)
    t_plus5 = t_utc.astimezone(timezone(timedelta(hours=5)))

    first = await _post_result(
        agent["token"],
        monitor_id=monitor["id"],
        status="up",
        checked_at=t_utc.isoformat(),
    )
    assert first.status_code == 201, first.text
    assert _as_utc(datetime.fromisoformat(first.json()["checked_at"])) == t_utc

    retry = await _post_result(
        agent["token"],
        monitor_id=monitor["id"],
        status="up",
        checked_at=t_plus5.isoformat(),
    )
    assert retry.status_code == 200, retry.text
    assert retry.json()["id"] == first.json()["id"]
    assert await _result_count(monitor["id"]) == 1
    current = await auth_client.get(f"{MONITORS}/{monitor['id']}")
    assert (
        _as_utc(datetime.fromisoformat(current.json()["last_checked_at"]))
        == t_utc
    )


# --- Guard boundaries ---------------------------------------------------------


async def test_never_checked_monitor_accepts_first_result(auth_client):
    # last_checked_at is NULL until the first result lands: there is no
    # baseline to be older than, so any in-window result applies.
    agent = await _create_agent(auth_client)
    monitor = await _create_monitor(auth_client, agent_id=agent["id"])
    t_old = datetime.now(UTC) - timedelta(hours=12)

    resp = await _post_result(
        agent["token"],
        monitor_id=monitor["id"],
        status="down",
        error_message="connection refused",
        checked_at=t_old.isoformat(),
    )
    assert resp.status_code == 201, resp.text
    current = await auth_client.get(f"{MONITORS}/{monitor['id']}")
    assert current.json()["last_status"] == "down"
    assert (
        _as_utc(datetime.fromisoformat(current.json()["last_checked_at"]))
        == t_old
    )
