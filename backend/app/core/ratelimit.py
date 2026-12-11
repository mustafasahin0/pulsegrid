"""Redis-backed rate limiting for the authentication endpoints (V2.4).

Design goals:

- Fixed-window counters per client IP for ``/api/v1/auth/*`` (default
  20 requests/minute, configurable via settings).
- ``X-Forwarded-For`` aware, but only from configured trusted proxies
  (``TRUSTED_PROXY_HOSTS``): forwarding headers from any other peer are
  ignored, and behind a trusted proxy the client is the first untrusted
  hop from the right of the chain — never a client-supplied left-most
  value (issue #68).
- **Fail-open**: if Redis is unreachable or errors, requests are allowed
  through — rate limiting is an abuse deterrent, never a single point of
  failure. A short circuit breaker avoids hammering a dead Redis.
- The counter backend is swappable through :func:`get_rate_limiter`, so
  tests can verify 429 enforcement with an in-memory counter.
"""
import ipaddress
import math
import time
from typing import Protocol

import redis.asyncio as aioredis

from app.core.config import settings

#: Only these paths are rate limited (login, register, refresh, accept-invite…).
AUTH_PATH_PREFIX = "/api/v1/auth"

#: V3.3: public status-page subscription endpoints are rate limited per IP.
#: The status page itself and the badge SVG stay unlimited (they are polled).
#: Issue #98 adds the double-opt-in confirm link to the same counter.
STATUS_PATH_PREFIX = "/api/v1/status"
STATUS_RATE_LIMITED_ACTIONS = frozenset(
    {"subscribe", "unsubscribe", "confirm"}
)

#: V6.3: the channel-aware public endpoints share that same per-IP counter.
#: Unsubscribe carries the token as the final segment, so its action is a
#: prefix match rather than the last segment.
PUBLIC_STATUS_PATH_PREFIX = "/api/v1/public/status"


class RateLimiter(Protocol):
    """Counter backend interface."""

    async def hit(self, key: str) -> tuple[bool, int]:
        """Record one hit for ``key``.

        Returns ``(allowed, retry_after_seconds)`` — ``retry_after`` is only
        meaningful when ``allowed`` is False.
        """
        ...


def _retry_after(now: float, window_seconds: int) -> int:
    """Seconds remaining in the current epoch-aligned fixed window (>= 1)."""
    return max(1, math.ceil(window_seconds - (now % window_seconds)))


class InMemoryRateLimiter:
    """Fixed-window counter kept in process memory.

    Used by tests (and usable as a single-process fallback). Not shared
    across workers — production uses :class:`RedisRateLimiter`.
    """

    def __init__(self, limit: int = 20, window_seconds: int = 60) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._hits: dict[str, tuple[int, int]] = {}

    async def hit(self, key: str) -> tuple[bool, int]:
        now = time.time()
        window = int(now // self.window_seconds)
        count, seen = self._hits.get(key, (0, window))
        if seen != window:
            count, seen = 0, window
        count += 1
        self._hits[key] = (count, window)
        if count > self.limit:
            return False, _retry_after(now, self.window_seconds)
        return True, 0


class RedisRateLimiter:
    """Fixed-window counter in Redis. Fails open when Redis is unavailable."""

    #: After a backend error, skip Redis for this many seconds (circuit breaker).
    DOWN_SECONDS = 30.0

    def __init__(
        self,
        limit: int = 20,
        window_seconds: int = 60,
        redis_url: str | None = None,
    ) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self.redis_url = redis_url or settings.redis_url
        self._client: aioredis.Redis | None = None
        self._down_until = 0.0

    async def hit(self, key: str) -> tuple[bool, int]:
        now = time.time()
        if now < self._down_until:
            # Circuit breaker open: assume allowed without touching Redis.
            return True, 0
        try:
            if self._client is None:
                self._client = aioredis.from_url(
                    self.redis_url, socket_connect_timeout=1, socket_timeout=1
                )
            window = int(now // self.window_seconds)
            rkey = f"pulsegrid:ratelimit:{key}:{window}"
            count = await self._client.incr(rkey)
            if count == 1:
                # Key lives two windows so late stragglers cannot extend it.
                await self._client.expire(rkey, self.window_seconds * 2)
            if count > self.limit:
                return False, _retry_after(now, self.window_seconds)
            return True, 0
        except Exception:  # noqa: BLE001 — rate limiting must fail open
            self._down_until = time.time() + self.DOWN_SECONDS
            return True, 0


_limiter: RateLimiter | None = None


def get_rate_limiter() -> RateLimiter:
    """Return the process-wide limiter, creating it lazily from settings."""
    global _limiter
    if _limiter is None:
        _limiter = RedisRateLimiter(
            limit=settings.rate_limit_auth_per_minute,
            window_seconds=settings.rate_limit_window_seconds,
        )
    return _limiter


def _is_trusted_proxy(host: str) -> bool:
    """True when ``host`` (immediate peer or forwarding-chain hop) is a
    configured trusted proxy: an exact match, an IP inside a configured
    CIDR range, or any host when ``*`` is configured (development only —
    ``Settings`` rejects ``*`` outside development environments)."""
    trusted = settings.trusted_proxy_list
    if "*" in trusted or host in trusted:
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    for entry in trusted:
        try:
            network = ipaddress.ip_network(entry, strict=False)
        except ValueError:
            continue
        if ip.version == network.version and ip in network:
            return True
    return False


def _client_ip(scope: dict) -> str:
    """Client IP for rate limiting / audit (issue #68).

    Forwarding headers are honoured only when the immediate ASGI peer is a
    configured trusted proxy (``TRUSTED_PROXY_HOSTS``); from any other peer
    they are client-supplied and ignored, so a spoofed ``X-Forwarded-For``
    cannot mint a fresh rate-limit bucket. Behind a trusted peer the chain
    is walked from the right: the client is the first untrusted hop (the
    right-most XFF entry appended by nginx) and everything left of it is
    untrusted client-supplied data. If every hop is trusted, fall back to
    the left-most XFF entry, else the peer.
    """
    client = scope.get("client")
    peer = str(client[0]) if client else ""
    if not peer:
        return "unknown"
    if not _is_trusted_proxy(peer):
        return peer
    forwarded: list[str] = []
    for raw_key, raw_value in scope.get("headers") or []:
        if raw_key.lower() == b"x-forwarded-for":
            forwarded = [
                part.strip()
                for part in raw_value.decode("latin-1").split(",")
                if part.strip()
            ]
            break
    for hop in reversed(forwarded):
        if not _is_trusted_proxy(hop):
            return hop
    if forwarded:
        return forwarded[0]
    return peer


#: Public alias shared with the audit helper (``app.api.v1.audit.client_ip``)
#: so rate limiting and audit rows always resolve the same client IP.
resolve_client_ip = _client_ip


def _rate_limit_key(scope: dict) -> str | None:
    """Return the per-IP counter key for rate-limited paths, else None."""
    path = scope.get("path", "")
    if path.startswith(AUTH_PATH_PREFIX):
        return f"auth:{_client_ip(scope)}"
    if path.startswith(PUBLIC_STATUS_PATH_PREFIX):
        # /{org_slug}/subscribe or /{org_slug}/unsubscribe/{token}; anything
        # else under the prefix is not a mutation and stays unlimited.
        rest = path[len(PUBLIC_STATUS_PATH_PREFIX):]
        if "/subscribe" in rest or "/unsubscribe/" in rest:
            return f"status:{_client_ip(scope)}"
        return None
    if path.startswith(STATUS_PATH_PREFIX):
        # scope["path"] excludes the query string; only the final segment
        # matters (subscribe / unsubscribe / confirm), so badge.svg & the
        # page stay open.
        action = path.rstrip("/").rsplit("/", 1)[-1]
        if action in STATUS_RATE_LIMITED_ACTIONS:
            return f"status:{_client_ip(scope)}"
    return None


class RateLimitMiddleware:
    """Pure-ASGI middleware rate limiting ``/api/v1/auth/*`` (and the
    public status subscribe/unsubscribe endpoints) per client IP.

    Returns ``429 Too Many Requests`` with a ``Retry-After`` header once the
    window limit is exceeded. Any error from the counter backend fails open.
    """

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        key = _rate_limit_key(scope) if scope["type"] == "http" else None
        if key is None:
            await self.app(scope, receive, send)
            return

        try:
            allowed, retry_after = await get_rate_limiter().hit(key)
        except Exception:  # noqa: BLE001 — fail open on backend errors
            allowed, retry_after = True, 0

        if not allowed:
            body = b'{"detail":"Rate limit exceeded. Try again later."}'
            await send(
                {
                    "type": "http.response.start",
                    "status": 429,
                    "headers": [
                        (b"content-type", b"application/json"),
                        (b"content-length", str(len(body)).encode()),
                        (b"retry-after", str(retry_after).encode()),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": body})
            return

        await self.app(scope, receive, send)
