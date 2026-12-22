#!/usr/bin/env python3
"""PulseGrid probe agent — self-hosted check runner (V16.4).

Standard-library only. Enrol an agent in the dashboard (Probe Agents
page), copy its one-time token, then run this on a machine you trust:

    python3 tools/pulsegrid_agent.py --server http://localhost \
        --token pg_agent_... [--poll-interval 10] [--once]

Signed agents (created with auth mode ``signed``) instead exchange a
one-time enrollment token for a per-agent HMAC signing secret and
sign every request (timestamp + nonce + HMAC-SHA256 over the raw
body); no shared bearer token travels on the wire:

    python3 tools/pulsegrid_agent.py --server http://localhost \
        --enroll 42 --enrollment-token pg_agent_enroll_...
    # then, with the key_id and signing_secret printed once:
    python3 tools/pulsegrid_agent.py --server http://localhost \
        --agent-id 42 --key-id <key_id> \
        --signing-secret-file /path/to/signing-secret \
        [--poll-interval 10] [--once]

Loop: heartbeat -> poll due jobs -> execute each check locally ->
post the result back, sequentially. Results feed the exact same
check pipeline as cloud checks (incidents, thresholds, alerts).
Requires Python 3.9+ (standard library only).

SECURITY: agents are trusted runners. They can reach internal
targets (that is the point — checks from inside your network) and
they receive assigned monitors' custom request headers so they can
execute authenticated checks. Enrol only machines you trust, keep
the token/secret secret (it is shown once at creation; only its
SHA-256 hash is stored server-side — revoke by disabling/deleting
the agent in the dashboard), and this script never prints the token,
the secret, or any header values (logs go to stderr).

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

from __future__ import annotations

import argparse
import hashlib
import hmac
import ipaddress
import json
import os
import secrets
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

try:
    from datetime import UTC
except ImportError:  # Python < 3.11
    UTC = timezone.utc  # noqa: UP017 — fallback for <3.11 lacks datetime.UTC

__all__ = [
    "MAX_RESPONSE_BYTES",
    "AgentAPIError",
    "AgentClient",
    "build_result_payload",
    "canonical_request_string",
    "enroll_agent",
    "evaluate_json_assertion",
    "execute_http",
    "execute_job",
    "execute_tcp",
    "main",
    "run_cycle",
    "sign_request",
]

#: Cap on response bytes read per HTTP check (keyword/JSON semantics
#: apply to the truncated prefix). Bounds memory against huge or
#: slow-drip bodies; the socket timeout alone is per-operation.
MAX_RESPONSE_BYTES = 1_000_000

#: Header names stripped when a redirect crosses to another host or
#: downgrades https->http (mirrors the worker's sensitive-header set —
#: urllib otherwise forwards *every* custom header across redirects).
_SENSITIVE_HEADERS = frozenset(
    {"authorization", "x-api-key", "cookie", "proxy-authorization"}
)


class _SensitiveHeaderRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Drop sensitive headers on cross-host redirects and on https->http
    downgrades (issue #120) — a different host or a plaintext next hop
    must never receive tenant credentials."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new_req = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new_req is None:
            return None
        old_parsed = urllib.parse.urlparse(req.full_url)
        new_parsed = urllib.parse.urlparse(newurl)
        cross_host = new_parsed.netloc != old_parsed.netloc
        # Issue #120: an https->http downgrade to the *same* host must
        # not carry credentials over plaintext either.
        downgrade = (
            old_parsed.scheme.lower() == "https"
            and new_parsed.scheme.lower() == "http"
        )
        if cross_host or downgrade:
            for store in (new_req.headers, new_req.unredirected_hdrs):
                for name in list(store):
                    if name.lower() in _SENSITIVE_HEADERS:
                        del store[name]
        return new_req


def _default_opener():
    """urlopen-equivalent opener with the sensitive-header redirect guard."""
    return urllib.request.build_opener(_SensitiveHeaderRedirectHandler()).open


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
    Redirects follow urllib defaults, except the default opener strips
    sensitive headers (Authorization, X-API-Key, Cookie, …) on
    cross-host redirects and on https->http downgrades — see
    _SensitiveHeaderRedirectHandler.
    """
    opener = opener or _default_opener()
    started = time.monotonic()

    def _construction_down(exc: Exception) -> dict:
        latency_ms = int((time.monotonic() - started) * 1000)
        return _outcome("down", latency_ms, None, f"{type(exc).__name__}: {exc}")

    try:
        timeout = _timeout_seconds(job)
        headers = _parse_custom_headers(job.get("request_headers_json"))
        body = job.get("request_body")
        data = body.encode("utf-8") if isinstance(body, str) and body else None
        # Construction stays inside the never-raises boundary: a
        # malformed stored URL (scheme-less, bad IPv6 — the API only
        # length-validates http targets) raises ValueError here, and
        # must become a down result, not a wedged cycle.
        request = urllib.request.Request(
            job.get("url") or "",
            data=data,
            headers=headers,
            method=job.get("method") or "GET",
        )
    except Exception as exc:  # noqa: BLE001 — malformed job -> down, never raise
        return _construction_down(exc)
    try:
        resp = opener(request, timeout=timeout)
    except urllib.error.HTTPError as exc:
        resp = exc  # HTTPError *is* the response (status + body)
    except Exception as exc:  # noqa: BLE001 — a check must never crash the agent
        return _construction_down(exc)
    try:
        status_code = int(getattr(resp, "status", None) or resp.getcode())
        # Bounded read (+1 to detect overflow), then truncate to the cap.
        raw = resp.read(MAX_RESPONSE_BYTES + 1)
        if isinstance(raw, bytes) and len(raw) > MAX_RESPONSE_BYTES:
            raw = raw[:MAX_RESPONSE_BYTES]
    except Exception as exc:  # noqa: BLE001
        return _construction_down(exc)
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


# --- Request signing (signed agents) ---------------------------------------------------


#: Version tag of the canonical request string; keep in sync with
#: ``backend/app/core/agent_signing.py`` — the server verifies with
#: exactly this construction.
CANONICAL_VERSION = "pulsegrid-agent-v1"


def canonical_request_string(
    method: str, target: str, timestamp: str, nonce: str, body: bytes
) -> str:
    """Build the newline-joined string that HMAC signs.

    ``target`` is the path plus ``?query`` when a query string is
    present (``request.url.path`` semantics on the server), exactly
    as sent on the wire; ``timestamp``/``nonce`` are the raw header
    values; ``body`` is the exact request bytes (empty for GET).
    """
    body_hash = hashlib.sha256(body).hexdigest()
    return "\n".join(
        [CANONICAL_VERSION, method.upper(), target, timestamp, nonce, body_hash]
    )


def sign_request(secret: str, canonical: str) -> str:
    """Return ``hmac-sha256=<hex>`` for a canonical request string."""
    digest = hmac.new(secret.encode("utf-8"), canonical.encode("utf-8"), hashlib.sha256)
    return f"hmac-sha256={digest.hexdigest()}"


def _signed_headers(agent_id: int, key_id: str, secret: str, method: str, path: str, data: bytes | None) -> dict:
    timestamp = str(int(time.time()))
    nonce = secrets.token_urlsafe(16)  # 22 chars, matches the server minimum
    canonical = canonical_request_string(method, path, timestamp, nonce, data or b"")
    return {
        "X-Agent-Id": str(agent_id),
        "X-Agent-Key-Id": key_id,
        "X-Agent-Timestamp": timestamp,
        "X-Agent-Nonce": nonce,
        "X-Agent-Signature": sign_request(secret, canonical),
    }


# --- Server client --------------------------------------------------------------------


class AgentAPIError(RuntimeError):
    """A heartbeat/poll/post call failed (never carries token or headers)."""


class AgentClient:
    """Thin client for the agent endpoints; opener injectable for tests.

    Legacy mode: ``AgentClient(server, token)`` sends ``X-Agent-Token``.
    Signed mode: pass ``agent_id=``, ``key_id=`` and ``signing_secret=``
    (keyword-only); every request is then HMAC-signed with a fresh
    timestamp and nonce and no token header is sent.
    """

    def __init__(
        self,
        server: str,
        token: str | None = None,
        opener=None,
        *,
        agent_id: int | None = None,
        key_id: str | None = None,
        signing_secret: str | None = None,
    ) -> None:
        if signing_secret is not None:
            if agent_id is None or not key_id:
                raise ValueError(
                    "signed mode requires agent_id and key_id alongside signing_secret"
                )
            self._signed = (agent_id, key_id, signing_secret)
            self._token = None
        else:
            if not token:
                raise ValueError("legacy mode requires a token")
            self._signed = None
            self._token = token
        self._base = server.rstrip("/")
        self._opener = opener or _default_opener()

    def _request(self, method: str, path: str, body: dict | None = None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if self._signed is not None:
            agent_id, key_id, secret = self._signed
            headers.update(_signed_headers(agent_id, key_id, secret, method, path, data))
        else:
            headers["X-Agent-Token"] = self._token
        request = urllib.request.Request(
            f"{self._base}{path}",
            data=data,
            method=method,
            headers=headers,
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


def enroll_agent(server: str, agent_id: int, enrollment_token: str, opener=None) -> dict:
    """Exchange a one-time enrollment token for a signing secret.

    Returns the parsed ``ProbeAgentEnrolled`` body (``agent_id``,
    ``key_id``, ``signing_secret``, ``signing_secret_prefix``). The
    secret is shown exactly once — the caller must persist it securely
    (file/env) and never log it.
    """
    opener = opener or _default_opener()
    data = json.dumps(
        {"agent_id": agent_id, "enrollment_token": enrollment_token}
    ).encode("utf-8")
    request = urllib.request.Request(
        f"{server.rstrip('/')}/api/v1/probe-agents/enroll",
        data=data,
        method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    try:
        resp = opener(request, timeout=30)
    except urllib.error.HTTPError as exc:
        raise AgentAPIError(f"enroll failed: HTTP {exc.code}") from None
    except Exception as exc:  # noqa: BLE001 — surfaced uniformly to the caller
        raise AgentAPIError(f"enroll failed: {exc}") from None
    try:
        raw = resp.read()
    finally:
        close = getattr(resp, "close", None)
        if callable(close):
            close()
    if not raw:
        return {}
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", errors="replace")
    return json.loads(raw)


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
    for index, job in enumerate(jobs):
        if index > 0:
            # Re-heartbeat between jobs so a long sequential cycle
            # cannot flap the agent offline (online = seen <120s);
            # a failure here aborts the cycle and remaining jobs are
            # simply re-offered next cycle.
            client.heartbeat()
        try:
            outcome = execute_job(job, opener=opener, connect=connect)
        except Exception as exc:  # noqa: BLE001 — isolate jobs: one bad job never wedges the cycle
            outcome = _outcome(
                "down", None, None, f"{type(exc).__name__}: {exc}"
            )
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


def _positive_float(value: str) -> float:
    try:
        parsed = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid float value: {value!r}") from None
    if parsed <= 0:
        raise argparse.ArgumentTypeError("--poll-interval must be > 0")
    return parsed


def _is_loopback_host(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _warn_if_insecure_server(server: str, allow_insecure: bool) -> None:
    """Warn (stderr) when credentials would travel over plaintext HTTP
    to a non-loopback host. Loopback http stays quiet — local dev/E2E
    against http://localhost is a supported setup."""
    parsed = urllib.parse.urlparse(server)
    if parsed.scheme != "http" or allow_insecure:
        return
    if _is_loopback_host(parsed.hostname or ""):
        return
    _stderr_log(
        f"WARNING: --server {server} uses plaintext HTTP to a "
        "non-loopback host — the agent credentials and monitor "
        "request headers will travel unencrypted. Use an https:// "
        "server URL or pass --allow-insecure-http to silence this warning."
    )


def _resolve_token(args, parser: argparse.ArgumentParser) -> str:
    """Token precedence: --token > --token-file > $PULSEGRID_AGENT_TOKEN.

    Prefer the env var or a file (e.g. from your secret manager) over
    argv, which leaks into process listings and shell history.
    """
    token = args.token
    if token is None and args.token_file:
        try:
            with open(args.token_file, encoding="utf-8") as fh:
                token = fh.read().strip() or None
        except OSError as exc:
            parser.error(f"cannot read --token-file: {exc.strerror or exc}")
    if token is None:
        token = os.environ.get("PULSEGRID_AGENT_TOKEN") or None
    if not token:
        parser.error(
            "--token, --token-file, or the PULSEGRID_AGENT_TOKEN "
            "environment variable is required"
        )
    return token


def _resolve_enrollment_token(args, parser: argparse.ArgumentParser) -> str:
    """Enrollment token precedence: --enrollment-token > --enrollment-token-file > $PULSEGRID_AGENT_ENROLLMENT_TOKEN."""
    token = args.enrollment_token
    if token is None and args.enrollment_token_file:
        try:
            with open(args.enrollment_token_file, encoding="utf-8") as fh:
                token = fh.read().strip() or None
        except OSError as exc:
            parser.error(f"cannot read --enrollment-token-file: {exc.strerror or exc}")
    if token is None:
        token = os.environ.get("PULSEGRID_AGENT_ENROLLMENT_TOKEN") or None
    if not token:
        parser.error(
            "--enrollment-token, --enrollment-token-file, or the "
            "PULSEGRID_AGENT_ENROLLMENT_TOKEN environment variable is required"
        )
    return token


def _resolve_signing_secret(args, parser: argparse.ArgumentParser) -> str | None:
    """Signing-secret precedence: --signing-secret > --signing-secret-file > $PULSEGRID_AGENT_SIGNING_SECRET."""
    secret = args.signing_secret
    if secret is None and args.signing_secret_file:
        try:
            with open(args.signing_secret_file, encoding="utf-8") as fh:
                secret = fh.read().strip() or None
        except OSError as exc:
            parser.error(f"cannot read --signing-secret-file: {exc.strerror or exc}")
    if secret is None:
        secret = os.environ.get("PULSEGRID_AGENT_SIGNING_SECRET") or None
    return secret


def _do_enroll(args, parser: argparse.ArgumentParser, opener) -> int:
    """--enroll mode: exchange the enrollment token, print the secret once."""
    enrollment_token = _resolve_enrollment_token(args, parser)
    _warn_if_insecure_server(args.server, args.allow_insecure_http)
    try:
        enrolled = enroll_agent(args.server, args.enroll, enrollment_token, opener=opener)
    except Exception as exc:  # noqa: BLE001 — CLI boundary: report, exit 1
        _stderr_log(f"enrollment failed: {exc}")
        return 1
    secret = enrolled.get("signing_secret") or ""
    _stderr_log(
        "enrolled agent "
        f"{enrolled.get('agent_id')} (key_id={enrolled.get('key_id')}). "
        "The signing secret below is shown exactly once — store it in a "
        "file (chmod 600) or secret manager, then run with "
        "--agent-id/--key-id/--signing-secret-file."
    )
    print(f"agent_id={enrolled.get('agent_id')}")
    print(f"key_id={enrolled.get('key_id')}")
    print(f"signing_secret={secret}")
    return 0


def main(argv=None, opener=None, connect=None, sleep=None) -> int:
    parser = argparse.ArgumentParser(
        prog="pulsegrid_agent",
        description=(
            "PulseGrid probe agent: poll for assigned monitor jobs and "
            "post check results back. Only enrol machines you trust — "
            "agents can reach internal targets and see monitor headers. "
            "Requires Python 3.9+ (standard library only)."
        ),
    )
    parser.add_argument(
        "--server",
        default="http://localhost",
        help="PulseGrid base URL (default: http://localhost)",
    )
    parser.add_argument(
        "--token",
        default=None,
        help=(
            "Legacy agent token pg_agent_... (shown once at creation; "
            "keep secret). Prefer PULSEGRID_AGENT_TOKEN or --token-file "
            "over argv, which leaks into process listings/shell history."
        ),
    )
    parser.add_argument(
        "--token-file",
        default=None,
        help="Read the legacy agent token from this file (first line, stripped)",
    )
    parser.add_argument(
        "--enroll",
        type=int,
        default=None,
        metavar="AGENT_ID",
        help=(
            "Enroll a signed agent by id: exchange a one-time enrollment "
            "token for an HMAC signing secret (printed once, then exit)"
        ),
    )
    parser.add_argument(
        "--enrollment-token",
        default=None,
        help="One-time enrollment token pg_agent_enroll_... (shown once at creation)",
    )
    parser.add_argument(
        "--enrollment-token-file",
        default=None,
        help="Read the enrollment token from this file (first line, stripped)",
    )
    parser.add_argument(
        "--agent-id",
        type=int,
        default=None,
        help="Signed agent id (with --key-id/--signing-secret; or $PULSEGRID_AGENT_ID)",
    )
    parser.add_argument(
        "--key-id",
        default=None,
        help="Signed agent key id (or $PULSEGRID_AGENT_KEY_ID)",
    )
    parser.add_argument(
        "--signing-secret",
        default=None,
        help=(
            "HMAC signing secret for a signed agent. Prefer "
            "PULSEGRID_AGENT_SIGNING_SECRET or --signing-secret-file "
            "over argv, which leaks into process listings/shell history."
        ),
    )
    parser.add_argument(
        "--signing-secret-file",
        default=None,
        help="Read the signing secret from this file (first line, stripped)",
    )
    parser.add_argument(
        "--allow-insecure-http",
        action="store_true",
        help="Silence the plaintext-HTTP warning for non-loopback --server URLs",
    )
    parser.add_argument(
        "--poll-interval",
        type=_positive_float,
        default=10,
        help="Seconds between cycles in loop mode, must be > 0 (default: 10)",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single cycle and exit (0 on success, 1 on failure)",
    )
    args = parser.parse_args(argv)
    if args.enroll is not None:
        return _do_enroll(args, parser, opener)
    signing_secret = _resolve_signing_secret(args, parser)
    if signing_secret is not None:
        agent_id = args.agent_id
        if agent_id is None and os.environ.get("PULSEGRID_AGENT_ID"):
            try:
                agent_id = int(os.environ["PULSEGRID_AGENT_ID"])
            except ValueError:
                parser.error("PULSEGRID_AGENT_ID must be an integer")
        key_id = args.key_id or os.environ.get("PULSEGRID_AGENT_KEY_ID")
        if agent_id is None or not key_id:
            parser.error(
                "signed mode requires --agent-id and --key-id "
                "(or $PULSEGRID_AGENT_ID / $PULSEGRID_AGENT_KEY_ID)"
            )
        _warn_if_insecure_server(args.server, args.allow_insecure_http)
        sleep = sleep or time.sleep
        client = AgentClient(
            args.server,
            opener=opener,
            agent_id=agent_id,
            key_id=key_id,
            signing_secret=signing_secret,
        )
    else:
        token = _resolve_token(args, parser)
        _warn_if_insecure_server(args.server, args.allow_insecure_http)
        sleep = sleep or time.sleep
        client = AgentClient(args.server, token, opener=opener)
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
            except Exception as exc:  # noqa: BLE001
                # Intentional indefinite retry (incl. 401s): if the
                # agent is re-enabled or the token fixed server-side,
                # polling recovers without a restart. --once exits 1
                # instead. Ctrl-C stops the loop.
                _stderr_log(f"cycle failed: {exc}")
            sleep(args.poll_interval)
    except KeyboardInterrupt:
        _stderr_log("stopped")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
