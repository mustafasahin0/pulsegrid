"""V16.4: stdlib probe-agent runner (tools/pulsegrid_agent.py).

The tool is imported by path (importlib) and exercised hermetically:
HTTP execution against fake openers (status mismatch, keyword
miss/hit, JSON assertions pass/fail, degraded latency, transport
errors, HTTPError-as-response, header/body forwarding), TCP against
a real loopback listener and a closed port, the pure
evaluate_json_assertion semantics mirroring the worker, the result
payload builder shape, a full fake cycle (heartbeat -> jobs ->
execute -> post), and `main --once` exit codes + token-never-logged.
No external network anywhere.
"""
import hashlib
import hmac as _hmac
import importlib.util
import io
import json
import socket
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest


def _find_agent_tool() -> Path | None:
    """Locate tools/pulsegrid_agent.py across checkout/container layouts.

    Host/CI: <repo>/tools (an ancestor of this file). Backend image:
    the repo-root tools/ dir is NOT shipped (build context is
    ./backend), so the file only exists when bind-mounted at /tools
    or /app/tools. Search ancestors first, then the absolute mounts.
    """
    candidates = [
        *(parent / "tools" / "pulsegrid_agent.py"
          for parent in Path(__file__).resolve().parents),
        Path("/tools/pulsegrid_agent.py"),
        Path("/app/tools/pulsegrid_agent.py"),
    ]
    return next((c for c in candidates if c.is_file()), None)


_TOOL_PATH = _find_agent_tool()
if _TOOL_PATH is None:
    pytest.skip(
        "tools/pulsegrid_agent.py is not shipped in the backend image; "
        "run these tests from a host/CI checkout or bind-mount the repo "
        "tools dir (docker compose run --rm -v $PWD/tools:/tools:ro backend pytest)",
        allow_module_level=True,
    )
_spec = importlib.util.spec_from_file_location("pulsegrid_agent", _TOOL_PATH)
agent = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(agent)


# --- Fakes --------------------------------------------------------------------------


class FakeResponse:
    def __init__(self, status: int = 200, body: bytes = b""):
        self.status = status
        self._body = body
        self.closed = False

    def read(self, size: int = -1):
        return self._body if size is None or size < 0 else self._body[:size]

    def getcode(self):
        return self.status

    def close(self):
        self.closed = True


def _fixed_opener(response=None, exc=None, delay: float = 0.0):
    """Opener returning one canned response (or raising) for any request."""
    calls = []

    def opener(request, timeout=None):
        calls.append((request, timeout))
        if delay:
            time.sleep(delay)
        if exc is not None:
            raise exc
        return response

    opener.calls = calls
    return opener


def _job(**overrides) -> dict:
    job = {
        "monitor_id": 7,
        "name": "API",
        "monitor_type": "http",
        "url": "http://target.test/health",
        "method": "GET",
        "interval_seconds": 60,
        "timeout_ms": 10000,
        "expected_status": 200,
        "keyword": None,
        "request_headers_json": None,
        "request_body": None,
        "json_path_assertion": None,
        "degraded_threshold_ms": None,
    }
    job.update(overrides)
    return job


# --- Pure JSON assertion parity --------------------------------------------------------


def test_evaluate_json_assertion_parity():
    body = '{"status": "ok", "data": {"healthy": true, "items": [10, 20]}}'
    assert agent.evaluate_json_assertion(body, "status=ok") is None
    assert agent.evaluate_json_assertion(body, "data.healthy=true") is None
    assert agent.evaluate_json_assertion(body, "data.items.1=20") is None
    assert agent.evaluate_json_assertion(body, "status=bad") == (
        "Assertion 'status=bad' failed: got 'ok'"
    )
    assert "not found" in agent.evaluate_json_assertion(body, "data.missing=x")
    assert "not valid JSON" in agent.evaluate_json_assertion("nope", "status=ok")
    assert agent.evaluate_json_assertion(body, "no-separator") == (
        "Invalid assertion 'no-separator' "
        "(expected path=value, e.g. status=ok or data.healthy=true)"
    )


# --- HTTP execution ----------------------------------------------------------------------


def test_http_status_mismatch_is_down():
    opener = _fixed_opener(FakeResponse(503, b"oops"))
    outcome = agent.execute_http(_job(), opener=opener)
    assert outcome["status"] == "down"
    assert outcome["status_code"] == 503
    assert outcome["error_message"] == "Expected status 200, got 503"
    assert outcome["assertion_error"] is None
    assert isinstance(outcome["latency_ms"], int)


def test_http_error_status_treated_as_response_not_transport_error():
    err = urllib.error.HTTPError(
        "http://target.test/health", 500, "Server Error", None, io.BytesIO(b"boom")
    )
    outcome = agent.execute_http(_job(), opener=_fixed_opener(exc=err))
    assert outcome["status"] == "down"
    assert outcome["status_code"] == 500
    assert outcome["error_message"] == "Expected status 200, got 500"


def test_http_keyword_hit_and_miss():
    job = _job(keyword="healthy")
    hit = agent.execute_http(
        job, opener=_fixed_opener(FakeResponse(200, b"all healthy here"))
    )
    assert hit["status"] == "up"
    assert hit["status_code"] == 200

    miss = agent.execute_http(
        job, opener=_fixed_opener(FakeResponse(200, b"nothing here"))
    )
    assert miss["status"] == "down"
    assert miss["error_message"] == "Keyword 'healthy' not found in response body"


def test_http_json_assertion_pass_and_fail():
    job = _job(json_path_assertion="data.ready=true")
    ok = agent.execute_http(
        job, opener=_fixed_opener(FakeResponse(200, b'{"data": {"ready": true}}'))
    )
    assert ok["status"] == "up"

    bad = agent.execute_http(
        job, opener=_fixed_opener(FakeResponse(200, b'{"data": {"ready": false}}'))
    )
    assert bad["status"] == "down"
    assert bad["assertion_error"] == (
        "Assertion 'data.ready=true' failed: got 'false'"
    )
    assert bad["error_message"] == bad["assertion_error"]


def test_http_degraded_when_latency_exceeds_threshold():
    job = _job(degraded_threshold_ms=10)
    outcome = agent.execute_http(
        job, opener=_fixed_opener(FakeResponse(200, b"ok"), delay=0.06)
    )
    assert outcome["status"] == "degraded"
    assert outcome["latency_ms"] >= 50
    assert outcome["status_code"] == 200


def test_http_transport_error_is_down_with_error_string():
    exc = urllib.error.URLError("connection refused")
    outcome = agent.execute_http(_job(), opener=_fixed_opener(exc=exc))
    assert outcome["status"] == "down"
    assert outcome["status_code"] is None
    assert outcome["error_message"].startswith("URLError: ")
    assert "connection refused" in outcome["error_message"]


def test_http_forwards_method_headers_and_body():
    opener = _fixed_opener(FakeResponse(201, b"created"))
    job = _job(
        url="http://target.test/items",
        method="POST",
        expected_status=201,
        request_headers_json=json.dumps({"X-API-Key": "s3cret", "X-Trace": "t-1"}),
        request_body='{"a": 1}',
    )
    outcome = agent.execute_http(job, opener=opener)
    assert outcome["status"] == "up"
    request, timeout = opener.calls[0]
    assert request.get_method() == "POST"
    assert request.data == b'{"a": 1}'
    headers = {k.lower(): v for k, v in request.headers.items()}
    assert headers["x-api-key"] == "s3cret"
    assert headers["x-trace"] == "t-1"
    assert timeout == 10.0


def test_http_unusable_headers_json_falls_back_to_none():
    opener = _fixed_opener(FakeResponse(200, b"ok"))
    outcome = agent.execute_http(
        _job(request_headers_json="not json"), opener=opener
    )
    assert outcome["status"] == "up"
    request, _ = opener.calls[0]
    assert not request.headers


# --- TCP execution (real loopback sockets) -----------------------------------------------


def _free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def test_tcp_up_against_loopback_listener():
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    port = listener.getsockname()[1]

    def accept_once():
        conn, _ = listener.accept()
        conn.close()
        listener.close()

    thread = threading.Thread(target=accept_once, daemon=True)
    thread.start()
    outcome = agent.execute_tcp(
        _job(monitor_type="tcp", url=f"127.0.0.1:{port}", timeout_ms=5000)
    )
    thread.join(timeout=5)
    assert outcome["status"] == "up"
    assert outcome["status_code"] is None
    assert outcome["error_message"] is None
    assert isinstance(outcome["latency_ms"], int) and outcome["latency_ms"] >= 0


def test_tcp_down_against_closed_port():
    port = _free_port()
    outcome = agent.execute_tcp(
        _job(monitor_type="tcp", url=f"127.0.0.1:{port}", timeout_ms=2000)
    )
    assert outcome["status"] == "down"
    assert outcome["status_code"] is None
    assert "ConnectionRefusedError" in outcome["error_message"]


def test_tcp_invalid_target_is_down_without_latency():
    outcome = agent.execute_tcp(_job(monitor_type="tcp", url="no-port-here"))
    assert outcome["status"] == "down"
    assert outcome["latency_ms"] is None
    assert outcome["error_message"] == (
        "Invalid TCP target 'no-port-here' (expected host:port)"
    )


# --- Payload builder + dispatch ------------------------------------------------------------


def test_build_result_payload_shape():
    outcome = {
        "status": "degraded",
        "latency_ms": 123,
        "status_code": 200,
        "error_message": None,
        "assertion_error": None,
    }
    payload = agent.build_result_payload(
        _job(monitor_id=42), outcome, checked_at="2026-12-09T12:00:00+00:00"
    )
    assert payload == {
        "monitor_id": 42,
        "status": "degraded",
        "latency_ms": 123,
        "status_code": 200,
        "error_message": None,
        "assertion_error": None,
        "checked_at": "2026-12-09T12:00:00+00:00",
    }


def test_execute_job_dispatches_and_rejects_dns():
    tcp_job = _job(monitor_type="tcp", url="127.0.0.1:9")
    seen = {}

    class DummySock:
        def close(self):
            seen["closed"] = True

    def fake_connect(host, port, timeout):
        seen["connect"] = (host, port, timeout)
        return DummySock()

    outcome = agent.execute_job(tcp_job, connect=fake_connect)
    assert outcome["status"] == "up"
    assert seen["connect"] == ("127.0.0.1", 9, 10.0)
    assert seen["closed"] is True

    dns_outcome = agent.execute_job(_job(monitor_type="dns", url="example.com"))
    assert dns_outcome["status"] == "down"
    assert "DNS" in dns_outcome["error_message"]


# --- Full cycle + main ------------------------------------------------------------------------


class _RoutingOpener:
    """Fake transport: server API routes + monitor target routes, recorded."""

    def __init__(self, jobs):
        self.jobs = jobs
        self.calls = []

    def __call__(self, request, timeout=None):
        url = request.full_url
        self.calls.append((request.get_method(), url, request.data, request))
        if url.endswith("/api/v1/probe-agents/me/heartbeat"):
            return FakeResponse(200, b'{"agent_id": 3, "ok": true}')
        if "/api/v1/probe-agents/me/jobs" in url:
            return FakeResponse(200, json.dumps(self.jobs).encode())
        if url.endswith("/api/v1/probe-agents/me/results"):
            return FakeResponse(201, b'{"id": 99, "status": "up", "checked_at": "2026-12-09T12:00:00+00:00"}')
        if url.startswith("http://target.test/"):
            return FakeResponse(200, b"healthy")
        raise AssertionError(f"unexpected URL {url}")


def test_run_cycle_heartbeats_polls_executes_posts():
    jobs = [
        _job(monitor_id=11, name="Web", url="http://target.test/health", keyword="healthy"),
        _job(monitor_id=12, name="DB", monitor_type="tcp", url="db.internal:5432"),
    ]
    opener = _RoutingOpener(jobs)

    class DummySock:
        def close(self):
            pass

    logs = []
    client = agent.AgentClient(
        "http://pulsegrid.test/", "pg_agent_secret-token", opener=opener
    )
    posted = agent.run_cycle(
        client,
        opener=opener,
        connect=lambda host, port, timeout: DummySock(),
        log=logs.append,
    )
    assert posted == 2
    methods_urls = [(m, u) for m, u, _, _ in opener.calls]
    assert methods_urls[0][1].endswith("/me/heartbeat")
    assert "/me/jobs?limit=20" in methods_urls[1][1]

    results = [
        json.loads(data)
        for _, url, data, _ in opener.calls
        if url.endswith("/probe-agents/me/results")
    ]
    assert [r["monitor_id"] for r in results] == [11, 12]
    assert [r["status"] for r in results] == ["up", "up"]
    assert all(r["checked_at"] for r in results)
    # Token/header secrecy: nothing logged carries the agent token.
    assert all("pg_agent_secret-token" not in line for line in logs)


def test_main_once_success_and_no_token_in_output(capsys):
    jobs = [_job(monitor_id=5, url="http://target.test/health")]
    opener = _RoutingOpener(jobs)
    code = agent.main(
        ["--server", "http://pulsegrid.test", "--token", "pg_agent_topsecret", "--once"],
        opener=opener,
    )
    assert code == 0
    captured = capsys.readouterr()
    assert "pg_agent_topsecret" not in captured.out
    assert "pg_agent_topsecret" not in captured.err


def test_main_once_auth_failure_returns_one_without_token(capsys):
    def opener(request, timeout=None):
        raise urllib.error.HTTPError(
            request.full_url, 401, "Unauthorized", None, io.BytesIO(b"{}")
        )

    code = agent.main(
        ["--server", "http://pulsegrid.test", "--token", "pg_agent_topsecret", "--once"],
        opener=opener,
    )
    assert code == 1
    captured = capsys.readouterr()
    assert "pg_agent_topsecret" not in captured.out + captured.err
    assert "401" in captured.err


def test_main_requires_token(monkeypatch):
    monkeypatch.delenv("PULSEGRID_AGENT_TOKEN", raising=False)
    with pytest.raises(SystemExit):
        agent.main(["--server", "http://pulsegrid.test", "--once"])


# --- Review regressions: never-raises, caps, heartbeat cadence -------------------------


def test_malformed_url_job_is_down_and_cycle_continues():
    # Scheme-less and invalid-IPv6 URLs raise ValueError at Request
    # construction; both must become down results, never raise.
    for bad_url in ("target.test/health", "http://[::1/health"):
        outcome = agent.execute_http(_job(url=bad_url))
        assert outcome["status"] == "down", bad_url
        assert outcome["status_code"] is None
        assert "ValueError" in outcome["error_message"]

    jobs = [
        _job(monitor_id=21, name="Broken", url="target.test/health"),
        _job(monitor_id=22, name="Fine", url="http://target.test/health"),
    ]
    opener = _RoutingOpener(jobs)
    client = agent.AgentClient("http://pulsegrid.test", "pg_agent_tok", opener=opener)
    posted = agent.run_cycle(client, opener=opener, log=lambda msg: None)
    assert posted == 2
    results = [
        json.loads(data)
        for _, url, data, _ in opener.calls
        if url.endswith("/probe-agents/me/results")
    ]
    assert [(r["monitor_id"], r["status"]) for r in results] == [
        (21, "down"),
        (22, "up"),
    ]


def test_oversized_response_is_capped(monkeypatch):
    monkeypatch.setattr(agent, "MAX_RESPONSE_BYTES", 16)
    # Keyword beyond the cap -> not found in the truncated prefix.
    opener = _fixed_opener(FakeResponse(200, b"x" * 64 + b"healthy"))
    outcome = agent.execute_http(_job(keyword="healthy"), opener=opener)
    assert outcome["status"] == "down"
    assert "not found" in outcome["error_message"]
    # Keyword inside the cap still matches (semantics preserved).
    opener = _fixed_opener(FakeResponse(200, b"healthy" + b"x" * 64))
    outcome = agent.execute_http(_job(keyword="healthy"), opener=opener)
    assert outcome["status"] == "up"


def test_heartbeat_between_jobs():
    jobs = [
        _job(monitor_id=31, url="http://target.test/a"),
        _job(monitor_id=32, url="http://target.test/b"),
        _job(monitor_id=33, url="http://target.test/c"),
    ]
    opener = _RoutingOpener(jobs)
    client = agent.AgentClient("http://pulsegrid.test", "pg_agent_tok", opener=opener)
    agent.run_cycle(client, opener=opener, log=lambda msg: None)
    server_paths = [
        url.split("/probe-agents/")[-1].split("?")[0]
        for _, url, _, _ in opener.calls
        if "/probe-agents/" in url
    ]
    assert server_paths == [
        "me/heartbeat",
        "me/jobs",
        "me/results",
        "me/heartbeat",
        "me/results",
        "me/heartbeat",
        "me/results",
    ]


def test_cross_host_redirect_strips_sensitive_headers():
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append((self.path, dict(self.headers)))
            if self.path == "/redir":
                self.send_response(302)
                self.send_header("Location", landing_url)
                self.end_headers()
                return
            body = b"ok"
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    landing_server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    redirect_server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    landing_url = (
        f"http://127.0.0.1:{landing_server.server_address[1]}/landing"
    )
    for server in (landing_server, redirect_server):
        threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        job = _job(
            url=f"http://127.0.0.1:{redirect_server.server_address[1]}/redir",
            request_headers_json=json.dumps(
                {
                    "Authorization": "Bearer secret",
                    "X-API-Key": "s3cret",
                    "X-Trace": "keep-me",
                }
            ),
        )
        outcome = agent.execute_http(job)  # default opener (redirect guard)
    finally:
        redirect_server.shutdown()
        landing_server.shutdown()
    assert outcome["status"] == "up"
    landing_headers = {
        k.lower(): v for k, v in dict(seen)["/landing"].items()
    }
    assert "authorization" not in landing_headers
    assert "x-api-key" not in landing_headers
    assert landing_headers["x-trace"] == "keep-me"


def test_https_to_http_downgrade_strips_sensitive_headers_same_host():
    # Issue #120: a same-host https->http redirect must drop every
    # sensitive header — the plaintext next hop must not receive tenant
    # credentials. The cross-host path above already stripped them; the
    # downgrade facet previously kept all of them. Direct handler
    # invocation keeps this hermetic (no TLS server needed).
    import email.message
    import io

    handler = agent._SensitiveHeaderRedirectHandler()
    req = urllib.request.Request(
        "https://example.com/start",
        headers={
            "Authorization": "Bearer secret",
            "X-API-Key": "s3cret",
            "Proxy-Authorization": "Basic proxy-secret",
            "Cookie": "session=secret",
            "X-Trace": "keep-me",
        },
    )
    new_req = handler.redirect_request(
        req,
        io.BytesIO(b""),
        302,
        "Found",
        email.message.Message(),
        "http://example.com/final",
    )
    assert new_req is not None
    for store in (new_req.headers, new_req.unredirected_hdrs):
        names = {k.lower() for k in store}
        for sensitive in ("authorization", "x-api-key", "cookie", "proxy-authorization"):
            assert sensitive not in names, f"{sensitive} survived the downgrade"
    # Non-sensitive headers still ride along to the plaintext hop.
    assert any(k.lower() == "x-trace" for k in new_req.headers)


# --- Token sources, insecure-server warning, poll validation ------------------------------


def _heartbeat_token(opener) -> str:
    for _, url, _, request in opener.calls:
        if url.endswith("/me/heartbeat"):
            headers = {k.lower(): v for k, v in request.headers.items()}
            return headers["x-agent-token"]
    raise AssertionError("no heartbeat call recorded")


def test_main_token_from_env(monkeypatch, capsys):
    monkeypatch.setenv("PULSEGRID_AGENT_TOKEN", "pg_agent_envtoken")
    opener = _RoutingOpener([_job(monitor_id=5, url="http://target.test/health")])
    code = agent.main(
        ["--server", "http://pulsegrid.test", "--once"], opener=opener
    )
    assert code == 0
    assert _heartbeat_token(opener) == "pg_agent_envtoken"
    assert "pg_agent_envtoken" not in capsys.readouterr().err


def test_main_token_from_file(tmp_path, monkeypatch):
    monkeypatch.delenv("PULSEGRID_AGENT_TOKEN", raising=False)
    token_file = tmp_path / "pg_agent_token"
    token_file.write_text("pg_agent_filetoken\n")
    opener = _RoutingOpener([])
    code = agent.main(
        [
            "--server",
            "http://pulsegrid.test",
            "--token-file",
            str(token_file),
            "--once",
        ],
        opener=opener,
    )
    assert code == 0
    assert _heartbeat_token(opener) == "pg_agent_filetoken"


def test_main_argv_token_takes_precedence_over_env(monkeypatch):
    monkeypatch.setenv("PULSEGRID_AGENT_TOKEN", "pg_agent_envtoken")
    opener = _RoutingOpener([])
    code = agent.main(
        [
            "--server",
            "http://pulsegrid.test",
            "--token",
            "pg_agent_argvtoken",
            "--once",
        ],
        opener=opener,
    )
    assert code == 0
    assert _heartbeat_token(opener) == "pg_agent_argvtoken"


def test_main_warns_on_nonloopback_http(capsys):
    opener = _RoutingOpener([])
    code = agent.main(
        [
            "--server",
            "http://example.com",
            "--token",
            "pg_agent_tok",
            "--once",
        ],
        opener=opener,
    )
    assert code == 0
    err = capsys.readouterr().err
    assert "WARNING" in err and "plaintext HTTP" in err
    assert "pg_agent_tok" not in err


@pytest.mark.parametrize(
    "server",
    ["http://localhost", "http://127.0.0.1:8080", "https://example.com"],
)
def test_main_no_warning_for_loopback_or_https(server, capsys):
    opener = _RoutingOpener([])
    code = agent.main(
        ["--server", server, "--token", "pg_agent_tok", "--once"],
        opener=opener,
    )
    assert code == 0
    assert "WARNING" not in capsys.readouterr().err


def test_main_allow_insecure_http_silences_warning(capsys):
    opener = _RoutingOpener([])
    code = agent.main(
        [
            "--server",
            "http://example.com",
            "--token",
            "pg_agent_tok",
            "--allow-insecure-http",
            "--once",
        ],
        opener=opener,
    )
    assert code == 0
    assert "WARNING" not in capsys.readouterr().err


@pytest.mark.parametrize("bad", ["0", "-5", "abc"])
def test_main_poll_interval_must_be_positive(bad):
    with pytest.raises(SystemExit):
        agent.main(
            ["--token", "pg_agent_tok", f"--poll-interval={bad}", "--once"]
        )


# --- Signed mode (HMAC-SHA256 data plane) -------------------------------------------


def _verify_signed_headers(request, secret: str, agent_id: int, key_id: str):
    """Independently recompute the signature from the wire headers/body.

    Deliberately does not call the agent's signing helpers, so a
    canonical-string drift between client and server construction is
    caught here.
    """
    assert "X-agent-token" not in {k.lower() for k in request.headers}
    assert request.headers.get("X-agent-id") == str(agent_id)
    assert request.headers.get("X-agent-key-id") == key_id
    timestamp = request.headers["X-agent-timestamp"]
    nonce = request.headers["X-agent-nonce"]
    assert len(nonce) >= 22
    parsed = urllib.parse.urlparse(request.full_url)
    target = parsed.path + (f"?{parsed.query}" if parsed.query else "")
    body = request.data or b""
    canonical = "\n".join(
        [
            "pulsegrid-agent-v1",
            request.get_method().upper(),
            target,
            timestamp,
            nonce,
            hashlib.sha256(body).hexdigest(),
        ]
    )
    expected = "hmac-sha256=" + _hmac.new(
        secret.encode(), canonical.encode(), hashlib.sha256
    ).hexdigest()
    assert request.headers["X-agent-signature"] == expected
    return timestamp, nonce


def test_signed_client_signs_every_request_with_fresh_nonce():
    opener = _fixed_opener(FakeResponse(200, b"[]"))
    client = agent.AgentClient(
        "http://pulsegrid.test",
        opener=opener,
        agent_id=42,
        key_id="key-abc",
        signing_secret="top-secret",
    )
    client.heartbeat()
    client.poll_jobs(limit=5)
    client.post_result({"monitor_id": 1, "status": "up"})

    assert len(opener.calls) == 3
    nonces = set()
    timestamps = set()
    for request, _ in opener.calls:
        ts, nonce = _verify_signed_headers(request, "top-secret", 42, "key-abc")
        nonces.add(nonce)
        timestamps.add(ts)
    assert len(nonces) == 3  # fresh nonce per request (replay protection)
    assert all(abs(int(t) - int(time.time())) <= 5 for t in timestamps)


def test_signed_client_requires_agent_id_key_id_and_secret():
    with pytest.raises(ValueError):
        agent.AgentClient("http://x.test", opener=_fixed_opener(), signing_secret="s")
    with pytest.raises(ValueError):
        agent.AgentClient(
            "http://x.test", opener=_fixed_opener(), agent_id=1, signing_secret="s"
        )
    with pytest.raises(ValueError):
        agent.AgentClient("http://x.test", opener=_fixed_opener())


def test_legacy_client_sends_token_header_unchanged():
    opener = _fixed_opener(FakeResponse(200, b"{}"))
    client = agent.AgentClient("http://pulsegrid.test", "pg_agent_tok", opener=opener)
    client.heartbeat()
    request = opener.calls[0][0]
    assert request.headers.get("X-agent-token") == "pg_agent_tok"
    assert "X-agent-signature" not in request.headers


def test_canonical_request_string_matches_server_construction():
    canonical = agent.canonical_request_string(
        "post", "/api/v1/probe-agents/me/results?x=1", "1700000000", "nonce123", b"{}"
    )
    assert canonical == "\n".join(
        [
            "pulsegrid-agent-v1",
            "POST",
            "/api/v1/probe-agents/me/results?x=1",
            "1700000000",
            "nonce123",
            hashlib.sha256(b"{}").hexdigest(),
        ]
    )


def test_enroll_agent_posts_unauthenticated_and_returns_secret():
    captured = {}

    def opener(request, timeout=None):
        captured["url"] = request.full_url
        captured["data"] = request.data
        captured["headers"] = dict(request.headers)
        return FakeResponse(
            201,
            b'{"agent_id": 42, "key_id": "k1", "signing_secret": "sekret", '
            b'"signing_secret_prefix": "sekret"}',
        )

    result = agent.enroll_agent(
        "http://pulsegrid.test", 42, "pg_agent_enroll_once", opener=opener
    )
    assert result["signing_secret"] == "sekret"
    assert captured["url"].endswith("/api/v1/probe-agents/enroll")
    assert json.loads(captured["data"]) == {
        "agent_id": 42,
        "enrollment_token": "pg_agent_enroll_once",
    }
    assert "X-agent-token" not in {k.lower() for k in captured["headers"]}
    assert "X-agent-signature" not in {k.lower() for k in captured["headers"]}


def test_enroll_agent_http_error_raises_api_error():
    def opener(request, timeout=None):
        raise urllib.error.HTTPError(
            request.full_url, 401, "Unauthorized", None, io.BytesIO(b"{}")
        )

    with pytest.raises(agent.AgentAPIError):
        agent.enroll_agent("http://x.test", 1, "bad", opener=opener)


def test_main_enroll_mode_prints_secret_once(capsys):
    def opener(request, timeout=None):
        return FakeResponse(
            201,
            b'{"agent_id": 42, "key_id": "k1", "signing_secret": "sekret", '
            b'"signing_secret_prefix": "sekret"}',
        )

    code = agent.main(
        [
            "--server",
            "http://pulsegrid.test",
            "--enroll",
            "42",
            "--enrollment-token",
            "pg_agent_enroll_once",
        ],
        opener=opener,
    )
    assert code == 0
    captured = capsys.readouterr()
    assert "signing_secret=sekret" in captured.out
    assert "key_id=k1" in captured.out
    assert "pg_agent_enroll_once" not in captured.out + captured.err


def test_main_enroll_failure_returns_one_without_token(capsys):
    def opener(request, timeout=None):
        raise urllib.error.HTTPError(
            request.full_url, 410, "Gone", None, io.BytesIO(b"{}")
        )

    code = agent.main(
        [
            "--server",
            "http://pulsegrid.test",
            "--enroll",
            "42",
            "--enrollment-token",
            "pg_agent_enroll_once",
        ],
        opener=opener,
    )
    assert code == 1
    captured = capsys.readouterr()
    assert "pg_agent_enroll_once" not in captured.out + captured.err


def test_main_signed_mode_uses_env_credentials(monkeypatch, capsys):
    monkeypatch.setenv("PULSEGRID_AGENT_ID", "42")
    monkeypatch.setenv("PULSEGRID_AGENT_KEY_ID", "k1")
    monkeypatch.setenv("PULSEGRID_AGENT_SIGNING_SECRET", "sekret")
    opener = _fixed_opener(FakeResponse(200, b"[]"))
    code = agent.main(
        ["--server", "http://pulsegrid.test", "--once"], opener=opener
    )
    assert code == 0
    assert "sekret" not in capsys.readouterr().out + capsys.readouterr().err
    # Heartbeat + jobs were both signed (no token header anywhere).
    for request, _ in opener.calls:
        assert "X-agent-token" not in {k.lower() for k in request.headers}
        assert request.headers.get("X-agent-signature", "").startswith("hmac-sha256=")


def test_main_signed_mode_requires_identity(monkeypatch):
    monkeypatch.setenv("PULSEGRID_AGENT_SIGNING_SECRET", "sekret")
    monkeypatch.delenv("PULSEGRID_AGENT_ID", raising=False)
    monkeypatch.delenv("PULSEGRID_AGENT_KEY_ID", raising=False)
    with pytest.raises(SystemExit):
        agent.main(["--server", "http://x.test", "--once"], opener=_fixed_opener())
