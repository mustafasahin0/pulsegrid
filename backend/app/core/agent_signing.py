"""HMAC-SHA256 signing for probe agents (signed data-plane auth).

Signed agents authenticate ``/me/*`` requests with a per-agent HMAC
signing secret instead of the legacy ``X-Agent-Token`` bearer. The
secret is delivered exactly once — at enrollment or key rotation —
and never sent over the wire again; requests carry only a signature
over a canonical request description plus a timestamp and a nonce.

Why HMAC, not a keypair: the shipped agent client
(``tools/pulsegrid_agent.py``) is stdlib-only (Python 3.9+), and
``hmac``/``hashlib`` are stdlib on both sides. The trade-off is that
a verification key must be *usable* server-side, so it cannot be
hashed at rest (unlike tokens) — it is Fernet-encrypted with
``settings.mfa_fernet_key``, the same at-rest posture as TOTP
secrets (``app/core/totp.py``) and channel secrets
(``app/core/channel_secrets.py``). DB-only compromise does not yield
signing secrets; the Fernet key is the blast-radius boundary.

Canonical string (domain-separated, newline-joined, UTF-8)::

    pulsegrid-agent-v1
    {METHOD}                # uppercase, as received
    {PATH}                  # request.url.path + ("?" + query_string if present)
    {TIMESTAMP}             # raw header value
    {NONCE}                 # raw header value
    {sha256_hex(RAW_BODY)}  # exact request bytes; empty body for GET

Raw-body hashing is load-bearing: re-serializing parsed JSON would
make verification depend on Pydantic's normalization of
datetimes/nulls. Callers must hash the exact bytes sent/received.

Enrollment tokens and nonces, by contrast, are equality-lookup
secrets the server only has to match, so they are stored as SHA-256
hex only (never raw).
"""
import hashlib
import hmac
import secrets

from cryptography.fernet import Fernet

from app.core.config import settings

#: Domain-separation prefix for the canonical request string.
CANONICAL_VERSION = "pulsegrid-agent-v1"

#: Signature header value prefix: ``hmac-sha256=<64 lowercase hex>``.
SIGNATURE_PREFIX = "hmac-sha256="

#: Enrollment token prefix; the remainder is ``secrets.token_urlsafe(32)``.
ENROLLMENT_TOKEN_PREFIX = "pg_agent_enroll_"


def generate_signing_secret() -> str:
    """Generate a fresh HMAC signing secret (show-once, opaque)."""
    return secrets.token_urlsafe(32)


def generate_key_id() -> str:
    """Generate a fresh signing-key identifier (selects current vs grace key)."""
    return secrets.token_urlsafe(12)


def secret_prefix(secret: str) -> str:
    """Non-secret display hint for a signing secret (first chars only)."""
    return secret[:12]


def generate_enrollment_token() -> str:
    """Generate a one-time enrollment token (show-once; store only its hash)."""
    return f"{ENROLLMENT_TOKEN_PREFIX}{secrets.token_urlsafe(32)}"


def hash_enrollment_token(token: str) -> str:
    """SHA-256 hex of an enrollment token — the only form stored at rest."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_nonce(nonce: str) -> str:
    """SHA-256 hex of a request nonce — the raw nonce is never stored."""
    return hashlib.sha256(nonce.encode("utf-8")).hexdigest()


def encrypt_signing_secret(plain: str) -> str:
    """Fernet-encrypt a signing secret for storage (``mfa_fernet_key``)."""
    return Fernet(settings.mfa_fernet_key).encrypt(plain.encode("utf-8")).decode("ascii")


def decrypt_signing_secret(ciphertext: str) -> str:
    """Decrypt a stored signing secret; raises ``InvalidToken`` on bad key/ciphertext."""
    return Fernet(settings.mfa_fernet_key).decrypt(ciphertext.encode("ascii")).decode(
        "utf-8"
    )


def canonical_request_string(
    method: str, target: str, timestamp: str, nonce: str, body: bytes
) -> str:
    """The exact string signed by ``sign_request`` (see module docstring)."""
    return "\n".join(
        [
            CANONICAL_VERSION,
            method.upper(),
            target,
            timestamp,
            nonce,
            hashlib.sha256(body).hexdigest(),
        ]
    )


def sign_request(secret: str, canonical: str) -> str:
    """HMAC-SHA256 signature over *canonical*, formatted ``hmac-sha256=<hex>``."""
    digest = hmac.new(
        secret.encode("utf-8"), canonical.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return f"{SIGNATURE_PREFIX}{digest}"


def verify_request_signature(secret: str, canonical: str, presented: str) -> bool:
    """Constant-time check of a presented signature; False on any malformation.

    Never raises: ``compare_digest`` is type-sensitive and a malformed
    header (missing prefix, non-hex, wrong length) is simply a bad
    signature, not an error (mirrors ``app.core.stripe_client``).
    """
    if not isinstance(presented, str) or not presented.startswith(SIGNATURE_PREFIX):
        return False
    expected = hmac.new(
        secret.encode("utf-8"), canonical.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    try:
        return hmac.compare_digest(expected, presented[len(SIGNATURE_PREFIX) :])
    except (TypeError, ValueError):
        return False
