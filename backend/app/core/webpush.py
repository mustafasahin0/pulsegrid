"""Web Push payload encryption (RFC 8291) and VAPID auth (RFC 8292).

Hand-rolled on the ``cryptography`` dependency already used elsewhere in
the backend — no ``pywebpush`` or other new dependency. The HKDF steps
follow the discrete HMAC-SHA-256 pseudocode in RFC 8291 section 3.4 so
the implementation can be pinned, intermediate value by intermediate
value, against the RFC 8291 Appendix A test vector in
``tests/test_webpush_crypto.py``.

All functions are pure: key material is passed in as arguments, never
read from settings or globals, and nothing here logs key material or
the ``auth`` secret. Push messages contain a single record (RFC 8291
section 4), so the record sequence number is zero and the nonce is used
unchanged.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import os
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

from cryptography.exceptions import InvalidKey
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

RECORD_SIZE = 4096
# One record holds at most RECORD_SIZE - 1 (padding delimiter) - 16 (GCM
# tag) bytes of plaintext.
_MAX_PLAINTEXT_LEN = RECORD_SIZE - 1 - 16
_DEFAULT_TTL_EXPIRES_IN = 3600
# RFC 8292: exp MUST NOT be more than 24 hours from the time of request.
_MAX_EXPIRES_IN = 24 * 60 * 60

_CURVE = ec.SECP256R1()
_UNCOMPRESSED_POINT_PREFIX = b"\x04"


def b64url_encode(data: bytes) -> str:
    """Encode bytes as unpadded base64url (RFC 4648 section 5)."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64url_decode(value: str) -> bytes:
    """Decode unpadded base64url, raising ``ValueError`` on bad input."""
    if not isinstance(value, str) or not value:
        raise ValueError("expected a non-empty base64url string")
    padded = value + "=" * (-len(value) % 4)
    try:
        return base64.b64decode(
            padded.encode("ascii"), altchars=b"-_", validate=True
        )
    except (binascii.Error, UnicodeEncodeError) as exc:
        raise ValueError("invalid base64url encoding") from exc


def load_ec_private_key(material: str) -> ec.EllipticCurvePrivateKey:
    """Load a P-256 private key from base64url scalar or PEM text.

    Accepts a 32-byte unpadded base64url scalar (the form the VAPID
    generators emit) or a PEM private key (PKCS#8 or SEC1 EC). Raises
    ``ValueError`` for anything else, including non-P-256 keys.
    """
    if not isinstance(material, str) or not material.strip():
        raise ValueError("empty private key material")
    text = material.strip()
    if "-----BEGIN" in text:
        try:
            key = serialization.load_pem_private_key(text.encode(), password=None)
        except (ValueError, TypeError) as exc:
            raise ValueError("invalid PEM private key") from exc
    else:
        try:
            scalar = b64url_decode(text)
        except ValueError as exc:
            raise ValueError("invalid base64url private key") from exc
        if len(scalar) != 32:
            raise ValueError("base64url private key must be 32 bytes")
        try:
            key = ec.derive_private_key(int.from_bytes(scalar, "big"), _CURVE)
        except ValueError as exc:
            raise ValueError("invalid P-256 private key scalar") from exc
    if not isinstance(key, ec.EllipticCurvePrivateKey) or not isinstance(
        key.curve, ec.SECP256R1
    ):
        raise ValueError("private key is not a P-256 EC key")
    return key


def load_ec_public_key(point: bytes) -> ec.EllipticCurvePublicKey:
    """Load a P-256 public key from its 65-byte uncompressed point form.

    Parses ``04 || X || Y`` directly: ``EllipticCurvePublicNumbers``
    has no encoded-point constructor in current ``cryptography``
    releases, and ``public_key()`` rejects points not on the curve.
    """
    if len(point) != 65 or point[:1] != _UNCOMPRESSED_POINT_PREFIX:
        raise ValueError("public key must be a 65-byte uncompressed point")
    try:
        numbers = ec.EllipticCurvePublicNumbers(
            int.from_bytes(point[1:33], "big"),
            int.from_bytes(point[33:], "big"),
            _CURVE,
        )
        return numbers.public_key()
    except ValueError as exc:
        raise ValueError("public key point is not on P-256") from exc


def public_key_b64url(private_key: ec.EllipticCurvePrivateKey) -> str:
    """Uncompressed (X9.62) public key for ``private_key``, base64url."""
    return b64url_encode(private_key.public_key().public_bytes(
        serialization.Encoding.X962,
        serialization.PublicFormat.UncompressedPoint,
    ))


@dataclass(frozen=True)
class WebPushDerivedKeys:
    """Intermediate key-derivation values (RFC 8291 section 3.4)."""

    ecdh_secret: bytes
    prk_key: bytes
    key_info: bytes
    ikm: bytes
    prk: bytes
    cek: bytes
    nonce: bytes


def _hmac_sha256(key: bytes, data: bytes) -> bytes:
    return hmac.new(key, data, hashlib.sha256).digest()


def derive_webpush_keys(
    *,
    ecdh_secret: bytes,
    auth_secret: bytes,
    salt: bytes,
    ua_public: bytes,
    as_public: bytes,
) -> WebPushDerivedKeys:
    """RFC 8291 section 3.4 key derivation, as discrete HMAC steps."""
    if len(salt) != 16:
        raise ValueError("salt must be 16 bytes")
    if len(auth_secret) < 16:
        raise ValueError("auth secret must be at least 16 bytes")
    prk_key = _hmac_sha256(auth_secret, ecdh_secret)
    key_info = b"WebPush: info" + b"\x00" + ua_public + as_public
    ikm = _hmac_sha256(prk_key, key_info + b"\x01")
    prk = _hmac_sha256(salt, ikm)
    cek = _hmac_sha256(prk, b"Content-Encoding: aes128gcm" + b"\x00\x01")[:16]
    nonce = _hmac_sha256(prk, b"Content-Encoding: nonce" + b"\x00\x01")[:12]
    return WebPushDerivedKeys(
        ecdh_secret=ecdh_secret,
        prk_key=prk_key,
        key_info=key_info,
        ikm=ikm,
        prk=prk,
        cek=cek,
        nonce=nonce,
    )


def encrypt_push_payload(
    *,
    plaintext: bytes,
    p256dh: str,
    auth: str,
    salt: bytes | None = None,
    ephemeral_private_key: ec.EllipticCurvePrivateKey | None = None,
) -> bytes:
    """Encrypt ``plaintext`` for a Web Push subscription (RFC 8291).

    ``p256dh`` and ``auth`` are the subscription's base64url values.
    Returns the RFC 8188 ``aes128gcm`` body: header
    (``salt || rs || idlen || as_public``) followed by the single
    encrypted record. Raises ``ValueError`` on malformed key material
    or an oversized plaintext; callers treat that as a bad subscription.
    """
    if len(plaintext) > _MAX_PLAINTEXT_LEN:
        raise ValueError("push payload exceeds the single-record limit")
    try:
        ua_public_bytes = b64url_decode(p256dh)
        auth_secret = b64url_decode(auth)
    except ValueError as exc:
        raise ValueError("invalid subscription key material") from exc
    ua_public = load_ec_public_key(ua_public_bytes)
    if ephemeral_private_key is None:
        ephemeral_private_key = ec.generate_private_key(_CURVE)
    if not isinstance(ephemeral_private_key, ec.EllipticCurvePrivateKey) or not isinstance(
        ephemeral_private_key.curve, ec.SECP256R1
    ):
        raise ValueError("ephemeral private key is not a P-256 EC key")
    as_public_bytes = ephemeral_private_key.public_key().public_bytes(
        serialization.Encoding.X962,
        serialization.PublicFormat.UncompressedPoint,
    )
    try:
        ecdh_secret = ephemeral_private_key.exchange(ec.ECDH(), ua_public)
    except InvalidKey as exc:
        raise ValueError("ECDH exchange failed") from exc
    if salt is None:
        salt = os.urandom(16)
    derived = derive_webpush_keys(
        ecdh_secret=ecdh_secret,
        auth_secret=auth_secret,
        salt=salt,
        ua_public=ua_public_bytes,
        as_public=as_public_bytes,
    )
    header = (
        salt
        + RECORD_SIZE.to_bytes(4, "big")
        + bytes([len(as_public_bytes)])
        + as_public_bytes
    )
    record = AESGCM(derived.cek).encrypt(
        derived.nonce, plaintext + b"\x02", None
    )
    return header + record


def create_vapid_jwt(
    *,
    private_key: ec.EllipticCurvePrivateKey,
    audience: str,
    subject: str | None = None,
    expires_in: int = _DEFAULT_TTL_EXPIRES_IN,
    now: int | None = None,
) -> str:
    """Sign a VAPID JWT (RFC 8292 section 2) with ES256.

    ``audience`` is the origin serialization of the push resource URL;
    ``exp`` is ``now + expires_in`` and capped at 24 hours. ``subject``
    is the ``sub`` claim (``mailto:`` or ``https:`` URI); omitted when
    not configured.
    """
    if not audience:
        raise ValueError("audience is required")
    if expires_in <= 0 or expires_in > _MAX_EXPIRES_IN:
        raise ValueError("expires_in must be between 1 and 86400 seconds")
    issued_at = int(time.time()) if now is None else int(now)
    claims: dict[str, object] = {"aud": audience, "exp": issued_at + expires_in}
    if subject:
        claims["sub"] = subject
    header = {"typ": "JWT", "alg": "ES256"}
    signing_input = (
        b64url_encode(json.dumps(header, separators=(",", ":")).encode())
        + "."
        + b64url_encode(json.dumps(claims, separators=(",", ":")).encode())
    )
    der_signature = private_key.sign(
        signing_input.encode("ascii"), ec.ECDSA(hashes.SHA256())
    )
    r, s = decode_dss_signature(der_signature)
    raw_signature = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    return signing_input + "." + b64url_encode(raw_signature)


def build_vapid_authorization(
    *,
    private_key: ec.EllipticCurvePrivateKey,
    audience: str,
    subject: str | None = None,
    expires_in: int = _DEFAULT_TTL_EXPIRES_IN,
    now: int | None = None,
) -> str:
    """``Authorization`` header value: ``vapid t=<jwt>, k=<public key>``."""
    token = create_vapid_jwt(
        private_key=private_key,
        audience=audience,
        subject=subject,
        expires_in=expires_in,
        now=now,
    )
    return f"vapid t={token}, k={public_key_b64url(private_key)}"


def audience_for_endpoint(endpoint: str) -> str:
    """Origin serialization (RFC 6454 section 6.1) of a push endpoint.

    Scheme, host, and a non-default port only — the ``aud`` claim for
    the subscription's push service. Raises ``ValueError`` for URLs
    without a scheme/host.
    """
    parsed = urlsplit(endpoint)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("endpoint must be an absolute http(s) URL")
    host = parsed.hostname
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    default_port = 443 if parsed.scheme == "https" else 80
    if parsed.port is not None and parsed.port != default_port:
        host = f"{host}:{parsed.port}"
    return f"{parsed.scheme}://{host}"
