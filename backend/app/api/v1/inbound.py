"""V8.3: inbound alert integrations & webhook ingestion.

Two surfaces:

* Authenticated CRUD under ``/inbound-integrations`` (org-scoped,
  writer-gated mutations, audited) plus per-integration event history.
* The public ingest endpoint ``POST /ingest/{ingest_token}`` — the
  token *is* the credential (same convention as the heartbeat ping).
  It stores an ``inbound_events`` row (extracted title/severity/
  external_id + raw payload), bumps ``events_received`` and — when the
  integration has ``auto_create_incident`` — opens an incident in the
  integration's org and links it to the event.

The ingest body is free-form JSON: ``title``/``severity``/``external_id``
are picked out with sensible fallbacks (integration name / default
severity / none), and the raw body is stored truncated for debugging.
"""
import json
import secrets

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
from app.core.recurrence import record_incident_recurrence
from app.core.redact import REDACTED_VALUE, can_reveal_credentials
from app.core.request_body import read_bounded_request_body
from app.models import (
    InboundEvent,
    InboundIntegration,
    Incident,
    Membership,
    Organization,
)
from app.schemas import (
    INBOUND_SEVERITIES,
    INBOUND_TO_INCIDENT_SEVERITY,
    InboundEventRead,
    InboundIntegrationCreateRequest,
    InboundIntegrationPatchRequest,
    InboundIntegrationRead,
    IngestResponse,
)

router = APIRouter(prefix="/inbound-integrations", tags=["inbound-integrations"])
ingest_router = APIRouter(prefix="/ingest", tags=["inbound-integrations"])

# Ingest bodies are stored truncated — enough to debug/replay an alert.
INGEST_BODY_LIMIT = 8000
# Issue #83: hard cap on the request body the public ingest endpoint will
# buffer into memory. The stored limit is 8000 *chars*; UTF-8 chars take up
# to 4 bytes, so 64 KiB is the stored limit plus JSON-structure/parse
# headroom. Bytes past the cap are never buffered: the handler stream-reads
# under the cap (inclusive) and answers 413 once it is passed. The directly
# published backend port bypasses nginx's client_max_body_size, so this cap
# is the only bound on the direct path.
INGEST_MAX_BODY_BYTES = 1 << 16  # 64 KiB
# Recent-events listing cap for the dashboard.
EVENTS_LIST_LIMIT = 100


async def _get_org_integration(
    db: AsyncSession, org: Organization, integration_id: int
) -> InboundIntegration:
    integration = await db.get(InboundIntegration, integration_id)
    if integration is None or integration.org_id != org.id:
        raise HTTPException(status_code=404, detail="Inbound integration not found")
    return integration


def _integration_read(
    integration: InboundIntegration, *, reveal_secrets: bool
) -> InboundIntegrationRead:
    """Serialize an integration row, masking the ingest-token secret.

    Issue #76: ``ingest_token`` is the sole credential for the public
    ``POST /ingest/{ingest_token}`` endpoint — anyone holding it can
    store events and, when ``auto_create_incident`` is set, open
    incidents in the integration's org. Member-facing reads (list/get)
    mask it unless the caller is a *human* writer role
    (:func:`~app.core.redact.can_reveal_credentials`); API keys of
    either scope are masked like read-only members (#64/#69/#70).

    The ``WriterRole``-gated create passes ``reveal_secrets=True`` (the
    capture moment for the freshly minted token); patch re-echoes only
    to human writers — the token is pre-existing and was not submitted
    by the caller, so a write-scoped key's PATCH response must not
    become a harvest channel.

    The mask is applied to the response object, never to the ORM row —
    writing it back would dirty the live instance and could persist the
    mask over the real token, silently breaking the sender's ingest URL
    (the public ingest endpoint must keep working after any member
    read).
    """
    read = InboundIntegrationRead.model_validate(integration)
    if not reveal_secrets:
        read.ingest_token = REDACTED_VALUE
    return read


# --- CRUD ----------------------------------------------------------------------------
@router.get(
    "", response_model=list[InboundIntegrationRead], status_code=status.HTTP_200_OK
)
async def list_inbound_integrations(
    request: Request,
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> list[InboundIntegrationRead]:
    """Issue #76: member-facing read — the ingest-token secret is masked
    for everyone but a human writer role that configures the senders (a
    write-scoped key's synthetic admin membership is masked too)."""
    rows = (
        await db.scalars(
            select(InboundIntegration)
            .where(InboundIntegration.org_id == org.id)
            .order_by(InboundIntegration.id)
        )
    ).all()
    reveal_secrets = can_reveal_credentials(
        membership.role, is_api_key=is_api_key_principal(request)
    )
    return [_integration_read(i, reveal_secrets=reveal_secrets) for i in rows]


@router.post(
    "", response_model=InboundIntegrationRead, status_code=status.HTTP_201_CREATED
)
async def create_inbound_integration(
    body: InboundIntegrationCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> InboundIntegration:
    integration = InboundIntegration(
        org_id=org.id,
        ingest_token=secrets.token_urlsafe(32),
        **body.model_dump(),
    )
    db.add(integration)
    await db.flush()
    await record_audit(
        db,
        org.id,
        "inbound_integration.create",
        resource_type="inbound_integration",
        resource_id=integration.id,
        actor_user_id=actor_id,
        metadata={
            "name": integration.name,
            "source_type": integration.source_type,
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(integration)
    # Capture moment: the WriterRole-gated create returns the freshly
    # minted token (issue #76) — the caller's own request just generated
    # it, so nothing pre-existing is revealed.
    return _integration_read(integration, reveal_secrets=True)


@router.get("/{integration_id}", response_model=InboundIntegrationRead)
async def get_inbound_integration(
    integration_id: int,
    request: Request,
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> InboundIntegrationRead:
    """Issue #76: member-facing read — masked like the list endpoint."""
    integration = await _get_org_integration(db, org, integration_id)
    return _integration_read(
        integration,
        reveal_secrets=can_reveal_credentials(
            membership.role, is_api_key=is_api_key_principal(request)
        ),
    )


@router.patch("/{integration_id}", response_model=InboundIntegrationRead)
async def patch_inbound_integration(
    integration_id: int,
    body: InboundIntegrationPatchRequest,
    request: Request,
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> InboundIntegrationRead:
    integration = await _get_org_integration(db, org, integration_id)
    updates = body.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(integration, field, value)
    await record_audit(
        db,
        org.id,
        "inbound_integration.update",
        resource_type="inbound_integration",
        resource_id=integration.id,
        actor_user_id=actor_id,
        metadata={"changed": sorted(updates.keys())},
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(integration)
    # Issue #76: the stored token was not submitted by this caller, so a
    # write-scoped API key gets the mask here — only a human writer role
    # (which can read the full token via the list/get endpoints anyway)
    # sees it echoed back.
    return _integration_read(
        integration,
        reveal_secrets=can_reveal_credentials(
            membership.role, is_api_key=is_api_key_principal(request)
        ),
    )


@router.delete(
    "/{integration_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_inbound_integration(
    integration_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    integration = await _get_org_integration(db, org, integration_id)
    await record_audit(
        db,
        org.id,
        "inbound_integration.delete",
        resource_type="inbound_integration",
        resource_id=integration.id,
        actor_user_id=actor_id,
        metadata={"name": integration.name, "source_type": integration.source_type},
        ip_address=ip_addr,
    )
    await db.delete(integration)
    await db.commit()


@router.get(
    "/{integration_id}/events", response_model=list[InboundEventRead]
)
async def list_inbound_integration_events(
    integration_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[InboundEvent]:
    integration = await _get_org_integration(db, org, integration_id)
    rows = (
        await db.scalars(
            select(InboundEvent)
            .where(InboundEvent.integration_id == integration.id)
            .order_by(
                InboundEvent.received_at.desc(), InboundEvent.id.desc()
            )
            .limit(EVENTS_LIST_LIMIT)
        )
    ).all()
    return list(rows)


# --- Public ingest (no auth — the token is the secret) ---------------------------------
@ingest_router.post(
    "/{ingest_token}", response_model=IngestResponse, status_code=status.HTTP_200_OK
)
async def ingest_alert(
    ingest_token: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> IngestResponse:
    """Store one inbound alert and optionally open an incident for it.

    Unknown tokens get a 404 (existence is not leaked); a known token
    whose integration was deactivated gets a 403 so the sending system
    gets actionable feedback.
    """
    integration = await db.scalar(
        select(InboundIntegration).where(
            InboundIntegration.ingest_token == ingest_token
        )
    )
    if integration is None:
        raise HTTPException(status_code=404, detail="Inbound integration not found")
    if not integration.is_active:
        raise HTTPException(status_code=403, detail="Inbound integration is inactive")

    # Issue #83: bounded stream read — the body is never buffered past the
    # cap, and an oversized body gets a 413 before anything is stored.
    body = await read_bounded_request_body(request, max_bytes=INGEST_MAX_BODY_BYTES)
    raw = body.decode("utf-8", errors="replace")
    try:
        payload = json.loads(raw) if raw else None
    except ValueError:
        payload = None  # non-JSON body: still stored, just not parsed

    # Sensible fallbacks: name-based title, the integration's default
    # severity, no external id.
    if isinstance(payload, dict):
        title = payload.get("title")
        title = title.strip() if isinstance(title, str) and title.strip() else None
        severity = payload.get("severity")
        if severity not in INBOUND_SEVERITIES:
            severity = integration.default_severity
        external_id = payload.get("external_id")
        external_id = (
            external_id.strip()[:120]
            if isinstance(external_id, str) and external_id.strip()
            else None
        )
    else:
        title = None
        severity = integration.default_severity
        external_id = None
    title = (title or f"{integration.name} alert")[:255]

    event = InboundEvent(
        integration_id=integration.id,
        org_id=integration.org_id,
        external_id=external_id,
        title=title,
        severity=severity,
        payload_json=raw[:INGEST_BODY_LIMIT],
    )
    db.add(event)

    incident_id: int | None = None
    if integration.auto_create_incident:
        incident = Incident(
            org_id=integration.org_id,
            title=title,
            severity=INBOUND_TO_INCIDENT_SEVERITY[severity],
        )
        db.add(incident)
        await db.flush()  # assign incident.id before linking the event
        # V11.2: fingerprint + cluster upsert (no monitor/heartbeat here).
        await record_incident_recurrence(db, integration.org_id, incident)
        incident_id = incident.id
        event.incident_id = incident.id

    integration.events_received += 1
    await db.commit()
    await db.refresh(event)
    return IngestResponse(
        received=True, event_id=event.id, incident_id=incident_id
    )
