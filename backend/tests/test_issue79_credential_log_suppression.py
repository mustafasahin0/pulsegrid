"""Issue #79: URL-borne credentials must not reach access logs.

The realtime WebSocket authenticated with its access JWT in ``?token=``
(30-minute replayable bearer credential) while nginx's http-level "main"
log format writes the full request line — query string included — for
every request, and uvicorn does the same for direct :8000 access plus
WebSocket handshake lines (path + query) on ``uvicorn.error``. A follow-up
on the issue extended the scope: heartbeat ping URLs
(``/api/v1/ping/<token>``) and inbound-ingest URLs
(``/api/v1/ingest/<token>``) carry never-expiring capability secrets in
the path itself, and every ping/ingest hit wrote them to the same logs.

The fix has three parts, each pinned here:

1. ``/api/ws`` authenticates from the ``Sec-WebSocket-Protocol`` handshake
   header (backend + frontend; the query-parameter behaviour itself is
   pinned in ``test_api.py::test_ws_query_token_rejected_1008``).
2. nginx: ``access_log off`` on the WS locations plus dedicated
   ``/api/v1/ping/`` / ``/api/v1/ingest/`` prefix locations that only
   suppress logging — proxying behaviour stays identical to ``/api/``.
3. uvicorn: ``app.core.accesslog.CredentialPathFilter`` (installed at
   ``app.main`` import time) drops log records mentioning the
   credential-bearing paths from ``uvicorn.access`` and ``uvicorn.error``.
   Records are dropped, not redacted — matching nginx's ``access_log
   off`` — and only ``getMessage()`` is inspected, so exception
   tracebacks (``exc_info``) on these routes are never suppressed.
"""
import logging
import re
from pathlib import Path

import pytest

from app.core.accesslog import CredentialPathFilter, install_credential_log_filters
from app.main import app  # noqa: F401 — import installs the uvicorn log filters


def _find_nginx_conf() -> Path | None:
    """Locate ``nginx/nginx.conf`` from the repo checkout, if present.

    Inside the backend container (where the e2e smoke runs pytest) only
    the backend tree is baked in — the nginx config ships in the nginx
    image — so the config assertions skip themselves there instead of
    failing on a path that cannot exist. They still run from any repo
    checkout (local gates, CI backend job).
    """
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "nginx" / "nginx.conf"
        if candidate.is_file():
            return candidate
    return None


NGINX_CONF = _find_nginx_conf()
requires_nginx_conf = pytest.mark.skipif(
    NGINX_CONF is None,
    reason="nginx/nginx.conf not present in this environment (e.g. backend container)",
)


def _record(msg: str, *args, exc_info=None) -> logging.LogRecord:
    return logging.LogRecord(
        "uvicorn.access", logging.INFO, __file__, 1, msg, args, exc_info
    )


# --- CredentialPathFilter unit behaviour ------------------------------------------------


def test_filter_drops_ws_handshake_lines():
    f = CredentialPathFilter()
    # uvicorn.error accept line (websockets_impl asgi_send) — and the 403
    # reject line a stale client still sending ?token= would produce.
    assert f.filter(_record('1.2.3.4:5 - "WebSocket /api/ws" [accepted]')) is False
    assert f.filter(_record('1.2.3.4:5 - "WebSocket /api/ws?token=jwt" 403')) is False


def test_filter_drops_ping_and_ingest_access_lines():
    f = CredentialPathFilter()
    assert (
        f.filter(_record('1.2.3.4:0 - "GET /api/v1/ping/secret HTTP/1.1" 200'))
        is False
    )
    assert (
        f.filter(_record('1.2.3.4:0 - "POST /api/v1/ingest/secret HTTP/1.1" 201'))
        is False
    )


def test_filter_resolves_lazy_format_args():
    # uvicorn's access line is logged as (format, args); the credential
    # path only appears after %-substitution.
    f = CredentialPathFilter()
    rec = _record(
        '%s - "%s %s HTTP/%s" %d', "1.2.3.4:0", "GET", "/api/v1/ping/tok", "1.1", 200
    )
    assert f.filter(rec) is False


def test_filter_keeps_ordinary_routes():
    f = CredentialPathFilter()
    assert f.filter(_record('1.2.3.4:0 - "GET /api/v1/monitors HTTP/1.1" 200')) is True
    assert f.filter(_record('1.2.3.4:0 - "POST /api/v1/auth/login HTTP/1.1" 200')) is True
    # \b keeps /api/ws precise: a route that merely starts with the string
    # is not suppressed (no such route today, but the match stays exact).
    assert f.filter(_record('1.2.3.4:0 - "GET /api/wsx HTTP/1.1" 404')) is True


def test_filter_never_suppresses_exception_tracebacks():
    # The match is on getMessage() only; a record with exc_info whose
    # message does not name a credential path still passes (real failures
    # on these routes must keep logging their stacks).
    f = CredentialPathFilter()
    rec = _record("Exception in ASGI application", exc_info=(ValueError, ValueError("x"), None))
    assert f.filter(rec) is True


# --- Installation on the uvicorn loggers ----------------------------------------------


def test_install_is_idempotent_and_targets_both_uvicorn_loggers():
    install_credential_log_filters()
    install_credential_log_filters()
    for name in ("uvicorn.access", "uvicorn.error"):
        target = logging.getLogger(name)
        installed = [f for f in target.filters if isinstance(f, CredentialPathFilter)]
        assert len(installed) == 1, name


def test_app_main_installation_suppresses_uvicorn_style_records():
    """End-to-end through the real logger objects: records formatted the
    way uvicorn formats them (h11 access line, WS handshake line) never
    reach a handler when they name a credential path."""
    captured: list[str] = []

    class Capture(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            captured.append(record.getMessage())

    access = logging.getLogger("uvicorn.access")
    error = logging.getLogger("uvicorn.error")
    prev_levels = (access.level, error.level)
    access.setLevel(logging.INFO)
    error.setLevel(logging.INFO)
    handlers = []
    try:
        for logger in (access, error):
            handler = Capture()
            logger.addHandler(handler)
            handlers.append((logger, handler))
        # Credential-bearing lines (as uvicorn logs them):
        access.info('%s - "%s %s HTTP/%s" %d', "1.2.3.4:0", "GET", "/api/v1/ping/t", "1.1", 200)
        access.info('%s - "%s %s HTTP/%s" %d', "1.2.3.4:0", "POST", "/api/v1/ingest/t", "1.1", 201)
        error.info('%s - "WebSocket %s" [accepted]', "1.2.3.4:5", "/api/ws")
        # Ordinary line that must survive:
        access.info('%s - "%s %s HTTP/%s" %d', "1.2.3.4:0", "GET", "/api/v1/monitors", "1.1", 200)
    finally:
        for logger, handler in handlers:
            logger.removeHandler(handler)
        access.level, error.level = prev_levels

    assert captured == ['1.2.3.4:0 - "GET /api/v1/monitors HTTP/1.1" 200']


# --- nginx config assertions (the issue's requested config test) ----------------------


def _location_block(conf: str, location: str) -> str:
    """Extract a (non-nested) nginx location block body by its header."""
    pattern = re.compile(
        r"location\s+" + re.escape(location) + r"\s*\{(?P<body>[^}]*)\}"
    )
    match = pattern.search(conf)
    assert match is not None, f"location {location!r} not found in nginx.conf"
    return match.group("body")


def _assert_access_log_off(block: str, location: str) -> None:
    assert re.search(r"^\s*access_log\s+off\s*;", block, re.M), location


@requires_nginx_conf
def test_nginx_ws_locations_disable_access_log():
    conf = NGINX_CONF.read_text()
    for location in ("= /api/ws", "/api/ws/"):
        _assert_access_log_off(_location_block(conf, location), location)


@requires_nginx_conf
def test_nginx_ping_and_ingest_locations_disable_access_log():
    conf = NGINX_CONF.read_text()
    # Ingest still proxies to FastAPI; ping moved to the Rust backend in
    # Phase 3b but keeps the same credential log suppression.
    for location, upstream in (
        ("/api/v1/ping/", "pulsegrid_rust"),
        ("/api/v1/ingest/", "pulsegrid_backend"),
    ):
        block = _location_block(conf, location)
        _assert_access_log_off(block, location)
        assert f"proxy_pass http://{upstream};" in block, location


@requires_nginx_conf
def test_nginx_http_level_access_log_stays_enabled():
    """The fix is scoped to credential-bearing routes: the http-level
    access log (and every other location) must keep logging."""
    conf = NGINX_CONF.read_text()
    assert re.search(
        r"^\s*access_log\s+/var/log/nginx/access\.log\s+main\s*;", conf, re.M
    )
    # The generic /api/ location must NOT be silenced wholesale.
    assert "access_log" not in _location_block(conf, "/api/")
