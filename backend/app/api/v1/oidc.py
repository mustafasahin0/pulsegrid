"""OIDC SSO: per-org provider administration and the login/link flows.

Admin CRUD is owner/admin + human-JWT only (``get_current_org`` +
``WriterRole`` + ``require_human_principal``); org scoping always comes
from the caller's membership, never a client-supplied org id. The
authorize/callback/public-listing routes are unauthenticated (the
``/api/v1/auth/*`` rate-limit bucket applies). The callback resolves the
provider from the server-side flow row, never from client input, and
never links accounts or creates users: unlinked verified-email matches
get a single-use ``link_required`` challenge, completed only by an
authenticated password session through ``POST /auth/oidc/link``.

Client secrets and PKCE verifiers are Fernet-encrypted at rest; states,
nonces, and link tokens are stored as SHA-256 digests. Audit metadata
carries only ``provider_slug`` and closed reason enums — never codes,
states, nonces, verifiers, secrets, or claim dumps. Every IdP failure
answers 502/401 with a fixed detail string.
"""
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode
from uuid import uuid4

from cryptography.fernet import InvalidToken
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
    Response,
    status,
)
from fastapi.responses import RedirectResponse
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    WriterRole,
    get_current_org,
    get_current_user,
    require_human_principal,
)
from app.api.v1.audit import client_ip, record_audit
from app.api.v1.auth import _issue_refresh_token
from app.core import oidc as oidc_core
from app.core.config import PRODUCTION_ENVIRONMENTS, settings
from app.core.database import get_db
from app.core.redact import is_redacted
from app.core.security import create_access_token, create_mfa_challenge_token
from app.models import (
    Membership,
    MfaLoginChallenge,
    OidcLoginFlow,
    OidcPendingLink,
    OidcProvider,
    Organization,
    User,
    UserOidcIdentity,
    UserTotpSecret,
)
from app.schemas import (
    OidcAuthenticatedResponse,
    OidcCallbackRequest,
    OidcCallbackResponse,
    OidcLinkRead,
    OidcLinkRequest,
    OidcLinkRequiredResponse,
    OidcLinkResponse,
    OidcLoginChallengeResponse,
    OidcNoAccountResponse,
    OidcProviderCreate,
    OidcProviderCreateResponse,
    OidcProviderListResponse,
    OidcProviderRead,
    OidcProviderTestResult,
    OidcProviderUpdate,
    OidcPublicProvider,
    OidcUnverifiedEmailResponse,
    normalize_account_email,
)

router = APIRouter(prefix="/oidc-providers", tags=["oidc"])
auth_router = APIRouter(prefix="/auth/oidc", tags=["auth"])

_CALLBACK_PATH = "/api/v1/auth/oidc/callback"


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _now() -> datetime:
    return datetime.now(UTC)


def _provider_read(provider: OidcProvider) -> OidcProviderRead:
    return OidcProviderRead(
        id=provider.id,
        org_id=provider.org_id,
        slug=provider.slug,
        display_name=provider.display_name,
        issuer_url=provider.issuer_url,
        client_id=provider.client_id,
        enabled=provider.enabled,
        scopes=provider.scopes,
        has_client_secret=bool(provider.client_secret_encrypted),
        discovery_verified_at=provider.discovery_verified_at,
        created_at=provider.created_at,
        updated_at=provider.updated_at,
    )


async def _audit(
    db: AsyncSession,
    request: Request,
    org_id: int,
    action: str,
    provider: OidcProvider,
    *,
    actor_user_id: int | None = None,
    metadata: dict | None = None,
) -> None:
    await record_audit(
        db,
        org_id,
        action,
        resource_type="oidc_provider",
        resource_id=provider.id,
        actor_user_id=actor_user_id,
        metadata=metadata or {"provider_slug": provider.slug},
        ip_address=client_ip(request),
    )


async def _org_provider(
    db: AsyncSession, org_id: int, provider_id: int
) -> OidcProvider:
    provider = await db.scalar(
        select(OidcProvider).where(
            OidcProvider.id == provider_id, OidcProvider.org_id == org_id
        )
    )
    if provider is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Provider not found"
        )
    return provider


def _validate_issuer_or_422(issuer_url: str) -> None:
    try:
        oidc_core.validate_issuer_url(issuer_url)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid issuer_url",
        ) from None


def _force_openid(scopes: str) -> str:
    parts = [part for part in scopes.split() if part]
    if "openid" not in parts:
        parts.insert(0, "openid")
    return " ".join(parts)


def _build_redirect_uri(request: Request) -> str:
    base = settings.public_base_url.strip()
    if base:
        return base.rstrip("/") + _CALLBACK_PATH
    if settings.environment.strip().lower() in PRODUCTION_ENVIRONMENTS:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OIDC is not configured for this deployment",
        )
    return str(request.base_url).rstrip("/") + _CALLBACK_PATH


# --- Admin provider CRUD ---------------------------------------------------------


@router.get("", response_model=OidcProviderListResponse)
async def list_providers(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
    _writer: None = Depends(WriterRole),
    _human: None = Depends(require_human_principal),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> OidcProviderListResponse:
    total = await db.scalar(
        select(func.count()).where(OidcProvider.org_id == org.id)
    )
    rows = (
        await db.scalars(
            select(OidcProvider)
            .where(OidcProvider.org_id == org.id)
            .order_by(OidcProvider.id)
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return OidcProviderListResponse(
        items=[_provider_read(row) for row in rows],
        total=total or 0,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=OidcProviderCreateResponse, status_code=201)
async def create_provider(
    body: OidcProviderCreate,
    request: Request,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
    _writer: None = Depends(WriterRole),
    _human: None = Depends(require_human_principal),
    user: User = Depends(get_current_user),
) -> OidcProviderCreateResponse:
    _validate_issuer_or_422(body.issuer_url)
    duplicate = await db.scalar(
        select(OidcProvider).where(
            OidcProvider.org_id == org.id, OidcProvider.slug == body.slug
        )
    )
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Provider slug already exists",
        )
    provider = OidcProvider(
        org_id=org.id,
        slug=body.slug,
        display_name=body.display_name,
        issuer_url=body.issuer_url,
        client_id=body.client_id,
        client_secret_encrypted=oidc_core.encrypt_client_secret(body.client_secret),
        scopes=_force_openid(body.scopes),
    )
    db.add(provider)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Provider slug already exists",
        ) from None
    await _audit(
        db, request, org.id, "oidc.provider.create", provider,
        actor_user_id=user.id,
    )
    await db.commit()
    await db.refresh(provider)
    read = _provider_read(provider)
    return OidcProviderCreateResponse(**read.model_dump(), client_secret=body.client_secret)


@router.get("/{provider_id}", response_model=OidcProviderRead)
async def get_provider(
    provider_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
    _writer: None = Depends(WriterRole),
    _human: None = Depends(require_human_principal),
) -> OidcProviderRead:
    return _provider_read(await _org_provider(db, org.id, provider_id))


@router.patch("/{provider_id}", response_model=OidcProviderRead)
async def update_provider(
    provider_id: int,
    body: OidcProviderUpdate,
    request: Request,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
    _writer: None = Depends(WriterRole),
    _human: None = Depends(require_human_principal),
    user: User = Depends(get_current_user),
) -> OidcProviderRead:
    provider = await _org_provider(db, org.id, provider_id)
    rotated = False
    if body.issuer_url is not None:
        _validate_issuer_or_422(body.issuer_url)
        provider.issuer_url = body.issuer_url
    if body.display_name is not None:
        provider.display_name = body.display_name
    if body.client_id is not None:
        provider.client_id = body.client_id
    if body.scopes is not None:
        provider.scopes = _force_openid(body.scopes)
    if body.enabled is not None:
        provider.enabled = body.enabled
    if "client_secret" in body.model_fields_set and body.client_secret is not None:
        if is_redacted(body.client_secret):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="client_secret may not be the masked placeholder",
            )
        provider.client_secret_encrypted = oidc_core.encrypt_client_secret(
            body.client_secret
        )
        rotated = True
    await _audit(
        db,
        request,
        org.id,
        "oidc.provider.update",
        provider,
        actor_user_id=user.id,
        metadata={"provider_slug": provider.slug, "rotated": rotated},
    )
    await db.commit()
    await db.refresh(provider)
    return _provider_read(provider)


@router.delete("/{provider_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_provider(
    provider_id: int,
    request: Request,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
    _writer: None = Depends(WriterRole),
    _human: None = Depends(require_human_principal),
    user: User = Depends(get_current_user),
) -> Response:
    provider = await _org_provider(db, org.id, provider_id)
    await _audit(
        db, request, org.id, "oidc.provider.delete", provider,
        actor_user_id=user.id,
    )
    await db.delete(provider)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{provider_id}/test", response_model=OidcProviderTestResult)
async def test_provider(
    provider_id: int,
    request: Request,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
    _writer: None = Depends(WriterRole),
    _human: None = Depends(require_human_principal),
    user: User = Depends(get_current_user),
) -> OidcProviderTestResult:
    provider = await _org_provider(db, org.id, provider_id)
    try:
        discovery = await oidc_core.fetch_discovery(provider.issuer_url, force=True)
    except oidc_core.DiscoveryError as exc:
        error = (
            "ssrf_blocked"
            if exc.reason == "ssrf_blocked"
            else "invalid_discovery"
            if exc.reason == "invalid_discovery"
            else "discovery_unreachable"
        )
        await _audit(
            db,
            request,
            org.id,
            "oidc.provider.test",
            provider,
            actor_user_id=user.id,
            metadata={"provider_slug": provider.slug, "ok": False},
        )
        await db.commit()
        return OidcProviderTestResult(ok=False, error=error)
    provider.discovery_verified_at = _now()
    await _audit(
        db,
        request,
        org.id,
        "oidc.provider.test",
        provider,
        actor_user_id=user.id,
        metadata={"provider_slug": provider.slug, "ok": True},
    )
    await db.commit()
    await db.refresh(provider)
    return OidcProviderTestResult(
        ok=True,
        issuer=discovery.issuer,
        authorization_endpoint_present=bool(discovery.authorization_endpoint),
        token_endpoint_present=bool(discovery.token_endpoint),
        jwks_uri_present=bool(discovery.jwks_uri),
        discovery_verified_at=provider.discovery_verified_at,
    )


# --- Public listing + authorize ----------------------------------------------------


@auth_router.get("/providers", response_model=list[OidcPublicProvider])
async def list_public_providers(
    org_slug: str = Query(min_length=1),
    db: AsyncSession = Depends(get_db),
) -> list[OidcPublicProvider]:
    org = await db.scalar(
        select(Organization).where(Organization.slug == org_slug)
    )
    if org is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found"
        )
    rows = (
        await db.scalars(
            select(OidcProvider)
            .where(OidcProvider.org_id == org.id, OidcProvider.enabled.is_(True))
            .order_by(OidcProvider.id)
        )
    ).all()
    return [
        OidcPublicProvider(
            org_slug=org.slug, provider_slug=row.slug, display_name=row.display_name
        )
        for row in rows
    ]


@auth_router.get("/{org_slug}/{provider_slug}/authorize")
async def authorize(
    org_slug: str,
    provider_slug: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> RedirectResponse:
    org = await db.scalar(
        select(Organization).where(Organization.slug == org_slug)
    )
    provider = None
    if org is not None:
        provider = await db.scalar(
            select(OidcProvider).where(
                OidcProvider.org_id == org.id,
                OidcProvider.slug == provider_slug,
                OidcProvider.enabled.is_(True),
            )
        )
    if provider is None:
        # Identical for unknown org, unknown provider, and disabled: no oracle.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Provider not found"
        )
    try:
        discovery = await oidc_core.fetch_discovery(provider.issuer_url)
    except oidc_core.DiscoveryError:
        await _audit(
            db,
            request,
            provider.org_id,
            "oidc.login_failed",
            provider,
            metadata={"provider_slug": provider.slug, "reason": "discovery"},
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail="IdP unavailable"
        ) from None
    redirect_uri = _build_redirect_uri(request)
    state = oidc_core.new_state()
    nonce = oidc_core.new_nonce()
    verifier = oidc_core.new_pkce_verifier()
    db.add(
        OidcLoginFlow(
            provider_id=provider.id,
            purpose="login",
            state_hash=oidc_core.hash_token(state),
            code_verifier_encrypted=oidc_core.encrypt_pkce_verifier(verifier),
            nonce_hash=oidc_core.hash_token(nonce),
            expires_at=_now()
            + timedelta(minutes=settings.oidc_flow_expire_minutes),
        )
    )
    await db.commit()
    params = {
        "response_type": "code",
        "client_id": provider.client_id,
        "redirect_uri": redirect_uri,
        "scope": _force_openid(provider.scopes),
        "state": state,
        "code_challenge": oidc_core.pkce_challenge(verifier),
        "code_challenge_method": "S256",
        "nonce": nonce,
    }
    separator = "&" if "?" in discovery.authorization_endpoint else "?"
    return RedirectResponse(
        url=discovery.authorization_endpoint + separator + urlencode(params),
        status_code=status.HTTP_302_FOUND,
    )


# --- Callback ------------------------------------------------------------------------


def _invalid_idp_response() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid IdP response"
    )


async def _audit_login_failure(
    db: AsyncSession,
    request: Request,
    provider: OidcProvider,
    flow: OidcLoginFlow,
    reason: str,
) -> None:
    """Audit a login failure and bump the (already spent) flow.

    Metadata is the closed reason enum only — never codes, states,
    nonces, or claim values.
    """
    flow.failed_attempts = (flow.failed_attempts or 0) + 1
    await _audit(
        db,
        request,
        provider.org_id,
        "oidc.login_failed",
        provider,
        metadata={"provider_slug": provider.slug, "reason": reason},
    )
    await db.commit()


async def _fail_login(
    db: AsyncSession,
    request: Request,
    provider: OidcProvider,
    flow: OidcLoginFlow,
    reason: str,
    http_status: int,
    detail: str,
) -> None:
    """Audit a login failure, then raise a fixed-string HTTP error."""
    await _audit_login_failure(db, request, provider, flow, reason)
    raise HTTPException(status_code=http_status, detail=detail)


async def _sign_in_linked(
    db: AsyncSession,
    request: Request,
    provider: OidcProvider,
    user: User,
) -> OidcCallbackResponse:
    secret_row = await db.scalar(
        select(UserTotpSecret).where(UserTotpSecret.user_id == user.id)
    )
    if secret_row is not None and secret_row.confirmed_at is not None:
        jti = str(uuid4())
        db.add(
            MfaLoginChallenge(
                user_id=user.id,
                jti=jti,
                expires_at=_now()
                + timedelta(minutes=settings.mfa_challenge_expire_minutes),
            )
        )
        await db.commit()
        challenge_token, _ = create_mfa_challenge_token(user.id, jti)
        return OidcLoginChallengeResponse(
            challenge_token=challenge_token,
            expires_in=settings.mfa_challenge_expire_minutes * 60,
        )
    refresh_token = await _issue_refresh_token(db, user.id, str(uuid4()))
    await _audit(
        db,
        request,
        provider.org_id,
        "oidc.login_success",
        provider,
        actor_user_id=user.id,
    )
    await db.commit()
    return OidcAuthenticatedResponse(
        access_token=create_access_token(user.id),
        refresh_token=refresh_token,
    )


@auth_router.post("/callback", response_model=OidcCallbackResponse)
async def callback(
    body: OidcCallbackRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> OidcCallbackResponse:
    now = _now()
    spent = await db.execute(
        update(OidcLoginFlow)
        .where(
            OidcLoginFlow.state_hash == oidc_core.hash_token(body.state),
            OidcLoginFlow.consumed_at.is_(None),
            OidcLoginFlow.expires_at > now,
        )
        .values(consumed_at=now)
    )
    if spent.rowcount != 1:
        raise _invalid_idp_response()
    flow = await db.scalar(
        select(OidcLoginFlow).where(
            OidcLoginFlow.state_hash == oidc_core.hash_token(body.state)
        )
    )
    if flow is None:  # pragma: no cover — rowcount==1 implies the row exists
        raise _invalid_idp_response()
    provider = await db.get(OidcProvider, flow.provider_id)
    if provider is None or not provider.enabled:
        if provider is not None:
            await _fail_login(
                db, request, provider, flow, "disabled",
                status.HTTP_401_UNAUTHORIZED, "Invalid IdP response",
            )
        raise _invalid_idp_response()
    try:
        discovery = await oidc_core.fetch_discovery(provider.issuer_url)
    except oidc_core.DiscoveryError:
        await _fail_login(
            db, request, provider, flow, "discovery",
            status.HTTP_502_BAD_GATEWAY, "IdP unavailable",
        )
    try:
        code_verifier = oidc_core.decrypt_pkce_verifier(flow.code_verifier_encrypted)
    except InvalidToken:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="IdP unavailable",
        ) from None
    redirect_uri = _build_redirect_uri(request)
    try:
        client_secret = oidc_core.decrypt_client_secret(provider.client_secret_encrypted)
    except InvalidToken:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="IdP unavailable",
        ) from None
    try:
        id_token = await oidc_core.exchange_code(
            discovery,
            code=body.code,
            code_verifier=code_verifier,
            redirect_uri=redirect_uri,
            client_id=provider.client_id,
            client_secret=client_secret,
        )
    except oidc_core.TokenExchangeError:
        await _fail_login(
            db, request, provider, flow, "token_exchange",
            status.HTTP_502_BAD_GATEWAY, "IdP unavailable",
        )
    try:
        claims = await oidc_core.verify_id_token_for_discovery(
            id_token,
            discovery,
            client_id=provider.client_id,
            expected_issuer=discovery.issuer,
            expected_nonce_hash=flow.nonce_hash,
        )
    except oidc_core.IdTokenError:
        await _fail_login(
            db, request, provider, flow, "id_token_invalid",
            status.HTTP_401_UNAUTHORIZED, "Invalid IdP response",
        )
    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject:
        await _fail_login(
            db, request, provider, flow, "id_token_invalid",
            status.HTTP_401_UNAUTHORIZED, "Invalid IdP response",
        )
    identity = await db.scalar(
        select(UserOidcIdentity).where(
            UserOidcIdentity.provider_id == provider.id,
            UserOidcIdentity.subject == subject,
        )
    )
    if identity is not None:
        user = await db.get(User, identity.user_id)
        if user is None:
            raise _invalid_idp_response()
        membership = await db.scalar(
            select(Membership).where(
                Membership.user_id == user.id, Membership.org_id == provider.org_id
            )
        )
        if membership is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User is not a member of this organization",
            )
        return await _sign_in_linked(db, request, provider, user)
    raw_email = claims.get("email")
    email = normalize_account_email(raw_email) if isinstance(raw_email, str) else None
    if claims.get("email_verified") is not True or not email:
        await _audit_login_failure(db, request, provider, flow, "unverified_email")
        return OidcUnverifiedEmailResponse()
    user = await db.scalar(
        select(User).where(func.lower(User.email) == email).order_by(User.id)
    )
    if user is None:
        await _audit_login_failure(db, request, provider, flow, "no_account")
        return OidcNoAccountResponse()
    link_token = oidc_core.new_link_token()
    expires_in = max(1, int(settings.oidc_flow_expire_minutes) * 60)
    full_name = claims.get("name")
    db.add(
        OidcPendingLink(
            provider_id=provider.id,
            token_hash=oidc_core.hash_token(link_token),
            subject=subject,
            issuer=discovery.issuer,
            email=email,
            full_name=full_name if isinstance(full_name, str) else "",
            expires_at=_now() + timedelta(seconds=expires_in),
        )
    )
    await db.commit()
    return OidcLinkRequiredResponse(link_token=link_token, expires_in=expires_in)


# --- Linking --------------------------------------------------------------------------


@auth_router.post("/link", response_model=OidcLinkResponse)
async def link_identity(
    body: OidcLinkRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    _human: None = Depends(require_human_principal),
) -> OidcLinkResponse:
    now = _now()
    spent = await db.execute(
        update(OidcPendingLink)
        .where(
            OidcPendingLink.token_hash == oidc_core.hash_token(body.link_token),
            OidcPendingLink.consumed_at.is_(None),
            OidcPendingLink.expires_at > now,
        )
        .values(consumed_at=now)
    )
    if spent.rowcount != 1:
        raise HTTPException(
            status_code=status.HTTP_410_GONE, detail="Link token is expired or already used"
        )
    pending = await db.scalar(
        select(OidcPendingLink).where(
            OidcPendingLink.token_hash == oidc_core.hash_token(body.link_token)
        )
    )
    if pending is None:  # pragma: no cover — rowcount==1 implies the row exists
        raise HTTPException(
            status_code=status.HTTP_410_GONE, detail="Link token is expired or already used"
        )
    if normalize_account_email(user.email) != pending.email:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Link challenge is bound to a different email",
        )
    provider = await db.get(OidcProvider, pending.provider_id)
    if provider is None:
        raise HTTPException(
            status_code=status.HTTP_410_GONE, detail="Link token is expired or already used"
        )
    existing = await db.scalar(
        select(UserOidcIdentity).where(
            (
                (UserOidcIdentity.user_id == user.id)
                & (UserOidcIdentity.provider_id == provider.id)
            )
            | (
                (UserOidcIdentity.provider_id == provider.id)
                & (UserOidcIdentity.subject == pending.subject)
            )
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Identity is already linked",
        )
    membership = await db.scalar(
        select(Membership).where(
            Membership.user_id == user.id, Membership.org_id == provider.org_id
        )
    )
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is not a member of this organization",
        )
    db.add(
        UserOidcIdentity(
            user_id=user.id,
            provider_id=provider.id,
            issuer=pending.issuer,
            subject=pending.subject,
            email_at_link=pending.email,
        )
    )
    await _audit(
        db, request, provider.org_id, "oidc.link", provider, actor_user_id=user.id
    )
    await db.commit()
    return OidcLinkResponse()


@auth_router.delete("/link/{provider_id}", status_code=status.HTTP_204_NO_CONTENT)
async def unlink_identity(
    provider_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    _human: None = Depends(require_human_principal),
) -> Response:
    deleted = await db.execute(
        delete(UserOidcIdentity).where(
            UserOidcIdentity.user_id == user.id,
            UserOidcIdentity.provider_id == provider_id,
        )
    )
    if deleted.rowcount != 1:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Identity not found"
        )
    provider = await db.get(OidcProvider, provider_id)
    if provider is not None:
        await _audit(
            db, request, provider.org_id, "oidc.unlink", provider,
            actor_user_id=user.id,
        )
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@auth_router.get("/links", response_model=list[OidcLinkRead])
async def list_my_links(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    _human: None = Depends(require_human_principal),
) -> list[OidcLinkRead]:
    rows = (
        await db.execute(
            select(UserOidcIdentity, OidcProvider)
            .join(OidcProvider, OidcProvider.id == UserOidcIdentity.provider_id)
            .where(UserOidcIdentity.user_id == user.id)
            .order_by(UserOidcIdentity.id)
        )
    ).all()
    return [
        OidcLinkRead(
            provider_id=provider.id,
            provider_slug=provider.slug,
            display_name=provider.display_name,
            issuer=identity.issuer,
            linked_at=_as_utc(identity.created_at),
        )
        for identity, provider in rows
    ]
