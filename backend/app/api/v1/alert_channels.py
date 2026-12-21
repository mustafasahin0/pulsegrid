"""Alert channel CRUD (Slack, email, Telegram, Discord & Teams).

Channels are consumed by the worker's alert dispatcher
(app/worker.py::dispatch_alerts) whenever an incident is opened or resolved.
"""
import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    WriterRole,
    get_current_membership,
    get_current_org,
    is_api_key_principal,
)
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.channel_secrets import (
    SECRET_KEYS_BY_TYPE,
    decrypt_stored_secrets,
    encrypt_secrets,
    merge_patch_secrets,
    split_channel_config,
)
from app.core.database import get_db
from app.core.redact import REDACTED_VALUE, can_reveal_credentials, redacted_value_keys
from app.models import (
    AlertChannel,
    Membership,
    NotificationDelivery,
    Organization,
    PushSubscription,
)
from app.schemas import (
    AlertChannelCreateRequest,
    AlertChannelPatchRequest,
    AlertChannelRead,
    AlertChannelTestResult,
    NotificationDeliveryRead,
    validate_alert_channel_config,
)
from app.worker import build_slack_payload, deliver_alert_notification

router = APIRouter(prefix="/alert-channels", tags=["alert-channels"])


# Config keys holding third-party credentials: Slack/Discord/Teams
# incoming-webhook capability URLs and the Telegram bot token. A
# read-only member must never receive them (issue #69) — only the
# writer roles (owner/admin, mirroring WriterRole above) that create
# and rotate channels see the full config; everyone else sees a mask.
_SECRET_CONFIG_KEYS = ("webhook_url", "bot_token")
# An alias, not a second copy (issue #371): the write-side guard below
# compares against ``REDACTED_VALUE`` from :mod:`app.core.redact`, so the
# mask a read emits and the mask a write refuses must be the same value by
# construction. This used to be a verbatim ``"********"`` literal that
# agreed with the shared sentinel only by coincidence — change one and the
# other silently stops matching, in both directions.
_REDACTED_SECRET = REDACTED_VALUE
_WRITER_ROLES = ("owner", "admin")


def _channel_read(
    channel: AlertChannel, *, reveal_secrets: bool = False
) -> AlertChannelRead:
    try:
        parsed = json.loads(channel.config_json)
    except (TypeError, ValueError):
        parsed = {}
    config = parsed if isinstance(parsed, dict) else {}
    if not reveal_secrets:
        # Copy before masking so nothing downstream sees a mutated dict.
        config = {
            key: (_REDACTED_SECRET if key in _SECRET_CONFIG_KEYS else value)
            for key, value in config.items()
        }
    return AlertChannelRead(
        id=channel.id,
        org_id=channel.org_id,
        type=channel.type,
        config=config,
        active_hours=channel.active_hours,
        is_active=channel.is_active,
        created_at=channel.created_at,
    )


def _reject_masked_config(
    config: dict[str, Any] | None, channel_type: str | None = None
) -> None:
    """Refuse a channel config whose credential is the read-side mask.

    Issue #371. ``_channel_read`` replaces every ``_SECRET_CONFIG_KEYS``
    value with the sentinel for anyone but a human writer role (#69), so a
    read-modify-write round trip — GET the channel, PATCH the config back,
    which is what the dashboard's channel form and any token-rotation
    script does — stored ``********`` in place of the real credential and
    answered **200**. The damage is invisible afterwards by construction:
    the next read masks the literal mask again, so alerts silently stop
    being delivered and nothing in the API reports why.

    The scan is narrowed to the very tuple the read masks by, so the guard
    cannot reject — or miss — a key the mask does not. Only ``bot_token``
    actually reaches this for telegram: a slack/discord/teams
    ``webhook_url`` of ``********`` is already refused by
    ``validate_http_url``'s parse (#62), but that is an accident of URL
    validation rather than a credential rule — it would evaporate with the
    next change to that validator, and it never applied to a token at all.

    Whole-request rejection, not ``config_as_code``'s drop-and-preserve
    (#228): an import is a bulk channel with a per-item report
    (``ConfigImportItem.detail``) and a stored row to preserve against,
    whereas a PATCH's response *is* the resource row, so "silently keep
    the old token" is the very failure shape #371 reports. #234 settled on
    422 for ``remediation.url`` and #124 for ``webhooks.url``; this
    completes the pattern for the two config-bearing credential fields. No
    legitimate client breaks — a human writer reads real values back, so
    only the principal that would destroy a credential can reach the error.
    """
    # Native-channel secrets (routing_key / api_key) never live in
    # config_json, but a masked value round-tripped into them must be
    # refused exactly like the legacy credential keys.
    keys = _SECRET_CONFIG_KEYS + SECRET_KEYS_BY_TYPE.get(channel_type or "", ())
    masked = redacted_value_keys(config, only=keys)
    if masked:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                ", ".join(f"config.{key}" for key in masked)
                + " cannot be set to a redacted value"
            ),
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
    request: Request,
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> list[AlertChannelRead]:
    channels = (
        await db.scalars(
            select(AlertChannel)
            .where(AlertChannel.org_id == org.id)
            .order_by(AlertChannel.id)
        )
    ).all()
    # Member-facing read: full credentials only for owner/admin humans;
    # read-only members — and API keys of either scope (#64; a
    # write-scoped key's synthetic membership is admin-equivalent for
    # WriterRole, but must not harvest stored channel secrets) — get
    # masked webhook_url/bot_token values.
    reveal_secrets = (
        membership.role in _WRITER_ROLES
        and getattr(request.state, "api_key", None) is None
    )
    return [_channel_read(c, reveal_secrets=reveal_secrets) for c in channels]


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
    # Issue #371: a fresh channel is a legitimate carrier for the mask too
    # (a client that round-trips a masked GET, or copies a channel it can
    # only read) — refuse before the row exists, so there is nothing to
    # preserve and no silently dead notifier.
    _reject_masked_config(body.config, body.type)
    # PagerDuty/Opsgenie credentials are Fernet-encrypted into
    # secrets_json; config_json keeps only the non-secret fields.
    public_config, secret_config = split_channel_config(body.type, body.config)
    channel = AlertChannel(
        org_id=org.id,
        type=body.type,
        config_json=json.dumps(public_config),
        secrets_json=encrypt_secrets(secret_config),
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
    # WriterRole-gated: the caller may rotate these credentials, so the
    # create response echoes the stored config back to them — for
    # pagerduty/opsgenie that is the public part only; their secrets
    # are never returned, not even on creation.
    return _channel_read(channel, reveal_secrets=True)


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
    deliveries are 404. Issue #168: a row superseded by a higher
    attempt in its group is a 409 too — only the group's *latest*
    attempt may be replayed, mirroring the worker sweep's superseded
    guard (:func:`app.worker.retry_due_notifications`), so an
    already-delivered notification is never re-sent through an old
    ``failed`` row. When the channel no longer exists, is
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
        # Issue #168: superseded-attempt guard — the named row must be
        # the group's latest attempt (the sweep skips exactly these).
        if max_attempt is not None and max_attempt > int(delivery.attempt or 1):
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Delivery attempt {int(delivery.attempt or 1)} is "
                    f"superseded by attempt {max_attempt} in its group — "
                    "only the latest attempt may be replayed"
                ),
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


@router.post("/{channel_id}/test", response_model=AlertChannelTestResult)
async def test_alert_channel(
    channel_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> AlertChannelTestResult:
    """Fire one real test trigger at a channel (PagerDuty / Opsgenie / SMS / Web Push).

    Single attempt, no retry scheduling and no active-hours gating —
    the synchronous result is the truth of the attempt (webhook-test
    precedent). ``incident_id=None`` forces a unique dedup key per call,
    so every test fires a fresh real incident in the vendor system.
    Native channels only: other types get a 422, matching the
    dashboard, which only surfaces the Test button for them. An SMS
    test fires one real SMS to *every* configured recipient (the
    payload carries no recipient index, so the sender fans out); a
    Web Push test fires one real push to *every* subscription in the
    organization. ``is_active`` is deliberately not gated here —
    testing a paused channel is exactly when a writer wants the truth
    of an attempt.
    """
    channel = await _get_org_channel(db, org, channel_id)
    if channel.type not in ("pagerduty", "opsgenie", "sms", "webpush"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "Test alerts are available for PagerDuty, Opsgenie, SMS "
                "and Web Push channels only"
            ),
        )
    payload = {
        "incident": {
            "title": "PulseGrid test alert",
            "severity": "critical",
            "monitor": {},
        }
    }
    delivery = await deliver_alert_notification(
        db,
        channel,
        "alert_channel.test",
        build_slack_payload("incident.opened", payload),
        incident_id=None,
        schedule_retry=False,
        respect_active_hours=False,
    )
    await record_audit(
        db,
        org.id,
        "alert_channel.test",
        resource_type="alert_channel",
        resource_id=channel.id,
        actor_user_id=actor_id,
        metadata={"type": channel.type},
        ip_address=ip_addr,
    )
    await db.commit()
    if delivery is None:
        if channel.type == "webpush":
            count = (
                await db.execute(
                    select(func.count())
                    .select_from(PushSubscription)
                    .where(PushSubscription.org_id == org.id)
                )
            ).scalar_one()
            if count == 0:
                return AlertChannelTestResult(
                    delivered=False,
                    status_code=None,
                    error="no push subscriptions",
                )
        return AlertChannelTestResult(
            delivered=False, status_code=None, error="channel configuration invalid"
        )
    return AlertChannelTestResult(
        delivered=delivery.status == "delivered",
        status_code=delivery.response_status,
        error=None if delivery.status == "delivered" else delivery.error_message,
    )


@router.patch("/{channel_id}", response_model=AlertChannelRead)
async def update_alert_channel(
    channel_id: int,
    body: AlertChannelPatchRequest,
    request: Request,
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> AlertChannelRead:
    channel = await _get_org_channel(db, org, channel_id)
    updates = body.model_dump(exclude_unset=True)
    # Issue #216: capture the changed field NAMES now, before the config
    # pop below removes it from ``updates`` — the audit row records that
    # the config was replaced, never its contents (#69).
    changed = sorted(updates)
    # V15.2: config replacement (token/webhook rotation) is validated
    # against the channel's immutable type — a config missing keys the
    # type requires is a 422, never stored half-valid. The stored
    # config is what ledger retries/replays re-read at send time.
    if "config" in updates:
        config = updates.pop("config")
        # Issue #371: before the type validator, not after — ``config``
        # here is the whole replacement map, and a masked credential must
        # be named as such rather than surfacing as whatever generic
        # "requires config.<key>" complaint the type validator happens to
        # produce for a value that is present but unusable.
        _reject_masked_config(config, channel.type)
        # Native channels preserve a stored secret when the PATCH omits
        # it (public fields still replace wholesale), so validate the
        # merged view — incoming plus any preserved secret — rather
        # than the incoming map alone.
        validation_config = config
        if SECRET_KEYS_BY_TYPE.get(channel.type) and isinstance(config, dict):
            preserved = decrypt_stored_secrets(channel.type, channel.secrets_json)
            if preserved:
                validation_config = {
                    **{k: v for k, v in preserved.items() if k not in config},
                    **config,
                }
        try:
            validated = validate_alert_channel_config(channel.type, validation_config)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if channel.type == "sms" and isinstance(validated, dict):
            # Normalized form (deduplicated recipients); preserved secrets
            # ride through merge_patch_secrets below unchanged.
            config = validated
        if SECRET_KEYS_BY_TYPE.get(channel.type) and isinstance(config, dict):
            public_config, secrets_json = merge_patch_secrets(
                channel.type, channel.secrets_json, config
            )
            channel.config_json = json.dumps(public_config)
            channel.secrets_json = secrets_json
        else:
            channel.config_json = json.dumps(config)
    # Remaining fields apply directly: is_active is a plain column and
    # active_hours goes through the model's property setter (V15.3 —
    # already validated/normalized by the patch schema; an explicit
    # null clears the schedule to always-active).
    for field, value in updates.items():
        setattr(channel, field, value)
    await record_audit(
        db,
        org.id,
        "alert_channel.update",
        resource_type="alert_channel",
        resource_id=channel.id,
        actor_user_id=actor_id,
        # Identifying fields only: the type, never the config (it holds
        # webhook URLs/bot tokens — #69's masking convention).
        metadata={"type": channel.type, "changed": changed},
        ip_address=ip_addr,
    )
    await db.commit()
    # Issue #254: a PATCH need not carry a config at all (e.g. toggling
    # ``is_active``), so the config echoed back here is pre-existing rather
    # than submitted by this caller — a write-scoped key's PATCH response
    # must not become a harvest channel, so only a human writer role sees
    # it (#76's PATCH rule, mirrored from webhooks.update #124).
    return _channel_read(
        channel,
        reveal_secrets=can_reveal_credentials(
            membership.role, is_api_key=is_api_key_principal(request)
        ),
    )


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
