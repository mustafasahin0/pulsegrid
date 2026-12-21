"""Password hashing (bcrypt), JWT access/refresh tokens, API key helpers."""
import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import bcrypt
import jwt

from app.core.config import settings

ALGORITHM = "HS256"


# --- Passwords ---------------------------------------------------------------
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"), hashed_password.encode("utf-8")
        )
    except ValueError:
        return False


# --- JWT ----------------------------------------------------------------------
def _create_token(
    user_id: int, token_type: str, expires_delta: timedelta, jti: str | None = None
) -> tuple[str, datetime]:
    """Encode a JWT and return ``(token, expires_at)``.

    ``expires_at`` is returned alongside the token so a caller that persists
    server-side state *about* the token (the ``refresh_tokens`` rotation row,
    issue #116) can store the token's own ``exp`` from the same clock reading
    instead of re-deriving one a few microseconds later.
    """
    now = datetime.now(UTC)
    expires_at = now + expires_delta
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "type": token_type,
        "iat": now,
        "exp": expires_at,
    }
    if jti is not None:
        payload["jti"] = jti
    token = jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)
    return token, expires_at


def create_access_token(user_id: int) -> str:
    token, _ = _create_token(
        user_id, "access", timedelta(minutes=settings.access_token_expire_minutes)
    )
    return token


def create_refresh_token(user_id: int, jti: str) -> tuple[str, datetime]:
    """Mint a refresh token bound to the server-side rotation record ``jti``.

    ``jti`` is required, not optional (issue #116): a refresh token without
    one has no identity the server can spend, so nothing could mark it
    consumed and a stolen token stayed replayable for its whole 7-day window.
    It is also what makes two tokens minted for the same user in the same
    second distinct — ``iat``/``exp`` only have second granularity, so without
    a random ``jti`` those tokens were byte-identical.
    """
    return _create_token(
        user_id, "refresh", timedelta(days=settings.refresh_token_expire_days), jti=jti
    )


def create_mfa_challenge_token(user_id: int, jti: str) -> tuple[str, datetime]:
    """Short-lived challenge token for the two-step MFA login.

    Carries only ``jti``/``sub``/``type``/``exp``; the server-side
    ``MfaLoginChallenge`` row enforces single-use and the attempt cap.
    """
    return _create_token(
        user_id,
        "mfa_challenge",
        timedelta(minutes=settings.mfa_challenge_expire_minutes),
        jti=jti,
    )


def decode_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT. Raises jwt.PyJWTError on failure."""
    return jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])


# --- API keys -----------------------------------------------------------------
API_KEY_PREFIX = "pg_live_"


def generate_api_key() -> str:
    """Generate an org-scoped API key (display once; store the hash)."""
    return f"{API_KEY_PREFIX}{secrets.token_urlsafe(32)}"


def hash_api_key(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


# --- Probe agent tokens (V16.1) -------------------------------------------------
AGENT_TOKEN_PREFIX = "pg_agent_"


def generate_probe_agent_token() -> str:
    """Generate a probe-agent token (display once; store the hash)."""
    return f"{AGENT_TOKEN_PREFIX}{secrets.token_urlsafe(32)}"


def hash_probe_agent_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# --- Invite, status-confirmation & unsubscribe tokens (#403, #418) ---------------
#: Both are *equality-lookup* bearer secrets in the same class as the API key
#: and probe-agent token above: the database only ever has to answer "does
#: this presented token belong to that row?", never "what is that row's
#: token?". Storing the digest instead of the value keeps every read path to
#: the database — a replica, a ``pg_dump`` backup, a leaked read-only
#: credential, any future surface that serialises rows — from handing out a
#: replayable credential. That is the rationale ``RefreshToken`` already
#: documents for storing the JWT's ``jti`` and deliberately never the token
#: string itself.
#:
#: The plaintext is generated once by the caller (``secrets.token_urlsafe(32)``)
#: and travels only to the person it was issued to — the invite creation
#: response, or the double-opt-in confirmation email. It is never read back
#: off the row, so ``send_subscription_confirmation`` takes it as an argument
#: rather than rebuilding the link from ``StatusSubscriber.confirm_token``.
#:
#: SHA-256 is the right primitive here and not a password hash: these are
#: 256-bit random tokens, not human-chosen secrets, so there is nothing to
#: brute-force and no need for a slow KDF. A digest also fits the existing
#: ``String(64)`` columns exactly, which is why #403 needed no schema change.
def hash_invite_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_confirmation_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_unsubscribe_token(token: str) -> str:
    """Digest of a status-subscriber unsubscribe token (issue #418).

    Same equality-lookup rationale as the invite/confirmation helpers
    above: the plaintext travels only in the unsubscribe link printed in
    an incident email, and the row stores this digest. #418 extends the
    #403 rule to the one token family #403 left behind.
    """
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# --- Metrics scrape token (issue #94) ------------------------------------------
#: The only auth scheme the Prometheus endpoint accepts for its scrape
#: secret. Bearer only, and header only: a query-string token would persist
#: in nginx/uvicorn access logs and proxy history — the same reason issue
#: #79 keeps credentials out of URLs.
METRICS_AUTH_SCHEME = "bearer"


def metrics_token_configured() -> bool:
    """True when a ``METRICS_TOKEN`` scrape secret is configured.

    Callers must fail *closed* on False: with no secret configured the
    metrics endpoint is disabled, never anonymous (issue #94).
    """
    return bool(settings.metrics_token.strip())


def verify_metrics_token(authorization: str | None) -> bool:
    """Validate an ``Authorization: Bearer <METRICS_TOKEN>`` header.

    The comparison is constant-time so a wrong token cannot be recovered by
    timing responses. Returns False for a missing header, a non-Bearer
    scheme, an empty credential, a non-ASCII credential, and for an
    unconfigured secret.
    """
    expected = settings.metrics_token.strip()
    if not expected or not authorization:
        return False
    scheme, _, presented = authorization.partition(" ")
    if scheme.strip().lower() != METRICS_AUTH_SCHEME:
        return False
    presented = presented.strip()
    if not presented:
        return False
    # Compare UTF-8 *bytes*, not str: h11 accepts obs-text (0x80-0xFF) in
    # header field values and Starlette decodes header values as latin-1, so a
    # raw non-ASCII credential reaches this function as a str that
    # `hmac.compare_digest` rejects with TypeError — an unhandled 500 (plus a
    # logged traceback) for any anonymous client willing to send one byte.
    # Encoding both sides keeps the comparison total.
    return hmac.compare_digest(presented.encode("utf-8"), expected.encode("utf-8"))
