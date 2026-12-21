"""Unit tests for app.core.totp — RFC 6238 vectors, window/replay,
backup-code helpers, and Fernet encryption at rest."""
from datetime import UTC, datetime, timedelta

import pytest
from cryptography.fernet import InvalidToken

from app.core import totp
from app.core.config import settings
from app.core.totp import (
    build_otpauth_uri,
    decrypt_secret,
    encrypt_secret,
    generate_backup_codes,
    generate_secret,
    hash_backup_code,
    normalize_backup_code,
    totp_code,
    verify_totp,
)

RFC_SECRET = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # ASCII "12345678901234567890"


def _at(ts: int) -> datetime:
    return datetime.fromtimestamp(ts, tz=UTC)


@pytest.mark.parametrize(
    "ts,expected8",
    [
        (59, "94287082"),
        (1111111109, "07081804"),
    ],
)
def test_totp_code_rfc6238_appendix_b_sha1(ts, expected8):
    assert totp_code(RFC_SECRET, at=_at(ts), digits=8) == expected8


def test_totp_code_default_six_digits_is_truncation():
    assert totp_code(RFC_SECRET, at=_at(59)) == "287082"
    assert totp_code(RFC_SECRET, at=_at(1111111109)) == "081804"


def test_generate_secret_is_32_char_base32():
    secret = generate_secret()
    assert len(secret) == 32
    assert "=" not in secret
    assert set(secret) <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567")
    assert generate_secret() != generate_secret()


def test_verify_totp_accepts_current_step():
    now = _at(1111111109)
    code = totp_code(RFC_SECRET, at=now)
    assert verify_totp(RFC_SECRET, code, now=now) == 1111111109 // 30


def test_verify_totp_window_plus_minus_one_accepted():
    now = _at(1111111109)
    for offset in (-30, 30):
        code = totp_code(RFC_SECRET, at=_at(1111111109 + offset))
        assert verify_totp(RFC_SECRET, code, now=now, window=1) is not None


def test_verify_totp_window_plus_minus_two_rejected():
    now = _at(1111111109)
    for offset in (-60, 60):
        code = totp_code(RFC_SECRET, at=_at(1111111109 + offset))
        assert verify_totp(RFC_SECRET, code, now=now, window=1) is None


def test_verify_totp_replay_rejected_via_last_verified_step():
    now = _at(1111111109)
    step = verify_totp(RFC_SECRET, totp_code(RFC_SECRET, at=now), now=now)
    assert step is not None
    # Same code again at the same step: replay guard rejects it.
    assert verify_totp(RFC_SECRET, totp_code(RFC_SECRET, at=now), now=now, last_verified_step=step) is None
    # A future step still verifies.
    future = _at(1111111109 + 30)
    assert verify_totp(RFC_SECRET, totp_code(RFC_SECRET, at=future), now=future, last_verified_step=step) == (1111111109 + 30) // 30


@pytest.mark.parametrize("bad", ["", "12345", "1234567", "abcdef", "12 456", None, 123456])
def test_verify_totp_malformed_codes_return_none(bad):
    assert verify_totp(RFC_SECRET, bad, now=_at(1111111109)) is None


def test_build_otpauth_uri():
    uri = build_otpauth_uri("ABCDEF234567", email="owner@test.io")
    assert uri == (
        "otpauth://totp/PulseGrid:owner%40test.io"
        "?issuer=PulseGrid&secret=ABCDEF234567&digits=6&period=30&algorithm=SHA1"
    )


def test_backup_codes_format_and_uniqueness():
    codes = generate_backup_codes(10)
    assert len(codes) == 10
    assert len(set(codes)) == 10
    for code in codes:
        assert len(code) == 9 and code[4] == "-"
        assert set(code.replace("-", "")) <= set("ABCDEFGHJKMNPQRSTUVWXYZ23456789")


def test_normalize_and_hash_backup_code():
    assert normalize_backup_code(" abcd-efgh ") == "ABCDEFGH"
    assert normalize_backup_code("ABCD EFGH") == "ABCDEFGH"
    assert hash_backup_code("ABCDEFGH") == hash_backup_code(normalize_backup_code("abcd-efgh"))
    assert len(hash_backup_code("ABCDEFGH")) == 64


def test_encrypt_decrypt_round_trip():
    assert decrypt_secret(encrypt_secret("JBSWY3DPEHPK3PXP")) == "JBSWY3DPEHPK3PXP"


def test_decrypt_with_wrong_key_raises(monkeypatch):
    ciphertext = encrypt_secret("JBSWY3DPEHPK3PXP")
    monkeypatch.setattr(settings, "mfa_encryption_key", "")
    monkeypatch.setattr(settings, "secret_key", "a-different-secret-key-for-derivation")
    with pytest.raises(InvalidToken):
        decrypt_secret(ciphertext)


def test_verify_totp_naive_datetime_treated_as_utc():
    naive = _at(1111111109).replace(tzinfo=None)
    assert totp_code(RFC_SECRET, at=naive) == totp_code(RFC_SECRET, at=_at(1111111109))


def test_constants():
    assert totp.MAX_CONFIRM_ATTEMPTS == 5
    assert totp.MAX_CHALLENGE_ATTEMPTS == 5
    assert totp.CHALLENGE_TTL_MINUTES == 5


def test_challenge_ttl_matches_settings_default():
    # The challenge JWT and row expiry both derive from this setting.
    assert settings.mfa_challenge_expire_minutes == 5
    assert timedelta(minutes=settings.mfa_challenge_expire_minutes) == timedelta(minutes=totp.CHALLENGE_TTL_MINUTES)
