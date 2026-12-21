"""TOTP (RFC 6238) and backup-code primitives for MFA.

Stdlib-only for the algorithm — no ``pyotp`` dependency. The secret is
encrypted at rest with Fernet (``settings.mfa_fernet_key``); backup codes
are stored only as SHA-256 digests, mirroring the invite/API-key token
pattern in :mod:`app.core.security`. Codes and secrets must never be
logged or written into audit metadata.
"""
import base64
import hashlib
import hmac
import secrets
import struct
from datetime import UTC, datetime
from urllib.parse import quote

from cryptography.fernet import Fernet

from app.core.config import settings

#: Attempt caps and challenge lifetime — single source of truth for the
#: MFA handlers and the ``MfaLoginChallenge`` row expiry.
MAX_CONFIRM_ATTEMPTS = 5
MAX_CHALLENGE_ATTEMPTS = 5
CHALLENGE_TTL_MINUTES = 5

_DEFAULT_STEP_SECONDS = 30
_DEFAULT_DIGITS = 6

# Unambiguous alphabet: no 0/O, 1/I/L so codes survive hand transcription.
_BACKUP_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def generate_secret() -> str:
    """20 random bytes, base32-encoded without padding (32 chars)."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _step_for(at: datetime, step: int) -> int:
    if at.tzinfo is None:
        at = at.replace(tzinfo=UTC)
    return int(at.timestamp()) // step


def totp_code(
    secret: str,
    *,
    at: datetime | None = None,
    step: int = _DEFAULT_STEP_SECONDS,
    digits: int = _DEFAULT_DIGITS,
) -> str:
    """RFC 6238 HMAC-SHA1 code for ``secret`` at ``at`` (default: now)."""
    now = at if at is not None else datetime.now(UTC)
    counter = _step_for(now, step)
    key = base64.b32decode(secret.upper() + "=" * (-len(secret) % 8))
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(binary % (10**digits)).zfill(digits)


def verify_totp(
    secret: str,
    code: str,
    *,
    now: datetime | None = None,
    window: int = 1,
    last_verified_step: int | None = None,
) -> int | None:
    """Return the matched time step, or ``None`` if no step matches.

    Accepts the current step +/- ``window`` using constant-time
    comparison. Non-6-digit / non-numeric input returns ``None``.
    ``last_verified_step`` is the replay guard: a match at a step ``<=``
    that value is rejected even inside the window, so a code cannot be
    replayed within its validity window.
    """
    if not isinstance(code, str) or len(code) != 6 or not code.isdigit():
        return None
    now = now if now is not None else datetime.now(UTC)
    current = _step_for(now, _DEFAULT_STEP_SECONDS)
    for candidate in range(current - window, current + window + 1):
        if last_verified_step is not None and candidate <= last_verified_step:
            continue
        expected = totp_code(secret, at=datetime.fromtimestamp(candidate * _DEFAULT_STEP_SECONDS, tz=UTC))
        if hmac.compare_digest(expected, code):
            return candidate
    return None


def build_otpauth_uri(secret: str, *, email: str) -> str:
    """Authenticator-app URI for enrollment (show once, at enroll only)."""
    account = quote(email, safe="")
    return (
        f"otpauth://totp/PulseGrid:{account}"
        f"?issuer=PulseGrid&secret={secret}&digits=6&period=30&algorithm=SHA1"
    )


# --- Backup codes ------------------------------------------------------------


def generate_backup_codes(count: int = 10) -> list[str]:
    """``XXXX-XXXX`` recovery codes from the unambiguous alphabet."""
    return [
        "-".join(
            (
                "".join(secrets.choice(_BACKUP_ALPHABET) for _ in range(4)),
                "".join(secrets.choice(_BACKUP_ALPHABET) for _ in range(4)),
            )
        )
        for _ in range(count)
    ]


def normalize_backup_code(value: str) -> str:
    """Strip hyphens/whitespace and uppercase, for hashing/comparison."""
    return "".join(value.split()).replace("-", "").upper()


def hash_backup_code(normalized: str) -> str:
    """SHA-256 hexdigest of a normalized backup code.

    Backup codes are 256-bit-equivalent random values, not human-chosen
    secrets, so a fast digest suffices (same rationale as
    ``hash_invite_token`` in ``security.py``).
    """
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


# --- Encryption at rest ------------------------------------------------------


def encrypt_secret(plain: str) -> str:
    return Fernet(settings.mfa_fernet_key).encrypt(plain.encode("utf-8")).decode("ascii")


def decrypt_secret(ciphertext: str) -> str:
    """Decrypt a stored TOTP secret. Raises ``InvalidToken`` on failure.

    Callers must fail closed (401/503) — never fall back to a plaintext
    comparison when decryption fails.
    """
    return Fernet(settings.mfa_fernet_key).decrypt(ciphertext.encode("ascii")).decode("utf-8")


__all__ = [
    "CHALLENGE_TTL_MINUTES",
    "MAX_CHALLENGE_ATTEMPTS",
    "MAX_CONFIRM_ATTEMPTS",
    "build_otpauth_uri",
    "decrypt_secret",
    "encrypt_secret",
    "generate_backup_codes",
    "generate_secret",
    "hash_backup_code",
    "normalize_backup_code",
    "totp_code",
    "verify_totp",
]

