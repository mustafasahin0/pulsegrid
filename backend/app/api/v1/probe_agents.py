"""Probe agent registry & token auth (V16.1).

Agents are org-scoped self-hosted runners authenticating via the
``X-Agent-Token`` header (see app/api/deps.py). Only the SHA-256 hash
is stored; the raw ``pg_agent_...`` token is returned exactly once,
in the creation response.

User-auth CRUD mirrors ``api_keys``: any member may list, only
owner/admin (``WriterRole``) may create, rename/disable, or delete.
Agent-auth lives under the ``/me/`` segment (heartbeat, job polling
and result ingestion here in V16.1–V16.3) so it never collides
with ``/{agent_id}``.

V16.3 result ingestion: a posted result becomes a ``CheckResult``
(``region = agent:<agent_id>``, ``probe_agent_id`` set) fed through
the worker's single-result apply path — incidents, failure
thresholds, maintenance and cascade suppression, alerts, webhooks
and remediation behave exactly as for cloud checks. Ingestion is
at-least-once with a monotonicity guard (#183): a result older than
the monitor's last applied one is rejected (409) and an exact retry
of the last applied result is an idempotent no-op (200), so delayed
retries and out-of-order backlog flushes can never regress monitor
state; a genuinely newer result is always applied.

V16.2 assignment semantics: a monitor with ``probe_agent_id`` set is
executed by that agent — the cloud worker skips it, even while the
agent is offline (assigned monitors go stale; there is no automatic
fallback or agent-offline incident in V16). Agent-assigned monitors
ignore ``regions_json``: each job is executed exactly once, by the
agent. Deleting an agent unassigns its monitors (FK SET NULL, plus
an explicit UPDATE below) — they return to the cloud worker and are
never deleted.
"""
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    WriterRole,
    get_current_org,
    get_current_probe_agent,
    require_human_principal,
)
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.core.events import publish_org_event
from app.core.remediation import run_remediation_from_events
from app.core.security import generate_probe_agent_token, hash_probe_agent_token
from app.models import CheckResult, Monitor, Organization, ProbeAgent
from app.schemas import (
    ProbeAgentCreated,
    ProbeAgentCreateRequest,
    ProbeAgentHeartbeatResponse,
    ProbeAgentJobRead,
    ProbeAgentRead,
    ProbeAgentResultCreate,
    ProbeAgentResultCreated,
    ProbeAgentUpdateRequest,
)
from app.worker import (
    apply_check_result,
    dispatch_alerts,
    fire_webhook,
    monitor_is_due,
)

router = APIRouter(prefix="/probe-agents", tags=["probe-agents"])


def _read(agent: ProbeAgent, assigned_monitors: int = 0) -> ProbeAgentRead:
    return ProbeAgentRead(
        id=agent.id,
        org_id=agent.org_id,
        name=agent.name,
        token_prefix=agent.token_prefix,
        is_active=agent.is_active,
        last_seen_at=agent.last_seen_at,
        is_online=agent.is_online,
        assigned_monitors=assigned_monitors,
        created_by_user_id=agent.created_by_user_id,
        created_at=agent.created_at,
    )


async def _assigned_count(db: AsyncSession, agent_id: int) -> int:
    count = await db.scalar(
        select(func.count())
        .select_from(Monitor)
        .where(Monitor.probe_agent_id == agent_id)
    )
    return count or 0


async def _get_org_agent(
    db: AsyncSession, org: Organization, agent_id: int
) -> ProbeAgent:
    agent = await db.get(ProbeAgent, agent_id)
    if agent is None or agent.org_id != org.id:
        raise HTTPException(status_code=404, detail="Probe agent not found")
    return agent


@router.post("/me/heartbeat", response_model=ProbeAgentHeartbeatResponse)
async def probe_agent_heartbeat(
    agent: ProbeAgent = Depends(get_current_probe_agent),
    db: AsyncSession = Depends(get_db),
) -> ProbeAgentHeartbeatResponse:
    """Agent-auth heartbeat: stamp last_seen_at (also stamped by the
    agent-auth dependency on every authenticated request)."""
    agent.last_seen_at = datetime.now(UTC)
    await db.commit()
    return ProbeAgentHeartbeatResponse(agent_id=agent.id, ok=True)


def _as_utc(value: datetime) -> datetime:
    """Normalize a DB datetime to aware UTC (SQLite returns naive)."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _seen_at(monitor: Monitor) -> datetime | None:
    """last_checked_at normalized to aware UTC (SQLite returns naive)."""
    seen = monitor.last_checked_at
    if seen is None:
        return None
    return _as_utc(seen)


@router.get("/me/jobs", response_model=list[ProbeAgentJobRead])
async def list_probe_agent_jobs(
    limit: int = Query(default=20, ge=1, le=100),
    agent: ProbeAgent = Depends(get_current_probe_agent),
    db: AsyncSession = Depends(get_db),
) -> list[ProbeAgentJobRead]:
    """Agent-auth job polling (V16.2): due monitors assigned to this agent.

    Due = assigned to this agent in its org, not paused, and either
    never checked or last checked at least ``interval_seconds`` ago
    (the shared ``monitor_is_due`` predicate the cloud worker uses).
    Ordered oldest first (never-checked first, then ascending
    ``last_checked_at``, id breaks ties) and bounded by ``limit``.
    Polling is read-only for monitors: it never mutates
    ``last_checked_at`` — only a posted result (V16.3) advances it.

    Agents are trusted org runners: job payloads carry the monitor's
    custom request headers so agents can execute authenticated
    checks (header values must still never be logged).
    """
    now = datetime.now(UTC)
    candidates = (
        await db.scalars(
            select(Monitor).where(
                Monitor.org_id == agent.org_id,
                Monitor.probe_agent_id == agent.id,
                Monitor.is_active.is_(True),
            )
        )
    ).all()
    due = [m for m in candidates if monitor_is_due(m, now)]
    due.sort(
        key=lambda m: (
            _seen_at(m) is not None,
            _seen_at(m) or datetime.min.replace(tzinfo=UTC),
            m.id,
        )
    )
    return [
        ProbeAgentJobRead(
            monitor_id=m.id,
            name=m.name,
            monitor_type=m.monitor_type,
            url=m.url,
            method=m.method,
            interval_seconds=m.interval_seconds,
            timeout_ms=m.timeout_ms,
            expected_status=m.expected_status,
            keyword=m.keyword,
            request_headers_json=m.request_headers_json,
            request_body=m.request_body,
            json_path_assertion=m.json_path_assertion,
            degraded_threshold_ms=m.degraded_threshold_ms,
        )
        for m in due[:limit]
    ]


# V16.3: accepted checked_at window for agent-posted results. The
# 24h floor bounds replay of ancient results; the +5min allowance
# absorbs agent clock skew. Both bounds are inclusive.
RESULT_MAX_AGE = timedelta(hours=24)
RESULT_MAX_FUTURE_SKEW = timedelta(minutes=5)


@router.post(
    "/me/results",
    response_model=ProbeAgentResultCreated,
    status_code=status.HTTP_201_CREATED,
)
async def post_probe_agent_result(
    body: ProbeAgentResultCreate,
    response: Response,
    agent: ProbeAgent = Depends(get_current_probe_agent),
    db: AsyncSession = Depends(get_db),
) -> ProbeAgentResultCreated:
    """Agent-auth result ingestion (V16.3).

    The monitor must exist in the agent's org (404) and be assigned
    to *this* agent (403). The result is persisted as a
    ``CheckResult`` with ``region = agent:<agent_id>`` and fed
    through the worker's single-result apply path, so incidents,
    failure thresholds, maintenance/cascade suppression, alerts,
    webhooks and remediation behave identically to cloud checks;
    events are then dispatched exactly like the worker's
    ``_process_monitor`` does. At-least-once with a monotonicity
    guard (#183): a ``checked_at`` older than the monitor's last
    applied result is rejected (409) and an exact retry of the last
    applied result returns 200 with the original row's identity
    without re-applying; only a strictly newer result creates a row.
    """
    monitor = await db.get(Monitor, body.monitor_id)
    if monitor is None or monitor.org_id != agent.org_id:
        raise HTTPException(status_code=404, detail="Monitor not found")
    if monitor.probe_agent_id != agent.id:
        raise HTTPException(
            status_code=403,
            detail="Monitor is not assigned to this probe agent",
        )
    # #183: take the same per-monitor row lock apply_check_results
    # takes (Issue #82) and re-read the state columns under it, so the
    # monotonicity guard below compares against the latest committed
    # state — a concurrent newer result committing between the initial
    # fetch and the guard cannot be raced, and the apply's
    # previous_status transition logic stays correct. On SQLite the
    # lock compiles to a plain SELECT; there the engine's serialized
    # writes plus this re-read cover the same ground.
    await db.execute(
        select(Monitor.id).where(Monitor.id == monitor.id).with_for_update()
    )
    await db.refresh(
        monitor,
        attribute_names=["last_checked_at", "last_status", "last_latency_ms"],
    )
    # Normalize to UTC once (#183): the window comparison, the guard,
    # and the stored row then all key off the same instant. SQLite
    # drops tz offsets on storage, so persisting a non-UTC offset
    # would otherwise write the wrong wall time.
    checked_at = body.checked_at.astimezone(UTC)
    now = datetime.now(UTC)
    if not (now - RESULT_MAX_AGE <= checked_at <= now + RESULT_MAX_FUTURE_SKEW):
        raise HTTPException(
            status_code=422,
            detail=(
                "checked_at must be within the last 24 hours "
                "(and no more than 5 minutes in the future)"
            ),
        )
    # #183 monotonicity guard: ingestion is at-least-once, so a delayed
    # retry or an out-of-order backlog flush must never overwrite the
    # monitor state with a result older than the last applied one —
    # stale last_status/last_checked_at, incidents resolved or re-opened
    # against the wrong point in time, and monitor_is_due regressed so
    # the monitor is immediately due again. Both stamps come from this
    # agent's own clock (check-now rejects agent-assigned monitors and
    # the cloud worker skips them), so no server/agent skew is involved:
    # only a result genuinely older than the last applied one is
    # dropped — on an alerting path, under-delivery is a missed page.
    last_applied = _seen_at(monitor)
    if last_applied is not None and checked_at < last_applied:
        raise HTTPException(
            status_code=409,
            detail=(
                "checked_at is older than the monitor's last applied "
                "result; the monitor state already reflects a newer "
                "check, so this stale result was not applied"
            ),
        )
    if last_applied is not None and checked_at == last_applied:
        # Exact retry of the last applied result: idempotent no-op —
        # answer 200 with the original row's identity instead of
        # creating a duplicate row and replaying the transition, and
        # instead of erroring the agent's retry loop for a result that
        # is already ingested.
        existing = await db.scalar(
            select(CheckResult)
            .where(
                CheckResult.monitor_id == monitor.id,
                CheckResult.probe_agent_id == agent.id,
            )
            .order_by(CheckResult.id.desc())
            .limit(1)
        )
        if existing is not None and _as_utc(existing.checked_at) == checked_at:
            response.status_code = 200
            return ProbeAgentResultCreated(
                id=existing.id,
                status=existing.status,
                checked_at=checked_at,
            )
        # No matching row (something else stamped last_checked_at at
        # the identical instant): fall through and apply — an equal
        # stamp is not a regression, and never dropping a result is
        # the safer side.
    result = CheckResult(
        monitor_id=monitor.id,
        status=body.status,
        region=f"agent:{agent.id}",
        latency_ms=body.latency_ms,
        status_code=body.status_code,
        error_message=body.error_message,
        assertion_error=body.assertion_error,
        ssl_expiry_days=None,
        probe_agent_id=agent.id,
        checked_at=checked_at,
    )
    events = await apply_check_result(db, monitor, result)
    await db.commit()
    await db.refresh(result)
    # Event dispatch parity with the cloud worker's _process_monitor:
    # webhooks, alert channels, remediation, then live dashboard events.
    for event_name, payload in events.webhook_events:
        await fire_webhook(db, agent.org_id, event_name, payload)
    await dispatch_alerts(db, agent.org_id, events)
    await run_remediation_from_events(db, agent.org_id, events.webhook_events)
    for event_name, payload in events.live_events:
        await publish_org_event(agent.org_id, event_name, payload)
    return ProbeAgentResultCreated(
        id=result.id,
        status=result.status,
        checked_at=result.checked_at,
    )


@router.get("", response_model=list[ProbeAgentRead])
async def list_probe_agents(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[ProbeAgentRead]:
    agents = (
        await db.scalars(
            select(ProbeAgent)
            .where(ProbeAgent.org_id == org.id)
            .order_by(ProbeAgent.id)
        )
    ).all()
    counts = dict(
        (
            await db.execute(
                select(Monitor.probe_agent_id, func.count())
                .where(
                    Monitor.org_id == org.id,
                    Monitor.probe_agent_id.is_not(None),
                )
                .group_by(Monitor.probe_agent_id)
            )
        ).all()
    )
    return [_read(agent, counts.get(agent.id, 0)) for agent in agents]


@router.post(
    "", response_model=ProbeAgentCreated, status_code=status.HTTP_201_CREATED
)
async def create_probe_agent(
    body: ProbeAgentCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    # Minting runner credentials is administration: human-only (#64).
    _human: None = Depends(require_human_principal),
    actor_id: int | None = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> ProbeAgentCreated:
    raw_token = generate_probe_agent_token()
    agent = ProbeAgent(
        org_id=org.id,
        name=body.name,
        # Display hint only: the pg_agent_ prefix plus a few random chars.
        token_prefix=raw_token[:16],
        hashed_token=hash_probe_agent_token(raw_token),
        created_by_user_id=actor_id,
    )
    db.add(agent)
    await db.flush()  # assign PK so the audit row can reference it
    await record_audit(
        db,
        org.id,
        "probe_agent.create",
        resource_type="probe_agent",
        resource_id=agent.id,
        actor_user_id=actor_id,
        metadata={"name": agent.name},
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(agent)
    return ProbeAgentCreated(
        **_read(agent).model_dump(),
        token=raw_token,
    )


@router.patch("/{agent_id}", response_model=ProbeAgentRead)
async def update_probe_agent(
    agent_id: int,
    body: ProbeAgentUpdateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    _human: None = Depends(require_human_principal),
    actor_id: int | None = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> ProbeAgentRead:
    agent = await _get_org_agent(db, org, agent_id)
    changed = body.model_fields_set
    if "name" in changed and body.name is not None:
        agent.name = body.name
    if "is_active" in changed and body.is_active is not None:
        agent.is_active = body.is_active
    metadata: dict[str, object] = {"name": agent.name, "is_active": agent.is_active}
    await record_audit(
        db,
        org.id,
        "probe_agent.update",
        resource_type="probe_agent",
        resource_id=agent.id,
        actor_user_id=actor_id,
        metadata=metadata,
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(agent)
    return _read(agent, await _assigned_count(db, agent.id))


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_probe_agent(
    agent_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    _human: None = Depends(require_human_principal),
    actor_id: int | None = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    agent = await _get_org_agent(db, org, agent_id)
    # Unassign its monitors first (the FK's SET NULL is the database
    # backstop; this explicit UPDATE is the dialect-independent path,
    # mirroring monitor-groups delete): monitors return to the cloud
    # worker, never deleted.
    await db.execute(
        update(Monitor)
        .where(Monitor.probe_agent_id == agent.id)
        .values(probe_agent_id=None)
    )
    await record_audit(
        db,
        org.id,
        "probe_agent.delete",
        resource_type="probe_agent",
        resource_id=agent.id,
        actor_user_id=actor_id,
        metadata={"name": agent.name},
        ip_address=ip_addr,
    )
    await db.delete(agent)
    await db.commit()
