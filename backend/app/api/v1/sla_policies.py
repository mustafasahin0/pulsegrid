"""V7.3: SLA policies — per-severity ack / resolve response-time targets.

One policy per severity (``critical`` / ``major`` / ``minor``) per org —
a duplicate severity 409s. Policies are optional: the metrics endpoint
falls back to the defaults (15 min ack / 120 min resolve) for severities
without a row. Mutations are writer-gated (owner/admin) and audited.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.models import Organization, SlaPolicy
from app.schemas import SlaPolicyCreateRequest, SlaPolicyPatchRequest, SlaPolicyRead

router = APIRouter(prefix="/sla-policies", tags=["sla-policies"])


async def _get_org_policy(
    db: AsyncSession, org: Organization, policy_id: int
) -> SlaPolicy:
    policy = await db.get(SlaPolicy, policy_id)
    if policy is None or policy.org_id != org.id:
        raise HTTPException(status_code=404, detail="SLA policy not found")
    return policy


@router.get("", response_model=list[SlaPolicyRead])
async def list_sla_policies(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[SlaPolicy]:
    rows = (
        await db.scalars(
            select(SlaPolicy)
            .where(SlaPolicy.org_id == org.id)
            .order_by(SlaPolicy.severity, SlaPolicy.id)
        )
    ).all()
    return list(rows)


@router.post(
    "", response_model=SlaPolicyRead, status_code=status.HTTP_201_CREATED
)
async def create_sla_policy(
    body: SlaPolicyCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> SlaPolicy:
    """Create one severity's policy (409 if the org already has one).

    Concurrent duplicate creates are race-safe (#154): the probe below is
    check-then-act, so the INSERT runs inside a SAVEPOINT (mirroring #153's
    link fix) and collides on ``uq_sla_policies_pair`` (migration 0061) — the
    loser rolls back only its own insert, re-reads the pair, and returns the
    same 409 a sequential second create gets.
    """
    duplicate = await db.scalar(
        select(SlaPolicy).where(
            SlaPolicy.org_id == org.id, SlaPolicy.severity == body.severity
        )
    )
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"An SLA policy for severity '{body.severity}' already exists",
        )
    policy = SlaPolicy(
        org_id=org.id,
        severity=body.severity,
        ack_target_minutes=body.ack_target_minutes,
        resolve_target_minutes=body.resolve_target_minutes,
    )
    # The probe above is check-then-act (#154): two concurrent POSTs for the
    # same severity can each observe "no row" and both INSERT. The unique
    # constraint (migration 0061) is the real gate — the INSERT runs inside
    # a SAVEPOINT so a collision rolls back only the losing insert; the
    # loser then re-reads the pair and returns the same 409 a sequential
    # duplicate gets, never an unhandled IntegrityError 500 and never a
    # silently committed twin row (which would make the metrics endpoint's
    # {severity: policy} dict pick whichever duplicate was read last). A
    # collision the re-read cannot attribute is re-raised to stay visible,
    # never masked as a clean 409.
    try:
        async with db.begin_nested():
            db.add(policy)
            await db.flush()
    except IntegrityError:
        winner = await db.scalar(
            select(SlaPolicy.id).where(
                SlaPolicy.org_id == org.id, SlaPolicy.severity == body.severity
            )
        )
        if winner is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"An SLA policy for severity '{body.severity}' already exists",
            ) from None
        raise
    await record_audit(
        db,
        org.id,
        "sla_policy.create",
        resource_type="sla_policy",
        resource_id=policy.id,
        actor_user_id=actor_id,
        metadata={
            "severity": policy.severity,
            "ack_target_minutes": policy.ack_target_minutes,
            "resolve_target_minutes": policy.resolve_target_minutes,
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(policy)
    return policy


@router.get("/{policy_id}", response_model=SlaPolicyRead)
async def get_sla_policy(
    policy_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> SlaPolicy:
    return await _get_org_policy(db, org, policy_id)


@router.patch("/{policy_id}", response_model=SlaPolicyRead)
async def patch_sla_policy(
    policy_id: int,
    body: SlaPolicyPatchRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> SlaPolicy:
    policy = await _get_org_policy(db, org, policy_id)
    updates = body.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(policy, field, value)
    await record_audit(
        db,
        org.id,
        "sla_policy.update",
        resource_type="sla_policy",
        resource_id=policy.id,
        actor_user_id=actor_id,
        metadata={
            "severity": policy.severity,
            "changed": sorted(updates.keys()),
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(policy)
    return policy


@router.delete("/{policy_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_sla_policy(
    policy_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    policy = await _get_org_policy(db, org, policy_id)
    await record_audit(
        db,
        org.id,
        "sla_policy.delete",
        resource_type="sla_policy",
        resource_id=policy.id,
        actor_user_id=actor_id,
        metadata={"severity": policy.severity},
        ip_address=ip_addr,
    )
    await db.delete(policy)
    await db.commit()
