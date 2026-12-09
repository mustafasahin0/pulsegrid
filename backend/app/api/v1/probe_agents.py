"""Probe agent registry & token auth (V16.1).

Agents are org-scoped self-hosted runners authenticating via the
``X-Agent-Token`` header (see app/api/deps.py). Only the SHA-256 hash
is stored; the raw ``pg_agent_...`` token is returned exactly once,
in the creation response.

User-auth CRUD mirrors ``api_keys``: any member may list, only
owner/admin (``WriterRole``) may create, rename/disable, or delete.
Agent-auth lives under the ``/me/`` segment (heartbeat and job
polling here in V16.1/V16.2; results in V16.3) so it never collides
with ``/{agent_id}``.

V16.2 assignment semantics: a monitor with ``probe_agent_id`` set is
executed by that agent — the cloud worker skips it, even while the
agent is offline (assigned monitors go stale; there is no automatic
fallback or agent-offline incident in V16). Agent-assigned monitors
ignore ``regions_json``: each job is executed exactly once, by the
agent. Deleting an agent unassigns its monitors (FK SET NULL, plus
an explicit UPDATE below) — they return to the cloud worker and are
never deleted.
"""
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org, get_current_probe_agent
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.core.security import generate_probe_agent_token, hash_probe_agent_token
from app.models import Monitor, Organization, ProbeAgent
from app.schemas import (
    ProbeAgentCreated,
    ProbeAgentCreateRequest,
    ProbeAgentHeartbeatResponse,
    ProbeAgentJobRead,
    ProbeAgentRead,
    ProbeAgentUpdateRequest,
)
from app.worker import monitor_is_due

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


def _seen_at(monitor: Monitor) -> datetime | None:
    """last_checked_at normalized to aware UTC (SQLite returns naive)."""
    seen = monitor.last_checked_at
    if seen is None:
        return None
    return seen if seen.tzinfo is not None else seen.replace(tzinfo=UTC)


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
    actor_id: int = Depends(get_actor_id),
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
    actor_id: int = Depends(get_actor_id),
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
    actor_id: int = Depends(get_actor_id),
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
