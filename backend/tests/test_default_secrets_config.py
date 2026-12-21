"""Regression tests for issue #63: public default SECRET_KEY / DB password
and demo account seeded by default.

Outside development the application must refuse to start with the known
public defaults (copied from .env.example), and demo seeding must default
off — and must never run in production.
"""
import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from app.core.config import KNOWN_INSECURE_SECRET_KEYS, Settings

KNOWN_SECRET = "change-me-generate-with-openssl-rand-hex-32"
KNOWN_DB_PASSWORD = "change-me-strong-password"
STRONG_SECRET = "a-different-strong-secret-generated-for-production-0123456789"
STRONG_DB_URL = (
    "postgresql+asyncpg://pulsegrid:a-different-strong-db-password"
    "@db:5432/pulsegrid"
)
KNOWN_DB_URL = (
    f"postgresql+asyncpg://pulsegrid:{KNOWN_DB_PASSWORD}@db:5432/pulsegrid"
)


def _settings(monkeypatch, **kwargs):
    # Isolate from the suite-wide env (conftest sets SECRET_KEY /
    # SEED_DEMO_DATA) and from any local .env file.
    for var in ("SECRET_KEY", "SEED_DEMO_DATA", "DATABASE_URL", "ENVIRONMENT"):
        monkeypatch.delenv(var, raising=False)
    kwargs.setdefault("_env_file", None)
    # Non-development Settings now also require an MFA Fernet key; supply a
    # throwaway one so these secret-guard tests exercise only their own rule.
    kwargs.setdefault("mfa_encryption_key", Fernet.generate_key().decode())
    return Settings(**kwargs)


def test_known_secret_is_still_recognised_as_insecure():
    assert KNOWN_SECRET in KNOWN_INSECURE_SECRET_KEYS


def test_production_rejects_known_default_secret_key(monkeypatch):
    with pytest.raises(ValidationError):
        _settings(
            monkeypatch,
            environment="production",
            secret_key=KNOWN_SECRET,
            database_url=STRONG_DB_URL,
        )


def test_production_rejects_unset_secret_key(monkeypatch):
    with pytest.raises(ValidationError):
        _settings(
            monkeypatch,
            environment="production",
            secret_key="",
            database_url=STRONG_DB_URL,
        )


def test_non_development_rejects_known_default_secret_key(monkeypatch):
    with pytest.raises(ValidationError):
        _settings(
            monkeypatch,
            environment="staging",
            secret_key=KNOWN_SECRET,
            database_url=STRONG_DB_URL,
        )


def test_production_rejects_known_default_database_password(monkeypatch):
    with pytest.raises(ValidationError):
        _settings(
            monkeypatch,
            environment="production",
            secret_key=STRONG_SECRET,
            database_url=KNOWN_DB_URL,
        )


def test_production_with_strong_secrets_is_accepted(monkeypatch):
    settings = _settings(
        monkeypatch,
        environment="production",
        secret_key=STRONG_SECRET,
        database_url=STRONG_DB_URL,
    )
    assert settings.secret_key == STRONG_SECRET
    assert settings.seed_demo_data is False


def test_development_allows_known_defaults(monkeypatch):
    # Local development keeps working with the .env.example placeholders;
    # the guard only bites outside development.
    settings = _settings(
        monkeypatch,
        environment="development",
        secret_key=KNOWN_SECRET,
        database_url=KNOWN_DB_URL,
    )
    assert settings.secret_key == KNOWN_SECRET


def test_seed_demo_data_defaults_false_outside_development(monkeypatch):
    settings = _settings(
        monkeypatch,
        environment="staging",
        secret_key=STRONG_SECRET,
        database_url=STRONG_DB_URL,
    )
    assert settings.seed_demo_data is False


def test_seed_demo_data_defaults_true_in_development(monkeypatch):
    settings = _settings(
        monkeypatch,
        environment="development",
        secret_key=STRONG_SECRET,
        database_url=STRONG_DB_URL,
    )
    assert settings.seed_demo_data is True


def test_production_rejects_explicit_demo_seeding(monkeypatch):
    with pytest.raises(ValidationError):
        _settings(
            monkeypatch,
            environment="production",
            secret_key=STRONG_SECRET,
            database_url=STRONG_DB_URL,
            seed_demo_data=True,
        )


@pytest.mark.asyncio
async def test_seed_function_refuses_to_seed_in_production(monkeypatch):
    # Defence in depth: even if a caller invokes it directly (bypassing the
    # lifespan flag), the seed must not create the demo owner in production.
    from app import seed as seed_module

    monkeypatch.setattr(seed_module.settings, "environment", "production")
    assert await seed_module.seed_demo_data() is False


def test_billing_grace_days_bounds(monkeypatch):
    for bad in (0, 31):
        with pytest.raises(ValidationError):
            _settings(monkeypatch, stripe_grace_days=bad)
    # Upper and lower bounds are accepted.
    assert _settings(monkeypatch, stripe_grace_days=1).stripe_grace_days == 1
    assert _settings(monkeypatch, stripe_grace_days=30).stripe_grace_days == 30


def test_billing_dunning_interval_bounds(monkeypatch):
    for bad in (299, 86401):
        with pytest.raises(ValidationError):
            _settings(monkeypatch, billing_dunning_interval_seconds=bad)
    assert (
        _settings(monkeypatch, billing_dunning_interval_seconds=300).billing_dunning_interval_seconds
        == 300
    )
    assert (
        _settings(monkeypatch, billing_dunning_interval_seconds=86400).billing_dunning_interval_seconds
        == 86400
    )
