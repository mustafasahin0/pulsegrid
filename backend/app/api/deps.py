"""Shared FastAPI dependencies: current user, current org/membership, roles."""
from collections.abc import Awaitable, Callable

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import decode_token
from app.models import Membership, Organization, User

oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/api/v1/auth/login", auto_error=False
)

CredentialsException = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Could not validate credentials",
    headers={"WWW-Authenticate": "Bearer"},
)


async def get_current_user(
    token: str | None = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if not token:
        raise CredentialsException
    try:
        payload = decode_token(token)
    except jwt.PyJWTError:
        raise CredentialsException
    if payload.get("type") != "access":
        raise CredentialsException
    try:
        user_id = int(payload["sub"])
    except (KeyError, ValueError):
        raise CredentialsException
    user = await db.get(User, user_id)
    if user is None:
        raise CredentialsException
    return user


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