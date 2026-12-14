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

from app.api.deps import (
    WriterRole,
    get_current_membership,
    get_current_org,
    is_api_key_principal,
)
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.core.events import publish_org_event
from app.core.redact import REDACTED_VALUE, can_reveal_credentials
from app.core.request_body import read_bounded_request_body
from app.models import (
    Heartbeat,
    Incident,
    IncidentUpdate,
    Membership,
    Organization,
)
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
# Issue #83: hard cap on the request body the public ping endpoint will
# buffer into memory. The stored snippet is 2000 *chars*; UTF-8 chars take
# up to 4 bytes, so 16 KiB is the snippet limit plus 2x headroom. Bytes
# past the cap are never buffered: the handler stream-reads under the cap
# (inclusive) and answers 413 once it is passed. The directly published
# backend port bypasses nginx's client_max_body_size, so this cap is the
# only bound on the direct path.
PING_MAX_BODY_BYTES = 1 << 14  # 16 KiB


async def _get_org_heartbeat(
    db: AsyncSession, org: Organization, heartbeat_id: int
) -> Heartbeat:
    heartbeat = await db.get(Heartbeat, heartbeat_id)
    if heartbeat is None or heartbeat.org_id != org.id:
        raise HTTPException(status_code=404, detail="Heartbeat not found")
    return heartbeat


def _heartbeat_read(
    heartbeat: Heartbeat, *, reveal_secrets: bool
) -> HeartbeatRead:
    """Serialize a heartbeat row, masking the ping-URL secret.

    Issue #76: ``token`` is the capability secret inside the public,
    unauthenticated ping URL — anyone holding it can mark the heartbeat
    up and auto-resolve its open incidents. Member-facing reads mask it
    unless the caller is a *human* writer role
    (:func:`~app.core.redact.can_reveal_credentials`); API keys of
    either scope are masked like read-only members (#64/#69/#70).

    The ``WriterRole``-gated create passes ``reveal_secrets=True``:
    that response is the capture moment for the freshly minted token
    (mirroring the alert-channel create echo and the on-call
    calendar-token mint). Patch re-echoes only to human writers — the
    token is pre-existing and was not submitted by the caller, so a
    write-scoped key's PATCH response must not become a harvest
    channel.

    The mask is applied to the response object, never to the ORM row —
    writing it back would dirty the live instance and could persist the
    mask over the real token, silently breaking the customer's cron
    job (the public ping must keep working after any member read).
    """
    read = HeartbeatRead.model_validate(heartbeat)
    if not reveal_secrets:
        read.token = REDACTED_VALUE
    return read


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

    # Issue #83: read (and bound) the POST body *before* any check-in
    # mutation, so an oversized body is rejected with 413 without recording
    # a partial check-in. GET pings carry no body and leave last_payload
    # untouched, exactly as before.
    payload_snippet: str | None = None
    if request.method == "POST":
        body = await read_bounded_request_body(request, max_bytes=PING_MAX_BODY_BYTES)
        payload_snippet = (
            body.decode("utf-8", errors="replace")[:PING_BODY_SNIPPET_LIMIT]
            if body
            else None
        )

    now = datetime.now(UTC)
    previous_status = heartbeat.status
    heartbeat.last_ping_at = now
    heartbeat.last_ping_ip = client_ip(request)
    heartbeat.status = "up"
    if request.method == "POST":
        heartbeat.last_payload = payload_snippet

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
    request: Request,
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> list[HeartbeatRead]:
    """Issue #76: member-facing read — the ping-URL secret is masked for
    everyone but a human writer role that configures the cron job (a
    write-scoped key's synthetic admin membership is masked too)."""
    result = await db.scalars(
        select(Heartbeat).where(Heartbeat.org_id == org.id).order_by(Heartbeat.id)
    )
    reveal_secrets = can_reveal_credentials(
        membership.role, is_api_key=is_api_key_principal(request)
    )
    return [_heartbeat_read(h, reveal_secrets=reveal_secrets) for h in result.all()]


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
    # Capture moment: the WriterRole-gated create returns the freshly
    # minted token (issue #76) — the caller's own request just generated
    # it, so nothing pre-existing is revealed.
    return _heartbeat_read(heartbeat, reveal_secrets=True)


@router.patch("/{heartbeat_id}", response_model=HeartbeatRead)
async def update_heartbeat(
    heartbeat_id: int,
    body: HeartbeatUpdateRequest,
    request: Request,
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> HeartbeatRead:
    heartbeat = await _get_org_heartbeat(db, org, heartbeat_id)
    updates = body.model_dump(exclude_unset=True)
    # Issue #216: the changed field NAMES only — the ping token is a
    # capability secret (#76) and is not even patchable, so it never
    # enters the audit metadata.
    changed = sorted(updates)
    for field, value in updates.items():
        setattr(heartbeat, field, value)
    await record_audit(
        db,
        org.id,
        "heartbeat.update",
        resource_type="heartbeat",
        resource_id=heartbeat.id,
        actor_user_id=actor_id,
        metadata={"name": heartbeat.name, "changed": changed},
        ip_address=ip_addr,
    )
    await db.commit()
    # Issue #76: the stored token was not submitted by this caller, so a
    # write-scoped API key gets the mask here — only a human writer role
    # (which can read the full token via the list endpoint anyway) sees
    # it echoed back.
    return _heartbeat_read(
        heartbeat,
        reveal_secrets=can_reveal_credentials(
            membership.role, is_api_key=is_api_key_principal(request)
        ),
    )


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
