"""V4.1: heartbeat / cron-job monitoring.

Two surfaces live here:

* the public ping endpoints (``GET|POST /api/v1/ping/{token}``) — called by
  the customer's cron job with no auth; they record the check-in, flip the
  heartbeat ``up`` and auto-resolve any open heartbeat incident;
* the authenticated CRUD for the org's heartbeats (list / create / patch /
  delete under ``/api/v1/heartbeats``).
"""
import secrets
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.core.events import publish_org_event
from app.models import Heartbeat, Incident, IncidentUpdate, Organization
from app.schemas import (
    HeartbeatCreateRequest,
    HeartbeatPingResponse,
    HeartbeatRead,
    HeartbeatUpdateRequest,
)
from app.worker import CheckEvents, dispatch_alerts, fire_webhook

router = APIRouter(prefix="/heartbeats", tags=["heartbeats"])
ping_router = APIRouter(tags=["heartbeats"])

# POST ping bodies are stored truncated — enough to debug a failed job.
PING_BODY_SNIPPET_LIMIT = 2000


async def _get_org_heartbeat(
    db: AsyncSession, org: Organization, heartbeat_id: int
) -> Heartbeat:
    heartbeat = await db.get(Heartbeat, heartbeat_id)
    if heartbeat is None or heartbeat.org_id != org.id:
        raise HTTPException(status_code=404, detail="Heartbeat not found")
    return heartbeat


# --- Public ping ingestion (no auth — the token is the secret) -----------------


@ping_router.api_route(
    "/ping/{token}", methods=["GET", "POST"], response_model=HeartbeatPingResponse
)
async def heartbeat_ping(
    token: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> HeartbeatPingResponse:
    """Record one check-in for the heartbeat owning *token*.

    Unknown or deactivated tokens get a 404 (existence is not leaked). GET
    is the one-liner cron form; POST bodies are stored (truncated) in
    ``last_payload`` for debugging. A check-in flips the heartbeat ``up``
    and auto-resolves any open incident for it.
    """
    heartbeat = await db.scalar(select(Heartbeat).where(Heartbeat.token == token))
    if heartbeat is None or not heartbeat.is_active:
        raise HTTPException(status_code=404, detail="Heartbeat not found")
    now = datetime.now(UTC)
    previous_status = heartbeat.status
    heartbeat.last_ping_at = now
    heartbeat.last_ping_ip = client_ip(request)
    heartbeat.status = "up"
    if request.method == "POST":
        body = await request.body()
        heartbeat.last_payload = (
            body.decode("utf-8", errors="replace")[:PING_BODY_SNIPPET_LIMIT]
            if body
            else None
        )

    # A check-in recovers the heartbeat: auto-resolve its open incidents.
    open_incidents = (
        await db.scalars(
            select(Incident).where(
                Incident.heartbeat_id == heartbeat.id,
                Incident.status != "resolved",
            )
        )
    ).all()
    events = CheckEvents()
    heartbeat_payload = {"id": heartbeat.id, "name": heartbeat.name}
    for incident in open_incidents:
        incident.status = "resolved"
        incident.resolved_at = now
        db.add(
            IncidentUpdate(
                incident_id=incident.id,
                message="Check-in received; incident auto-resolved.",
                status="resolved",
            )
        )
        resolved = (
            "incident.resolved",
            {
                "event": "incident.resolved",
                "incident": {
                    "id": incident.id,
                    "title": incident.title,
                    "severity": incident.severity,
                    "status": "resolved",
                    "monitor": None,
                    "heartbeat": heartbeat_payload,
                },
                "timestamp": now.isoformat(),
            },
        )
        events.webhook_events.append(resolved)
        events.live_events.append(resolved)
    if previous_status != "up":
        # Only on transitions — high-frequency pings must not spam the bus.
        events.live_events.append(
            (
                "heartbeat.up",
                {
                    "event": "heartbeat.up",
                    "heartbeat": heartbeat_payload,
                    "timestamp": now.isoformat(),
                },
            )
        )
    await db.commit()
    # Notify alert channels / status subscribers on auto-resolve transitions,
    # deliver signed webhooks (V5.3), then stream to connected dashboards
    # (no-op when Redis is down).
    await dispatch_alerts(db, heartbeat.org_id, events)
    for event_name, payload in events.webhook_events:
        await fire_webhook(db, heartbeat.org_id, event_name, payload)
    for event_name, payload in events.live_events:
        await publish_org_event(heartbeat.org_id, event_name, payload)
    return HeartbeatPingResponse(status="ok", name=heartbeat.name)


# --- Authenticated CRUD ----------------------------------------------------------


@router.get("", response_model=list[HeartbeatRead])
async def list_heartbeats(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[Heartbeat]:
    result = await db.scalars(
        select(Heartbeat).where(Heartbeat.org_id == org.id).order_by(Heartbeat.id)
    )
    return list(result.all())


@router.post(
    "", response_model=HeartbeatRead, status_code=status.HTTP_201_CREATED
)
async def create_heartbeat(
    body: HeartbeatCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> Heartbeat:
    heartbeat = Heartbeat(
        org_id=org.id, token=secrets.token_urlsafe(32), **body.model_dump()
    )
    db.add(heartbeat)
    await db.flush()  # assign PK so the audit row can reference it
    await record_audit(
        db,
        org.id,
        "heartbeat.create",
        resource_type="heartbeat",
        resource_id=heartbeat.id,
        actor_user_id=actor_id,
        metadata={"name": heartbeat.name},
        ip_address=ip_addr,
    )
    await db.commit()
    return heartbeat


@router.patch("/{heartbeat_id}", response_model=HeartbeatRead)
async def update_heartbeat(
    heartbeat_id: int,
    body: HeartbeatUpdateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> Heartbeat:
    heartbeat = await _get_org_heartbeat(db, org, heartbeat_id)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(heartbeat, field, value)
    await db.commit()
    return heartbeat


@router.delete("/{heartbeat_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_heartbeat(
    heartbeat_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    heartbeat = await _get_org_heartbeat(db, org, heartbeat_id)
    await record_audit(
        db,
        org.id,
        "heartbeat.delete",
        resource_type="heartbeat",
        resource_id=heartbeat.id,
        actor_user_id=actor_id,
        metadata={"name": heartbeat.name},
        ip_address=ip_addr,
    )
    await db.delete(heartbeat)
    await db.commit()
