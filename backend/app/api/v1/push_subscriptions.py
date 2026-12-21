"""Browser Web Push subscriptions (RFC 8291 / RFC 8292).

Personal, self-service surface: any signed-in member manages only
their own subscriptions, scoped by ``user_id`` AND ``org_id`` on every
query (a foreign subscription id returns 404, matching
``_get_org_channel``). ``auth`` is Fernet-encrypted at rest and, like
``p256dh``, is never returned by any read — the list endpoint exposes
only the id, the endpoint *host*, and timestamps. ``endpoint`` is
globally unique: re-subscribing the same endpoint refreshes the
caller's row (keys rotate on browser re-subscription); an endpoint
already owned by another user/org is a 409, never a transfer.
"""
from datetime import UTC, datetime
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_current_org,
    get_current_user,
    require_human_principal,
)
from app.core.channel_secrets import encrypt_channel_secret
from app.core.config import DEVELOPMENT_ENVIRONMENTS, settings
from app.core.database import get_db
from app.models import Organization, PushSubscription, User
from app.schemas import (
    PushSubscriptionCreate,
    PushSubscriptionRead,
    VapidPublicKey,
)

router = APIRouter(prefix="/push-subscriptions", tags=["push-subscriptions"])


def _read(row: PushSubscription) -> PushSubscriptionRead:
    host = urlsplit(row.endpoint).hostname or ""
    return PushSubscriptionRead(
        id=row.id,
        endpoint_host=host,
        created_at=row.created_at,
        last_used_at=row.last_used_at,
    )


@router.get("/vapid-public-key", response_model=VapidPublicKey)
async def vapid_public_key(
    _human: None = Depends(require_human_principal),
    _user: User = Depends(get_current_user),
    _org: Organization = Depends(get_current_org),
) -> VapidPublicKey:
    """The deployment's VAPID public key, for ``PushManager.subscribe``.

    Empty in development (local runs need no key material); 503 outside
    development when unconfigured so the frontend can surface a clear
    "push not configured" state instead of subscribing with an empty key.
    """
    if settings.vapid_public_key:
        return VapidPublicKey(public_key=settings.vapid_public_key)
    if settings.environment.strip().lower() in DEVELOPMENT_ENVIRONMENTS:
        return VapidPublicKey(public_key="")
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Web Push is not configured on this deployment",
    )


@router.post(
    "",
    response_model=PushSubscriptionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_push_subscription(
    body: PushSubscriptionCreate,
    response: Response,
    _human: None = Depends(require_human_principal),
    user: User = Depends(get_current_user),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> PushSubscriptionRead:
    """Subscribe this browser, upserting on the globally-unique endpoint.

    A refresh of the caller's own existing endpoint answers 200; a
    brand-new row answers 201 (the route's declared default).
    """
    existing = await db.scalar(
        select(PushSubscription).where(PushSubscription.endpoint == body.endpoint)
    )
    if existing is not None:
        if existing.user_id != user.id or existing.org_id != org.id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="subscription already registered",
            )
        existing.p256dh = body.p256dh
        existing.auth_encrypted = encrypt_channel_secret(body.auth)
        existing.last_used_at = datetime.now(UTC)
        await db.commit()
        await db.refresh(existing)
        response.status_code = status.HTTP_200_OK
        return _read(existing)
    row = PushSubscription(
        org_id=org.id,
        user_id=user.id,
        endpoint=body.endpoint,
        p256dh=body.p256dh,
        auth_encrypted=encrypt_channel_secret(body.auth),
        last_used_at=datetime.now(UTC),
    )
    db.add(row)
    try:
        await db.commit()
    except IntegrityError:
        # A concurrent subscribe won the unique-endpoint race.
        await db.rollback()
        winner = await db.scalar(
            select(PushSubscription).where(PushSubscription.endpoint == body.endpoint)
        )
        if winner is not None and winner.user_id == user.id and winner.org_id == org.id:
            winner.p256dh = body.p256dh
            winner.auth_encrypted = encrypt_channel_secret(body.auth)
            winner.last_used_at = datetime.now(UTC)
            await db.commit()
            await db.refresh(winner)
            return _read(winner)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="subscription already registered",
        ) from None
    await db.refresh(row)
    return _read(row)


@router.get("", response_model=list[PushSubscriptionRead])
async def list_push_subscriptions(
    _human: None = Depends(require_human_principal),
    user: User = Depends(get_current_user),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[PushSubscriptionRead]:
    """Only the caller's own subscriptions (never key material)."""
    rows = (
        await db.execute(
            select(PushSubscription)
            .where(
                PushSubscription.user_id == user.id,
                PushSubscription.org_id == org.id,
            )
            .order_by(PushSubscription.id)
        )
    ).scalars().all()
    return [_read(row) for row in rows]


@router.delete("/{subscription_id}")
async def delete_push_subscription(
    subscription_id: int,
    _human: None = Depends(require_human_principal),
    user: User = Depends(get_current_user),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Unsubscribe: own row only; foreign or missing ids return 404."""
    row = await db.scalar(
        select(PushSubscription).where(
            PushSubscription.id == subscription_id,
            PushSubscription.user_id == user.id,
            PushSubscription.org_id == org.id,
        )
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Push subscription not found",
        )
    await db.delete(row)
    await db.commit()
