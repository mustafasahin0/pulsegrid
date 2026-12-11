"""Issue #62: SSRF — tenant-supplied monitor/webhook/remediation/workflow
URLs and TCP targets must not reach private, loopback, link-local,
reserved or cloud-metadata destinations, neither at save time nor at
connect time in the worker.

The suite-wide conftest enables the operator opt-in
(SSRF_ALLOW_PRIVATE_TARGETS) because legacy tests bind loopback servers
as fake public targets; these tests force the guard back on (production
default) and stub DNS deterministically, so no real resolver is consulted.
"""
import json
import socket

import httpx
import pytest

from app import worker
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models import Monitor, RemediationAction, SyntheticWorkflow, WebhookEndpoint


@pytest.fixture()
def ssrf_strict(monkeypatch):
    """Production posture: private targets blocked, no allowlist hosts."""
    monkeypatch.setattr(settings, "ssrf_allow_private_targets", False)
    monkeypatch.setattr(settings, "ssrf_allowed_hosts", "")
    return settings


def _stub_dns(monkeypatch, mapping: dict[str, list[str]]):
    """Replace socket.getaddrinfo: mapping host -> IPs (or an exception)."""

    def fake_getaddrinfo(host, port=None, *args, **kwargs):
        result = mapping.get(host)
        if result is None or isinstance(result, Exception):
            raise result or socket.gaierror(f"stubbed DNS: no entry for {host!r}")
        family = socket.AF_INET6 if ":" in result[0] else socket.AF_INET
        return [
            (family, socket.SOCK_STREAM, 6, "", (ip, port or 0)) for ip in result
        ]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)


async def _create_monitor(auth_client, url, **overrides):
    payload = {"name": "Probe", "url": url, "monitor_type": "http"}
    payload.update(overrides)
    return await auth_client.post("/api/v1/monitors", json=payload)


# --- Save-time: HTTP monitors -----------------------------------------------

BLOCKED_HTTP_URLS = [
    "http://127.0.0.1:8000/admin",
    "http://10.0.0.5/health",
    "http://172.16.0.9/",
    "http://192.168.1.1/",
    "http://169.254.169.254/latest/meta-data/",
    "http://100.64.0.1/",  # CGNAT shared address space (not global)
    "http://[::1]/",
    "http://[::ffff:127.0.0.1]/",
    "http://0.0.0.0/",
    "http://localhost:8000/",
    "http://api.localhost/",
    "http://db.internal/",
    "http://printer.local/",
    "http://db:5432/",  # single-label (docker service name)
    "http://2130706433/",  # integer form of 127.0.0.1
    "http://0x7f000001/",  # hex form of 127.0.0.1
    "http://0177.0.0.1/",  # octal form of 127.0.0.1
    "http://127.1/",  # shorthand loopback
    "ftp://example.com/file",  # non-HTTP scheme
]


@pytest.mark.parametrize("url", BLOCKED_HTTP_URLS)
async def test_create_http_monitor_rejects_non_public_targets(
    auth_client, ssrf_strict, url
):
    resp = await _create_monitor(auth_client, url)
    assert resp.status_code == 422, resp.text


async def test_create_http_monitor_accepts_public_target(
    auth_client, ssrf_strict, monkeypatch
):
    _stub_dns(monkeypatch, {"example.com": ["93.184.215.14"]})
    resp = await _create_monitor(auth_client, "https://example.com/health")
    assert resp.status_code == 201, resp.text


async def test_create_http_monitor_rejects_hostname_resolving_private(
    auth_client, ssrf_strict, monkeypatch
):
    # Public name, private answer — save-time DNS resolution must catch it.
    _stub_dns(monkeypatch, {"evil.example.com": ["10.1.2.3"]})
    resp = await _create_monitor(auth_client, "https://evil.example.com/health")
    assert resp.status_code == 422, resp.text


async def test_allowed_hosts_opt_in_permits_named_private_target(
    auth_client, ssrf_strict, monkeypatch
):
    _stub_dns(monkeypatch, {"diag.internal.example.com": ["10.1.2.3"]})
    monkeypatch.setattr(settings, "ssrf_allowed_hosts", "diag.internal.example.com")
    resp = await _create_monitor(
        auth_client, "https://diag.internal.example.com/health"
    )
    assert resp.status_code == 201, resp.text


async def test_allow_private_opt_in_permits_loopback_monitor(
    auth_client, monkeypatch
):
    # The explicit self-hosted opt-in (also the legacy-test posture).
    monkeypatch.setattr(settings, "ssrf_allow_private_targets", True)
    resp = await _create_monitor(auth_client, "http://127.0.0.1:8000/health")
    assert resp.status_code == 201, resp.text


async def test_patch_http_monitor_url_only_to_private_rejected(
    auth_client, ssrf_strict, monkeypatch
):
    _stub_dns(monkeypatch, {"example.com": ["93.184.215.14"]})
    created = await _create_monitor(auth_client, "https://example.com/health")
    assert created.status_code == 201, created.text
    # No monitor_type in the patch: the effective (stored) type is http.
    resp = await auth_client.patch(
        f"/api/v1/monitors/{created.json()['id']}",
        json={"url": "http://169.254.169.254/latest/meta-data/"},
    )
    assert resp.status_code == 422, resp.text


# --- Save-time: TCP monitors -----------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "127.0.0.1:5432",
        "10.0.0.5:22",
        "192.168.1.1:443",
        "169.254.169.254:80",
        "db:5432",
        "redis:6379",
        "localhost:8000",
        "service.internal:9000",
    ],
)
async def test_create_tcp_monitor_rejects_non_public_targets(
    auth_client, ssrf_strict, url
):
    resp = await _create_monitor(auth_client, url, monitor_type="tcp")
    assert resp.status_code == 422, resp.text


async def test_create_tcp_monitor_accepts_public_target(
    auth_client, ssrf_strict, monkeypatch
):
    _stub_dns(monkeypatch, {"example.com": ["93.184.215.14"]})
    resp = await _create_monitor(
        auth_client, "example.com:443", monitor_type="tcp"
    )
    assert resp.status_code == 201, resp.text


async def test_patch_tcp_monitor_url_only_to_private_rejected(
    auth_client, ssrf_strict, monkeypatch
):
    _stub_dns(monkeypatch, {"example.com": ["93.184.215.14"]})
    created = await _create_monitor(
        auth_client, "example.com:443", monitor_type="tcp"
    )
    assert created.status_code == 201, created.text
    resp = await auth_client.patch(
        f"/api/v1/monitors/{created.json()['id']}",
        json={"url": "192.168.0.10:22"},
    )
    assert resp.status_code == 422, resp.text


# --- Save-time: webhooks, remediation, subscribers, alert channels, workflows


async def test_create_webhook_rejects_private_url(auth_client, ssrf_strict):
    resp = await auth_client.post(
        "/api/v1/webhooks", json={"url": "http://127.0.0.1:8000/hook"}
    )
    assert resp.status_code == 422, resp.text


async def test_create_webhook_accepts_public_url(
    auth_client, ssrf_strict, monkeypatch
):
    _stub_dns(monkeypatch, {"hooks.example.com": ["93.184.215.14"]})
    resp = await auth_client.post(
        "/api/v1/webhooks", json={"url": "https://hooks.example.com/hook"}
    )
    assert resp.status_code == 201, resp.text


async def test_patch_webhook_to_private_rejected(auth_client, ssrf_strict, monkeypatch):
    _stub_dns(monkeypatch, {"hooks.example.com": ["93.184.215.14"]})
    created = await auth_client.post(
        "/api/v1/webhooks", json={"url": "https://hooks.example.com/hook"}
    )
    assert created.status_code == 201, created.text
    resp = await auth_client.patch(
        f"/api/v1/webhooks/{created.json()['id']}",
        json={"url": "http://10.0.0.9/hook"},
    )
    assert resp.status_code == 422, resp.text
    # A patch that leaves the URL alone stays valid.
    resp = await auth_client.patch(
        f"/api/v1/webhooks/{created.json()['id']}", json={"name": "renamed"}
    )
    assert resp.status_code == 200, resp.text


async def test_create_remediation_action_rejects_private_url(
    auth_client, ssrf_strict
):
    resp = await auth_client.post(
        "/api/v1/remediation-actions",
        json={"name": "restart", "url": "http://192.168.1.5/restart"},
    )
    assert resp.status_code == 422, resp.text


async def test_status_subscriber_webhook_rejects_private_endpoint(
    auth_client, ssrf_strict
):
    # Public, unauthenticated entry point (second comment on #62).
    resp = await auth_client.post(
        "/api/v1/public/status/test-org/subscribe",
        json={
            "channel": "webhook",
            "endpoint": "http://169.254.169.254/latest/meta-data/",
        },
    )
    assert resp.status_code == 422, resp.text


async def test_alert_channel_rejects_private_webhook_url(auth_client, ssrf_strict):
    resp = await auth_client.post(
        "/api/v1/alert-channels",
        json={
            "type": "discord",
            "config": {"webhook_url": "https://127.0.0.1/api/webhooks/x"},
        },
    )
    assert resp.status_code == 422, resp.text


async def test_workflow_step_rejects_private_url(auth_client, ssrf_strict):
    resp = await auth_client.post(
        "/api/v1/workflows",
        json={
            "name": "flow",
            "steps": [
                {"name": "probe", "method": "GET", "url": "http://127.0.0.1:1/x"}
            ],
        },
    )
    assert resp.status_code == 422, resp.text


# --- Connect-time: worker HTTP checks ----------------------------------------


def _http_monitor(url, **overrides):
    base = {
        "name": "SSRF test",
        "url": url,
        "method": "GET",
        "expected_status": 200,
        "keyword": None,
        "monitor_type": "http",
        "timeout_ms": 10000,
    }
    base.update(overrides)
    return Monitor(**base)


async def test_http_check_blocks_metadata_ip_without_request(
    ssrf_strict, monkeypatch
):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, text="secret")

    monitor = _http_monitor("http://169.254.169.254/latest/meta-data/")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await worker._http_check(client, monitor)
    assert result.status == "down"
    assert "SSRF" in (result.error_message or "")
    assert calls == []


async def test_http_check_blocks_hostname_resolving_private(
    ssrf_strict, monkeypatch
):
    _stub_dns(monkeypatch, {"evil.example.com": ["10.1.2.3"]})
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, text="secret")

    monitor = _http_monitor("https://evil.example.com/")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await worker._http_check(client, monitor)
    assert result.status == "down"
    assert "SSRF" in (result.error_message or "")
    assert calls == []


async def test_http_check_pins_validated_ip_and_sends_host_header(
    ssrf_strict, monkeypatch
):
    _stub_dns(monkeypatch, {"example.com": ["93.184.215.14"]})
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["host"] = request.url.host
        captured["headers"] = dict(request.headers)
        return httpx.Response(200, text="ok")

    monitor = _http_monitor("https://example.com/health", keyword="ok")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await worker._http_check(client, monitor)
    assert result.status == "up", result.error_message
    # Connect went to the validated IP; HTTP Host kept the original name.
    assert captured["host"] == "93.184.215.14"
    assert captured["headers"]["host"] == "example.com"


async def test_http_check_redirect_to_private_is_not_followed(
    ssrf_strict, monkeypatch
):
    _stub_dns(monkeypatch, {"example.com": ["93.184.215.14"]})
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(
            302, headers={"Location": "http://169.254.169.254/latest/meta-data/"}
        )

    monitor = _http_monitor("https://example.com/start")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await worker._http_check(client, monitor)
    assert result.status == "down"
    assert "SSRF" in (result.error_message or "")
    assert len(calls) == 1  # only the initial (public) request went out


async def test_http_check_redirect_to_public_is_followed(ssrf_strict, monkeypatch):
    _stub_dns(monkeypatch, {"example.com": ["93.184.215.14"]})
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if request.url.path == "/start":
            return httpx.Response(302, headers={"Location": "/final"})
        return httpx.Response(200, text="ok")

    monitor = _http_monitor("https://example.com/start", keyword="ok")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await worker._http_check(client, monitor)
    assert result.status == "up", result.error_message
    assert len(calls) == 2


# --- Connect-time: worker TCP checks -----------------------------------------


async def test_tcp_check_blocks_loopback_listener(ssrf_strict):
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    listener.settimeout(0.5)
    port = listener.getsockname()[1]
    try:
        monitor = Monitor(
            name="tcp-ssrf",
            url=f"127.0.0.1:{port}",
            monitor_type="tcp",
            timeout_ms=2000,
        )
        monitor.id = 999
        result = await worker._tcp_check(monitor)
        assert result.status == "down"
        assert "SSRF" in (result.error_message or "")
        with pytest.raises(socket.timeout):
            listener.accept()
    finally:
        listener.close()


async def test_tcp_check_blocks_hostname_resolving_loopback(
    ssrf_strict, monkeypatch
):
    _stub_dns(monkeypatch, {"sneaky.example.com": ["127.0.0.1"]})
    monitor = Monitor(
        name="tcp-ssrf",
        url="sneaky.example.com:443",
        monitor_type="tcp",
        timeout_ms=2000,
    )
    monitor.id = 999
    result = await worker._tcp_check(monitor)
    assert result.status == "down"
    assert "SSRF" in (result.error_message or "")


# --- Connect-time: webhook delivery, remediation, workflow steps -------------


async def test_deliver_webhook_blocks_private_endpoint(auth_client, ssrf_strict):
    created = await auth_client.post(
        "/api/v1/webhooks", json={"url": "https://hooks.example.com/hook"}
    )
    # The API would reject a private URL in strict mode; insert the row the
    # way a pre-fix DB could already contain it, then fire delivery.
    async with AsyncSessionLocal() as db:
        hook = WebhookEndpoint(
            org_id=created.json()["org_id"],
            url="http://127.0.0.1:1/hook",
            secret="x" * 12,
            is_active=True,
        )
        db.add(hook)
        await db.commit()
        delivery = await worker.deliver_webhook(db, hook, "webhook.test", {})
    assert delivery.success is False
    assert delivery.response_status is None
    assert "SSRF" in (delivery.error_message or "")
    assert delivery.status == "dead"  # terminal: never retried into loopback


async def test_remediation_blocks_private_url_without_request(
    auth_client, ssrf_strict, monkeypatch
):
    from app.core import remediation

    calls = []

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def request(self, method, url, content=None, headers=None, **kw):
            calls.append(url)
            return httpx.Response(200)

    monkeypatch.setattr(remediation, "_make_client", FakeClient)
    org_id = None
    async with AsyncSessionLocal() as db:
        from sqlalchemy import select

        from app.models import Organization

        org_id = (await db.scalars(select(Organization))).first().id
        action = RemediationAction(
            org_id=org_id,
            name="restart",
            url="http://169.254.169.254/restart",
            method="POST",
            headers={},
            enabled=True,
        )
        db.add(action)
        await db.commit()
        run = await remediation.execute_remediation_action(db, action)
    assert run.status == "failed"
    assert "SSRF" in (run.error or "")
    assert calls == []


async def test_workflow_step_blocks_private_url(ssrf_strict):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, text="ok")

    workflow = SyntheticWorkflow(
        id=1,
        org_id=1,
        name="flow",
        interval_seconds=300,
        steps_json=json.dumps(
            [{"name": "probe", "method": "GET", "url": "http://10.0.0.9/x"}]
        ),
        is_active=True,
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        run = await worker.run_synthetic_workflow(client, workflow)
    assert run.status == "down"
    assert calls == []
    assert "SSRF" in run.step_results[0]["error"]


async def test_create_http_monitor_rejects_mixed_dns_answer(
    auth_client, ssrf_strict, monkeypatch
):
    # Any non-public answer poisons the whole name at save time.
    _stub_dns(monkeypatch, {"mixed.example.com": ["93.184.215.14", "10.0.0.9"]})
    resp = await _create_monitor(auth_client, "https://mixed.example.com/health")
    assert resp.status_code == 422, resp.text


async def test_redirect_cross_host_strips_authorization(ssrf_strict, monkeypatch):
    _stub_dns(
        monkeypatch,
        {
            "example.com": ["93.184.215.14"],
            "other.example.com": ["93.184.215.15"],
        },
    )
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(dict(request.headers))
        if request.url.path == "/start":
            return httpx.Response(
                302, headers={"Location": "https://other.example.com/final"}
            )
        return httpx.Response(200, text="ok")

    monitor = _http_monitor(
        "https://example.com/start",
        keyword="ok",
        request_headers_json=json.dumps({"Authorization": "Bearer secret"}),
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await worker._http_check(client, monitor)
    assert result.status == "up", result.error_message
    assert len(seen) == 2
    assert seen[0].get("authorization") == "Bearer secret"
    assert "authorization" not in seen[1]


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


async def test_redirect_cross_host_strips_all_credential_headers(
    ssrf_strict, monkeypatch
):
    # Issue #120: X-API-Key / Proxy-Authorization are tenant-supplied
    # check credentials just like Authorization — a cross-host redirect
    # must not receive any of them (previously only Authorization and
    # Cookie were stripped, so the other two leaked to the new host).
    _stub_dns(
        monkeypatch,
        {
            "example.com": ["93.184.215.14"],
            "other.example.com": ["93.184.215.15"],
        },
    )
    monkeypatch.setattr(worker, "tls_cert_expiry_days", lambda *a, **kw: None)
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(dict(request.headers))
        if request.url.path == "/start":
            return httpx.Response(
                302, headers={"Location": "https://other.example.com/final"}
            )
        return httpx.Response(200, text="ok")

    monitor = _http_monitor(
        "https://example.com/start",
        keyword="ok",
        request_headers_json=json.dumps(_CREDENTIAL_HEADERS),
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await worker._http_check(client, monitor)
    assert result.status == "up", result.error_message
    assert len(seen) == 2
    # Sanity: the first (same-origin) hop carries every credential.
    for name in _CREDENTIAL_HEADER_NAMES:
        assert name in seen[0], f"{name} missing on first hop"
    # None survives to the cross-host hop; non-sensitive headers do.
    for name in _CREDENTIAL_HEADER_NAMES:
        assert name not in seen[1], f"{name} leaked to cross-host redirect"
    assert seen[1].get("x-trace") == "keep-me"


async def test_redirect_https_downgrade_strips_all_credential_headers(
    ssrf_strict, monkeypatch
):
    # Issue #120: an https->http downgrade to the *same* host must not
    # carry credentials over plaintext (previously only Authorization
    # was stripped on downgrade, so Cookie / X-API-Key /
    # Proxy-Authorization all survived to the http hop).
    _stub_dns(monkeypatch, {"example.com": ["93.184.215.14"]})
    monkeypatch.setattr(worker, "tls_cert_expiry_days", lambda *a, **kw: None)
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(dict(request.headers))
        if request.url.path == "/start":
            return httpx.Response(
                302, headers={"Location": "http://example.com/final"}
            )
        return httpx.Response(200, text="ok")

    monitor = _http_monitor(
        "https://example.com/start",
        keyword="ok",
        request_headers_json=json.dumps(_CREDENTIAL_HEADERS),
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await worker._http_check(client, monitor)
    assert result.status == "up", result.error_message
    assert len(seen) == 2
    # Sanity: the https hop carried the credentials...
    assert seen[0].get("authorization") == "Bearer secret"
    # ...and the plaintext same-host hop carried none of them.
    for name in _CREDENTIAL_HEADER_NAMES:
        assert name not in seen[1], f"{name} leaked over plaintext downgrade"
    assert seen[1].get("x-trace") == "keep-me"


async def test_tls_probe_skipped_when_dns_flips_private(ssrf_strict, monkeypatch):
    # First resolution (the HTTP check) is public; the probe's separate
    # validation flips to a private answer and must skip the probe
    # rather than dialing the internal target.
    state = {"calls": 0}

    def flaky_getaddrinfo(host, port=None, *args, **kwargs):
        state["calls"] += 1
        ip = "93.184.215.14" if state["calls"] < 2 else "10.0.0.9"
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port or 0))]

    monkeypatch.setattr(socket, "getaddrinfo", flaky_getaddrinfo)
    probe_calls = []
    monkeypatch.setattr(
        worker, "tls_cert_expiry_days", lambda *a, **kw: probe_calls.append(a) or 42
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="ok")

    monitor = _http_monitor("https://example.com/health", keyword="ok")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await worker._http_check(client, monitor)
    assert result.status == "up", result.error_message
    assert result.ssl_expiry_days is None
    assert probe_calls == []
