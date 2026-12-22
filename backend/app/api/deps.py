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
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent_signing import (
    canonical_request_string,
    decrypt_signing_secret,
    hash_nonce,
    verify_request_signature,
)
from app.core.config import settings
from app.core.database import get_db
from app.core.security import decode_token, hash_api_key, hash_probe_agent_token
from app.models import ApiKey, Membership, Organization, ProbeAgent, ProbeAgentNonce, User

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


#: Signing headers for signed probe agents. Any one present selects
#: the signed path — an incomplete signing header set is a 401, never
#: a fall-back to bearer-token auth.
_SIGNING_HEADERS = (
    "x-agent-id",
    "x-agent-key-id",
    "x-agent-timestamp",
    "x-agent-nonce",
    "x-agent-signature",
)

#: Minimum accepted nonce length (``secrets.token_urlsafe(16)``-shaped).
_MIN_NONCE_LENGTH = 22


async def _stamp_last_seen(db: AsyncSession, agent: ProbeAgent) -> None:
    """Best-effort ``last_seen_at`` stamp; never blocks the request."""
    try:
        agent.last_seen_at = datetime.now(UTC)
        await db.commit()
        await db.refresh(agent)
    except Exception:
        await db.rollback()


async def _verify_signed_agent(
    request: Request, db: AsyncSession
) -> ProbeAgent:
    """Verify a signed data-plane request (HMAC over the raw request).

    Verification order is deliberate — no oracle for unauthenticated
    callers: parse headers, resolve a signed+active agent, select the
    secret by key id, check the timestamp window, verify the
    signature, and only *then* record the nonce (so an attacker
    without the secret cannot burn nonces). Replay -> 409; every
    other failure -> 401.
    """
    headers = request.headers
    present = {name: headers.get(name) for name in _SIGNING_HEADERS}
    if any(not value for value in present.values()):
        raise CredentialsException
    try:
        agent_id = int(present["x-agent-id"])  # type: ignore[arg-type]
        timestamp = int(present["x-agent-timestamp"])  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise CredentialsException from None
    if agent_id <= 0 or len(present["x-agent-nonce"]) < _MIN_NONCE_LENGTH:  # type: ignore[arg-type]
        raise CredentialsException

    agent = await db.get(ProbeAgent, agent_id)
    # A legacy token presented for a signed agent never lands here:
    # signed agents ignore X-Agent-Token entirely (token path rejects
    # auth_mode == "signed" below). Unknown / inactive / non-signed
    # agents are one indistinguishable 401.
    if agent is None or not agent.is_active or agent.auth_mode != "signed":
        raise CredentialsException

    key_id = present["x-agent-key-id"]
    now = datetime.now(UTC)
    ciphertext: str | None = None
    if key_id == agent.key_id:
        ciphertext = agent.signing_secret_encrypted
    elif (
        key_id == agent.previous_key_id
        and agent.previous_key_id is not None
        and agent.previous_signing_secret_encrypted is not None
        and agent.previous_key_expires_at is not None
    ):
        # Grace-period previous key, only while inside its window.
        # SQLite returns naive datetimes; normalize before comparing.
        expires_at = agent.previous_key_expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if now < expires_at:
            ciphertext = agent.previous_signing_secret_encrypted
    if not ciphertext:
        raise CredentialsException
    try:
        secret = decrypt_signing_secret(ciphertext)
    except Exception:
        # Fail closed: a corrupt/undecryptable stored secret is a
        # misconfigured agent, never an auth bypass.
        raise CredentialsException from None

    skew = settings.probe_agent_signature_max_skew_seconds
    if abs(now.timestamp() - timestamp) > skew:
        raise CredentialsException

    # Starlette caches the body (Request._body), so reading it here
    # leaves it available for downstream Pydantic parsing. Hash the
    # exact bytes received — never re-serialize parsed JSON.
    body = await request.body()
    target = request.url.path
    if request.url.query:
        target = f"{target}?{request.url.query}"
    canonical = canonical_request_string(
        request.method,
        target,
        present["x-agent-timestamp"],  # type: ignore[arg-type]
        present["x-agent-nonce"],  # type: ignore[arg-type]
        body,
    )
    if not verify_request_signature(secret, canonical, present["x-agent-signature"]):  # type: ignore[arg-type]
        raise CredentialsException

    # Only after the signature verifies: record the nonce. Commit so
    # replay protection survives even if the handler later rejects
    # (404/422/409 ingest outcomes); the unique constraint is the
    # race-safe guard — a simultaneous duplicate gets IntegrityError.
    from sqlalchemy.exc import IntegrityError  # local: error path only

    expires_at = datetime.fromtimestamp(timestamp + skew + 60, tz=UTC)
    try:
        await db.execute(
            delete(ProbeAgentNonce).where(
                ProbeAgentNonce.agent_id == agent.id,
                ProbeAgentNonce.expires_at < now,
            )
        )
        db.add(
            ProbeAgentNonce(
                agent_id=agent.id,
                nonce_hash=hash_nonce(present["x-agent-nonce"]),  # type: ignore[arg-type]
                expires_at=expires_at,
            )
        )
        await db.commit()
        await db.refresh(agent)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate nonce: this signed request was already received",
        ) from None
    await _stamp_last_seen(db, agent)
    return agent


async def get_current_probe_agent(
    request: Request,
    agent_token: str | None = Depends(agent_token_scheme),
    db: AsyncSession = Depends(get_db),
) -> ProbeAgent:
    """Resolve an agent credential to its probe agent (V16.1 + signed).

    Signed requests (any ``X-Agent-*`` signing header) verify via
    HMAC over the raw request; incomplete signing headers are a 401,
    never a fall-back. Otherwise the legacy ``X-Agent-Token`` hash
    lookup applies — but a signed agent's vestigial token is rejected
    (401): signed agents authenticate with signatures only.
    """
    if any(request.headers.get(name) for name in _SIGNING_HEADERS):
        return await _verify_signed_agent(request, db)
    if not agent_token:
        raise CredentialsException
    agent = await db.scalar(
        select(ProbeAgent).where(
            ProbeAgent.hashed_token == hash_probe_agent_token(agent_token)
        )
    )
    if agent is None or not agent.is_active or agent.auth_mode == "signed":
        raise CredentialsException
    await _stamp_last_seen(db, agent)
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
