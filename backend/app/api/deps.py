"""Shared FastAPI dependencies: current user, current org/membership, roles.

Authentication accepts either a JWT Bearer token (``Authorization: Bearer
...``) or an org-scoped API key (``X-API-Key: pg_live_...``).

API keys are a dedicated principal, never a human user (issue #64): the
org comes from the key itself and the key's ``scopes`` bound what it may
do — ``read`` (the default) allows safe methods only, ``write`` (which
implies ``read``) additionally allows resource mutations at writer
level. Credential/team-administration surfaces (API-key CRUD, org
settings, invites/members, probe-agent admin, ``/auth/me``, personal
saved searches, webhook secret reveal) are human-JWT-only via
``require_human_principal``.
Audit rows written under a key carry ``actor_user_id=None`` because the
synthetic key user has no id.
"""
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import APIKeyHeader, OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import decode_token, hash_api_key, hash_probe_agent_token
from app.models import ApiKey, Membership, Organization, ProbeAgent, User

#: HTTP methods that never mutate state; a read-scoped API key may use them.
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

#: Optional request header (human JWT callers only) selecting which of the
#: caller's org memberships scopes the request (issue #80). Without it the
#: first membership wins, as before; with it, a slug the caller is not a
#: member of is a 403 — never a silent fall-through to another org's
#: context. API-key principals ignore the header: a key is bound to its own
#: org (#64).
ORG_SLUG_HEADER = "X-Org-Slug"

oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/api/v1/auth/login", auto_error=False
)
api_key_scheme = APIKeyHeader(name="X-API-Key", auto_error=False)
agent_token_scheme = APIKeyHeader(name="X-Agent-Token", auto_error=False)

CredentialsException = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Could not validate credentials",
    headers={"WWW-Authenticate": "Bearer"},
)


async def _user_for_jwt(token: str, db: AsyncSession) -> User:
    try:
        payload = decode_token(token)
    except jwt.PyJWTError:
        raise CredentialsException from None
    if payload.get("type") != "access":
        raise CredentialsException
    try:
        user_id = int(payload["sub"])
    except (KeyError, ValueError):
        raise CredentialsException from None
    user = await db.get(User, user_id)
    if user is None:
        raise CredentialsException
    return user


def api_key_scopes(key: ApiKey) -> frozenset[str]:
    """Effective scopes of a resolved key (defensively normalized)."""
    return frozenset(key.scopes)


def _api_key_principal(request: Request) -> ApiKey | None:
    """The API key authenticated for this request, if any.

    Set by ``get_current_user`` whenever the X-API-Key path is taken;
    every downstream dependency (membership, human-only guard) reads
    the principal from here so scope checks are consistent.
    """
    principal: ApiKey | None = getattr(request.state, "api_key", None)
    return principal


def is_api_key_principal(request: Request) -> bool:
    """True when this request was authenticated with an X-API-Key.

    Public form of the principal check that credential-redaction reads
    need (``app.core.redact.can_reveal_credentials``): an API key is
    writer-equivalent for ``WriterRole`` gates, but a stored integration
    credential must never harvest the org's other stored credentials on
    a member-facing read (#64, #69, #70).
    """
    return _api_key_principal(request) is not None


def _synthetic_key_user() -> User:
    """Transient stand-in user for an API-key principal.

    Deliberately has no id: audit rows and ``created_by``-style columns
    therefore record NULL attribution instead of impersonating a human
    (issue #64), and personal endpoints keyed on ``user.id`` can never
    resolve to a real person's data.
    """
    return User(email="", hashed_password="", full_name="API key")


async def _resolve_api_key(raw_key: str, db: AsyncSession) -> ApiKey:
    """Resolve an X-API-Key header to its key row (401 if unknown)."""
    key = await db.scalar(
        select(ApiKey).where(ApiKey.hashed_key == hash_api_key(raw_key))
    )
    if key is None:
        raise CredentialsException
    # Best-effort usage tracking; never block the request on it.
    try:
        key.last_used_at = datetime.now(UTC)
        await db.commit()
        await db.refresh(key)
    except Exception:
        await db.rollback()
    return key


async def get_current_user(
    request: Request,
    token: str | None = Depends(oauth2_scheme),
    api_key: str | None = Depends(api_key_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if api_key:
        key = await _resolve_api_key(api_key, db)
        request.state.api_key = key
        return _synthetic_key_user()
    if not token:
        raise CredentialsException
    return await _user_for_jwt(token, db)


async def require_human_principal(
    request: Request,
    _user: User = Depends(get_current_user),
) -> None:
    """Reject API-key principals (403): human JWT required.

    Applied to credential/team-administration and personal surfaces —
    API-key CRUD, org PATCH, invites/members, probe-agent admin,
    ``/auth/me``, saved searches and webhook secret reveal — which a
    scoped integration key
    must never reach, even with the ``write`` scope (issue #64).
    """
    if _api_key_principal(request) is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="API keys cannot access this endpoint; "
            "a signed-in user is required",
        )


async def get_current_user_optional(
    token: str | None = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User | None:
    """Like get_current_user but returns None instead of raising.

    Used by POST /auth/accept-invite, which serves both new users (no
    credentials) and existing ones (Bearer token).
    """
    if not token:
        return None
    try:
        return await _user_for_jwt(token, db)
    except HTTPException:
        return None


async def get_current_probe_agent(
    agent_token: str | None = Depends(agent_token_scheme),
    db: AsyncSession = Depends(get_db),
) -> ProbeAgent:
    """Resolve an X-Agent-Token header to its probe agent (V16.1).

    Mirrors ``_resolve_api_key``: hash lookup, 401 on unknown or
    inactive agents, and a best-effort ``last_seen_at`` stamp that
    never blocks the request.
    """
    if not agent_token:
        raise CredentialsException
    agent = await db.scalar(
        select(ProbeAgent).where(
            ProbeAgent.hashed_token == hash_probe_agent_token(agent_token)
        )
    )
    if agent is None or not agent.is_active:
        raise CredentialsException
    try:
        agent.last_seen_at = datetime.now(UTC)
        await db.commit()
        await db.refresh(agent)
    except Exception:
        await db.rollback()
    return agent


async def get_current_membership(
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Membership:
    """Resolve the caller's organization membership.

    Human (JWT) callers resolve to their first membership, unless an
    ``X-Org-Slug`` header selects one of their other orgs (issue #80 —
    a user invited to a second org must be able to reach it instead of
    being trapped in the first). A slug the caller has no membership in
    — or that does not exist — is a 403, never a silent fall-through,
    because serving the wrong org's context would misattribute every
    read and mutation.

    API-key callers get a transient synthetic membership scoped to the
    key's own org — never to a membership row — so keys keep working
    when members are removed and removing the first member cannot
    rebind them (issue #64). The synthetic role mirrors the key's
    scopes (``write`` → admin-equivalent for ``WriterRole`` checks,
    otherwise member) and unsafe methods additionally require the
    ``write`` scope here, which also covers member-level mutations
    that have no role gate. The ``X-Org-Slug`` header is ignored for
    key principals: a key is bound to its own org.
    """
    key = _api_key_principal(request)
    if key is not None:
        scopes = api_key_scopes(key)
        if request.method.upper() not in SAFE_METHODS and "write" not in scopes:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This API key is read-only; the 'write' scope "
                "is required for mutations",
            )
        return Membership(
            org_id=key.org_id,
            user_id=None,
            role="admin" if "write" in scopes else "member",
        )
    slug = request.headers.get(ORG_SLUG_HEADER, "").strip()
    if slug:
        membership = await db.scalar(
            select(Membership)
            .join(Organization, Organization.id == Membership.org_id)
            .where(Membership.user_id == user.id, Organization.slug == slug)
        )
        if membership is None:
            # Same response for unknown and non-member slugs: no oracle
            # for which orgs exist.
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"You are not a member of organization '{slug}'",
            )
        return membership
    membership = await db.scalar(
        select(Membership).where(Membership.user_id == user.id).order_by(Membership.id)
    )
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User has no organization membership",
        )
    return membership


async def get_current_org(
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> Organization:
    org = await db.get(Organization, membership.org_id)
    if org is None:
        raise HTTPException(status_code=404, detail="Organization not found")
    return org


def require_role(*roles: str) -> Callable[..., Awaitable[None]]:
    """Dependency factory: allow only members whose role is in `roles`."""

    async def _checker(membership: Membership = Depends(get_current_membership)) -> None:
        if membership.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires role: {', '.join(roles)}",
            )

    return _checker


WriterRole = require_role("owner", "admin")
