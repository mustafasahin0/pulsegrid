"""Async synthetic monitoring worker.

Run via `python -m app.worker`. Polls due monitors with httpx.AsyncClient,
persists CheckResults, auto-opens/resolves Incidents on failure/recovery,
fires HMAC-SHA256 signed webhooks on status transitions and publishes live
events to Redis for connected dashboards.

Monitor types: ``http`` monitors run an HTTP(S) request (https targets also
get a best-effort TLS certificate expiry probe); ``tcp`` monitors just
attempt a socket connection to their host:port target; ``dns`` monitors
resolve a record of the configured type for their hostname target.
"""
import asyncio
import contextlib
import hashlib
import hmac
import json
import logging
import re
import smtplib
import socket
import ssl
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from typing import Any
from urllib.parse import quote, urljoin, urlparse
from zoneinfo import ZoneInfo

import dns.exception
import dns.resolver
import grpc
import grpc.aio
import httpx
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import and_, exists, false, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import aliased

from app.core.billing import DUNNING_STATUSES, PLAN_CATALOG, PLAN_LABELS
from app.core.channel_secrets import decrypt_channel_secret, decrypt_stored_secrets
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.delivery import compute_backoff_seconds, is_retryable
from app.core.events import publish_org_event
from app.core.logging_config import configure_logging, set_correlation
from app.core.maintenance import RECURRING_RECURRENCES, expand_occurrences
from app.core.recurrence import record_incident_recurrence
from app.core.redact import strip_urls
from app.core.remediation import run_remediation_from_events
from app.core.reports import compute_report_digest, render_report_email, report_period
from app.core.retention import purge_all
from app.core.routing import org_rules, rules_firing
from app.core.self_alerting import (
    DetectorState,
    parse_self_alert_emails,
    render_self_alert,
)
from app.core.self_alerting import (
    evaluate as evaluate_degradation,
)
from app.core.self_alerting import (
    settings_snapshot as self_alert_settings_snapshot,
)
from app.core.self_metrics import (
    increment_worker_cycle_failures,
    observe_worker_cycle_duration,
    set_worker_due_monitors,
    set_worker_last_cycle_timestamp,
)
from app.core.ssrf import (
    SSRFBlocked,
    assess_dns_resolution,
    pin_http_url,
    validated_tcp_ip,
)
from app.core.webpush import (
    audience_for_endpoint,
    build_vapid_authorization,
    encrypt_push_payload,
    load_ec_private_key,
)
from app.models import (
    AlertChannel,
    AlertSilence,
    AuditLog,
    CheckResult,
    EscalationPolicy,
    EscalationStep,
    Heartbeat,
    Incident,
    IncidentUpdate,
    MaintenanceNotice,
    MaintenanceWindow,
    Membership,
    Monitor,
    MonitorDependency,
    NotificationDelivery,
    Organization,
    OrgBilling,
    PushSubscription,
    ReportRun,
    RoutingRule,
    ScheduledReport,
    StatusSubscriber,
    SubscriberNotification,
    SyntheticRun,
    SyntheticWorkflow,
    User,
    WebhookDelivery,
    WebhookEndpoint,
    WorkerLease,
)

logger = logging.getLogger("pulsegrid.worker")

# Events emitted on check processing: (event_name, payload)
WorkerEvent = tuple[str, dict[str, Any]]


@dataclass
class CheckEvents:
    """Events produced while processing a single check result.

    ``webhook_events`` are delivered to org webhooks; ``live_events`` are
    published to the org's realtime Redis channel (``org:{org_id}:events``)
    for connected dashboard clients.
    """

    webhook_events: list[WorkerEvent] = field(default_factory=list)
    live_events: list[WorkerEvent] = field(default_factory=list)


def ssl_days_remaining(not_after: datetime) -> int:
    """Whole days until *not_after*; negative (truncated toward zero) once
    the certificate has expired."""
    if not_after.tzinfo is None:
        not_after = not_after.replace(tzinfo=UTC)
    delta_seconds = (not_after - datetime.now(UTC)).total_seconds()
    return int(delta_seconds / 86400)


def tls_cert_expiry_days(
    host: str, port: int, timeout: float, server_hostname: str | None = None
) -> int | None:
    """Return days until the peer TLS certificate expires, or None.

    Blocking (TCP + TLS handshake; DNS only when *host* is a name) —
    run via ``asyncio.to_thread``. *host* is what to dial (a validated
    IP when the SSRF guard is active, so a rebinding answer cannot
    re-aim this probe); *server_hostname* is the SNI name presented.
    Certificate *validation* is deliberately disabled: we only need the
    notAfter date, not trust, so self-signed and expired certs still yield
    a reading instead of failing the probe.
    """
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    try:
        with socket.create_connection((host, port), timeout=timeout) as raw:
            with context.wrap_socket(
                raw, server_hostname=server_hostname or host
            ) as tls:
                cert = tls.getpeercert(binary_form=False)
    except Exception:  # noqa: BLE001 — best-effort probe; never fails a check
        return None
    if not cert or "notAfter" not in cert:
        return None
    for fmt in ("%b %d %H:%M:%S %Y %Z", "%b %d %H:%M:%S %Y"):
        try:
            not_after = datetime.strptime(cert["notAfter"], fmt)
        except ValueError:
            continue
        return ssl_days_remaining(not_after)
    return None


def _call_tls_probe(
    host: str, port: int, timeout: float, server_hostname: str
) -> int | None:
    """Call the TLS probe, tolerating legacy 3-arg test doubles."""
    try:
        return tls_cert_expiry_days(host, port, timeout, server_hostname)
    except TypeError:
        return tls_cert_expiry_days(host, port, timeout)  # type: ignore[call-arg]


def _https_target(url: str) -> tuple[str, int] | None:
    """Extract (host, port) from an https URL; None for anything else."""
    try:
        parsed = urlparse(url)
    except ValueError:
        return None
    if parsed.scheme != "https" or not parsed.hostname:
        return None
    try:
        port = parsed.port or 443
    except ValueError:  # malformed port in the URL
        return None
    return parsed.hostname, port


_REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
_MAX_REDIRECTS = 10

# Issue #120: credential-bearing request headers stripped when a redirect
# crosses hosts or downgrades https->http — a different host or a
# plaintext next hop must never receive tenant credentials. Mirrors the
# probe agent's _SENSITIVE_HEADERS (tools/pulsegrid_agent.py); keep the
# two sets in sync.
_SENSITIVE_REDIRECT_HEADERS = frozenset(
    {"authorization", "cookie", "proxy-authorization", "x-api-key"}
)

# Issue #77: hard cap on the response body a single HTTP check or workflow
# step will buffer into memory. Keyword / JSON-path / assert_contains
# evaluation only needs a bounded prefix of the body; without a cap, a
# tenant pointing a monitor or workflow step at an oversized or
# slow-trickling endpoint can OOM the shared worker process (stalling
# checks and alerting for every org) or exhaust its concurrency slots.
# The cap is inclusive: a body of exactly MAX_HTTP_BODY_BYTES is read whole.
MAX_HTTP_BODY_BYTES = 1 << 20  # 1 MiB
_BODY_READ_CHUNK_BYTES = 1 << 16  # 64 KiB — decoded chunks fed to the buffer


class BodyTooLargeError(Exception):
    """Response body exceeded the hard byte cap; the excess was discarded."""


class BodyReadTimeoutError(Exception):
    """Response body did not finish reading within the overall deadline."""


async def _read_bounded_body(
    resp: httpx.Response, *, max_bytes: int, deadline_s: float
) -> str:
    """Stream-read *resp* under a hard byte cap and an overall deadline.

    Returns the body decoded as text (same charset priority as
    ``Response.text`` for the bytes retained). Bytes past *max_bytes* are
    never buffered: raising :class:`BodyTooLargeError` once the cap is
    exceeded, and :class:`BodyReadTimeoutError` when the read does not
    complete within *deadline_s* seconds *overall* — httpx's own timeout
    is per-operation and cannot stop a slow trickle. *resp* is always
    closed, releasing the connection back to the pool.
    """
    buf = bytearray()
    over_cap = False
    timed_out = False

    async def _accumulate() -> None:
        nonlocal over_cap
        async for chunk in resp.aiter_bytes(chunk_size=_BODY_READ_CHUNK_BYTES):
            if len(buf) + len(chunk) > max_bytes:
                over_cap = True
                return
            buf.extend(chunk)

    try:
        await asyncio.wait_for(_accumulate(), deadline_s)
    except TimeoutError:
        timed_out = True
    finally:
        try:
            await resp.aclose()
        except Exception:  # noqa: BLE001 — closing is best-effort cleanup
            pass
    if timed_out:
        raise BodyReadTimeoutError(
            f"response body read exceeded the {deadline_s:g}s deadline"
        )
    if over_cap:
        raise BodyTooLargeError(f"response body exceeded the {max_bytes}-byte cap")
    data = bytes(buf)
    if not data:
        return ""
    try:
        encoding = resp.encoding or "utf-8"
    except Exception:  # noqa: BLE001 — any charset weirdness falls back to utf-8
        encoding = "utf-8"
    try:
        return data.decode(encoding, errors="replace")
    except LookupError:
        return data.decode("utf-8", errors="replace")


def _redirect_leaks_credentials(current_url: str, next_url: str) -> bool:
    """True when ``current_url`` -> ``next_url`` must not carry credentials.

    Issue #256. Mirrors the conditional in the pinned loop below: a hop
    that crosses hosts, or downgrades https -> http, must never receive
    tenant credentials — even when it stays on the same host. A
    same-host, same-scheme hop keeps them, because the operator opt-in
    exists precisely so self-hosted monitors can send their own
    ``X-API-Key`` to their own target.
    """
    current = urlparse(current_url)
    target = urlparse(next_url)
    cross_host = (current.hostname or "").lower() != (target.hostname or "").lower()
    downgrade = current.scheme.lower() == "https" and target.scheme.lower() == "http"
    return cross_host or downgrade


# Issue #256: per-chain state key for the opt-in redirect strip. httpx
# copies ``request.extensions`` onto every redirect request it builds, so
# a marker placed on the first request scopes the strip to this call's
# chain and to nothing else — the worker shares one long-lived
# AsyncClient across concurrent checks, so the hook must never act on a
# foreign request.
_OPTIN_REDIRECT_STRIP = "pulsegrid_optin_redirect_strip"


async def _strip_optin_redirect_credentials(request: httpx.Request) -> None:
    """Drop tenant credentials from a redirect hop that must not see them.

    Issue #256. Registered as an httpx *request* event hook, which fires
    once per hop before that hop is sent (verified against httpx 0.29: a
    single redirect invokes it twice). With the operator opt-in on,
    :func:`_ssrf_guarded_request` lets httpx follow redirects natively,
    and httpx only manages the headers *it* owns: it pops
    ``Authorization`` on a cross-origin hop and ``Cookie`` in favour of
    its cookie store, but tenant-supplied ``X-API-Key`` and
    ``Proxy-Authorization`` survive every hop, and ``Authorization``
    survives a same-origin one.

    The strip is conditional, exactly like the pinned loop's: the
    credential reaches the intended first hop and any same-host,
    same-scheme hop, and is dropped only when the next hop crosses hosts
    or downgrades to plaintext. Stripping before the first send instead
    would remove the credential from the *intended* target too,
    silently breaking the self-hosted monitors the opt-in exists to serve.

    Stateless by design — all per-chain state lives in the request's
    ``extensions`` — so registering it once per client is safe under
    concurrency and it no-ops for every request that is not part of an
    opt-in guarded chain. It only ever deletes headers from the outgoing
    request; the caller's dict and any stored value are never touched, so
    a mask can never be written back over a real credential.
    """
    state = request.extensions.get(_OPTIN_REDIRECT_STRIP)
    if not isinstance(state, dict):
        return  # not a request from the opt-in guarded path
    previous = state.get("last_url")
    state["last_url"] = str(request.url)
    if previous is None or not _redirect_leaks_credentials(
        previous, str(request.url)
    ):
        return  # first hop, or same host and scheme: the target is intended
    for name in [
        key for key in request.headers if key.lower() in _SENSITIVE_REDIRECT_HEADERS
    ]:
        del request.headers[name]


async def _ssrf_guarded_request(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    timeout: float,
    headers: dict[str, str] | None = None,
    content: str | None = None,
) -> httpx.Response:
    """HTTP request with connect-time SSRF pinning (issue #62).

    When the operator opt-in is off, every hop (including redirects) is
    resolved, validated as public, and pinned to the validated IP with
    the original Host/SNI preserved; a redirect to a non-public target
    raises :class:`SSRFBlocked` instead of being followed. With the
    opt-in on, targets are neither pinned nor validated, but redirect
    hops still carry the same conditional credential strip (issue #256).

    Issue #77: the response is returned *streaming* — the body is not
    buffered here. Callers must consume it through :func:`_read_bounded_body`
    (hard byte cap + overall deadline), which also closes the response;
    redirect-hop bodies in the pinned loop are closed without being read.
    """
    if settings.ssrf_allow_private_targets:
        # Issue #256: register the per-hop credential strip once per
        # client. It is deliberately never unregistered — the worker
        # shares a single long-lived AsyncClient across concurrent
        # checks, so removing it when one call finishes would drop it for
        # the calls still in flight, failing open. The hook is stateless
        # and scoped by a per-request marker, so it is a no-op for every
        # other request on the client.
        hooks = client.event_hooks["request"]
        if _strip_optin_redirect_credentials not in hooks:
            hooks.append(_strip_optin_redirect_credentials)
        request = client.build_request(
            method,
            url,
            timeout=timeout,
            headers=headers,
            content=content,
            extensions={_OPTIN_REDIRECT_STRIP: {"last_url": None}},
        )
        return await client.send(request, stream=True, follow_redirects=True)
    current_url = url
    current_method = method
    current_content = content
    current_headers = dict(headers or {})
    resp: httpx.Response | None = None
    for hop in range(_MAX_REDIRECTS + 1):
        pinned_url, host_header, sni = await pin_http_url(current_url)
        req_headers = dict(current_headers)
        if host_header is not None:
            req_headers["Host"] = host_header
        request = client.build_request(
            current_method,
            pinned_url,
            timeout=timeout,
            headers=req_headers or None,
            content=current_content,
            extensions={"sni_hostname": sni} if sni else None,
        )
        resp = await client.send(request, stream=True, follow_redirects=False)
        location = resp.headers.get("location")
        if (
            resp.status_code not in _REDIRECT_STATUSES
            or not location
            or hop == _MAX_REDIRECTS
        ):
            return resp
        # Issue #77: redirect bodies are never needed — close the hop
        # instead of buffering it, then pin and follow the next URL.
        hop_status = resp.status_code
        await resp.aclose()
        resp = None
        upper = current_method.upper()
        if (hop_status == 303 and upper != "HEAD") or (
            hop_status in (301, 302) and upper == "POST"
        ):
            current_method = "GET"
            current_content = None
            current_headers = {
                key: value
                for key, value in current_headers.items()
                if key.lower() not in ("content-length", "content-type")
            }
        next_url = urljoin(current_url, location)
        # Issue #120: never leak tenant credentials to a different host
        # or over plaintext — the full sensitive-header set is stripped
        # when a redirect crosses hosts or downgrades https->http, even
        # to the same host.
        current_parsed = urlparse(current_url)
        next_parsed = urlparse(next_url)
        cross_host = (current_parsed.hostname or "").lower() != (
            next_parsed.hostname or ""
        ).lower()
        downgrade = (
            current_parsed.scheme.lower() == "https"
            and next_parsed.scheme.lower() == "http"
        )
        if cross_host or downgrade:
            current_headers = {
                key: value
                for key, value in current_headers.items()
                if key.lower() not in _SENSITIVE_REDIRECT_HEADERS
            }
        current_url = next_url
    assert resp is not None  # loop always returns or raises
    return resp


async def _tcp_check(monitor: Monitor) -> CheckResult:
    """TCP connect check against a host:port target; never raises."""
    started = time.perf_counter()
    timeout = max(monitor.timeout_ms, 100) / 1000.0
    host, _, port_str = monitor.url.rpartition(":")
    try:
        port = int(port_str)
        if not host or not 0 < port <= 65535:
            raise ValueError("port out of range")
    except ValueError:
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=None,
            status_code=None,
            error_message=(
                f"Invalid TCP target '{monitor.url}' (expected host:port)"
            ),
            checked_at=datetime.now(UTC),
        )
    try:
        # Connect-time SSRF guard (issue #62): dial the validated IP,
        # never the tenant-supplied name.
        host = await validated_tcp_ip(host, port)
    except SSRFBlocked as exc:
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=None,
            status_code=None,
            error_message=f"SSRFBlocked: {exc}",
            checked_at=datetime.now(UTC),
        )
    except Exception as exc:  # noqa: BLE001 — worker must survive any target error
        latency_ms = int((time.perf_counter() - started) * 1000)
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=latency_ms,
            status_code=None,
            error_message=f"{type(exc).__name__}: {exc}",
            checked_at=datetime.now(UTC),
        )
    try:
        _, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port), timeout=timeout
        )
        latency_ms = int((time.perf_counter() - started) * 1000)
        writer.close()
        return CheckResult(
            monitor_id=monitor.id,
            status="up",
            latency_ms=latency_ms,
            status_code=None,
            error_message=None,
            checked_at=datetime.now(UTC),
        )
    except Exception as exc:  # noqa: BLE001 — worker must survive any target error
        latency_ms = int((time.perf_counter() - started) * 1000)
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=latency_ms,
            status_code=None,
            error_message=f"{type(exc).__name__}: {exc}",
            checked_at=datetime.now(UTC),
        )


def _dns_hostname(url: str) -> str | None:
    """Extract the hostname to resolve from a DNS monitor target.

    ``monitor.url`` is a bare hostname by contract (the API validates
    it); defensively, an optional scheme and one trailing root dot are
    stripped here too so a hand-edited row still resolves. Anything
    with whitespace, a path, a port or other URL dressing yields None.
    """
    raw = (url or "").strip()
    if not raw or any(ch.isspace() for ch in raw):
        return None
    if "://" in raw:
        parsed = urlparse(raw)
        if not parsed.hostname:
            return None
        if parsed.path not in ("", "/") or parsed.query or parsed.fragment:
            return None
        if parsed.username or parsed.password:
            return None
        try:
            if parsed.port is not None:
                return None
        except ValueError:  # malformed port in the URL
            return None
        host = parsed.hostname
    else:
        host = raw
        if any(ch in host for ch in "/?#@:[]\\"):
            return None
    host = host[:-1] if host.endswith(".") else host
    return host or None


def _resolve_dns(hostname: str, record_type: str, timeout: float) -> list[str]:
    """Resolve *hostname*/*record_type* and return each answer as a string.

    Blocking (dnspython) — always run via ``asyncio.to_thread`` from
    ``_dns_check``. Factored out as the monkeypatch seam for tests.
    dnspython exceptions (NXDOMAIN, Timeout, NoAnswer, …) propagate to
    the caller, which turns them into a ``down`` result.
    """
    answers = dns.resolver.resolve(hostname, record_type, lifetime=timeout)
    return [str(answer) for answer in answers]


async def _dns_check(monitor: Monitor) -> CheckResult:
    """DNS record check against the monitor's hostname target; never raises.

    Up when the resolver returns a non-empty answer for the configured
    record type and — when ``dns_expected_value`` is set — any answer
    contains it (case-insensitive substring). Elapsed time feeds the
    result latency exactly like tcp/http, including the degraded
    threshold. NXDOMAIN / timeout / empty answer / mismatch are down
    with a clear ``error_message``.

    Issue #96 (SSRF): the name and the answers are re-assessed with
    :func:`app.core.ssrf.assess_dns_resolution` before any of that is
    reported, so an internal target or a rebinding answer is blocked
    (``down`` + ``SSRFBlocked:``) instead of resolved and echoed.
    """
    started = time.perf_counter()
    timeout = max(monitor.timeout_ms, 100) / 1000.0
    record_type = (monitor.dns_record_type or "A").upper()
    hostname = _dns_hostname(monitor.url)
    if hostname is None:
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=None,
            status_code=None,
            error_message=(
                f"Invalid DNS target '{monitor.url}' "
                "(expected a hostname, e.g. example.com)"
            ),
            checked_at=datetime.now(UTC),
        )
    try:
        answers = await asyncio.to_thread(
            _resolve_dns, hostname, record_type, timeout
        )
    except dns.exception.Timeout as exc:
        latency_ms = int((time.perf_counter() - started) * 1000)
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=latency_ms,
            status_code=None,
            error_message=(
                f"DNS lookup timed out for {hostname} ({record_type}): {exc}"
            ),
            checked_at=datetime.now(UTC),
        )
    except dns.resolver.NXDOMAIN as exc:
        latency_ms = int((time.perf_counter() - started) * 1000)
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=latency_ms,
            status_code=None,
            error_message=f"DNS NXDOMAIN for {hostname} ({record_type}): {exc}",
            checked_at=datetime.now(UTC),
        )
    except dns.resolver.NoAnswer as exc:
        latency_ms = int((time.perf_counter() - started) * 1000)
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=latency_ms,
            status_code=None,
            error_message=f"No {record_type} answer for {hostname}: {exc}",
            checked_at=datetime.now(UTC),
        )
    except dns.exception.DNSException as exc:
        latency_ms = int((time.perf_counter() - started) * 1000)
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=latency_ms,
            status_code=None,
            error_message=f"{type(exc).__name__}: {exc}",
            checked_at=datetime.now(UTC),
        )
    except Exception as exc:  # noqa: BLE001 — worker must survive any resolver error
        latency_ms = int((time.perf_counter() - started) * 1000)
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=latency_ms,
            status_code=None,
            error_message=f"{type(exc).__name__}: {exc}",
            checked_at=datetime.now(UTC),
        )
    latency_ms = int((time.perf_counter() - started) * 1000)
    # Issue #96 (SSRF): validate what the probe *actually resolved*
    # before reporting or echoing anything. The save-time guard cannot
    # see a row written before it existed (or one whose operator opt-in
    # has since been turned off), and a public name can flip to a
    # loopback/private/metadata answer between save and check. Fail
    # closed, and never quote an answer in the blocked message — that
    # message is member-readable through the monitor history, so echoing
    # it is exactly the internal-DNS oracle this closes.
    try:
        assess_dns_resolution(hostname, record_type, answers)
    except SSRFBlocked as exc:
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=latency_ms,
            status_code=None,
            error_message=f"SSRFBlocked: {exc}",
            checked_at=datetime.now(UTC),
        )
    if not answers:
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=latency_ms,
            status_code=None,
            error_message=f"Empty DNS answer for {hostname} ({record_type})",
            checked_at=datetime.now(UTC),
        )
    expected = (monitor.dns_expected_value or "").strip()
    if expected and not any(expected.lower() in answer.lower() for answer in answers):
        shown = ", ".join(answers[:5])
        if len(shown) > 250:
            shown = shown[:247] + "…"
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=latency_ms,
            status_code=None,
            error_message=(
                f"DNS {record_type} answer for {hostname} did not contain "
                f"expected value '{expected}' (answers: {shown})"
            ),
            checked_at=datetime.now(UTC),
        )
    status = (
        "degraded"
        if (
            monitor.degraded_threshold_ms is not None
            and latency_ms > monitor.degraded_threshold_ms
        )
        else "up"
    )
    return CheckResult(
        monitor_id=monitor.id,
        status=status,
        latency_ms=latency_ms,
        status_code=None,
        error_message=None,
        checked_at=datetime.now(UTC),
    )


# --- V17: gRPC / UDP synthetic monitors (Phase 1) -----------------------------


def _parse_host_port(target: str) -> tuple[str, int] | None:
    """Split a ``host:port`` target (bracketed IPv6 accepted).

    Returns ``(host_without_brackets, port)``, or None when the shape
    or port range is invalid — mirroring the API's ``_valid_host_port``
    so a stored row and a validated payload agree.
    """
    raw = (target or "").strip()
    host, sep, port_str = raw.rpartition(":")
    if not sep or not host:
        return None
    if host.startswith("[") and host.endswith("]"):
        host = host[1:-1]
    if not host or any(ch.isspace() for ch in host):
        return None
    try:
        port = int(port_str)
    except ValueError:
        return None
    if not 0 < port <= 65535:
        return None
    return host, port


async def _grpc_check(monitor: Monitor) -> CheckResult:
    """Unary-unary gRPC liveness check against a ``host:port`` target.

    Phase 1 scope: one generic unary-unary call with an empty request
    payload against ``/<grpc_method>``; no generated stubs, streaming,
    metadata, or response-body assertions. ``OK`` is up (``degraded``
    past ``degraded_threshold_ms``); any other status is down with the
    numeric status code. Connect-time SSRF pinning dials the validated
    IP while the channel authority keeps the tenant's hostname (so TLS
    SNI / ``:authority`` still present it). Never raises; the channel
    is always closed.
    """
    started = time.perf_counter()
    timeout = max(monitor.timeout_ms, 100) / 1000.0
    parsed = _parse_host_port(monitor.url)
    if parsed is None:
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=None,
            status_code=None,
            error_message=(
                f"Invalid gRPC target '{monitor.url}' (expected host:port)"
            ),
            checked_at=datetime.now(UTC),
        )
    host, port = parsed
    method = (monitor.grpc_method or "").strip()
    if not method or "/" not in method:
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=None,
            status_code=None,
            error_message="gRPC monitor has no valid grpc_method "
            '("Service/Method") configured',
            checked_at=datetime.now(UTC),
        )
    try:
        # Connect-time SSRF guard (issue #62, same contract as _tcp_check):
        # dial the validated IP, never the tenant-supplied name.
        pinned = await validated_tcp_ip(host, port)
    except SSRFBlocked as exc:
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=None,
            status_code=None,
            error_message=f"SSRFBlocked: {exc}",
            checked_at=datetime.now(UTC),
        )
    except Exception as exc:  # noqa: BLE001 — worker must survive any target error
        latency_ms = int((time.perf_counter() - started) * 1000)
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=latency_ms,
            status_code=None,
            error_message=f"{type(exc).__name__}: {exc}",
            checked_at=datetime.now(UTC),
        )
    channel = None
    try:
        # gRPC channel targets need bracketed IPv6 literals
        # ("[::1]:50051"); ``validated_tcp_ip`` returns the bare address,
        # so an unbracketed f"{pinned}:{port}" is rejected as a
        # misformatted hostname. The authority gets the same treatment
        # (SNI / ``:authority`` for IPv6).
        target = f"[{pinned}]:{port}" if ":" in pinned else f"{pinned}:{port}"
        authority = f"[{host}]" if ":" in host else host
        options = [("grpc.default_authority", authority)]
        if monitor.grpc_use_tls:
            channel = grpc.aio.secure_channel(
                target,
                grpc.ssl_channel_credentials(),
                options=options,
            )
        else:
            channel = grpc.aio.insecure_channel(target, options=options)
        call = channel.unary_unary(
            f"/{method}",
            request_serializer=lambda _: b"",
            response_deserializer=lambda b: b,
        )
        await call(b"", timeout=timeout)
    except grpc.aio.AioRpcError as exc:
        latency_ms = int((time.perf_counter() - started) * 1000)
        code = exc.code()
        # StatusCode.value is a (number, name) tuple in grpcio >= 1.66.
        status_code = int(code.value[0]) if code is not None else None
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=latency_ms,
            status_code=status_code,
            error_message=(
                f"gRPC {method} returned "
                f"{code.name if code is not None else 'UNKNOWN'}: "
                f"{exc.details()}"
            ),
            checked_at=datetime.now(UTC),
        )
    except TimeoutError:
        latency_ms = int((time.perf_counter() - started) * 1000)
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=latency_ms,
            status_code=None,
            error_message=f"gRPC call to {method} timed out after {timeout}s",
            checked_at=datetime.now(UTC),
        )
    except Exception as exc:  # noqa: BLE001 — worker must survive any target error
        latency_ms = int((time.perf_counter() - started) * 1000)
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=latency_ms,
            status_code=None,
            error_message=f"{type(exc).__name__}: {exc}",
            checked_at=datetime.now(UTC),
        )
    finally:
        if channel is not None:
            try:
                await channel.close(grace=None)
            except Exception:  # noqa: BLE001 — cleanup must not mask the result
                pass
    latency_ms = int((time.perf_counter() - started) * 1000)
    status = (
        "degraded"
        if (
            monitor.degraded_threshold_ms is not None
            and latency_ms > monitor.degraded_threshold_ms
        )
        else "up"
    )
    return CheckResult(
        monitor_id=monitor.id,
        status=status,
        latency_ms=latency_ms,
        status_code=0,  # grpc.StatusCode.OK
        error_message=None,
        checked_at=datetime.now(UTC),
    )


class _UdpExchangeProtocol(asyncio.DatagramProtocol):
    """Capture the first datagram received by ``_udp_exchange``."""

    def __init__(self) -> None:
        self.transport: asyncio.Transport | None = None
        self.response: bytes | None = None
        self._future: asyncio.Future[bytes | None] | None = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self.transport = transport  # type: ignore[assignment]

    def datagram_received(self, data: bytes, addr: Any) -> None:
        if self._future is not None and not self._future.done():
            self._future.set_result(data)

    def connection_lost(self, exc: BaseException | None) -> None:
        if self._future is not None and not self._future.done():
            self._future.set_result(self.response)


async def _udp_exchange(
    host: str, port: int, payload: bytes, timeout: float
) -> bytes | None:
    """Send one datagram to ``host:port``; return the first reply, or None.

    The exchange seam for tests (mirrors ``_resolve_dns``): returns
    ``None`` when no datagram arrives within *timeout*, and lets
    socket errors (``OSError`` and friends) propagate to the caller.
    """
    loop = asyncio.get_running_loop()
    protocol = _UdpExchangeProtocol()
    future: asyncio.Future[bytes | None] = loop.create_future()
    protocol._future = future
    transport, _proto = await loop.create_datagram_endpoint(
        lambda: protocol, remote_addr=(host, port)
    )
    protocol.transport = transport
    try:
        transport.sendto(payload)
        return await asyncio.wait_for(future, timeout=timeout)
    except TimeoutError:
        return None
    finally:
        transport.close()


async def _udp_check(monitor: Monitor) -> CheckResult:
    """One-datagram UDP check against a ``host:port`` target; never raises.

    UDP is connectionless: there is no "refused" signal, so a silent
    peer is indistinguishable from a filtered one — a missing reply
    within the timeout *is* the failure mode. Up when a reply arrives
    and (when ``udp_expected_response`` is set) the decoded reply
    contains it (``assertion_error`` on mismatch, naming the expected
    value only — never the reply or the payload, which may carry
    credentials). ``degraded`` past ``degraded_threshold_ms`` on up.
    """
    started = time.perf_counter()
    timeout = max(monitor.timeout_ms, 100) / 1000.0
    parsed = _parse_host_port(monitor.url)
    if parsed is None:
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=None,
            status_code=None,
            error_message=(
                f"Invalid UDP target '{monitor.url}' (expected host:port)"
            ),
            checked_at=datetime.now(UTC),
        )
    host, port = parsed
    try:
        # Connect-time SSRF guard (same contract as _tcp_check): dial
        # the validated IP, never the tenant-supplied name.
        pinned = await validated_tcp_ip(host, port)
    except SSRFBlocked as exc:
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=None,
            status_code=None,
            error_message=f"SSRFBlocked: {exc}",
            checked_at=datetime.now(UTC),
        )
    except Exception as exc:  # noqa: BLE001 — worker must survive any target error
        latency_ms = int((time.perf_counter() - started) * 1000)
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=latency_ms,
            status_code=None,
            error_message=f"{type(exc).__name__}: {exc}",
            checked_at=datetime.now(UTC),
        )
    payload = (monitor.udp_payload or "").encode("utf-8")
    try:
        response = await _udp_exchange(pinned, port, payload, timeout)
    except Exception as exc:  # noqa: BLE001 — worker must survive any target error
        latency_ms = int((time.perf_counter() - started) * 1000)
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=latency_ms,
            status_code=None,
            error_message=f"{type(exc).__name__}: {exc}",
            checked_at=datetime.now(UTC),
        )
    latency_ms = int((time.perf_counter() - started) * 1000)
    if response is None:
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=latency_ms,
            status_code=None,
            error_message=f"UDP check timed out after {timeout}s "
            "(no reply datagram)",
            checked_at=datetime.now(UTC),
        )
    expected = (monitor.udp_expected_response or "").strip()
    if expected and expected not in response.decode("utf-8", errors="replace"):
        mismatch = (
            f"UDP response did not contain expected value '{expected}'"
        )
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=latency_ms,
            status_code=None,
            error_message=mismatch,
            assertion_error=mismatch,
            checked_at=datetime.now(UTC),
        )
    status = (
        "degraded"
        if (
            monitor.degraded_threshold_ms is not None
            and latency_ms > monitor.degraded_threshold_ms
        )
        else "up"
    )
    return CheckResult(
        monitor_id=monitor.id,
        status=status,
        latency_ms=latency_ms,
        status_code=None,
        error_message=None,
        checked_at=datetime.now(UTC),
    )


# --- V3.1: custom request headers, JSON assertions, degraded thresholds -------

# Header names whose values must never reach the logs.
_SENSITIVE_HEADERS = frozenset({"authorization", "x-api-key", "cookie", "proxy-authorization"})


def _parse_custom_headers(raw: str | None) -> dict[str, str]:
    """Parse ``request_headers_json`` into a header dict; {} when unusable.

    The schema validates this at write time; the worker stays defensive so a
    hand-edited DB row can never crash a check.
    """
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except ValueError:
        return {}
    if not isinstance(parsed, dict):
        return {}
    return {str(k): str(v) for k, v in parsed.items()}


def _redact_headers(headers: dict[str, str]) -> dict[str, str]:
    """Mask sensitive header values (Authorization, X-API-Key, …) for logs."""
    return {
        name: ("***" if name.lower() in _SENSITIVE_HEADERS else value)
        for name, value in headers.items()
    }


def evaluate_json_assertion(body: str, assertion: str) -> str | None:
    """Evaluate a dot-notation assertion (``a.b.c=expected``) against a JSON body.

    Returns None when the assertion passes, otherwise a human-readable error
    suitable for ``CheckResult.assertion_error``. Supports dict keys and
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
    current: Any = data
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


async def _browser_check(client: httpx.AsyncClient, monitor: Monitor) -> CheckResult:
    """V18: delegate a multi-step browser run to the internal browser
    service; never raises.

    The service persists its own ``BrowserRun`` row; this only maps its
    outcome onto a ``CheckResult`` for the unchanged incident pipeline.
    Any transport failure or 4xx/5xx from the service (including the
    busy 503) degrades to ``down`` with a generic message — internal
    details must not leak into monitor-visible errors.
    """
    started = time.perf_counter()
    timeout = monitor.timeout_ms / 1000.0 + 10
    try:
        response = await client.post(
            f"{settings.browser_service_url.rstrip('/')}/v1/runs",
            json={
                "monitor_id": monitor.id,
                "org_id": monitor.org_id,
                "url": monitor.url,
                "steps": monitor.browser_steps or [],
                "timeout_ms": monitor.timeout_ms,
                "degraded_threshold_ms": monitor.degraded_threshold_ms,
            },
            headers={"X-Browser-Internal-Token": settings.browser_internal_token},
            timeout=timeout,
        )
        if response.status_code != 200:
            raise RuntimeError(f"browser service returned {response.status_code}")
        payload = response.json()
        status_ = payload.get("status")
        if status_ not in ("up", "down", "degraded"):
            raise RuntimeError("browser service returned an invalid status")
        latency_ms = payload.get("latency_ms")
        if not isinstance(latency_ms, int) or latency_ms < 0:
            latency_ms = int((time.perf_counter() - started) * 1000)
        status_code = payload.get("status_code")
        if not isinstance(status_code, int):
            status_code = None
        return CheckResult(
            monitor_id=monitor.id,
            status=status_,
            latency_ms=latency_ms,
            status_code=status_code,
            error_message=payload.get("error_message"),
            assertion_error=payload.get("assertion_error"),
            checked_at=datetime.now(UTC),
        )
    except Exception:  # noqa: BLE001 — worker must survive service outages
        latency_ms = int((time.perf_counter() - started) * 1000)
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=latency_ms,
            status_code=None,
            error_message="Browser check unavailable",
            checked_at=datetime.now(UTC),
        )


async def _http_check(client: httpx.AsyncClient, monitor: Monitor) -> CheckResult:
    """HTTP(S) check: perform the request, then probe TLS expiry for https.

    V3.1: sends custom headers/body when configured, evaluates the JSON-path
    assertion (failure ⇒ down with ``assertion_error``), and marks the check
    ``degraded`` when status + assertions pass but latency exceeds
    ``degraded_threshold_ms``.
    """
    started = time.perf_counter()
    timeout = max(monitor.timeout_ms, 100) / 1000.0
    headers = _parse_custom_headers(monitor.request_headers_json)
    if headers:
        # Never log secret header values (Authorization, X-API-Key, …).
        logger.debug(
            "monitor %s: request headers %s", monitor.id, _redact_headers(headers)
        )
    ssrf_blocked = False
    resp: httpx.Response | None = None
    try:
        resp = await _ssrf_guarded_request(
            client,
            monitor.method,
            monitor.url,
            timeout=timeout,
            headers=headers or None,
            content=monitor.request_body,
        )
        # Issue #77: bounded read — hard byte cap + overall deadline. The
        # helper closes the response; the finally below is a safety net.
        body_text = await _read_bounded_body(
            resp, max_bytes=MAX_HTTP_BODY_BYTES, deadline_s=timeout
        )
        latency_ms = int((time.perf_counter() - started) * 1000)
        status_ok = resp.status_code == monitor.expected_status
        error: str | None = None
        assertion_error: str | None = None
        if not status_ok:
            error = f"Expected status {monitor.expected_status}, got {resp.status_code}"
        elif monitor.keyword and monitor.keyword not in body_text:
            status_ok = False
            error = f"Keyword '{monitor.keyword}' not found in response body"
        elif monitor.json_path_assertion:
            assertion_error = evaluate_json_assertion(
                body_text, monitor.json_path_assertion
            )
            if assertion_error:
                status_ok = False
                error = assertion_error
        if status_ok and (
            monitor.degraded_threshold_ms is not None
            and latency_ms > monitor.degraded_threshold_ms
        ):
            status = "degraded"
        else:
            status = "up" if status_ok else "down"
        result = CheckResult(
            monitor_id=monitor.id,
            status=status,
            latency_ms=latency_ms,
            status_code=resp.status_code,
            error_message=error,
            assertion_error=assertion_error,
            checked_at=datetime.now(UTC),
        )
    except SSRFBlocked as exc:
        # Issue #62: blocked targets never reach the network — and must
        # not be re-contacted by the TLS probe below either.
        ssrf_blocked = True
        latency_ms = int((time.perf_counter() - started) * 1000)
        result = CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=latency_ms,
            status_code=None,
            error_message=f"SSRFBlocked: {exc}",
            checked_at=datetime.now(UTC),
        )
    except (BodyTooLargeError, BodyReadTimeoutError) as exc:
        # Issue #77: the bounded read tripped. The helper already closed the
        # response; keep the real HTTP status (the headers arrived before the
        # body) with a clear error, so the failure is diagnosable.
        latency_ms = int((time.perf_counter() - started) * 1000)
        result = CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=latency_ms,
            status_code=resp.status_code if resp is not None else None,
            error_message=f"{type(exc).__name__}: {exc}",
            checked_at=datetime.now(UTC),
        )
    except Exception as exc:  # noqa: BLE001 — worker must survive any target error
        latency_ms = int((time.perf_counter() - started) * 1000)
        result = CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=latency_ms,
            status_code=None,
            error_message=f"{type(exc).__name__}: {exc}",
            checked_at=datetime.now(UTC),
        )
    finally:
        # Issue #77: close-safety net. The bounded reader closes what it
        # read, but a response that escaped reading (e.g. an exception
        # between send and read) must not hold its connection open.
        if resp is not None and not resp.is_closed:
            try:
                await resp.aclose()
            except Exception:  # noqa: BLE001 — closing is best-effort cleanup
                pass

    # TLS certificate expiry probe (https only): best-effort and independent
    # of the request outcome; offloaded to a thread so the handshake never
    # blocks the event loop. With the SSRF guard active the probe dials a
    # freshly validated IP (hostname only as SNI) — a DNS answer that flips
    # private between the check and the probe skips the probe entirely,
    # so the pinned invariant covers this second connection too.
    target = _https_target(monitor.url)
    if target is not None and not ssrf_blocked:
        host, port = target
        probe_host = host
        skip_probe = False
        if not settings.ssrf_allow_private_targets:
            try:
                probe_host = await validated_tcp_ip(host, port)
            except Exception:  # noqa: BLE001 — probe is best-effort
                skip_probe = True
        if not skip_probe:
            result.ssl_expiry_days = await asyncio.to_thread(
                _call_tls_probe, probe_host, port, timeout, host
            )
    return result


async def execute_check(client: httpx.AsyncClient, monitor: Monitor) -> CheckResult:
    """Perform one check against a monitor; never raises.

    Dispatches on ``monitor.monitor_type``: ``tcp`` monitors get a raw
    socket connect probe, ``dns`` monitors a record lookup, ``grpc``
    monitors a unary-unary liveness call and ``udp`` monitors a
    one-datagram exchange (V17, Phase 1); everything else runs the
    HTTP(S) check (which also records TLS certificate expiry for
    https targets).
    """
    monitor_type = monitor.monitor_type or "http"
    if monitor_type == "tcp":
        return await _tcp_check(monitor)
    if monitor_type == "dns":
        return await _dns_check(monitor)
    if monitor_type == "grpc":
        return await _grpc_check(monitor)
    if monitor_type == "udp":
        return await _udp_check(monitor)
    if monitor_type == "browser":
        return await _browser_check(client, monitor)
    return await _http_check(client, monitor)


async def run_monitor_checks(
    client: httpx.AsyncClient, monitor: Monitor
) -> list[CheckResult]:
    """Run one check per configured region (V4.3); never raises.

    Every result in a cycle shares the same ``checked_at`` stamp so the
    consecutive-failure counter can group rows back into cycles. Regions
    are probed concurrently; ``execute_check`` already swallows probe
    errors into ``down`` results.
    """
    regions = monitor.regions
    cycle_time = datetime.now(UTC)
    raw = await asyncio.gather(*(execute_check(client, monitor) for _ in regions))
    results: list[CheckResult] = []
    for region, result in zip(regions, raw, strict=True):
        result.region = region
        result.checked_at = cycle_time
        results.append(result)
    return results


# Worst-status ordering used to collapse per-region results (V4.3).
_STATUS_RANK = {"up": 0, "degraded": 1, "down": 2}


def _aggregate_results(results: list[CheckResult]) -> CheckResult:
    """Collapse one cycle's per-region results into a single representative.

    Worst status wins (ties resolve to the first region); latency is the
    max across regions; ``ssl_expiry_days`` the min; status/error details
    come from the worst-status region. For single-region monitors this is
    equivalent to the historical single-result behaviour.

    Issue #192: the aggregate also carries the worst region's own row id
    when the results are persisted (NULL while they are still transient,
    e.g. in the worker's apply path). The check-now response returns this
    aggregate, so its ``id`` must resolve — via /history — to a row whose
    region/status/error match the body; borrowing the first region's id
    contradicted the aggregate whenever the first region was not the worst.
    """
    worst = max(results, key=lambda r: _STATUS_RANK.get(r.status, 0))
    latencies = [r.latency_ms for r in results if r.latency_ms is not None]
    ssl_days = [r.ssl_expiry_days for r in results if r.ssl_expiry_days is not None]
    return CheckResult(
        id=worst.id,  # Issue #192: the WORST region's persisted row id
        monitor_id=worst.monitor_id,
        status=worst.status,
        region=worst.region,
        latency_ms=max(latencies) if latencies else None,
        status_code=worst.status_code,
        error_message=worst.error_message,
        assertion_error=worst.assertion_error,
        ssl_expiry_days=min(ssl_days) if ssl_days else None,
        checked_at=max(r.checked_at for r in results),
    )


async def _consecutive_down_cycles(db, monitor: Monitor) -> int:
    """Number of trailing check cycles in which the monitor was down (V4.3).

    All per-region results of one cycle share a ``checked_at`` stamp, so
    consecutive down cycles can be derived by grouping recent rows on
    distinct stamps — no extra counter column needed. The current cycle's
    rows are included because SQLAlchemy autoflushes pending adds before
    the query runs.
    """
    rows = (
        await db.execute(
            select(CheckResult.checked_at, CheckResult.status)
            .where(CheckResult.monitor_id == monitor.id)
            .order_by(CheckResult.checked_at.desc(), CheckResult.id.desc())
            .limit(1000)
        )
    ).all()
    count = 0
    stamp = None
    cycle_down = False
    for row in rows:
        if stamp is None:
            stamp = row.checked_at
        elif row.checked_at != stamp:
            if not cycle_down:
                break
            count += 1
            stamp = row.checked_at
            cycle_down = False
        if row.status == "down":
            cycle_down = True
    if cycle_down:
        count += 1
    return count


#: Issue #142: the marker the worker stamps on the incidents it opens from
#: the TLS expiry path, and the only thing its lifecycle queries key on.
#: ``Incident.kind`` — never the title — is that incident's identity, because
#: the title embeds the MUTABLE ``monitor.name``: keying on it stranded an
#: open warning across a rename (the next check's dedupe looked for the new
#: name's title, found nothing, and stacked a second warning while the old
#: row matched no later query at all) and let the stale row satisfy the
#: down-incident bookkeeping's "an incident is already open" test, so a
#: subsequent genuine down cycle opened no down incident.
SSL_INCIDENT_KIND = "ssl_warning"

#: Display-title shape of that incident. Migration 0058 uses it to recognise
#: rows created before ``kind`` existed; no query keys on it.
SSL_INCIDENT_TITLE_SUFFIX = ": SSL certificate expiring soon"


def ssl_incident_title(monitor: Monitor) -> str:
    """Display title of the SSL expiry warning for *monitor*.

    Display text only. Since Issue #142 no lifecycle query keys on this: it
    embeds the mutable ``monitor.name``, so it cannot be an identity. The
    marker is ``Incident.kind == SSL_INCIDENT_KIND``.
    """
    return f"{monitor.name}{SSL_INCIDENT_TITLE_SUFFIX}"


def _not_ssl_warning():
    """Predicate: this incident is NOT the worker's SSL expiry warning.

    The down-incident bookkeeping uses it in place of a title comparison so
    the (minor) expiry warning can never count as "an incident is already
    open" — which would suppress a genuine down page — and can never be
    auto-resolved on a recovery cycle as though it were one.

    Name-independent by construction, and fail-open: ``kind IS NULL`` covers
    every incident except the worker's SSL warning *and* every legacy row the
    0058 backfill did not recognise, so a misclassification can only ever let
    one more incident open, never silence one.
    """
    return or_(Incident.kind.is_(None), Incident.kind != SSL_INCIDENT_KIND)


#: The prefix of the timeline note this module writes when it opens a down
#: incident (see ``apply_check_results``). ``_worker_opened_down()`` matches on
#: it to identify pre-fix rows, so the two sites must not drift — the message
#: below is built from this constant, and
#: ``test_legacy_unrenamed_row_still_resolves_and_does_not_mask_the_next_outage``
#: fails if they ever do.
WORKER_DOWN_NOTE_PREFIX = "Automated check detected DOWN: "


def _worker_opened_down():
    """Predicate: this incident is one the worker itself opened.

    Issue #280. The down-incident auto-resolve branch has to find "the worker's
    own down incident" again on a later cycle. It cannot compare against
    ``monitor_down_incident_title(monitor)`` because that embeds the mutable
    ``monitor.name`` — that comparison *was* the bug. ``Incident.kind`` is the
    name-independent identity, but it only covers rows opened after the marker
    existed, and two populations have to be resolved:

    * rows opened **after** the marker existed -> ``kind == "monitor_down"``;
    * rows the worker opened **before** it existed -> ``kind IS NULL``.

    The second cannot be dropped, and this is the part that is easy to get
    wrong. The open path's "an incident is already open" test
    (``_not_ssl_warning()``) is kind-agnostic, so any row this branch refuses
    to close also *blocks the monitor's next genuine outage*. A swallowed
    outage is a missed page, not noise. Before this fix the title comparison
    closed those rows whenever the name happened to be unchanged, so excluding
    the legacy population would regress the whole pre-fix backlog on the very
    day this ships.

    The legacy half is identified by the worker's own timeline note rather than
    by a title shape, and that choice is deliberate. ``" is down"`` is the most
    natural text an operator types into ``POST /incidents`` (which stamps no
    marker), so both a title-shape match and a ``LIKE '% is down'`` backfill
    would claim a human's declared outage for the worker and auto-resolve it on
    the next up cycle. The timeline note is not operator-facing text: it is
    written by this module at open time and is never rendered as a title, so it
    cannot mistake a declaration for the worker's own row.

    Known limits, stated rather than hidden: an operator who deliberately types
    this internal prefix (``POST /incidents/{id}/updates`` accepts arbitrary
    message text, and template declares accept an overridden message) makes
    their row eligible here — a far narrower vector than the title shape it
    replaces, and one that requires knowing an internal string. Seed data uses
    the same note, which is correct: those rows stand in for worker-opened ones.

    Also deliberately NOT a backfill. Stamping ``kind`` onto legacy rows would
    make a misclassification permanent and invisible; this predicate is
    evaluated per cycle, so a wrong guess costs one open incident, never a
    suppressed one.
    """
    return or_(
        Incident.kind == MONITOR_DOWN_INCIDENT_KIND,
        and_(
            Incident.kind.is_(None),
            exists(
                select(IncidentUpdate.id)
                .where(
                    IncidentUpdate.incident_id == Incident.id,
                    IncidentUpdate.message.startswith(WORKER_DOWN_NOTE_PREFIX),
                )
            ),
        ),
    )


#: Issue #280: the marker the worker stamps on the incidents it opens from the
#: monitor down path, and the only thing that path's lifecycle queries key on.
#: Same defect class as ``SSL_INCIDENT_KIND`` above, one path over:
#: ``monitor_down_incident_title`` embeds the MUTABLE ``monitor.name``, and the
#: auto-resolve guard matched on that exact title. Renaming a monitor mid-
#: incident therefore stranded the open down incident (the guard built the new
#: name's title, matched nothing, and every later cycle repeated the miss), and
#: the stale row then satisfied the open path's "an incident is already open"
#: test — so the monitor's NEXT genuine outage opened no incident at all, no
#: ``incident.opened``, no webhook, no escalation, until the following recovery
#: mis-resolved the stranded row as though it were that outage's incident.
#:
#: Deliberately NOT backfilled onto legacy rows, unlike 0058's SSL backfill.
#: ``Incident`` carries no worker-vs-operator discriminator (no ``source``,
#: ``origin``, ``declared_by`` or ``created_by``), and ``"<name> is down"`` is
#: the most natural title an operator types into ``POST /incidents`` — so a
#: title-shape backfill cannot tell the worker's row from a human's declaration.
#: 0058's signature ``": SSL certificate expiring soon"`` was worker-specific
#: text no operator would type; ``" is down"`` is not. Stamping the marker onto
#: an operator-declared row would make the guard below auto-resolve a real
#: declared outage on the next up cycle — a missed page, the worst direction on
#: an alerting path. Legacy rows therefore stay ``kind IS NULL``, which the
#: guard excludes; they are never auto-resolved by the narrowed branch. That is
#: the fail-open direction (one extra open incident, never a suppressed one) and
#: is pinned as a known limitation by the #280 tests rather than papered over.
MONITOR_DOWN_INCIDENT_KIND = "monitor_down"


def monitor_down_incident_title(monitor: Monitor) -> str:
    """Display title of the incident ``apply_check_results`` opens on a down cycle.

    Display text ONLY (Issue #280). The auto-resolve branch used to match on
    this exact title to tell a worker-opened incident apart from an
    operator-declared one, which is precisely what stranded an open incident
    across a rename; it now keys on ``Incident.kind ==
    MONITOR_DOWN_INCIDENT_KIND`` instead. The open path still produces this
    shape, so dashboards, seed data and the rows already open at deploy time
    keep reading the same way.
    """
    return f"{monitor.name} is down"


async def _maintenance_suppresses(db, monitor: Monitor) -> bool:
    """True when an active maintenance window covers this monitor (V3.2).

    A window with ``monitor_id`` set covers only that monitor; a NULL
    ``monitor_id`` is an org-wide window covering every monitor. While a
    window is active, checks keep running and recording results, but the
    incident lifecycle — and the alerts derived from it — is suppressed.
    """
    now = datetime.now(UTC)
    window_id = await db.scalar(
        select(MaintenanceWindow.id)
        .where(
            MaintenanceWindow.org_id == monitor.org_id,
            MaintenanceWindow.starts_at <= now,
            MaintenanceWindow.ends_at >= now,
            or_(
                MaintenanceWindow.monitor_id == monitor.id,
                MaintenanceWindow.monitor_id.is_(None),
            ),
        )
        .limit(1)
    )
    return window_id is not None


async def materialize_maintenance_occurrences(
    db, now: datetime | None = None, horizon_days: int = 90
) -> int:
    """Materialize later occurrences of recurring maintenance templates (V13.1).

    Selects the template rows (``recurrence != 'none'`` and ``parent_id``
    NULL), expands each rule to ``now + horizon_days`` and inserts only the
    ``(parent_id, starts_at)`` pairs that do not exist yet, as ordinary
    ``recurrence='none'`` rows carrying the template's org / monitor / title
    / duration / ``created_by`` and its V13.2 flags (``is_public`` /
    ``notify_subscribers`` — a private series must not leak public
    occurrences, and an opted-in series notifies for every occurrence). The
    template row itself is occurrence #1
    and is never re-inserted, so the existing suppression query keeps
    working unchanged. Idempotent: a second run inserts 0. Invalid rules
    (e.g. a weekly rule with no usable weekdays) expand to nothing and are
    logged then skipped — they never abort the sweep. Returns the number of
    rows inserted. Commits before returning (one short session, like the
    other worker sweeps).
    """
    now = _as_utc(now if now is not None else datetime.now(UTC))
    horizon = now + timedelta(days=horizon_days)
    templates = (
        await db.scalars(
            select(MaintenanceWindow).where(
                MaintenanceWindow.recurrence.in_(RECURRING_RECURRENCES),
                MaintenanceWindow.parent_id.is_(None),
            )
        )
    ).all()
    inserted = 0
    for template in templates:
        # Anchor the expansion at the horizon window, not the template's
        # start (Issue #160): the default limit counted occurrences from
        # starts_at, so once a series had produced 100 of them every
        # expansion returned only those (past, already materialized) rows
        # and the sweep silently stopped inserting future occurrences.
        # ``after = now - duration`` drops occurrences that ended before
        # now — they can never suppress again — while keeping in-flight
        # ones (started before now, still running) so a backfilled series
        # stays suppressible. The limit is sized to the horizon's density
        # (daily interval 1 is the densest rule) plus the in-flight span,
        # not to the series' lifetime.
        duration = _as_utc(template.ends_at) - _as_utc(template.starts_at)
        occurrences = expand_occurrences(
            template.starts_at,
            template.ends_at,
            template.recurrence,
            template.recurrence_interval,
            template.recurrence_days,
            template.recurrence_until,
            until=horizon,
            after=now - duration,
            limit=horizon_days + max(duration.days, 0) + 2,
        )
        if not occurrences:
            # Either the rule is invalid (logged below) or nothing falls
            # inside the horizon yet — nothing to do either way.
            if template.recurrence == "weekly" and not _valid_weekly_days(
                template.recurrence_days
            ):
                logger.warning(
                    "maintenance window %s: weekly rule has no valid weekdays; skipped",
                    template.id,
                )
            continue
        existing = {
            _as_utc(start)
            for start in (
                await db.scalars(
                    select(MaintenanceWindow.starts_at).where(
                        MaintenanceWindow.parent_id == template.id
                    )
                )
            ).all()
        }
        for start, end in occurrences:
            if _as_utc(start) in existing:
                continue
            db.add(
                MaintenanceWindow(
                    org_id=template.org_id,
                    monitor_id=template.monitor_id,
                    title=template.title,
                    starts_at=start,
                    ends_at=end,
                    created_by=template.created_by,
                    recurrence="none",
                    recurrence_interval=1,
                    parent_id=template.id,
                    is_public=template.is_public,
                    notify_subscribers=template.notify_subscribers,
                )
            )
            inserted += 1
    await db.commit()
    return inserted


def _valid_weekly_days(days: str | None) -> bool:
    """True when a weekly rule's ``recurrence_days`` holds >=1 valid weekday."""
    from app.core.maintenance import normalize_weekdays

    return bool(normalize_weekdays(days))


# --- V13.2: planned maintenance notices -------------------------------------------

#: The planned notice kinds and their offset before the window start.
MAINTENANCE_NOTICE_KINDS: tuple[tuple[str, timedelta], ...] = (
    ("reminder_24h", timedelta(hours=24)),
    ("starting_1h", timedelta(hours=1)),
    ("started", timedelta(0)),
)

#: A notice whose scheduled time is further than this in the past is never
#: planned — a "starting soon" email an hour late is noise, not a reminder.
NOTICE_PAST_GRACE = timedelta(minutes=5)


async def plan_maintenance_notices(
    db, now: datetime | None = None, horizon_days: int = 7
) -> int:
    """Plan subscriber notices for upcoming maintenance windows (V13.2).

    For every window with ``notify_subscribers`` set whose ``starts_at``
    falls within ``now + horizon_days`` (or started very recently — see
    below), ensure rows exist for ``reminder_24h`` (start - 24 h),
    ``starting_1h`` (start - 1 h) and ``started`` (start). A kind whose
    scheduled time is more than :data:`NOTICE_PAST_GRACE` in the past is
    skipped (the window started while the worker was down, say). Idempotent
    via the ``(window_id, kind)`` existence check (the unique constraint
    ``uq_maintenance_notice_kind`` is the hard guard). Returns the number
    of rows inserted; commits only when something was inserted.
    """
    now = _as_utc(now if now is not None else datetime.now(UTC))
    horizon = now + timedelta(days=horizon_days)
    grace_cutoff = now - NOTICE_PAST_GRACE
    windows = (
        await db.scalars(
            select(MaintenanceWindow).where(
                MaintenanceWindow.notify_subscribers.is_(True),
                # Windows that started more than the grace ago can only
                # produce past-dated kinds — nothing worth planning.
                MaintenanceWindow.starts_at >= grace_cutoff,
                MaintenanceWindow.starts_at <= horizon,
            )
        )
    ).all()
    inserted = 0
    for window in windows:
        existing = set(
            (
                await db.scalars(
                    select(MaintenanceNotice.kind).where(
                        MaintenanceNotice.window_id == window.id
                    )
                )
            ).all()
        )
        for kind, offset in MAINTENANCE_NOTICE_KINDS:
            scheduled_for = _as_utc(window.starts_at) - offset
            if kind in existing or scheduled_for < grace_cutoff:
                continue
            db.add(
                MaintenanceNotice(
                    org_id=window.org_id,
                    window_id=window.id,
                    kind=kind,
                    scheduled_for=scheduled_for,
                )
            )
            inserted += 1
    if inserted:
        await db.commit()
    return inserted


def _maintenance_notice_body(
    window: MaintenanceWindow, monitor_name: str | None
) -> str:
    """Plain-text body of a maintenance notice (V13.2).

    Title, monitor scope ("All monitors" for org-wide windows) and the
    window start/end in both UTC ISO and human-readable form.
    """
    start = _as_utc(window.starts_at)
    end = _as_utc(window.ends_at)
    scope = monitor_name or "All monitors"
    return (
        f"Maintenance window: {window.title}\n"
        f"Scope: {scope}\n"
        f"Starts: {start.isoformat()} ({start:%Y-%m-%d %H:%M} UTC)\n"
        f"Ends: {end.isoformat()} ({end:%Y-%m-%d %H:%M} UTC)\n"
        "\n"
        "Checks keep running; incident alerts are suppressed while the\n"
        "window is active.\n"
        "\n"
        "— PulseGrid"
    )


async def _deliver_maintenance_notice(
    db, notice: MaintenanceNotice
) -> tuple[str, str | None]:
    """Deliver one due notice; returns ``(status, error_message)``.

    Emails every active email subscriber of the notice's org (one email
    per subscriber). ``skipped`` when there is nobody to email (or the
    window vanished); ``failed`` when any send raised or returned False;
    ``sent`` only when every send succeeded.
    """
    window = await db.get(MaintenanceWindow, notice.window_id)
    if window is None:
        # Deleted after planning — SQLite does not enforce the FK cascade
        # in tests; nothing left to announce.
        return "skipped", None
    subscribers = (
        await db.scalars(
            select(StatusSubscriber).where(
                StatusSubscriber.org_id == notice.org_id,
                StatusSubscriber.channel == "email",
                StatusSubscriber.is_active.is_(True),
            )
        )
    ).all()
    emails = sorted({s.endpoint for s in subscribers if s.endpoint})
    if not emails:
        return "skipped", None
    monitor_name = None
    if window.monitor_id is not None:
        monitor = await db.get(Monitor, window.monitor_id)
        monitor_name = monitor.name if monitor is not None else None
    subject = f"[PulseGrid] Scheduled maintenance: {window.title}"
    body = _maintenance_notice_body(window, monitor_name)
    ok = True
    error_message: str | None = None
    for email in emails:
        try:
            sent = await send_email_alert([email], subject, body)
        except Exception as exc:  # noqa: BLE001 — one bad subscriber never blocks
            sent = False
            error_message = error_message or str(exc)[:500]
        if not sent and error_message is None:
            error_message = error_message or "email delivery failed"
        ok = ok and sent
    return ("sent", None) if ok else ("failed", error_message)


async def send_due_maintenance_notices(
    db, now: datetime | None = None, limit: int = 50
) -> int:
    """Deliver pending maintenance notices whose time has come (V13.2).

    Processes at most ``limit`` ``pending`` rows with ``scheduled_for <=
    now`` (oldest first), stamping each ``sent`` + ``sent_at``, ``failed``
    + ``error_message`` or ``skipped`` (no active email subscribers).
    Never raises out of the sweep — a failure on one notice is logged and
    stamped, the rest still go out. Returns the number of notices
    processed.
    """
    now = _as_utc(now if now is not None else datetime.now(UTC))
    due = (
        await db.scalars(
            select(MaintenanceNotice)
            .where(
                MaintenanceNotice.status == "pending",
                MaintenanceNotice.scheduled_for <= now,
            )
            .order_by(MaintenanceNotice.scheduled_for, MaintenanceNotice.id)
            .limit(limit)
        )
    ).all()
    processed = 0
    for notice in due:
        try:
            status_value, error_message = await _deliver_maintenance_notice(
                db, notice
            )
        except Exception as exc:  # noqa: BLE001 — never fail the sweep
            logger.warning("maintenance notice %s failed: %s", notice.id, exc)
            status_value, error_message = "failed", str(exc)[:500]
        notice.status = status_value
        if status_value == "sent":
            notice.sent_at = now
        if error_message is not None:
            notice.error_message = error_message
        processed += 1
    if processed:
        await db.commit()
    return processed


async def _down_dependencies(db, monitor: Monitor) -> list[str]:
    """Names of this monitor's upstream dependencies that are currently down
    (V12.2).

    One entry per monitor that ``monitor`` depends on whose
    ``last_status`` is ``"down"``. Paused monitors (``is_active`` false)
    are excluded: their ``last_status`` is stale (checks no longer run),
    and counting it would suppress the downstream monitor forever.
    """
    rows = (
        await db.execute(
            select(Monitor.name)
            .join(
                MonitorDependency,
                MonitorDependency.depends_on_monitor_id == Monitor.id,
            )
            .where(
                MonitorDependency.org_id == monitor.org_id,
                MonitorDependency.monitor_id == monitor.id,
                Monitor.last_status == "down",
                Monitor.is_active.is_(True),
            )
        )
    ).all()
    return [row[0] for row in rows]


async def apply_check_results(
    db, monitor: Monitor, results: list[CheckResult], *, claim_token: str | None = None
) -> CheckEvents:
    """Persist one cycle's per-region results; react to the aggregate (V4.3).

    Every configured region produces its own ``CheckResult`` row (tagged
    with ``region``); monitor state, incidents and events are driven by the
    aggregated worst-region outcome. An incident opens only once the number
    of trailing consecutive down cycles reaches ``monitor.failure_threshold``
    (default 1 — the historical immediate behaviour).

    V12.2: an incident opened while one of the monitor's upstream
    dependencies is down is flagged ``suppressed_by_dependency`` and emits
    no webhook events, which skips alert dispatch, outbound webhooks,
    subscriber fan-out and remediation for it (see ``_down_dependencies``).

    Returns the events triggered by this check: webhook events (status
    transitions and incident lifecycle changes) plus live events streamed
    to connected dashboards over the org's realtime channel.
    """
    # Issue #82: serialize check application per monitor. Lock the Monitor
    # row for the lifetime of this transaction so a concurrent apply for the
    # SAME monitor — the check-now API, a worker cycle or a probe-agent
    # result post — blocks here instead of each reading "no open incident"
    # and then all inserting one (duplicate incidents and double-dispatched
    # alerts/webhooks/remediation). Both entry points run the HTTP checks
    # before calling this function and commit right after it returns, so the
    # lock is never held across network I/O. On SQLite (the test suite's
    # engine) ``FOR UPDATE`` compiles to a plain SELECT; there the post-flush
    # re-check in the open path below is the safety net. Same pattern as the
    # #78 monitor-quota lock.
    await db.execute(
        select(Monitor.id).where(Monitor.id == monitor.id).with_for_update()
    )

    if claim_token is not None:
        # Worker-scaling ownership revalidation (worker path only; the
        # check-now API and probe-agent ingestion pass no token). Under
        # the row lock above, re-read the claim: if the lease expired and
        # a peer replica claimed the monitor while this check was in
        # flight, the peer's fresher check owns it — drop this stale
        # apply silently and write nothing. On match, clear the claim in
        # this same transaction so results and claim release commit
        # atomically (a failed apply rolls the claim back too, which is
        # the safe direction: under-check, never double-check).
        current_token = await db.scalar(
            select(Monitor.claim_token)
            .where(Monitor.id == monitor.id)
            .with_for_update()
        )
        if current_token != claim_token:
            await db.rollback()
            return CheckEvents()
        monitor.claim_token = None
        monitor.claim_worker_id = None
        monitor.claim_expires_at = None

    previous_status = monitor.last_status
    events = CheckEvents()
    # Incident lifecycle only reacts to up/down transitions: "degraded"
    # (V3.1) neither opens an incident nor resolves an open one.

    aggregate = _aggregate_results(results)
    monitor.last_status = aggregate.status
    monitor.last_latency_ms = aggregate.latency_ms
    monitor.last_checked_at = aggregate.checked_at
    for result in results:
        db.add(result)

    monitor_payload = {
        "id": monitor.id,
        "name": monitor.name,
        "url": monitor.url,
        "method": monitor.method,
    }

    # Every check emits a live event so dashboards update in place.
    events.live_events.append(
        (
            "check.completed",
            {
                "event": "check.completed",
                "monitor": monitor_payload,
                "status": aggregate.status,
                "latency_ms": aggregate.latency_ms,
                "status_code": aggregate.status_code,
                "error": aggregate.error_message,
                "assertion_error": aggregate.assertion_error,
                "timestamp": aggregate.checked_at.isoformat(),
            },
        )
    )

    # V3.2: while an active maintenance window covers this monitor (or the
    # whole org), checks still run and record, but incidents are not opened
    # or auto-resolved — and neither are the alerts derived from them.
    suppressed = await _maintenance_suppresses(db, monitor)

    if not suppressed and aggregate.status == "down":
        # V4.3: open only when no incident is already open for this monitor
        # AND the configured number of consecutive down cycles is reached.
        threshold = max(monitor.failure_threshold or 1, 1)
        open_incident_id = await db.scalar(
            select(Incident.id)
            .where(
                Incident.monitor_id == monitor.id,
                Incident.status != "resolved",
                _not_ssl_warning(),
            )
            .limit(1)
        )
        if open_incident_id is None:
            failures = await _consecutive_down_cycles(db, monitor)
            if failures >= threshold:
                # V12.2 cascade suppression: when an upstream dependency
                # is currently down, this failure is collateral. The
                # incident still opens (dashboards must show the truth)
                # but is flagged ``suppressed_by_dependency`` and emits
                # no webhook events — alerts, outbound webhooks,
                # subscriber fan-out and remediation all consume the
                # webhook event stream, so they are skipped in one
                # stroke. Remediation is skipped deliberately: a down
                # downstream monitor usually points at the upstream
                # failure, and automated actions risk acting on the
                # wrong target. Live events still flow either way.
                down_dependencies = await _down_dependencies(db, monitor)
                suppressed_by_dependency = bool(down_dependencies)
                incident = Incident(
                    org_id=monitor.org_id,
                    monitor_id=monitor.id,
                    title=monitor_down_incident_title(monitor),
                    # Issue #280: the identity of this incident, so the
                    # auto-resolve guard can find it again on a later cycle
                    # without comparing against a title built from the mutable
                    # ``monitor.name``. Display only: ``title`` above stays the
                    # human-readable shape dashboards and webhooks render.
                    kind=MONITOR_DOWN_INCIDENT_KIND,
                    severity="major",
                    status="investigating",
                    started_at=aggregate.checked_at,
                    suppressed_by_dependency=True if down_dependencies else None,
                )
                db.add(incident)
                await db.flush()
                # Issue #82 safety net (engines without row locks — SQLite
                # compiles the FOR UPDATE above to a plain SELECT): if a
                # competitor committed an open incident between the check
                # above and this flush, abandon ours instead of stacking a
                # duplicate — the competitor's incident and its single
                # dispatch stand, so we skip the recurrence fingerprint, the
                # update note and every opened event. Under the monitor-row
                # lock on PostgreSQL this can never fire (a competitor cannot
                # commit until this transaction ends), exactly like #78's
                # post-flush re-count.
                competitor_id = await db.scalar(
                    select(Incident.id)
                    .where(
                        Incident.monitor_id == monitor.id,
                        Incident.status != "resolved",
                        _not_ssl_warning(),
                        Incident.id != incident.id,
                    )
                    .limit(1)
                )
                if competitor_id is not None:
                    await db.delete(incident)
                else:
                    # V11.2: fingerprint + cluster upsert (same transaction).
                    await record_incident_recurrence(db, monitor.org_id, incident)
                    message = (
                        f"{WORKER_DOWN_NOTE_PREFIX}"
                        f"{aggregate.error_message or 'unhealthy response'}"
                    )
                    if threshold > 1:
                        message += (
                            f" (confirmed after {failures} consecutive"
                            " failed checks)"
                        )
                    if down_dependencies:
                        message += (
                            " (suppressed: upstream dependency"
                            f" {', '.join(sorted(down_dependencies))} is down —"
                            " alerts, webhooks and remediation skipped)"
                        )
                    db.add(
                        IncidentUpdate(
                            incident_id=incident.id,
                            message=message,
                            status="investigating",
                        )
                    )
                    opened: WorkerEvent = (
                        "incident.opened",
                        {
                            "event": "incident.opened",
                            "incident": {
                                "id": incident.id,
                                "title": incident.title,
                                "severity": incident.severity,
                                "status": incident.status,
                                "monitor": monitor_payload,
                            },
                            "timestamp": aggregate.checked_at.isoformat(),
                        },
                    )
                    if not suppressed_by_dependency:
                        events.webhook_events.append(
                            (
                                "check.status_changed",
                                {
                                    "event": "check.status_changed",
                                    "monitor": monitor_payload,
                                    "previous_status": previous_status,
                                    "status": "down",
                                    "latency_ms": aggregate.latency_ms,
                                    "status_code": aggregate.status_code,
                                    "error": aggregate.error_message,
                                    "incident_id": incident.id,
                                    "timestamp": aggregate.checked_at.isoformat(),
                                },
                            )
                        )
                        events.webhook_events.append(opened)
                    events.live_events.append(opened)

    elif not suppressed and aggregate.status == "up":
        # SSL expiry incidents are managed separately below — resolving them
        # here would cause resolve/reopen churn within a single cycle.
        #
        # Issue #140: this branch used to be gated on ``previous_status ==
        # "down"``, but ``monitor.last_status`` is overwritten with the
        # aggregate on EVERY cycle above, so recovery is not always a direct
        # down->up transition. Two sequences left an incident open forever
        # while the monitor was healthy, escalating and skewing MTTR:
        #
        #   * down -> degraded -> up: the degraded cycle overwrites
        #     ``last_status`` without touching the open incident (degraded
        #     neither opens nor resolves one), so the up cycle saw
        #     ``previous_status == "degraded"`` and never resolved;
        #   * down -> recovery swallowed by a maintenance window -> up:
        #     during the window ``suppressed`` skips the resolve, but
        #     ``monitor.last_status = aggregate.status`` still runs, so once
        #     the window ends every up cycle sees ``previous_status ==
        #     "up"`` and the gate never fires again.
        #
        # Resolve whenever the aggregate is up and an incident this worker
        # opened is still open, regardless of the previous cycle.
        #
        # Over-resolution guard: the branch still requires
        # ``aggregate.status == "up"``, so a monitor that is actually down
        # can never reach it — recovery is only ever recorded for a monitor
        # that just checked healthy. Within the branch, when the previous
        # cycle was NOT a down cycle only the worker's own down incident is
        # eligible: an operator-declared incident (manual ``POST /incidents``
        # or a template declare) must not be silently closed because the next
        # automated check happened to be up, which would drop a real declared
        # outage. The historical down->up behaviour (resolve every open
        # non-SSL incident for the monitor) is left untouched, so #140's
        # change only widened coverage.
        #
        # Issue #280: "the worker's own down incident" is now identified by the
        # ``Incident.kind`` marker the open path stamps, NOT by equality with
        # ``monitor_down_incident_title(monitor)``. That title embeds the
        # mutable ``monitor.name``, so renaming a monitor mid-incident made the
        # guard build a title the open row could never match: the incident
        # stranded open while the monitor was healthy, then satisfied the open
        # path's "an incident is already open" test so the monitor's next
        # genuine outage opened no incident at all, and was finally
        # mis-resolved by that outage's recovery. Kind equality is
        # name-independent by construction, exactly as #142 made the SSL path;
        # rows that predate the marker are matched by the worker's own timeline
        # note instead (see ``_worker_opened_down()``).
        #
        # The guard is name-independent in BOTH directions, and that matters
        # more than it looks. It is WIDER than the title comparison it replaces
        # for a renamed monitor — the marker still matches a row whose title is
        # stale, which is #280 — and NARROWER for exactly one population: an
        # operator-declared incident titled ``"<name> is down"``, which the
        # title comparison DID resolve and this guard deliberately does not.
        # Leaving a human's declaration open is recoverable (an operator can
        # still close it); auto-resolving it would erase a real declared outage,
        # so that narrowing is the safe direction on an alerting path.
        #
        # The cost of that narrowing is stated rather than buried, because it is
        # NOT free: a look-alike declaration keeps counting as "an incident is
        # already open", so it blocks the monitor's next outage until an
        # operator resolves it. That is the pre-existing behaviour for every
        # declared incident whose title differs from the worker's shape — this
        # guard never resolved those — and the marker only stops it silently
        # erasing the declaration in the one case where the two titles happen to
        # coincide. Trading "erase a human's outage" for "leave it visible" is
        # the right side of that trade even though it costs a stale row.
        #
        # Legacy worker-opened rows (created before the marker existed, so
        # ``kind IS NULL``) ARE still eligible here, via the worker's own
        # timeline note in ``_worker_opened_down()``. They have to be: the open
        # path's "an incident is already open" test is kind-agnostic, so any row
        # this branch refuses to close also BLOCKS the monitor's next genuine
        # outage. Excluding them would have stranded the entire pre-fix backlog
        # on the day this shipped and silently swallowed the outages that
        # followed — a missed page, not noise. Pinned by
        # ``test_legacy_unrenamed_row_still_resolves_and_does_not_mask_the_next_outage``.
        resolve_filters = [
            Incident.monitor_id == monitor.id,
            Incident.status != "resolved",
            _not_ssl_warning(),
        ]
        if previous_status != "down":
            # ``_not_ssl_warning()`` is implied by this predicate (both arms
            # exclude ``ssl_warning``); it is kept so both branches read off
            # one filter list.
            resolve_filters.append(_worker_opened_down())
        open_incidents = (
            await db.scalars(select(Incident).where(*resolve_filters))
        ).all()
        # V12.2 resolution symmetry: an incident that opened suppressed
        # also resolves silently — consumers never saw it open, so they
        # must not see it resolve either. Live events still flow.
        suppressed_resolve = any(
            incident.suppressed_by_dependency for incident in open_incidents
        )
        for incident in open_incidents:
            incident.status = "resolved"
            incident.resolved_at = aggregate.checked_at
            db.add(
                IncidentUpdate(
                    incident_id=incident.id,
                    message="Monitor recovered; incident auto-resolved.",
                    status="resolved",
                )
            )
            resolved: WorkerEvent = (
                "incident.resolved",
                {
                    "event": "incident.resolved",
                    "incident": {
                        "id": incident.id,
                        "title": incident.title,
                        "severity": incident.severity,
                        "status": "resolved",
                        "monitor": monitor_payload,
                    },
                    "timestamp": aggregate.checked_at.isoformat(),
                },
            )
            if not suppressed_resolve:
                events.webhook_events.append(resolved)
            events.live_events.append(resolved)
        # Emit the status-change webhook only on a genuine down->up
        # transition, exactly as before. The branch above now also runs on
        # steady healthy cycles (that is the point of Issue #140), so
        # emitting unconditionally would push a ``check.status_changed``
        # carrying ``previous_status == "up"`` on every single check of every
        # healthy monitor — webhook spam, not signal. ``degraded`` is not a
        # lifecycle status in this worker, so a degraded->up recovery reaches
        # consumers through the ``incident.resolved`` event above instead.
        if not suppressed_resolve and previous_status == "down":
            events.webhook_events.append(
                (
                    "check.status_changed",
                    {
                        "event": "check.status_changed",
                        "monitor": monitor_payload,
                        "previous_status": previous_status,
                        "status": "up",
                        "latency_ms": aggregate.latency_ms,
                        "status_code": aggregate.status_code,
                        "error": None,
                        "timestamp": aggregate.checked_at.isoformat(),
                    },
                )
            )

    if not suppressed:
        await _apply_ssl_warning(db, monitor, aggregate, monitor_payload, events)
    return events


async def apply_check_result(
    db, monitor: Monitor, result: CheckResult
) -> CheckEvents:
    """Back-compat wrapper: apply a single (single-region) check result."""
    return await apply_check_results(db, monitor, [result])


async def _apply_ssl_warning(
    db,
    monitor: Monitor,
    result: CheckResult,
    monitor_payload: dict[str, Any],
    events: CheckEvents,
) -> None:
    """Open/track (or auto-resolve) the minor SSL expiry warning incident.

    Runs on every check that recorded a TLS expiry reading, independent of
    up/down status. Dedupes on the stable ``Incident.kind`` marker so repeated
    checks never stack up open warnings — Issue #142: the marker, not the
    title, is the identity, so renaming the monitor cannot make the next
    check miss the warning that is already open and stack a second one; and
    it resolves once the certificate is renewed or the remaining validity
    climbs back to the warning threshold, again by marker rather than by the
    name the title was built from at creation time.
    """
    if result.ssl_expiry_days is None or not monitor.ssl_expiry_warn_days:
        return
    title = ssl_incident_title(monitor)
    warn = monitor.ssl_expiry_warn_days

    if result.ssl_expiry_days < warn:
        existing_id = await db.scalar(
            select(Incident.id).where(
                Incident.monitor_id == monitor.id,
                Incident.kind == SSL_INCIDENT_KIND,
                Incident.status != "resolved",
            )
        )
        if existing_id is not None:
            return  # warning already open — don't duplicate
        incident = Incident(
            org_id=monitor.org_id,
            monitor_id=monitor.id,
            title=title,
            kind=SSL_INCIDENT_KIND,
            severity="minor",
            status="investigating",
            started_at=result.checked_at,
        )
        db.add(incident)
        await db.flush()
        # V11.2: fingerprint + cluster upsert (same transaction).
        await record_incident_recurrence(db, monitor.org_id, incident)
        db.add(
            IncidentUpdate(
                incident_id=incident.id,
                message=(
                    "Automated TLS inspection: certificate expires in "
                    f"{result.ssl_expiry_days} day(s) "
                    f"(warning threshold: {warn} days)."
                ),
                status="investigating",
            )
        )
        opened: WorkerEvent = (
            "incident.opened",
            {
                "event": "incident.opened",
                "incident": {
                    "id": incident.id,
                    "title": incident.title,
                    "severity": incident.severity,
                    "status": incident.status,
                    "monitor": monitor_payload,
                },
                "timestamp": result.checked_at.isoformat(),
            },
        )
        events.webhook_events.append(opened)
        events.live_events.append(opened)
    else:
        open_ssl = (
            await db.scalars(
                select(Incident).where(
                    Incident.monitor_id == monitor.id,
                    Incident.kind == SSL_INCIDENT_KIND,
                    Incident.status != "resolved",
                )
            )
        ).all()
        for incident in open_ssl:
            incident.status = "resolved"
            incident.resolved_at = result.checked_at
            db.add(
                IncidentUpdate(
                    incident_id=incident.id,
                    message=(
                        "Certificate renewed or validity restored to "
                        f"{result.ssl_expiry_days} day(s); warning auto-resolved."
                    ),
                    status="resolved",
                )
            )
            resolved: WorkerEvent = (
                "incident.resolved",
                {
                    "event": "incident.resolved",
                    "incident": {
                        "id": incident.id,
                        "title": incident.title,
                        "severity": incident.severity,
                        "status": "resolved",
                        "monitor": monitor_payload,
                    },
                    "timestamp": result.checked_at.isoformat(),
                },
            )
            events.webhook_events.append(resolved)
            events.live_events.append(resolved)


def hook_subscribed(hook: WebhookEndpoint, event: str) -> bool:
    """True when *hook* should receive *event*.

    Endpoints with no stored subscription list (``events_json`` NULL) keep
    the pre-V5.3 behaviour and receive every event.
    """
    events = hook.events
    return events is None or event in events


async def deliver_webhook(
    db,
    hook: WebhookEndpoint,
    event: str,
    payload: dict[str, Any] | str,
    *,
    attempt: int = 1,
    group_id: str | None = None,
    schedule_retry: bool = True,
) -> WebhookDelivery:
    """POST one HMAC-SHA256-signed event to a single endpoint and log it.

    The signature covers the exact JSON body bytes sent, under the
    ``X-PulseGrid-Signature: sha256=<hex>`` header; ``X-PulseGrid-Event``
    carries the event name. Every attempt writes a ``WebhookDelivery`` row
    (V5.3 delivery log) — 2xx counts as success, transport errors leave
    ``response_status`` null and record the exception summary.

    V14.1 retry behaviour (see ``WebhookDelivery`` for the status
    vocabulary): a string *payload* is sent verbatim (the retry sweep and
    manual replay pass the stored ``payload_json`` so the recomputed
    signature covers identical bytes); a dict is serialised compactly.
    On failure, a retryable outcome (transport error / 429 / 5xx, via
    ``app.core.delivery.is_retryable``) with attempts remaining and
    *schedule_retry* true logs ``retry_scheduled`` with
    ``next_attempt_at`` one backoff step out; a retryable failure on the
    final allowed attempt (``attempt >= hook.max_attempts``) logs the
    distinct terminal ``dead`` (dead-letter); any other failure logs
    terminal ``failed``. ``success`` stays in sync with
    ``status == "delivered"`` for back-compat. With
    ``schedule_retry=False`` (synchronous test fire) failures are always
    terminal — never ``retry_scheduled``.
    """
    body = (
        payload
        if isinstance(payload, str)
        else json.dumps(payload, separators=(",", ":"), default=str)
    )
    signature = hmac.new(
        hook.secret.encode(), body.encode(), hashlib.sha256
    ).hexdigest()
    attempt = max(int(attempt or 1), 1)
    max_attempts = hook.max_attempts if hook.max_attempts is not None else 5
    max_attempts = max(int(max_attempts), 1)
    delivery = WebhookDelivery(
        endpoint_id=hook.id,
        event_type=event,
        payload_json=body,
        attempt=attempt,
        group_id=group_id or str(uuid.uuid4()),
        status="failed",
        success=False,
    )
    response_status: int | None = None
    ssrf_blocked = False
    started_at = time.monotonic()
    try:
        # Issue #62: pin the endpoint to a validated public IP (the
        # original Host/SNI is preserved) so stored pre-fix rows pointing
        # at internal targets are never POSTed to.
        pinned_url, host_header, sni = await pin_http_url(hook.url)
        post_headers = {
            "Content-Type": "application/json",
            "X-PulseGrid-Event": event,
            "X-PulseGrid-Signature": f"sha256={signature}",
        }
        if host_header is not None:
            post_headers["Host"] = host_header
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                pinned_url,
                content=body,
                headers=post_headers,
                extensions={"sni_hostname": sni} if sni else None,
            )
        response_status = resp.status_code
        delivery.response_status = resp.status_code
        if 200 <= resp.status_code < 300:
            delivery.success = True
            delivery.status = "delivered"
            # Issue #89: the endpoint URL can carry a capability token
            # (and Slack/Discord/Teams webhook URLs are credentials in
            # their own right), so identify the row by id only — the rule
            # ``_post_json_alert`` already follows for alert channels.
            logger.info("webhook %s -> %s (%s)", hook.id, event, resp.status_code)
        else:
            delivery.error_message = f"HTTP {resp.status_code}"
            logger.warning(
                "webhook %s rejected %s (%s)", hook.id, event, resp.status_code
            )
    except SSRFBlocked as exc:
        ssrf_blocked = True
        delivery.success = False
        # Issue #89: the guard used to quote the destination it refused
        # ("invalid URL <url!r>") and this column is returned to every org
        # member by the delivery read endpoint. It no longer does, but the
        # summary is still URL-stripped before it is stored so a guard
        # message that ever does quote a destination cannot leak it.
        delivery.error_message = f"SSRFBlocked: {strip_urls(str(exc))}"
        logger.warning(
            "webhook delivery to endpoint %s blocked by SSRF guard", hook.id
        )
    except httpx.HTTPError as exc:
        delivery.success = False
        # An httpx error string can embed the request URL, so the stored
        # summary is URL-stripped (type name + reason stay diagnosable).
        delivery.error_message = f"{type(exc).__name__}: {strip_urls(str(exc))}"
        logger.warning(
            "webhook %s failed (%s): %s", hook.id, event, type(exc).__name__
        )
    delivery.duration_ms = int((time.monotonic() - started_at) * 1000)
    if delivery.status != "delivered":
        # Recompute the terminal/scheduled state from the outcome. The
        # placeholder above is always overwritten here.
        if ssrf_blocked:
            # Terminal: retrying would just re-aim at the same blocked
            # internal target.
            delivery.status = "dead"
        elif is_retryable(response_status) and attempt < max_attempts and schedule_retry:
            delivery.status = "retry_scheduled"
            delivery.next_attempt_at = datetime.now(UTC) + timedelta(
                seconds=compute_backoff_seconds(attempt)
            )
        elif is_retryable(response_status) and attempt >= max_attempts:
            # Distinct dead status for terminal exhaustion (dead-letter);
            # a no-schedule fire at max_attempts=1 also lands here.
            delivery.status = "dead"
        else:
            delivery.status = "failed"
    delivery.success = delivery.status == "delivered"
    db.add(delivery)
    await db.commit()
    return delivery


async def retry_due_webhook_deliveries(
    db, now: datetime | None = None, limit: int = 50
) -> int:
    """Re-POST due ``retry_scheduled`` webhook deliveries (V14.1 sweep).

    Picks rows whose ``next_attempt_at`` has come due (oldest first,
    bounded to *limit* per cycle) and re-POSTs each stored
    ``payload_json`` verbatim — signature recomputed over identical
    bytes — as a new attempt row (``attempt + 1``, same ``group_id``)
    via :func:`deliver_webhook`. Rows already superseded by a higher
    attempt in their group are skipped, so a scheduled row is never
    fired twice. An endpoint that is inactive (or gone) when its retry
    comes due yields a terminal ``dead`` attempt row with error
    "endpoint inactive" and no POST. Safe to run every cycle and never
    raises: a failure on one delivery is logged and the rest still go
    out. Returns the number of deliveries processed.
    """
    now_utc = _as_utc(now if now is not None else datetime.now(UTC))
    try:
        later = aliased(WebhookDelivery)
        superseded = exists(
            select(1).where(
                later.group_id == WebhookDelivery.group_id,
                WebhookDelivery.group_id.is_not(None),
                later.attempt > WebhookDelivery.attempt,
            )
        )
        due = (
            await db.scalars(
                select(WebhookDelivery)
                .where(
                    WebhookDelivery.next_attempt_at.is_not(None),
                    WebhookDelivery.next_attempt_at <= now_utc,
                    WebhookDelivery.status.notin_(["delivered", "dead"]),
                    ~superseded,
                )
                .order_by(WebhookDelivery.next_attempt_at, WebhookDelivery.id)
                .limit(limit)
            )
        ).all()
    except Exception as exc:  # noqa: BLE001 — the sweep must never raise
        logger.warning("webhook retry sweep query failed: %s", exc)
        return 0
    processed = 0
    for scheduled in due:
        try:
            # Python-side due check as well: SQLite may hand back naive
            # timestamps, so compare normalised values too.
            if scheduled.next_attempt_at is None or _as_utc(
                scheduled.next_attempt_at
            ) > now_utc:
                continue
            hook = await db.get(WebhookEndpoint, scheduled.endpoint_id)
            attempt = max(int(scheduled.attempt or 1), 1)
            group_id = scheduled.group_id or str(uuid.uuid4())
            if scheduled.group_id is None:
                scheduled.group_id = group_id
            if hook is None:
                # Endpoint row is gone (its deliveries normally cascade
                # away with it); dead-letter the scheduled row in place
                # rather than inserting an orphan attempt row.
                scheduled.group_id = group_id
                scheduled.status = "dead"
                scheduled.success = False
                scheduled.error_message = "endpoint inactive"
                scheduled.next_attempt_at = None
                await db.commit()
                processed += 1
                continue
            if not hook.is_active:
                db.add(
                    WebhookDelivery(
                        endpoint_id=scheduled.endpoint_id,
                        event_type=scheduled.event_type,
                        payload_json=scheduled.payload_json,
                        attempt=attempt + 1,
                        group_id=group_id,
                        status="dead",
                        success=False,
                        error_message="endpoint inactive",
                    )
                )
                await db.commit()
                processed += 1
                continue
            await deliver_webhook(
                db,
                hook,
                scheduled.event_type,
                scheduled.payload_json,
                attempt=attempt + 1,
                group_id=group_id,
            )
            processed += 1
        except Exception as exc:  # noqa: BLE001 — never fail the sweep
            logger.warning(
                "webhook retry for delivery %s failed: %s", scheduled.id, exc
            )
            try:
                await db.rollback()
            except Exception:  # noqa: BLE001
                pass
    return processed


async def fire_webhook(
    db, org_id: int, event: str, payload: dict[str, Any]
) -> None:
    """Deliver an event to every active org webhook subscribed to it."""
    hooks = (
        await db.scalars(
            select(WebhookEndpoint).where(
                WebhookEndpoint.org_id == org_id,
                WebhookEndpoint.is_active.is_(True),
            )
        )
    ).all()
    for hook in hooks:
        if hook_subscribed(hook, event):
            await deliver_webhook(db, hook, event, payload)


# --- Alert channel dispatch (Slack / email / Telegram / Discord / Teams) -----
# Only incident lifecycle events are alerted on; check.status_changed and
# other noise goes to webhooks/live events only.
ALERT_EVENTS = frozenset({"incident.opened", "incident.resolved"})


def build_slack_payload(event_name: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Format an incident event as a Slack incoming-webhook message."""
    incident = payload.get("incident", {})
    monitor = incident.get("monitor") or {}
    heartbeat = incident.get("heartbeat") or {}
    verb = "OPENED" if event_name == "incident.opened" else "RESOLVED"
    if monitor.get("name"):
        target = f"monitor: {monitor['name']}"
    elif heartbeat.get("name"):
        # V4.1: heartbeat incidents carry a heartbeat payload, not a monitor.
        target = f"heartbeat: {heartbeat['name']}"
    else:
        target = "monitor: ?"
    text = (
        f"[PulseGrid] Incident {verb}: {incident.get('title', '?')} "
        f"(severity: {incident.get('severity', '?')}, {target})"
    )
    return {"text": text}


async def send_slack_alert(
    webhook_url: str, payload: dict[str, Any]
) -> int | None:
    """Post a message to a Slack incoming webhook.

    Returns the HTTP status code, or ``None`` on a transport error
    (V14.2: the notification ledger needs the exact status to tell a
    retryable 5xx/429 from a terminal 4xx; historically this returned
    a bare bool). Callers that only care about success should treat
    ``200 <= status < 300`` as delivered; test doubles may still
    return a bool, which ``deliver_alert_notification`` maps back to
    delivered/failed for back-compat.
    """
    try:
        # Issue #62: never POST a (possibly pre-fix) channel URL to a
        # non-public target.
        pinned_url, host_header, sni = await pin_http_url(webhook_url)
        alert_headers = {"Host": host_header} if host_header is not None else None
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                pinned_url,
                json=payload,
                headers=alert_headers,
                extensions={"sni_hostname": sni} if sni else None,
            )
        return resp.status_code
    except SSRFBlocked:
        logger.warning("slack alert blocked by SSRF guard")
        return None
    except httpx.HTTPError as exc:
        # Issue #89: the incoming-webhook URL *is* the credential —
        # possession alone authorises posting to the channel — and an
        # httpx error string can embed it. Log the exception type only,
        # exactly as ``_post_json_alert`` already does for the
        # Telegram/Discord/Teams channels.
        logger.warning("slack alert failed (%s)", type(exc).__name__)
        return None


async def _post_json_alert(
    url: str, payload: dict[str, Any], label: str
) -> int | None:
    """POST a JSON alert body; return the HTTP status or None on transport
    error (same contract as :func:`send_slack_alert`).

    The URL is never logged — for Telegram it embeds the bot token and
    for Discord/Teams it is a secret webhook URL, so only the channel
    label and the exception *type* reach the logs (httpx error strings
    can embed the request URL).
    """
    try:
        pinned_url, host_header, sni = await pin_http_url(url)
        alert_headers = {"Host": host_header} if host_header is not None else None
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                pinned_url,
                json=payload,
                headers=alert_headers,
                extensions={"sni_hostname": sni} if sni else None,
            )
        return resp.status_code
    except SSRFBlocked:
        logger.warning("%s alert blocked by SSRF guard", label)
        return None
    except httpx.HTTPError as exc:
        logger.warning("%s alert failed (%s)", label, type(exc).__name__)
        return None


async def send_telegram_alert(bot_token: str, chat_id: Any, text: str) -> int | None:
    """Post a text-only message via the Telegram Bot API (V15.2).

    No ``parse_mode`` — the plain-text body the Slack path builds is
    sent verbatim. The token-bearing URL is built here at send time
    and never stored in the notification ledger.
    """
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    return await _post_json_alert(url, {"chat_id": chat_id, "text": text}, "telegram")


async def send_discord_alert(webhook_url: str, text: str) -> int | None:
    """Post a message to a Discord incoming webhook (V15.2)."""
    return await _post_json_alert(webhook_url, {"content": text}, "discord")


async def send_teams_alert(webhook_url: str, text: str) -> int | None:
    """Post a message to a Microsoft Teams incoming webhook (V15.2)."""
    return await _post_json_alert(webhook_url, {"text": text}, "teams")


async def _post_json_alert_with_headers(
    url: str, payload: dict[str, Any], headers: dict[str, str], label: str
) -> int | None:
    """Like :func:`_post_json_alert`, plus caller-supplied auth headers.

    The URL and header *values* are never logged — an Opsgenie ``ApiKey``
    header is a bearer credential and an httpx error string can embed
    the request. Only the channel label and the exception *type* reach
    the logs. The URL is still SSRF-pinned at connect time.
    """
    try:
        pinned_url, host_header, sni = await pin_http_url(url)
        alert_headers = dict(headers)
        if host_header is not None:
            alert_headers["Host"] = host_header
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                pinned_url,
                json=payload,
                headers=alert_headers,
                extensions={"sni_hostname": sni} if sni else None,
            )
        return resp.status_code
    except SSRFBlocked:
        logger.warning("%s alert blocked by SSRF guard", label)
        return None
    except httpx.HTTPError as exc:
        logger.warning("%s alert failed (%s)", label, type(exc).__name__)
        return None


_PAGERDUTY_SEVERITY = {
    "critical": "critical",
    "major": "error",
    "minor": "warning",
}
_OPSGENIE_PRIORITY = {"critical": "P1", "major": "P2", "minor": "P3"}


async def send_pagerduty_alert(
    *,
    routing_key: str,
    dedup_key: str,
    event_action: str,
    source: str,
    severity: str,
    summary: str,
    details: dict[str, Any],
    service_id: str | None = None,
) -> int | None:
    """Send one Events API v2 event to PagerDuty.

    ``trigger`` on incident open/escalation, ``resolve`` on incident
    resolve; the stable *dedup_key* (``pulsegrid:{org_id}:{incident_id}``)
    makes retries and escalations update the same PagerDuty incident.
    Success is a 202. The routing key is sent in the body only, never
    logged.
    """
    body: dict[str, Any] = {
        "routing_key": routing_key,
        "event_action": event_action,
        "dedup_key": dedup_key,
        "payload": {
            "summary": summary,
            "severity": _PAGERDUTY_SEVERITY.get(severity, "warning"),
            "source": source,
            "details": details,
        },
    }
    if service_id:
        body["service"] = {"id": service_id}
    return await _post_json_alert_with_headers(
        "https://events.pagerduty.com/v2/enqueue", body, {}, "pagerduty"
    )


async def send_opsgenie_alert(
    *,
    api_key: str,
    region: str | None,
    alias: str,
    event_action: str,
    message: str,
    priority: str,
    team_id: str | None = None,
) -> int | None:
    """Create or close one Opsgenie alert (API v2).

    Create posts to ``/v2/alerts`` with the stable *alias*; resolve
    closes ``/v2/alerts/{alias}`` by alias (``identifierType=alias``).
    Both authenticate with the ``ApiKey`` header only, never logged.
    Success is a 202.
    """
    host = (
        "api.eu.opsgenie.com" if region == "eu" else "api.opsgenie.com"
    )
    if event_action == "resolve":
        url = (
            f"https://{host}/v2/alerts/"
            f"{quote(alias, safe='')}/close?identifierType=alias"
        )
        return await _post_json_alert_with_headers(
            url, {}, {"ApiKey": api_key}, "opsgenie"
        )
    body: dict[str, Any] = {
        "message": message[:130],  # Opsgenie message length limit
        "alias": alias,
        "priority": priority,
    }
    if team_id:
        body["responders"] = [{"type": "team", "id": team_id}]
    return await _post_json_alert_with_headers(
        f"https://{host}/v2/alerts", body, {"ApiKey": api_key}, "opsgenie"
    )


async def _post_form_alert_with_auth(
    url: str,
    *,
    data: dict[str, str],
    auth: tuple[str, str],
    label: str,
) -> int | None:
    """POST a form-encoded alert body with HTTP Basic auth.

    Same contract as :func:`_post_json_alert_with_headers`: the URL,
    form values and credentials are never logged (an httpx error string
    can embed the request); only the channel label and the exception
    *type* reach the logs. The URL is still SSRF-pinned at connect time.
    """
    try:
        pinned_url, host_header, sni = await pin_http_url(url)
        alert_headers = {"Host": host_header} if host_header is not None else None
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                pinned_url,
                data=data,
                auth=httpx.BasicAuth(*auth),
                headers=alert_headers,
                extensions={"sni_hostname": sni} if sni else None,
            )
        return resp.status_code
    except SSRFBlocked:
        logger.warning("%s alert blocked by SSRF guard", label)
        return None
    except httpx.HTTPError as exc:
        logger.warning("%s alert failed (%s)", label, type(exc).__name__)
        return None


async def _post_binary_alert_with_headers(
    url: str, *, body: bytes, headers: dict[str, str], label: str
) -> int | None:
    """POST raw bytes (an encrypted Web Push payload) with caller headers.

    Same contract as :func:`_post_json_alert_with_headers`: the URL,
    header values and body are never logged (a VAPID ``Authorization``
    header is a bearer credential and an httpx error string can embed
    the request); only the channel label and the exception *type*
    reach the logs. The URL is still SSRF-pinned at connect time.
    """
    try:
        pinned_url, host_header, sni = await pin_http_url(url)
        alert_headers = dict(headers)
        if host_header is not None:
            alert_headers["Host"] = host_header
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                pinned_url,
                content=body,
                headers=alert_headers,
                extensions={"sni_hostname": sni} if sni else None,
            )
        return resp.status_code
    except SSRFBlocked:
        logger.warning("%s alert blocked by SSRF guard", label)
        return None
    except httpx.HTTPError as exc:
        logger.warning("%s alert failed (%s)", label, type(exc).__name__)
        return None


async def send_webpush_message(
    *,
    endpoint: str,
    p256dh: str,
    auth: str,
    vapid_private_key: ec.EllipticCurvePrivateKey,
    vapid_subject: str | None,
    payload: dict[str, Any],
) -> int | None:
    """Encrypt ``payload`` (RFC 8291) and POST it to one push endpoint.

    The payload is JSON-encoded, encrypted with the subscription's
    ``p256dh``/``auth`` keys, and sent with the VAPID ``Authorization``
    header (RFC 8292) plus ``Content-Encoding: aes128gcm``,
    ``TTL: 3600`` and ``Urgency: high``. Success is any 2xx. Key
    material and the ``auth`` secret are never logged. Raises
    :class:`ValueError` when the subscription's key material (or the
    endpoint) is unusable — the caller treats that as a dead
    subscription and skips it without a ledger row.
    """
    ciphertext = encrypt_push_payload(
        plaintext=json.dumps(payload, separators=(",", ":"), default=str).encode(),
        p256dh=p256dh,
        auth=auth,
    )
    return await _post_binary_alert_with_headers(
        endpoint,
        body=ciphertext,
        headers={
            "Content-Encoding": "aes128gcm",
            "TTL": "3600",
            "Urgency": "high",
            "Authorization": build_vapid_authorization(
                private_key=vapid_private_key,
                audience=audience_for_endpoint(endpoint),
                subject=vapid_subject or None,
            ),
        },
        label="webpush",
    )


_SMS_DEFAULT_BODY_TEMPLATE = "{monitor_name} is {severity}: {text}"
#: Twilio Message ``Body`` maximum; rendered bodies are truncated at send
#: time (validation caps the template itself at 500 characters).
_SMS_BODY_MAX_LENGTH = 1600


async def send_sms_alert(
    *,
    account_sid: str,
    auth_token: str,
    from_number: str,
    to: str,
    body: str,
) -> int | None:
    """Send one SMS via the Twilio-compatible Messages API (REST, no SDK).

    ``POST https://api.twilio.com/2010-04-01/Accounts/{account_sid}/
    Messages.json`` with a form-encoded ``From``/``To``/``Body`` and HTTP
    Basic auth ``(account_sid, auth_token)``. Success is a 201. The
    credentials and recipient number are never logged.
    """
    return await _post_form_alert_with_auth(
        "https://api.twilio.com/2010-04-01/Accounts/"
        f"{quote(account_sid, safe='')}/Messages.json",
        data={"From": from_number, "To": to, "Body": body},
        auth=(account_sid, auth_token),
        label="sms",
    )


def _render_sms_body(
    template: str | None, *, text: str, severity: str, monitor_name: str
) -> str:
    """Render an SMS body from *template* by explicit replacement.

    Only ``{text}``, ``{severity}`` and ``{monitor_name}`` exist
    (enforced at save time); no ``str.format`` on untrusted input.
    The result is capped at Twilio's 1600-character ``Body`` maximum.
    """
    rendered = template or _SMS_DEFAULT_BODY_TEMPLATE
    rendered = (
        rendered.replace("{text}", text)
        .replace("{severity}", severity)
        .replace("{monitor_name}", monitor_name)
    )
    if len(rendered) > _SMS_BODY_MAX_LENGTH:
        rendered = rendered[: _SMS_BODY_MAX_LENGTH - 1] + "…"
    return rendered


#: Issue #187: the characters the default email policy refuses in a header
#: value. The check is ``len(value.splitlines()) > 1`` (email/policy.py) —
#: NOT "contains CR or LF" as the ValueError text suggests (CPython issue
#: 22233 admits the message is imprecise). ``str.splitlines()`` splits on
#: ten characters: LF, CR, VT, FF, FS, GS, RS, NEL (U+0085), LINE
#: SEPARATOR (U+2028), PARAGRAPH SEPARATOR (U+2029). The class below
#: covers all ten — the first seven are C0 — plus the rest of C0 and DEL,
#: which belong in no header either. This keeps the boundary sanitizer
#: co-extensive with the save-time recipient validator in schemas.py
#: (``_EMAIL_RECIPIENT_BAD_RE``), whose whitespace class matches the three
#: Unicode separators as well.
_HEADER_CONTROL_RE = re.compile(
    r"[\x00-\x1f\x7f\x85\N{LINE SEPARATOR}\N{PARAGRAPH SEPARATOR}]"
)


def _sanitize_header_value(value: str) -> str:
    """Replace header-breaking characters (every splitlines() boundary) with spaces."""
    return _HEADER_CONTROL_RE.sub(" ", value)


def _sanitize_recipient(addr: str) -> str:
    """Drop header-breaking characters and surrounding whitespace from one address.

    Save-time validation (``validate_alert_channel_config``) rejects
    whitespace/commas in new email-channel configs; this is the boundary
    defense for rows stored before that check and for ``payload["to"]``
    overrides. Interior whitespace/commas are preserved on purpose: a
    legacy ``"a@b.com, c@d.com"`` string still reaches both recipients,
    and silently dropping part of a recipient list would under-deliver.
    """
    return _HEADER_CONTROL_RE.sub("", addr).strip()


def _send_smtp_email(to_addrs: list[str], subject: str, body: str) -> bool:
    """Blocking SMTP delivery via smtplib; run through asyncio.to_thread.

    Issue #187: every subject builder embeds tenant-controlled text
    verbatim (monitor name -> incident title, maintenance-window title,
    org name, report name), and the email policy raises ValueError on
    any ``str.splitlines()`` boundary in a header value (CR/LF are the
    common ones, but NEL, LINE SEPARATOR and PARAGRAPH SEPARATOR do it
    too) — so one such character in such a text used to kill every email
    delivery for the affected incident *before any SMTP traffic*
    (retried to dead-letter while Slack/webhook channels kept working).
    Sanitizing here covers every email path, since incident alerts,
    maintenance notices, escalations, routing-rule emails, subscription
    confirmations, and report digests all deliver through this single
    boundary.
    """
    message = EmailMessage()
    message["From"] = settings.smtp_from
    recipients = [r for r in (_sanitize_recipient(a) for a in to_addrs) if r]
    if not recipients:
        logger.warning(
            "email alert has no usable recipient after sanitizing — not sent"
        )
        return False
    message["To"] = ", ".join(recipients)
    message["Subject"] = _sanitize_header_value(subject)
    message.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
        smtp.starttls()
        if settings.smtp_user:
            smtp.login(settings.smtp_user, settings.smtp_password or "")
        smtp.send_message(message)
    return True


async def send_email_alert(to_addrs: list[str], subject: str, body: str) -> bool:
    """Email alert with a log-only dev fallback when SMTP is unconfigured."""
    if not settings.smtp_host:
        logger.info(
            "[alert/email dev fallback — SMTP not configured] to=%s subject=%r body=%r",
            to_addrs,
            subject,
            body,
        )
        return True
    try:
        return await asyncio.to_thread(_send_smtp_email, to_addrs, subject, body)
    except Exception as exc:  # noqa: BLE001 — never fail the check on alerts
        logger.warning("email alert failed (%s): %s", to_addrs, exc)
        return False


def _alert_subject_and_body(
    event_name: str, payload: dict[str, Any]
) -> tuple[str, str]:
    incident = payload.get("incident", {})
    verb = "OPENED" if event_name == "incident.opened" else "RESOLVED"
    subject = (
        f"[PulseGrid] Incident {verb}: {incident.get('title', '?')} "
        f"({incident.get('severity', '?')})"
    )
    body = build_slack_payload(event_name, payload)["text"]
    return subject, body


#: Total attempts per logical alert notification before dead-lettering
#: (V14.2). Channels have no per-row attempt config, hence a constant.
NOTIFICATION_MAX_ATTEMPTS = 4


def _parse_channel_config(channel: AlertChannel) -> dict[str, Any] | None:
    """Parsed channel config, or None when unusable (logged + skipped)."""
    try:
        config = json.loads(channel.config_json)
    except (TypeError, ValueError):
        logger.warning(
            "alert channel %s has invalid config_json — skipped", channel.id
        )
        return None
    return config if isinstance(config, dict) else None


def _window_minutes(raw: Any) -> int | None:
    """Parse an "HH:MM" window bound to minutes-after-midnight, or None."""
    if not isinstance(raw, str):
        return None
    parts = raw.split(":")
    if len(parts) != 2:
        return None
    try:
        hour, minute = int(parts[0]), int(parts[1])
    except ValueError:
        return None
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return hour * 60 + minute


def channel_active_now(channel: AlertChannel, now: datetime | None = None) -> bool:
    """True when *channel* may receive a **new** notification at *now* (V15.3).

    No/invalid schedule (NULL, empty, unparseable, or no well-formed
    window) means always active — the schema validates writes, so a
    malformed stored value can only be hand-edited, and a garbled
    schedule must fail *open* rather than silence alerts. Each
    well-formed window is evaluated in its own ``zoneinfo`` zone:
    the local weekday (0 = Monday) must be listed and the local time
    must fall in ``[start, end)``; ``end <= start`` means the window
    crosses midnight, so the early-morning side matches against the
    *previous* listed weekday. Naive *now* values are read as UTC.
    """
    raw = getattr(channel, "active_hours_json", None)
    if not raw:
        return True
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        logger.warning(
            "alert channel %s has invalid active_hours_json — treating as always active",
            channel.id,
        )
        return True
    if not isinstance(parsed, list) or not parsed:
        return True
    moment = _as_utc(now) if now is not None else datetime.now(UTC)
    valid_windows = 0
    for window in parsed:
        if not isinstance(window, dict):
            continue
        days = window.get("days")
        start = _window_minutes(window.get("start"))
        end = _window_minutes(window.get("end"))
        tz_name = window.get("timezone")
        if (
            not isinstance(days, list)
            or not days
            or any(
                isinstance(d, bool) or not isinstance(d, int) or not 0 <= d <= 6
                for d in days
            )
            or start is None
            or end is None
            or not isinstance(tz_name, str)
            or not tz_name
        ):
            continue
        try:
            tz = ZoneInfo(tz_name)
        except Exception:  # noqa: BLE001 — malformed stored window: skip it
            continue
        valid_windows += 1
        local = moment.astimezone(tz)
        local_day = local.weekday()
        local_minutes = local.hour * 60 + local.minute
        if end > start:
            if local_day in days and start <= local_minutes < end:
                return True
        elif (local_day in days and local_minutes >= start) or (
            (local_day - 1) % 7 in days and local_minutes < end
        ):
            return True
    # No well-formed window matched. A schedule with zero usable
    # windows is malformed data → fail open (see docstring).
    return valid_windows == 0


async def _write_delivery_row(
    db,
    channel: AlertChannel,
    event_type: str,
    *,
    incident_id: int | None,
    attempt: int,
    group_id: str | None,
    schedule_retry: bool,
    response_status: int | None,
    success: bool,
    retryable: bool,
    error_message: str | None,
    stored_payload: dict[str, Any],
) -> NotificationDelivery:
    """Ledger one alert attempt (V14.1 status vocabulary) and commit it.

    Shared by :func:`deliver_alert_notification` for every channel type;
    the SMS branch calls it once per recipient attempt.
    """
    if success:
        status_value = "delivered"
    elif retryable and attempt < NOTIFICATION_MAX_ATTEMPTS and schedule_retry:
        status_value = "retry_scheduled"
    elif retryable and attempt >= NOTIFICATION_MAX_ATTEMPTS:
        status_value = "dead"
    else:
        status_value = "failed"
    delivery = NotificationDelivery(
        org_id=channel.org_id,
        channel_id=channel.id,
        incident_id=incident_id,
        channel_type=channel.type,
        event_type=event_type,
        status=status_value,
        attempt=attempt,
        group_id=group_id or str(uuid.uuid4()),
        next_attempt_at=(
            datetime.now(UTC) + timedelta(seconds=compute_backoff_seconds(attempt))
            if status_value == "retry_scheduled"
            else None
        ),
        error_message=error_message if not success else None,
        response_status=response_status,
        payload_json=json.dumps(stored_payload, separators=(",", ":"), default=str),
    )
    db.add(delivery)
    await db.commit()
    log = logger.info if success else logger.warning
    log(
        "alert notification channel %s (%s) %s -> %s",
        channel.id,
        channel.type,
        event_type,
        status_value,
    )
    return delivery


async def deliver_alert_notification(
    db,
    channel: AlertChannel,
    event_type: str,
    payload: dict[str, Any],
    *,
    incident_id: int | None = None,
    attempt: int = 1,
    group_id: str | None = None,
    schedule_retry: bool = True,
    respect_active_hours: bool = True,
) -> NotificationDelivery | None:
    """Send one notification attempt to a channel and ledger it (V14.2).

    Mirrors :func:`deliver_webhook`: writes exactly one
    ``NotificationDelivery`` row per attempt (committed) and returns it.
    *payload* is channel-shaped:

    * slack — the message payload (``{"text": ...}``). Stored verbatim
      as the sanitized retry payload; the webhook URL is **never**
      stored — it is re-read from ``channel.config_json`` on every
      attempt (initial send, sweep retry, manual replay).
    * email — ``{"subject": ..., "body": ...}`` plus optional ``"to"``
      (defaults to the channel's configured recipients). The stored
      payload is the full ``{"to", "subject", "body"}`` as sent.
    * telegram/discord/teams (V15.2) — ``{"text": ...}``, the plain-text
      body from :func:`build_slack_payload`. Stored verbatim as the
      sanitized retry payload; the bot token/chat id and webhook URLs
      are **never** stored — they are re-read from the channel config
      on every attempt and shaped into each service's body
      (``{"chat_id", "text"}`` / ``{"content"}`` / ``{"text"}``).
    * sms — ``{"text": ...}`` (plus a stored ``recipient_index`` on
      retry). One ledger row per recipient attempt with
      ``{"text", "recipient_index"}``; the phone number is re-read
      from the channel's current recipients config on every attempt
      and the Twilio credentials are decrypted from ``secrets_json``
      — neither reaches payload_json or error_message.
    * webpush — ``{"text": ...}`` (plus a stored ``subscription_id``
      on retry). Fans out to every live push subscription in the
      channel's org (capped at 500, logged when capped); one ledger
      row per subscription attempt with ``{"text", "subscription_id"}``
      — the endpoint and keys are re-read by id on retry, and the
      decrypted ``auth`` secret never reaches payload_json or
      error_message. A 410/404 from the push service prunes the
      subscription row (terminal ``failed``; ``is_retryable`` is False
      for both, so no retry). An unconfigured/invalid VAPID key or an
      undecryptable ``auth`` skips with no ledger row.

    Outcomes use the V14.1 status vocabulary: 2xx (or a True return
    from a legacy test double) → ``delivered``; a retryable failure
    (Slack transport error / 429 / 5xx, or any email send failure —
    SMTP errors surface as exceptions inside ``send_email_alert``)
    with attempts remaining → ``retry_scheduled`` with the shared
    backoff; a retryable failure on the final attempt
    (``NOTIFICATION_MAX_ATTEMPTS``) → ``dead``; a non-retryable Slack
    4xx → ``failed``. The dev-fallback email path (no SMTP host)
    counts as delivered, exactly as before.

    Invalid channel configuration (unparseable ``config_json``, a
    Slack/Discord/Teams channel without a webhook URL, a telegram
    channel without bot token/chat id, an email channel without
    recipients, an unknown channel type) preserves the pre-V14.2 skip
    behaviour: nothing is sent, **no ledger row is created**, and
    ``None`` is returned — a channel that cannot be addressed was
    never attempted, so there is nothing to retry or replay. (The
    sweep/replay paths turn that ``None`` into a terminal ``dead``
    attempt when a previously-scheduled delivery loses its config.)

    V15.3 active hours: with ``respect_active_hours`` (the default
    for every *new* dispatch — incident alerts and escalation steps),
    a channel outside its receiving windows is likewise skipped
    before any ledger row exists (info log, ``None`` returned), the
    same gating point silences use in ``dispatch_alerts``. The retry
    sweep and manual replay pass ``False``: a retry/replay is not a
    new dispatch but the completion of an already-accepted,
    already-ledgered notification (silences likewise never gate retries of
    ledgered rows), so an in-flight delivery is never dead-lettered
    merely because its backoff landed outside the window.
    """
    config = _parse_channel_config(channel)
    if config is None:
        return None
    if respect_active_hours and not channel_active_now(channel):
        logger.info(
            "alert channel %s outside active hours — skipped", channel.id
        )
        return None
    attempt = max(int(attempt or 1), 1)
    response_status: int | None = None
    success = False
    retryable = False
    error_message: str | None = None
    if channel.type == "slack":
        url = config.get("webhook_url")
        if not isinstance(url, str) or not url:
            logger.warning(
                "alert channel %s has no slack webhook_url — skipped", channel.id
            )
            return None
        stored_payload = payload
        outcome = await send_slack_alert(url, payload)
        if isinstance(outcome, bool):
            # Legacy test doubles return a bare bool.
            success = outcome
            retryable = not outcome
            if not outcome:
                error_message = "slack alert delivery failed"
        else:
            response_status = outcome  # int, or None on transport error
            success = outcome is not None and 200 <= outcome < 300
            retryable = is_retryable(outcome)
            if not success:
                error_message = (
                    f"HTTP {outcome}" if outcome is not None else "transport error"
                )
    elif channel.type == "email":
        to_addrs = payload.get("to") or config.get("emails") or []
        if not isinstance(to_addrs, list) or not to_addrs:
            logger.warning(
                "alert channel %s has no email recipients — skipped", channel.id
            )
            return None
        subject = str(payload.get("subject") or "")
        body = str(payload.get("body") or "")
        stored_payload = {"to": list(to_addrs), "subject": subject, "body": body}
        success = bool(await send_email_alert(list(to_addrs), subject, body))
        retryable = not success
        if not success:
            error_message = "email delivery failed"
    elif channel.type in ("telegram", "discord", "teams"):
        # V15.2: same ledger contract as Slack — only the text is
        # stored; token/chat id/webhook URL are re-read from config
        # on every attempt (initial send, sweep retry, manual replay)
        # and never reach payload_json or error_message.
        text = str(payload.get("text") or "")
        stored_payload = {"text": text}
        outcome: int | bool | None
        if channel.type == "telegram":
            bot_token = config.get("bot_token")
            chat_id = config.get("chat_id")
            if (
                not isinstance(bot_token, str)
                or not bot_token
                or isinstance(chat_id, bool)
                or not isinstance(chat_id, (str, int))
                or (isinstance(chat_id, str) and not chat_id)
            ):
                logger.warning(
                    "alert channel %s has no telegram bot_token/chat_id — skipped",
                    channel.id,
                )
                return None
            outcome = await send_telegram_alert(bot_token, chat_id, text)
        elif channel.type == "discord":
            webhook_url = config.get("webhook_url")
            if not isinstance(webhook_url, str) or not webhook_url:
                logger.warning(
                    "alert channel %s has no discord webhook_url — skipped",
                    channel.id,
                )
                return None
            outcome = await send_discord_alert(webhook_url, text)
        else:  # teams
            webhook_url = config.get("webhook_url")
            if not isinstance(webhook_url, str) or not webhook_url:
                logger.warning(
                    "alert channel %s has no teams webhook_url — skipped",
                    channel.id,
                )
                return None
            outcome = await send_teams_alert(webhook_url, text)
        if isinstance(outcome, bool):
            # Legacy test doubles return a bare bool (see slack branch).
            success = outcome
            retryable = not outcome
            if not outcome:
                error_message = f"{channel.type} alert delivery failed"
        else:
            response_status = outcome  # int, or None on transport error
            success = outcome is not None and 200 <= outcome < 300
            retryable = is_retryable(outcome)
            if not success:
                error_message = (
                    f"HTTP {outcome}" if outcome is not None else "transport error"
                )
    elif channel.type in ("pagerduty", "opsgenie"):
        # Native incident systems: the bearer credential is Fernet
        # decrypted from secrets_json on *every* attempt (initial, sweep
        # retry, manual replay) and never stored in the ledger. The
        # stored payload carries only the text and the stable dedup
        # key/alias, so a retry re-sends the same key instead of paging
        # a duplicate. A bad decrypt / missing key is invalid config:
        # skip with no ledger row, exactly like unparseable config_json.
        secrets = decrypt_stored_secrets(
            channel.type, getattr(channel, "secrets_json", None)
        )
        if secrets is None:
            logger.warning(
                "alert channel %s has no decryptable %s secret — skipped",
                channel.id,
                channel.type,
            )
            return None
        text = str(payload.get("text") or "")
        stored_dedup_key = payload.get("dedup_key")
        if isinstance(stored_dedup_key, str) and stored_dedup_key:
            dedup_key = stored_dedup_key
        elif incident_id is not None:
            dedup_key = f"pulsegrid:{channel.org_id}:{incident_id}"
        else:
            dedup_key = f"pulsegrid:{channel.id}:{uuid.uuid4().hex}"
        stored_payload = {"text": text, "dedup_key": dedup_key}
        event_action = (
            "resolve" if event_type == "incident.resolved" else "trigger"
        )
        # Severity rides inside the shared text — "(severity: critical,
        # ...)" from build_slack_payload, or "(monitor: ..., severity:
        # critical)" in the escalation body — so match the bare
        # "severity:" marker; fall back to a neutral level for
        # hand-built payloads rather than guessing worse.
        severity_match = re.search(r"severity:\s*(\w+)", text)
        severity = severity_match.group(1) if severity_match else "warning"
        summary = str(payload.get("summary") or text)
        if channel.type == "pagerduty":
            source = config.get("source")
            service_id = config.get("service_id")
            outcome = await send_pagerduty_alert(
                routing_key=secrets["routing_key"],
                dedup_key=dedup_key,
                event_action=event_action,
                source=source if isinstance(source, str) and source else "PulseGrid",
                severity=severity,
                summary=summary,
                details={"text": text},
                service_id=service_id if isinstance(service_id, str) and service_id else None,
            )
        else:  # opsgenie
            region = config.get("region")
            configured_priority = config.get("priority")
            outcome = await send_opsgenie_alert(
                api_key=secrets["api_key"],
                region=region if region in ("us", "eu") else "us",
                alias=dedup_key,
                event_action=event_action,
                message=text,
                priority=(
                    configured_priority
                    if configured_priority in ("P1", "P2", "P3", "P4", "P5")
                    else _OPSGENIE_PRIORITY.get(severity, "P3")
                ),
                team_id=(
                    config.get("team_id")
                    if isinstance(config.get("team_id"), str) and config["team_id"]
                    else None
                ),
            )
        if isinstance(outcome, bool):
            # Legacy test doubles return a bare bool (see slack branch).
            success = outcome
            retryable = not outcome
            if not outcome:
                error_message = f"{channel.type} alert delivery failed"
        else:
            response_status = outcome  # int, or None on transport error
            success = outcome is not None and 200 <= outcome < 300
            retryable = is_retryable(outcome)
            if not success:
                error_message = (
                    f"HTTP {outcome}" if outcome is not None else "transport error"
                )
    elif channel.type == "sms":
        # Twilio-compatible SMS: credentials are Fernet-decrypted from
        # secrets_json on every attempt (initial, sweep retry, manual
        # replay) and never stored in the ledger. One ledger row per
        # recipient attempt; the stored payload carries only the text
        # and the recipient *index* — the phone number is re-read from
        # the channel's current recipients config at send time, so a
        # removed recipient dead-letters on retry instead of being
        # re-sent, and payload_json (returned verbatim by the deliveries
        # API) never exposes a number. A stored recipient_index makes a
        # retry re-send only that recipient; without one the sender
        # fans out to every configured recipient and returns the first
        # row (the helper's single-return contract).
        secrets = decrypt_stored_secrets(
            channel.type, getattr(channel, "secrets_json", None)
        )
        if secrets is None:
            logger.warning(
                "alert channel %s has no decryptable sms secret — skipped",
                channel.id,
            )
            return None
        from_number = config.get("from_number")
        recipients = config.get("recipients")
        if (
            not isinstance(from_number, str)
            or not from_number
            or not isinstance(recipients, list)
            or not recipients
            or not all(isinstance(r, str) and r for r in recipients)
        ):
            logger.warning(
                "alert channel %s has no sms from_number/recipients — skipped",
                channel.id,
            )
            return None
        text = str(payload.get("text") or "")
        stored_index = payload.get("recipient_index")
        if stored_index is None:
            targets: list[tuple[int, str]] = list(enumerate(recipients))
        elif (
            isinstance(stored_index, bool)
            or not isinstance(stored_index, int)
            or not 0 <= stored_index < len(recipients)
        ):
            # The recipient was removed (or the stored index is unusable):
            # invalid config for this attempt — no row, so the sweep
            # dead-letters the logical notification.
            logger.warning(
                "alert channel %s has no sms recipient at stored index %r "
                "— skipped",
                channel.id,
                stored_index,
            )
            return None
        else:
            targets = [(stored_index, recipients[stored_index])]
        severity_match = re.search(r"severity:\s*(\w+)", text)
        severity = severity_match.group(1) if severity_match else "warning"
        monitor_match = re.search(r"(?:monitor|heartbeat): ([^,\)]+)", text)
        monitor_name = monitor_match.group(1).strip() if monitor_match else ""
        template = config.get("body_template")
        first_delivery: NotificationDelivery | None = None
        for index, recipient in targets:
            outcome = await send_sms_alert(
                account_sid=secrets["account_sid"],
                auth_token=secrets["auth_token"],
                from_number=from_number,
                to=recipient,
                body=_render_sms_body(
                    template if isinstance(template, str) else None,
                    text=text,
                    severity=severity,
                    monitor_name=monitor_name,
                ),
            )
            if isinstance(outcome, bool):
                # Legacy test doubles return a bare bool (see slack branch).
                recipient_success = outcome
                recipient_retryable = not outcome
                recipient_status: int | None = None
                recipient_error: str | None = (
                    None
                    if outcome
                    else "sms alert delivery failed"
                )
            else:
                recipient_status = outcome  # int, or None on transport error
                recipient_success = outcome is not None and 200 <= outcome < 300
                recipient_retryable = is_retryable(outcome)
                recipient_error = (
                    None
                    if recipient_success
                    else (
                        f"HTTP {outcome}"
                        if outcome is not None
                        else "transport error"
                    )
                )
            row = await _write_delivery_row(
                db,
                channel,
                event_type,
                incident_id=incident_id,
                attempt=attempt,
                # A retry carries the group of the row it completes;
                # a fan-out dispatch gives each recipient its own group.
                group_id=group_id if len(targets) == 1 else None,
                schedule_retry=schedule_retry,
                response_status=recipient_status,
                success=recipient_success,
                retryable=recipient_retryable,
                error_message=recipient_error,
                stored_payload={"text": text, "recipient_index": index},
            )
            if first_delivery is None:
                first_delivery = row
        return first_delivery
    elif channel.type == "webpush":
        # Web Push: fan out to every live push subscription in the
        # channel's org, one ledger row per subscription attempt. The
        # VAPID private key is server configuration (not channel
        # config): unconfigured or invalid fails closed — skip with no
        # ledger row — rather than crashing dispatch, since push is
        # optional and the key may be provisioned after deploy. The
        # stored payload carries only the text and the subscription
        # id; endpoint/p256dh/auth are re-read on retry, and the
        # decrypted auth secret never reaches payload_json or logs.
        if not settings.vapid_private_key:
            logger.warning(
                "alert channel %s: VAPID private key not configured — skipped",
                channel.id,
            )
            return None
        try:
            vapid_private_key = load_ec_private_key(settings.vapid_private_key)
        except ValueError:
            logger.warning(
                "alert channel %s: invalid VAPID private key — skipped",
                channel.id,
            )
            return None
        text = str(payload.get("text") or "")
        # Deep-link the notification at the incident when one is known
        # (opened/resolved/escalated/replayed dispatches all carry
        # ``incident_id``; the channel-test path passes None). The URL
        # is recomputed on every attempt — it never enters the ledger
        # or any log line, so stored_payload stays {"text",
        # "subscription_id"} exactly as before. The bool exclusion
        # mirrors the stored_subscription_id guard below.
        if isinstance(incident_id, int) and not isinstance(incident_id, bool):
            webpush_payload: dict[str, Any] = {
                "title": "PulseGrid",
                "body": text,
                "url": f"/dashboard/incidents?incident={incident_id}",
                "tag": f"pulsegrid-incident-{incident_id}",
            }
        else:
            webpush_payload = {
                "title": "PulseGrid",
                "body": text,
                "url": "/dashboard",
            }
        stored_subscription_id = payload.get("subscription_id")
        if stored_subscription_id is None:
            result = await db.execute(
                select(PushSubscription)
                .where(PushSubscription.org_id == channel.org_id)
                .order_by(PushSubscription.id)
                .limit(500)
            )
            targets = list(result.scalars().all())
            if len(targets) == 500:
                logger.warning(
                    "alert channel %s: push fan-out capped at 500 subscriptions",
                    channel.id,
                )
            if not targets:
                logger.info(
                    "alert channel %s: no push subscriptions in org — skipped",
                    channel.id,
                )
                return None
        else:
            if (
                isinstance(stored_subscription_id, bool)
                or not isinstance(stored_subscription_id, int)
            ):
                return None
            row = await db.get(PushSubscription, stored_subscription_id)
            if row is None or row.org_id != channel.org_id:
                # Pruned (410/404) or foreign id: invalid for this
                # attempt — no row, so the sweep dead-letters it.
                return None
            targets = [row]
        first_delivery: NotificationDelivery | None = None
        for subscription in targets:
            subscription_id = subscription.id
            endpoint = subscription.endpoint
            p256dh = subscription.p256dh
            try:
                auth = decrypt_channel_secret(subscription.auth_encrypted)
            except Exception:  # noqa: BLE001 — bad key/ciphertext: fail closed
                logger.warning(
                    "alert channel %s: push subscription %s has no "
                    "decryptable auth secret — skipped",
                    channel.id,
                    subscription_id,
                )
                continue
            try:
                outcome = await send_webpush_message(
                    endpoint=endpoint,
                    p256dh=p256dh,
                    auth=auth,
                    vapid_private_key=vapid_private_key,
                    vapid_subject=settings.vapid_subject or None,
                    payload=webpush_payload,
                )
            except ValueError:
                # Malformed stored key material / unusable endpoint:
                # skip this subscription without a ledger row.
                logger.warning(
                    "alert channel %s: push subscription %s key material "
                    "unusable — skipped",
                    channel.id,
                    subscription_id,
                )
                continue
            if isinstance(outcome, bool):
                # Legacy test doubles return a bare bool (see slack branch).
                sub_success = outcome
                sub_retryable = not outcome
                sub_status: int | None = None
                sub_error: str | None = (
                    None if outcome else "webpush alert delivery failed"
                )
            else:
                sub_status = outcome  # int, or None on transport error
                sub_success = outcome is not None and 200 <= outcome < 300
                sub_retryable = is_retryable(outcome)
                sub_error = (
                    None
                    if sub_success
                    else (
                        f"HTTP {outcome}"
                        if outcome is not None
                        else "transport error"
                    )
                )
            if sub_status in (404, 410):
                # The push service says the subscription is dead:
                # prune it. is_retryable() is False for both, so the
                # ledger row below is a terminal "failed".
                await db.delete(subscription)
                logger.info(
                    "push subscription %s pruned after HTTP %s",
                    subscription_id,
                    sub_status,
                )
            row = await _write_delivery_row(
                db,
                channel,
                event_type,
                incident_id=incident_id,
                attempt=attempt,
                group_id=group_id if len(targets) == 1 else None,
                schedule_retry=schedule_retry,
                response_status=sub_status,
                success=sub_success,
                retryable=sub_retryable,
                error_message=sub_error,
                stored_payload={"text": text, "subscription_id": subscription_id},
            )
            if sub_success:
                subscription.last_used_at = datetime.now(UTC)
                await db.commit()
            if first_delivery is None:
                first_delivery = row
        return first_delivery
    else:
        logger.warning(
            "alert channel %s has unknown type %r — skipped",
            channel.id,
            channel.type,
        )
        return None
    return await _write_delivery_row(
        db,
        channel,
        event_type,
        incident_id=incident_id,
        attempt=attempt,
        group_id=group_id,
        schedule_retry=schedule_retry,
        response_status=response_status,
        success=success,
        retryable=retryable,
        error_message=error_message,
        stored_payload=stored_payload,
    )


async def _dead_notification_attempt(
    db,
    scheduled: NotificationDelivery,
    *,
    attempt: int,
    group_id: str,
    error_message: str,
) -> NotificationDelivery:
    """Write a terminal ``dead`` attempt for a scheduled row (V14.2).

    Used when a due/replayed delivery can no longer be sent (channel
    deleted, inactive, or its config became invalid): the new dead row
    is the group's latest attempt, so the logical notification is
    dead-lettered and manual replay is the way out.
    """
    delivery = NotificationDelivery(
        org_id=scheduled.org_id,
        channel_id=scheduled.channel_id,
        incident_id=scheduled.incident_id,
        channel_type=scheduled.channel_type,
        event_type=scheduled.event_type,
        status="dead",
        attempt=attempt,
        group_id=group_id,
        error_message=error_message,
        payload_json=scheduled.payload_json,
    )
    db.add(delivery)
    await db.commit()
    return delivery


async def retry_due_notifications(
    db, now: datetime | None = None, limit: int = 50
) -> int:
    """Re-send due ``retry_scheduled`` alert notifications (V14.2 sweep).

    Picks rows whose ``next_attempt_at`` has come due (oldest first,
    bounded to *limit* per cycle) and re-sends each stored sanitized
    payload as a new attempt row (``attempt + 1``, same ``group_id``)
    via :func:`deliver_alert_notification` — for Slack the webhook URL
    is re-read from the channel's current config at send time. Rows
    already superseded by a higher attempt in their group are skipped.
    A channel that was deleted (``channel_id`` NULL) or is inactive at
    retry time dead-letters the notification (terminal ``dead`` row,
    no send), as does a channel whose config became invalid. Safe to
    run every cycle and never raises. Returns deliveries processed.
    """
    now_utc = _as_utc(now if now is not None else datetime.now(UTC))
    try:
        later = aliased(NotificationDelivery)
        superseded = exists(
            select(1).where(
                later.group_id == NotificationDelivery.group_id,
                NotificationDelivery.group_id.is_not(None),
                later.attempt > NotificationDelivery.attempt,
            )
        )
        due = (
            await db.scalars(
                select(NotificationDelivery)
                .where(
                    NotificationDelivery.next_attempt_at.is_not(None),
                    NotificationDelivery.next_attempt_at <= now_utc,
                    NotificationDelivery.status.notin_(["delivered", "dead"]),
                    ~superseded,
                )
                .order_by(NotificationDelivery.next_attempt_at, NotificationDelivery.id)
                .limit(limit)
            )
        ).all()
    except Exception as exc:  # noqa: BLE001 — the sweep must never raise
        logger.warning("notification retry sweep query failed: %s", exc)
        return 0
    processed = 0
    for scheduled in due:
        try:
            if scheduled.next_attempt_at is None or _as_utc(
                scheduled.next_attempt_at
            ) > now_utc:
                continue
            attempt = max(int(scheduled.attempt or 1), 1)
            group_id = scheduled.group_id or str(uuid.uuid4())
            if scheduled.group_id is None:
                scheduled.group_id = group_id
            if scheduled.channel_id is None:
                await _dead_notification_attempt(
                    db,
                    scheduled,
                    attempt=attempt + 1,
                    group_id=group_id,
                    error_message="channel deleted",
                )
                processed += 1
                continue
            channel = await db.get(AlertChannel, scheduled.channel_id)
            if channel is None:
                scheduled.channel_id = None
                await _dead_notification_attempt(
                    db,
                    scheduled,
                    attempt=attempt + 1,
                    group_id=group_id,
                    error_message="channel deleted",
                )
                processed += 1
                continue
            if not channel.is_active:
                await _dead_notification_attempt(
                    db,
                    scheduled,
                    attempt=attempt + 1,
                    group_id=group_id,
                    error_message="channel inactive",
                )
                processed += 1
                continue
            try:
                stored = json.loads(scheduled.payload_json)
            except (TypeError, ValueError):
                stored = {}
            # V15.3: retries complete an already-ledgered notification —
            # active hours gate new dispatches only, never retries
            # (same semantics as silences), so no dead-letter here.
            result = await deliver_alert_notification(
                db,
                channel,
                scheduled.event_type,
                stored if isinstance(stored, dict) else {},
                incident_id=scheduled.incident_id,
                attempt=attempt + 1,
                group_id=group_id,
                respect_active_hours=False,
            )
            if result is None:
                await _dead_notification_attempt(
                    db,
                    scheduled,
                    attempt=attempt + 1,
                    group_id=group_id,
                    error_message="channel configuration invalid",
                )
            processed += 1
        except Exception as exc:  # noqa: BLE001 — never fail the sweep
            logger.warning(
                "notification retry for delivery %s failed: %s", scheduled.id, exc
            )
            try:
                await db.rollback()
            except Exception:  # noqa: BLE001
                pass
    return processed


#: Total POST attempts per status-subscriber webhook row before the
#: terminal ``failed`` state (V14.3; channels have no per-row config).
SUBSCRIBER_WEBHOOK_MAX_ATTEMPTS = 4


async def _public_incident_payload(
    db, incident: Incident
) -> dict[str, Any]:
    """Public status-page shape of an incident (mirrors ``StatusIncident``).

    Only public updates are included — the same subset the public
    status page renders — so webhook subscribers receive exactly what
    status-page visitors see.
    """
    monitor_name: str | None = None
    if incident.monitor_id is not None:
        monitor = await db.get(Monitor, incident.monitor_id)
        monitor_name = monitor.name if monitor is not None else None
    updates = (
        await db.scalars(
            select(IncidentUpdate)
            .where(
                IncidentUpdate.incident_id == incident.id,
                IncidentUpdate.is_public.is_(True),
            )
            .order_by(IncidentUpdate.created_at, IncidentUpdate.id)
        )
    ).all()
    return {
        "id": incident.id,
        "monitor_id": incident.monitor_id,
        "monitor_name": monitor_name,
        "title": incident.title,
        "severity": incident.severity,
        "status": incident.status,
        "started_at": _as_utc(incident.started_at).isoformat()
        if incident.started_at is not None
        else None,
        "resolved_at": _as_utc(incident.resolved_at).isoformat()
        if incident.resolved_at is not None
        else None,
        "updates": [
            {
                "id": u.id,
                "message": u.message,
                "status": u.status,
                "created_at": _as_utc(u.created_at).isoformat()
                if u.created_at is not None
                else None,
            }
            for u in updates
        ],
    }


async def deliver_subscriber_webhooks(
    db, now: datetime | None = None, limit: int = 50
) -> int:
    """Deliver queued status-subscriber webhook broadcasts (V14.3 sweep).

    Picks rows on ``channel='webhook'`` subscribers that are ``queued``
    or due ``retry_scheduled``, oldest first, bounded to *limit* per
    cycle — both fan-out paths (dispatch opened fan-out and the
    incidents-router public-update fan-out) land here because the
    sweep keys off rows, not call sites. For each row it POSTs JSON to
    ``subscriber.endpoint``::

        {"event_type": ..., "incident": {...public payload...},
         "status_page": <org slug>}

    with ``X-PulseGrid-Event`` and ``X-PulseGrid-Source:
    status-subscription`` headers. Subscribers have no signing secret,
    so deliveries are **not HMAC-signed** (documented behaviour —
    receivers should verify by source/allowlist, not signature).

    Outcomes mutate the row in place: 2xx → ``sent`` (``delivered_at``
    set, ``attempts`` incremented); retryable failure (transport
    error, 429, 5xx) → ``retry_scheduled`` with the shared backoff
    (max 4 attempts); non-retryable or exhausted → terminal
    ``failed`` (``failed`` stays the terminal name here — no ``dead``
    for subscriber rows); inactive subscriber → ``failed`` with
    ``last_error``, no POST. Email rows are never touched. Safe to
    run every cycle and never raises. Returns rows processed.
    """
    now_utc = _as_utc(now if now is not None else datetime.now(UTC))
    try:
        due = (
            await db.scalars(
                select(SubscriberNotification)
                .join(
                    StatusSubscriber,
                    SubscriberNotification.subscriber_id == StatusSubscriber.id,
                )
                .where(
                    StatusSubscriber.channel == "webhook",
                    or_(
                        SubscriberNotification.status == "queued",
                        and_(
                            SubscriberNotification.status == "retry_scheduled",
                            SubscriberNotification.next_attempt_at.is_not(None),
                            SubscriberNotification.next_attempt_at <= now_utc,
                        ),
                    ),
                )
                .order_by(
                    SubscriberNotification.created_at, SubscriberNotification.id
                )
                .limit(limit)
            )
        ).all()
    except Exception as exc:  # noqa: BLE001 — the sweep must never raise
        logger.warning("subscriber webhook sweep query failed: %s", exc)
        return 0
    processed = 0
    for row in due:
        try:
            # Python-side due check too (naive/aware tolerance).
            if row.status == "retry_scheduled" and row.next_attempt_at is not None:
                if _as_utc(row.next_attempt_at) > now_utc:
                    continue
            subscriber = await db.get(StatusSubscriber, row.subscriber_id)
            if subscriber is None or subscriber.channel != "webhook":
                continue
            if not subscriber.is_active:
                row.status = "failed"
                row.last_error = "subscriber inactive"
                row.next_attempt_at = None
                processed += 1
                continue
            incident = await db.get(Incident, row.incident_id)
            if incident is None:
                row.status = "failed"
                row.last_error = "incident not found"
                row.next_attempt_at = None
                processed += 1
                continue
            org = await db.get(Organization, subscriber.org_id)
            event_type = row.event_type or "incident.opened"
            payload = {
                "event_type": event_type,
                "incident": await _public_incident_payload(db, incident),
                "status_page": org.slug if org is not None else None,
            }
            row.attempts = int(row.attempts or 0) + 1
            response_status: int | None = None
            error_message: str | None = None
            ssrf_blocked = False
            try:
                # Issue #62: subscriber endpoints are unauthenticated
                # input — pin to a validated public IP like webhooks.
                pinned_url, host_header, sni = await pin_http_url(
                    subscriber.endpoint
                )
                sub_headers = {
                    "X-PulseGrid-Event": event_type,
                    "X-PulseGrid-Source": "status-subscription",
                }
                if host_header is not None:
                    sub_headers["Host"] = host_header
                async with httpx.AsyncClient(timeout=10) as client:
                    resp = await client.post(
                        pinned_url,
                        json=payload,
                        headers=sub_headers,
                        extensions={"sni_hostname": sni} if sni else None,
                    )
                response_status = resp.status_code
                if not (200 <= resp.status_code < 300):
                    error_message = f"HTTP {resp.status_code}"
            except SSRFBlocked as exc:
                ssrf_blocked = True
                # Issue #89: the guard used to quote the destination it
                # refused ("invalid URL <url!r>") and ``last_error`` is
                # returned to every org member by the notification read
                # endpoint. It no longer does, but the summary is still
                # URL-stripped before it is stored (and, below, before it
                # is logged).
                error_message = f"SSRFBlocked: {strip_urls(str(exc))}"[:500]
            except httpx.HTTPError as exc:
                error_message = (
                    f"{type(exc).__name__}: {strip_urls(str(exc))}"[:500]
                )
            if response_status is not None and 200 <= response_status < 300:
                row.status = "sent"
                row.delivered_at = now_utc
                row.last_error = None
                row.next_attempt_at = None
                # Issue #89: identify the notification row, never the
                # endpoint — subscriber endpoints carry the capability
                # token the subscriber was mailed.
                logger.info(
                    "subscriber webhook %s -> %s (%s)",
                    row.id,
                    event_type,
                    response_status,
                )
            elif ssrf_blocked:
                # Terminal: retrying would re-aim at the blocked target.
                row.status = "failed"
                row.last_error = error_message
                row.next_attempt_at = None
                logger.warning(
                    "subscriber webhook %s blocked by SSRF guard (%s)",
                    row.id,
                    error_message,
                )
            elif is_retryable(response_status) and (
                row.attempts < SUBSCRIBER_WEBHOOK_MAX_ATTEMPTS
            ):
                row.status = "retry_scheduled"
                row.last_error = error_message
                row.next_attempt_at = now_utc + timedelta(
                    seconds=compute_backoff_seconds(row.attempts)
                )
                logger.warning(
                    "subscriber webhook %s retry scheduled (%s): %s",
                    row.id,
                    event_type,
                    error_message,
                )
            else:
                # Non-retryable or exhausted: `failed` is the terminal
                # name for subscriber rows (no `dead` here — see model).
                row.status = "failed"
                row.last_error = error_message
                row.next_attempt_at = None
                logger.warning(
                    "subscriber webhook %s failed (%s): %s",
                    row.id,
                    event_type,
                    error_message,
                )
            processed += 1
        except Exception as exc:  # noqa: BLE001 — never fail the sweep
            # Issue #89: this catch-all also sees the non-``HTTPError``
            # httpx exceptions (``InvalidURL`` is not an ``HTTPError``),
            # whose text can name the destination — so both the log line
            # and the member-facing ``last_error`` column are stripped.
            safe_error = strip_urls(str(exc))
            logger.warning(
                "subscriber webhook delivery %s failed: %s", row.id, safe_error
            )
            try:
                row.status = "failed"
                row.last_error = safe_error[:500]
                row.next_attempt_at = None
                processed += 1
            except Exception:  # noqa: BLE001
                await db.rollback()
    if processed:
        await db.commit()
    return processed


async def fan_out_incident_notifications(
    db, org_id: int, incident_ids: list[int], event_type: str = "incident.opened"
) -> None:
    """Queue one broadcast row per (active subscriber, incident) (V6.3).

    Called when a public incident opens (via ``dispatch_alerts``, the
    default ``event_type``) or a public incident update is posted
    (incidents router, ``event_type="incident.updated"``) — the row
    carries its fan-out event so the V14.3 webhook sweep keys purely
    off rows. Email rows are stamped sent/failed by
    ``_notify_status_subscribers``; webhook rows are delivered by
    ``deliver_subscriber_webhooks``. Commits itself; best-effort.
    """
    if not incident_ids:
        return
    subscriber_ids = (
        await db.scalars(
            select(StatusSubscriber.id).where(
                StatusSubscriber.org_id == org_id,
                StatusSubscriber.is_active.is_(True),
            )
        )
    ).all()
    if not subscriber_ids:
        return
    db.add_all(
        SubscriberNotification(
            subscriber_id=sid, incident_id=iid, event_type=event_type
        )
        for sid in subscriber_ids
        for iid in incident_ids
    )
    await db.commit()


async def _mark_subscriber_notifications(
    db, incident_ids: list[int], status_value: str
) -> None:
    """Stamp queued email-channel broadcast rows for these incidents (V6.3).

    Only rows still 'queued' on email subscribers are touched — webhook rows
    and anything already delivered are left alone.
    """
    if not incident_ids:
        return
    result = await db.execute(
        update(SubscriberNotification)
        .where(
            SubscriberNotification.incident_id.in_(incident_ids),
            SubscriberNotification.status == "queued",
            SubscriberNotification.subscriber_id.in_(
                select(StatusSubscriber.id).where(
                    StatusSubscriber.channel == "email"
                )
            ),
        )
        .values(status=status_value)
    )
    if result.rowcount:
        await db.commit()


async def _notify_status_subscribers(
    db, org_id: int, relevant: list[tuple[str, dict[str, Any]]]
) -> None:
    """Email active public status-page subscribers about incident events (V3.3).

    One email per event **per active email subscriber** of the org; uses the
    same SMTP plumbing (with log-only dev fallback) as email alert channels.
    Webhook subscribers are skipped here — their rows are delivered by the
    ``deliver_subscriber_webhooks`` sweep (V14.3) — and each incident stamps
    the queued email broadcast-log rows for that incident 'sent' (or
    'failed'). Best-effort — failures are logged, never raised.

    Issue #158: the sends are per recipient (``[email]``), never one batched
    message with a shared ``To:`` list. Public subscribers are unrelated
    third parties who never consented to each other's addresses, and
    ``_send_smtp_email`` puts its whole recipient list in ``To:`` — so a
    batched send disclosed every subscriber's address to all the others.
    Mirrors the maintenance-notice path (``_deliver_maintenance_notice``).
    Per-recipient sends also isolate failures: ``send_email_alert`` logs and
    swallows its own SMTP errors and returns False, so one unreachable
    mailbox costs that subscriber only, where the batched call lost the
    whole broadcast. The V6.3 stamp stays bulk/all-or-nothing per incident
    and is audit-only — the V14.3 sweep filters ``channel == 'webhook'``, so
    email rows are never retried from it and the stamp cannot suppress or
    duplicate a delivery.
    """
    subscribers = (
        await db.scalars(
            select(StatusSubscriber).where(
                StatusSubscriber.org_id == org_id,
                StatusSubscriber.is_active.is_(True),
            )
        )
    ).all()
    if not subscribers:
        return
    emails = sorted({s.endpoint for s in subscribers if s.channel == "email"})
    if not emails:
        return
    org = await db.get(Organization, org_id)
    suffix = f"\n\nView the status page: /status/{org.slug}" if org else ""
    for event_name, payload in relevant:
        subject, body = _alert_subject_and_body(event_name, payload)
        # Issue #158: one message per recipient — no shared To: header.
        sent = True
        for email in emails:
            if not await send_email_alert([email], subject, body + suffix):
                sent = False
        # V6.3: rows are only fanned out on open — stamp those, never a
        # later resolve event (it would clobber a 'failed' open row).
        if event_name != "incident.opened":
            continue
        incident_id = (payload.get("incident") or {}).get("id")
        if not isinstance(incident_id, int):
            continue
        await _mark_subscriber_notifications(
            db, [incident_id], "sent" if sent else "failed"
        )


async def is_alert_silenced(
    db, org_id: int, monitor_id: int | None, severity: str | None
) -> AlertSilence | None:
    """The active silence suppressing an alert right now, or None (V6.1).

    A silence matches when ``is_active``, its window covers ``now``
    (``starts_at <= now <= ends_at`` — inclusive, the maintenance-window
    convention), and both scope filters line up: a NULL ``monitor_id`` is
    org-wide (a set value matches only that monitor — alerts with no
    monitor, e.g. heartbeat incidents, match only org-wide silences), and
    a NULL ``match_severity`` covers every severity (a set value matches
    only that one). When several silences match, the lowest id wins.
    """
    now = datetime.now(UTC)
    stmt = select(AlertSilence).where(
        AlertSilence.org_id == org_id,
        AlertSilence.is_active.is_(True),
        AlertSilence.starts_at <= now,
        AlertSilence.ends_at >= now,
    )
    if monitor_id is None:
        stmt = stmt.where(AlertSilence.monitor_id.is_(None))
    else:
        stmt = stmt.where(
            or_(
                AlertSilence.monitor_id == monitor_id,
                AlertSilence.monitor_id.is_(None),
            )
        )
    if severity:
        stmt = stmt.where(
            or_(
                AlertSilence.match_severity == severity,
                AlertSilence.match_severity.is_(None),
            )
        )
    return await db.scalar(stmt.order_by(AlertSilence.id).limit(1))


async def _monitor_tags(db, org_id: int, incident: dict[str, Any]) -> list[str]:
    """The tags of an incident's monitor (issue #129), ``[]`` when it has none.

    A routing rule's ``match_tag`` must be "one of the payload's tags", but
    the ``monitor`` object inside an incident event carries only
    id/name/url/method — ``monitor_payload`` in :func:`_process_monitor` and
    ``_incident_target_payloads`` on the API paths both omit tags — so the
    tag filter cannot be evaluated from the payload alone. The Monitor row is
    re-read here, scoped to *org_id* as well as id: a monitor-less incident
    (a heartbeat or an inbound-ingest alert) and a monitor id belonging to
    another tenant both yield ``[]`` rather than somebody else's tag set.
    """
    monitor_id = (incident.get("monitor") or {}).get("id")
    if not isinstance(monitor_id, int):
        return []
    monitor = await db.scalar(
        select(Monitor).where(Monitor.id == monitor_id, Monitor.org_id == org_id)
    )
    return list(monitor.tags) if monitor is not None else []


async def _deliver_rule_target(
    rule: RoutingRule, event_name: str, payload: dict[str, Any]
) -> None:
    """Deliver one incident event to the destinations in a rule's ``target_config``.

    The destinations are whichever keys *actually* address somewhere, exactly
    as the model documents ``target_config`` (``{"emails": [...]}`` for email,
    ``{"webhook_url": ...}`` for a hook). ``target_channel`` is an
    unconstrained string on both the API and the dashboard, so it cannot
    select a sender — it is logged as metadata only. A webhook target
    receives the *same* event body an outbound webhook endpoint would,
    unsigned: a routing rule carries no signing secret.

    Every usable destination gets the event exactly once, so a rule holding
    both an ``emails`` list and a ``webhook_url`` sends both rather than
    silently dropping one (an unrouted page is worse than a duplicated one).

    Issue #87/#89: ``target_config`` holds a webhook capability URL and an
    email list, so every log line here names the rule by **id** and never
    quotes a destination; :func:`_post_json_alert` already pins the URL to a
    validated public IP (#62) and logs only the label and the exception type.

    A rule whose config addresses nothing (``{}``, a non-string URL, an empty
    or non-string recipient list, or stored JSON that degraded to ``{}``) is
    skipped with a warning — nothing is sent and nothing is raised.
    """
    config = rule.target_config  # defensive property: {} on NULL/invalid JSON
    sent_to = 0
    emails = config.get("emails")
    if isinstance(emails, list):
        addrs = [addr for addr in emails if isinstance(addr, str) and addr.strip()]
        if addrs:
            subject, body = _alert_subject_and_body(event_name, payload)
            sent = await send_email_alert(addrs, subject, body)
            sent_to += 1
            logger.info(
                "routing rule %s (%s) -> email %s: %s",
                rule.id,
                rule.target_channel,
                event_name,
                "sent" if sent else "failed",
            )
    url = config.get("webhook_url")
    if isinstance(url, str) and url.strip():
        response_status = await _post_json_alert(url, payload, "routing-rule")
        sent_to += 1
        logger.info(
            "routing rule %s (%s) -> webhook %s: %s",
            rule.id,
            rule.target_channel,
            event_name,
            "delivered"
            if response_status is not None and 200 <= response_status < 300
            else "failed",
        )
    if not sent_to:
        logger.warning(
            "routing rule %s has no usable target_config — skipped", rule.id
        )


async def _dispatch_routing_rules(
    db, org_id: int, delivered: list[tuple[str, dict[str, Any]]]
) -> None:
    """Issue #129: deliver each event to the routing rules that fire for it.

    The org's rules are fetched once per dispatch and matched per event in
    Python (an org's routing table is small), so the priority order the route
    simulator reports is the order the deliveries actually happen in.
    Best-effort: a fault on one rule is logged and the remaining rules still
    run, and nothing here raises into :func:`dispatch_alerts`.
    """
    if not delivered:
        return
    rules = await org_rules(db, org_id)
    if not rules:
        return
    for event_name, payload in delivered:
        incident = payload.get("incident") or {}
        firing = rules_firing(
            rules,
            incident.get("severity"),
            await _monitor_tags(db, org_id, incident),
        )
        for rule in firing:
            try:
                await _deliver_rule_target(rule, event_name, payload)
            except Exception as exc:  # noqa: BLE001 — one bad rule target
                # #89: an exception string can embed the destination, so the
                # logged summary is URL-stripped (type + reason stay).
                logger.warning(
                    "routing rule %s delivery failed (%s): %s",
                    rule.id,
                    event_name,
                    strip_urls(f"{type(exc).__name__}: {exc}"),
                )


async def dispatch_alerts(db, org_id: int, events: CheckEvents) -> None:
    """Deliver incident open/resolve events to the org's active alert channels,
    its notification routing rules, and public status-page subscribers (V3.3).

    V6.1: events matched by an active :class:`AlertSilence` are dropped —
    the silence's ``suppressed_count`` is incremented instead of notifying
    anyone (channels, routing rules *and* subscribers).

    Issue #129: the org's routing rules are matched against each surviving
    event and their ``target_config`` destinations notified. That is
    **additive, never a gate** — the AlertChannel fan-out below stays
    unconditional (see the call site).

    Best-effort: any channel/subscriber/rule failure is logged and skipped,
    never raised.
    """
    try:
        relevant = [
            (name, payload)
            for name, payload in events.webhook_events
            if name in ALERT_EVENTS
        ]
        if not relevant:
            return
        # V6.1: drop silenced events before any notification goes out.
        delivered: list[tuple[str, dict[str, Any]]] = []
        suppressed_any = False
        for event_name, payload in relevant:
            incident = payload.get("incident") or {}
            monitor = incident.get("monitor") or {}
            monitor_id = monitor.get("id")
            monitor_id = monitor_id if isinstance(monitor_id, int) else None
            silence = await is_alert_silenced(
                db, org_id, monitor_id, incident.get("severity")
            )
            if silence is None:
                delivered.append((event_name, payload))
                continue
            suppressed_any = True
            silence.suppressed_count += 1
            db.add(silence)
            logger.info(
                "alert %s suppressed by silence %r (org %s)",
                event_name,
                silence.name,
                org_id,
            )
        if suppressed_any:
            # Callers commit before dispatching (routers) or hand us a fresh
            # session (worker) — this only persists the suppressed_count bumps.
            await db.commit()
        if not delivered:
            return
        # V6.3: queue broadcast rows for active subscribers before delivery.
        # Only incident.opened fans out (public incident *updates* are fanned
        # out by the incidents router). Silenced events never reach here, so
        # suppressed incidents get no rows — matching the notify behaviour.
        opened_ids: list[int] = []
        for event_name, payload in delivered:
            if event_name != "incident.opened":
                continue
            incident_id = (payload.get("incident") or {}).get("id")
            if isinstance(incident_id, int):
                opened_ids.append(incident_id)
        if opened_ids:
            try:
                await fan_out_incident_notifications(db, org_id, opened_ids)
            except Exception as exc:  # noqa: BLE001 — fan-out never blocks alerts
                logger.warning(
                    "subscriber fan-out error (org %s): %s", org_id, exc
                )
        try:
            await _notify_status_subscribers(db, org_id, delivered)
        except Exception as exc:  # noqa: BLE001 — subscribers never block alerts
            logger.warning(
                "status subscriber notify error (org %s): %s", org_id, exc
            )
        # Issue #129: routing rules were a contract no dispatch path read —
        # the simulator reported which rules "would fire" while every incident
        # went to every active AlertChannel and a rule's `target_config`
        # destinations received nothing at all. Notify the targets of the
        # rules that fire for this incident.
        #
        # Additive by design, never a gate: the AlertChannel fan-out below
        # stays unconditional, so an org with no rules — or only
        # non-matching ones — keeps exactly today's delivery. Gating the
        # channels on rule matches would turn "no rule fired" into a silently
        # dropped page, and a missed page in an uptime monitor is worse than
        # the over-delivery this closes (`channel_active_now` fails open for
        # the same reason). Silences above still apply — only events that
        # survived them reach here, so a silenced incident is never
        # rule-routed either.
        try:
            await _dispatch_routing_rules(db, org_id, delivered)
        except Exception as exc:  # noqa: BLE001 — rules never block alerts
            logger.warning(
                "routing rule dispatch error (org %s): %s", org_id, exc
            )
        channels = (
            await db.scalars(
                select(AlertChannel).where(
                    AlertChannel.org_id == org_id,
                    AlertChannel.is_active.is_(True),
                )
            )
        ).all()
        if not channels:
            return
        for event_name, payload in delivered:
            subject, body = _alert_subject_and_body(event_name, payload)
            # V14.2: every send goes through the ledger helper. Silences
            # above already filtered `delivered`, so silenced events create
            # no ledger rows. Invalid channel configs keep the old skip
            # behaviour inside the helper (no row, nothing sent). Routing
            # rules (#129) are additive and never gate this fan-out, so
            # every active channel still receives every non-silenced event.
            # V15.3: per-channel active hours gate inside the helper
            # the same way (outside its windows = no row, nothing sent).
            raw_incident_id = (payload.get("incident") or {}).get("id")
            event_incident_id = (
                raw_incident_id if isinstance(raw_incident_id, int) else None
            )
            for channel in channels:
                try:
                    if channel.type == "slack":
                        await deliver_alert_notification(
                            db,
                            channel,
                            event_name,
                            build_slack_payload(event_name, payload),
                            incident_id=event_incident_id,
                        )
                    elif channel.type == "email":
                        await deliver_alert_notification(
                            db,
                            channel,
                            event_name,
                            {"subject": subject, "body": body},
                            incident_id=event_incident_id,
                        )
                    elif channel.type in ("telegram", "discord", "teams"):
                        # V15.2: the plain-text Slack body is the shared
                        # message text; the ledger helper shapes it per
                        # service and keeps secrets out of the ledger.
                        await deliver_alert_notification(
                            db,
                            channel,
                            event_name,
                            build_slack_payload(event_name, payload),
                            incident_id=event_incident_id,
                        )
                    elif channel.type in ("pagerduty", "opsgenie", "sms", "webpush"):
                        # Native incident systems (+ SMS / Web Push): same
                        # shared text shape; the ledger helper derives the
                        # stable dedup key / alias (or the recipient /
                        # subscription fan-out) and shapes the vendor
                        # payload at send time.
                        await deliver_alert_notification(
                            db,
                            channel,
                            event_name,
                            build_slack_payload(event_name, payload),
                            incident_id=event_incident_id,
                        )
                except Exception as exc:  # noqa: BLE001 — one bad channel
                    logger.warning(
                        "alert dispatch failed (channel %s, %s): %s",
                        channel.id,
                        event_name,
                        exc,
                    )
    except Exception as exc:  # noqa: BLE001 — dispatch must never break checks
        logger.warning("alert dispatch error (org %s): %s", org_id, exc)


# --- V4.1: heartbeat / cron-job monitoring -------------------------------------


def heartbeat_is_overdue(heartbeat: Heartbeat, now: datetime) -> bool:
    """True when the heartbeat missed its expected check-in window.

    The baseline is the last ping, or ``created_at`` for a heartbeat that
    has never pinged (a cron job that never fired since creation is missed
    too). Naive timestamps are treated as UTC (SQLite returns naive UTC).
    """
    baseline = heartbeat.last_ping_at or heartbeat.created_at
    if baseline is None:
        return False
    if baseline.tzinfo is None:
        baseline = baseline.replace(tzinfo=UTC)
    deadline = baseline + timedelta(
        seconds=heartbeat.expected_interval_seconds + heartbeat.grace_seconds
    )
    return deadline < now


def heartbeat_incident_title(heartbeat: Heartbeat) -> str:
    """Stable title so repeated scans dedupe against the same incident."""
    return f"{heartbeat.name} missed its check-in"


async def _org_wide_maintenance_active(db, org_id: int) -> bool:
    """True when an active org-wide maintenance window covers the org (V4.1).

    Only org-wide windows (``monitor_id`` NULL) apply — window rows target
    monitors by FK and cannot reference heartbeats.
    """
    now = datetime.now(UTC)
    window_id = await db.scalar(
        select(MaintenanceWindow.id)
        .where(
            MaintenanceWindow.org_id == org_id,
            MaintenanceWindow.monitor_id.is_(None),
            MaintenanceWindow.starts_at <= now,
            MaintenanceWindow.ends_at >= now,
        )
        .limit(1)
    )
    return window_id is not None


# --- Issue #202: SQL-side due-ness selection --------------------------------------
#
# Every cycle used to hydrate EVERY active monitor / heartbeat / workflow —
# including heavy columns (``Monitor.request_headers_json``,
# ``Monitor.request_body``, ``SyntheticWorkflow.steps_json``) — and then
# discard most rows in Python. The helpers below push the due-ness
# decision into the query so a cycle only loads rows that are actually
# due. The Python predicates (:func:`monitor_is_due`,
# :func:`workflow_is_due`, :func:`heartbeat_is_overdue`) stay the single
# source of truth for "due" — they are shared with the probe-agent
# polling endpoint — and are re-applied to whatever SQL returns.
#
# Why case-splitting instead of per-row timestamp SQL: SQLite has no
# interval type, ``datetime()`` with modifiers truncates fractional
# seconds, and ``julianday`` arithmetic flips exact boundary ties
# (measured on this schema: 76% of exact ties diverge — under-selecting
# a due row would be a missed check). Instead the DISTINCT interval
# values are read first (a cheap projection over the same candidate set)
# and the comparison is case-split into one BOUND cutoff per distinct
# interval, computed in Python with the very same ``timedelta``
# arithmetic the predicates use. Only pure comparisons and bound
# datetime parameters reach the database: lexicographic TEXT order on
# SQLite's fixed-width storage, native ``timestamptz`` on PostgreSQL.
#
# Two accepted, bounded imprecisions:
#
# * ``SELECT DISTINCT`` can return a stale interval set if an interval
#   edit commits between the two queries (a sub-millisecond window).
#   Such a row is then missed for at most one cycle and is picked up by
#   the next sweep, when the DISTINCT set contains its new value. The
#   old code loaded every row instead, so this is strictly better.
# * SQLite stores ``server_default`` timestamps second-truncated while
#   ORM writes keep microseconds, so mixed-width TEXT comparisons can
#   over-select at an exact tie (a 19-char value is a prefix of, and
#   sorts before, the 26-char bound at the same instant). Each helper
#   re-applies the authoritative Python predicate, turning "superset
#   SQL" into "exactly the due rows" — never skipping one.


def _interval_cutoff_clause(now: datetime, last_col, interval_col, interval_values):
    """SQL clause for never-run-or-interval-elapsed rows (issue #202).

    Equivalent, row by row, to ``last_col IS NULL OR last_col <= now -
    interval_col seconds`` — the due condition shared by
    :func:`monitor_is_due` and :func:`workflow_is_due` — case-split over
    *interval_values* (the DISTINCT interval values of the candidate set)
    so every branch compares against a Python-computed cutoff. With no
    values the clause degenerates to ``last_col IS NULL``, which is only
    reachable when the candidate set is empty. See the section banner for
    the dialect analysis.
    """
    return or_(
        last_col.is_(None),
        *(
            and_(interval_col == value, last_col <= now - timedelta(seconds=value))
            for value in interval_values
        ),
    )


async def _overdue_heartbeats(db, now: datetime) -> list[Heartbeat]:
    """Active heartbeats overdue at *now*, selected in SQL (issue #202).

    Mirrors :func:`heartbeat_is_overdue`: baseline ``last_ping_at``
    falling back to ``created_at``, strict ``deadline < now``. The
    baseline is ``coalesce``'d in SQL and the comparison is case-split
    over the DISTINCT ``(expected_interval_seconds, grace_seconds)``
    pairs with Python-computed cutoffs (see the section banner). A NULL
    baseline yields NULL in SQL and is not selected, matching the
    predicate's ``False``. The Python predicate is re-applied to the
    returned rows so a mixed-width TEXT tie on SQLite cannot leak an
    early incident.
    """
    candidate = Heartbeat.is_active.is_(True)
    # ``db.execute`` rather than ``db.scalars``: scalars() would collapse the
    # two-column projection to its first column.
    pair_result = await db.execute(
        select(Heartbeat.expected_interval_seconds, Heartbeat.grace_seconds)
        .where(candidate)
        .distinct()
    )
    pairs = [(row[0], row[1]) for row in pair_result.all()]
    baseline = func.coalesce(Heartbeat.last_ping_at, Heartbeat.created_at)
    branches = [
        and_(
            Heartbeat.expected_interval_seconds == expected,
            Heartbeat.grace_seconds == grace,
            baseline < now - timedelta(seconds=expected + grace),
        )
        for expected, grace in pairs
    ]
    overdue_where = or_(*branches) if branches else false()
    heartbeats = (
        await db.scalars(select(Heartbeat).where(candidate, overdue_where))
    ).all()
    return [hb for hb in heartbeats if heartbeat_is_overdue(hb, now)]


async def _due_workflows(db, now: datetime) -> list[SyntheticWorkflow]:
    """Active synthetic workflows due at *now*, selected in SQL (issue #202).

    Mirrors :func:`workflow_is_due` via :func:`_interval_cutoff_clause`
    over the DISTINCT ``interval_seconds`` values of the active set; the
    Python predicate is re-applied to the returned rows.
    """
    candidate = SyntheticWorkflow.is_active.is_(True)
    intervals = (
        await db.scalars(
            select(SyntheticWorkflow.interval_seconds).where(candidate).distinct()
        )
    ).all()
    workflows = (
        await db.scalars(
            select(SyntheticWorkflow).where(
                candidate,
                _interval_cutoff_clause(
                    now,
                    SyntheticWorkflow.last_run_at,
                    SyntheticWorkflow.interval_seconds,
                    intervals,
                ),
            )
        )
    ).all()
    return [w for w in workflows if workflow_is_due(w, now)]


async def claim_monitor(
    db,
    monitor_id: int,
    *,
    worker_id: str,
    token: str,
    lease_seconds: int,
    now: datetime,
) -> bool:
    """Atomically claim *monitor_id* for one check execution.

    A single conditional UPDATE — dialect-portable, no Redis, no row
    lock held across I/O: exactly one replica wins (``rowcount == 1``);
    the loser gets ``rowcount == 0`` and skips without probing. The
    ``is_active`` / ``probe_agent_id`` predicates are re-checked inside
    the UPDATE to close the race where a monitor was deactivated or
    agent-assigned between the due scan and the claim. An expired lease
    may be taken over by any replica — that is the crash-recovery path.
    The caller commits immediately, before any network I/O.
    """
    result = await db.execute(
        update(Monitor)
        .where(
            Monitor.id == monitor_id,
            Monitor.is_active.is_(True),
            Monitor.probe_agent_id.is_(None),
            or_(
                Monitor.claim_token.is_(None),
                Monitor.claim_expires_at <= now,
            ),
        )
        .values(
            claim_token=token,
            claim_worker_id=worker_id,
            claim_expires_at=now + timedelta(seconds=lease_seconds),
        )
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    return result.rowcount == 1


async def release_monitor_claim(db, monitor_id: int, token: str) -> None:
    """Release a monitor claim only if *token* still owns it.

    Conditional on the token, so releasing after a successful apply
    (which already cleared the claim in the same transaction) or after
    a peer took over is a harmless no-op. Idempotent by construction.
    """
    await db.execute(
        update(Monitor)
        .where(Monitor.id == monitor_id, Monitor.claim_token == token)
        .values(claim_token=None, claim_worker_id=None, claim_expires_at=None)
        .execution_options(synchronize_session=False)
    )
    await db.commit()


async def claim_sweep(
    db,
    name: str,
    *,
    worker_id: str,
    token: str,
    lease_seconds: int,
    now: datetime,
) -> bool:
    """Claim the single-flight lease for sweep *name*.

    UPDATE-first: an existing row whose lease has expired (or that was
    never held) is reclaimed in place. If no row matches, INSERT; a
    unique-name ``IntegrityError`` means a peer created the row first,
    so roll back and report ``False`` — never raise into the cycle.
    """
    result = await db.execute(
        update(WorkerLease)
        .where(
            WorkerLease.name == name,
            or_(
                WorkerLease.expires_at.is_(None),
                WorkerLease.expires_at <= now,
            ),
        )
        .values(
            holder_token=token,
            worker_id=worker_id,
            acquired_at=now,
            expires_at=now + timedelta(seconds=lease_seconds),
        )
        .execution_options(synchronize_session=False)
    )
    if result.rowcount == 1:
        await db.commit()
        return True
    await db.rollback()
    try:
        db.add(
            WorkerLease(
                name=name,
                holder_token=token,
                worker_id=worker_id,
                acquired_at=now,
                expires_at=now + timedelta(seconds=lease_seconds),
            )
        )
        await db.commit()
    except IntegrityError:
        await db.rollback()
        return False
    return True


async def release_sweep(db, name: str, token: str) -> None:
    """Expire sweep *name*'s lease immediately, only if *token* holds it.

    Expiring rather than deleting keeps the next claimant on the uniform
    UPDATE path. A release after a takeover is a harmless no-op.
    """
    await db.execute(
        update(WorkerLease)
        .where(WorkerLease.name == name, WorkerLease.holder_token == token)
        .values(expires_at=datetime.now(UTC))
        .execution_options(synchronize_session=False)
    )
    await db.commit()


@contextlib.asynccontextmanager
async def _single_flight(name: str, worker_id: str):
    """Yield True when this replica holds sweep *name*'s lease.

    Claim and release run in short sessions so the lease is never held
    across an open transaction. When ``worker_single_flight_enabled`` is
    False, sweeps run ungated (single-worker behaviour).
    """
    if not settings.worker_single_flight_enabled:
        yield True
        return
    token = uuid.uuid4().hex
    async with AsyncSessionLocal() as db:
        claimed = await claim_sweep(
            db,
            name,
            worker_id=worker_id,
            token=token,
            lease_seconds=settings.worker_single_flight_lease_seconds,
            now=datetime.now(UTC),
        )
    if not claimed:
        yield False
        return
    try:
        yield True
    finally:
        async with AsyncSessionLocal() as db:
            await release_sweep(db, name, token)


async def _due_cloud_monitors(db, now: datetime) -> list[Monitor]:
    """Active, agent-unassigned monitors due at *now*, selected in SQL.

    Mirrors :func:`cloud_monitor_is_due`: the candidate set excludes
    probe-agent-assigned monitors (their agent polls and executes them),
    due-ness is case-split over the DISTINCT ``interval_seconds`` values
    with Python-computed cutoffs, and the Python predicate is re-applied
    to the returned rows.
    """
    candidate = and_(
        Monitor.is_active.is_(True),
        Monitor.probe_agent_id.is_(None),
    )
    intervals = (
        await db.scalars(
            select(Monitor.interval_seconds).where(candidate).distinct()
        )
    ).all()
    monitors = (
        await db.scalars(
            select(Monitor).where(
                candidate,
                _interval_cutoff_clause(
                    now, Monitor.last_checked_at, Monitor.interval_seconds, intervals
                ),
            )
        )
    ).all()
    return [m for m in monitors if cloud_monitor_is_due(m, now)]


async def check_heartbeats(db) -> list[tuple[int, CheckEvents]]:
    """Scan active heartbeats for missed check-ins (V4.1).

    Marks overdue heartbeats ``down`` and opens one incident per heartbeat
    (deduped on the open incident). While an active org-wide maintenance
    window covers the org, the state still flips to ``down`` but the
    incident lifecycle and derived alerts are suppressed — mirroring the
    monitor path. A scan that finds the heartbeat already ``down`` inside
    such a window is silent: no incident is ever created there, so the
    open-incident dedupe cannot cover it and repeat cycles would otherwise
    re-emit ``heartbeat.down`` for the whole window (issue #121). A check-in
    that lands mid-scan is never clobbered: the transition is re-derived from
    the row's current state and written conditionally (issue #284). Returns
    ``(org_id, events)`` per org with activity and commits; callers dispatch
    webhooks/alerts/live events in fresh sessions like ``_process_monitor``.
    """
    now = datetime.now(UTC)
    overdue = await _overdue_heartbeats(db, now)
    results: list[tuple[int, CheckEvents]] = []
    for heartbeat in overdue:
        open_incident_id = await db.scalar(
            select(Incident.id).where(
                Incident.heartbeat_id == heartbeat.id,
                Incident.status != "resolved",
            )
        )
        if open_incident_id is not None:
            continue  # already down with an open incident — don't duplicate
        maintenance_active = await _org_wide_maintenance_active(db, heartbeat.org_id)
        if maintenance_active and heartbeat.status == "down":
            # Issue #121: a repeat scan inside an active org-wide maintenance
            # window. Maintenance suppresses incident creation, so the
            # open-incident dedupe above can never fire here, and
            # ``heartbeat_is_overdue`` keeps returning True for the whole
            # window (neither ``last_ping_at`` nor the interval changes).
            # Without this guard every cycle re-pushed ``heartbeat.down`` to
            # the live stream. The state is already ``down`` and no incident
            # is owed, so there is nothing to report — skip the cycle exactly
            # like the dedupe above does.
            continue
        # Issue #284: the ping endpoint (``heartbeat_ping``) is an independent
        # writer of this row — a different process, a different session,
        # committing ``last_ping_at``/``status='up'`` and auto-resolving the
        # open incident. ``_overdue_heartbeats`` loaded this object at
        # selection time, so by now a ping may have landed and this in-memory
        # copy is stale. Assigning ``status`` on it and letting the scan's
        # single end-of-loop commit flush emits the column-scoped
        # ``UPDATE heartbeats SET status='down' WHERE heartbeats.id = ?``
        # captured in the issue: SQLAlchemy writes only the attributes whose
        # in-memory value differs from the loaded snapshot, so the ping's
        # fresh ``last_ping_at`` survives while its ``status='up'`` is
        # clobbered — and the dedupe above has already been defeated by the
        # ping's auto-resolve, so a second incident opens. Heartbeats are the
        # first row in this repo written by two processes; #82's ``monitor``
        # lock has no analogue here (that path only re-writes freshly
        # computed aggregates), so this establishes the pattern.
        #
        # The transition is therefore re-derived from the row's CURRENT state
        # and made conditional in SQL, in two layers:
        #
        # 1. re-read the baseline and interval columns and recompute the
        #    deadline with the same arithmetic ``heartbeat_is_overdue`` uses.
        #    A projection rather than the entity, because the identity map
        #    still holds the stale copy; a ping that moved the baseline past
        #    the deadline drops the row here, before any event is emitted.
        # 2. write ``status`` through a conditional UPDATE whose WHERE
        #    carries the same ``coalesce(last_ping_at, created_at) < cutoff``
        #    bound ``_overdue_heartbeats`` selects on, so the database
        #    re-evaluates due-ness against the latest committed row at write
        #    time. A ping landing between (1) and the write makes it match
        #    zero rows and the row is dropped — closing that residual window
        #    atomically on every engine instead of relying on a read that can
        #    itself race.
        #
        # The cutoff is computed in Python and bound as a parameter, never
        # compared as ``last_ping_at == <snapshot>``: SQLite stores these
        # datetimes as fixed-width TEXT, and the section banner above
        # (issue #202) documents why equality/tie comparisons and SQL interval
        # arithmetic are unsafe there. ``synchronize_session=False`` keeps the
        # Core write out of the identity map, and the stale in-memory
        # ``status`` is deliberately left alone — re-dirtying it would re-emit
        # exactly the unconditional ``UPDATE ... SET status`` that caused the
        # clobber. Nothing reads ``heartbeat.status`` below this point (the
        # payloads carry id/name only) and the caller runs each scan in its
        # own per-cycle session, so the copy is never observed afterwards.
        #
        # Placement: the gate sits AFTER the #121 guard on purpose. That guard
        # reads the stale ``status``, but a landed ping always writes
        # ``'up'``, so the only divergent case is ``status=='down'`` inside a
        # maintenance window, where the guard's ``continue`` and this gate's
        # zero-row skip leave the same state. Gating first would take the row's
        # write lock on every suppressed cycle of a maintenance window,
        # widening the window in which a concurrent ping blocks — the
        # unfixed code already holds it from its first flush, so the gate must
        # not start earlier than the transition it guards.
        current = (
            await db.execute(
                select(
                    Heartbeat.last_ping_at,
                    Heartbeat.created_at,
                    Heartbeat.expected_interval_seconds,
                    Heartbeat.grace_seconds,
                ).where(Heartbeat.id == heartbeat.id)
            )
        ).first()
        baseline = (current[0] or current[1]) if current is not None else None
        if baseline is None:
            # Deleted mid-scan (both timestamps NULL): nothing to mark down.
            continue
        if baseline.tzinfo is None:
            baseline = baseline.replace(tzinfo=UTC)
        span = timedelta(seconds=current[2] + current[3])
        if not baseline + span < now:
            # Mirrors ``heartbeat_is_overdue`` against the re-read baseline.
            logger.debug(
                "heartbeat %s: recovered before the transition (ping race) — skipping",
                heartbeat.id,
            )
            continue  # a ping landed after selection — no outage to report
        applied = await db.execute(
            update(Heartbeat)
            .where(
                Heartbeat.id == heartbeat.id,
                # The selection's own predicate (``_overdue_heartbeats``):
                # ``coalesce(last_ping_at, created_at) < now - span``, cutoff
                # computed in Python and bound. The database decides from the
                # latest committed row, not from anything this transaction saw.
                func.coalesce(Heartbeat.last_ping_at, Heartbeat.created_at) < now - span,
            )
            .values(status="down")
            .execution_options(synchronize_session=False)
        )
        if applied.rowcount == 0:
            # A ping committed between the re-read and the write. The row is
            # no longer overdue, so the incident and every derived event below
            # would be false.
            continue
        heartbeat_payload = {"id": heartbeat.id, "name": heartbeat.name}
        events = CheckEvents()
        events.live_events.append(
            (
                "heartbeat.down",
                {
                    "event": "heartbeat.down",
                    "heartbeat": heartbeat_payload,
                    "timestamp": now.isoformat(),
                },
            )
        )
        if not maintenance_active:
            incident = Incident(
                org_id=heartbeat.org_id,
                heartbeat_id=heartbeat.id,
                title=heartbeat_incident_title(heartbeat),
                severity="major",
                status="investigating",
                started_at=now,
            )
            db.add(incident)
            await db.flush()
            # V11.2: fingerprint + cluster upsert (same transaction).
            await record_incident_recurrence(db, heartbeat.org_id, incident)
            db.add(
                IncidentUpdate(
                    incident_id=incident.id,
                    message=(
                        "Missed check-in window: expected a ping every "
                        f"{heartbeat.expected_interval_seconds}s "
                        f"(+{heartbeat.grace_seconds}s grace)."
                    ),
                    status="investigating",
                )
            )
            opened: WorkerEvent = (
                "incident.opened",
                {
                    "event": "incident.opened",
                    "incident": {
                        "id": incident.id,
                        "title": incident.title,
                        "severity": incident.severity,
                        "status": incident.status,
                        "monitor": None,
                        "heartbeat": heartbeat_payload,
                    },
                    "timestamp": now.isoformat(),
                },
            )
            events.webhook_events.append(opened)
            events.live_events.append(opened)
            # V5.3: dedicated webhook event for the missed check-in itself.
            # Webhook-only — the dashboard live stream consumes heartbeat.down.
            events.webhook_events.append(
                (
                    "heartbeat.missed",
                    {
                        "event": "heartbeat.missed",
                        "heartbeat": heartbeat_payload,
                        "timestamp": now.isoformat(),
                    },
                )
            )
        results.append((heartbeat.org_id, events))
    if results:
        await db.commit()
    return results


# --- V4.2: on-call escalation policies -----------------------------------------


def _as_utc(value: datetime) -> datetime:
    """Treat naive timestamps as UTC (SQLite returns naive UTC)."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def next_escalation_step(
    steps: list[EscalationStep], current_step: int
) -> EscalationStep | None:
    """Lowest-ordered step above *current_step*, or None when exhausted."""
    candidates = [s for s in steps if s.step_order > current_step]
    return min(candidates, key=lambda s: s.step_order) if candidates else None


def escalation_step_due(
    incident: Incident, step: EscalationStep, now: datetime
) -> bool:
    """True when *step* may fire for *incident* at *now*.

    The first step is measured from ``started_at``; later steps from
    ``last_escalated_at`` (when the previous step fired).
    """
    if step.step_order <= incident.current_escalation_step:
        return False
    baseline = (
        incident.started_at
        if incident.current_escalation_step == 0
        else incident.last_escalated_at
    )
    if baseline is None:
        return False
    return _as_utc(baseline) + timedelta(minutes=step.delay_minutes) <= now


async def _send_channel_message(
    db,
    channel: AlertChannel,
    subject: str,
    body: str,
    incident_id: int | None = None,
) -> None:
    """Deliver one escalation message through a single channel (V14.2).

    Shares :func:`deliver_alert_notification` without distortion — the
    escalation subject/body map onto the helper's slack ``{"text": ...}``
    / email ``{subject, body}`` payloads exactly as the old direct
    ``send_slack_alert``/``send_email_alert`` calls sent them, so
    escalation-step notifications are ledgered and retried like
    incident alerts. Telegram/Discord/Teams (V15.2) ride the slack
    ``{"text": ...}`` shape. Best-effort: never raises into the sweep.
    """
    try:
        if channel.type == "slack":
            await deliver_alert_notification(
                db,
                channel,
                "incident.escalated",
                {"text": body},
                incident_id=incident_id,
            )
        elif channel.type == "email":
            await deliver_alert_notification(
                db,
                channel,
                "incident.escalated",
                {"subject": subject, "body": body},
                incident_id=incident_id,
            )
        elif channel.type in ("telegram", "discord", "teams"):
            # V15.2: escalation text rides the same {"text": ...}
            # payload shape as Slack through the ledger helper.
            await deliver_alert_notification(
                db,
                channel,
                "incident.escalated",
                {"text": body},
                incident_id=incident_id,
            )
        elif channel.type in ("pagerduty", "opsgenie", "sms", "webpush"):
            # Escalation re-fires a trigger with the incident's stable
            # dedup key / alias, so PagerDuty dedupes and Opsgenie
            # matches instead of creating a duplicate incident; SMS
            # fans out to every recipient with the rendered body and
            # Web Push fans out to every org subscription.
            await deliver_alert_notification(
                db,
                channel,
                "incident.escalated",
                {"text": body},
                incident_id=incident_id,
            )
    except Exception as exc:  # noqa: BLE001 — one bad channel never blocks
        logger.warning(
            "escalation alert delivery failed (channel %s): %s", channel.id, exc
        )


async def _escalation_suppression(
    db, incident: Incident, monitor: Monitor
) -> tuple[str | None, AlertSilence | None]:
    """The suppression holding *incident*'s escalation step, or ``(None, None)``.

    Issue #152: the V4.2 escalation sweep paged straight through the three
    suppression mechanisms the rest of the worker honours — an active
    :class:`AlertSilence` (:func:`is_alert_silenced`, previously consulted
    only by :func:`dispatch_alerts`), an active maintenance window
    (:func:`_maintenance_suppresses`, previously only by
    :func:`apply_check_results`), and the V12.2 dependency collateral rule.

    Issue #292: the dependency leg evaluates the monitor's CURRENT upstream
    state (:func:`_down_dependencies`) rather than trusting the one-shot
    ``Incident.suppressed_by_dependency`` stamp. The stamp records *why* the
    incident opened, not that the monitor is *still* collateral; reading it
    here held an incident forever after its upstream recovered — and since
    the initial alert was suppressed at creation, the escalation page was
    the incident's only remaining notification. The stamp keeps its
    creation-time meaning for the dispatch/webhook/remediation legs; the
    escalation hold is now time-bounded like its silence and maintenance
    siblings (one extra indexed lookup per due step).

    Returns ``(reason, silence)``: *reason* names the holding mechanism
    (``"silence"`` / ``"maintenance"`` / ``"dependency"``) and *silence* is
    the matched row whose ``suppressed_count`` the caller bumps, exactly as
    :func:`dispatch_alerts` does; it is ``None`` for the other two reasons.
    ``(None, None)`` means "not suppressed — page it".

    **Fail-open by contract.** This is an alerting path, so a check that
    raises is logged and treated as *not* suppressed and the page still goes
    out. An incident is held only when a check positively proves it is
    suppressed: under-delivery is a missed page, which is worse than the
    over-delivery a wrongly-paged incident costs.
    """
    try:
        silence = await is_alert_silenced(
            db, incident.org_id, monitor.id, incident.severity
        )
        if silence is not None:
            return "silence", silence
        if await _maintenance_suppresses(db, monitor):
            return "maintenance", None
        # Issue #292: the stamp records why the incident OPENED, not that
        # the monitor is still collateral. Ask current state instead — one
        # extra indexed lookup per due step, exactly like the silence and
        # maintenance legs above — so a recovered upstream releases the hold
        # instead of leaving a still-down monitor permanently un-paged.
        if await _down_dependencies(db, monitor):
            return "dependency", None
    except Exception as exc:  # noqa: BLE001 — fail open, never drop a page
        logger.warning(
            "escalation suppression check failed (incident %s) — paging anyway: %s",
            incident.id,
            exc,
        )
    return None, None


async def escalate_incidents(db) -> list[tuple[int, CheckEvents]]:
    """Advance escalation policies for open, unacknowledged incidents (V4.2).

    For every incident whose monitor is bound to an :class:`EscalationPolicy`
    and that is still open and unacknowledged, fire the next policy step
    whose ``delay_minutes`` have elapsed (first step measured from
    ``started_at``, later steps from ``last_escalated_at``), notify that
    step's alert channel, bump ``current_escalation_step`` /
    ``last_escalated_at`` and log an internal IncidentUpdate. Acknowledging
    an incident halts its escalation. One step per incident per sweep;
    returns ``(org_id, events)`` per escalation for live-event dispatch.

    Issue #152: a step whose incident is silenced, inside an active
    maintenance window, or whose monitor currently has a down upstream
    dependency is HELD — the step does not advance and no page goes out,
    mirroring the inactive-channel hold below, so escalation resumes once
    the suppression lifts. Issue #292: the dependency leg is re-evaluated
    from current state on every sweep rather than read from the incident's
    creation-time stamp, so a recovered upstream releases the hold. The
    check fails open (see :func:`_escalation_suppression`).
    """
    now = datetime.now(UTC)
    incidents = (
        await db.scalars(
            select(Incident)
            .join(Monitor, Incident.monitor_id == Monitor.id)
            .where(
                Incident.status != "resolved",
                Incident.acknowledged_at.is_(None),
                Monitor.escalation_policy_id.isnot(None),
            )
            .order_by(Incident.id)
        )
    ).all()
    results: list[tuple[int, CheckEvents]] = []
    dispatches: list[tuple[AlertChannel, str, str, int]] = []
    suppressed_any = False
    # Issue #202: escalation steps are loaded once per DISTINCT policy
    # instead of once per incident (the N+1 over open incidents). Steps
    # are immutable during a sweep — only incident escalation state
    # advances — so a cached list is identical to what the per-incident
    # query would have returned.
    steps_by_policy: dict[int, list[EscalationStep]] = {}
    for incident in incidents:
        # Never touch incident.monitor (lazy load) — fetch explicitly.
        monitor = await db.get(Monitor, incident.monitor_id)
        if monitor is None or monitor.escalation_policy_id is None:
            continue
        policy = await db.get(EscalationPolicy, monitor.escalation_policy_id)
        if policy is None:
            continue
        steps = steps_by_policy.get(policy.id)
        if steps is None:
            steps = (
                await db.scalars(
                    select(EscalationStep)
                    .where(EscalationStep.policy_id == policy.id)
                    .order_by(EscalationStep.step_order)
                )
            ).all()
            steps_by_policy[policy.id] = steps
        step = next_escalation_step(steps, incident.current_escalation_step)
        if step is None or not escalation_step_due(incident, step, now):
            continue
        # Issue #152: honour the three suppressions the rest of the worker
        # applies before paging. HOLD the step — do not advance
        # current_escalation_step / last_escalated_at, mirroring the
        # inactive-channel hold below — so escalation resumes once the
        # suppression lifts. Fails open: a check that cannot be evaluated
        # pages rather than silently dropping the alert.
        reason, silence = await _escalation_suppression(db, incident, monitor)
        if reason is not None:
            if silence is not None:
                silence.suppressed_count += 1
                db.add(silence)
                suppressed_any = True
            logger.info(
                "escalation step %s of policy %s suppressed by %s — held "
                "(incident %s)",
                step.step_order,
                policy.id,
                reason,
                incident.id,
            )
            continue
        channel = await db.get(AlertChannel, step.alert_channel_id)
        if channel is None or not channel.is_active:
            # Nothing to notify: hold the incident at its current step and
            # retry on a later cycle (e.g. once the channel is re-enabled).
            logger.info(
                "escalation step %s of policy %s has no active channel — held",
                step.step_order,
                policy.id,
            )
            continue
        incident.current_escalation_step = step.step_order
        incident.last_escalated_at = now
        db.add(
            IncidentUpdate(
                incident_id=incident.id,
                message=(
                    f"Escalation step {step.step_order}/{len(steps)} "
                    f"({policy.name}): notified the {channel.type} alert "
                    "channel."
                ),
                status=incident.status,
                is_public=False,
            )
        )
        subject = (
            f"[PulseGrid] Escalation step {step.step_order}/{len(steps)}: "
            f"{incident.title}"
        )
        body = (
            f"[PulseGrid] Escalation step {step.step_order}/{len(steps)} "
            f"({policy.name}): incident \"{incident.title}\" is still open "
            f"and unacknowledged (monitor: {monitor.name}, "
            f"severity: {incident.severity})."
        )
        dispatches.append((channel, subject, body, incident.id))
        events = CheckEvents()
        events.live_events.append(
            (
                "incident.escalated",
                {
                    "event": "incident.escalated",
                    "incident": {
                        "id": incident.id,
                        "title": incident.title,
                        "severity": incident.severity,
                        "status": incident.status,
                        "monitor": {"id": monitor.id, "name": monitor.name},
                        "heartbeat": None,
                    },
                    "escalation_step": step.step_order,
                    "timestamp": now.isoformat(),
                },
            )
        )
        results.append((incident.org_id, events))
    # ``suppressed_any`` persists the silence tallies from held escalations —
    # a sweep that only held incidents still has to commit those bumps.
    if results or suppressed_any:
        await db.commit()
    # Deliver after commit so a slow or failing channel can never leave the
    # escalation state half-written.
    for channel, subject, body, dispatch_incident_id in dispatches:
        await _send_channel_message(
            db, channel, subject, body, incident_id=dispatch_incident_id
        )
    return results


# --- V5.1: synthetic multi-step API workflows --------------------------------------

# Matches ``{{var}}`` placeholders (tolerates surrounding whitespace).
WORKFLOW_VAR_RE = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")

# Per-step request timeout. Workflows carry no timeout field of their own;
# this keeps a hung target from stalling the whole worker cycle.
WORKFLOW_STEP_TIMEOUT_S = 10.0


def _stringify_workflow_var(value: Any) -> str:
    """Render an extracted JSON value for ``{{var}}`` substitution."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list)):
        return json.dumps(value)
    return str(value)


def extract_json_path(body: str, path: str) -> Any:
    """Follow a dotted path (dict keys / list indices) through a JSON body.

    Mirrors the traversal in :func:`evaluate_json_assertion` (``data.token``,
    ``items.0.id``). Raises ``ValueError`` when the body isn't valid JSON or
    the path doesn't resolve — callers turn that into a failed step.
    """
    try:
        data = json.loads(body)
    except ValueError as exc:
        raise ValueError("response body is not valid JSON") from exc
    current: Any = data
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
            raise ValueError(f"path '{path}' not found in response")
    return current


def substitute_workflow_vars(text: str, variables: dict[str, Any]) -> str:
    """Replace every ``{{var}}`` in *text* with its extracted value.

    Raises ``KeyError`` naming the first unknown variable — the step runner
    turns that into a failed step ("not extracted by an earlier step").
    """

    def _replace(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in variables:
            raise KeyError(name)
        return _stringify_workflow_var(variables[name])

    return WORKFLOW_VAR_RE.sub(_replace, text)


async def _run_workflow_step(
    client: httpx.AsyncClient, step: dict[str, Any], variables: dict[str, Any]
) -> dict[str, Any]:
    """Execute one workflow step against *client*; never raises.

    Substitutes ``{{var}}`` placeholders in the URL, header values, and body
    from *variables* — a dict populated in place by ``extract_var`` /
    ``extract_path`` on passing steps. Returns the step's result entry
    (name, status pass/fail, duration_ms, status_code, error) for the run's
    ``step_results`` list.
    """
    name = str(step.get("name") or "step")
    result: dict[str, Any] = {
        "name": name,
        "status": "pass",
        "duration_ms": 0,
        "status_code": None,
        "error": None,
    }
    started = time.perf_counter()

    def _fail(error: str) -> dict[str, Any]:
        result["status"] = "fail"
        result["error"] = error
        result["duration_ms"] = int((time.perf_counter() - started) * 1000)
        return result

    try:
        url = substitute_workflow_vars(str(step.get("url", "")), variables)
        headers = {
            str(key): substitute_workflow_vars(str(value), variables)
            for key, value in (step.get("headers") or {}).items()
        }
        raw_body = step.get("body")
        body = (
            substitute_workflow_vars(str(raw_body), variables)
            if raw_body is not None
            else None
        )
    except KeyError as exc:
        return _fail(f"Variable '{exc.args[0]}' was not extracted by an earlier step")

    method = str(step.get("method") or "GET").upper()
    expected_status = int(step.get("expected_status") or 200)
    resp: httpx.Response | None = None
    body_text = ""
    try:
        resp = await _ssrf_guarded_request(
            client,
            method,
            url,
            timeout=WORKFLOW_STEP_TIMEOUT_S,
            headers=headers or None,
            content=body,
        )
        # Issue #77: record the status line before the bounded body read —
        # a capped or deadline-tripped body still carries its status for
        # diagnosis. The step timeout doubles as the overall read deadline
        # (httpx's per-operation timeout cannot stop a slow-trickle body).
        result["status_code"] = resp.status_code
        body_text = await _read_bounded_body(
            resp, max_bytes=MAX_HTTP_BODY_BYTES, deadline_s=WORKFLOW_STEP_TIMEOUT_S
        )
    except SSRFBlocked as exc:
        return _fail(f"SSRFBlocked: {exc}")
    except Exception as exc:  # noqa: BLE001 — a workflow run must survive any target error
        # BodyTooLargeError / BodyReadTimeoutError land here too, with their
        # exception name in the step error — a clear, bounded-read failure.
        return _fail(f"{type(exc).__name__}: {exc}")
    finally:
        # Issue #77: close-safety net (the bounded reader closes what it read).
        if resp is not None and not resp.is_closed:
            try:
                await resp.aclose()
            except Exception:  # noqa: BLE001 — closing is best-effort cleanup
                pass
    result["duration_ms"] = int((time.perf_counter() - started) * 1000)

    if resp.status_code != expected_status:
        return _fail(f"Expected status {expected_status}, got {resp.status_code}")
    assert_contains = step.get("assert_contains")
    if assert_contains and str(assert_contains) not in body_text:
        return _fail(f"Expected body to contain '{assert_contains}'")
    extract_var = step.get("extract_var")
    extract_path = step.get("extract_path")
    if extract_var and extract_path:
        try:
            variables[str(extract_var)] = extract_json_path(
                body_text, str(extract_path)
            )
        except ValueError as exc:
            return _fail(f"Extract failed: {exc}")
    return result


async def run_synthetic_workflow(
    client: httpx.AsyncClient, workflow: SyntheticWorkflow
) -> SyntheticRun:
    """Execute every step of *workflow* in order; never raises.

    Steps run sequentially so later ones can use variables extracted by
    earlier ones. The first failing step ends the run: the result is "down"
    and ``error_message`` names that step and why. The run is returned
    unpersisted — callers (``run_due_workflows`` and the run-now endpoint)
    add it to their session and stamp the workflow.
    """
    started = time.perf_counter()
    variables: dict[str, Any] = {}
    step_results: list[dict[str, Any]] = []
    error_message: str | None = None
    for step in workflow.steps:
        result = await _run_workflow_step(client, step, variables)
        step_results.append(result)
        if result["status"] != "pass":
            error_message = f"Step '{result['name']}' failed: {result['error']}"
            break
    return SyntheticRun(
        workflow_id=workflow.id,
        status="up" if error_message is None else "down",
        total_duration_ms=int((time.perf_counter() - started) * 1000),
        step_results_json=json.dumps(step_results),
        error_message=error_message,
        ran_at=datetime.now(UTC),
    )


def workflow_is_due(workflow: SyntheticWorkflow, now: datetime) -> bool:
    """True when *workflow* has never run or its interval has elapsed."""
    if workflow.last_run_at is None:
        return True
    return (
        _as_utc(workflow.last_run_at)
        <= now - timedelta(seconds=workflow.interval_seconds)
    )


async def run_due_workflows(client: httpx.AsyncClient, db) -> int:
    """Run every active workflow whose interval has elapsed (V5.1).

    Persists one ``SyntheticRun`` per execution and stamps the workflow's
    ``last_status`` / ``last_duration_ms`` / ``last_run_at``. Returns the
    number of workflows executed.
    """
    now = datetime.now(UTC)
    due = await _due_workflows(db, now)
    for workflow in due:
        run = await run_synthetic_workflow(client, workflow)
        db.add(run)
        workflow.last_status = run.status
        workflow.last_duration_ms = run.total_duration_ms
        workflow.last_run_at = run.ran_at
    if due:
        await db.commit()
    return len(due)


def report_is_due(report: ScheduledReport, now: datetime) -> bool:
    """True when an active *report* has never been sent or its cadence window
    has elapsed since ``last_sent_at`` (V7.4 / issue #126).

    Mirrors :func:`workflow_is_due` / :func:`monitor_is_due`: a report with no
    ``last_sent_at`` is due immediately; otherwise it is due once the trailing
    window implied by its cadence has fully elapsed (``last_sent_at`` falls at
    or before the start of that window). Inactive (paused) reports are never
    due.
    """
    if not report.is_active:
        return False
    if report.last_sent_at is None:
        return True
    period_start, _ = report_period(report, now)
    return _as_utc(report.last_sent_at) <= period_start


async def run_due_reports(db, now: datetime | None = None) -> int:
    """Run every active scheduled report whose cadence has elapsed (V7.4).

    For each due report: compute the digest for the cadence's trailing window
    (:func:`app.core.reports.compute_report_digest`), email it to the report's
    recipients, persist one ``ReportRun`` and stamp ``last_sent_at`` — but
    only when the digest actually reached the recipients (or the report has
    none to reach). A failed send leaves no run and no stamp, so the report
    stays due and retries on a later cycle instead of being falsely marked
    sent (issue #126). Never raises out of the sweep — a failure on one report
    is logged and skipped, the rest still go out. Returns the number of
    reports run.
    """
    now = _as_utc(now if now is not None else datetime.now(UTC))
    reports = (
        await db.scalars(
            select(ScheduledReport).where(ScheduledReport.is_active.is_(True))
        )
    ).all()
    due = [r for r in reports if report_is_due(r, now)]
    ran = 0
    for report in due:
        try:
            org = await db.get(Organization, report.org_id)
            if org is None:
                # Org deleted but the report row survived (SQLite does not
                # enforce the FK cascade in tests) — nothing to digest for.
                continue
            period_start, period_end = report_period(report, now)
            digest = await compute_report_digest(
                db, org, report, period_start, period_end
            )
            recipients = report.recipients
            sent = True
            if recipients:
                subject, body = render_report_email(report, digest)
                sent = await send_email_alert(recipients, subject, body)
            if not sent:
                # Do not stamp last_sent_at or persist a run: the digest never
                # reached anyone, so the report stays due and retries next
                # cycle rather than being falsely marked sent (issue #126).
                logger.warning(
                    "scheduled report %s delivery failed — will retry", report.id
                )
                continue
            db.add(
                ReportRun(
                    report_id=report.id,
                    period_start=period_start,
                    period_end=period_end,
                    summary_json=json.dumps(digest),
                    status="completed",
                )
            )
            report.last_sent_at = period_end
            ran += 1
        except Exception as exc:  # noqa: BLE001 — one bad report never blocks
            logger.warning("scheduled report %s failed: %s", report.id, exc)
    if ran:
        await db.commit()
    return ran


async def _process_monitor(
    client: httpx.AsyncClient,
    monitor_id: int,
    semaphore: asyncio.Semaphore,
    *,
    worker_id: str | None = None,
) -> None:
    async with semaphore:
        set_correlation(monitor_id=monitor_id)
        claim_token: str | None = None
        if settings.worker_claim_enabled:
            claim_token = uuid.uuid4().hex
            async with AsyncSessionLocal() as claim_db:
                claimed = await claim_monitor(
                    claim_db,
                    monitor_id,
                    worker_id=worker_id or uuid.uuid4().hex,
                    token=claim_token,
                    lease_seconds=settings.worker_claim_lease_seconds,
                    now=datetime.now(UTC),
                )
            if not claimed:
                # Another replica owns this check — skip without probing,
                # writing results, or dispatching anything.
                return
        try:
            async with AsyncSessionLocal() as db:
                monitor = await db.get(Monitor, monitor_id)
                if monitor is None or not monitor.is_active:
                    if claim_token is not None:
                        async with AsyncSessionLocal() as release_db:
                            await release_monitor_claim(
                                release_db, monitor_id, claim_token
                            )
                    return
                set_correlation(org_id=monitor.org_id)
                results = await run_monitor_checks(client, monitor)
                events = await apply_check_results(
                    db, monitor, results, claim_token=claim_token
                )
                await db.commit()
            if (
                claim_token is not None
                and not events.webhook_events
                and not events.live_events
            ):
                # The claim was taken over while probing: a peer's fresher
                # check owns this monitor and its apply already handled it.
                return
            for event_name, payload in events.webhook_events:
                async with AsyncSessionLocal() as db:
                    await fire_webhook(db, monitor.org_id, event_name, payload)
            async with AsyncSessionLocal() as db:
                await dispatch_alerts(db, monitor.org_id, events)
            # V12.1: fire enabled remediation actions for incidents opened above.
            async with AsyncSessionLocal() as db:
                await run_remediation_from_events(
                    db, monitor.org_id, events.webhook_events
                )
            for event_name, payload in events.live_events:
                await publish_org_event(monitor.org_id, event_name, payload)
        except Exception:
            if claim_token is not None:
                # Failed before the apply could clear the claim: release
                # it conditionally (a no-op if the apply already did) so
                # the monitor is retried next cycle instead of waiting
                # out the lease. Never mask the original exception.
                async with AsyncSessionLocal() as release_db:
                    try:
                        await release_monitor_claim(
                            release_db, monitor_id, claim_token
                        )
                    except Exception:  # noqa: BLE001
                        await release_db.rollback()
                        logger.exception(
                            "failed to release monitor claim for monitor %s",
                            monitor_id,
                        )
            raise


def monitor_is_due(monitor: Monitor, now: datetime) -> bool:
    """True when *monitor* has never been checked or its interval elapsed.

    Timing only — assignment/activity filtering lives in
    :func:`cloud_monitor_is_due` (cloud worker) and in the agent job
    polling endpoint (``app.api.v1.probe_agents``), which reuse this
    predicate so both executors agree on what "due" means.
    """
    if monitor.last_checked_at is None:
        return True
    return (
        _as_utc(monitor.last_checked_at)
        <= now - timedelta(seconds=monitor.interval_seconds)
    )


def cloud_monitor_is_due(monitor: Monitor, now: datetime) -> bool:
    """True when the cloud worker should execute *monitor* this cycle.

    V16.2: monitors assigned to a probe agent are executed by their
    agent instead — even while the agent is offline (they simply go
    stale; no auto-fallback to the cloud worker in V16).
    """
    return (
        monitor.is_active
        and monitor.probe_agent_id is None
        and monitor_is_due(monitor, now)
    )


async def _billing_recipient_emails(db, org_id: int) -> list[str]:
    """Owner/admin emails for an org (members do not manage billing)."""
    rows = (
        await db.scalars(
            select(User.email)
            .join(Membership, Membership.user_id == User.id)
            .where(Membership.org_id == org_id, Membership.role.in_(("owner", "admin")))
        )
    ).all()
    return sorted({email for email in rows if email})


def _billing_link(path: str) -> str:
    """Settings link for billing emails, or "" when no base URL is set."""
    base = settings.public_base_url.strip().rstrip("/")
    return f"{base}{path}" if base else ""


def _stage_billing_audit(db, org_id: int, action: str, metadata: dict) -> None:
    db.add(
        AuditLog(
            org_id=org_id,
            actor_user_id=None,
            action=action,
            resource_type="org_billing",
            resource_id=str(org_id),
            metadata_json=json.dumps(metadata) if metadata else None,
            ip_address=None,
        )
    )


async def downgrade_expired_grace(db, now: datetime | None = None) -> int:
    """Downgrade dunning orgs past ``grace_until`` to free/3.

    Also backfills a deadline for pre-Phase-3 dunning rows with
    ``grace_until IS NULL`` (no downgrade on first sweep). Never raises
    out of the sweep; returns the number of downgrades.
    """
    now = _as_utc(now if now is not None else datetime.now(UTC))
    rows = (
        await db.scalars(
            select(OrgBilling).where(
                OrgBilling.status.in_(DUNNING_STATUSES),
                OrgBilling.plan_tier.is_not(None),
                OrgBilling.plan_tier != "free",
            )
        )
    ).all()
    downgraded = 0
    backfilled = 0
    for row in rows:
        try:
            if row.grace_until is None:
                row.grace_until = now + timedelta(days=settings.stripe_grace_days)
                backfilled += 1
                await db.commit()
                continue
            if _as_utc(row.grace_until) > now:
                continue
            org = await db.scalar(
                select(Organization)
                .where(Organization.id == row.org_id)
                .with_for_update()
            )
            if org is None:
                continue
            previous_plan = row.plan_tier
            org.plan = "free"
            org.max_monitors = PLAN_CATALOG["free"].max_monitors
            row.plan_tier = "free"
            # Terminal status: the sweep is authoritative once grace
            # expires. Leaving ``past_due``/``unpaid`` would keep the
            # API and the settings banner reporting a still-active
            # dunning episode for a Free plan indefinitely (Stripe may
            # never send a terminal event for an ``unpaid`` sub).
            row.status = "canceled"
            row.grace_until = None
            row.grace_reminder_sent_at = None
            row.trial_reminder_sent_at = None
            _stage_billing_audit(
                db, row.org_id, "billing.grace_expired", {"plan_tier": previous_plan}
            )
            await db.commit()
            downgraded += 1
        except Exception:  # noqa: BLE001 — one bad org never blocks others
            logger.exception("billing grace downgrade failed for org %s", row.org_id)
            await db.rollback()
    if backfilled:
        logger.info("billing dunning: backfilled grace deadline for %d org(s)", backfilled)
    return downgraded


async def _send_billing_reminder(db, org_id: int, subject: str, body: str) -> bool:
    """Send one reminder per owner/admin.

    True only when every recipient succeeded. No recipients, or any
    failed send, returns False so the caller does not stamp and the
    sweep retries next interval.
    """
    recipients = await _billing_recipient_emails(db, org_id)
    if not recipients:
        return False
    all_sent = True
    for recipient in recipients:
        if not await send_email_alert([recipient], subject, body):
            all_sent = False
    return all_sent


async def send_grace_reminders(db, now: datetime | None = None) -> int:
    """One grace reminder per dunning org still inside grace (Phase 3)."""
    now = _as_utc(now if now is not None else datetime.now(UTC))
    rows = (
        await db.scalars(
            select(OrgBilling).where(
                OrgBilling.status.in_(DUNNING_STATUSES),
                OrgBilling.grace_until.is_not(None),
                OrgBilling.grace_reminder_sent_at.is_(None),
                OrgBilling.plan_tier.is_not(None),
                OrgBilling.plan_tier != "free",
            )
        )
    ).all()
    rows = [r for r in rows if _as_utc(r.grace_until) > now]
    reminded = 0
    for row in rows:
        try:
            plan_label = PLAN_LABELS.get(row.plan_tier or "free", row.plan_tier or "free")
            deadline = _as_utc(row.grace_until).date().isoformat()
            link = _billing_link("/dashboard/settings?billing=portal")
            body = (
                f"Your PulseGrid {plan_label} payment failed. Your plan stays "
                f"active until {deadline}, then it downgrades to Free. "
                "Update your payment method in Settings > Billing > Manage billing."
                + (f"\n\n{link}" if link else "")
            )
            subject = f"PulseGrid: payment failed — {plan_label} access ends {deadline}"
            if await _send_billing_reminder(db, row.org_id, subject, body):
                row.grace_reminder_sent_at = now
                await db.commit()
                reminded += 1
        except Exception:  # noqa: BLE001 — retry next sweep
            logger.exception("grace reminder failed for org %s", row.org_id)
            await db.rollback()
    return reminded


async def send_trial_end_reminders(db, now: datetime | None = None) -> int:
    """One trial-end reminder for trials ending within 72 hours."""
    now = _as_utc(now if now is not None else datetime.now(UTC))
    horizon = now + timedelta(hours=72)
    rows = (
        await db.scalars(
            select(OrgBilling).where(
                OrgBilling.status == "trialing",
                OrgBilling.trial_reminder_sent_at.is_(None),
                OrgBilling.trial_end.is_not(None),
            )
        )
    ).all()
    rows = [r for r in rows if now < _as_utc(r.trial_end) <= horizon]
    reminded = 0
    for row in rows:
        try:
            plan_label = PLAN_LABELS.get(row.plan_tier or "free", row.plan_tier or "free")
            end_date = _as_utc(row.trial_end).date().isoformat()
            link = _billing_link("/dashboard/settings?billing=portal")
            body = (
                f"Your PulseGrid {plan_label} trial ends on {end_date}. "
                "Billing starts then unless you cancel in Settings > Billing."
                + (f"\n\n{link}" if link else "")
            )
            subject = f"PulseGrid: your {plan_label} trial ends {end_date}"
            if await _send_billing_reminder(db, row.org_id, subject, body):
                row.trial_reminder_sent_at = now
                await db.commit()
                reminded += 1
        except Exception:  # noqa: BLE001 — retry next sweep
            logger.exception("trial reminder failed for org %s", row.org_id)
            await db.rollback()
    return reminded


_last_billing_dunning_attempt: datetime | None = None


def _billing_dunning_due(now: datetime) -> bool:
    """True on the first cycle, then once per dunning interval."""
    if _last_billing_dunning_attempt is None:
        return True
    return now - _last_billing_dunning_attempt >= timedelta(
        seconds=settings.billing_dunning_interval_seconds
    )


#: Last retention-purge attempt (process-local throttle). Compose runs
#: exactly one worker service, so an in-process guard is sufficient;
#: re-add a distributed lock only if replicas are ever introduced.
_last_retention_attempt: datetime | None = None


def _retention_due(now: datetime) -> bool:
    """True on the first cycle, then once per retention interval."""
    if _last_retention_attempt is None:
        return True
    return now - _last_retention_attempt >= timedelta(
        seconds=settings.retention_interval_seconds
    )


# Self-alerting degradation detector state (process-local, like the
# throttles above). See app/core/self_alerting.py and worker_loop.
_self_detector_state = DetectorState()


async def maybe_self_alert(
    *,
    failed: bool,
    duration_seconds: float,
    due_count: int | None,
) -> None:
    """Fold one cycle outcome into the self-alerting detector and deliver.

    Gate order, all fail-open: enabled → operator emails non-empty →
    detector decision → dry-run (log only) or ``send_email_alert``.
    Any exception is logged and swallowed — the detector must never
    propagate into ``worker_loop``. Self-alerts go only to operator
    addresses through the SMTP boundary; they never touch tenant alert
    channels, webhooks, incidents, or the audit log.
    """
    try:
        snapshot = self_alert_settings_snapshot(settings)
        if not snapshot.enabled:
            return
        recipients = [
            r for r in (_sanitize_recipient(a) for a in parse_self_alert_emails(snapshot.emails)) if r
        ]
        if not recipients:
            return
        decision = evaluate_degradation(
            _self_detector_state,
            failed=failed,
            duration_seconds=duration_seconds,
            due_count=due_count,
            now=datetime.now(UTC),
            consecutive_failures=snapshot.consecutive_failures,
            cooldown_seconds=snapshot.cooldown_seconds,
            max_cycle_seconds=snapshot.max_cycle_seconds,
            due_backlog_threshold=snapshot.due_backlog_threshold,
        )
        if decision is None:
            return
        subject, body = render_self_alert(decision)
        if snapshot.dry_run:
            logger.warning(
                "[self-alert dry-run] to=%s subject=%r body=%r",
                recipients,
                subject,
                body,
            )
            return
        await send_email_alert(recipients, subject, body)
    except Exception:  # noqa: BLE001 — never fail the loop on self-alerting
        logger.warning("self-alert evaluation failed", exc_info=True)


async def run_cycle(
    client: httpx.AsyncClient,
    semaphore: asyncio.Semaphore,
    *,
    worker_id: str | None = None,
) -> int:
    """One polling cycle: check due monitors, scan heartbeats, escalate,
    run due synthetic workflows."""
    now = datetime.now(UTC)
    worker_id = worker_id or uuid.uuid4().hex
    # V13.1: keep recurring maintenance occurrences materialized before the
    # check pass, so a window starting this cycle already suppresses alerts.
    async with AsyncSessionLocal() as db:
        materialized = await materialize_maintenance_occurrences(db, now=now)
    if materialized:
        logger.info("materialized %d maintenance occurrence(s)", materialized)
    # V13.2: plan subscriber notices for upcoming maintenance windows, then
    # deliver any that came due — both before the check pass so a window
    # starting this cycle has its notices out the door.
    async with AsyncSessionLocal() as db:
        planned = await plan_maintenance_notices(db, now=now)
    if planned:
        logger.info("planned %d maintenance notice(s)", planned)
    async with AsyncSessionLocal() as db:
        delivered = await send_due_maintenance_notices(db, now=now)
    if delivered:
        logger.info("processed %d maintenance notice(s)", delivered)
    # V14.1: retry any webhook deliveries whose backoff has elapsed.
    async with AsyncSessionLocal() as db:
        retried = await retry_due_webhook_deliveries(db, now=now)
    if retried:
        logger.info("retried %d webhook delivery attempt(s)", retried)
    # V14.2: retry any alert notifications whose backoff has elapsed.
    async with AsyncSessionLocal() as db:
        retried_notifications = await retry_due_notifications(db, now=now)
    if retried_notifications:
        logger.info(
            "retried %d alert notification attempt(s)", retried_notifications
        )
    # V14.3: deliver queued status-subscriber webhook broadcasts.
    async with AsyncSessionLocal() as db:
        delivered_subscribers = await deliver_subscriber_webhooks(db, now=now)
    if delivered_subscribers:
        logger.info(
            "processed %d subscriber webhook row(s)",
            delivered_subscribers,
        )

    async with AsyncSessionLocal() as db:
        # Issue #202: due-ness is selected in SQL, so this cycle hydrates
        # only the monitors that are actually due — not every active
        # monitor. Agent-assigned monitors are still excluded here; their
        # probe agent polls and executes them (see cloud_monitor_is_due).
        due = await _due_cloud_monitors(db, now)
        due_ids = [m.id for m in due]

    if due_ids:
        logger.info("checking %d due monitor(s)", len(due_ids))
        results = await asyncio.gather(
            *(
                _process_monitor(client, mid, semaphore, worker_id=worker_id)
                for mid in due_ids
            ),
            return_exceptions=True,
        )
        # Issue #148: return_exceptions=True collects per-monitor failures
        # into *results* instead of raising, so a monitor that blows up mid-
        # processing (DB error, dispatch bug, programming error) used to be
        # silently dropped: its transaction rolled back, it stayed due, and
        # it failed identically every cycle with zero diagnostics. Log every
        # failure with its monitor id and the exception itself; the cycle
        # stays alive, matching gather's contract.
        for monitor_id, result in zip(due_ids, results, strict=True):
            if isinstance(result, BaseException):
                logger.error(
                    "monitor check failed for monitor %s",
                    monitor_id,
                    exc_info=result,
                )

    # V4.1: the heartbeat scan runs every cycle, independent of monitors.
    async with AsyncSessionLocal() as db:
        heartbeat_results = await check_heartbeats(db)
    for org_id, events in heartbeat_results:
        for event_name, payload in events.webhook_events:
            async with AsyncSessionLocal() as db:
                await fire_webhook(db, org_id, event_name, payload)
        async with AsyncSessionLocal() as db:
            await dispatch_alerts(db, org_id, events)
        # V12.1: fire enabled remediation actions for incidents opened above.
        async with AsyncSessionLocal() as db:
            await run_remediation_from_events(db, org_id, events.webhook_events)
        for event_name, payload in events.live_events:
            await publish_org_event(org_id, event_name, payload)

    # V4.2: escalation sweep — advance policies on open, unacknowledged
    # incidents. The step's alert channel is notified inside the sweep, so
    # only live events need dispatching here. Single-flight: the sweep
    # advances steps in Python with a single commit, so two replicas
    # would both advance the same step and both page.
    escalation_results: list[tuple[int, CheckEvents]] = []
    async with _single_flight("escalate_incidents", worker_id) as claimed:
        if claimed:
            async with AsyncSessionLocal() as db:
                escalation_results = await escalate_incidents(db)
    for org_id, events in escalation_results:
        for event_name, payload in events.live_events:
            await publish_org_event(org_id, event_name, payload)

    # V5.1: synthetic multi-step workflows — run every due active workflow
    # and persist the run for the history drawer. Single-flight: the sweep
    # stamps last_run_at only after running, so a duplicate run would
    # double the SyntheticRun rows and side effects.
    executed = 0
    async with _single_flight("run_due_workflows", worker_id) as claimed:
        if claimed:
            async with AsyncSessionLocal() as db:
                executed = await run_due_workflows(client, db)
    if executed:
        logger.info("ran %d due synthetic workflow(s)", executed)
    # V7.4: scheduled reports — run every due active report on its cadence and
    # email the digest to its recipients, stamping last_sent_at only on a real
    # send (issue #126). Runs after the check pass so a report's digest sees
    # this cycle's fresh check results. Single-flight: two replicas would
    # both read a report as due and both email the digest.
    sent_reports = 0
    async with _single_flight("run_due_reports", worker_id) as claimed:
        if claimed:
            async with AsyncSessionLocal() as db:
                sent_reports = await run_due_reports(db)
    if sent_reports:
        logger.info("sent %d scheduled report(s)", sent_reports)
    # Data retention: purge expired append-only rows, throttled per
    # retention_interval_seconds. After report generation so digests see
    # fresh rows. Never raises — a purge failure must not kill the cycle
    # (same contract as the retry sweeps above).
    if _retention_due(now):
        async with AsyncSessionLocal() as db:
            try:
                retention_results = await purge_all(db, now=now)
            except Exception:  # noqa: BLE001 — never fail the cycle
                logger.exception("retention purge failed")
            else:
                _last_retention_attempt = now
                for org_id, per_table in retention_results.items():
                    total = sum(per_table.values())
                    if total:
                        logger.info(
                            "retention purge: org %s deleted %d row(s) %s",
                            org_id,
                            total,
                            per_table,
                        )
    if _billing_dunning_due(now):
        async with AsyncSessionLocal() as db:
            try:
                downgraded = await downgrade_expired_grace(db, now=now)
                reminded = await send_grace_reminders(db, now=now)
                trial_reminded = await send_trial_end_reminders(db, now=now)
            except Exception:  # noqa: BLE001 — never fail the cycle
                logger.exception("billing dunning sweep failed")
            else:
                _last_billing_dunning_attempt = now
                if downgraded:
                    logger.info("billing dunning: downgraded %d org(s)", downgraded)
                if reminded:
                    logger.info("billing dunning: sent %d grace reminder(s)", reminded)
                if trial_reminded:
                    logger.info(
                        "billing dunning: sent %d trial reminder(s)", trial_reminded
                    )
    return len(due_ids)


async def worker_loop() -> None:
    logger.info(
        "PulseGrid worker started (concurrency=%d, interval=%ds)",
        settings.worker_concurrency,
        settings.check_interval_seconds,
    )
    semaphore = asyncio.Semaphore(settings.worker_concurrency)
    worker_id = settings.worker_id.strip() or uuid.uuid4().hex
    async with httpx.AsyncClient() as client:
        while True:
            started = time.monotonic()
            failed = False
            due_count: int | None = None
            try:
                due_count = await run_cycle(client, semaphore, worker_id=worker_id)
            except Exception:  # noqa: BLE001 — keep the loop alive
                failed = True
                increment_worker_cycle_failures()
                logger.exception("worker cycle failed")
            finally:
                duration = time.monotonic() - started
                observe_worker_cycle_duration(duration)
                set_worker_last_cycle_timestamp()
                if due_count is not None:
                    set_worker_due_monitors(due_count)
                # Detector in its own guard: a detector bug must not
                # interrupt the sleep cadence or the loop.
                try:
                    await maybe_self_alert(
                        failed=failed,
                        duration_seconds=duration,
                        due_count=due_count,
                    )
                except Exception:  # noqa: BLE001 — loop survives detector bugs
                    logger.warning("self-alert hook failed", exc_info=True)
            await asyncio.sleep(settings.check_interval_seconds)


def main() -> None:
    configure_logging("worker")
    asyncio.run(worker_loop())


if __name__ == "__main__":
    main()
