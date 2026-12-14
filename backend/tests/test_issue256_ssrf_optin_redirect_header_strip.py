"""Issue #256: the SSRF operator opt-in must not leak tenant credential
headers across the redirects httpx follows natively.

With ``SSRF_ALLOW_PRIVATE_TARGETS`` on, ``_ssrf_guarded_request`` hands
redirects to httpx instead of walking them in the pinned loop, so the
per-hop credential strip that loop applies never ran on that path. httpx
only manages the headers *it* owns: it pops ``Authorization`` on a
cross-origin hop and ``Cookie`` in favour of its cookie store, but
tenant-supplied ``X-API-Key`` and ``Proxy-Authorization`` reached every
hop and ``Authorization`` reached any same-origin hop.

These tests pin the *conditional* strip. The credential must still reach
the intended first hop and any same-host, same-scheme hop — stripping it
unconditionally would silently break the self-hosted monitors the opt-in
exists to serve — and must be dropped only when a hop crosses hosts or
downgrades to plaintext. The pinned loop (opt-in off) is asserted
unchanged alongside.
"""
import json
import socket

import httpx
import pytest

from app import worker
from app.core.config import settings
from app.models import Monitor

# Mirrors tests/test_ssrf_protection.py (#120) so the two paths are held
# to the same credential set.
_CREDENTIAL_HEADERS = {
    "Authorization": "Bearer secret",
    "X-API-Key": "api-secret",
    "Proxy-Authorization": "Basic proxy-secret",
    "Cookie": "session=secret",
    "X-Trace": "keep-me",
}
_CREDENTIAL_HEADER_NAMES = (
    "authorization",
    "x-api-key",
    "proxy-authorization",
    "cookie",
)
# The two headers httpx never strips on its own, plus the one it strips
# only on a cross-origin hop. ``cookie`` is absent from redirect hops
# either way (httpx swaps in its cookie store), so it is not asserted on
# the *kept* side — asserting it there would pin httpx's policy, not ours.
_HTTPX_UNMANAGED = ("x-api-key", "proxy-authorization")


@pytest.fixture()
def ssrf_optin(monkeypatch):
    """Operator opt-in ON: the native-redirect path issue #256 is about."""
    monkeypatch.setattr(settings, "ssrf_allow_private_targets", True)
    return settings


@pytest.fixture()
def ssrf_strict(monkeypatch):
    """Production posture: the pinned loop, which #256 must not change."""
    monkeypatch.setattr(settings, "ssrf_allow_private_targets", False)
    monkeypatch.setattr(settings, "ssrf_allowed_hosts", "")
    return settings


def _stub_dns(monkeypatch, mapping: dict[str, list[str]]):
    """Replace socket.getaddrinfo: mapping host -> IPs (the strict path pins)."""

    def fake_getaddrinfo(host, port=None, *args, **kwargs):
        result = mapping.get(host)
        if result is None:
            raise socket.gaierror(f"stubbed DNS: no entry for {host!r}")
        family = socket.AF_INET6 if ":" in result[0] else socket.AF_INET
        return [
            (family, socket.SOCK_STREAM, 6, "", (ip, port or 0)) for ip in result
        ]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)


def _redirect_handler(destination: str, seen: list):
    """/start -> destination, everything else 200; records every hop."""

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(dict(request.headers))
        if request.url.path == "/start":
            return httpx.Response(302, headers={"Location": destination})
        return httpx.Response(200, text="ok")

    return handler


def _http_monitor(url, **overrides):
    base = {
        "name": "SSRF opt-in test",
        "url": url,
        "method": "GET",
        "expected_status": 200,
        "keyword": None,
        "monitor_type": "http",
        "timeout_ms": 10000,
    }
    base.update(overrides)
    return Monitor(**base)


async def _guarded(client: httpx.AsyncClient, url: str, headers):
    """Call the helper directly and drain the streaming response."""
    resp = await worker._ssrf_guarded_request(
        client, "GET", url, timeout=5.0, headers=headers
    )
    await resp.aread()
    await resp.aclose()
    return resp


async def _run_optin(
    seen: list,
    destination: str,
    headers=_CREDENTIAL_HEADERS,
    url=None,
):
    """One guarded request through a /start -> destination redirect."""
    handler = _redirect_handler(destination, seen)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        return await _guarded(
            client, url or "https://example.com/start", dict(headers)
        )


# --- The leak: hops that must not receive the credential ---------------------


async def test_optin_cross_host_redirect_strips_credentials(ssrf_optin):
    # httpx follows this hop natively and pops only Authorization; the
    # tenant's X-API-Key / Proxy-Authorization used to ride along to a
    # host that has no business seeing them.
    seen = []
    resp = await _run_optin(seen, "https://other.example.com/final")
    assert resp.status_code == 200
    assert len(seen) == 2
    # The intended first hop keeps every credential — this is the guard
    # against the "strip before the first send" regression.
    for name in _CREDENTIAL_HEADER_NAMES:
        assert name in seen[0], f"{name} missing on the intended first hop"
    for name in _CREDENTIAL_HEADER_NAMES:
        assert name not in seen[1], f"{name} leaked to the cross-host hop"
    # Stripping is selective, not a blanket header drop.
    assert seen[1].get("x-trace") == "keep-me"


async def test_optin_plaintext_downgrade_redirect_strips_credentials(ssrf_optin):
    # The more serious half: https -> http to the *same* host. httpx does
    # treat the scheme change as cross-origin and drops Authorization,
    # but X-API-Key / Proxy-Authorization still rode over plaintext.
    seen = []
    resp = await _run_optin(seen, "http://example.com/final")
    assert resp.status_code == 200
    assert len(seen) == 2
    assert seen[0].get("authorization") == "Bearer secret"
    for name in _CREDENTIAL_HEADER_NAMES:
        assert name not in seen[1], f"{name} leaked over the plaintext hop"
    assert seen[1].get("x-trace") == "keep-me"


async def test_optin_multi_hop_chain_does_not_restore_the_credential(ssrf_optin):
    # example.com -> other.example.com -> example.com. The credential must
    # not come back when the chain returns to the origin: the strip is
    # per hop, and once a third party has seen it that hop is not the
    # intended target any more.
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(dict(request.headers))
        path = request.url.path
        if path == "/start":
            return httpx.Response(
                302, headers={"Location": "https://other.example.com/mid"}
            )
        if path == "/mid":
            return httpx.Response(302, headers={"Location": "https://example.com/end"})
        return httpx.Response(200, text="ok")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        resp = await _guarded(
            client, "https://example.com/start", dict(_CREDENTIAL_HEADERS)
        )
    assert resp.status_code == 200
    assert len(seen) == 3
    assert seen[0].get("x-api-key") == "api-secret"
    for hop, label in ((1, "cross-host hop"), (2, "return-to-origin hop")):
        for name in _HTTPX_UNMANAGED + ("authorization",):
            assert name not in seen[hop], f"{name} leaked on the {label}"


# --- The negative control: the opt-in must keep working ----------------------


async def test_optin_same_origin_redirect_keeps_credentials(ssrf_optin):
    # Negative control. A self-hosted monitor redirecting within its own
    # origin must still send its credential; an implementation that
    # stripped before client.send (the issue's first suggested option) or
    # on every hop fails here.
    seen = []
    resp = await _run_optin(seen, "https://example.com/final")
    assert resp.status_code == 200
    assert len(seen) == 2
    for name in ("authorization", "x-api-key", "proxy-authorization"):
        assert name in seen[1], f"{name} dropped on a same-origin hop"
    assert seen[1].get("authorization") == "Bearer secret"
    assert seen[1].get("x-api-key") == "api-secret"
    assert seen[1].get("x-trace") == "keep-me"


async def test_optin_single_hop_request_is_untouched(ssrf_optin):
    # No redirect at all: the registered hook must be a no-op, so the
    # intended target receives every header verbatim.
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(dict(request.headers))
        return httpx.Response(200, text="ok")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        resp = await _guarded(
            client, "https://example.com/health", dict(_CREDENTIAL_HEADERS)
        )
    assert resp.status_code == 200
    assert len(seen) == 1
    for name in _CREDENTIAL_HEADER_NAMES:
        assert name in seen[0], f"{name} missing on a single-hop request"
    assert seen[0].get("x-trace") == "keep-me"


async def test_optin_strip_never_mutates_the_caller_headers(ssrf_optin):
    # The strip deletes from the outgoing request only. Writing a mask
    # back into the caller's dict (or into a stored row) would silently
    # break later restores and worker probes.
    seen = []
    headers = dict(_CREDENTIAL_HEADERS)
    await _run_optin(seen, "https://other.example.com/final", headers)
    assert headers == _CREDENTIAL_HEADERS
    assert seen[0].get("x-api-key") == "api-secret"
    assert "x-api-key" not in seen[1]


async def test_optin_keeps_native_redirect_budget(ssrf_optin):
    # The opt-in path still hands redirects to httpx, so its redirect
    # budget is httpx's own and not the pinned loop's _MAX_REDIRECTS (10):
    # a 15-redirect chain — longer than the pinned loop allows — still
    # completes instead of being cut off or raising TooManyRedirects.
    seen = []
    hops = 15

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(dict(request.headers))
        if request.url.path.startswith("/hop/"):
            current = int(request.url.path[len("/hop/") :])
            if current < hops:
                return httpx.Response(
                    302, headers={"Location": f"/hop/{current + 1}"}
                )
        return httpx.Response(200, text="ok")

    assert hops > worker._MAX_REDIRECTS
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        resp = await _guarded(client, "https://example.com/hop/0", None)
    assert resp.status_code == 200
    assert len(seen) == hops + 1  # every redirect plus the final 200


# --- The opt-in still means "no pinning, no validation" ----------------------


async def test_optin_path_never_pins_or_validates(ssrf_optin, monkeypatch):
    # The strip is additive: the opt-in must keep permitting private and
    # loopback targets, which is the whole point of the flag.
    async def _boom(*args, **kwargs):
        raise AssertionError("the opt-in path must not pin or validate")

    monkeypatch.setattr(worker, "pin_http_url", _boom)
    seen = []
    resp = await _run_optin(
        seen,
        "http://127.0.0.1:9/final",
        url="http://127.0.0.1:8000/start",
    )
    assert resp.status_code == 200
    assert len(seen) == 2


# --- The strict path is unchanged --------------------------------------------


async def test_strict_cross_host_redirect_still_strips(ssrf_strict, monkeypatch):
    _stub_dns(
        monkeypatch,
        {
            "example.com": ["93.184.215.14"],
            "other.example.com": ["93.184.215.15"],
        },
    )
    seen = []
    resp = await _run_optin(seen, "https://other.example.com/final")
    assert resp.status_code == 200
    assert len(seen) == 2
    for name in _CREDENTIAL_HEADER_NAMES:
        assert name in seen[0], f"{name} missing on the intended first hop"
    for name in _CREDENTIAL_HEADER_NAMES:
        assert name not in seen[1], f"{name} leaked on the pinned cross-host hop"
    assert seen[1].get("x-trace") == "keep-me"


async def test_strict_same_origin_redirect_keeps_credentials(ssrf_strict, monkeypatch):
    _stub_dns(monkeypatch, {"example.com": ["93.184.215.14"]})
    seen = []
    resp = await _run_optin(seen, "https://example.com/final")
    assert resp.status_code == 200
    assert len(seen) == 2
    for name in _CREDENTIAL_HEADER_NAMES:
        assert name in seen[1], f"{name} dropped on a pinned same-origin hop"
    assert seen[1].get("x-trace") == "keep-me"


# --- End to end through the real caller --------------------------------------


async def test_http_check_optin_cross_host_redirect_strips(ssrf_optin, monkeypatch):
    # The production call path (worker._http_check -> _ssrf_guarded_request)
    # with the opt-in on, mirroring the #120 tests that cover the strict
    # path only.
    monkeypatch.setattr(worker, "tls_cert_expiry_days", lambda *a, **kw: None)
    seen = []
    handler = _redirect_handler("https://other.example.com/final", seen)
    monitor = _http_monitor(
        "https://example.com/start",
        keyword="ok",
        request_headers_json=json.dumps(_CREDENTIAL_HEADERS),
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await worker._http_check(client, monitor)
    assert result.status == "up", result.error_message
    assert len(seen) == 2
    for name in _CREDENTIAL_HEADER_NAMES:
        assert name in seen[0], f"{name} missing on the intended first hop"
    for name in _CREDENTIAL_HEADER_NAMES:
        assert name not in seen[1], f"{name} leaked to the cross-host hop"
    assert seen[1].get("x-trace") == "keep-me"
