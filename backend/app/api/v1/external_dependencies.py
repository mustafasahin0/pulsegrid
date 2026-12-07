"""V8.2: external dependencies & third-party status tracking.

CRUD for the third-party providers an org tracks (AWS, Cloudflare,
Stripe, GitHub, custom …) plus:

* POST ``/external-dependencies/{id}/status`` — updates the current
  status (stamping ``last_checked_at`` and ``last_note``) and records
  the transition in ``external_dependency_events`` so the dependency
  keeps a full status history.
* GET ``/external-dependencies/{id}/events`` — that history, newest
  first.
* GET ``/external-dependencies/summary`` — org-wide counts by status.

All endpoints are scoped to the caller's org; mutations are
writer-gated (owner/admin) and audited.
"""
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.models import (
    ExternalDependency,
    ExternalDependencyEvent,
    Organization,
)
from app.schemas import (
    DEPENDENCY_STATUSES,
    ExternalDependencyCreateRequest,
    ExternalDependencyEventRead,
    ExternalDependencyPatchRequest,
    ExternalDependencyRead,
    ExternalDependencyStatusUpdateRequest,
    ExternalDependencySummary,
)

router = APIRouter(prefix="/external-dependencies", tags=["external-dependencies"])


async def _get_org_dependency(
    db: AsyncSession, org: Organization, dependency_id: int
) -> ExternalDependency:
    dependency = await db.get(ExternalDependency, dependency_id)
    if dependency is None or dependency.org_id != org.id:
        raise HTTPException(
            status_code=404, detail="External dependency not found"
        )
    return dependency


# --- Summary -----------------------------------------------------------------------
# Registered before /{dependency_id} so "summary" is not parsed as an id.
@router.get("/summary", response_model=ExternalDependencySummary)
async def dependency_summary(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> ExternalDependencySummary:
    rows = (
        await db.execute(
            select(
                ExternalDependency.current_status,
                func.count(ExternalDependency.id),
            )
            .where(ExternalDependency.org_id == org.id)
            .group_by(ExternalDependency.current_status)
        )
    ).all()
    counts = {row[0]: row[1] for row in rows}
    return ExternalDependencySummary(
        total=sum(counts.values()),
        **{status_name: counts.get(status_name, 0) for status_name in DEPENDENCY_STATUSES},
    )


# --- CRUD ----------------------------------------------------------------------------
@router.get(
    "", response_model=list[ExternalDependencyRead], status_code=status.HTTP_200_OK
)
async def list_external_dependencies(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[ExternalDependency]:
    rows = (
        await db.scalars(
            select(ExternalDependency)
            .where(ExternalDependency.org_id == org.id)
            .order_by(ExternalDependency.id)
        )
    ).all()
    return list(rows)


@router.post(
    "", response_model=ExternalDependencyRead, status_code=status.HTTP_201_CREATED
)
async def create_external_dependency(
    body: ExternalDependencyCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> ExternalDependency:
    dependency = ExternalDependency(
        org_id=org.id,
        name=body.name,
        provider=body.provider,
        status_url=body.status_url,
    )
    db.add(dependency)
    await db.flush()
    await record_audit(
        db,
        org.id,
        "external_dependency.create",
        resource_type="external_dependency",
        resource_id=dependency.id,
        actor_user_id=actor_id,
        metadata={
            "name": dependency.name,
            "provider": dependency.provider,
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(dependency)
    return dependency


@router.get("/{dependency_id}", response_model=ExternalDependencyRead)
async def get_external_dependency(
    dependency_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> ExternalDependency:
    return await _get_org_dependency(db, org, dependency_id)


@router.patch("/{dependency_id}", response_model=ExternalDependencyRead)
async def patch_external_dependency(
    dependency_id: int,
    body: ExternalDependencyPatchRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> ExternalDependency:
    dependency = await _get_org_dependency(db, org, dependency_id)
    updates = body.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(dependency, field, value)
    await record_audit(
        db,
        org.id,
        "external_dependency.update",
        resource_type="external_dependency",
        resource_id=dependency.id,
        actor_user_id=actor_id,
        metadata={"changed": sorted(updates.keys())},
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(dependency)
    return dependency


@router.delete(
    "/{dependency_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_external_dependency(
    dependency_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    dependency = await _get_org_dependency(db, org, dependency_id)
    await record_audit(
        db,
        org.id,
        "external_dependency.delete",
        resource_type="external_dependency",
        resource_id=dependency.id,
        actor_user_id=actor_id,
        metadata={"name": dependency.name, "provider": dependency.provider},
        ip_address=ip_addr,
    )
    await db.delete(dependency)
    await db.commit()


# --- Status updates & history -----------------------------------------------------------
@router.post(
    "/{dependency_id}/status", response_model=ExternalDependencyRead
)
async def update_dependency_status(
    dependency_id: int,
    body: ExternalDependencyStatusUpdateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> ExternalDependency:
    """Update the dependency's current status and record the transition.

    The event is written even when the status is unchanged — a repeated
    check with the same outcome is still worth a history entry (it
    usually carries a note).
    """
    dependency = await _get_org_dependency(db, org, dependency_id)
    previous_status = dependency.current_status
    dependency.current_status = body.status
    dependency.last_checked_at = datetime.now(UTC)
    dependency.last_note = body.note
    event = ExternalDependencyEvent(
        dependency_id=dependency.id,
        previous_status=previous_status,
        new_status=body.status,
        note=body.note,
    )
    db.add(event)
    await db.flush()
    await record_audit(
        db,
        org.id,
        "external_dependency.status_update",
        resource_type="external_dependency",
        resource_id=dependency.id,
        actor_user_id=actor_id,
        metadata={
            "previous_status": previous_status,
            "new_status": body.status,
            "note": body.note,
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(dependency)
    return dependency


@router.get(
    "/{dependency_id}/events",
    response_model=list[ExternalDependencyEventRead],
)
async def list_dependency_events(
    dependency_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[ExternalDependencyEvent]:
    dependency = await _get_org_dependency(db, org, dependency_id)
    rows = (
        await db.scalars(
            select(ExternalDependencyEvent)
            .where(ExternalDependencyEvent.dependency_id == dependency.id)
            .order_by(
                ExternalDependencyEvent.recorded_at.desc(),
                ExternalDependencyEvent.id.desc(),
            )
        )
    ).all()
    return list(rows)
