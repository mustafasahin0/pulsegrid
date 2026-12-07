"""Webhook endpoint CRUD, signed test delivery & delivery log (V5.3).

Outbound requests are signed with ``X-PulseGrid-Signature:
sha256=<hmac_hex>`` (HMAC-SHA256 over the JSON payload bytes using the
endpoint secret) and carry ``X-PulseGrid-Event: <event_type>``. Every
delivery attempt — automatic or manual test fire — is logged as a
``WebhookDelivery`` row visible via ``GET /{id}/deliveries``.
"""
import hashlib
import hmac
import secrets
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.models import Organization, WebhookDelivery, WebhookEndpoint
from app.schemas import (
    WebhookCreateRequest,
    WebhookDeliveryRead,
    WebhookPatchRequest,
    WebhookRead,
    WebhookSecret,
    WebhookTestResult,
)
from app.worker import deliver_webhook

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


def _webhook_read(hook: WebhookEndpoint) -> WebhookRead:
    return WebhookRead(
        id=hook.id,
        org_id=hook.org_id,
        url=hook.url,
        name=hook.name,
        secret_hint=f"{hook.secret[:8]}…",
        events=hook.events,
        is_active=hook.is_active,
        created_at=hook.created_at,
    )


async def _get_org_webhook(
    db: AsyncSession, org: Organization, webhook_id: int
) -> WebhookEndpoint:
    hook = await db.get(WebhookEndpoint, webhook_id)
    if hook is None or hook.org_id != org.id:
        raise HTTPException(status_code=404, detail="Webhook not found")
    return hook


def sign_payload(secret: str, body: str) -> str:
    return hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()


@router.get("", response_model=list[WebhookRead])
async def list_webhooks(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[WebhookRead]:
    hooks = (
        await db.scalars(
            select(WebhookEndpoint)
            .where(WebhookEndpoint.org_id == org.id)
            .order_by(WebhookEndpoint.id)
        )
    ).all()
    return [_webhook_read(h) for h in hooks]


@router.post(
    "", response_model=WebhookRead, status_code=status.HTTP_201_CREATED
)
async def create_webhook(
    body: WebhookCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> WebhookRead:
    hook = WebhookEndpoint(
        org_id=org.id,
        url=body.url,
        name=body.name,
        secret=body.secret or f"whsec_{secrets.token_urlsafe(24)}",
        is_active=body.is_active,
    )
    hook.events = body.events  # None => events_json NULL => all events
    db.add(hook)
    await db.flush()  # assign PK so the audit row can reference it
    await record_audit(
        db,
        org.id,
        "webhook.create",
        resource_type="webhook",
        resource_id=hook.id,
        actor_user_id=actor_id,
        metadata={"url": hook.url, "events": body.events},
        ip_address=ip_addr,
    )
    await db.commit()
    return _webhook_read(hook)


@router.patch("/{webhook_id}", response_model=WebhookRead)
async def update_webhook(
    webhook_id: int,
    body: WebhookPatchRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> WebhookRead:
    hook = await _get_org_webhook(db, org, webhook_id)
    updates = body.model_dump(exclude_unset=True)
    if "events" in updates:
        # Replaced wholesale via the model property (None => all events).
        hook.events = updates.pop("events")
    for field, value in updates.items():
        setattr(hook, field, value)
    await db.commit()
    return _webhook_read(hook)


@router.delete("/{webhook_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_webhook(
    webhook_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    hook = await _get_org_webhook(db, org, webhook_id)
    await record_audit(
        db,
        org.id,
        "webhook.delete",
        resource_type="webhook",
        resource_id=hook.id,
        actor_user_id=actor_id,
        metadata={"url": hook.url},
        ip_address=ip_addr,
    )
    await db.delete(hook)
    await db.commit()


@router.get("/{webhook_id}/secret", response_model=WebhookSecret)
async def reveal_secret(
    webhook_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> WebhookSecret:
    """Full signing secret, fetched on demand (the list/create responses
    only ever carry ``secret_hint``)."""
    hook = await _get_org_webhook(db, org, webhook_id)
    return WebhookSecret(secret=hook.secret)


@router.get(
    "/{webhook_id}/deliveries", response_model=list[WebhookDeliveryRead]
)
async def list_deliveries(
    webhook_id: int,
    limit: int = Query(default=50, ge=1, le=200),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[WebhookDelivery]:
    hook = await _get_org_webhook(db, org, webhook_id)
    rows = (
        await db.scalars(
            select(WebhookDelivery)
            .where(WebhookDelivery.endpoint_id == hook.id)
            .order_by(WebhookDelivery.id.desc())
            .limit(limit)
        )
    ).all()
    return list(rows)


@router.post("/{webhook_id}/test", response_model=WebhookTestResult)
async def test_webhook(
    webhook_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> WebhookTestResult:
    hook = await _get_org_webhook(db, org, webhook_id)
    payload = {
        "event": "webhook.test",
        "org": org.slug,
        "sent_at": datetime.now(UTC).isoformat(),
        "message": "PulseGrid test delivery",
    }
    # An explicit test fire always delivers — even to endpoints whose
    # subscription list excludes webhook.test — and is always logged.
    delivery = await deliver_webhook(db, hook, "webhook.test", payload)
    return WebhookTestResult(
        delivered=delivery.success,
        status_code=delivery.response_status,
        error=delivery.error_message,
    )
