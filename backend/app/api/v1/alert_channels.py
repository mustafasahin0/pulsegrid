"""Alert channel CRUD (Slack, email, Telegram, Discord & Teams).

Channels are consumed by the worker's alert dispatcher
(app/worker.py::dispatch_alerts) whenever an incident is opened or resolved.
"""
import json

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.models import AlertChannel, NotificationDelivery, Organization
from app.schemas import (
    AlertChannelCreateRequest,
    AlertChannelPatchRequest,
    AlertChannelRead,
    NotificationDeliveryRead,
    validate_alert_channel_config,
)
from app.worker import deliver_alert_notification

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
        active_hours=channel.active_hours,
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
    # V15.3: validated/normalized by the create schema; None = always.
    channel.active_hours = body.active_hours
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


@router.get(
    "/{channel_id}/deliveries", response_model=list[NotificationDeliveryRead]
)
async def list_channel_deliveries(
    channel_id: int,
    limit: int = Query(default=50, ge=1, le=200),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[NotificationDelivery]:
    """V14.2 notification ledger for one channel, newest first (any member)."""
    channel = await _get_org_channel(db, org, channel_id)
    rows = (
        await db.scalars(
            select(NotificationDelivery)
            .where(NotificationDelivery.channel_id == channel.id)
            .order_by(NotificationDelivery.id.desc())
            .limit(limit)
        )
    ).all()
    return list(rows)


@router.post(
    "/deliveries/{delivery_id}/retry", response_model=NotificationDeliveryRead
)
async def retry_notification_delivery(
    delivery_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> NotificationDelivery:
    """Manually replay a terminal (``failed``/``dead``) notification (V14.2).

    Re-sends the stored sanitized payload as a fresh attempt
    (``attempt = max attempt in group + 1``, same ``group_id``; webhook
    URLs / the Telegram token are re-read from the channel's current
    config). Only
    terminal rows may be replayed — 409 for ``retry_scheduled`` (the
    sweep will fire it) and for already-``delivered`` rows; foreign
    deliveries are 404. When the channel no longer exists, is
    inactive, or its config became invalid, the replay dead-letters
    immediately (a fresh ``dead`` attempt row, no send), mirroring
    the worker sweep.
    """
    delivery = await db.get(NotificationDelivery, delivery_id)
    if delivery is None or delivery.org_id != org.id:
        raise HTTPException(status_code=404, detail="Delivery not found")
    if delivery.status not in ("failed", "dead"):
        raise HTTPException(
            status_code=409,
            detail=(
                f"Delivery in status {delivery.status!r} cannot be replayed"
            ),
        )
    if delivery.group_id is not None:
        max_attempt = await db.scalar(
            select(func.max(NotificationDelivery.attempt)).where(
                NotificationDelivery.org_id == org.id,
                NotificationDelivery.group_id == delivery.group_id,
            )
        )
    else:
        max_attempt = None
    next_attempt = max(int(max_attempt or delivery.attempt or 1), 1) + 1
    group_id = delivery.group_id

    async def _dead(error_message: str, channel_id: int | None) -> NotificationDelivery:
        row = NotificationDelivery(
            org_id=delivery.org_id,
            channel_id=channel_id,
            incident_id=delivery.incident_id,
            channel_type=delivery.channel_type,
            event_type=delivery.event_type,
            status="dead",
            attempt=next_attempt,
            group_id=group_id,
            error_message=error_message,
            payload_json=delivery.payload_json,
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)
        return row

    if delivery.channel_id is None:
        return await _dead("channel deleted", None)
    channel = await db.get(AlertChannel, delivery.channel_id)
    if channel is None or channel.org_id != org.id:
        return await _dead("channel deleted", None)
    if not channel.is_active:
        return await _dead("channel inactive", channel.id)
    try:
        stored = json.loads(delivery.payload_json)
    except (TypeError, ValueError):
        stored = {}
    # V15.3: a manual replay is an operator explicitly completing an
    # already-ledgered notification — not a new dispatch — so active
    # hours do not gate it (mirrors silence semantics for retries).
    result = await deliver_alert_notification(
        db,
        channel,
        delivery.event_type,
        stored if isinstance(stored, dict) else {},
        incident_id=delivery.incident_id,
        attempt=next_attempt,
        group_id=group_id,
        respect_active_hours=False,
    )
    if result is None:
        return await _dead("channel configuration invalid", channel.id)
    return result


@router.patch("/{channel_id}", response_model=AlertChannelRead)
async def update_alert_channel(
    channel_id: int,
    body: AlertChannelPatchRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> AlertChannelRead:
    channel = await _get_org_channel(db, org, channel_id)
    updates = body.model_dump(exclude_unset=True)
    # V15.2: config replacement (token/webhook rotation) is validated
    # against the channel's immutable type — a config missing keys the
    # type requires is a 422, never stored half-valid. The stored
    # config is what ledger retries/replays re-read at send time.
    if "config" in updates:
        config = updates.pop("config")
        try:
            validate_alert_channel_config(channel.type, config)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        channel.config_json = json.dumps(config)
    # Remaining fields apply directly: is_active is a plain column and
    # active_hours goes through the model's property setter (V15.3 —
    # already validated/normalized by the patch schema; an explicit
    # null clears the schedule to always-active).
    for field, value in updates.items():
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
