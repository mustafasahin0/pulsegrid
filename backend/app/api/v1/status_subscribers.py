"""Status page subscribers & incident broadcasts (V6.3).

Public side (no auth, rate-limited in RateLimitMiddleware):
- POST /public/status/{slug}/subscribe — subscribe by email or webhook URL
- POST /public/status/{slug}/unsubscribe/{token} — deactivate via token

Issue #98 (double opt-in for email): an email-channel subscribe creates or
re-subscribes a PENDING row (``is_active = False``) and emails a
confirmation link — the legacy router's
``GET /status/{slug}/subscribe/confirm?token=...`` is the only activation
path, and unsubscribe consumes any pending confirm token so a stale link
can never undo an opt-out. Webhook subscriptions are unaffected and stay
immediately active.

Auth side (dashboard):
- GET    /status-subscribers           — list the org's subscribers
- DELETE /status-subscribers/{id}      — remove a subscriber (and its log)
- GET    /status-subscribers/notifications — broadcast delivery log

``endpoint`` / ``subscriber_endpoint`` are third-party contact data — a
subscriber's personal email address, or a webhook URL that may embed a
capability token — and the member-facing reads (list/notifications) are
open to every org member while delete is ``WriterRole``-gated. Following
the repo's credential rules (#64 webhook secrets, #69 alert channels,
#70 custom headers, #76 capability tokens, #92 dashboard share tokens),
those reads mask the endpoint with the shared ``REDACTED_VALUE`` for
everyone but a *human* writer role
(:func:`~app.core.redact.can_reveal_credentials`): read-only members and
API keys of either scope (a synthetic admin membership included) still
see the full row shape — channel, active flag, timestamps, delivery-log
context — but not the address. Masks are response-only and never written
back to the ORM row, so public subscribe/unsubscribe and worker broadcast
delivery keep working with the real endpoint after any member read
(issue #97).
"""
import secrets

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
    Response,
    status,
)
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
from app.core.redact import REDACTED_VALUE, can_reveal_credentials
from app.models import (
    Incident,
    Membership,
    Organization,
    StatusSubscriber,
    SubscriberNotification,
)
from app.schemas import (
    StatusSubscriberRead,
    StatusSubscriberSubscribeRequest,
    SubscribeResponse,
    SubscriberNotificationRead,
    UnsubscribeResponse,
)
from app.worker import send_email_alert

router = APIRouter(prefix="/status-subscribers", tags=["status-subscribers"])
public_router = APIRouter(prefix="/public/status", tags=["status-subscribers"])


async def _get_public_org(db: AsyncSession, slug: str) -> Organization:
    org = await db.scalar(select(Organization).where(Organization.slug == slug))
    if org is None:
        raise HTTPException(status_code=404, detail="Status page not found")
    return org


async def _get_org_subscriber(
    db: AsyncSession, org: Organization, subscriber_id: int
) -> StatusSubscriber:
    sub = await db.get(StatusSubscriber, subscriber_id)
    if sub is None or sub.org_id != org.id:
        raise HTTPException(status_code=404, detail="Subscriber not found")
    return sub


# --- Public subscribe / unsubscribe -------------------------------------------------
async def send_subscription_confirmation(
    org: Organization, sub: StatusSubscriber
) -> bool:
    """Email the double-opt-in confirmation link for a pending email row (#98).

    Best-effort like every other outbound email in the repo:
    :func:`~app.worker.send_email_alert` logs SMTP failures and returns
    False instead of raising, and the row stays pending — a later subscribe
    re-issues the token. The link targets the legacy router's GET confirm
    route so it is clickable from any mail client regardless of which
    subscribe endpoint created the row; the body uses a relative link like
    the repo's other status emails. Shared with the legacy
    :mod:`~app.api.v1.status` subscribe endpoint (imported there — this
    module owns the subscriber domain).
    """
    confirm_url = (
        f"/api/v1/status/{org.slug}/subscribe/confirm?token={sub.confirm_token}"
    )
    body = (
        f"{sub.endpoint} was submitted to subscribe to {org.name}'s "
        f"status updates.\n\n"
        f"Confirm your subscription: {confirm_url}\n\n"
        "You will not receive any emails until you confirm. If you did not "
        "submit this address, you can ignore this message — nothing else "
        "is needed."
    )
    return await send_email_alert(
        [sub.endpoint],
        f"Confirm your status subscription for {org.name}",
        body,
    )


@public_router.post(
    "/{org_slug}/subscribe",
    response_model=SubscribeResponse,
    status_code=201,
)
async def public_subscribe(
    org_slug: str,
    body: StatusSubscriberSubscribeRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> SubscribeResponse:
    org = await _get_public_org(db, org_slug)

    existing = await db.scalar(
        select(StatusSubscriber).where(
            StatusSubscriber.org_id == org.id,
            StatusSubscriber.channel == body.channel,
            StatusSubscriber.endpoint == body.endpoint,
        )
    )
    if existing is not None:
        if existing.is_active:
            response.status_code = 200
            return SubscribeResponse(
                status="already_subscribed",
                message="This subscriber is already on the list for status updates.",
            )
        if existing.channel == "email":
            # Issue #98: an email opt-out is never silently undone. Whether
            # the row is a plain unsubscribe or an earlier pending
            # subscription, re-subscribing only rotates the confirmation
            # token (killing any stale link) — the address stays inactive
            # until its owner proves ownership via the emailed link.
            existing.confirm_token = secrets.token_urlsafe(32)
            await db.commit()
            await send_subscription_confirmation(org, existing)
            return SubscribeResponse(
                status="confirmation_sent",
                message=(
                    "Confirmation sent — follow the link we just emailed "
                    "to activate status updates."
                ),
            )
        # Webhook rows keep the historical reactivation behaviour: #98
        # scopes the confirmation requirement to the email opt-out.
        existing.is_active = True
        await db.commit()
        return SubscribeResponse(
            status="subscribed",
            message="Subscribed — you'll get status updates when incidents are posted.",
        )

    # Issue #98: email subscriptions start pending (double opt-in); webhook
    # subscribers activate immediately as before (their URL is the
    # subscriber's own endpoint for the org's public status data).
    is_email = body.channel == "email"
    sub = StatusSubscriber(
        org_id=org.id,
        channel=body.channel,
        endpoint=body.endpoint,
        unsubscribe_token=secrets.token_urlsafe(32),
        confirm_token=secrets.token_urlsafe(32) if is_email else None,
        is_active=not is_email,
    )
    db.add(sub)
    await db.commit()
    if is_email:
        await send_subscription_confirmation(org, sub)
        return SubscribeResponse(
            status="confirmation_sent",
            message=(
                "Confirmation sent — follow the link we just emailed "
                "to activate status updates."
            ),
        )
    return SubscribeResponse(
        status="subscribed",
        message="Subscribed — you'll get status updates when incidents are posted.",
    )


@public_router.post(
    "/{org_slug}/unsubscribe/{token}", response_model=UnsubscribeResponse
)
async def public_unsubscribe(
    org_slug: str, token: str, db: AsyncSession = Depends(get_db)
) -> UnsubscribeResponse:
    org = await _get_public_org(db, org_slug)
    sub = await db.scalar(
        select(StatusSubscriber).where(
            StatusSubscriber.org_id == org.id,
            StatusSubscriber.unsubscribe_token == token,
        )
    )
    if sub is None:
        raise HTTPException(status_code=404, detail="Invalid unsubscribe token")
    # Issue #98: opt-out also consumes any pending confirmation, so a stale
    # confirm link can never reactivate the address later.
    sub.is_active = False
    sub.confirm_token = None
    await db.commit()
    return UnsubscribeResponse(
        status="unsubscribed",
        message="You have been unsubscribed from status updates.",
    )


# --- Auth: subscriber management ----------------------------------------------------
def _subscriber_read(
    sub: StatusSubscriber, *, reveal_secrets: bool
) -> StatusSubscriberRead:
    """Serialize a subscriber row, masking ``endpoint`` when not revealed.

    Issue #97: ``endpoint`` is a third-party personal email address or a
    webhook URL that may embed a capability token, and the member-facing
    list read is open to every org member while delete is ``WriterRole``-
    gated. Full values go only to a *human* writer role
    (:func:`~app.core.redact.can_reveal_credentials`) — the tier that
    manages subscribers; read-only members and API keys of either scope
    receive the shared mask, mirroring the dashboard share token (#92)
    and the capability tokens (#76).

    The mask is applied to the response object, never to the ORM row —
    writing it back would dirty the live instance and could persist the
    mask over the real endpoint, silently breaking public unsubscribe and
    worker broadcast delivery (both must keep working after any member
    read).
    """
    read = StatusSubscriberRead.model_validate(sub)
    if not reveal_secrets:
        read.endpoint = REDACTED_VALUE
    return read


@router.get("", response_model=list[StatusSubscriberRead])
async def list_subscribers(
    request: Request,
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> list[StatusSubscriberRead]:
    """The org's subscribers — member-facing read.

    Issue #97: ``endpoint`` is masked for everyone but a human writer
    role (a write-scoped key's synthetic admin membership is masked too).
    """
    result = await db.scalars(
        select(StatusSubscriber)
        .where(StatusSubscriber.org_id == org.id)
        .order_by(StatusSubscriber.created_at.desc(), StatusSubscriber.id.desc())
    )
    reveal_secrets = can_reveal_credentials(
        membership.role, is_api_key=is_api_key_principal(request)
    )
    return [
        _subscriber_read(sub, reveal_secrets=reveal_secrets)
        for sub in result.all()
    ]


@router.delete(
    "/{subscriber_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_subscriber(
    subscriber_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    sub = await _get_org_subscriber(db, org, subscriber_id)
    await record_audit(
        db,
        org.id,
        "status_subscriber.delete",
        resource_type="status_subscriber",
        resource_id=sub.id,
        actor_user_id=actor_id,
        metadata={"channel": sub.channel, "endpoint": sub.endpoint},
        ip_address=ip_addr,
    )
    await db.delete(sub)
    await db.commit()


@router.get("/notifications", response_model=list[SubscriberNotificationRead])
async def list_notifications(
    request: Request,
    limit: int = Query(50, ge=1, le=200),
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """Broadcast delivery log — member-facing read.

    Issue #97: ``subscriber_endpoint`` carries the same third-party
    contact data as the list read, so it is masked under the same policy
    (human writer role only). The rest of the joined context — delivery
    status, attempts, incident title, ``last_error`` (URL-stripped at
    write time, #89) — stays readable for members.
    """
    reveal_secrets = can_reveal_credentials(
        membership.role, is_api_key=is_api_key_principal(request)
    )
    rows = (
        await db.execute(
            select(
                SubscriberNotification,
                StatusSubscriber.endpoint,
                StatusSubscriber.channel,
                Incident.title,
            )
            .join(
                StatusSubscriber,
                SubscriberNotification.subscriber_id == StatusSubscriber.id,
            )
            .join(Incident, SubscriberNotification.incident_id == Incident.id)
            .where(StatusSubscriber.org_id == org.id)
            .order_by(
                SubscriberNotification.created_at.desc(),
                SubscriberNotification.id.desc(),
            )
            .limit(limit)
        )
    ).all()
    return [
        {
            "id": n.id,
            "subscriber_id": n.subscriber_id,
            "incident_id": n.incident_id,
            "status": n.status,
            "created_at": n.created_at,
            # Issue #97: third-party contact data — masked like the list
            # read; the delivery-log context around it stays readable.
            "subscriber_endpoint": endpoint if reveal_secrets else REDACTED_VALUE,
            "channel": channel,
            "incident_title": title,
            "event_type": n.event_type or "incident.opened",
            "attempts": n.attempts or 0,
            "next_attempt_at": n.next_attempt_at,
            "last_error": n.last_error,
            "delivered_at": n.delivered_at,
        }
        for n, endpoint, channel, title in rows
    ]
