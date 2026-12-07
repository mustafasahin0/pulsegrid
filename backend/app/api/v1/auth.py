"""Authentication endpoints: register, login, refresh, me, accept-invite."""
import re
from datetime import UTC, datetime

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_current_membership,
    get_current_user,
    get_current_user_optional,
)
from app.api.v1.audit import client_ip, record_audit
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models import Membership, Organization, OrgInvite, User
from app.schemas import (
    AcceptInviteRequest,
    LoginRequest,
    MeResponse,
    OrgRead,
    RefreshRequest,
    RegisterRequest,
    TokenPair,
    UserRead,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "org"


async def _unique_slug(db: AsyncSession, base: str) -> str:
    slug = base
    suffix = 2
    while await db.scalar(
        select(func.count()).select_from(Organization).where(Organization.slug == slug)
    ):
        slug = f"{base}-{suffix}"
        suffix += 1
    return slug


@router.post("/register", response_model=TokenPair, status_code=status.HTTP_201_CREATED)
async def register(
    body: RegisterRequest, db: AsyncSession = Depends(get_db)
) -> TokenPair:
    existing = await db.scalar(select(User).where(User.email == body.email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Email already registered"
        )

    user = User(
        email=body.email,
        hashed_password=hash_password(body.password),
        full_name=body.full_name,
    )
    db.add(user)

    org_name = body.org_name or (
        f"{body.full_name.split()[0]}'s Workspace" if body.full_name
        else f"{body.email.split('@')[0]} Workspace"
    )
    org = Organization(
        name=org_name,
        slug=await _unique_slug(db, _slugify(org_name)),
        plan="free",
        max_monitors=3,
    )
    db.add(org)
    await db.flush()

    db.add(Membership(user_id=user.id, org_id=org.id, role="owner"))
    await db.commit()

    return TokenPair(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
    )


@router.post("/login", response_model=TokenPair)
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)) -> TokenPair:
    user = await db.scalar(select(User).where(User.email == body.email))
    if user is None or not verify_password(body.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password"
        )
    return TokenPair(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
    )


@router.post("/refresh", response_model=TokenPair)
async def refresh(body: RefreshRequest) -> TokenPair:
    try:
        payload = decode_token(body.refresh_token)
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token"
        ) from None
    if payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token"
        )
    user_id = int(payload["sub"])
    return TokenPair(
        access_token=create_access_token(user_id),
        refresh_token=create_refresh_token(user_id),
    )


@router.get("/me", response_model=MeResponse)
async def me(
    user: User = Depends(get_current_user),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> MeResponse:
    org = await db.get(Organization, membership.org_id)
    return MeResponse(
        user=UserRead.model_validate(user),
        organization=OrgRead.model_validate(org),
        role=membership.role,
    )


@router.post("/accept-invite", response_model=TokenPair)
async def accept_invite(
    body: AcceptInviteRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User | None = Depends(get_current_user_optional),
) -> TokenPair:
    """Accept an org invite.

    New users post ``token`` + ``password`` (plus optional ``name``) to create
    their account and join in one step. Existing users call this endpoint with
    a Bearer token instead; their email must match the invite.
    """
    invite = await db.scalar(select(OrgInvite).where(OrgInvite.token == body.token))
    if invite is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invite not found")
    if invite.accepted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_410_GONE, detail="Invite already accepted"
        )
    expires_at = invite.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at < datetime.now(UTC):
        raise HTTPException(
            status_code=status.HTTP_410_GONE, detail="Invite has expired"
        )

    if user is None:
        # New-user path: require a password to create the account.
        if not body.password:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Provide a password to create an account, "
                "or sign in and retry to join an existing account",
            )
        existing = await db.scalar(
            select(User).where(User.email == invite.email)
        )
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email already registered — sign in, then accept the invite",
            )
        user = User(
            email=invite.email,
            hashed_password=hash_password(body.password),
            full_name=body.name or "",
        )
        db.add(user)
        await db.flush()
    else:
        # Existing-user path: the signed-in account must match the invite.
        if user.email.lower() != invite.email.lower():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This invite was sent to a different email address",
            )

    already = await db.scalar(
        select(Membership).where(
            Membership.user_id == user.id, Membership.org_id == invite.org_id
        )
    )
    if already is None:
        db.add(Membership(user_id=user.id, org_id=invite.org_id, role=invite.role))

    # V3.4: audit the join in the same transaction as the membership change.
    await record_audit(
        db,
        invite.org_id,
        "invite.accept",
        resource_type="invite",
        resource_id=invite.id,
        actor_user_id=user.id,
        metadata={"email": invite.email, "role": invite.role},
        ip_address=client_ip(request),
    )
    invite.accepted_at = datetime.now(UTC)
    await db.commit()

    return TokenPair(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
    )
