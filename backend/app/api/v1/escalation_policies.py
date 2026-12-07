"""V4.2: on-call escalation policies.

CRUD for the org's escalation policies (``/api/v1/escalation-policies``).
Each policy is an ordered list of steps binding an alert channel to a
delay in minutes; the worker's escalation sweep
(:func:`app.worker.escalate_incidents`) consumes them while incidents on
bound monitors stay open and unacknowledged.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.models import (
    AlertChannel,
    EscalationPolicy,
    EscalationStep,
    Monitor,
    Organization,
)
from app.schemas import (
    EscalationPolicyCreateRequest,
    EscalationPolicyRead,
    EscalationPolicyUpdateRequest,
)

router = APIRouter(prefix="/escalation-policies", tags=["escalation-policies"])


async def _get_org_policy(
    db: AsyncSession, org: Organization, policy_id: int
) -> EscalationPolicy:
    """Fetch a policy (steps eager-loaded) or 404 — missing or cross-org."""
    policy = await db.scalar(
        select(EscalationPolicy)
        .where(
            EscalationPolicy.id == policy_id,
            EscalationPolicy.org_id == org.id,
        )
        .options(selectinload(EscalationPolicy.steps))
    )
    if policy is None:
        raise HTTPException(status_code=404, detail="Escalation policy not found")
    return policy


async def _check_channels(
    db: AsyncSession, org: Organization, channel_ids: list[int]
) -> None:
    """400 when any referenced alert channel doesn't exist in this org."""
    unique_ids = set(channel_ids)
    owned = (
        await db.scalars(
            select(AlertChannel.id).where(
                AlertChannel.org_id == org.id,
                AlertChannel.id.in_(unique_ids),
            )
        )
    ).all()
    if len(set(owned)) != len(unique_ids):
        raise HTTPException(
            status_code=400, detail="One or more alert channels not found"
        )


# --- Endpoints ---------------------------------------------------------------------


@router.get("", response_model=list[EscalationPolicyRead])
async def list_escalation_policies(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[EscalationPolicy]:
    result = await db.scalars(
        select(EscalationPolicy)
        .where(EscalationPolicy.org_id == org.id)
        .order_by(EscalationPolicy.id)
        .options(selectinload(EscalationPolicy.steps))
    )
    return list(result.all())


@router.get("/{policy_id}", response_model=EscalationPolicyRead)
async def get_escalation_policy(
    policy_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> EscalationPolicy:
    return await _get_org_policy(db, org, policy_id)


@router.post(
    "", response_model=EscalationPolicyRead, status_code=status.HTTP_201_CREATED
)
async def create_escalation_policy(
    body: EscalationPolicyCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> EscalationPolicy:
    await _check_channels(db, org, [s.alert_channel_id for s in body.steps])
    policy = EscalationPolicy(
        org_id=org.id, name=body.name, description=body.description
    )
    db.add(policy)
    await db.flush()  # assign PK so the audit row can reference it
    for order, step in enumerate(body.steps, start=1):
        db.add(
            EscalationStep(
                policy_id=policy.id,
                step_order=order,
                delay_minutes=step.delay_minutes,
                alert_channel_id=step.alert_channel_id,
            )
        )
    await record_audit(
        db,
        org.id,
        "escalation_policy.create",
        resource_type="escalation_policy",
        resource_id=policy.id,
        actor_user_id=actor_id,
        metadata={"name": policy.name, "step_count": len(body.steps)},
        ip_address=ip_addr,
    )
    await db.commit()
    # Re-fetch so the response carries the eager-loaded steps (the fresh
    # object's collection was never loaded, so selectinload populates it).
    return await _get_org_policy(db, org, policy.id)


@router.patch("/{policy_id}", response_model=EscalationPolicyRead)
async def update_escalation_policy(
    policy_id: int,
    body: EscalationPolicyUpdateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> EscalationPolicy:
    policy = await _get_org_policy(db, org, policy_id)
    if body.name is not None:
        policy.name = body.name
    if "description" in body.model_fields_set:
        policy.description = body.description
    if body.steps is not None:
        await _check_channels(db, org, [s.alert_channel_id for s in body.steps])
        # Wholesale replacement: clearing the collection orphans the old
        # steps (the delete-orphan cascade removes their rows on flush);
        # appending through the collection keeps the backref in sync so the
        # response serializes the new steps without a re-fetch.
        policy.steps.clear()
        await db.flush()
        for order, step in enumerate(body.steps, start=1):
            policy.steps.append(
                EscalationStep(
                    policy_id=policy.id,
                    step_order=order,
                    delay_minutes=step.delay_minutes,
                    alert_channel_id=step.alert_channel_id,
                )
            )
    await record_audit(
        db,
        org.id,
        "escalation_policy.update",
        resource_type="escalation_policy",
        resource_id=policy.id,
        actor_user_id=actor_id,
        metadata={"name": policy.name},
        ip_address=ip_addr,
    )
    await db.commit()
    return policy


@router.delete("/{policy_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_escalation_policy(
    policy_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    policy = await _get_org_policy(db, org, policy_id)
    # SQLite doesn't enforce ON DELETE SET NULL — unbind any monitors
    # pointing at this policy explicitly (works on both dialects). The
    # steps go away via the ORM's delete-orphan cascade on policy.steps.
    monitors = (
        await db.scalars(
            select(Monitor).where(Monitor.escalation_policy_id == policy.id)
        )
    ).all()
    for monitor in monitors:
        monitor.escalation_policy_id = None
    await record_audit(
        db,
        org.id,
        "escalation_policy.delete",
        resource_type="escalation_policy",
        resource_id=policy.id,
        actor_user_id=actor_id,
        metadata={"name": policy.name},
        ip_address=ip_addr,
    )
    await db.delete(policy)
    await db.commit()
