"""Webhook endpoint CRUD, signed test delivery & delivery log (V5.3).

Outbound requests are signed with ``X-PulseGrid-Signature:
sha256=<hmac_hex>`` (HMAC-SHA256 over the JSON payload bytes using the
endpoint secret) and carry ``X-PulseGrid-Event: <event_type>``. Every
delivery attempt — automatic or manual test fire — is logged as a
``WebhookDelivery`` row visible via ``GET /{id}/deliveries``.

Issue #124: the endpoint ``url`` is itself a capability secret — a
Slack/Discord/Teams incoming-webhook URL authorises posting to that
channel by possession alone, and any receiver URL may carry a token in
its path or query. ``GET /webhooks`` is open to every org member while
create/patch/delete and the signing-secret reveal are ``WriterRole``-gated,
so the member-facing read masks the URL with the shared ``REDACTED_VALUE``
for everyone but a *human* writer role
(:func:`~app.core.redact.can_reveal_credentials`). The mask is
response-only and never written back to the ORM row, so signed delivery
keeps working with the real URL after any member read (#97's trap).
"""
import hashlib
import hmac
import secrets
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    WriterRole,
    get_current_membership,
    get_current_org,
    is_api_key_principal,
    require_human_principal,
)
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.core.redact import REDACTED_VALUE, can_reveal_credentials
from app.models import Membership, Organization, WebhookDelivery, WebhookEndpoint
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


def _webhook_read(hook: WebhookEndpoint, *, reveal_secrets: bool) -> WebhookRead:
    """Serialize a webhook endpoint, masking the URL when not revealed.

    Issue #124: ``url`` is a capability secret (possession of a Slack-style
    incoming-webhook URL authorises posting to the channel; a receiver URL
    may embed a token), and the member-facing list read is open to every org
    member while create/patch/delete are ``WriterRole``-gated. Full values go
    only to a *human* writer role
    (:func:`~app.core.redact.can_reveal_credentials`) — the tier that creates
    and rotates endpoints; read-only members and API keys of either scope
    (a synthetic admin membership included) receive the shared mask,
    mirroring the signing-secret hint (#64), alert-channel config (#69),
    heartbeat tokens (#76) and subscriber endpoints (#97).

    The mask is applied to the response object, never to the ORM row —
    writing it back would dirty the live instance and could persist the mask
    over the real URL, silently breaking every signed delivery (the worker
    must keep POSTing to the real endpoint after any member read).
    """
    read = WebhookRead(
        id=hook.id,
        org_id=hook.org_id,
        url=hook.url,
        name=hook.name,
        secret_hint=f"{hook.secret[:8]}…",
        events=hook.events,
        is_active=hook.is_active,
        max_attempts=hook.max_attempts if hook.max_attempts is not None else 5,
        created_at=hook.created_at,
    )
    if not reveal_secrets:
        read.url = REDACTED_VALUE
    return read


def _reject_masked_url(value: str | None) -> None:
    """Refuse a masked value submitted back as the endpoint URL.

    Issue #124: masking ``url`` on the member-facing read creates a
    round-trip that did not exist before — a read-modify-write client (the
    natural way to toggle ``is_active``: read the row, send the whole object
    back) can overwrite the real capability URL with ``********``, silently
    breaking every signed delivery without surfacing an error. A write-scoped
    API key is the principal that can both read the mask and pass the
    ``WriterRole`` gate. The save-time SSRF validation only rejects it while
    ``ssrf_allow_private_targets`` is off —
    :func:`~app.core.ssrf.validate_http_url` early-returns otherwise, and
    the repo's own test conftest turns that opt-in on suite-wide — so the
    guard has to be config-independent. ``REDACTED_VALUE`` is exactly 8
    characters, so it also clears ``WebhookCreateRequest.url``'s
    ``min_length=8`` and would otherwise reach the worker as a real
    destination. 422 matches how every other rejected save-time URL is
    reported (``SSRFBlocked`` is a ``ValueError`` raised from the schema
    validator, which FastAPI renders as 422).
    """
    if value == REDACTED_VALUE:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="url cannot be set to a redacted value",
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
    request: Request,
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> list[WebhookRead]:
    """Issue #124: member-facing read — the endpoint URL is masked for
    everyone but a human writer role that configures the receiver (a
    write-scoped key's synthetic admin membership is masked too)."""
    hooks = (
        await db.scalars(
            select(WebhookEndpoint)
            .where(WebhookEndpoint.org_id == org.id)
            .order_by(WebhookEndpoint.id)
        )
    ).all()
    reveal_secrets = can_reveal_credentials(
        membership.role, is_api_key=is_api_key_principal(request)
    )
    return [_webhook_read(h, reveal_secrets=reveal_secrets) for h in hooks]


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
    # Issue #124: never store the mask as a destination (see the helper).
    _reject_masked_url(body.url)
    hook = WebhookEndpoint(
        org_id=org.id,
        url=body.url,
        name=body.name,
        secret=body.secret or f"whsec_{secrets.token_urlsafe(24)}",
        is_active=body.is_active,
        max_attempts=body.max_attempts,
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
        # Issue #261: ``url`` is deliberately NOT recorded — it is a
        # capability secret (possession alone authorises posting to the
        # endpoint, #114/#124), and the audit row is a second read path
        # around the #124 mask: ``GET /audit-logs`` returns stored metadata
        # verbatim behind ``require_role("owner", "admin")`` — literally the
        # ``WriterRole`` check — so a write-scoped key's synthetic admin
        # membership both triggers this write and reads the value back.
        # Excluded write-side, as ``routing_rules._audit_metadata`` drops
        # ``target_config`` and #272 drops the subscriber ``endpoint``.
        # ``events`` is a category list, not a value; attribution stays on
        # ``resource_id`` + ``actor_user_id``.
        metadata={"events": body.events},
        ip_address=ip_addr,
    )
    await db.commit()
    # Capture moment (issue #124): the WriterRole-gated create echoes back
    # the URL the caller's own request just submitted, so nothing
    # pre-existing is revealed — mirroring the heartbeat-token create (#76)
    # and the alert-channel create (#69).
    return _webhook_read(hook, reveal_secrets=True)


@router.patch("/{webhook_id}", response_model=WebhookRead)
async def update_webhook(
    webhook_id: int,
    body: WebhookPatchRequest,
    request: Request,
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> WebhookRead:
    hook = await _get_org_webhook(db, org, webhook_id)
    updates = body.model_dump(exclude_unset=True)
    if updates.get("max_attempts") is None:
        # max_attempts is NOT NULL; an explicit null means "leave unchanged".
        updates.pop("max_attempts", None)
    # Issue #216: capture the changed field NAMES after the no-op null
    # ``max_attempts`` pop above (an explicit null leaves the stored value
    # unchanged, so it is not a change) but before the ``events`` pop — a
    # replaced-wholesale field still counts as changed. The audit row
    # records the FACT of each change, not its value (the URL is itself a
    # capability secret, #124).
    changed = sorted(updates)
    # Issue #124: refuse a round-tripped mask before it can overwrite the
    # real endpoint (see the helper) — this runs regardless of the SSRF
    # opt-in, so a read-modify-write PATCH can never destroy the URL.
    _reject_masked_url(updates.get("url"))
    if "events" in updates:
        # Replaced wholesale via the model property (None => all events).
        hook.events = updates.pop("events")
    for field, value in updates.items():
        setattr(hook, field, value)
    await record_audit(
        db,
        org.id,
        "webhook.update",
        resource_type="webhook",
        resource_id=hook.id,
        actor_user_id=actor_id,
        # Name + changed field names only. The URL is a capability
        # secret (#124) and the signing secret is never audited (#182).
        metadata={"name": hook.name, "changed": changed},
        ip_address=ip_addr,
    )
    await db.commit()
    # Issue #124: a PATCH need not carry a url at all (e.g. toggling
    # ``is_active``), so the URL echoed back here is pre-existing rather than
    # submitted by this caller — a write-scoped key's PATCH response must not
    # become a harvest channel, so only a human writer role sees it (#76's
    # PATCH rule). A caller that round-trips the mask it read back into
    # ``url`` is refused up front by ``_reject_masked_url`` rather than left
    # to the save-time SSRF validation, which only fires while
    # ``ssrf_allow_private_targets`` is off.
    return _webhook_read(
        hook,
        reveal_secrets=can_reveal_credentials(
            membership.role, is_api_key=is_api_key_principal(request)
        ),
    )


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
        # Issue #261: ``url`` is a capability secret and the audit row is a
        # second read path around the #124 mask (see the create site above
        # for the full chain) — excluded write-side. ``name`` is
        # non-sensitive context (the ``AuditLog`` contract: "names, changed
        # fields"), matching this module's own convention for webhook rows
        # that carry no URL (``webhook.secret.reveal``); attribution stays
        # on ``resource_id`` + ``actor_user_id``.
        metadata={"name": hook.name},
        ip_address=ip_addr,
    )
    await db.delete(hook)
    await db.commit()


@router.get("/{webhook_id}/secret", response_model=WebhookSecret)
async def reveal_secret(
    webhook_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    _human: None = Depends(require_human_principal),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> WebhookSecret:
    """Full signing secret, fetched on demand (the list/create responses
    only ever carry ``secret_hint``).

    Issue #182: possession of the secret lets a caller forge validly signed
    deliveries to the endpoint, so every reveal appends an audit row (actor
    + webhook id + client ip) like the other credential lifecycle events.
    The secret value itself is never written to the audit log.
    """
    hook = await _get_org_webhook(db, org, webhook_id)
    await record_audit(
        db,
        org.id,
        "webhook.secret.reveal",
        resource_type="webhook",
        resource_id=hook.id,
        actor_user_id=actor_id,
        metadata={"name": hook.name},
        ip_address=ip_addr,
    )
    await db.commit()
    return WebhookSecret(secret=hook.secret)


@router.get(
    "/{webhook_id}/deliveries", response_model=list[WebhookDeliveryRead]
)
async def list_deliveries(
    webhook_id: int,
    limit: int = Query(default=50, ge=1, le=200),
    delivery_status: str | None = Query(
        default=None,
        alias="status",
        description="Filter by status (delivered|retry_scheduled|failed|dead)",
    ),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[WebhookDelivery]:
    hook = await _get_org_webhook(db, org, webhook_id)
    stmt = select(WebhookDelivery).where(
        WebhookDelivery.endpoint_id == hook.id
    )
    if delivery_status is not None:
        stmt = stmt.where(WebhookDelivery.status == delivery_status)
    rows = (
        await db.scalars(
            stmt.order_by(WebhookDelivery.id.desc()).limit(limit)
        )
    ).all()
    return list(rows)


@router.post(
    "/{webhook_id}/deliveries/{delivery_id}/replay",
    response_model=WebhookDeliveryRead,
)
@router.post(
    "/{webhook_id}/deliveries/{delivery_id}/retry",
    response_model=WebhookDeliveryRead,
    include_in_schema=False,
)
async def retry_delivery(
    webhook_id: int,
    delivery_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> WebhookDelivery:
    """Manually replay a terminal (``failed``/``dead``) delivery (V14.1).

    Re-POSTs the stored payload verbatim as a fresh attempt
    (``attempt = max attempt in group + 1``, same ``group_id``) with the
    normal retry scheduling. Non-terminal rows (including
    ``retry_scheduled`` and already-``delivered`` rows) are a 409 — a
    scheduled retry will fire on its own, and a delivered payload needs
    no replay. Issue #168: a row superseded by a higher attempt in its
    group is a 409 too — only the group's *latest* attempt may be
    replayed, mirroring the worker sweep's superseded guard
    (:func:`app.worker.retry_due_webhook_deliveries`), so an
    already-delivered logical delivery is never re-sent through an old
    ``failed`` row (the source row keeps its failed status forever, so
    the status check alone never rejects it).
    """
    hook = await _get_org_webhook(db, org, webhook_id)
    delivery = await db.get(WebhookDelivery, delivery_id)
    if delivery is None or delivery.endpoint_id != hook.id:
        raise HTTPException(status_code=404, detail="Delivery not found")
    effective_status = delivery.status
    if effective_status is None:
        effective_status = "delivered" if delivery.success else "failed"
    if effective_status not in ("failed", "dead"):
        raise HTTPException(
            status_code=409,
            detail=f"Delivery in status {effective_status!r} cannot be replayed",
        )
    if delivery.group_id is not None:
        max_attempt = await db.scalar(
            select(func.max(WebhookDelivery.attempt)).where(
                WebhookDelivery.endpoint_id == hook.id,
                WebhookDelivery.group_id == delivery.group_id,
            )
        )
        # Issue #168: superseded-attempt guard — the named row must be
        # the group's latest attempt. ``max_attempt > current`` is
        # exactly the sweep's ``EXISTS(later.attempt > attempt)``.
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
    return await deliver_webhook(
        db,
        hook,
        delivery.event_type,
        delivery.payload_json,
        attempt=next_attempt,
        group_id=delivery.group_id,
    )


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
    # V14.1: single attempt, no retry scheduling — the synchronous test
    # result must stay truthful (terminal status only).
    delivery = await deliver_webhook(
        db, hook, "webhook.test", payload, schedule_retry=False
    )
    return WebhookTestResult(
        delivered=delivery.success,
        status_code=delivery.response_status,
        error=delivery.error_message,
    )
