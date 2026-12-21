"""OIDC SSO service layer: discovery, JWKS, PKCE, id_token verification.

Pure service code — no FastAPI imports. All IdP fetches go through
``app.core.ssrf.pin_http_url`` at connect time (DNS re-validated and
pinned, ``Host`` header + TLS SNI restored), never follow redirects, and
are bounded in size. Errors are fixed-string reasons, never
``str(exc)`` or URLs, so callers can safely surface them in audit rows
and responses.

Client secrets and PKCE verifiers are Fernet-encrypted at rest with
``settings.mfa_fernet_key`` — the same key pattern as
``app/core/totp.py``. That coupling is deliberate for this slice:
rotating ``MFA_ENCRYPTION_KEY`` makes both TOTP enrollments and OIDC
client secrets undecryptable (fail closed). States, nonces, and link
tokens are stored only as SHA-256 hexdigests.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import logging
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlparse

import httpx
import jwt
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.asymmetric.rsa import (
    RSAPublicKey,
    RSAPublicNumbers,
)

from app.core import ssrf
from app.core.config import settings

logger = logging.getLogger(__name__)

MAX_BODY_BYTES = 256 * 1024
ID_TOKEN_LEEWAY_SECONDS = 30


# --- Errors (fixed-string reasons only) ---------------------------------------


class OidcError(Exception):
    """Base class; ``reason`` is a closed, log/audit-safe enum string."""


class DiscoveryError(OidcError):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class JwksError(OidcError):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class TokenExchangeError(OidcError):
    def __init__(self, reason: str = "token_exchange_failed") -> None:
        super().__init__(reason)
        self.reason = reason


class IdTokenError(OidcError):
    def __init__(self, reason: str = "id_token_invalid") -> None:
        super().__init__(reason)
        self.reason = reason


# --- Generation / hashing ------------------------------------------------------


def hash_token(value: str) -> str:
    """SHA-256 hexdigest — the only form of state/nonce/link token stored."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def new_state() -> str:
    return secrets.token_urlsafe(32)


def new_nonce() -> str:
    return secrets.token_urlsafe(32)


def new_pkce_verifier() -> str:
    return secrets.token_urlsafe(64)


def pkce_challenge(verifier: str) -> str:
    """S256 challenge: base64url(SHA-256(verifier)) without padding."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def new_link_token() -> str:
    return secrets.token_urlsafe(32)


def normalize_issuer_url(url: str) -> str:
    """Issuer comparison normalization: strip exactly one trailing slash.

    Applied to both sides of the discovery ``issuer`` check so a stored
    ``https://idp.example/`` and a discovery document's
    ``https://idp.example`` (or vice versa) compare equal, while any
    other difference still fails.
    """
    if url.endswith("/"):
        return url[:-1]
    return url


# --- Encryption at rest ---------------------------------------------------------


def _encrypt(plain: str) -> str:
    return Fernet(settings.mfa_fernet_key).encrypt(plain.encode("utf-8")).decode("ascii")


def _decrypt(ciphertext: str) -> str:
    return Fernet(settings.mfa_fernet_key).decrypt(ciphertext.encode("ascii")).decode("utf-8")


def encrypt_client_secret(plain: str) -> str:
    return _encrypt(plain)


def decrypt_client_secret(ciphertext: str) -> str:
    """Raises ``InvalidToken`` on failure — callers must fail closed."""
    return _decrypt(ciphertext)


def encrypt_pkce_verifier(plain: str) -> str:
    return _encrypt(plain)


def decrypt_pkce_verifier(ciphertext: str) -> str:
    """Raises ``InvalidToken`` on failure — callers must fail closed."""
    return _decrypt(ciphertext)


# --- Save-time issuer validation -------------------------------------------------


def validate_issuer_url(url: str) -> None:
    """Save-time validation for a provider ``issuer_url``.

    https-only unconditionally — the explicit scheme check runs *before*
    ``ssrf.validate_http_url`` because that helper returns early under
    ``SSRF_ALLOW_PRIVATE_TARGETS``, and that monitor opt-in must never
    weaken IdP trust. Raises ``ValueError``.
    """
    if urlparse(url or "").scheme.lower() != "https":
        raise ValueError("issuer_url must use https://")
    try:
        ssrf.validate_http_url(url, schemes=("https",))
    except ssrf.SSRFBlocked as exc:
        raise ValueError("issuer_url failed SSRF validation") from exc


# --- HTTP seam (tests substitute a MockTransport via monkeypatch) ----------------


def _make_client(timeout: float) -> httpx.AsyncClient:
    """Single outbound seam for every IdP fetch.

    A factory rather than an inline ``httpx.AsyncClient(...)`` so tests
    can substitute a transport without opening a socket — the same
    convention as ``app.core.agent_triage._make_llm_client`` and
    ``app.core.remediation._make_client``. Redirects are never followed:
    a 3xx from an IdP endpoint is a failure, not a hop to an unvalidated
    destination.
    """
    return httpx.AsyncClient(
        timeout=max(1.0, float(timeout)), follow_redirects=False
    )


async def _pinned_request(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    data: dict[str, str] | None = None,
    auth: tuple[str, str] | None = None,
) -> tuple[int, bytes]:
    """One pinned, bounded, redirect-free request. Returns (status, body).

    Raises ``DiscoveryError``/``JwksError``/``TokenExchangeError`` are the
    callers' job; this raises ``ssrf.SSRFBlocked`` and ``httpx`` errors
    and callers map them by exception type only.
    """
    pinned_url, host_header, sni_hostname = await ssrf.pin_http_url(url)
    req_headers: dict[str, str] = dict(headers or {})
    if host_header is not None:
        req_headers["Host"] = host_header
    async with _make_client(settings.oidc_http_timeout_seconds) as client:
        request = client.build_request(
            method,
            pinned_url,
            headers=req_headers,
            data=data,
            extensions={"sni_hostname": sni_hostname} if sni_hostname else None,
        )
        # ``auth`` is applied at send time, not build time.
        response = await client.send(
            request, stream=True, follow_redirects=False, auth=auth
        )
        try:
            if response.status_code != 200:
                return response.status_code, b""
            chunks: list[bytes] = []
            total = 0
            async for chunk in response.aiter_bytes():
                total += len(chunk)
                if total > MAX_BODY_BYTES:
                    raise OidcError("response_too_large")
                chunks.append(chunk)
            return response.status_code, b"".join(chunks)
        finally:
            await response.aclose()


def _parse_json_body(body: bytes) -> dict[str, Any] | None:
    try:
        parsed = json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    return parsed if isinstance(parsed, dict) else None


# --- Discovery --------------------------------------------------------------------


@dataclass(frozen=True)
class DiscoveryDocument:
    issuer: str
    authorization_endpoint: str
    token_endpoint: str
    jwks_uri: str
    token_endpoint_auth_methods: tuple[str, ...]


def validate_discovery(doc: dict[str, Any], issuer_url: str) -> DiscoveryDocument:
    """Validate a discovery document against the configured issuer.

    Raises ``DiscoveryError("invalid_discovery")`` on any mismatch —
    including a non-https endpoint or a missing capability. The issuer
    must equal the configured URL after one trailing-slash normalization
    on both sides (see :func:`normalize_issuer_url`).
    """
    def _invalid() -> DiscoveryError:
        return DiscoveryError("invalid_discovery")

    if normalize_issuer_url(str(doc.get("issuer") or "")) != normalize_issuer_url(issuer_url):
        raise _invalid()
    endpoints: dict[str, str] = {}
    for key in ("authorization_endpoint", "token_endpoint", "jwks_uri"):
        value = doc.get(key)
        if not isinstance(value, str) or not value:
            raise _invalid()
        if urlparse(value).scheme.lower() != "https":
            raise _invalid()
        endpoints[key] = value
    response_types = doc.get("response_types_supported")
    if not isinstance(response_types, list) or "code" not in response_types:
        raise _invalid()
    grant_types = doc.get("grant_types_supported")
    if isinstance(grant_types, list) and "authorization_code" not in grant_types:
        raise _invalid()
    scopes_supported = doc.get("scopes_supported")
    if isinstance(scopes_supported, list) and "openid" not in scopes_supported:
        raise _invalid()
    auth_methods = doc.get("token_endpoint_auth_methods_supported")
    if isinstance(auth_methods, list) and not (
        "client_secret_basic" in auth_methods or "client_secret_post" in auth_methods
    ):
        raise _invalid()
    return DiscoveryDocument(
        issuer=str(doc["issuer"]),
        authorization_endpoint=endpoints["authorization_endpoint"],
        token_endpoint=endpoints["token_endpoint"],
        jwks_uri=endpoints["jwks_uri"],
        token_endpoint_auth_methods=(
            tuple(auth_methods) if isinstance(auth_methods, list) else ()
        ),
    )


_DISCOVERY_CACHE: dict[str, tuple[datetime, DiscoveryDocument]] = {}
_DISCOVERY_CACHE_LOCK = asyncio.Lock()


def clear_discovery_cache() -> None:
    """Test/maintenance hook: drop all cached discovery documents."""
    _DISCOVERY_CACHE.clear()


async def fetch_discovery(issuer_url: str, *, force: bool = False) -> DiscoveryDocument:
    """Fetch (or return a fresh cached) discovery document for an issuer.

    Fail-open cache: an expired or corrupt entry is refetched. Transport,
    SSRF, and size failures raise ``DiscoveryError`` with a fixed reason.
    """
    now = datetime.now(UTC)
    if not force:
        async with _DISCOVERY_CACHE_LOCK:
            entry = _DISCOVERY_CACHE.get(issuer_url)
            if entry is not None:
                expires_at, cached = entry
                if expires_at > now:
                    return cached
                _DISCOVERY_CACHE.pop(issuer_url, None)
    try:
        status, body = await _pinned_request(
            "GET", f"{normalize_issuer_url(issuer_url)}/.well-known/openid-configuration",
            headers={"Accept": "application/json"},
        )
    except ssrf.SSRFBlocked as exc:
        logger.warning("OIDC discovery blocked by SSRF guard: %s", type(exc).__name__)
        raise DiscoveryError("ssrf_blocked") from exc
    except OidcError:
        raise DiscoveryError("discovery_unreachable") from None
    except Exception as exc:  # noqa: BLE001 — fixed reason, type-only log
        logger.warning("OIDC discovery fetch failed: %s", type(exc).__name__)
        raise DiscoveryError("discovery_unreachable") from exc
    if status != 200:
        raise DiscoveryError("discovery_unreachable")
    doc = _parse_json_body(body)
    if doc is None:
        raise DiscoveryError("invalid_discovery")
    validated = validate_discovery(doc, issuer_url)
    ttl = max(1, int(settings.oidc_discovery_cache_ttl_seconds))
    async with _DISCOVERY_CACHE_LOCK:
        _DISCOVERY_CACHE[issuer_url] = (
            now + timedelta(seconds=ttl),
            validated,
        )
    return validated


# --- JWKS -------------------------------------------------------------------------


def _b64url_decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def key_from_jwk(jwk: dict[str, Any]) -> RSAPublicKey:
    """Build an RSA verification key from a JWKS entry (RSA ``n``/``e`` only)."""
    if jwk.get("kty") != "RSA":
        raise JwksError("jwks_invalid")
    n_b64, e_b64 = jwk.get("n"), jwk.get("e")
    if not isinstance(n_b64, str) or not isinstance(e_b64, str):
        raise JwksError("jwks_invalid")
    try:
        numbers = RSAPublicNumbers(
            e=int.from_bytes(_b64url_decode(e_b64), "big"),
            n=int.from_bytes(_b64url_decode(n_b64), "big"),
        )
    except Exception as exc:  # noqa: BLE001 — malformed base64/ints are invalid keys
        raise JwksError("jwks_invalid") from exc
    return numbers.public_key()


async def fetch_jwks(jwks_uri: str) -> list[dict[str, Any]]:
    """Fetch and structurally validate a JWKS document (no cache)."""
    try:
        status, body = await _pinned_request(
            "GET", jwks_uri, headers={"Accept": "application/json"}
        )
    except ssrf.SSRFBlocked as exc:
        logger.warning("OIDC JWKS fetch blocked by SSRF guard: %s", type(exc).__name__)
        raise JwksError("ssrf_blocked") from exc
    except OidcError:
        raise JwksError("jwks_unreachable") from None
    except Exception as exc:  # noqa: BLE001 — fixed reason, type-only log
        logger.warning("OIDC JWKS fetch failed: %s", type(exc).__name__)
        raise JwksError("jwks_unreachable") from exc
    if status != 200:
        raise JwksError("jwks_unreachable")
    doc = _parse_json_body(body)
    if doc is None or not isinstance(doc.get("keys"), list):
        raise JwksError("jwks_invalid")
    return [key for key in doc["keys"] if isinstance(key, dict)]


def _key_for_kid(keys: list[dict[str, Any]], kid: str) -> RSAPublicKey | None:
    for jwk in keys:
        if jwk.get("kid") == kid and jwk.get("kty") == "RSA":
            try:
                return key_from_jwk(jwk)
            except JwksError:
                continue
    return None


# --- id_token verification ----------------------------------------------------------


async def verify_id_token_for_discovery(
    token: str,
    discovery: DiscoveryDocument,
    *,
    client_id: str,
    expected_issuer: str,
    expected_nonce_hash: str,
) -> dict[str, Any]:
    """Verify an ``id_token`` against a discovery document's JWKS URI."""
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise IdTokenError() from exc
    if header.get("alg") != "RS256":
        raise IdTokenError()
    kid = header.get("kid")
    if not isinstance(kid, str) or not kid:
        raise IdTokenError()
    try:
        keys = await fetch_jwks(discovery.jwks_uri)
        key = _key_for_kid(keys, kid)
        if key is None:
            # Key rotation: refetch once, then fail.
            keys = await fetch_jwks(discovery.jwks_uri)
            key = _key_for_kid(keys, kid)
        if key is None:
            raise IdTokenError()
        claims = jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            audience=client_id,
            issuer=expected_issuer,
            leeway=ID_TOKEN_LEEWAY_SECONDS,
            options={
                "require": ["exp", "iat", "aud", "iss", "sub"],
                "verify_signature": True,
            },
        )
    except IdTokenError:
        raise
    except Exception as exc:  # noqa: BLE001 — fixed reason, type-only log
        logger.warning("OIDC id_token verification failed: %s", type(exc).__name__)
        raise IdTokenError() from exc
    nonce = claims.get("nonce")
    if not isinstance(nonce, str) or not hmac.compare_digest(
        hash_token(nonce), expected_nonce_hash
    ):
        raise IdTokenError()
    return claims


# --- Token exchange ------------------------------------------------------------------


async def exchange_code(
    discovery: DiscoveryDocument,
    *,
    code: str,
    code_verifier: str,
    redirect_uri: str,
    client_id: str,
    client_secret: str,
) -> str:
    """Exchange an authorization code for an ``id_token`` (RS256 IdP side).

    ``client_secret_basic`` is preferred; ``client_secret_post`` is used
    when discovery advertises only that. Any ``access_token`` /
    ``refresh_token`` in the response is discarded — PulseGrid sessions
    are minted server-side only. Raises ``TokenExchangeError`` on every
    failure mode.
    """
    data: dict[str, str] = {
        "grant_type": "authorization_code",
        "code": code,
        "code_verifier": code_verifier,
        "redirect_uri": redirect_uri,
        "client_id": client_id,
    }
    auth: tuple[str, str] | None = None
    methods = discovery.token_endpoint_auth_methods
    if methods and "client_secret_basic" not in methods and "client_secret_post" in methods:
        data["client_secret"] = client_secret
    else:
        auth = (client_id, client_secret)
    try:
        status, body = await _pinned_request(
            "POST",
            discovery.token_endpoint,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data=data,
            auth=auth,
        )
    except ssrf.SSRFBlocked as exc:
        logger.warning("OIDC token exchange blocked by SSRF guard: %s", type(exc).__name__)
        raise TokenExchangeError() from exc
    except OidcError:
        raise TokenExchangeError() from None
    except Exception as exc:  # noqa: BLE001 — fixed reason, type-only log
        logger.warning("OIDC token exchange failed: %s", type(exc).__name__)
        raise TokenExchangeError() from exc
    if status != 200:
        raise TokenExchangeError()
    doc = _parse_json_body(body)
    if doc is None or not isinstance(doc.get("id_token"), str) or not doc["id_token"]:
        raise TokenExchangeError()
    return doc["id_token"]


__all__ = [
    "DiscoveryDocument",
    "DiscoveryError",
    "IdTokenError",
    "JwksError",
    "OidcError",
    "TokenExchangeError",
    "clear_discovery_cache",
    "decrypt_client_secret",
    "decrypt_pkce_verifier",
    "encrypt_client_secret",
    "encrypt_pkce_verifier",
    "exchange_code",
    "fetch_discovery",
    "fetch_jwks",
    "hash_token",
    "key_from_jwk",
    "new_link_token",
    "new_nonce",
    "new_pkce_verifier",
    "new_state",
    "normalize_issuer_url",
    "pkce_challenge",
    "validate_discovery",
    "validate_issuer_url",
    "verify_id_token_for_discovery",
]
