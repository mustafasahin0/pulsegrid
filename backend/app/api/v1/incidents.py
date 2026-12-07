"""Incident management: list, create, update status, timeline updates."""
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org, get_current_user
from app.core.database import get_db
from app.core.events import publish_org_event
from app.models import (
    Heartbeat,
    Incident,
    IncidentUpdate,
    Monitor,
    Organization,
    User,
)
from app.schemas import (
    IncidentCreateRequest,
    IncidentPatchRequest,
    IncidentRead,
    IncidentUpdateRead,
    IncidentUpdateRequest,
)
from app.worker import CheckEvents, dispatch_alerts

router = APIRouter(prefix="/incidents", tags=["incidents"])

RESOLVED = "resolved"


async def _incident_target_payloads(
    db: AsyncSession, incident: Incident
) -> dict[str, Any]:
    """Build the ``monitor`` / ``heartbeat`` fields for an incident event.

    Monitor incidents carry a ``monitor`` payload and ``heartbeat: None``;
    V4.1 heartbeat incidents (``monitor_id`` NULL) carry a ``heartbeat``
    payload and ``monitor: None``. Mirrors the worker's event shape so
    Slack/email alerts and dashboards read identically.
    """
    if incident.heartbeat_id is not None:
        heartbeat = await db.get(Heartbeat, incident.heartbeat_id)
        return {
            "monitor": None,
            "heartbeat": (
                {"id": heartbeat.id, "name": heartbeat.name}
                if heartbeat
                else {"id": incident.heartbeat_id, "name": "?"}
            ),
        }
    monitor = (
        await db.get(Monitor, incident.monitor_id)
        if incident.monitor_id is not None
        else None
    )
    return {
        "monitor": (
            {
                "id": monitor.id,
                "name": monitor.name,
                "url": monitor.url,
                "method": monitor.method,
            }
            if monitor
            else {"id": incident.monitor_id, "name": "?", "url": "?", "method": "?"}
        ),
        "heartbeat": None,
    }


async def _dispatch_incident_event(
    db: AsyncSession,
    org: Organization,
    incident: Incident,
    event_name: str,
) -> None:
    """Send an incident open/resolve event to the org's alert channels.

    Builds the same event shape the worker emits so Slack/email alerts read
    identically whether the incident came from a check or a manual action.
    """
    payload: dict[str, Any] = {
        "event": event_name,
        "incident": {
            "id": incident.id,
            "title": incident.title,
            "severity": incident.severity,
            "status": incident.status,
            **await _incident_target_payloads(db, incident),
        },
        "timestamp": datetime.now(UTC).isoformat(),
    }
    events = CheckEvents(webhook_events=[(event_name, payload)])
    await dispatch_alerts(db, org.id, events)


async def _get_org_incident(
    db: AsyncSession, org: Organization, incident_id: int
) -> Incident:
    incident = await db.get(Incident, incident_id)
    if incident is None or incident.org_id != org.id:
        raise HTTPException(status_code=404, detail="Incident not found")
    return incident


@router.get("", response_model=list[IncidentRead])
async def list_incidents(
    incident_status: str | None = Query(default=None, alias="status"),
    monitor_id: int | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[Incident]:
    query = select(Incident).where(Incident.org_id == org.id)
    if incident_status:
        query = query.where(Incident.status == incident_status)
    if monitor_id is not None:
        query = query.where(Incident.monitor_id == monitor_id)
    query = query.order_by(Incident.started_at.desc()).limit(limit)
    return list((await db.scalars(query)).all())


@router.post(
    "", response_model=IncidentRead, status_code=status.HTTP_201_CREATED
)
async def create_incident(
    body: IncidentCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> Incident:
    monitor = await db.get(Monitor, body.monitor_id)
    if monitor is None or monitor.org_id != org.id:
        raise HTTPException(status_code=404, detail="Monitor not found")
    incident = Incident(
        org_id=org.id,
        monitor_id=body.monitor_id,
        title=body.title,
        severity=body.severity,
        status="investigating",
    )
    db.add(incident)
    await db.flush()
    db.add(
        IncidentUpdate(
            incident_id=incident.id,
            message="Incident opened manually.",
            status="investigating",
        )
    )
    await db.commit()
    await _dispatch_incident_event(db, org, incident, "incident.opened")
    return incident


@router.get("/{incident_id}", response_model=IncidentRead)
async def get_incident(
    incident_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> Incident:
    return await _get_org_incident(db, org, incident_id)


@router.patch("/{incident_id}", response_model=IncidentRead)
async def patch_incident(
    incident_id: int,
    body: IncidentPatchRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> Incident:
    incident = await _get_org_incident(db, org, incident_id)
    was_resolved = incident.status == RESOLVED
    data = body.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(incident, field, value)
    if incident.status == RESOLVED and incident.resolved_at is None:
        incident.resolved_at = datetime.now(UTC)
    elif incident.status != RESOLVED:
        incident.resolved_at = None
    db.add(
        IncidentUpdate(
            incident_id=incident.id,
            message=f"Incident status changed to {incident.status}.",
            status=incident.status,
        )
    )
    await db.commit()
    if incident.status == RESOLVED and not was_resolved:
        await _dispatch_incident_event(db, org, incident, "incident.resolved")
    return incident


@router.post("/{incident_id}/acknowledge", response_model=IncidentRead)
async def acknowledge_incident(
    incident_id: int,
    org: Organization = Depends(get_current_org),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Incident:
    """Acknowledge an incident (V3.2).

    Stamps acknowledged_at / acknowledged_by (MTTA input for the dashboard
    stats), appends a timeline note, and publishes ``incident.updated`` on
    the org's realtime stream. Any org member may acknowledge.
    """
    incident = await _get_org_incident(db, org, incident_id)
    if incident.acknowledged_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Incident already acknowledged",
        )
    ack_at = datetime.now(UTC)
    incident.acknowledged_at = ack_at
    incident.acknowledged_by = user.id
    db.add(
        IncidentUpdate(
            incident_id=incident.id,
            message=f"Incident acknowledged by {user.full_name or user.email}.",
            status=incident.status,
        )
    )
    await db.commit()
    await db.refresh(incident)

    await publish_org_event(
        org.id,
        "incident.updated",
        {
            "event": "incident.updated",
            "incident": {
                "id": incident.id,
                "title": incident.title,
                "severity": incident.severity,
                "status": incident.status,
                "acknowledged_at": ack_at.isoformat(),
                "acknowledged_by": user.id,
                **await _incident_target_payloads(db, incident),
            },
            "timestamp": datetime.now(UTC).isoformat(),
        },
    )
    return incident


@router.post(
    "/{incident_id}/updates",
    response_model=IncidentUpdateRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_incident_update(
    incident_id: int,
    body: IncidentUpdateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> IncidentUpdate:
    incident = await _get_org_incident(db, org, incident_id)
    update = IncidentUpdate(
        incident_id=incident.id,
        message=body.message,
        status=incident.status,
        is_public=body.is_public,
    )
    db.add(update)
    await db.commit()
    return update


@router.get("/{incident_id}/updates", response_model=list[IncidentUpdateRead])
async def list_incident_updates(
    incident_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[IncidentUpdate]:
    incident = await _get_org_incident(db, org, incident_id)
    result = await db.scalars(
        select(IncidentUpdate)
        .where(IncidentUpdate.incident_id == incident.id)
        .order_by(IncidentUpdate.created_at)
    )
    return list(result.all())
