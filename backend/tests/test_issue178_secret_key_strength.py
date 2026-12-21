"""Regression tests for issue #178: the non-development SECRET_KEY
guardrail must enforce a minimum strength, not only reject the known
public placeholders.

``Settings`` refuses ``KNOWN_INSECURE_SECRET_KEYS`` (empty / the
``.env.example`` placeholder) outside development, and the error message
promises a "strong generated secret (e.g. ``openssl rand -hex 32``)" —
but any *other* value passed startup validation, including a
one-character or dictionary secret. HS256 JWTs are signed and verified
with ``settings.secret_key`` alone (``app/core/security.py``), so a
short production key can be brute-forced offline from one captured token
and then used to forge tokens for any user, including org owners.

Expected behaviour after the fix:

- Outside development, a SECRET_KEY shorter than 32 characters
  (``MIN_SECRET_KEY_LENGTH`` in ``app/core/config.py``) is rejected at
  startup — in ``production`` and in any other non-development
  environment.
- A secret of at least 32 characters is still accepted.
- Development environments keep allowing trivial local keys, so local
  development and the test suite stay usable.
"""
import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from app.core.config import Settings

# Mirrors MIN_SECRET_KEY_LENGTH in app/core/config.py; kept literal here so
# the boundary tests pin the agreed minimum even if the constant is renamed.
MIN_LENGTH = 32

STRONG_SECRET = "a-different-strong-secret-generated-for-production-0123456789"
STRONG_DB_URL = (
    "postgresql+asyncpg://pulsegrid:a-different-strong-db-password"
    "@db:5432/pulsegrid"
)


def _settings(monkeypatch, **kwargs):
    # Isolate from the suite-wide env (conftest sets SECRET_KEY /
    # SEED_DEMO_DATA) and from any local .env file, mirroring
    # test_default_secrets_config.py.
    for var in ("SECRET_KEY", "SEED_DEMO_DATA", "DATABASE_URL", "ENVIRONMENT"):
        monkeypatch.delenv(var, raising=False)
    kwargs.setdefault("_env_file", None)
    # Non-development Settings now also require an MFA Fernet key; supply a
    # throwaway one so these secret-strength tests exercise only their rule.
    kwargs.setdefault("mfa_encryption_key", Fernet.generate_key().decode())
    return Settings(**kwargs)


def test_production_rejects_one_char_secret(monkeypatch):
    # The core defect: any non-placeholder value passed the old validator.
    with pytest.raises(ValidationError):
        _settings(
            monkeypatch,
            environment="production",
            secret_key="x",
            database_url=STRONG_DB_URL,
        )


def test_production_rejects_short_dictionary_secret(monkeypatch):
    with pytest.raises(ValidationError):
        _settings(
            monkeypatch,
            environment="production",
            secret_key="password123",
            database_url=STRONG_DB_URL,
        )


def test_production_rejects_secret_one_char_below_minimum(monkeypatch):
    with pytest.raises(ValidationError):
        _settings(
            monkeypatch,
            environment="production",
            secret_key="s" * (MIN_LENGTH - 1),
            database_url=STRONG_DB_URL,
        )


def test_production_rejects_whitespace_padded_short_secret(monkeypatch):
    # Length is measured after stripping, like the known-placeholder
    # check, so whitespace cannot smuggle a short key past the guard.
    with pytest.raises(ValidationError):
        _settings(
            monkeypatch,
            environment="production",
            secret_key="  short  ",
            database_url=STRONG_DB_URL,
        )


def test_production_accepts_secret_at_minimum_length(monkeypatch):
    settings = _settings(
        monkeypatch,
        environment="production",
        secret_key="s" * MIN_LENGTH,
        database_url=STRONG_DB_URL,
    )
    assert settings.secret_key == "s" * MIN_LENGTH


def test_production_accepts_openssl_style_hex_secret(monkeypatch):
    # `openssl rand -hex 32` yields 64 hex chars — the exact recipe the
    # validator's own error message recommends.
    secret = "0123456789abcdef" * 4
    settings = _settings(
        monkeypatch,
        environment="production",
        secret_key=secret,
        database_url=STRONG_DB_URL,
    )
    assert settings.secret_key == secret


def test_non_development_rejects_short_secret(monkeypatch):
    # The guard covers every non-development environment, not just
    # "production" (staging signs real tokens too).
    with pytest.raises(ValidationError):
        _settings(
            monkeypatch,
            environment="staging",
            secret_key="also-too-short",
            database_url=STRONG_DB_URL,
        )


def test_development_allows_short_secret(monkeypatch):
    # Local development must stay usable with a trivial local key.
    settings = _settings(
        monkeypatch,
        environment="development",
        secret_key="local-dev",
        database_url=STRONG_DB_URL,
    )
    assert settings.secret_key == "local-dev"


def test_known_long_placeholder_still_rejected_by_membership(monkeypatch):
    # The 44-char .env.example placeholder is longer than the minimum, so
    # only the KNOWN_INSECURE_SECRET_KEYS membership check can reject it —
    # both guards must keep working together.
    with pytest.raises(ValidationError):
        _settings(
            monkeypatch,
            environment="production",
            secret_key="change-me-generate-with-openssl-rand-hex-32",
            database_url=STRONG_DB_URL,
        )
