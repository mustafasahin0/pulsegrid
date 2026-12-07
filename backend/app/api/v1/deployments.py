"""Deployment & release tracking — change events (V9.1).

Org-scoped CRUD for logged deployments/releases plus an incident
correlation endpoint: ``GET /api/v1/deployments/correlate/{incident_id}``
returns the deployments that landed within ``window_minutes`` (default
60) before the incident started — the prime suspects when triaging an
outage. When the incident's monitor belongs to catalog services (V7.2),
the results narrow to those services' deployments plus org-wide
(service-less) ones; otherwise the whole org's window is returned.

The list endpoint is filterable by ``environment`` and ``service_id``
and ordered newest-first on ``deployed_at`` — the deployment timeline.
"""
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.models import Deployment, Incident, Organization, Service, ServiceMonitor
from app.schemas import (
    DeploymentCorrelateResponse,
    DeploymentCreateRequest,
    DeploymentPatchRequest,
    DeploymentRead,
)

router = APIRouter(prefix="/deployments", tags=["deployments"])


async def _get_org_deployment(
    db: AsyncSession, org: Organization, deployment_id: int
) -> Deployment:
    deployment = await db.get(Deployment, deployment_id)
    if deployment is None or deployment.org_id != org.id:
        raise HTTPException(status_code=404, detail="Deployment not found")
    return deployment


async def _validate_service(
    db: AsyncSession, org: Organization, service_id: int | None
) -> None:
    """A deployment's service must exist and belong to the org (404 otherwise)."""
    if service_id is None:
        return
    service = await db.get(Service, service_id)
    if service is None or service.org_id != org.id:
        raise HTTPException(status_code=404, detail="Service not found")


# --- CRUD ---------------------------------------------------------------------
@router.get("", response_model=list[DeploymentRead])
async def list_deployments(
    environment: str | None = None,
    service_id: int | None = None,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[Deployment]:
    """The deployment timeline — newest first, filterable by environment
    and service."""
    query = select(Deployment).where(Deployment.org_id == org.id)
    if environment is not None:
        query = query.where(Deployment.environment == environment)
    if service_id is not None:
        query = query.where(Deployment.service_id == service_id)
    query = query.order_by(Deployment.deployed_at.desc(), Deployment.id.desc())
    return list((await db.scalars(query)).all())


@router.post("", response_model=DeploymentRead, status_code=status.HTTP_201_CREATED)
async def create_deployment(
    body: DeploymentCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> Deployment:
    await _validate_service(db, org, body.service_id)
    deployment = Deployment(
        org_id=org.id,
        service_id=body.service_id,
        environment=body.environment,
        version=body.version,
        commit_sha=body.commit_sha,
        summary=body.summary,
        deployed_by=body.deployed_by,
        status=body.status,
        deployed_at=body.deployed_at or datetime.now(UTC),
    )
    db.add(deployment)
    await db.flush()  # assign the PK so the audit row can reference it
    await record_audit(
        db,
        org.id,
        "deployment.create",
        resource_type="deployment",
        resource_id=deployment.id,
        actor_user_id=actor_id,
        metadata={
            "version": deployment.version,
            "environment": deployment.environment,
            "service_id": deployment.service_id,
            "status": deployment.status,
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(deployment)
    return deployment


@router.get("/correlate/{incident_id}", response_model=DeploymentCorrelateResponse)
async def correlate_deployments(
    incident_id: int,
    window_minutes: int = Query(default=60, ge=1, le=10080),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> DeploymentCorrelateResponse:
    """Deployments that landed within the window before an incident.

    NOTE: declared before ``/{deployment_id}`` so FastAPI matches the
    literal ``correlate`` segment first (an int path converter would
    otherwise swallow it and 422).

    The window is ``[incident.started_at - window_minutes,
    incident.started_at]`` — deployments after the incident started are
    not "before" it. When the incident's monitor is linked to catalog
    services, results narrow to those services' deployments plus
    org-wide (service-less) ones; an incident without a monitor (e.g.
    heartbeat) sees the whole org's window.
    """
    incident = await db.get(Incident, incident_id)
    if incident is None or incident.org_id != org.id:
        raise HTTPException(status_code=404, detail="Incident not found")

    # SQLite hands back naive datetimes; treat them as UTC so the window
    # math is consistent across dialects.
    started = incident.started_at
    if started is not None and started.tzinfo is None:
        started = started.replace(tzinfo=UTC)
    window_start = started - timedelta(minutes=window_minutes) if started else None

    query = select(Deployment).where(Deployment.org_id == org.id)
    if window_start is not None:
        query = query.where(
            Deployment.deployed_at >= window_start,
            Deployment.deployed_at <= started,
        )
    if incident.monitor_id is not None:
        service_ids = list(
            await db.scalars(
                select(ServiceMonitor.service_id).where(
                    ServiceMonitor.monitor_id == incident.monitor_id
                )
            )
        )
        if service_ids:
            query = query.where(
                or_(
                    Deployment.service_id.is_(None),
                    Deployment.service_id.in_(service_ids),
                )
            )
    query = query.order_by(Deployment.deployed_at.desc(), Deployment.id.desc())
    deployments = list((await db.scalars(query)).all())

    return DeploymentCorrelateResponse(
        incident_id=incident.id,
        incident_title=incident.title,
        incident_started_at=started,
        window_minutes=window_minutes,
        window_start=window_start,
        deployments=deployments,
    )


@router.get("/{deployment_id}", response_model=DeploymentRead)
async def get_deployment(
    deployment_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> Deployment:
    return await _get_org_deployment(db, org, deployment_id)


@router.patch("/{deployment_id}", response_model=DeploymentRead)
async def update_deployment(
    deployment_id: int,
    body: DeploymentPatchRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> Deployment:
    deployment = await _get_org_deployment(db, org, deployment_id)
    updates = body.model_dump(exclude_unset=True)
    # NOT NULL columns reject explicit nulls at the schema level; a
    # service relink is validated here (explicit null detaches).
    if "service_id" in updates:
        await _validate_service(db, org, updates["service_id"])
    for field, value in updates.items():
        setattr(deployment, field, value)
    await record_audit(
        db,
        org.id,
        "deployment.update",
        resource_type="deployment",
        resource_id=deployment.id,
        actor_user_id=actor_id,
        metadata={"version": deployment.version, "changed": sorted(updates)},
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(deployment)
    return deployment


@router.delete("/{deployment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_deployment(
    deployment_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    deployment = await _get_org_deployment(db, org, deployment_id)
    version = deployment.version
    await db.delete(deployment)
    await record_audit(
        db,
        org.id,
        "deployment.delete",
        resource_type="deployment",
        resource_id=deployment.id,
        actor_user_id=actor_id,
        metadata={"version": version},
        ip_address=ip_addr,
    )
    await db.commit()
