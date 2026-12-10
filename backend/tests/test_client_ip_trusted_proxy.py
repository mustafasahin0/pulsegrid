"""Regression tests for issue #68: client-IP resolution must not trust a
client-supplied left-most ``X-Forwarded-For`` value.

Rate limiting keys its counters by client IP (``ratelimit._client_ip``) and
audit rows record the same helper's result (``audit.client_ip``). Behind the
stock nginx config the left-most XFF entry is attacker-controlled
(``$proxy_add_x_forwarded_for`` appends the real peer), so rotating a fake
XFF per request minted a fresh rate-limit bucket per attempt.

Expected behaviour after the fix:

- Forwarding headers are honoured only when the immediate ASGI peer is a
  configured trusted proxy (``TRUSTED_PROXY_HOSTS``: IPs/CIDRs, ``*`` = any).
- When the peer is trusted, the chain is walked from the right: the client
  is the first untrusted hop from the right (equivalent to the right-most
  XFF entry appended by nginx), never a client-supplied left-most value.
- With no trusted proxies configured (the secure default), the peer IP is
  used and forwarding headers are ignored entirely.
"""
import pytest
from starlette.requests import Request

from app.core import ratelimit
from app.core.config import settings


@pytest.fixture(autouse=True)
def _reset_trusted_proxies(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxy_hosts", "", raising=False)


def _scope(peer, xff=None):
    headers = []
    if xff is not None:
        headers.append((b"x-forwarded-for", xff.encode()))
    return {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/auth/login",
        "headers": headers,
        "client": (peer, 12345) if peer is not None else None,
    }


def _client_ip(peer, xff=None):
    return ratelimit._client_ip(_scope(peer, xff))


# --- Untrusted peer: forwarding headers are ignored -------------------------

def test_untrusted_peer_ignores_spoofed_xff():
    assert _client_ip("198.51.100.7", "203.0.113.9") == "198.51.100.7"


def test_untrusted_peer_ignores_spoofed_xff_chain():
    assert (
        _client_ip("198.51.100.7", "203.0.113.1, 203.0.113.2") == "198.51.100.7"
    )


def test_untrusted_peer_without_xff_uses_peer():
    assert _client_ip("198.51.100.7") == "198.51.100.7"


def test_no_peer_no_xff_is_unknown():
    assert _client_ip(None) == "unknown"


# --- Trusted peer: walk the chain from the right ----------------------------

def test_trusted_peer_uses_rightmost_untrusted_hop(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxy_hosts", "10.0.0.2", raising=False)
    # nginx appends the real client as the right-most XFF entry; everything
    # to its left is client-supplied and must not be trusted.
    assert (
        _client_ip("10.0.0.2", "203.0.113.1, 203.0.113.2") == "203.0.113.2"
    )


def test_trusted_peer_single_xff_entry(monkeypatch):
    monkeypatch.setattr(
        settings, "trusted_proxy_hosts", "10.0.0.0/8", raising=False
    )
    assert _client_ip("10.1.2.3", "198.51.100.9") == "198.51.100.9"


def test_trusted_chain_walks_past_trusted_hops(monkeypatch):
    monkeypatch.setattr(
        settings,
        "trusted_proxy_hosts",
        "10.0.0.0/8, 172.16.0.0/12",
        raising=False,
    )
    assert (
        _client_ip("10.0.0.2", "203.0.113.5, 172.16.0.5") == "203.0.113.5"
    )


def test_all_trusted_chain_falls_back_to_leftmost(monkeypatch):
    monkeypatch.setattr(
        settings, "trusted_proxy_hosts", "10.0.0.0/8", raising=False
    )
    assert _client_ip("10.0.0.2", "10.0.0.9, 10.0.0.10") == "10.0.0.9"


def test_trusted_peer_without_xff_uses_peer(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxy_hosts", "10.0.0.2", raising=False)
    assert _client_ip("10.0.0.2") == "10.0.0.2"


def test_wildcard_trusts_any_peer(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxy_hosts", "*", raising=False)
    # Every hop is trusted, so resolution falls back to the left-most entry
    # (the pre-fix legacy behaviour, now explicit opt-in only).
    assert (
        _client_ip("198.51.100.7", "203.0.113.1, 203.0.113.2") == "203.0.113.1"
    )


def test_non_ip_peer_matches_by_exact_string(monkeypatch):
    # ASGI test transports use non-IP peer labels (e.g. "testclient").
    monkeypatch.setattr(
        settings, "trusted_proxy_hosts", "testclient", raising=False
    )
    assert _client_ip("testclient", "203.0.113.9") == "203.0.113.9"


# --- Audit helper shares the same resolution --------------------------------

def _request(peer, xff=None):
    headers = []
    if xff is not None:
        headers.append((b"x-forwarded-for", xff.encode()))
    scope = _scope(peer, xff)
    scope["headers"] = headers
    return Request(scope)


def test_audit_client_ip_ignores_spoofed_xff_from_untrusted_peer():
    from app.api.v1.audit import client_ip

    assert client_ip(_request("198.51.100.7", "203.0.113.9")) == "198.51.100.7"


def test_audit_client_ip_uses_rightmost_from_trusted_peer(monkeypatch):
    from app.api.v1.audit import client_ip

    monkeypatch.setattr(settings, "trusted_proxy_hosts", "10.0.0.2", raising=False)
    assert (
        client_ip(_request("10.0.0.2", "203.0.113.1, 198.51.100.4"))
        == "198.51.100.4"
    )


def test_audit_client_ip_none_without_peer_or_xff():
    from app.api.v1.audit import client_ip

    assert client_ip(_request(None)) is None


# --- End-to-end: rate-limit buckets behind a trusted proxy ------------------

async def test_rate_limit_buckets_by_rightmost_hop_behind_trusted_proxy(
    monkeypatch, client
):
    # The ASGI test transport peer is 127.0.0.1 (httpx) or "testclient"
    # (Starlette); trust both spellings so the peer counts as trusted.
    monkeypatch.setattr(
        ratelimit,
        "_limiter",
        ratelimit.InMemoryRateLimiter(limit=2, window_seconds=60),
    )
    monkeypatch.setattr(ratelimit.time, "time", lambda: 1_700_000_100.0)
    monkeypatch.setattr(
        settings, "trusted_proxy_hosts", "127.0.0.1,testclient", raising=False
    )
    payload = {"email": "nobody@test.io", "password": "wrongpass"}

    async def probe(xff):
        return await client.post(
            "/api/v1/auth/login", json=payload, headers={"X-Forwarded-For": xff}
        )

    # Two hits for the right-most client pass; rotating the spoofed
    # left-most entry must not reset its bucket.
    assert (await probe("203.0.113.1, 203.0.113.2")).status_code == 401
    assert (await probe("9.9.9.9, 203.0.113.2")).status_code == 401
    assert (await probe("8.8.8.8, 203.0.113.2")).status_code == 429
    # A genuinely different right-most client gets its own bucket.
    assert (await probe("203.0.113.3")).status_code == 401
