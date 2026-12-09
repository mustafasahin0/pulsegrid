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

_TOOL_PATH = (
    Path(__file__).resolve().parents[2] / "tools" / "pulsegrid_agent.py"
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

    def read(self):
        return self._body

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
        self.calls.append((request.get_method(), url, request.data))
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
    methods_urls = [(m, u) for m, u, _ in opener.calls]
    assert methods_urls[0][1].endswith("/me/heartbeat")
    assert "/me/jobs?limit=20" in methods_urls[1][1]

    results = [
        json.loads(data)
        for _, url, data in opener.calls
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


def test_main_requires_token():
    with pytest.raises(SystemExit):
        agent.main(["--server", "http://pulsegrid.test", "--once"])
