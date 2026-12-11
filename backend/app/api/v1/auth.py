"""Authentication endpoints: register, login, refresh, me, accept-invite."""
import re
from datetime import UTC, datetime

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_current_membership,
    get_current_user,
    get_current_user_optional,
    require_human_principal,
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
    UserOrgRead,
    UserRead,
    normalize_account_email,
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


# Bounded retries for the register race (#139): two concurrent registrations
# can both pass the email/slug pre-checks, so the loser may only learn about
# the winner from the DB unique constraint at flush time. A slug loser
# re-derives a fresh slug and retries; an email loser returns the same 409 as
# a sequential duplicate. The bound only guards pathological contention: each
# retry re-reads the DB, so a single concurrent winner needs exactly one.
_REGISTER_MAX_ATTEMPTS = 10


def _unique_violation_mentions(exc: IntegrityError, table: str, column: str) -> bool:
    """True when an IntegrityError names the unique constraint for ``table.column``.

    SQLite reports ``UNIQUE constraint failed: users.email``; Postgres reports
    ``duplicate key value violates unique constraint "users_email_key"`` plus a
    ``Key (email)=(...) already exists`` DETAIL. Accept all three spellings so
    classification stays portable across both backends.
    """
    orig = str(exc.orig) if exc.orig is not None else ""
    text = f"{exc} {orig}".lower()
    return (
        f"{table}.{column}" in text
        or f"{table}_{column}" in text
        or f"({column})=" in text
    )


@router.post("/register", response_model=TokenPair, status_code=status.HTTP_201_CREATED)
async def register(
    body: RegisterRequest, db: AsyncSession = Depends(get_db)
) -> TokenPair:
    org_name = body.org_name or (
        f"{body.full_name.split()[0]}'s Workspace" if body.full_name
        else f"{body.email.split('@')[0]} Workspace"
    )
    base_slug = _slugify(org_name)
    hashed_password = hash_password(body.password)

    for attempt in range(_REGISTER_MAX_ATTEMPTS):
        # Case-insensitive on purpose (#88): ``body.email`` is canonical
        # lowercase, but rows written before the fix kept the address as
        # typed, so an exact match would let this registration mint a second
        # account for a mailbox that already owns one.
        existing = await db.scalar(
            select(User).where(func.lower(User.email) == body.email)
        )
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="Email already registered"
            )

        # Fresh User/Organization objects (and a freshly derived slug) on every
        # attempt: after a rollback the previous attempt's objects are expired,
        # so they must never be reused. The slug is derived before anything is
        # added, so a collision can only surface at flush, never mid-build.
        attempted_slug = await _unique_slug(db, base_slug)
        user = User(
            email=body.email,
            hashed_password=hashed_password,
            full_name=body.full_name,
        )
        org = Organization(
            name=org_name,
            slug=attempted_slug,
            plan="free",
            max_monitors=3,
        )
        db.add_all([user, org])
        try:
            await db.flush()
            user_id = user.id
            db.add(Membership(user_id=user.id, org_id=org.id, role="owner"))
            await db.commit()
        except IntegrityError as exc:
            await db.rollback()
            # Classify by what the DB now shows (the race winner's committed
            # rows), falling back to the constraint named in the error. An
            # email collision is a 409, exactly like a sequential duplicate; a
            # slug collision retries with the next suffix; anything else is a
            # genuine integrity failure and propagates.
            raced_user = await db.scalar(
                select(User).where(func.lower(User.email) == body.email)
            )
            if raced_user is not None or _unique_violation_mentions(
                exc, "users", "email"
            ):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Email already registered",
                ) from None
            slug_taken = await db.scalar(
                select(func.count())
                .select_from(Organization)
                .where(Organization.slug == attempted_slug)
            )
            if slug_taken or _unique_violation_mentions(
                exc, "organizations", "slug"
            ):
                if attempt == _REGISTER_MAX_ATTEMPTS - 1:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Could not allocate a unique organization slug",
                    ) from None
                continue
            raise

        return TokenPair(
            access_token=create_access_token(user_id),
            refresh_token=create_refresh_token(user_id),
        )


@router.post("/login", response_model=TokenPair)
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)) -> TokenPair:
    # Case-insensitive lookup (#88). ``body.email`` is already canonical
    # lowercase and every account created since then is stored that way, but
    # pre-fix rows kept the address as typed — an exact match would lock those
    # owners out of their own account. More than one row can share a lowered
    # address only when a pre-fix case-variant duplicate exists, so the
    # supplied password decides which one signs in; ordering by id keeps that
    # choice deterministic rather than database-dependent.
    candidates = (
        await db.scalars(
            select(User).where(func.lower(User.email) == body.email).order_by(User.id)
        )
    ).all()
    user = next(
        (c for c in candidates if verify_password(body.password, c.hashed_password)),
        None,
    )
    if user is None:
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
    # /me returns a human identity; API keys have none (#64).
    _human: None = Depends(require_human_principal),
    db: AsyncSession = Depends(get_db),
) -> MeResponse:
    org = await db.get(Organization, membership.org_id)
    return MeResponse(
        user=UserRead.model_validate(user),
        organization=OrgRead.model_validate(org),
        role=membership.role,
    )


@router.get("/orgs", response_model=list[UserOrgRead])
async def list_my_orgs(
    user: User = Depends(get_current_user),
    # Org discovery is personal identity data: human-only, never API keys
    # (#64 — a key is bound to its own org and has no membership list).
    _human: None = Depends(require_human_principal),
    db: AsyncSession = Depends(get_db),
) -> list[UserOrgRead]:
    """Every org the caller belongs to, with their role in each (issue #80).

    Discovery surface for the org switcher: ``X-Org-Slug`` (and the WS
    ``?org=`` parameter) select which of these scopes a request; without
    one, the first membership remains the default.
    """
    rows = (
        await db.execute(
            select(Organization, Membership)
            .join(Membership, Membership.org_id == Organization.id)
            .where(Membership.user_id == user.id)
            .order_by(Membership.id)
        )
    ).all()
    return [
        UserOrgRead(organization=OrgRead.model_validate(org), role=membership.role)
        for org, membership in rows
    ]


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
        # Canonical form of the invited address (#88): ``orgs.py`` writes
        # invites lowercase, but normalize again so a row predating that
        # cannot spawn a mixed-case account, and so the duplicate check also
        # catches pre-fix accounts stored under a different case.
        invited_email = normalize_account_email(invite.email)
        existing = await db.scalar(
            select(User).where(func.lower(User.email) == invited_email)
        )
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email already registered — sign in, then accept the invite",
            )
        user = User(
            email=invited_email,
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
