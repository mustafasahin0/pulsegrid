"""Test fixtures: in-memory SQLite (aiosqlite) + ASGI transport client."""
import contextlib
import os
import re
from unittest import mock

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

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.api.v1 import status_subscribers  # noqa: E402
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


#: The confirm link ``send_subscription_confirmation`` emails, matched the way a
#: mail client reads it. ``token_urlsafe`` alphabet is the whole match class.
_TOKEN_IN_URL = re.compile(r"[?&]token=([A-Za-z0-9_-]+)")


def _new_confirmation_capture():
    """Return ``(mails, fake_send_email_alert)`` for the #98 double-opt-in mail.

    ``mails`` collects ``(recipients, body)`` per send. The mailer is patched on
    :mod:`app.api.v1.status_subscribers` and *not* on :mod:`app.worker`: that
    module resolved ``send_email_alert`` through its own namespace at import time
    (``from app.worker import send_email_alert``), so patching the worker never
    reaches it. ``test_issue98``'s ``_capture_sent`` patches the worker for the
    *incident fan-out* — a different call path, and both are wanted in one test.
    """
    mails: list[tuple[str, str]] = []

    async def fake_send_email_alert(to_addrs, subject, body):
        mails.append((",".join(to_addrs), body))
        return True

    return mails, fake_send_email_alert


def confirm_token_in(mails, endpoint: str) -> str:
    """The plaintext confirm token emailed to *endpoint* (latest mail wins).

    Asserts a mail carrying a token went out: a test that quietly got ``None``
    would pass for the wrong reason.
    """
    matches = [
        m.group(1)
        for addr, body in mails
        if addr == endpoint
        for m in [_TOKEN_IN_URL.search(body)]
        if m
    ]
    assert matches, f"no confirmation email was sent to {endpoint}"
    return matches[-1]


@contextlib.contextmanager
def captured_confirmation_mails():
    """Capture confirmation mails sent inside the block: ``with ... as mails``.

    For setup helpers that own the subscribe POST themselves, so the capture is
    scoped to exactly the send instead of being threaded through every caller.
    Tests that drive the whole flow can use the :func:`emailed_confirm_token`
    fixture instead. Both read the token the way its recipient does — out of the
    mail — which is the only place it exists since #403.
    """
    mails, fake_send = _new_confirmation_capture()
    with mock.patch.object(status_subscribers, "send_email_alert", fake_send):
        yield mails


@pytest.fixture
def emailed_confirm_token(monkeypatch):
    """Return ``fn(endpoint) -> str``: the plaintext confirm token emailed.

    Since #403 ``StatusSubscriber.confirm_token`` holds only a SHA-256 digest,
    so a test walking the #98 confirmation link has to take the token out of
    the mail rather than read it off the row. Presenting the column's contents
    must never activate anything — that is asserted in
    ``test_issue403_token_hash_at_rest.py``.
    """
    mails, fake_send = _new_confirmation_capture()
    monkeypatch.setattr(
        status_subscribers, "send_email_alert", fake_send, raising=True
    )
    return lambda endpoint: confirm_token_in(mails, endpoint)
