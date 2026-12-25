"""Issue #203: never-expiring capability tokens in URL paths must not
reach access logs — on-call calendar feed + dashboard share view.

Extends the #79 mechanism (``app.core.accesslog.CredentialPathFilter`` +
nginx ``access_log off``) to the two remaining credential-in-path
surfaces:

- ``GET /api/v1/oncall/calendar/<token>.ics`` — the public ICS feed
  (pretty URL ``/status/oncall/<token>.ics``). The token is minted with
  ``secrets.token_urlsafe(32)``, never expires, and is the sole
  credential for the schedule feed (revocation only via DELETE).
- ``GET /api/v1/public/dashboards/<share_token>`` — the public dashboard
  share view (frontend page ``/d/<share_token>``). ``share_token`` is
  minted with ``secrets.token_urlsafe(24)``, never expires, and is the
  sole capability credential — already redacted on member reads per #92,
  which made the access log the one remaining plaintext copy.

Suppression stays scoped (the #79 invariant): ordinary and authenticated
sibling routes keep their access logs — ``/api/v1/oncall/schedules/
<id>/calendar-token`` (the authenticated mint/revoke routes),
``/api/v1/dashboards/...`` (member routes), the http-level nginx access
log, and the generic ``/api/`` location all stay as they were. Exception
tracebacks (``exc_info``) on these routes still log because the filter
matches ``getMessage()`` only.
"""
import logging
import re
from pathlib import Path

import pytest

from app.core.accesslog import CredentialPathFilter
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


CALENDAR_TOKEN = "CALfeedTOK99notarealsecret"
SHARE_TOKEN = "SHAREtok99notarealsecret"


# --- CredentialPathFilter: the two #203 surfaces are suppressed ----------------


def test_filter_drops_calendar_and_share_access_lines():
    f = CredentialPathFilter()
    assert (
        f.filter(
            _record(
                f'1.2.3.4:0 - "GET /api/v1/oncall/calendar/{CALENDAR_TOKEN}.ics '
                f'HTTP/1.1" 200'
            )
        )
        is False
    )
    assert (
        f.filter(
            _record(
                f'1.2.3.4:0 - "GET /api/v1/public/dashboards/{SHARE_TOKEN} '
                f'HTTP/1.1" 200'
            )
        )
        is False
    )
    # A 404 on the same paths still carries the (wrong) token in the
    # request target — it must not reach the logs either.
    assert (
        f.filter(
            _record(
                f'1.2.3.4:0 - "GET /api/v1/oncall/calendar/{CALENDAR_TOKEN}.ics '
                f'HTTP/1.1" 404'
            )
        )
        is False
    )
    assert (
        f.filter(
            _record(
                f'1.2.3.4:0 - "GET /api/v1/public/dashboards/{SHARE_TOKEN} '
                f'HTTP/1.1" 404'
            )
        )
        is False
    )


def test_filter_resolves_lazy_format_args_for_new_paths():
    # uvicorn's access line is logged as (format, args); the credential
    # path only appears after %-substitution (same mechanism as #79).
    f = CredentialPathFilter()
    rec = _record(
        '%s - "%s %s HTTP/%s" %d',
        "1.2.3.4:0",
        "GET",
        f"/api/v1/oncall/calendar/{CALENDAR_TOKEN}.ics",
        "1.1",
        200,
    )
    assert f.filter(rec) is False
    rec = _record(
        '%s - "%s %s HTTP/%s" %d',
        "1.2.3.4:0",
        "GET",
        f"/api/v1/public/dashboards/{SHARE_TOKEN}",
        "1.1",
        200,
    )
    assert f.filter(rec) is False


def test_filter_keeps_sibling_and_ordinary_routes():
    f = CredentialPathFilter()
    # Authenticated oncall schedule routes (mint/revoke) keep logging —
    # their request paths carry no token.
    assert (
        f.filter(
            _record(
                '1.2.3.4:0 - "POST /api/v1/oncall/schedules/7/calendar-token '
                'HTTP/1.1" 200'
            )
        )
        is True
    )
    assert (
        f.filter(
            _record(
                '1.2.3.4:0 - "DELETE /api/v1/oncall/schedules/7/calendar-token '
                'HTTP/1.1" 204'
            )
        )
        is True
    )
    # Member-facing dashboard routes keep logging.
    assert (
        f.filter(_record('1.2.3.4:0 - "GET /api/v1/dashboards HTTP/1.1" 200')) is True
    )
    assert (
        f.filter(
            _record('1.2.3.4:0 - "GET /api/v1/dashboards/3/data HTTP/1.1" 200')
        )
        is True
    )
    # Ordinary routes keep logging.
    assert (
        f.filter(_record('1.2.3.4:0 - "GET /api/v1/monitors HTTP/1.1" 200')) is True
    )
    # The new prefixes must not over-match: a path that merely starts with
    # the prefix string but is not under it (no trailing slash) is not
    # suppressed — mirrors the /api/wsx precision pin from #79.
    assert (
        f.filter(
            _record('1.2.3.4:0 - "GET /api/v1/oncall/calendartokens HTTP/1.1" 404')
        )
        is True
    )
    assert (
        f.filter(
            _record('1.2.3.4:0 - "GET /api/v1/public/dashboardsX HTTP/1.1" 404')
        )
        is True
    )


def test_filter_never_suppresses_exception_tracebacks_on_new_routes():
    # Uvicorn logs ASGI exceptions as "Exception in ASGI application" with
    # exc_info — the message does not name the path, so the filter passes
    # it through and the traceback still logs. A real failure on the
    # calendar feed or the share view must not be silently swallowed.
    f = CredentialPathFilter()
    rec = _record(
        "Exception in ASGI application",
        exc_info=(ValueError, ValueError("boom"), None),
    )
    assert f.filter(rec) is True


def test_app_main_installation_suppresses_calendar_and_share_lines():
    """End-to-end through the real logger objects: records formatted the
    way uvicorn formats them never reach a handler when they name a #203
    credential path; ordinary lines and exception tracebacks do."""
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
        access.info(
            '%s - "%s %s HTTP/%s" %d',
            "1.2.3.4:0",
            "GET",
            f"/api/v1/oncall/calendar/{CALENDAR_TOKEN}.ics",
            "1.1",
            200,
        )
        access.info(
            '%s - "%s %s HTTP/%s" %d',
            "1.2.3.4:0",
            "GET",
            f"/api/v1/public/dashboards/{SHARE_TOKEN}",
            "1.1",
            200,
        )
        # Ordinary line that must survive:
        access.info(
            '%s - "%s %s HTTP/%s" %d',
            "1.2.3.4:0",
            "GET",
            "/api/v1/monitors",
            "1.1",
            200,
        )
        # Exception traceback on a credential route must survive (its
        # message does not name the path; exc_info is never inspected):
        error.error(
            "Exception in ASGI application",
            exc_info=(ValueError, ValueError("boom"), None),
        )
    finally:
        for logger, handler in handlers:
            logger.removeHandler(handler)
        access.level, error.level = prev_levels

    assert captured == [
        '1.2.3.4:0 - "GET /api/v1/monitors HTTP/1.1" 200',
        "Exception in ASGI application",
    ]


# --- nginx config assertions --------------------------------------------------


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
def test_nginx_oncall_calendar_locations_disable_access_log():
    conf = NGINX_CONF.read_text()
    # Pretty URL /status/oncall/{token}.ics.
    pretty = _location_block(
        conf, r'~ "^/status/oncall/(?<token>[^/]+)\.ics/?$"'
    )
    _assert_access_log_off(pretty, "status/oncall pretty URL")
    # Cut over to the Rust backend in Phase 4b, preserving the .ics
    # rewrite to the /api/v1/oncall/calendar/ feed path.
    assert "proxy_pass http://pulsegrid_rust/api/v1/oncall/calendar/$token.ics" in pretty
    # Direct API path — dedicated prefix location (still log-suppressed).
    direct = _location_block(conf, "/api/v1/oncall/calendar/")
    _assert_access_log_off(direct, "/api/v1/oncall/calendar/")
    assert "proxy_pass http://pulsegrid_rust;" in direct


@requires_nginx_conf
def test_nginx_public_dashboards_locations_disable_access_log():
    conf = NGINX_CONF.read_text()
    # Data XHR /api/v1/public/dashboards/{share_token} — dedicated prefix
    # location; cut over to the Rust backend in Phase 5 (no URI component,
    # so the original request URI passes through unchanged).
    api = _location_block(conf, "/api/v1/public/dashboards/")
    _assert_access_log_off(api, "/api/v1/public/dashboards/")
    assert "proxy_pass http://pulsegrid_rust;" in api
    # Share page view /d/{token} — proxying stays identical to the /
    # catch-all (frontend upstream, original URI passed through).
    page = _location_block(conf, r'~ "^/d/[^/]+/?$"')
    _assert_access_log_off(page, "/d/{token} page")
    assert "proxy_pass http://pulsegrid_frontend;" in page


@requires_nginx_conf
def test_nginx_scoping_invariants_hold():
    """#203 suppression is scoped, not wholesale (the #79 invariant,
    restated here because the new prefix locations sit alongside the
    generic /api/ block): the http-level access log stays on and /api/
    is not silenced."""
    conf = NGINX_CONF.read_text()
    assert re.search(
        r"^\s*access_log\s+/var/log/nginx/access\.log\s+main\s*;", conf, re.M
    )
    assert "access_log" not in _location_block(conf, "/api/")
