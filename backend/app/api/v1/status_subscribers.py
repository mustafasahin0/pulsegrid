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

Issue #272 (the audit log is a second read path): the same ``endpoint`` was
also written into the ``status_subscriber.delete`` audit row's metadata, and
``GET /audit-logs`` hands stored metadata back verbatim to
``require_role("owner", "admin")`` — the very check that defines
``WriterRole`` — so a write-scoped API key's synthetic admin membership could
delete a subscriber and then read its address back out of the trail, defeating
the mask above. The write now excludes ``endpoint`` (keeping the non-sensitive
``channel``), matching :func:`~app.api.v1.routing_rules._audit_metadata`, which
drops ``target_config`` because it "holds webhook URLs and email addresses".

Issue #137 (one row per subscriber): both public subscribe routers deduped by
check-then-insert with no DB constraint behind the check, so two concurrent
subscribes for the same address both observed "no row" and both inserted —
duplicate incident broadcasts, and an opt-out through one copy's token leaving
the other active. ``uq_status_subscribers_org_channel_endpoint`` is now the
backstop; :func:`find_subscriber` / :func:`apply_existing_subscription` are
shared by both routers *and* by the loser's ``IntegrityError`` fallback, so the
race path and the sequential path cannot drift apart.
"""
import logging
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
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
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
from app.core.security import hash_confirmation_token, hash_unsubscribe_token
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

logger = logging.getLogger("pulsegrid.api.status_subscribers")

#: Subscribe outcomes, shared so the sequential path and the #137 race-loser
#: fallback return byte-identical responses (``SubscribeResponse``'s docstring
#: enumerates the full set). The ``already_subscribed`` wording differs per
#: router and is passed in by each caller.
SUBSCRIBED_MESSAGE = "Subscribed — you'll get status updates when incidents are posted."
CONFIRMATION_SENT_MESSAGE = (
    "Confirmation sent — follow the link we just emailed to activate status updates."
)
#: The ``already_subscribed`` wording is router-specific (the legacy router
#: speaks of "email", the public one of "subscriber"), so
#: :func:`apply_existing_subscription` takes it as a parameter rather than
#: hard-coding one audience into the shared path.
ALREADY_SUBSCRIBED_MESSAGE = (
    "This subscriber is already on the list for status updates."
)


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
    org: Organization, sub: StatusSubscriber, confirm_token: str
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

    ``confirm_token`` is the **plaintext** the link carries, passed in by the
    caller rather than read off ``sub``: since #403 the column holds only its
    SHA-256 digest, so the row can no longer supply the value the email needs.
    Every caller holds the plaintext at this point because each one generates
    the token immediately before calling — there is no resend path that would
    have to recover it from storage.
    """
    confirm_url = f"/api/v1/status/{org.slug}/subscribe/confirm?token={confirm_token}"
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


# --- Shared subscribe plumbing (both public routers + the #137 fallback) -----------
async def find_subscriber(
    db: AsyncSession, org_id: int, channel: str, endpoint: str
) -> StatusSubscriber | None:
    """The org's subscriber row for this (channel, endpoint), if any.

    The fast path of the subscribe dedup. It is *not* the guarantee: without a
    constraint behind it, two concurrent subscribes can both read ``None`` and
    both insert (#137). ``uq_status_subscribers_org_channel_endpoint`` is — and
    the loser settles through :func:`settle_race_loser`.

    Takes ``org_id`` rather than the ``Organization`` so the #137 fallback can
    call it with the id captured *before* the rollback that follows an
    ``IntegrityError`` (a rollback expires ORM instances, and re-loading them
    from plain coroutine code would need a greenlet sync — the same reason
    :func:`~app.api.v1.usage._get_or_provision_quota` captures ``org.id``
    first).
    """
    return await db.scalar(
        select(StatusSubscriber).where(
            StatusSubscriber.org_id == org_id,
            StatusSubscriber.channel == channel,
            StatusSubscriber.endpoint == endpoint,
        )
    )


async def apply_existing_subscription(
    db: AsyncSession,
    org: Organization,
    existing: StatusSubscriber,
    response: Response,
    already_subscribed_message: str,
) -> SubscribeResponse:
    """Settle a subscribe against a row that already exists (#98 opt-out rules).

    Shared by both public subscribe routers *and* by the ``IntegrityError``
    race-loser fallback (#137), so a concurrent subscriber gets exactly the
    sequential path's answer for the winner's state instead of a collapsed
    generic 200:

    - active row -> ``already_subscribed``, downgraded to 200 on ``response``
    - inactive email row -> rotate ``confirm_token`` (killing any stale link),
      re-send the confirmation, ``confirmation_sent``; the row stays pending
      because an opt-out is never silently undone (#98)
    - inactive webhook row -> reactivate, ``subscribed`` (#98 scopes the
      confirmation requirement to the email opt-out)

    The row is committed before the confirmation mail goes out, so a failed
    SMTP send can never leave a rotated token unpersisted.
    """
    if existing.is_active:
        response.status_code = 200
        return SubscribeResponse(
            status="already_subscribed", message=already_subscribed_message
        )
    if existing.channel == "email":
        # #403: rotate to a fresh plaintext and store only its digest. The
        # plaintext is what the newly emailed link carries and is handed to
        # the mailer as an argument — the rotated row never supplies it.
        raw_token = secrets.token_urlsafe(32)
        existing.confirm_token = hash_confirmation_token(raw_token)
        await db.commit()
        await send_subscription_confirmation(org, existing, raw_token)
        return SubscribeResponse(
            status="confirmation_sent", message=CONFIRMATION_SENT_MESSAGE
        )
    # Webhook rows keep the historical reactivation behaviour: #98 scopes the
    # confirmation requirement to the email opt-out.
    existing.is_active = True
    await db.commit()
    return SubscribeResponse(status="subscribed", message=SUBSCRIBED_MESSAGE)


async def settle_race_loser(
    db: AsyncSession,
    org_id: int,
    channel: str,
    endpoint: str,
    response: Response,
    already_subscribed_message: str,
    conflict: IntegrityError,
) -> SubscribeResponse | None:
    """Answer a subscribe whose INSERT lost a race (#137), or ``None``.

    The caller has already rolled back, so the loser's row is gone and the
    competitor's is committed. The truthful answer is whatever the sequential
    path would return for *that* row's state — which is precisely
    :func:`apply_existing_subscription`, reusing it rather than re-deriving it
    so the two can never drift.

    ``None`` means "this was not the subscriber race": the re-read succeeded
    and found no (org_id, channel, endpoint) row. The only other unique
    columns on the table are 256-bit random tokens, so such a collision is a
    genuine constraint failure; answering it with a success would tell the
    caller they are subscribed with no row to deliver to. The caller re-raises
    the original ``IntegrityError`` so it stays visible and retryable.

    Fails **open** if the re-read itself raises: the ``IntegrityError`` is
    positive evidence a conflicting row exists, so "you are on the list" is
    far likelier true than false, and on an alerting path a subscription that
    is silently discarded behind a 200 is the worse failure — the address
    never learns to retry, whereas a 500 does.
    """
    try:
        winner = await find_subscriber(db, org_id, channel, endpoint)
    except SQLAlchemyError as exc:
        # The endpoint is deliberately NOT logged: it is subscriber contact
        # data (#97), and on PostgreSQL the driver's own message embeds the
        # value (``Key (endpoint)=(...) already exists``) — hence the exception
        # type only, no ``exc_info`` and no ``str(exc)``.
        logger.warning(
            "Subscriber-conflict re-read failed after a duplicate-key error "
            "(org_id=%s channel=%s conflict=%s re-read=%s); answering the "
            "subscribe as accepted rather than discarding it.",
            org_id,
            channel,
            type(conflict).__name__,
            type(exc).__name__,
        )
        return _fail_open_response(channel, response)
    if winner is None:
        return None
    org = await db.get(Organization, org_id)
    if org is None:
        # The org row vanished mid-request; nothing to settle against, and no
        # confirmation mail can be addressed. Same re-raise as above.
        return None
    return await apply_existing_subscription(
        db, org, winner, response, already_subscribed_message
    )


def _fail_open_response(channel: str, response: Response) -> SubscribeResponse:
    """The accepted-state response used when the winner row cannot be re-read.

    The row's state is unknown here, so this is the one branch that cannot
    reuse :func:`apply_existing_subscription`. It answers per channel rather
    than collapsing to a single generic 200: for email the only thing that can
    activate a pending row is a confirm link, so ``confirmation_sent`` keeps
    the pending-state contract (the subscriber expects no delivery yet) where
    ``already_subscribed`` would falsely promise it; for a webhook,
    ``subscribed`` needs no further step from the subscriber at all.
    """
    response.status_code = 200
    if channel == "email":
        return SubscribeResponse(
            status="confirmation_sent", message=CONFIRMATION_SENT_MESSAGE
        )
    return SubscribeResponse(status="subscribed", message=SUBSCRIBED_MESSAGE)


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

    existing = await find_subscriber(db, org.id, body.channel, body.endpoint)
    if existing is not None:
        return await apply_existing_subscription(
            db, org, existing, response, ALREADY_SUBSCRIBED_MESSAGE
        )

    # Issue #98: email subscriptions start pending (double opt-in); webhook
    # subscribers activate immediately as before (their URL is the
    # subscriber's own endpoint for the org's public status data).
    is_email = body.channel == "email"
    # #403: the plaintext exists only long enough to be hashed into the row
    # and emailed; the link the subscriber clicks carries this value.
    raw_confirm_token = secrets.token_urlsafe(32) if is_email else None
    sub = StatusSubscriber(
        org_id=org.id,
        channel=body.channel,
        endpoint=body.endpoint,
        # #418: only the digest is stored; the plaintext exists solely in
        # the unsubscribe link printed in incident emails.
        unsubscribe_token=hash_unsubscribe_token(secrets.token_urlsafe(32)),
        confirm_token=(
            hash_confirmation_token(raw_confirm_token) if is_email else None
        ),
        is_active=not is_email,
    )
    db.add(sub)
    # Captured before the commit below: the rollback that follows an
    # IntegrityError expires ORM instances, and re-loading ``org`` from here
    # would need a greenlet sync (see :func:`find_subscriber`).
    org_id = org.id
    try:
        await db.commit()
    except IntegrityError as exc:
        # Issue #137: the SELECT above and this INSERT are not atomic. A
        # concurrent subscribe for the same address committed in between, so
        # the unique constraint rejected this row instead of stacking a
        # duplicate — roll back and settle against the winner's row with the
        # sequential path's own semantics. ``settle_race_loser`` returns None
        # when the collision was not this race, and the original error is
        # re-raised so a genuine constraint failure stays visible.
        await db.rollback()
        settled = await settle_race_loser(
            db,
            org_id,
            body.channel,
            body.endpoint,
            response,
            ALREADY_SUBSCRIBED_MESSAGE,
            exc,
        )
        if settled is not None:
            return settled
        raise

    if is_email:
        await send_subscription_confirmation(org, sub, raw_confirm_token)
        return SubscribeResponse(
            status="confirmation_sent", message=CONFIRMATION_SENT_MESSAGE
        )
    return SubscribeResponse(status="subscribed", message=SUBSCRIBED_MESSAGE)


@public_router.post(
    "/{org_slug}/unsubscribe/{token}", response_model=UnsubscribeResponse
)
async def public_unsubscribe(
    org_slug: str, token: str, db: AsyncSession = Depends(get_db)
) -> UnsubscribeResponse:
    org = await _get_public_org(db, org_slug)
    # #418: ``unsubscribe_token`` holds a digest, so the token from the link
    # is hashed before the lookup — presenting the column's contents 404s.
    sub = await db.scalar(
        select(StatusSubscriber).where(
            StatusSubscriber.org_id == org.id,
            StatusSubscriber.unsubscribe_token == hash_unsubscribe_token(token),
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
        # Issue #272: ``endpoint`` is deliberately NOT recorded — it is the
        # subscriber's personal email address or a webhook URL that may embed a
        # capability token, and the audit row is a second read path around the
        # #97 mask on every subscriber read: ``GET /audit-logs`` returns stored
        # metadata verbatim (``_read``) behind
        # ``require_role("owner", "admin")``, which *is* ``WriterRole`` — so a
        # write-scoped key's synthetic admin membership both triggers this write
        # and reads the value back. Excluded write-side, exactly as
        # :func:`~app.api.v1.routing_rules._audit_metadata` drops
        # ``target_config`` for the same reason. ``channel`` is a category, not
        # a value (the routing-rule row keeps ``target_channel`` likewise), and
        # the row stays attributable through ``resource_id`` and
        # ``actor_user_id`` — the non-reversible identifier the issue asks for.
        metadata={"channel": sub.channel},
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
