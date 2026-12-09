"""Password hashing (bcrypt), JWT access/refresh tokens, API key helpers."""
import hashlib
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
def _create_token(user_id: int, token_type: str, expires_delta: timedelta) -> str:
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "type": token_type,
        "iat": now,
        "exp": now + expires_delta,
    }
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def create_access_token(user_id: int) -> str:
    return _create_token(
        user_id, "access", timedelta(minutes=settings.access_token_expire_minutes)
    )


def create_refresh_token(user_id: int) -> str:
    return _create_token(
        user_id, "refresh", timedelta(days=settings.refresh_token_expire_days)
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
