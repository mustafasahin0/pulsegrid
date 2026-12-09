#!/usr/bin/env python3
"""PulseGrid probe agent — self-hosted check runner (V16.4).

Standard-library only. Enrol an agent in the dashboard (Probe Agents
page), copy its one-time token, then run this on a machine you trust:

    python3 tools/pulsegrid_agent.py --server http://localhost \
        --token pg_agent_... [--poll-interval 10] [--once]

Loop: heartbeat -> poll due jobs -> execute each check locally ->
post the result back, sequentially. Results feed the exact same
check pipeline as cloud checks (incidents, thresholds, alerts).

SECURITY: agents are trusted runners. They can reach internal
targets (that is the point — checks from inside your network) and
they receive assigned monitors' custom request headers so they can
execute authenticated checks. Enrol only machines you trust, keep
the token secret (it is shown once at creation; only its SHA-256
hash is stored server-side — revoke by disabling/deleting the agent
in the dashboard), and this script never prints the token or any
header values (logs go to stderr).

Check semantics mirror the cloud worker for the fields jobs carry:
method/headers/body, expected_status, keyword substring, dotted
json_path_assertion (``a.b.c=expected``), and degraded_threshold_ms
(latency above it -> ``degraded`` when everything else passes).
Transport errors become ``down`` with the error string. TCP checks
are raw socket connects; latency comes from a monotonic clock.
Only http/tcp monitors can be assigned to agents in V16; assigned
monitors go stale while their agent is offline (no auto-incident
for agent-offline). Ingestion is at-least-once server-side (no
dedupe in V16), so a retried post may create an extra result row.
"""

import argparse
import json
import socket
import sys
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime

__all__ = [
    "AgentAPIError",
    "AgentClient",
    "build_result_payload",
    "evaluate_json_assertion",
    "execute_http",
    "execute_job",
    "execute_tcp",
    "main",
    "run_cycle",
]


# --- Check semantics (mirrors backend/app/worker.py) ------------------------------


def evaluate_json_assertion(body: str, assertion: str) -> str | None:
    """Evaluate a dot-notation assertion (``a.b.c=expected``) against a JSON body.

    Returns None when the assertion passes, otherwise a human-readable
    error mirroring the cloud worker's messages. Supports dict keys and
    list indices; booleans compare as "true"/"false", containers as JSON.
    """
    if "=" not in assertion:
        return (
            f"Invalid assertion '{assertion}' "
            "(expected path=value, e.g. status=ok or data.healthy=true)"
        )
    path, _, expected = assertion.partition("=")
    path = path.strip()
    expected = expected.strip()
    if not path:
        return f"Invalid assertion '{assertion}' (empty path)"
    try:
        data = json.loads(body)
    except ValueError:
        return f"Assertion '{assertion}' failed: response body is not valid JSON"
    current = data
    for segment in path.split("."):
        if isinstance(current, dict) and segment in current:
            current = current[segment]
        elif (
            isinstance(current, list)
            and segment.isdigit()
            and int(segment) < len(current)
        ):
            current = current[int(segment)]
        else:
            return f"Assertion '{assertion}' failed: path '{path}' not found in response"
    if isinstance(current, bool):
        actual_str = "true" if current else "false"
    elif isinstance(current, (dict, list)):
        actual_str = json.dumps(current)
    else:
        actual_str = str(current)
    if actual_str != expected:
        return f"Assertion '{assertion}' failed: got '{actual_str}'"
    return None


def _parse_custom_headers(raw: str | None) -> dict[str, str]:
    """Parse ``request_headers_json`` into a header dict; {} when unusable."""
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except ValueError:
        return {}
    if not isinstance(parsed, dict):
        return {}
    return {str(k): str(v) for k, v in parsed.items()}


def _timeout_seconds(job: dict) -> float:
    return max(int(job.get("timeout_ms") or 10000), 100) / 1000.0


def _outcome(status, latency_ms, status_code, error_message=None, assertion_error=None):
    return {
        "status": status,
        "latency_ms": latency_ms,
        "status_code": status_code,
        "error_message": error_message,
        "assertion_error": assertion_error,
    }


def execute_http(job: dict, opener=None) -> dict:
    """Execute one HTTP(S) job; never raises. Mirrors the worker's _http_check.

    ``opener`` is injectable for tests: a callable ``(request, timeout)``
    returning a response (or raising ``urllib.error.HTTPError`` for
    HTTP-status responses, exactly like ``urllib.request.urlopen``).
    Redirects follow urllib defaults (the opener handles them).
    """
    opener = opener or urllib.request.urlopen
    timeout = _timeout_seconds(job)
    headers = _parse_custom_headers(job.get("request_headers_json"))
    body = job.get("request_body")
    data = body.encode("utf-8") if isinstance(body, str) and body else None
    request = urllib.request.Request(
        job["url"],
        data=data,
        headers=headers,
        method=job.get("method") or "GET",
    )
    started = time.monotonic()
    try:
        resp = opener(request, timeout=timeout)
    except urllib.error.HTTPError as exc:
        resp = exc  # HTTPError *is* the response (status + body)
    except Exception as exc:  # noqa: BLE001 — a check must never crash the agent
        latency_ms = int((time.monotonic() - started) * 1000)
        return _outcome("down", latency_ms, None, f"{type(exc).__name__}: {exc}")
    try:
        status_code = int(getattr(resp, "status", None) or resp.getcode())
        raw = resp.read()
    except Exception as exc:  # noqa: BLE001
        latency_ms = int((time.monotonic() - started) * 1000)
        return _outcome("down", latency_ms, None, f"{type(exc).__name__}: {exc}")
    finally:
        close = getattr(resp, "close", None)
        if callable(close):
            close()
    latency_ms = int((time.monotonic() - started) * 1000)
    text = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
    expected_status = job.get("expected_status") or 200
    status_ok = status_code == expected_status
    error: str | None = None
    assertion_error: str | None = None
    if not status_ok:
        error = f"Expected status {expected_status}, got {status_code}"
    elif job.get("keyword") and job["keyword"] not in text:
        status_ok = False
        error = f"Keyword '{job['keyword']}' not found in response body"
    elif job.get("json_path_assertion"):
        assertion_error = evaluate_json_assertion(text, job["json_path_assertion"])
        if assertion_error:
            status_ok = False
            error = assertion_error
    if status_ok:
        threshold = job.get("degraded_threshold_ms")
        status = (
            "degraded"
            if threshold is not None and latency_ms > threshold
            else "up"
        )
    else:
        status = "down"
    return _outcome(status, latency_ms, status_code, error, assertion_error)


def _default_connect(host: str, port: int, timeout: float):
    return socket.create_connection((host, port), timeout=timeout)


def execute_tcp(job: dict, connect=None) -> dict:
    """TCP connect check against a host:port target; never raises.

    ``connect`` is injectable: ``(host, port, timeout) -> socket-like``
    (must provide ``close()``). Mirrors the worker's _tcp_check.
    """
    connect = connect or _default_connect
    timeout = _timeout_seconds(job)
    url = job["url"]
    host, sep, port_str = url.rpartition(":")
    try:
        port = int(port_str)
        if not host or not sep or not 0 < port <= 65535:
            raise ValueError("port out of range")
    except ValueError:
        return _outcome(
            "down",
            None,
            None,
            f"Invalid TCP target '{url}' (expected host:port)",
        )
    started = time.monotonic()
    try:
        sock = connect(host, port, timeout)
    except Exception as exc:  # noqa: BLE001 — a check must never crash the agent
        latency_ms = int((time.monotonic() - started) * 1000)
        return _outcome("down", latency_ms, None, f"{type(exc).__name__}: {exc}")
    latency_ms = int((time.monotonic() - started) * 1000)
    close = getattr(sock, "close", None)
    if callable(close):
        close()
    return _outcome("up", latency_ms, None)


def execute_job(job: dict, opener=None, connect=None) -> dict:
    """Dispatch one job on monitor_type (http default; tcp via socket)."""
    monitor_type = job.get("monitor_type") or "http"
    if monitor_type == "tcp":
        return execute_tcp(job, connect=connect)
    if monitor_type == "dns":
        # The server never assigns DNS monitors (422 at assignment
        # time); defensive only — never execute one as an agent.
        return _outcome(
            "down",
            None,
            None,
            "DNS monitors cannot be executed by probe agents in V16",
        )
    return execute_http(job, opener=opener)


def build_result_payload(job: dict, outcome: dict, checked_at: str | None = None) -> dict:
    """Assemble the POST /probe-agents/me/results body for one outcome."""
    if checked_at is None:
        checked_at = datetime.now(UTC).isoformat()
    return {
        "monitor_id": job["monitor_id"],
        "status": outcome["status"],
        "latency_ms": outcome.get("latency_ms"),
        "status_code": outcome.get("status_code"),
        "error_message": outcome.get("error_message"),
        "assertion_error": outcome.get("assertion_error"),
        "checked_at": checked_at,
    }


# --- Server client --------------------------------------------------------------------


class AgentAPIError(RuntimeError):
    """A heartbeat/poll/post call failed (never carries token or headers)."""


class AgentClient:
    """Thin client for the agent endpoints; opener injectable for tests."""

    def __init__(self, server: str, token: str, opener=None) -> None:
        self._base = server.rstrip("/")
        self._token = token
        self._opener = opener or urllib.request.urlopen

    def _request(self, method: str, path: str, body: dict | None = None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(
            f"{self._base}{path}",
            data=data,
            method=method,
            headers={
                "X-Agent-Token": self._token,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        try:
            resp = self._opener(request, timeout=30)
        except urllib.error.HTTPError as exc:
            raise AgentAPIError(f"{method} {path} failed: HTTP {exc.code}") from None
        except Exception as exc:  # noqa: BLE001 — surfaced uniformly to the loop
            raise AgentAPIError(f"{method} {path} failed: {exc}") from None
        try:
            raw = resp.read()
        finally:
            close = getattr(resp, "close", None)
            if callable(close):
                close()
        if not raw:
            return None
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", errors="replace")
        return json.loads(raw)

    def heartbeat(self) -> None:
        self._request("POST", "/api/v1/probe-agents/me/heartbeat", {})

    def poll_jobs(self, limit: int = 20) -> list:
        jobs = self._request("GET", f"/api/v1/probe-agents/me/jobs?limit={limit}")
        return jobs or []

    def post_result(self, payload: dict) -> None:
        self._request("POST", "/api/v1/probe-agents/me/results", payload)


# --- Loop -------------------------------------------------------------------------------


def _stderr_log(message: str) -> None:
    print(f"pulsegrid-agent: {message}", file=sys.stderr, flush=True)


def run_cycle(client: AgentClient, opener=None, connect=None, log=None) -> int:
    """One heartbeat -> poll -> execute -> post cycle. Returns results posted.

    A failed result post is logged and skipped (the job stays due and
    is re-offered next cycle — at-least-once ingestion server-side).
    Heartbeat/poll failures raise AgentAPIError to the caller.
    """
    log = log or _stderr_log
    client.heartbeat()
    jobs = client.poll_jobs()
    posted = 0
    for job in jobs:
        outcome = execute_job(job, opener=opener, connect=connect)
        payload = build_result_payload(job, outcome)
        label = f"job {job.get('monitor_id')} ({job.get('name') or '?'})"
        try:
            client.post_result(payload)
        except Exception as exc:  # noqa: BLE001 — one bad post must not stop the cycle
            log(f"{label}: result post failed: {exc}")
            continue
        posted += 1
        latency = outcome.get("latency_ms")
        suffix = f" ({latency}ms)" if latency is not None else ""
        log(f"{label}: {outcome['status']}{suffix}")
    return posted


def main(argv=None, opener=None, connect=None, sleep=None) -> int:
    parser = argparse.ArgumentParser(
        prog="pulsegrid_agent",
        description=(
            "PulseGrid probe agent: poll for assigned monitor jobs and "
            "post check results back. Only enrol machines you trust — "
            "agents can reach internal targets and see monitor headers."
        ),
    )
    parser.add_argument(
        "--server",
        default="http://localhost",
        help="PulseGrid base URL (default: http://localhost)",
    )
    parser.add_argument(
        "--token",
        required=True,
        help="Agent token pg_agent_... (shown once at creation; keep secret)",
    )
    parser.add_argument(
        "--poll-interval",
        type=float,
        default=10,
        help="Seconds between cycles in loop mode (default: 10)",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single cycle and exit",
    )
    args = parser.parse_args(argv)
    sleep = sleep or time.sleep
    client = AgentClient(args.server, args.token, opener=opener)
    if args.once:
        try:
            run_cycle(client, opener=opener, connect=connect)
        except Exception as exc:  # noqa: BLE001 — CLI boundary: report, exit 1
            _stderr_log(f"cycle failed: {exc}")
            return 1
        return 0
    _stderr_log(
        f"polling {args.server} every {args.poll_interval:g}s (Ctrl-C to stop)"
    )
    try:
        while True:
            try:
                run_cycle(client, opener=opener, connect=connect)
            except Exception as exc:  # noqa: BLE001 — keep polling; operator may fix config
                _stderr_log(f"cycle failed: {exc}")
            sleep(args.poll_interval)
    except KeyboardInterrupt:
        _stderr_log("stopped")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
