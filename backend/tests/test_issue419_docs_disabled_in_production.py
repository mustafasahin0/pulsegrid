"""Regression tests for issue #419: FastAPI /docs, /redoc and
/openapi.json were publicly exposed in production.

Docs and the OpenAPI schema publish the full API surface unauthenticated.
They must be disabled (404) when ENVIRONMENT is production/prod and still
served in development/test. Other public surfaces (/api/health) are
unaffected.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

from app.main import _docs_config

BACKEND_DIR = Path(__file__).resolve().parents[1]

_PROBE = """
import asyncio, json
from httpx import ASGITransport, AsyncClient
from app.main import app

async def main():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        out = {}
        for path in ("/docs", "/redoc", "/openapi.json", "/api/health"):
            out[path] = (await c.get(path)).status_code
        print(json.dumps(out))

asyncio.run(main())
"""


def _probe(environment: str) -> dict[str, int]:
    """Import the app fresh in a subprocess under ``environment`` and GET
    the docs surfaces (ASGITransport does not run lifespan)."""
    env = {
        **os.environ,
        "DATABASE_URL": "sqlite+aiosqlite:///:memory:",
        "SECRET_KEY": "test-secret-key-0123456789abcdef0123456789abcdef",
        "SEED_DEMO_DATA": "false",
        "REDIS_URL": "redis://127.0.0.1:1/0",
        "ENVIRONMENT": environment,
        # Non-development Settings now require an MFA Fernet key.
        "MFA_ENCRYPTION_KEY": Fernet.generate_key().decode(),
    }
    result = subprocess.run(
        [sys.executable, "-c", _PROBE],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr[-2000:]
    return json.loads(result.stdout.strip().splitlines()[-1])


@pytest.mark.parametrize("environment", ["production", "prod", "Production", " PROD "])
def test_docs_config_disabled_in_production(environment):
    assert _docs_config(environment) == {
        "docs_url": None,
        "redoc_url": None,
        "openapi_url": None,
    }


@pytest.mark.parametrize(
    "environment", ["development", "dev", "local", "test", "testing", ""]
)
def test_docs_config_enabled_outside_production(environment):
    assert _docs_config(environment) == {}


def test_docs_return_404_in_production():
    codes = _probe("production")
    assert codes["/docs"] == 404
    assert codes["/redoc"] == 404
    assert codes["/openapi.json"] == 404
    assert codes["/api/health"] == 200


def test_docs_return_404_for_prod_alias():
    codes = _probe("prod")
    assert codes["/docs"] == 404
    assert codes["/redoc"] == 404
    assert codes["/openapi.json"] == 404


def test_docs_served_in_development():
    codes = _probe("development")
    assert codes["/docs"] == 200
    assert codes["/redoc"] == 200
    assert codes["/openapi.json"] == 200
    assert codes["/api/health"] == 200
