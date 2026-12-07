"""Alert channel CRUD (Slack incoming webhooks & email recipients).

Channels are consumed by the worker's alert dispatcher
(app/worker.py::dispatch_alerts) whenever an incident is opened or resolved.
"""
import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.models import AlertChannel, Organization
from app.schemas import (
    AlertChannelCreateRequest,
    AlertChannelPatchRequest,
    AlertChannelRead,
)

router = APIRouter(prefix="/alert-channels", tags=["alert-channels"])


def _channel_read(channel: AlertChannel) -> AlertChannelRead:
    try:
        config = json.loads(channel.config_json)
    except (TypeError, ValueError):
        config = {}
    return AlertChannelRead(
        id=channel.id,
        org_id=channel.org_id,
        type=channel.type,
        config=config,
        is_active=channel.is_active,
        created_at=channel.created_at,
    )


async def _get_org_channel(
    db: AsyncSession, org: Organization, channel_id: int
) -> AlertChannel:
    channel = await db.get(AlertChannel, channel_id)
    if channel is None or channel.org_id != org.id:
        raise HTTPException(status_code=404, detail="Alert channel not found")
    return channel


@router.get("", response_model=list[AlertChannelRead])
async def list_alert_channels(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[AlertChannelRead]:
    channels = (
        await db.scalars(
            select(AlertChannel)
            .where(AlertChannel.org_id == org.id)
            .order_by(AlertChannel.id)
        )
    ).all()
    return [_channel_read(c) for c in channels]


@router.post(
    "", response_model=AlertChannelRead, status_code=status.HTTP_201_CREATED
)
async def create_alert_channel(
    body: AlertChannelCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> AlertChannelRead:
    channel = AlertChannel(
        org_id=org.id,
        type=body.type,
        config_json=json.dumps(body.config),
    )
    db.add(channel)
    await db.flush()  # assign PK so the audit row can reference it
    # Audit the type only — config holds webhook URLs/emails (sensitive).
    await record_audit(
        db,
        org.id,
        "alert_channel.create",
        resource_type="alert_channel",
        resource_id=channel.id,
        actor_user_id=actor_id,
        metadata={"type": channel.type},
        ip_address=ip_addr,
    )
    await db.commit()
    return _channel_read(channel)


@router.patch("/{channel_id}", response_model=AlertChannelRead)
async def update_alert_channel(
    channel_id: int,
    body: AlertChannelPatchRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> AlertChannelRead:
    channel = await _get_org_channel(db, org, channel_id)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(channel, field, value)
    await db.commit()
    return _channel_read(channel)


@router.delete("/{channel_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_alert_channel(
    channel_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    channel = await _get_org_channel(db, org, channel_id)
    await record_audit(
        db,
        org.id,
        "alert_channel.delete",
        resource_type="alert_channel",
        resource_id=channel.id,
        actor_user_id=actor_id,
        metadata={"type": channel.type},
        ip_address=ip_addr,
    )
    await db.delete(channel)
    await db.commit()
