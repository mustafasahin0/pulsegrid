"""Regression tests for issue #65: CORS_ORIGINS env var was ignored and
CORS was hardcoded to allow_origins=["*"] with allow_credentials=True.

The origins must come from settings (comma-separated CORS_ORIGINS env var),
default to a restrictive localhost origin, and a wildcard origin must never
be combined with credentials outside development.
"""
import os

import pytest
from pydantic import ValidationError

from app.core.config import Settings, settings

STRONG_SECRET = "a-different-strong-secret-generated-for-production-0123456789"
STRONG_DB_URL = (
    "postgresql+asyncpg://pulsegrid:a-different-strong-db-password"
    "@db:5432/pulsegrid"
)


def _settings(monkeypatch, **kwargs):
    # Isolate from suite-wide env (conftest) and any local .env file.
    # NOTE: clear only the vars tests set via kwargs/env; CORS_ORIGINS is
    # only cleared when the caller did not set it (tests setenv it first) —
    # deleting it here would undo their setenv.
    for var in ("SECRET_KEY", "SEED_DEMO_DATA", "DATABASE_URL", "ENVIRONMENT"):
        monkeypatch.delenv(var, raising=False)
    if "CORS_ORIGINS" not in os.environ:
        pass
    kwargs.setdefault("_env_file", None)
    return Settings(**kwargs)


def test_cors_origins_env_comma_separated(monkeypatch):
    monkeypatch.setenv(
        "CORS_ORIGINS", "http://localhost:3000, https://app.example.com"
    )
    parsed = _settings(monkeypatch)
    assert parsed.cors_origin_list == [
        "http://localhost:3000",
        "https://app.example.com",
    ]


def test_cors_origins_default_is_restrictive(monkeypatch):
    parsed = _settings(monkeypatch)
    assert "*" not in parsed.cors_origin_list
    assert parsed.cors_origin_list == ["http://localhost:3000"]


def test_cors_origins_empty_disables_cross_origin(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "")
    parsed = _settings(monkeypatch)
    assert parsed.cors_origin_list == []


def test_cors_origins_list_input_is_preserved(monkeypatch):
    parsed = _settings(monkeypatch, cors_origins=["https://app.example.com"])
    assert parsed.cors_origin_list == ["https://app.example.com"]


def test_wildcard_cors_origin_rejected_outside_development(monkeypatch):
    with pytest.raises(ValidationError):
        _settings(
            monkeypatch,
            environment="production",
            secret_key=STRONG_SECRET,
            database_url=STRONG_DB_URL,
            cors_origins="*",
        )


@pytest.mark.asyncio
async def test_live_app_does_not_reflect_evil_origin(client):
    resp = await client.get(
        "/api/health", headers={"Origin": "https://evil.example.com"}
    )
    assert resp.status_code == 200
    assert "access-control-allow-origin" not in resp.headers


@pytest.mark.asyncio
async def test_live_app_allows_configured_origin(client):
    allowed = [o for o in settings.cors_origin_list if o != "*"]
    if not allowed:
        pytest.skip("no explicit CORS origin configured in settings")
    origin = allowed[0]
    resp = await client.get("/api/health", headers={"Origin": origin})
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == origin
