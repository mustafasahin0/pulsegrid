"""Probe agent registry & token auth (V16.1).

Agents are org-scoped self-hosted runners authenticating via the
``X-Agent-Token`` header (see app/api/deps.py). Only the SHA-256 hash
is stored; the raw ``pg_agent_...`` token is returned exactly once,
in the creation response.

User-auth CRUD mirrors ``api_keys``: any member may list, only
owner/admin (``WriterRole``) may create, rename/disable, or delete.
Agent-auth lives under the ``/me/`` segment (heartbeat here; jobs
and results in V16.2/V16.3) so it never collides with ``/{agent_id}``.
"""
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org, get_current_probe_agent
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.core.security import generate_probe_agent_token, hash_probe_agent_token
from app.models import Organization, ProbeAgent
from app.schemas import (
    ProbeAgentCreated,
    ProbeAgentCreateRequest,
    ProbeAgentHeartbeatResponse,
    ProbeAgentRead,
    ProbeAgentUpdateRequest,
)

router = APIRouter(prefix="/probe-agents", tags=["probe-agents"])


def _read(agent: ProbeAgent) -> ProbeAgentRead:
    return ProbeAgentRead(
        id=agent.id,
        org_id=agent.org_id,
        name=agent.name,
        token_prefix=agent.token_prefix,
        is_active=agent.is_active,
        last_seen_at=agent.last_seen_at,
        is_online=agent.is_online,
        created_by_user_id=agent.created_by_user_id,
        created_at=agent.created_at,
    )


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
    return [_read(agent) for agent in agents]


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
    return _read(agent)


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
