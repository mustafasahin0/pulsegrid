"""Regression tests for issue #189: the public ping and ingest endpoints
must be rate limited.

``GET|POST /api/v1/ping/{token}`` and ``POST /api/v1/ingest/{ingest_token}``
were the only state-changing public routes with no throttling: a leaked
token could be hammered to auto-resolve incidents, storm alerts, or grow the
events/incidents tables without bound, and unauthenticated token guessing
got unlimited free lookups.

Fix: ``RateLimitMiddleware`` keys two buckets per request for these
surfaces — a per-token bucket (bounds what one credential can do per window
from ANY source IP) and a per-client-IP bucket (bounds token guessing and
single-source floods across many tokens). The per-token bucket is checked
first, so a request denied by its own token budget does not also consume the
shared per-IP budget (a flooded token must not throttle every other sender
behind the same address).

Expected behaviour after the fix:

- Beyond the bucket limit: 429 with ``Retry-After``, rejected at the
  middleware before the route runs (no check-in recorded, no event stored).
- Ping and ingest have separate bucket namespaces (a ping flood does not
  throttle ingest from the same peer, and vice versa).
- Each token has its own bucket; each client IP has its own bucket.
- Normal cadences (a cron ping per minute, Alertmanager re-notifications on
  group intervals) sit far below the configured defaults, so legitimate
  traffic is unaffected.
- Fail-open is preserved: a broken counter backend never 429s a request.
"""
import hashlib

from app.core import ratelimit
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models import Heartbeat

BASE = "/api/v1/inbound-integrations"
PING = "/api/v1/ping"
INGEST = "/api/v1/ingest"


# --- Helpers -----------------------------------------------------------------
def _freeze_window(monkeypatch):
    """Freeze time inside one epoch-aligned fixed window (see
    test_auth_rate_limit_enforced_with_in_memory_counter): the counters
    reset on window rollover, which would make enforcement racy."""
    monkeypatch.setattr(ratelimit.time, "time", lambda: 1_700_000_100.0)


def _set_ingest_limits(monkeypatch, *, token: int, ip: int):
    """Swap the issue-#189 ingest-class counters for in-memory ones.

    ``raising=False`` keeps these tests meaningful while the fix is absent
    (the pre-fix middleware never reads these globals, so every request is
    served and the 429 assertions fail loudly instead of erroring).
    """
    monkeypatch.setattr(
        ratelimit,
        "_ingest_token_limiter",
        ratelimit.InMemoryRateLimiter(limit=token, window_seconds=60),
        raising=False,
    )
    monkeypatch.setattr(
        ratelimit,
        "_ingest_ip_limiter",
        ratelimit.InMemoryRateLimiter(limit=ip, window_seconds=60),
        raising=False,
    )


async def _create_heartbeat(client, name="Nightly backup"):
    resp = await client.post("/api/v1/heartbeats", json={"name": name})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_integration(client, name="Sentry", **overrides):
    resp = await client.post(
        BASE, json={"name": name, "auto_create_incident": False, **overrides}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


# --- Enforcement through the real ASGI stack ----------------------------------
async def test_ping_rate_limit_enforced(auth_client, monkeypatch):
    _freeze_window(monkeypatch)
    _set_ingest_limits(monkeypatch, token=3, ip=100)
    hb = await _create_heartbeat(auth_client)

    codes = []
    for i in range(4):
        resp = await auth_client.post(
            f"{PING}/{hb['token']}", content=f"run={i}".encode()
        )
        codes.append(resp.status_code)
    # The first `limit` pings reach the route; the next is rejected at the
    # middleware with 429 + Retry-After.
    assert codes == [200, 200, 200, 429]

    blocked = await auth_client.post(f"{PING}/{hb['token']}", content=b"run=4")
    assert blocked.status_code == 429
    assert 1 <= int(blocked.headers["retry-after"]) <= 60

    # The 429'd requests never reached the route: the stored payload is
    # still the last ALLOWED one (no state change for a rejected request).
    async with AsyncSessionLocal() as db:
        row = await db.get(Heartbeat, hb["id"])
    assert row.last_payload == "run=2"


async def test_ingest_rate_limit_enforced(auth_client, monkeypatch):
    _freeze_window(monkeypatch)
    _set_ingest_limits(monkeypatch, token=3, ip=100)
    integ = await _create_integration(auth_client)

    codes = []
    for i in range(4):
        resp = await auth_client.post(
            f"{INGEST}/{integ['ingest_token']}",
            json={"title": f"alert {i}", "external_id": f"ext-{i}"},
        )
        codes.append(resp.status_code)
    assert codes == [200, 200, 200, 429]

    blocked = await auth_client.post(
        f"{INGEST}/{integ['ingest_token']}", json={"title": "blocked"}
    )
    assert blocked.status_code == 429
    assert 1 <= int(blocked.headers["retry-after"]) <= 60


async def test_ping_and_ingest_buckets_are_separate(auth_client, monkeypatch):
    _freeze_window(monkeypatch)
    _set_ingest_limits(monkeypatch, token=2, ip=100)
    hb = await _create_heartbeat(auth_client)
    integ = await _create_integration(auth_client)

    # Exhaust the ping buckets.
    for _ in range(2):
        assert (await auth_client.get(f"{PING}/{hb['token']}")).status_code == 200
    assert (await auth_client.get(f"{PING}/{hb['token']}")).status_code == 429
    # The ingest namespace is untouched by the ping flood: still served.
    resp = await auth_client.post(
        f"{INGEST}/{integ['ingest_token']}", json={"title": "ok"}
    )
    assert resp.status_code == 200


async def test_token_bucket_is_scoped_per_token(auth_client, monkeypatch):
    _freeze_window(monkeypatch)
    # Token budget 2, shared IP budget 3.
    _set_ingest_limits(monkeypatch, token=2, ip=3)
    hb1 = await _create_heartbeat(auth_client, "Job A")
    hb2 = await _create_heartbeat(auth_client, "Job B")
    hb3 = await _create_heartbeat(auth_client, "Job C")

    assert (await auth_client.get(f"{PING}/{hb1['token']}")).status_code == 200
    assert (await auth_client.get(f"{PING}/{hb1['token']}")).status_code == 200
    # Token A's own bucket is full -> 429 for token A only.
    assert (await auth_client.get(f"{PING}/{hb1['token']}")).status_code == 429
    # The denial came from the TOKEN bucket and must not have consumed the
    # shared IP budget: token B (fresh bucket) still fits under IP 3/3. A
    # per-IP-first check order would burn the IP hit here and 429 token B.
    assert (await auth_client.get(f"{PING}/{hb2['token']}")).status_code == 200
    # IP budget is now exhausted -> token C is blocked by the per-IP bucket
    # even though its own token bucket is fresh.
    assert (await auth_client.get(f"{PING}/{hb3['token']}")).status_code == 429


async def test_per_ip_bucket_bounds_multi_token_flood(auth_client, monkeypatch):
    _freeze_window(monkeypatch)
    # Per-token budget loose; the shared IP budget is the bound.
    _set_ingest_limits(monkeypatch, token=100, ip=2)
    hbs = [await _create_heartbeat(auth_client, f"Job {i}") for i in range(3)]

    assert (await auth_client.get(f"{PING}/{hbs[0]['token']}")).status_code == 200
    assert (await auth_client.get(f"{PING}/{hbs[1]['token']}")).status_code == 200
    # Third DISTINCT token from the same peer: every token bucket is fresh,
    # but the per-IP bucket is full — unauthenticated token guessing and
    # multi-token floods from one source are bounded.
    assert (await auth_client.get(f"{PING}/{hbs[2]['token']}")).status_code == 429
    # Even unknown-token guesses are rejected at the middleware (429 before
    # the route's 404) — guessing gets no free lookups once the IP is full.
    assert (await auth_client.get(f"{PING}/does-not-exist")).status_code == 429


async def test_fails_open_when_ingest_counter_backend_errors(
    auth_client, monkeypatch
):
    class BrokenLimiter:
        async def hit(self, key: str) -> tuple[bool, int]:
            raise RuntimeError("counter backend unavailable")

    monkeypatch.setattr(
        ratelimit, "_ingest_token_limiter", BrokenLimiter(), raising=False
    )
    monkeypatch.setattr(
        ratelimit, "_ingest_ip_limiter", BrokenLimiter(), raising=False
    )
    hb = await _create_heartbeat(auth_client)
    resp = await auth_client.get(f"{PING}/{hb['token']}")
    # Fail-open (issue #68 discipline): the request is processed, not 429'd.
    assert resp.status_code == 200


# --- Key/dispatch unit level --------------------------------------------------
def _scope(path, peer="203.0.113.9", method="GET"):
    return {
        "type": "http",
        "method": method,
        "path": path,
        "headers": [],
        "client": (peer, 12345),
    }


def test_keys_ping_path():
    keys = ratelimit._rate_limit_keys(_scope("/api/v1/ping/abc123"))
    assert len(keys) == 2
    token_key, ip_key = keys
    digest = hashlib.sha256(b"abc123").hexdigest()[:32]
    assert token_key == f"ping:token:{digest}"
    assert ip_key == "ping:ip:203.0.113.9"
    # The token IS the credential; counter keys are Redis-readable, so the
    # key must carry a hash of it, never the token itself.
    assert "abc123" not in token_key


def test_keys_ingest_path():
    keys = ratelimit._rate_limit_keys(
        _scope("/api/v1/ingest/tok-9", method="POST")
    )
    assert keys[0] == (
        f"ingest:token:{hashlib.sha256(b'tok-9').hexdigest()[:32]}"
    )
    assert keys[1] == "ingest:ip:203.0.113.9"


def test_keys_auth_and_status_unchanged():
    assert ratelimit._rate_limit_keys(
        _scope("/api/v1/auth/login", method="POST")
    ) == ("auth:203.0.113.9",)
    assert ratelimit._rate_limit_keys(
        _scope("/api/v1/status/test-org/subscribe", method="POST")
    ) == ("status:203.0.113.9",)
    assert ratelimit._rate_limit_keys(_scope("/api/v1/status/test-org")) == ()
    assert (
        ratelimit._rate_limit_keys(_scope("/api/v1/status/test-org/badge.svg"))
        == ()
    )
    assert ratelimit._rate_limit_keys(
        _scope("/api/v1/public/status/test-org/subscribe", method="POST")
    ) == ("status:203.0.113.9",)


def test_keys_ping_ingest_require_exact_prefix_and_token():
    # No token segment -> no route -> nothing to protect (stays unlimited).
    assert ratelimit._rate_limit_keys(_scope("/api/v1/ping")) == ()
    assert ratelimit._rate_limit_keys(_scope("/api/v1/ping/")) == ()
    assert ratelimit._rate_limit_keys(_scope("/api/v1/ingest")) == ()
    # A sibling prefix must not be caught by accident.
    assert ratelimit._rate_limit_keys(_scope("/api/v1/ping-domains")) == ()
    assert ratelimit._rate_limit_keys(_scope("/api/v1/ingest-x")) == ()


def test_keys_token_bucket_follows_token_not_peer():
    a = ratelimit._rate_limit_keys(
        _scope("/api/v1/ping/samesecret", peer="198.51.100.1")
    )
    b = ratelimit._rate_limit_keys(
        _scope("/api/v1/ping/samesecret", peer="198.51.100.2")
    )
    assert a[0] == b[0]  # same token -> same bucket from any source IP
    assert a[1] != b[1]  # ...but distinct per-IP buckets
    c = ratelimit._rate_limit_keys(
        _scope("/api/v1/ping/otherscret", peer="198.51.100.1")
    )
    assert c[0] != a[0]  # different token -> different bucket


def test_keys_extra_segment_uses_first_token_segment():
    # /api/v1/ping/{token}/extra does not match the route (404) but still
    # consumes the token's bucket — probing path variants cannot dodge it.
    keys = ratelimit._rate_limit_keys(_scope("/api/v1/ping/abc/extra"))
    assert keys[0] == f"ping:token:{hashlib.sha256(b'abc').hexdigest()[:32]}"


def test_keys_route_to_their_policy_limiters(monkeypatch):
    # Each key namespace routes to its own policy limiter: auth/status keep
    # the V2.4 limiter; the ping/ingest buckets get the #189 pair.
    auth_sentinel = object()
    token_sentinel = object()
    ip_sentinel = object()
    monkeypatch.setattr(ratelimit, "_limiter", auth_sentinel)
    monkeypatch.setattr(
        ratelimit, "_ingest_token_limiter", token_sentinel, raising=False
    )
    monkeypatch.setattr(
        ratelimit, "_ingest_ip_limiter", ip_sentinel, raising=False
    )
    assert ratelimit._limiter_for_key("auth:1.2.3.4") is auth_sentinel
    assert ratelimit._limiter_for_key("status:1.2.3.4") is auth_sentinel
    assert ratelimit._limiter_for_key("ping:token:ab") is token_sentinel
    assert ratelimit._limiter_for_key("ingest:token:ab") is token_sentinel
    assert ratelimit._limiter_for_key("ping:ip:1.2.3.4") is ip_sentinel
    assert ratelimit._limiter_for_key("ingest:ip:1.2.3.4") is ip_sentinel


def test_ingest_limit_defaults_are_generous():
    # Issue #189: normal cadences must be unaffected — a single cron ping
    # per minute and Alertmanager-style re-notifications on group intervals
    # sit far below both budgets, while abuse stays bounded. The per-IP
    # budget is the looser of the two: many legitimate senders may share
    # one egress address.
    assert settings.rate_limit_ingest_token_per_minute >= 60
    assert (
        settings.rate_limit_ingest_ip_per_minute
        >= settings.rate_limit_ingest_token_per_minute
    )
