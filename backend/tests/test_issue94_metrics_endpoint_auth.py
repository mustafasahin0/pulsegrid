"""Issue #94: ``/api/metrics`` must not be scrapable by an anonymous caller.

The Prometheus scrape endpoint is served by the application itself
(``app/main.py``) and nginx proxies every ``/api/`` path to the backend, so
before this fix any unauthenticated internet client could read the default
process/runtime collector series (memory, CPU, open fds, platform) through
the published nginx entry point — and the loopback-published backend port
offered the same anonymous path straight to the app, bypassing the proxy
entirely. That exposure aids fingerprinting and capacity probing of the host
running the stack.

The endpoint now requires the ``METRICS_TOKEN`` scrape secret presented as
``Authorization: Bearer <token>``:

- token missing or wrong  -> ``401`` (+ ``WWW-Authenticate: Bearer``)
- ``METRICS_TOKEN`` unset -> ``403``: unconfigured fails *closed*, it never
  means "open to the world"
- correct token           -> ``200`` ``text/plain`` Prometheus exposition

The guard lives in the handler rather than in the proxy, so both entry
points (nginx and a direct request to the backend container) are covered by
the same check; the live nginx path is covered by ``scripts/e2e-smoke.sh``.
"""

from httpx import ASGITransport, AsyncClient

from app.core.config import settings
from app.main import app

SCRAPE_TOKEN = "issue94-test-scrape-token-0123456789abcdef"


def _anonymous() -> AsyncClient:
    """A client with no credentials at all — the anonymous internet caller."""
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_anonymous_scrape_is_rejected(client, monkeypatch):
    """The reported bug: an unauthenticated GET must not return metrics."""
    monkeypatch.setattr(settings, "metrics_token", SCRAPE_TOKEN, raising=False)

    resp = await client.get("/api/metrics")

    assert resp.status_code == 401, resp.text
    assert resp.headers.get("www-authenticate") == "Bearer"
    # No collector series may leak in the rejection body either.
    assert "# HELP" not in resp.text
    assert "# TYPE" not in resp.text


async def test_anonymous_scrape_rejected_via_fresh_client(client, monkeypatch):
    """Same check without the shared fixture client (no inherited headers)."""
    monkeypatch.setattr(settings, "metrics_token", SCRAPE_TOKEN, raising=False)

    async with _anonymous() as ac:
        resp = await ac.get("/api/metrics")

    assert resp.status_code == 401, resp.text


async def test_unconfigured_token_fails_closed(client, monkeypatch):
    """An empty METRICS_TOKEN disables the endpoint instead of opening it."""
    monkeypatch.setattr(settings, "metrics_token", "", raising=False)

    resp = await client.get("/api/metrics")

    assert resp.status_code == 403, resp.text
    assert "# HELP" not in resp.text


async def test_whitespace_only_token_fails_closed(client, monkeypatch):
    """A blank/whitespace token is treated as unconfigured, never as a match."""
    monkeypatch.setattr(settings, "metrics_token", "   ", raising=False)

    resp = await client.get("/api/metrics", headers=_bearer("   "))

    assert resp.status_code == 403, resp.text


async def test_wrong_token_is_rejected(client, monkeypatch):
    monkeypatch.setattr(settings, "metrics_token", SCRAPE_TOKEN, raising=False)

    resp = await client.get("/api/metrics", headers=_bearer("not-the-scrape-token"))

    assert resp.status_code == 401, resp.text


async def test_token_in_query_string_is_not_accepted(client, monkeypatch):
    """Credentials never ride in the URL (issue #79: they land in access
    logs and proxy history), so the scrape secret is header-only."""
    monkeypatch.setattr(settings, "metrics_token", SCRAPE_TOKEN, raising=False)

    resp = await client.get(f"/api/metrics?token={SCRAPE_TOKEN}")

    assert resp.status_code == 401, resp.text


async def test_non_bearer_scheme_is_not_accepted(client, monkeypatch):
    """Only ``Authorization: Bearer <token>`` authenticates the scrape."""
    monkeypatch.setattr(settings, "metrics_token", SCRAPE_TOKEN, raising=False)

    for header in (
        {"Authorization": f"Basic {SCRAPE_TOKEN}"},
        {"Authorization": SCRAPE_TOKEN},
        {"X-API-Key": SCRAPE_TOKEN},
    ):
        resp = await client.get("/api/metrics", headers=header)
        assert resp.status_code == 401, (header, resp.status_code, resp.text)


async def test_configured_token_scrape_still_works(client, monkeypatch):
    """The sanctioned consumer must keep working: a scraper that presents
    METRICS_TOKEN still gets the full exposition."""
    monkeypatch.setattr(settings, "metrics_token", SCRAPE_TOKEN, raising=False)

    resp = await client.get("/api/metrics", headers=_bearer(SCRAPE_TOKEN))

    assert resp.status_code == 200, resp.text
    assert "text/plain" in resp.headers["content-type"]
    assert "# HELP" in resp.text or "# TYPE" in resp.text


async def test_probe_endpoints_stay_public(client, monkeypatch):
    """Over-fixing guard: the liveness/readiness probes that the container
    healthchecks and orchestrators poll must not become token-gated along
    with the metrics endpoint."""
    monkeypatch.setattr(settings, "metrics_token", SCRAPE_TOKEN, raising=False)

    health = await client.get("/api/health")
    assert health.status_code == 200, health.text
    assert health.json()["status"] == "ok"

    ready = await client.get("/api/ready")
    assert ready.status_code in (200, 503), ready.text
