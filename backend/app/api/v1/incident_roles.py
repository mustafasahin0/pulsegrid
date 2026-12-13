"""V7.3: incident roles — assign / list / remove incident command roles.

Incidents get a small role board (``commander`` / ``comms`` / ``scribe`` /
``responder``): who is running the incident, who is talking to users, who
is taking notes, who is digging in. One row per (incident, role) — a
duplicate assignment 409s; reassign means delete-then-assign. The same
user may hold several roles on one incident.

Only org members can be assigned (a foreign user 404s, same convention
as every other cross-org reference). Mutations are writer-gated
(owner/admin) and audited.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.models import Incident, IncidentRole, Membership, Organization, User
from app.schemas import IncidentRoleAssignRequest, IncidentRoleRead

router = APIRouter(prefix="/incidents", tags=["incidents"])


async def _get_org_incident(
    db: AsyncSession, org: Organization, incident_id: int
) -> Incident:
    incident = await db.get(Incident, incident_id)
    if incident is None or incident.org_id != org.id:
        raise HTTPException(status_code=404, detail="Incident not found")
    return incident


async def _role_read(db: AsyncSession, row: IncidentRole) -> IncidentRoleRead:
    """Join the assignee's display fields (built manually, not ORM mode)."""
    user = await db.get(User, row.user_id)
    return IncidentRoleRead(
        id=row.id,
        incident_id=row.incident_id,
        user_id=row.user_id,
        user_name=(user.full_name or user.email) if user else "?",
        user_email=user.email if user else "?",
        role=row.role,
        assigned_at=row.assigned_at,
    )


@router.get("/{incident_id}/roles", response_model=list[IncidentRoleRead])
async def list_incident_roles(
    incident_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[IncidentRoleRead]:
    incident = await _get_org_incident(db, org, incident_id)
    rows = (
        await db.scalars(
            select(IncidentRole)
            .where(IncidentRole.incident_id == incident.id)
            .order_by(IncidentRole.assigned_at, IncidentRole.id)
        )
    ).all()
    return [await _role_read(db, row) for row in rows]


@router.post(
    "/{incident_id}/roles",
    response_model=IncidentRoleRead,
    status_code=status.HTTP_201_CREATED,
)
async def assign_incident_role(
    incident_id: int,
    body: IncidentRoleAssignRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> IncidentRoleRead:
    """Assign one role on an incident (409 if the role is already taken).

    Concurrent duplicate assignments are race-safe (#154): the probe below is
    check-then-act, so the INSERT runs inside a SAVEPOINT (mirroring #153's
    link fix) and collides on ``uq_incident_roles_pair`` (migration 0061) —
    the loser rolls back only its own insert, re-reads the pair, and returns
    the same 409 a sequential duplicate assignment gets.
    """
    incident = await _get_org_incident(db, org, incident_id)
    membership = await db.scalar(
        select(Membership).where(
            Membership.user_id == body.user_id, Membership.org_id == org.id
        )
    )
    if membership is None:
        raise HTTPException(status_code=404, detail="User not found")
    duplicate = await db.scalar(
        select(IncidentRole).where(
            IncidentRole.incident_id == incident.id,
            IncidentRole.role == body.role,
        )
    )
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Role '{body.role}' is already assigned",
        )
    row = IncidentRole(incident_id=incident.id, user_id=body.user_id, role=body.role)
    # The probe above is check-then-act (#154): two concurrent POSTs for the
    # same role can each observe "no row" and both INSERT. The unique
    # constraint (migration 0061) is the real gate — the INSERT runs inside
    # a SAVEPOINT so a collision rolls back only the losing insert; the
    # loser then re-reads the pair and returns the same 409 a sequential
    # duplicate gets, never an unhandled IntegrityError 500 and never a
    # silently committed twin row (two live ``commander`` rows, where a later
    # DELETE of one leaves the other assignment standing). A collision the
    # re-read cannot attribute is re-raised to stay visible, never masked as
    # a clean 409.
    try:
        async with db.begin_nested():
            db.add(row)
            await db.flush()
    except IntegrityError:
        winner = await db.scalar(
            select(IncidentRole.id).where(
                IncidentRole.incident_id == incident.id,
                IncidentRole.role == body.role,
            )
        )
        if winner is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Role '{body.role}' is already assigned",
            ) from None
        raise
    await record_audit(
        db,
        org.id,
        "incident_role.assign",
        resource_type="incident_role",
        resource_id=row.id,
        actor_user_id=actor_id,
        metadata={
            "incident_id": incident.id,
            "user_id": body.user_id,
            "role": body.role,
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(row)
    return await _role_read(db, row)


@router.delete("/{incident_id}/roles/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_incident_role(
    incident_id: int,
    role_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    incident = await _get_org_incident(db, org, incident_id)
    row = await db.get(IncidentRole, role_id)
    if row is None or row.incident_id != incident.id:
        raise HTTPException(status_code=404, detail="Role assignment not found")
    await record_audit(
        db,
        org.id,
        "incident_role.remove",
        resource_type="incident_role",
        resource_id=row.id,
        actor_user_id=actor_id,
        metadata={
            "incident_id": incident.id,
            "user_id": row.user_id,
            "role": row.role,
        },
        ip_address=ip_addr,
    )
    await db.delete(row)
    await db.commit()
