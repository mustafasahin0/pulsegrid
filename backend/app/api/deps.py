"""Shared FastAPI dependencies: current user, current org/membership, roles.

Authentication accepts either a JWT Bearer token (``Authorization: Bearer
...``) or an org-scoped API key (``X-API-Key: pg_live_...``). API keys act
with the organization's privileges, resolved through the org's first
membership (the owner, for orgs created via registration).
"""
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import APIKeyHeader, OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import decode_token, hash_api_key, hash_probe_agent_token
from app.models import ApiKey, Membership, Organization, ProbeAgent, User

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


async def _user_for_api_key(raw_key: str, db: AsyncSession) -> User:
    """Resolve an X-API-Key header to the user acting for its organization."""
    key = await db.scalar(
        select(ApiKey).where(ApiKey.hashed_key == hash_api_key(raw_key))
    )
    if key is None:
        raise CredentialsException
    membership = await db.scalar(
        select(Membership)
        .where(Membership.org_id == key.org_id)
        .order_by(Membership.id)
    )
    if membership is None:
        raise CredentialsException
    user = await db.get(User, membership.user_id)
    if user is None:
        raise CredentialsException
    # Best-effort usage tracking; never block the request on it.
    key.last_used_at = datetime.now(UTC)
    await db.commit()
    return user


async def get_current_user(
    token: str | None = Depends(oauth2_scheme),
    api_key: str | None = Depends(api_key_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if api_key:
        return await _user_for_api_key(api_key, db)
    if not token:
        raise CredentialsException
    return await _user_for_jwt(token, db)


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

    Mirrors ``_user_for_api_key``: hash lookup, 401 on unknown or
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
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Membership:
    """Resolve the user's active organization membership (first membership)."""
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
