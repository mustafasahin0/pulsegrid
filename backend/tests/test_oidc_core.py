"""Unit tests for ``app.core.oidc``: PKCE/hashing, issuer validation,
discovery + JWKS + id_token verification, and the token exchange.

IdP fetches are served by an ``httpx.MockTransport`` injected through the
``_make_client`` seam; the test environment opts out of the SSRF guard
(``SSRF_ALLOW_PRIVATE_TARGETS=true`` in conftest), so ``pin_http_url``
returns issuer URLs unchanged and handlers can match on them directly.
"""

import base64
import hashlib
import json
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs

import httpx
import jwt
import pytest
from cryptography.fernet import InvalidToken
from cryptography.hazmat.primitives.asymmetric import rsa

from app.core import oidc as oidc_core
from app.core.oidc import (
    DiscoveryDocument,
    DiscoveryError,
    IdTokenError,
    JwksError,
    TokenExchangeError,
)

ISSUER = "https://idp.example"
CLIENT_ID = "pulsegrid-client"
KID = "test-key-1"


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _make_keypair():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    numbers = private_key.public_key().public_numbers()
    jwk = {
        "kty": "RSA",
        "kid": KID,
        "n": _b64url(numbers.n.to_bytes((numbers.n.bit_length() + 7) // 8, "big")),
        "e": _b64url(numbers.e.to_bytes((numbers.e.bit_length() + 7) // 8, "big")),
    }
    return private_key, jwk


def _discovery_doc(**overrides):
    doc = {
        "issuer": ISSUER,
        "authorization_endpoint": f"{ISSUER}/authorize",
        "token_endpoint": f"{ISSUER}/token",
        "jwks_uri": f"{ISSUER}/jwks.json",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code"],
        "scopes_supported": ["openid", "email", "profile"],
        "token_endpoint_auth_methods_supported": ["client_secret_basic"],
    }
    doc.update(overrides)
    return doc


def _discovery(**overrides):
    return DiscoveryDocument(
        issuer=ISSUER,
        authorization_endpoint=f"{ISSUER}/authorize",
        token_endpoint=f"{ISSUER}/token",
        jwks_uri=f"{ISSUER}/jwks.json",
        token_endpoint_auth_methods=tuple(overrides.get("auth_methods", ("client_secret_basic",))),
    )


def _install_transport(monkeypatch, handler):
    def _make_client(timeout: float):
        return httpx.AsyncClient(
            timeout=max(1.0, float(timeout)),
            follow_redirects=False,
            transport=httpx.MockTransport(handler),
        )

    monkeypatch.setattr(oidc_core, "_make_client", _make_client)


@pytest.fixture(autouse=True)
def _clear_cache():
    oidc_core.clear_discovery_cache()
    yield
    oidc_core.clear_discovery_cache()


# --- Generation / hashing / PKCE -------------------------------------------------


def test_pkce_challenge_known_vector():
    # SHA-256 of the verifier, base64url without padding (RFC 7636 §4.2).
    verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
    assert oidc_core.pkce_challenge(verifier) == "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


def test_pkce_challenge_matches_manual_sha256():
    verifier = oidc_core.new_pkce_verifier()
    expected = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
    assert oidc_core.pkce_challenge(verifier) == expected


def test_generated_tokens_are_unique_and_url_safe():
    values = {oidc_core.new_state(), oidc_core.new_nonce(), oidc_core.new_link_token()}
    assert len(values) == 3
    for value in values:
        assert value and "+" not in value and "/" not in value and "=" not in value


def test_hash_token_is_sha256_hexdigest():
    assert oidc_core.hash_token("abc") == hashlib.sha256(b"abc").hexdigest()
    assert oidc_core.hash_token("abc") != "abc"


def test_normalize_issuer_url_strips_exactly_one_trailing_slash():
    assert oidc_core.normalize_issuer_url("https://idp.example/") == "https://idp.example"
    assert oidc_core.normalize_issuer_url("https://idp.example") == "https://idp.example"
    assert oidc_core.normalize_issuer_url("https://idp.example//") == "https://idp.example/"


# --- Encryption at rest ------------------------------------------------------------


def test_client_secret_round_trip_and_not_plaintext():
    ciphertext = oidc_core.encrypt_client_secret("super-secret-value")
    assert ciphertext != "super-secret-value"
    assert oidc_core.decrypt_client_secret(ciphertext) == "super-secret-value"


def test_pkce_verifier_round_trip_and_tamper_fails_closed():
    ciphertext = oidc_core.encrypt_pkce_verifier("verifier-value")
    assert oidc_core.decrypt_pkce_verifier(ciphertext) == "verifier-value"
    with pytest.raises(InvalidToken):
        oidc_core.decrypt_pkce_verifier(ciphertext[:-4] + "AAAA")


# --- Issuer validation -------------------------------------------------------------


def test_validate_issuer_url_accepts_https():
    oidc_core.validate_issuer_url(ISSUER)
    oidc_core.validate_issuer_url("https://idp.example/tenant")


def test_validate_issuer_url_rejects_http_even_with_ssrf_opt_in(monkeypatch):
    # conftest sets SSRF_ALLOW_PRIVATE_TARGETS=true, where validate_http_url
    # returns early; the explicit scheme check must still reject http.
    import os

    assert os.environ.get("SSRF_ALLOW_PRIVATE_TARGETS") == "true"
    with pytest.raises(ValueError):
        oidc_core.validate_issuer_url("http://idp.example")
    with pytest.raises(ValueError):
        oidc_core.validate_issuer_url("")


# --- Discovery validation ------------------------------------------------------------


def test_validate_discovery_happy_path():
    doc = oidc_core.validate_discovery(_discovery_doc(), ISSUER)
    assert doc.issuer == ISSUER
    assert doc.token_endpoint == f"{ISSUER}/token"
    assert doc.token_endpoint_auth_methods == ("client_secret_basic",)


def test_validate_discovery_accepts_trailing_slash_issuer_mismatch_side():
    doc = oidc_core.validate_discovery(_discovery_doc(), ISSUER + "/")
    assert doc.issuer == ISSUER


@pytest.mark.parametrize(
    "overrides",
    [
        {"issuer": "https://other.example"},  # issuer mismatch
        {"authorization_endpoint": "http://idp.example/authorize"},  # http endpoint
        {"token_endpoint": "http://idp.example/token"},
        {"jwks_uri": "http://idp.example/jwks.json"},
        {"response_types_supported": ["id_token"]},  # no code flow
        {"response_types_supported": "code"},  # not a list
        {"grant_types_supported": ["implicit"]},  # no authorization_code
        {"scopes_supported": ["email"]},  # no openid
        {"token_endpoint_auth_methods_supported": ["client_secret_none"]},
    ],
)
def test_validate_discovery_rejects_bad_documents(overrides):
    with pytest.raises(DiscoveryError) as excinfo:
        oidc_core.validate_discovery(_discovery_doc(**overrides), ISSUER)
    assert excinfo.value.reason == "invalid_discovery"


# --- fetch_discovery (MockTransport) ---------------------------------------------------


async def test_fetch_discovery_returns_validated_document(monkeypatch):
    calls = []

    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(200, json=_discovery_doc())

    _install_transport(monkeypatch, handler)
    doc = await oidc_core.fetch_discovery(ISSUER)
    assert doc.issuer == ISSUER
    assert calls == [f"{ISSUER}/.well-known/openid-configuration"]


async def test_fetch_discovery_caches_within_ttl(monkeypatch):
    calls = []

    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(200, json=_discovery_doc())

    _install_transport(monkeypatch, handler)
    await oidc_core.fetch_discovery(ISSUER)
    await oidc_core.fetch_discovery(ISSUER)
    assert len(calls) == 1


async def test_fetch_discovery_non_200_is_unreachable(monkeypatch):
    _install_transport(monkeypatch, lambda request: httpx.Response(503, text="down"))
    with pytest.raises(DiscoveryError) as excinfo:
        await oidc_core.fetch_discovery(ISSUER)
    assert excinfo.value.reason == "discovery_unreachable"


async def test_fetch_discovery_invalid_document(monkeypatch):
    _install_transport(
        monkeypatch, lambda request: httpx.Response(200, json={"issuer": "nope"})
    )
    with pytest.raises(DiscoveryError) as excinfo:
        await oidc_core.fetch_discovery(ISSUER)
    assert excinfo.value.reason == "invalid_discovery"


async def test_fetch_discovery_transport_error_is_unreachable(monkeypatch):
    def handler(request):
        raise httpx.ConnectError("boom", request=request)

    _install_transport(monkeypatch, handler)
    with pytest.raises(DiscoveryError) as excinfo:
        await oidc_core.fetch_discovery(ISSUER)
    assert excinfo.value.reason == "discovery_unreachable"


# --- JWKS -------------------------------------------------------------------------


def test_key_from_jwk_reconstructs_rsa_key():
    _, jwk = _make_keypair()
    key = oidc_core.key_from_jwk(jwk)
    assert key.key_size == 2048


def test_key_from_jwk_rejects_non_rsa_and_malformed():
    with pytest.raises(JwksError):
        oidc_core.key_from_jwk({"kty": "EC", "n": "x", "e": "y"})
    # "A" is undecodable base64 (data length 1 mod 4); lenient decoding of
    # other garbage would still yield *some* key, which signature
    # verification then rejects — so only hard-decode failures are tested here.
    with pytest.raises(JwksError):
        oidc_core.key_from_jwk({"kty": "RSA", "n": "A", "e": "AQAB"})
    with pytest.raises(JwksError):
        oidc_core.key_from_jwk({"kty": "RSA"})


async def test_fetch_jwks_returns_keys(monkeypatch):
    _, jwk = _make_keypair()
    _install_transport(
        monkeypatch, lambda request: httpx.Response(200, json={"keys": [jwk]})
    )
    keys = await oidc_core.fetch_jwks(f"{ISSUER}/jwks.json")
    assert keys == [jwk]


async def test_fetch_jwks_invalid_shape(monkeypatch):
    _install_transport(
        monkeypatch, lambda request: httpx.Response(200, json={"keys": "nope"})
    )
    with pytest.raises(JwksError) as excinfo:
        await oidc_core.fetch_jwks(f"{ISSUER}/jwks.json")
    assert excinfo.value.reason == "jwks_invalid"


# --- id_token verification ----------------------------------------------------------


def _sign(private_key, claims, *, kid=KID, headers=None):
    hdrs = {"kid": kid} if kid is not None else {}
    if headers:
        hdrs.update(headers)
    return jwt.encode(claims, private_key, algorithm="RS256", headers=hdrs)


def _claims(private_key, *, nonce, **overrides):
    now = datetime.now(UTC)
    claims = {
        "iss": ISSUER,
        "aud": CLIENT_ID,
        "sub": "user-123",
        "exp": now + timedelta(minutes=5),
        "iat": now,
        "email": "user@test.io",
        "email_verified": True,
        "nonce": nonce,
    }
    claims.update(overrides)
    return _sign(private_key, claims)


async def test_verify_id_token_happy_path(monkeypatch):
    private_key, jwk = _make_keypair()
    nonce = "nonce-value"
    token = _claims(private_key, nonce=nonce)
    _install_transport(
        monkeypatch, lambda request: httpx.Response(200, json={"keys": [jwk]})
    )
    claims = await oidc_core.verify_id_token_for_discovery(
        token,
        _discovery(),
        client_id=CLIENT_ID,
        expected_issuer=ISSUER,
        expected_nonce_hash=oidc_core.hash_token(nonce),
    )
    assert claims["sub"] == "user-123"
    assert claims["email"] == "user@test.io"


async def test_verify_id_token_rejects_wrong_audience(monkeypatch):
    private_key, jwk = _make_keypair()
    token = _claims(private_key, nonce="n", aud="someone-else")
    _install_transport(
        monkeypatch, lambda request: httpx.Response(200, json={"keys": [jwk]})
    )
    with pytest.raises(IdTokenError):
        await oidc_core.verify_id_token_for_discovery(
            token,
            _discovery(),
            client_id=CLIENT_ID,
            expected_issuer=ISSUER,
            expected_nonce_hash=oidc_core.hash_token("n"),
        )


async def test_verify_id_token_rejects_wrong_nonce(monkeypatch):
    private_key, jwk = _make_keypair()
    token = _claims(private_key, nonce="real-nonce")
    _install_transport(
        monkeypatch, lambda request: httpx.Response(200, json={"keys": [jwk]})
    )
    with pytest.raises(IdTokenError):
        await oidc_core.verify_id_token_for_discovery(
            token,
            _discovery(),
            client_id=CLIENT_ID,
            expected_issuer=ISSUER,
            expected_nonce_hash=oidc_core.hash_token("other-nonce"),
        )


async def test_verify_id_token_rejects_alg_none_and_missing_kid(monkeypatch):
    private_key, _ = _make_keypair()
    # alg=none unsigned token: header.payload. with empty signature.
    header = _b64url(json.dumps({"alg": "none", "typ": "JWT"}).encode())
    payload = _b64url(json.dumps({"sub": "user-123"}).encode())
    unsigned = f"{header}.{payload}."
    with pytest.raises(IdTokenError):
        await oidc_core.verify_id_token_for_discovery(
            unsigned,
            _discovery(),
            client_id=CLIENT_ID,
            expected_issuer=ISSUER,
            expected_nonce_hash=oidc_core.hash_token("n"),
        )
    # Signed but no kid in the header.
    token = _sign(
        private_key,
        {
            "iss": ISSUER,
            "aud": CLIENT_ID,
            "sub": "user-123",
            "exp": datetime.now(UTC) + timedelta(minutes=5),
            "iat": datetime.now(UTC),
            "nonce": "n",
        },
        kid=None,
    )
    with pytest.raises(IdTokenError):
        await oidc_core.verify_id_token_for_discovery(
            token,
            _discovery(),
            client_id=CLIENT_ID,
            expected_issuer=ISSUER,
            expected_nonce_hash=oidc_core.hash_token("n"),
        )


async def test_verify_id_token_refetches_jwks_once_on_kid_miss(monkeypatch):
    private_key, jwk = _make_keypair()
    calls = []

    def handler(request):
        calls.append(str(request.url))
        # First fetch: rotated-out key only; second fetch: current key.
        return httpx.Response(200, json={"keys": [] if len(calls) == 1 else [jwk]})

    _install_transport(monkeypatch, handler)
    claims = await oidc_core.verify_id_token_for_discovery(
        _claims(private_key, nonce="n"),
        _discovery(),
        client_id=CLIENT_ID,
        expected_issuer=ISSUER,
        expected_nonce_hash=oidc_core.hash_token("n"),
    )
    assert claims["sub"] == "user-123"
    assert len(calls) == 2


async def test_verify_id_token_rejects_unknown_kid_after_refetch(monkeypatch):
    private_key, _ = _make_keypair()
    _install_transport(
        monkeypatch, lambda request: httpx.Response(200, json={"keys": []})
    )
    with pytest.raises(IdTokenError):
        await oidc_core.verify_id_token_for_discovery(
            _claims(private_key, nonce="n"),
            _discovery(),
            client_id=CLIENT_ID,
            expected_issuer=ISSUER,
            expected_nonce_hash=oidc_core.hash_token("n"),
        )


# --- Token exchange -------------------------------------------------------------------


async def test_exchange_code_uses_basic_auth_by_default(monkeypatch):
    seen = {}

    def handler(request):
        seen["authorization"] = request.headers.get("authorization", "")
        seen["form"] = parse_qs(request.content.decode("utf-8"))
        return httpx.Response(200, json={"id_token": "THE_ID_TOKEN", "access_token": "discard-me"})

    _install_transport(monkeypatch, handler)
    token = await oidc_core.exchange_code(
        _discovery(),
        code="auth-code",
        code_verifier="verifier",
        redirect_uri=f"{ISSUER}/callback",
        client_id=CLIENT_ID,
        client_secret="client-secret",
    )
    assert token == "THE_ID_TOKEN"
    assert seen["authorization"].startswith("Basic ")
    assert seen["form"]["grant_type"] == ["authorization_code"]
    assert seen["form"]["code"] == ["auth-code"]
    assert seen["form"]["code_verifier"] == ["verifier"]
    assert "client_secret" not in seen["form"]


async def test_exchange_code_uses_client_secret_post_when_only_method(monkeypatch):
    seen = {}

    def handler(request):
        seen["authorization"] = request.headers.get("authorization", "")
        seen["form"] = parse_qs(request.content.decode("utf-8"))
        return httpx.Response(200, json={"id_token": "THE_ID_TOKEN"})

    _install_transport(monkeypatch, handler)
    await oidc_core.exchange_code(
        _discovery(auth_methods=("client_secret_post",)),
        code="auth-code",
        code_verifier="verifier",
        redirect_uri=f"{ISSUER}/callback",
        client_id=CLIENT_ID,
        client_secret="client-secret",
    )
    assert not seen["authorization"].startswith("Basic ")
    assert seen["form"]["client_secret"] == ["client-secret"]


@pytest.mark.parametrize("status,body", [(500, {"error": "down"}), (200, {"access_token": "x"})])
async def test_exchange_code_failures(monkeypatch, status, body):
    _install_transport(
        monkeypatch, lambda request: httpx.Response(status, json=body)
    )
    with pytest.raises(TokenExchangeError):
        await oidc_core.exchange_code(
            _discovery(),
            code="c",
            code_verifier="v",
            redirect_uri=f"{ISSUER}/callback",
            client_id=CLIENT_ID,
            client_secret="s",
        )
