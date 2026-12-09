"""Test fixtures: in-memory SQLite (aiosqlite) + ASGI transport client."""
import os

# Must be set BEFORE importing the app so the engine is created for SQLite.
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
os.environ["SECRET_KEY"] = "test-secret-key-0123456789abcdef0123456789abcdef"
os.environ["SEED_DEMO_DATA"] = "false"
# Point Redis at a dead port: realtime paths must fail fast and degrade
# gracefully (tests run without Redis; WS streaming tests fake the pubsub).
os.environ["REDIS_URL"] = "redis://127.0.0.1:1/0"
# Legacy tests bind loopback servers / use 127.0.0.1 targets as fake
# public endpoints; the suite-wide SSRF opt-in keeps those working.
# tests/test_ssrf_protection.py forces the production guard back on.
os.environ["SSRF_ALLOW_PRIVATE_TARGETS"] = "true"

import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.core.database import engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402

REGISTER_PAYLOAD = {
    "email": "owner@test.io",
    "password": "supersecret1",
    "full_name": "Test Owner",
    "org_name": "Test Org",
}


@pytest_asyncio.fixture
async def client():
    """Fresh schema + HTTP client for each test."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


@pytest_asyncio.fixture
async def auth_client(client):
    """Client authenticated as the org owner (registered on the fly)."""
    resp = await client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)
    assert resp.status_code == 201, resp.text
    token = resp.json()["access_token"]
    client.headers["Authorization"] = f"Bearer {token}"
    return client
