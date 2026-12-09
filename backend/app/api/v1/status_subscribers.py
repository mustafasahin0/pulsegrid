"""Status page subscribers & incident broadcasts (V6.3).

Public side (no auth, rate-limited in RateLimitMiddleware):
- POST /public/status/{slug}/subscribe — subscribe by email or webhook URL
- POST /public/status/{slug}/unsubscribe/{token} — deactivate via token

Auth side (dashboard):
- GET    /status-subscribers           — list the org's subscribers
- DELETE /status-subscribers/{id}      — remove a subscriber (and its log)
- GET    /status-subscribers/notifications — broadcast delivery log
"""
import secrets

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.models import (
    Incident,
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
        # Reactivate a previous subscription (keeps the original token).
        existing.is_active = True
        await db.commit()
        return SubscribeResponse(
            status="subscribed",
            message="Subscribed — you'll get status updates when incidents are posted.",
        )

    db.add(
        StatusSubscriber(
            org_id=org.id,
            channel=body.channel,
            endpoint=body.endpoint,
            unsubscribe_token=secrets.token_urlsafe(32),
        )
    )
    await db.commit()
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
    if sub.is_active:
        sub.is_active = False
        await db.commit()
    return UnsubscribeResponse(
        status="unsubscribed",
        message="You have been unsubscribed from status updates.",
    )


# --- Auth: subscriber management ----------------------------------------------------
@router.get("", response_model=list[StatusSubscriberRead])
async def list_subscribers(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[StatusSubscriber]:
    result = await db.scalars(
        select(StatusSubscriber)
        .where(StatusSubscriber.org_id == org.id)
        .order_by(StatusSubscriber.created_at.desc(), StatusSubscriber.id.desc())
    )
    return list(result.all())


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
    limit: int = Query(50, ge=1, le=200),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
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
            "subscriber_endpoint": endpoint,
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
