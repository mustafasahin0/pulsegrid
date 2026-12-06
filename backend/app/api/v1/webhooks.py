"""Webhook endpoint CRUD + signed test delivery."""
import hashlib
import hmac
import json
import secrets
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.core.database import get_db
from app.models import Organization, WebhookEndpoint
from app.schemas import (
    WebhookCreateRequest,
    WebhookPatchRequest,
    WebhookRead,
    WebhookTestResult,
)

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


def _webhook_read(hook: WebhookEndpoint) -> WebhookRead:
    return WebhookRead(
        id=hook.id,
        org_id=hook.org_id,
        url=hook.url,
        secret_hint=f"{hook.secret[:8]}…",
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
    db: AsyncSession = Depends(get_db),
) -> WebhookRead:
    hook = WebhookEndpoint(
        org_id=org.id,
        url=body.url,
        secret=body.secret or f"whsec_{secrets.token_urlsafe(24)}",
        is_active=body.is_active,
    )
    db.add(hook)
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
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(hook, field, value)
    await db.commit()
    return _webhook_read(hook)


@router.delete("/{webhook_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_webhook(
    webhook_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> None:
    hook = await _get_org_webhook(db, org, webhook_id)
    await db.delete(hook)
    await db.commit()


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
        "sent_at": datetime.now(timezone.utc).isoformat(),
        "message": "PulseGrid test delivery",
    }
    body = json.dumps(payload, separators=(",", ":"), default=str)
    signature = sign_payload(hook.secret, body)
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                hook.url,
                content=body,
                headers={
                    "Content-Type": "application/json",
                    "X-PulseGrid-Event": "webhook.test",
                    "X-PulseGrid-Signature": f"sha256={signature}",
                },
            )
        return WebhookTestResult(
            delivered=200 <= resp.status_code < 300,
            status_code=resp.status_code,
        )
    except httpx.HTTPError as exc:
        return WebhookTestResult(delivered=False, error=f"{type(exc).__name__}: {exc}")