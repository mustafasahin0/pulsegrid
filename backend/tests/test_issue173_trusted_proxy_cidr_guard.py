"""Regression tests for issue #173: the non-development trust-all guardrail
must reject the CIDR equivalents of ``*`` (``0.0.0.0/0`` / ``::/0``), not just
the literal wildcard.

``Settings`` refuses ``TRUSTED_PROXY_HOSTS="*"`` outside development because
trusting every peer lets any client spoof ``X-Forwarded-For`` and mint a fresh
per-IP rate-limit bucket (issue #68). The CIDR form ``0.0.0.0/0`` (and ``::/0``
for IPv6) is the exact same trust-all configuration written as a network:
``ratelimit._is_trusted_proxy`` trusts every peer and hop inside it, and
``_client_ip`` then falls back to the left-most (client-supplied) XFF entry.
Before the fix the startup validator only blocked the literal ``*``, so
``TRUSTED_PROXY_HOSTS=0.0.0.0/0`` sailed through in production and re-enabled
XFF rate-limit spoofing plus audit-log IP poisoning.

Expected behaviour after the fix:

- Outside development, any trusted-proxy entry that is a prefixlen-0 network
  (``0.0.0.0/0``, ``::/0``, or an equivalently-written ``x.x.x.x/0``) is
  rejected at startup, mirroring the existing ``*`` rejection.
- Development still allows trust-all (the opt-in is deliberate there).
- Narrow, specific CIDRs and hostname entries remain allowed everywhere.
"""
import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from app.core.config import Settings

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
    # throwaway one so these proxy-guard tests exercise only their own rule.
    kwargs.setdefault("mfa_encryption_key", Fernet.generate_key().decode())
    return Settings(**kwargs)


def _production_trust_proxy(monkeypatch, hosts):
    """Build production Settings with a strong secret so the ONLY possible
    failure is the trusted-proxy guard (not the secret/database guards)."""
    return _settings(
        monkeypatch,
        environment="production",
        secret_key=STRONG_SECRET,
        database_url=STRONG_DB_URL,
        trusted_proxy_hosts=hosts,
    )


# --- The guardrail must reject CIDR trust-all equivalents --------------------

def test_production_rejects_trust_all_ipv4_cidr(monkeypatch):
    with pytest.raises(ValidationError) as excinfo:
        _production_trust_proxy(monkeypatch, "0.0.0.0/0")
    assert "TRUSTED_PROXY_HOSTS" in str(excinfo.value)


def test_production_rejects_trust_all_ipv6_cidr(monkeypatch):
    with pytest.raises(ValidationError) as excinfo:
        _production_trust_proxy(monkeypatch, "::/0")
    assert "TRUSTED_PROXY_HOSTS" in str(excinfo.value)


def test_production_rejects_trust_all_cidr_with_host_bits(monkeypatch):
    # ip_network(..., strict=False) normalises 1.2.3.4/0 to 0.0.0.0/0, which
    # _is_trusted_proxy then treats as trust-all; the guard must catch it too.
    with pytest.raises(ValidationError) as excinfo:
        _production_trust_proxy(monkeypatch, "1.2.3.4/0")
    assert "TRUSTED_PROXY_HOSTS" in str(excinfo.value)


def test_production_rejects_trust_all_cidr_among_specific_entries(monkeypatch):
    # A trust-all entry hidden beside an otherwise-narrow CIDR is still
    # trust-all: the whole list grants every peer.
    with pytest.raises(ValidationError) as excinfo:
        _production_trust_proxy(monkeypatch, "10.0.0.0/8, 0.0.0.0/0")
    assert "TRUSTED_PROXY_HOSTS" in str(excinfo.value)


def test_non_development_rejects_trust_all_cidr(monkeypatch):
    # The guard bites for every non-development environment (staging, prod…),
    # not only the literal "production".
    with pytest.raises(ValidationError) as excinfo:
        _settings(
            monkeypatch,
            environment="staging",
            secret_key=STRONG_SECRET,
            database_url=STRONG_DB_URL,
            trusted_proxy_hosts="0.0.0.0/0",
        )
    assert "TRUSTED_PROXY_HOSTS" in str(excinfo.value)


# --- The existing literal-wildcard rejection must keep working ---------------

def test_production_still_rejects_literal_wildcard(monkeypatch):
    with pytest.raises(ValidationError) as excinfo:
        _production_trust_proxy(monkeypatch, "*")
    assert "TRUSTED_PROXY_HOSTS" in str(excinfo.value)


# --- Legitimate configurations must NOT be over-rejected --------------------

def test_development_allows_trust_all_cidr(monkeypatch):
    # Trust-all is a deliberate opt-in in development; the guard only bites
    # outside development.
    settings = _settings(
        monkeypatch,
        environment="development",
        trusted_proxy_hosts="0.0.0.0/0",
    )
    assert settings.trusted_proxy_list == ["0.0.0.0/0"]


def test_production_allows_specific_cidr(monkeypatch):
    # A narrow, specific CIDR is a legitimate trusted-proxy configuration.
    settings = _production_trust_proxy(monkeypatch, "10.0.0.0/8")
    assert settings.trusted_proxy_list == ["10.0.0.0/8"]


def test_production_allows_hostname_entry(monkeypatch):
    # Non-IP entries (hostnames / test transport labels) are matched exactly
    # by _is_trusted_proxy and must not be rejected by the CIDR guard.
    settings = _production_trust_proxy(monkeypatch, "proxy.internal")
    assert settings.trusted_proxy_list == ["proxy.internal"]


def test_production_allows_mixed_ip_and_hostname_entries(monkeypatch):
    settings = _production_trust_proxy(monkeypatch, "10.0.0.2, proxy.internal")
    assert settings.trusted_proxy_list == ["10.0.0.2", "proxy.internal"]
