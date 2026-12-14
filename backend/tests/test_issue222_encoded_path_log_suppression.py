"""Issue #222: percent-encoded variants of credential paths must not reach
access logs.

#79 and #203 installed ``CredentialPathFilter`` and made it match the
request target uvicorn logs. That was sufficient only because the target
uvicorn logs and the target the router matches are the same string. They
are not:

- uvicorn logs ``scope["raw_path"]`` — the RAW, still-percent-encoded
  bytes (``get_path_with_query_string`` in ``uvicorn.protocols.utils``,
  used for both the HTTP access line and the WebSocket handshake lines).
- uvicorn builds ``scope["path"]`` for routing by calling ``unquote`` on
  the raw path **exactly once**, in every HTTP implementation (h11,
  httptools, zttp) and every WebSocket implementation. Starlette routes
  on ``scope["path"]``.

So ``GET /api/v1/ping%2F<token>`` is decoded by the router to
``/api/v1/ping/<token>`` — it reaches the never-expiring heartbeat
credential route — while uvicorn still writes the encoded ``%2F`` form to
``uvicorn.access``, which the raw-only regex does not match. The token
lands in aggregated container logs. All five credential families are
exposed the same way (``/api/ws``, ``/api/v1/ping/``,
``/api/v1/ingest/``, ``/api/v1/oncall/calendar/``,
``/api/v1/public/dashboards/``); nginx already suppresses all five, but
the filter exists for direct :8000 access that bypasses nginx, so the gap
is the backend's to close.

The fix matches BOTH the raw and the single-decoded form. Matching the
raw form first keeps the pre-#222 behaviour byte-identical, so the change
can only suppress more than before, never less — and under-suppression is
precisely the leak being fixed. Decoding happens once because that is the
amount of decoding the router applies; ``test_double_encoded_target_does_
not_route`` pins that, and the filter must not suppress a target the
router would 404.

Two deliberate consequences are pinned here rather than left implicit:

- The whole message is decoded, not just the request target, so an
  ordinary route whose QUERY STRING happens to contain an encoded
  credential path is dropped too. For a filter guarding never-expiring
  bearer secrets, losing one ordinary access line is the acceptable
  direction; isolating the target would tie the filter to uvicorn's log
  format, which it does not own.
- ``record.exc_info`` is still never inspected, so a real failure on an
  encoded credential route still logs its traceback.
"""
import logging
from urllib.parse import unquote

import pytest
from starlette.routing import Match

from app.core.accesslog import CredentialPathFilter, install_credential_log_filters
from app.main import app  # noqa: F401 — import installs the uvicorn log filters

NEVER_EXPIRING = "NEVEREXPIRINGtok99notarealsecret"


def _record(msg: str, *args, exc_info=None) -> logging.LogRecord:
    return logging.LogRecord(
        "uvicorn.access", logging.INFO, __file__, 1, msg, args, exc_info
    )


def _access_line(raw_target: str, method: str = "GET", status: int = 200) -> str:
    """An ``uvicorn.access`` line shaped exactly as h11_impl emits it:
    ``'%s - "%s %s HTTP/%s" %d'`` with the raw target substituted in."""
    return f'1.2.3.4:5678 - "{method} {raw_target} HTTP/1.1" {status}'


# The five credential families, each in an encoded variant whose single
# decode lands on the credential-bearing separator the router matches.
# Kept as plain tuples because pytest.param() objects do not unpack to
# their arguments when iterated directly (they iterate as
# (parameters, marks, id)), and the routing tests below loop over them.
_ENCODED_CASES = [
    (f"/api/v1/ping%2F{NEVER_EXPIRING}", "GET", "http", "ping-encoded-slash"),
    (f"/api%2Fv1%2Fping%2F{NEVER_EXPIRING}", "GET", "http", "ping-fully-encoded"),
    (f"/api/v1/ping%2f{NEVER_EXPIRING}", "GET", "http", "ping-lowercase-hex"),
    (f"/api/v1/ingest%2F{NEVER_EXPIRING}", "POST", "http", "ingest-encoded-slash"),
    (
        f"/api/v1/oncall/calendar%2F{NEVER_EXPIRING}.ics",
        "GET",
        "http",
        "calendar-encoded-slash",
    ),
    (
        f"/api/v1/public/dashboards%2F{NEVER_EXPIRING}",
        "GET",
        "http",
        "share-encoded-slash",
    ),
    ("/api%2Fws", "GET", "websocket", "ws-encoded-slash"),
]

ENCODED_CREDENTIAL_TARGETS = [
    pytest.param(raw, method, scope_type, id=cid)
    for raw, method, scope_type, cid in _ENCODED_CASES
]

# Encoded shapes that are NOT credential routes and must keep logging.
ENCODED_NON_CREDENTIAL_TARGETS = [
    "/api/v1/monitors%2Fdata?cursor=%2Fapi%2Fv1",
    "/api/wsx%2Fsub",
    "/api/v1/oncall/calendartokens%2F1",
    "/api/v1/public/dashboardsX%2F1",
    "/api/v1/monitors?q=100%25&tag=a%zz&trunc=%2",
]


# --- The premise: routing decodes once, logging does not decode at all ----------------


def _match_level(raw_target: str, *, method: str = "GET", scope_type: str = "http") -> str:
    """Report what the ASGI router does with a raw request target.

    Mirrors uvicorn's scope construction: ``path`` is the raw target
    decoded exactly once, ``raw_path`` keeps the encoded bytes. This is
    the executable form of the claim the fix rests on — it is what makes
    one ``unquote`` the correct amount of decoding for the filter.
    """
    scope = {
        "type": scope_type,
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": unquote(raw_target),
        "raw_path": raw_target.encode("ascii"),
        "query_string": b"",
        "root_path": "",
        "client": ("127.0.0.1", 1234),
        "server": ("testserver", 80),
        "headers": [],
    }
    levels = set()
    for route in app.routes:
        try:
            level, _ = route.matches(scope)
        except Exception:  # a route that cannot match this scope type at all
            continue
        levels.add(level)
    if Match.FULL in levels:
        return "FULL"
    if Match.PARTIAL in levels:
        return "PARTIAL"
    return "NONE"


@pytest.mark.parametrize("raw,method,scope_type", ENCODED_CREDENTIAL_TARGETS)
def test_encoded_credential_targets_actually_route(raw, method, scope_type):
    """Without this the whole issue would be moot: an encoded variant that
    the router 404s carries a credential nobody can replay through it."""
    assert _match_level(raw, method=method, scope_type=scope_type) == "FULL"


def test_double_encoded_target_does_not_route():
    """Pins the single-decode decision. ``%252F`` decodes once to ``%2F``,
    which is not a separator, so the router 404s the request and the token
    is not a live credential for it. Suppressing this line would be
    over-matching beyond the router's own behaviour."""
    assert _match_level(f"/api/v1/ping%252F{NEVER_EXPIRING}") == "NONE"


def test_bogus_target_does_not_route():
    """Control for the two tests above: the matcher discriminates rather
    than reporting FULL for everything."""
    assert _match_level("/api/v1/definitely-not-a-credential-route") == "NONE"


def test_every_routed_encoded_credential_target_is_suppressed():
    """The two halves of the fix must line up: every encoded target the
    router reaches must also be dropped by the filter, and the raw forms
    that #79/#203 already suppressed must still be dropped."""
    f = CredentialPathFilter()
    for raw, method, scope_type, _cid in _ENCODED_CASES:
        assert _match_level(raw, method=method, scope_type=scope_type) == "FULL", raw
        assert f.filter(_record(_access_line(raw, method=method))) is False, raw
        # And the plain (already-suppressed) form of the same family.
        plain = raw.replace("%2F", "/").replace("%2f", "/")
        assert f.filter(_record(_access_line(plain, method=method))) is False, plain


# --- The fix: encoded variants are dropped -------------------------------------------


@pytest.mark.parametrize("raw,method,scope_type", ENCODED_CREDENTIAL_TARGETS)
def test_filter_drops_encoded_credential_access_lines(raw, method, scope_type):
    f = CredentialPathFilter()
    assert f.filter(_record(_access_line(raw, method=method))) is False, raw


def test_filter_drops_encoded_ws_handshake_lines():
    # uvicorn.error carries the WebSocket handshake accept/reject lines,
    # built by the same get_path_with_query_string on raw_path.
    f = CredentialPathFilter()
    assert f.filter(_record('1.2.3.4:5678 - "WebSocket /api%2Fws" [accepted]')) is False
    assert f.filter(_record('1.2.3.4:5678 - "WebSocket /api%2Fws?token=jwt" 403')) is False


def test_filter_drops_encoded_line_even_on_a_404():
    # A wrong (or double-encoded) token still puts the attacker-chosen
    # string in the request target; the credential-route family is
    # suppressed regardless of the status the route returned.
    f = CredentialPathFilter()
    assert f.filter(_record(_access_line("/api/v1/ping%2Fnope", status=404))) is False
    assert (
        f.filter(
            _record(
                _access_line(f"/api/v1/oncall/calendar%2F{NEVER_EXPIRING}.ics", status=404)
            )
        )
        is False
    )


def test_filter_resolves_lazy_format_args_for_encoded_targets():
    # uvicorn logs (format, args); the encoded target only appears after
    # %-substitution, so the decode must run on getMessage(), not on the
    # format string.
    f = CredentialPathFilter()
    rec = _record(
        '%s - "%s %s HTTP/%s" %d',
        "1.2.3.4:5678",
        "GET",
        f"/api/v1/ping%2F{NEVER_EXPIRING}",
        "1.1",
        200,
    )
    assert f.filter(rec) is False


def test_filter_still_drops_the_raw_forms_first():
    """Additivity pin: the raw check runs before the decode, so anything
    #79/#203 suppressed is still suppressed at this head."""
    f = CredentialPathFilter()
    for raw in (
        f"/api/v1/ping/{NEVER_EXPIRING}",
        f"/api/v1/ingest/{NEVER_EXPIRING}",
        f"/api/v1/oncall/calendar/{NEVER_EXPIRING}.ics",
        f"/api/v1/public/dashboards/{NEVER_EXPIRING}",
        "/api/ws",
    ):
        assert f.filter(_record(_access_line(raw))) is False, raw


# --- Scoping: the decode must not over-match -----------------------------------------


@pytest.mark.parametrize("raw", ENCODED_NON_CREDENTIAL_TARGETS)
def test_filter_keeps_encoded_non_credential_routes(raw):
    f = CredentialPathFilter()
    assert f.filter(_record(_access_line(raw))) is True, raw


def test_double_encoded_target_is_kept():
    # Mirrors test_double_encoded_target_does_not_route from the other
    # side: the filter must not suppress what the router will not route.
    f = CredentialPathFilter()
    assert f.filter(_record(_access_line(f"/api/v1/ping%252F{NEVER_EXPIRING}"))) is True


def test_query_string_carrying_an_encoded_credential_path_is_dropped():
    """Deliberate over-suppression, pinned so it stays a decision.

    The filter decodes the whole message, so an ordinary route whose query
    string happens to contain an encoded credential path is dropped along
    with it. That is the accepted direction for a credential filter — a
    missing access line is recoverable, a replayable never-expiring token
    in shipped container logs is not — and the alternative would mean
    parsing uvicorn's log format inside the filter.
    """
    f = CredentialPathFilter()
    assert (
        f.filter(_record(_access_line("/api/v1/monitors?next=%2Fapi%2Fws"))) is False
    )
    # The same line with the query string left plain is an ordinary route
    # and keeps logging, so this is the encoding that triggers the drop.
    assert f.filter(_record(_access_line("/api/v1/monitors?next=/x"))) is True


def test_malformed_percent_sequences_never_break_or_over_match():
    # unquote() leaves invalid and truncated sequences alone instead of
    # raising, and does not treat "+" as a space, so ordinary targets and
    # broken ones both pass through untouched.
    f = CredentialPathFilter()
    assert f.filter(_record(_access_line("/api/v1/monitors?q=100%"))) is True
    assert f.filter(_record(_access_line("/api/v1/monitors?q=a%zz&b=%2"))) is True
    assert f.filter(_record(_access_line("/api/v1/monitors?q=a+b+c"))) is True


# --- Invariants the existing suites depend on ----------------------------------------


def test_filter_does_not_inspect_exc_info():
    # A real failure on an encoded credential route must still log its
    # stack: exc_info is never part of the match, even when the traceback
    # text itself names a credential path.
    f = CredentialPathFilter()
    boom = ValueError(f"failed handling /api/v1/ping%2F{NEVER_EXPIRING}")
    rec = _record("Exception in ASGI application", exc_info=(ValueError, boom, None))
    assert f.filter(rec) is True


def test_install_is_idempotent_for_both_uvicorn_loggers():
    install_credential_log_filters()
    install_credential_log_filters()
    for name in ("uvicorn.access", "uvicorn.error"):
        target = logging.getLogger(name)
        installed = [f for f in target.filters if isinstance(f, CredentialPathFilter)]
        assert len(installed) == 1, name


def test_app_main_installation_suppresses_encoded_lines_end_to_end():
    """Through the real logger objects: encoded credential lines never
    reach a handler, while an ordinary line and an exception traceback do."""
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
        # Encoded credential lines, exactly as uvicorn formats them.
        access.info(
            '%s - "%s %s HTTP/%s" %d',
            "1.2.3.4:5678",
            "GET",
            f"/api/v1/ping%2F{NEVER_EXPIRING}",
            "1.1",
            200,
        )
        access.info(
            '%s - "%s %s HTTP/%s" %d',
            "1.2.3.4:5678",
            "POST",
            f"/api/v1/ingest%2F{NEVER_EXPIRING}",
            "1.1",
            201,
        )
        access.info(
            '%s - "%s %s HTTP/%s" %d',
            "1.2.3.4:5678",
            "GET",
            f"/api/v1/oncall/calendar%2F{NEVER_EXPIRING}.ics",
            "1.1",
            200,
        )
        error.info('%s - "WebSocket %s" [accepted]', "1.2.3.4:5678", "/api%2Fws")
        # Must survive: an ordinary route, and a traceback on a credential
        # route (its message names no path, and exc_info is never read).
        access.info(
            '%s - "%s %s HTTP/%s" %d',
            "1.2.3.4:5678",
            "GET",
            "/api/v1/monitors",
            "1.1",
            200,
        )
        error.error(
            "Exception in ASGI application",
            exc_info=(ValueError, ValueError("boom"), None),
        )
    finally:
        for logger, handler in handlers:
            logger.removeHandler(handler)
        access.level, error.level = prev_levels

    assert captured == [
        '1.2.3.4:5678 - "GET /api/v1/monitors HTTP/1.1" 200',
        "Exception in ASGI application",
    ]
