"""Authentication endpoints: register, login, refresh, me, accept-invite."""
import logging
import re
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_current_membership,
    get_current_user,
    get_current_user_optional,
    require_human_principal,
)
from app.api.v1.audit import client_ip, record_audit
from app.core.billing import sync_seat_quantity
from app.core.config import settings
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    create_mfa_challenge_token,
    create_refresh_token,
    decode_token,
    hash_invite_token,
    hash_password,
    verify_password,
)
from app.models import (
    Membership,
    MfaLoginChallenge,
    Organization,
    OrgInvite,
    RefreshToken,
    User,
    UserTotpSecret,
)
from app.schemas import (
    AcceptInviteRequest,
    LoginChallengeResponse,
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

logger = logging.getLogger(__name__)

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


# --- Refresh-token rotation (issue #116) --------------------------------------
# Refresh tokens are single-use. Every issuance records a ``refresh_tokens``
# row keyed by the JWT's ``jti``; exchanging one spends that row and mints its
# replacement inside the same ``family_id`` chain. Presenting a row that is
# already spent or revoked is a replay, which revokes the whole chain — so a
# stolen token *and* every token minted from it stop working, and theft becomes
# detectable instead of leaving attacker and victim chains both valid.


async def _issue_refresh_token(
    db: AsyncSession, user_id: int, family_id: str
) -> str:
    """Mint a refresh token and persist its rotation state.

    The caller owns the transaction: this only flushes, so a request that
    fails afterwards rolls the row back with everything else instead of
    leaving a rotation record for a token the client never received.
    """
    jti = str(uuid4())
    token, expires_at = create_refresh_token(user_id, jti)
    db.add(
        RefreshToken(
            user_id=user_id,
            jti=jti,
            family_id=family_id,
            expires_at=expires_at,
        )
    )
    await db.flush()
    return token


async def _revoke_family(db: AsyncSession, family_id: str) -> None:
    """Revoke every unrevoked token in a rotation chain (issue #116)."""
    await db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.family_id == family_id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(UTC))
    )


async def _reload_invite(db: AsyncSession, invite_id: int) -> OrgInvite | None:
    """Re-read the invite row after a raced write, bypassing the identity map.

    The handler's in-memory ``invite`` is its pre-race read; a concurrent
    winner may have committed ``accepted_at`` (and the membership) in the
    window between that read and the loser's colliding INSERT. A plain
    SELECT would return the stale identity-mapped instance as-is, so
    ``populate_existing`` forces the re-read to overwrite the attributes
    with the committed truth.
    """
    return await db.scalar(
        select(OrgInvite)
        .where(OrgInvite.id == invite_id)
        .execution_options(populate_existing=True)
    )


@router.post("/register", response_model=TokenPair, status_code=status.HTTP_201_CREATED)
async def register(
    body: RegisterRequest, db: AsyncSession = Depends(get_db)
) -> TokenPair:
    # Split once and branch on the *parts*, not on the string (#136). A
    # whitespace-only full_name is truthy but ``.split()`` returns [], so
    # indexing [0] raised IndexError and 500'd a public, unauthenticated
    # registration. With no first word the name falls through to the email
    # local part — what an omitted field already produced, and what the issue
    # asks a blank-ish field to produce too.
    name_parts = body.full_name.split()
    org_name = body.org_name or (
        f"{name_parts[0]}'s Workspace" if name_parts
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
            # A registration is its own rotation family (#116). Issuing inside
            # the same transaction as the account means a raced or failed
            # registration rolls the row back too, so no token can ever exist
            # for a user that was not created.
            refresh_token = await _issue_refresh_token(db, user.id, str(uuid4()))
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
            refresh_token=refresh_token,
        )


@router.post("/login", response_model=TokenPair | LoginChallengeResponse)
async def login(
    body: LoginRequest, db: AsyncSession = Depends(get_db)
) -> TokenPair | LoginChallengeResponse:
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
    # Confirmed TOTP gates the login on a second factor (only after the
    # password check, so a wrong password never reveals MFA state). A
    # pending, unconfirmed enrollment does not gate anything.
    secret_row = await db.scalar(
        select(UserTotpSecret).where(UserTotpSecret.user_id == user.id)
    )
    if secret_row is not None and secret_row.confirmed_at is not None:
        jti = str(uuid4())
        db.add(
            MfaLoginChallenge(
                user_id=user.id,
                jti=jti,
                expires_at=datetime.now(UTC)
                + timedelta(minutes=settings.mfa_challenge_expire_minutes),
            )
        )
        await db.commit()
        challenge_token, _ = create_mfa_challenge_token(user.id, jti)
        return LoginChallengeResponse(
            challenge_token=challenge_token,
            expires_in=settings.mfa_challenge_expire_minutes * 60,
        )
    # Every login opens a new rotation family (#116), so revoking one stolen
    # chain never signs out the user's other sessions.
    refresh_token = await _issue_refresh_token(db, user.id, str(uuid4()))
    await db.commit()
    return TokenPair(
        access_token=create_access_token(user.id),
        refresh_token=refresh_token,
    )


@router.post("/refresh", response_model=TokenPair)
async def refresh(
    body: RefreshRequest, db: AsyncSession = Depends(get_db)
) -> TokenPair:
    """Exchange a refresh token for a new pair, spending the presented one.

    Refresh tokens are single-use (issue #116). The presented token's rotation
    row is marked consumed atomically and its replacement is minted in the
    same family; a row that is already consumed or revoked means the chain was
    replayed, so the whole family is revoked and neither the stolen token nor
    anything minted from it works afterwards. The subject is re-read from the
    database as well, so a deleted account's tokens die with it instead of
    keeping their 7-day window.
    """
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
    # ``sub`` is absent from a hand-built token; read it defensively rather
    # than letting a KeyError surface as a 500 for an anonymous caller.
    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token"
        ) from None

    # A refresh token with no ``jti`` has no rotation record and so can never
    # be spent: reject it instead of replaying it. This is what retires tokens
    # minted before rotation state existed (one re-login per live session).
    jti = payload.get("jti")
    if not isinstance(jti, str) or not jti:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token"
        )

    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token"
        )

    row = await db.scalar(select(RefreshToken).where(RefreshToken.jti == jti))
    if row is None or row.user_id != user.id:
        # Never issued here, already purged, or bound to a different subject:
        # none of these may rotate.
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token"
        )
    if row.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has been revoked",
        )

    now = datetime.now(UTC)
    # Spend atomically: only the first caller to flip ``consumed_at`` wins.
    # A loser is either a concurrent replay of the same token or one that
    # arrived after it was already rotated out, and both take the reuse branch
    # below instead of minting a second pair from a single token.
    spent = await db.execute(
        update(RefreshToken)
        .where(RefreshToken.id == row.id, RefreshToken.consumed_at.is_(None))
        .values(consumed_at=now)
    )
    if spent.rowcount != 1:
        # Replay detected: kill the whole lineage, including the legitimate
        # newest token, and make the caller sign in again.
        await _revoke_family(db, row.family_id)
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token was already used; session revoked",
        )

    refresh_token = await _issue_refresh_token(db, user.id, row.family_id)
    await db.commit()
    return TokenPair(
        access_token=create_access_token(user.id),
        refresh_token=refresh_token,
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
    secret_row = await db.scalar(
        select(UserTotpSecret).where(UserTotpSecret.user_id == user.id)
    )
    return MeResponse(
        user=UserRead.model_validate(user),
        organization=OrgRead.model_validate(org),
        role=membership.role,
        mfa_enabled=secret_row is not None and secret_row.confirmed_at is not None,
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

    Concurrent accepts of the same invite are race-safe (#149): the account
    and membership INSERTs run inside SAVEPOINTs, so the loser of a
    check-then-act race collides on the unique constraint, rolls back only
    its own insert, and returns the same 410/409 a sequential second accept
    would — never an unhandled IntegrityError 500.
    """
    # #403: ``OrgInvite.token`` holds a digest, so the presented token is
    # hashed before the lookup — the same equal-value-lookup pattern the API
    # key and probe-agent token already use. A row read from the database
    # therefore never yields a value that can be replayed here.
    invite = await db.scalar(
        select(OrgInvite).where(OrgInvite.token == hash_invite_token(body.token))
    )
    if invite is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invite not found")
    if invite.accepted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_410_GONE, detail="Invite already accepted"
        )
    if invite.superseded_at is not None:
        # #169: a newer invite took this mailbox's pending slot (this row
        # expired and was re-invited over, or lost a creation race and was
        # marked superseded). Its token must not mint a membership.
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Invite has been superseded by a newer invite",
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
        # Race-safe account creation (#149): two concurrent accepts of the
        # same invite both pass the checks above and both create the account;
        # the loser's INSERT violates the users.email unique constraint and
        # used to escape as an unhandled 500. The INSERT runs inside a
        # SAVEPOINT (mirroring #147's cluster upsert), so a collision rolls
        # back only it; the loser then settles on the response a sequential
        # second accept would get — 410 when the winner already consumed the
        # invite, 409 when the address is registered. A collision the re-reads
        # cannot attribute to the race is re-raised to stay visible.
        try:
            async with db.begin_nested():
                db.add(user)
                await db.flush()
        except IntegrityError:
            fresh = await _reload_invite(db, invite.id)
            if fresh is not None and fresh.accepted_at is not None:
                raise HTTPException(
                    status_code=status.HTTP_410_GONE,
                    detail="Invite already accepted",
                ) from None
            raced = await db.scalar(
                select(User).where(func.lower(User.email) == invited_email)
            )
            if raced is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Email already registered — sign in, then accept the invite",
                ) from None
            raise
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
    # Phase 2 seat sync: only a freshly inserted Membership is a new
    # seat. Capture scalars before commit expires ORM instances.
    inserted_membership = already is None
    invite_org_id = invite.org_id
    if already is None:
        # Race-safe membership insert (#149): a concurrent accept of the same
        # invite (the double-clicked submit, the pre-fetch, the retry) commits
        # the same (user, org) row first; the loser's INSERT violates
        # uq_membership_user_org and used to surface at the final commit as an
        # unhandled 500. Inside a SAVEPOINT the collision rolls back only the
        # insert, and the loser returns the 410 a sequential second accept
        # gets. A collision the invite re-read cannot attribute to a concurrent
        # accept (e.g. a row committed by some other flow) is re-raised to stay
        # visible, never masked as a clean response.
        try:
            async with db.begin_nested():
                db.add(
                    Membership(
                        user_id=user.id, org_id=invite.org_id, role=invite.role
                    )
                )
                await db.flush()
        except IntegrityError:
            fresh = await _reload_invite(db, invite.id)
            if fresh is not None and fresh.accepted_at is not None:
                raise HTTPException(
                    status_code=status.HTTP_410_GONE,
                    detail="Invite already accepted",
                ) from None
            raise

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
    # Joining opens its own rotation family (#116), issued in the same
    # transaction as the membership and audit row so the token can never
    # outlive the join that produced it.
    refresh_token = await _issue_refresh_token(db, user.id, str(uuid4()))
    await db.commit()

    if inserted_membership:
        # Post-commit best-effort seat sync: Stripe is external, so a
        # sync failure must never roll back or mask the successful join.
        try:
            await sync_seat_quantity(db, invite_org_id, settings=settings)
        except Exception:
            logger.warning(
                "seat sync after invite accept failed for org %s",
                invite_org_id,
                exc_info=True,
            )

    return TokenPair(
        access_token=create_access_token(user.id),
        refresh_token=refresh_token,
    )
