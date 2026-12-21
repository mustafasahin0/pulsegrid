"""TOTP MFA: enrollment, login challenge verification, step-up management.

MFA is personal to the ``User`` — every handler derives the user from the
JWT and no route accepts a ``user_id`` parameter, so there is no IDOR
surface. Secrets are Fernet-encrypted at rest and returned exactly once
(at enroll); backup codes are stored only as SHA-256 digests and are
single-use. Codes and secrets never appear in audit metadata or logs.
"""
from datetime import UTC, datetime
from uuid import uuid4

import jwt
from cryptography.fernet import InvalidToken
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_human_principal
from app.api.v1.audit import client_ip, record_audit
from app.api.v1.auth import _issue_refresh_token
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    decode_token,
    verify_password,
)
from app.core.totp import (
    MAX_CHALLENGE_ATTEMPTS,
    MAX_CONFIRM_ATTEMPTS,
    build_otpauth_uri,
    decrypt_secret,
    encrypt_secret,
    generate_backup_codes,
    generate_secret,
    hash_backup_code,
    normalize_backup_code,
    verify_totp,
)
from app.models import (
    Membership,
    MfaLoginChallenge,
    User,
    UserMfaBackupCode,
    UserTotpSecret,
)
from app.schemas import (
    MfaBackupCodesResponse,
    MfaConfirmRequest,
    MfaConfirmResponse,
    MfaEnrollResponse,
    MfaStatusResponse,
    MfaStepUpRequest,
    MfaVerifyRequest,
    TokenPair,
)

router = APIRouter(prefix="/auth/mfa", tags=["auth"])


def _invalid_code() -> HTTPException:
    # Generic on purpose: never leak whether the code, the challenge, the
    # attempt cap, or the account's MFA state was the problem.
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid code"
    )


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


async def _first_org_id(db: AsyncSession, user_id: int) -> int | None:
    """The user's first membership's org (audit attribution only)."""
    return await db.scalar(
        select(Membership.org_id)
        .where(Membership.user_id == user_id)
        .order_by(Membership.id)
        .limit(1)
    )


async def _audit(
    db: AsyncSession,
    user: User,
    request: Request,
    action: str,
    metadata: dict | None = None,
) -> None:
    org_id = await _first_org_id(db, user.id)
    if org_id is None:
        return  # No membership: skip the audit row rather than fail the flow.
    await record_audit(
        db,
        org_id,
        action,
        resource_type="user",
        resource_id=user.id,
        actor_user_id=user.id,
        metadata=metadata,
        ip_address=client_ip(request),
    )


async def _get_secret_row(db: AsyncSession, user_id: int) -> UserTotpSecret | None:
    return await db.scalar(
        select(UserTotpSecret).where(UserTotpSecret.user_id == user_id)
    )


def _is_confirmed(row: UserTotpSecret | None) -> bool:
    return row is not None and row.confirmed_at is not None


async def _issue_backup_codes(
    db: AsyncSession, user_id: int
) -> list[str]:
    """Insert digests for 10 fresh codes; return the plaintexts (show once)."""
    codes = generate_backup_codes(10)
    db.add_all(
        UserMfaBackupCode(
            user_id=user_id, code_hash=hash_backup_code(normalize_backup_code(c))
        )
        for c in codes
    )
    await db.flush()
    return codes


async def _spend_backup_code(
    db: AsyncSession, user_id: int, code: str
) -> bool:
    """Atomically spend an unused backup code. True iff this caller won."""
    digest = hash_backup_code(normalize_backup_code(code))
    row = await db.scalar(
        select(UserMfaBackupCode).where(
            UserMfaBackupCode.user_id == user_id,
            UserMfaBackupCode.code_hash == digest,
            UserMfaBackupCode.used_at.is_(None),
        )
    )
    if row is None:
        return False
    spent = await db.execute(
        update(UserMfaBackupCode)
        .where(
            UserMfaBackupCode.id == row.id,
            UserMfaBackupCode.used_at.is_(None),
        )
        .values(used_at=datetime.now(UTC))
    )
    return spent.rowcount == 1


async def _verify_factor(
    db: AsyncSession, row: UserTotpSecret, code: str
) -> str | None:
    """Verify a TOTP or backup code for a confirmed enrollment.

    Returns ``"totp"`` or ``"backup_code"`` on success (persisting the
    replay guard / spending the backup code), ``None`` on failure.
    Raises ``InvalidToken`` if the stored secret cannot be decrypted —
    callers fail closed.
    """
    step = verify_totp(
        decrypt_secret(row.secret_encrypted),
        code,
        last_verified_step=row.last_verified_step,
    )
    if step is not None:
        row.last_verified_step = step
        return "totp"
    if await _spend_backup_code(db, row.user_id, code):
        return "backup_code"
    return None


# --- Login challenge verification (unauthenticated) --------------------------


@router.post("/verify", response_model=TokenPair)
async def mfa_verify(
    body: MfaVerifyRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> TokenPair:
    try:
        payload = decode_token(body.challenge_token)
    except jwt.PyJWTError:
        raise _invalid_code() from None
    if payload.get("type") != "mfa_challenge":
        raise _invalid_code()
    jti = payload.get("jti")
    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError):
        raise _invalid_code() from None
    if not isinstance(jti, str) or not jti:
        raise _invalid_code()

    challenge = await db.scalar(
        select(MfaLoginChallenge).where(MfaLoginChallenge.jti == jti)
    )
    now = datetime.now(UTC)
    if (
        challenge is None
        or challenge.user_id != user_id
        or challenge.consumed_at is not None
        or _as_utc(challenge.expires_at) <= now
        or challenge.failed_attempts >= MAX_CHALLENGE_ATTEMPTS
    ):
        raise _invalid_code()

    user = await db.get(User, user_id)
    secret_row = await _get_secret_row(db, user_id)
    method: str | None = None
    if user is not None and _is_confirmed(secret_row):
        try:
            method = await _verify_factor(db, secret_row, body.code)
        except InvalidToken:
            # Undecryptable secret (e.g. key rotation): fail closed.
            await db.rollback()
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="MFA is temporarily unavailable",
            ) from None

    if method is None:
        challenge.failed_attempts += 1
        if challenge.failed_attempts >= MAX_CHALLENGE_ATTEMPTS:
            challenge.consumed_at = now
        if user is not None:
            await _audit(db, user, request, "mfa.login_failed", {"method": "unknown"})
        await db.commit()  # the attempt increment must survive the 401
        raise _invalid_code()

    challenge.consumed_at = now
    await _audit(db, user, request, "mfa.login_verified", {"method": method})
    refresh_token = await _issue_refresh_token(db, user.id, str(uuid4()))
    await db.commit()
    return TokenPair(
        access_token=create_access_token(user.id),
        refresh_token=refresh_token,
    )


# --- Enrollment (authenticated, human-only) ----------------------------------


@router.post("/enroll", response_model=MfaEnrollResponse)
async def mfa_enroll(
    request: Request,
    user: User = Depends(get_current_user),
    _human: None = Depends(require_human_principal),
    db: AsyncSession = Depends(get_db),
) -> MfaEnrollResponse:
    existing = await _get_secret_row(db, user.id)
    if _is_confirmed(existing):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="MFA is already enabled"
        )
    if existing is not None:
        # Abandoned pending enrollment: replace it, resetting the cap.
        await db.execute(
            delete(UserTotpSecret).where(UserTotpSecret.id == existing.id)
        )
    secret = generate_secret()
    db.add(
        UserTotpSecret(
            user_id=user.id, secret_encrypted=encrypt_secret(secret)
        )
    )
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="MFA is already enabled"
        ) from None
    await _audit(db, user, request, "mfa.enrollment_started")
    await db.commit()
    return MfaEnrollResponse(
        secret=secret, otpauth_uri=build_otpauth_uri(secret, email=user.email)
    )


@router.post("/confirm", response_model=MfaConfirmResponse)
async def mfa_confirm(
    body: MfaConfirmRequest,
    request: Request,
    user: User = Depends(get_current_user),
    _human: None = Depends(require_human_principal),
    db: AsyncSession = Depends(get_db),
) -> MfaConfirmResponse:
    row = await _get_secret_row(db, user.id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No pending MFA enrollment",
        )
    if row.confirmed_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="MFA is already enabled"
        )
    if row.failed_attempts >= MAX_CONFIRM_ATTEMPTS:
        await db.execute(
            delete(UserTotpSecret).where(UserTotpSecret.id == row.id)
        )
        await db.commit()
        raise _invalid_code()
    try:
        step = verify_totp(
            decrypt_secret(row.secret_encrypted),
            body.code,
            last_verified_step=row.last_verified_step,
        )
    except InvalidToken:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="MFA is temporarily unavailable",
        ) from None
    if step is None:
        row.failed_attempts += 1
        await db.commit()
        raise _invalid_code()
    row.confirmed_at = datetime.now(UTC)
    row.last_verified_step = step
    row.failed_attempts = 0
    codes = await _issue_backup_codes(db, user.id)
    await _audit(db, user, request, "mfa.enrolled")
    await db.commit()
    return MfaConfirmResponse(backup_codes=codes)


@router.get("/status", response_model=MfaStatusResponse)
async def mfa_status(
    user: User = Depends(get_current_user),
    _human: None = Depends(require_human_principal),
    db: AsyncSession = Depends(get_db),
) -> MfaStatusResponse:
    row = await _get_secret_row(db, user.id)
    remaining = await db.scalar(
        select(func.count())
        .select_from(UserMfaBackupCode)
        .where(
            UserMfaBackupCode.user_id == user.id,
            UserMfaBackupCode.used_at.is_(None),
        )
    )
    return MfaStatusResponse(
        mfa_enabled=_is_confirmed(row),
        confirmed_at=_as_utc(row.confirmed_at) if row and row.confirmed_at else None,
        backup_codes_remaining=remaining or 0,
    )


# --- Step-up management (authenticated, human-only) --------------------------


async def _require_step_up(
    db: AsyncSession, user: User, body: MfaStepUpRequest
) -> UserTotpSecret:
    """Password + current factor. Any failure is a generic 401."""
    row = await _get_secret_row(db, user.id)
    if not _is_confirmed(row):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="MFA is not enabled"
        )
    if not verify_password(body.password, user.hashed_password):
        raise _invalid_code()
    try:
        method = await _verify_factor(db, row, body.code)
    except InvalidToken:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="MFA is temporarily unavailable",
        ) from None
    if method is None:
        raise _invalid_code()
    return row


@router.post("/disable")
async def mfa_disable(
    body: MfaStepUpRequest,
    request: Request,
    user: User = Depends(get_current_user),
    _human: None = Depends(require_human_principal),
    db: AsyncSession = Depends(get_db),
):
    row = await _require_step_up(db, user, body)
    await db.execute(
        delete(UserTotpSecret).where(UserTotpSecret.id == row.id)
    )
    await db.execute(
        delete(UserMfaBackupCode).where(UserMfaBackupCode.user_id == user.id)
    )
    await _audit(db, user, request, "mfa.disabled")
    await db.commit()
    return {"mfa_enabled": False}


@router.post(
    "/backup-codes/regenerate", response_model=MfaBackupCodesResponse
)
async def mfa_regenerate_backup_codes(
    body: MfaStepUpRequest,
    request: Request,
    user: User = Depends(get_current_user),
    _human: None = Depends(require_human_principal),
    db: AsyncSession = Depends(get_db),
) -> MfaBackupCodesResponse:
    await _require_step_up(db, user, body)
    await db.execute(
        delete(UserMfaBackupCode).where(UserMfaBackupCode.user_id == user.id)
    )
    codes = await _issue_backup_codes(db, user.id)
    await _audit(db, user, request, "mfa.backup_codes_regenerated")
    await db.commit()
    return MfaBackupCodesResponse(backup_codes=codes)
