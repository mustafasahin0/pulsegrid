"""RFC 8291 / RFC 8292 crypto tests for ``app.core.webpush``.

The Appendix A vector pins every intermediate value (ECDH secret,
PRK_key, key_info, IKM, PRK, CEK, NONCE, header, ciphertext) so a
regression in any single HMAC step fails loudly instead of shipping
unverified push crypto.
"""

from __future__ import annotations

import json

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

from app.core.webpush import (
    audience_for_endpoint,
    b64url_decode,
    b64url_encode,
    build_vapid_authorization,
    create_vapid_jwt,
    derive_webpush_keys,
    encrypt_push_payload,
    load_ec_private_key,
    load_ec_public_key,
    public_key_b64url,
)

# --- RFC 8291 Appendix A test vector -------------------------------------

PLAINTEXT_B64 = "V2hlbiBJIGdyb3cgdXAsIEkgd2FudCB0byBiZSBhIHdhdGVybWVsb24"
AS_PUBLIC = (
    "BP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A8"
)
AS_PRIVATE = "yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"
UA_PUBLIC = (
    "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
)
UA_PRIVATE = "q1dXpw3UpT5VOmu_cf_v6ih07Aems3njxI-JWgLcM94"
SALT = "DGv6ra1nlYgDCS1FRnbzlw"
AUTH_SECRET = "BTBZMqHH6r4Tts7J_aSIgg"

EXPECTED_ECDH_SECRET = "kyrL1jIIOHEzg3sM2ZWRHDRB62YACZhhSlknJ672kSs"
EXPECTED_PRK_KEY = "Snr3JMxaHVDXHWJn5wdC52WjpCtd2EIEGBykDcZW32k"
EXPECTED_KEY_INFO = (
    "V2ViUHVzaDogaW5mbwAEJXGyvs3942BVGq8e0PTNNmwRzr5VX4m8t7GGpTM5FzFo7OLr4BhZe9"
    "MEebhuPI-OztV3ylkYfpJGmQ22ggCLDgT-M_SrDepxkU21WCP3O1SUj0EwbZIHMtu5pZpTKGSCIA5Zent7wm"
    "C6HCJ5mFgJkuk5cwAvMBKiiujwa7t45ewP"
)
EXPECTED_IKM = "S4lYMb_L0FxCeq0WhDx813KgSYqU26kOyzWUdsXYyrg"
EXPECTED_PRK = "09_eUZGrsvxChDCGRCdkLiDXrReGOEVeSCdCcPBSJSc"
EXPECTED_CEK_INFO = "Q29udGVudC1FbmNvZGluZzogYWVzMTI4Z2NtAA"
EXPECTED_CEK = "oIhVW04MRdy2XN9CiKLxTg"
EXPECTED_NONCE_INFO = "Q29udGVudC1FbmNvZGluZzogbm9uY2UA"
EXPECTED_NONCE = "4h_95klXJ5E_qnoN"
EXPECTED_HEADER = (
    "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIg"
    "Dll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A8"
)
EXPECTED_CIPHERTEXT = (
    "8pfeW0KbunFT06SuDKoJH9Ql87S1QUrdirN6GcG7sFz1y1sqLgVi1VhjVkHsUoEsbI_0LpXMuGvnzQ"
)
EXPECTED_BODY = (
    "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIg"
    "Dll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks"
    "3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN"
)


def _b64(value: str) -> bytes:
    return b64url_decode(value)


def _load_as_private() -> ec.EllipticCurvePrivateKey:
    return load_ec_private_key(AS_PRIVATE)


def test_ecdh_secret_matches_vector():
    as_private = _load_as_private()
    ua_public = load_ec_public_key(_b64(UA_PUBLIC))
    assert b64url_encode(as_private.exchange(ec.ECDH(), ua_public)) == EXPECTED_ECDH_SECRET


def test_private_key_roundtrips_to_vector_public_key():
    assert public_key_b64url(_load_as_private()) == AS_PUBLIC


def test_derive_webpush_keys_matches_all_intermediate_values():
    as_private = _load_as_private()
    ua_public = load_ec_public_key(_b64(UA_PUBLIC))
    derived = derive_webpush_keys(
        ecdh_secret=as_private.exchange(ec.ECDH(), ua_public),
        auth_secret=_b64(AUTH_SECRET),
        salt=_b64(SALT),
        ua_public=_b64(UA_PUBLIC),
        as_public=_b64(AS_PUBLIC),
    )
    assert b64url_encode(derived.ecdh_secret) == EXPECTED_ECDH_SECRET
    assert b64url_encode(derived.prk_key) == EXPECTED_PRK_KEY
    assert b64url_encode(derived.key_info) == EXPECTED_KEY_INFO
    assert b64url_encode(derived.ikm) == EXPECTED_IKM
    assert b64url_encode(derived.prk) == EXPECTED_PRK
    assert b64url_encode(derived.cek) == EXPECTED_CEK
    assert b64url_encode(derived.nonce) == EXPECTED_NONCE
    # The cek/nonce info strings are part of the derivation inputs.
    assert b64url_decode(EXPECTED_CEK_INFO) == b"Content-Encoding: aes128gcm\x00"
    assert b64url_decode(EXPECTED_NONCE_INFO) == b"Content-Encoding: nonce\x00"


def test_encrypt_push_payload_reproduces_rfc_body_byte_for_byte():
    result = encrypt_push_payload(
        plaintext=_b64(PLAINTEXT_B64),
        p256dh=UA_PUBLIC,
        auth=AUTH_SECRET,
        salt=_b64(SALT),
        ephemeral_private_key=_load_as_private(),
    )
    assert b64url_encode(result) == EXPECTED_BODY
    assert result == _b64(EXPECTED_HEADER) + _b64(EXPECTED_CIPHERTEXT)


def test_encrypt_push_payload_random_salt_round_trips_header_layout():
    result = encrypt_push_payload(
        plaintext=b'{"title":"x","body":"y"}',
        p256dh=UA_PUBLIC,
        auth=AUTH_SECRET,
    )
    header, ciphertext = result[:86], result[86:]
    assert header[16:20] == (4096).to_bytes(4, "big")
    assert header[20] == 65
    assert header[21:] == load_ec_public_key(header[21:]).public_bytes(
        serialization.Encoding.X962,
        serialization.PublicFormat.UncompressedPoint,
    )
    assert len(ciphertext) == len(b'{"title":"x","body":"y"}') + 1 + 16


def test_encrypt_push_payload_rejects_bad_inputs():
    with pytest.raises(ValueError):
        encrypt_push_payload(plaintext=b"x", p256dh="not-base64!!", auth=AUTH_SECRET)
    with pytest.raises(ValueError):
        encrypt_push_payload(plaintext=b"x", p256dh=UA_PUBLIC, auth="!!bad!!")
    with pytest.raises(ValueError):
        encrypt_push_payload(plaintext=b"x", p256dh="AA", auth=AUTH_SECRET)
    with pytest.raises(ValueError):
        encrypt_push_payload(plaintext=b"x" * 5000, p256dh=UA_PUBLIC, auth=AUTH_SECRET)


def test_derive_webpush_keys_rejects_bad_salt_and_auth():
    with pytest.raises(ValueError):
        derive_webpush_keys(
            ecdh_secret=b"\x00" * 32,
            auth_secret=_b64(AUTH_SECRET),
            salt=b"\x00" * 8,
            ua_public=_b64(UA_PUBLIC),
            as_public=_b64(AS_PUBLIC),
        )
    with pytest.raises(ValueError):
        derive_webpush_keys(
            ecdh_secret=b"\x00" * 32,
            auth_secret=b"short",
            salt=b"\x00" * 16,
            ua_public=_b64(UA_PUBLIC),
            as_public=_b64(AS_PUBLIC),
        )


def test_b64url_round_trip_and_rejects_garbage():
    assert b64url_decode(b64url_encode(b"\x00\x01\x02\xfe")) == b"\x00\x01\x02\xfe"
    with pytest.raises(ValueError):
        b64url_decode("***")
    with pytest.raises(ValueError):
        b64url_decode("")


def test_load_ec_private_key_rejects_wrong_lengths_and_curves():
    with pytest.raises(ValueError):
        load_ec_private_key(b64url_encode(b"\x01" * 31))
    with pytest.raises(ValueError):
        load_ec_private_key("not a key at all")
    with pytest.raises(ValueError):
        load_ec_public_key(b"\x05" + b"\x00" * 64)


# --- VAPID (RFC 8292) -----------------------------------------------------


def test_vapid_jwt_claims_header_and_signature():
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec as ec_mod

    private_key = _load_as_private()
    token = create_vapid_jwt(
        private_key=private_key,
        audience="https://push.example.net",
        subject="mailto:push@example.com",
        expires_in=3600,
        now=1453520168,
    )
    header_b64, claims_b64, signature_b64 = token.split(".")
    assert json.loads(b64url_decode(header_b64)) == {"typ": "JWT", "alg": "ES256"}
    assert json.loads(b64url_decode(claims_b64)) == {
        "aud": "https://push.example.net",
        "exp": 1453523768,
        "sub": "mailto:push@example.com",
    }
    raw = b64url_decode(signature_b64)
    assert len(raw) == 64
    r, s = int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big")
    public_key = private_key.public_key()
    public_key.verify(
        encode_dss_signature(r, s),
        f"{header_b64}.{claims_b64}".encode("ascii"),
        ec_mod.ECDSA(hashes.SHA256()),
    )


def test_vapid_jwt_omits_subject_when_unconfigured_and_caps_expiry():
    token = create_vapid_jwt(
        private_key=_load_as_private(),
        audience="https://push.example.net",
        now=1000,
    )
    claims = json.loads(b64url_decode(token.split(".")[1]))
    assert "sub" not in claims
    assert claims["exp"] == 1000 + 3600
    with pytest.raises(ValueError):
        create_vapid_jwt(
            private_key=_load_as_private(),
            audience="https://push.example.net",
            expires_in=24 * 60 * 60 + 1,
        )
    with pytest.raises(ValueError):
        create_vapid_jwt(
            private_key=_load_as_private(),
            audience="https://push.example.net",
            expires_in=0,
        )


def test_build_vapid_authorization_header_format():
    header = build_vapid_authorization(
        private_key=_load_as_private(),
        audience="https://push.example.net",
        subject="mailto:push@example.com",
        now=1000,
    )
    assert header.startswith("vapid t=")
    assert f", k={AS_PUBLIC}" in header
    token = header[len("vapid t="):].split(", k=")[0]
    assert token.count(".") == 2


def test_audience_for_endpoint_origin_serialization():
    assert audience_for_endpoint("https://fcm.googleapis.com/p/abc") == (
        "https://fcm.googleapis.com"
    )
    assert audience_for_endpoint("https://push.example.net:8443/p") == (
        "https://push.example.net:8443"
    )
    assert audience_for_endpoint("https://push.example.net:443/p") == (
        "https://push.example.net"
    )
    with pytest.raises(ValueError):
        audience_for_endpoint("/relative/path")
    with pytest.raises(ValueError):
        audience_for_endpoint("ftp://example.net/p")
