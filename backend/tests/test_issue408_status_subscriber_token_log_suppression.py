"""Issue #408: status-subscribe confirm/unsubscribe capability tokens must
not reach the nginx or uvicorn access logs.

The public status page's subscriber flows carry a **capability token in the
request URL** on three routes, none of which was in either suppression layer:

- ``GET /api/v1/status/<slug>/subscribe/confirm?token=…`` — the issue #98
  double opt-in link the confirmation email carries. ``status_subscribers.py``
  builds it as ``/api/v1/status/{org.slug}/subscribe/confirm?token={…}``.
  Single-use: consumed on success, so a replay 404s.
- ``GET /api/v1/status/<slug>/unsubscribe?token=…`` — the legacy GET
  unsubscribe, same query-string carrier.
- ``POST /api/v1/public/status/<org_slug>/unsubscribe/<token>`` — the same
  deactivation with the token in a **path** segment.

Both are capability credentials: leaking the confirm token lets anyone with
log-read access complete an opt-in the address owner never performed (exactly
the harm #98/#122 were filed to prevent), and leaking the unsubscribe token
lets them opt an address out. ``uvicorn.access`` logs the full request target
— query string included — and nginx's http-level ``main`` format logs the full
request line, so both layers wrote the plaintext.

This is the same defect class as #79 (WS access JWT), #203 (on-call calendar
and dashboard share tokens) and #222 (percent-encoded variants); the
status-subscriber surfaces were simply never added. It is orthogonal to #403,
which hashed ``confirm_token`` **at rest**: hashing at rest does not remove
the plaintext from the URL, and the URL is what gets logged.

Scope pins (each is a "do not widen this" constraint from the issue, tested
below rather than merely asserted):

- The fix adds route-shape alternatives to ``_CREDENTIAL_PATH`` and two regex
  nginx locations — never a bare ``/api/v1/status/`` or ``/api/v1/public/
  status/`` prefix. Such a prefix would silence the public status page
  (``GET /api/v1/status/<slug>``), its badge/feed/history routes, the public
  history/calendar/maintenance routes and the tokenless ``POST …/subscribe``,
  destroying access logging for the whole public surface.
  ``/api/v1/status-subscribers`` (authenticated, member-facing) must survive
  too — which is why the alternative requires a slash-delimited ``[^/]+``
  segment after ``/api/v1/status/`` rather than a bare ``/api/v1/status``.
- Token storage and matching are untouched: ``unsubscribe_token`` is still
  compared by plaintext equality and ``confirm_token`` by digest. That is a
  separate defect and explicitly out of scope here.
- ``/status/oncall/<token>.ics`` is not a gap: nginx serves it and it never
  reaches uvicorn.
"""
import logging
import re
from urllib.parse import unquote

import pytest
from starlette.routing import Match

from app.core.accesslog import CredentialPathFilter
from app.main import app  # noqa: F401 — importing installs the uvicorn log filters

# nginx's location-selection model lives in exactly one place in this repo
# (test_issue209_http_security_headers.py): it parses nginx.conf with real
# brace matching and resolves a URI through nginx's own order — exact ``=``,
# then longest plain prefix, then regex locations in declaration order. The
# property this file needs is a property of *that* resolver (do the new regex
# locations actually WIN for a token URI, and LOSE for their siblings), so it
# is reused rather than forked into a second, drift-prone copy. Its
# ``requires_nginx_conf`` marker is reused for the same reason: these
# assertions must skip under exactly the same conditions as the header ones.
from tests.test_issue209_http_security_headers import (
    NGINX_CONF,
    _location_entries,
    _pick_location,
    _server_bodies,
    _strip_comments,
    _to_python_regex,
    requires_nginx_conf,
)

CONFIRM_TOKEN = "CFMtok99notarealsecret"
UNSUB_TOKEN = "UNStok99notarealsecret"


def _record(msg: str, *args, exc_info=None) -> logging.LogRecord:
    return logging.LogRecord(
        "uvicorn.access", logging.INFO, __file__, 1, msg, args, exc_info
    )


def _access_line(raw_target: str, method: str = "GET", status: int = 200) -> str:
    """An ``uvicorn.access`` line shaped exactly as h11_impl emits it:
    ``'%s - "%s %s HTTP/%s" %d'`` with the raw target substituted in."""
    return f'1.2.3.4:5678 - "{method} {raw_target} HTTP/1.1" {status}'


def _match_level(raw_target: str, *, method: str = "GET") -> str:
    """Report what the ASGI router does with a raw request target.

    Same device as #222's, adapted for a target carrying a query string.
    uvicorn keeps the path and the query in SEPARATE scope keys, so the target
    is split on the first ``?`` and only the path half is decoded once for
    routing (``raw_path`` keeps the encoded bytes, which is what makes #222's
    encoded-slug cases work). Without this split the ``?token=…`` would end up
    inside ``scope["path"]`` and every token route would report NONE — a
    vacuous "the path does not route" that would make the suppression
    assertions below meaningless rather than meaningful.
    """
    path_part, _sep, query = raw_target.partition("?")
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": unquote(path_part),
        "raw_path": path_part.encode("ascii"),
        "query_string": query.encode(),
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


# --- The premise: the three surfaces really exist and really route -------------------

# The three #408 surfaces, exactly as a client requests them.
TOKEN_TARGETS = [
    pytest.param(
        f"/api/v1/status/acme/subscribe/confirm?token={CONFIRM_TOKEN}",
        "GET",
        id="confirm-query-token",
    ),
    pytest.param(
        f"/api/v1/status/acme/unsubscribe?token={UNSUB_TOKEN}",
        "GET",
        id="unsubscribe-query-token",
    ),
    pytest.param(
        f"/api/v1/public/status/acme/unsubscribe/{UNSUB_TOKEN}",
        "POST",
        id="public-unsubscribe-path-token",
    ),
]

# Variants of the same three surfaces that must be suppressed for the same
# reason. A trailing slash is the interesting one: Starlette 307-redirects it,
# so the token is NOT consumed, yet the redirect's request line still carries
# it. A WRONG token is a secret too — it was typed into the URL — and a 404
# request line is still a log line (#222 pins the same rule for ping/calendar).
TOKEN_TARGET_VARIANTS = [
    pytest.param(
        f"/api/v1/status/acme/subscribe/confirm/?token={CONFIRM_TOKEN}",
        "GET",
        id="confirm-trailing-slash",
    ),
    pytest.param(
        f"/api/v1/status/acme/unsubscribe/?token={UNSUB_TOKEN}",
        "GET",
        id="unsubscribe-trailing-slash",
    ),
    pytest.param(
        f"/api/v1/public/status/acme/unsubscribe/{UNSUB_TOKEN}/",
        "POST",
        id="public-unsub-trailing-slash",
    ),
    pytest.param(
        f"/api/v1/status/acme/subscribe/confirm?token={CONFIRM_TOKEN}&src=email",
        "GET",
        id="confirm-extra-query-param",
    ),
    pytest.param(
        "/api/v1/status/acme/unsubscribe?token=WRONGtok99", "GET", id="unsubscribe-wrong-token"
    ),
    pytest.param(
        "/api/v1/public/status/acme/unsubscribe/WRONGtok99", "POST", id="public-unsub-wrong-token"
    ),
    pytest.param(
        "/api/v1/status/acme/subscribe/confirm?token=WRONGtok99", "GET", id="confirm-wrong-token"
    ),
]

# Percent-encoded slugs: #222's mechanism restated for #408. The router decodes
# the raw target exactly once, so these reach the token routes while uvicorn
# logs the encoded form a raw-only match would miss.
ENCODED_TOKEN_TARGETS = [
    pytest.param(
        f"/api/v1/status%2Facme%2Funsubscribe?token={UNSUB_TOKEN}",
        "GET",
        id="encoded-slug-unsubscribe",
    ),
    pytest.param(
        f"/api/v1/public/status%2Facme%2Funsubscribe%2F{UNSUB_TOKEN}",
        "POST",
        id="encoded-slug-public-unsubscribe",
    ),
]

# The over-suppression guard (constraint 3). The third value records whether
# the target is a real route, and test_guard_targets_actually_route pins that
# half explicitly — an implicit premise is how a guard test goes vacuous.
GUARD_TARGETS = [
    # Public status page and its tokenless siblings: the whole point of
    # refusing a bare /api/v1/status/ prefix.
    pytest.param("/api/v1/status/acme", "GET", True, id="public-status-page"),
    pytest.param("/api/v1/status/acme/badge.svg", "GET", True, id="badge-svg"),
    pytest.param("/api/v1/status/acme/feed.xml", "GET", True, id="feed-xml"),
    pytest.param("/api/v1/status/acme/history.json", "GET", True, id="history-json"),
    # Subscribe carries the email in the BODY, so its URL has no token.
    pytest.param("/api/v1/status/acme/subscribe", "POST", True, id="subscribe-post"),
    pytest.param(
        "/api/v1/public/status/acme/subscribe", "POST", True, id="public-subscribe-post"
    ),
    # Authenticated, member-facing subscriber routes. A bare /api/v1/status
    # prefix matches these too — which is why the alternative demands a
    # slash-delimited segment after /api/v1/status/.
    pytest.param("/api/v1/status-subscribers", "GET", True, id="subscriber-list"),
    pytest.param(
        "/api/v1/status-subscribers/notifications", "GET", True, id="subscriber-notifs"
    ),
    pytest.param(
        "/api/v1/status-subscribers/7", "DELETE", True, id="subscriber-delete"
    ),
    # Public status surface under /api/v1/public/status/.
    pytest.param("/api/v1/public/status/acme/history", "GET", True, id="public-history"),
    pytest.param(
        "/api/v1/public/status/acme/calendar", "GET", True, id="public-calendar"
    ),
    pytest.param(
        "/api/v1/public/status/acme/maintenance", "GET", True, id="public-maintenance"
    ),
    pytest.param(
        "/api/v1/public/status/acme/maintenance.ics", "GET", True, id="public-maint-ics"
    ),
    # \b precision: a longer word that merely starts with the route name is
    # neither a route nor a credential carrier, and must keep logging.
    pytest.param(
        "/api/v1/status/acme/unsubscribeXYZ", "GET", False, id="prefix-precision"
    ),
    pytest.param(
        "/api/v1/status/acme/subscribe/confirmed", "GET", False, id="suffix-precision"
    ),
]


@pytest.mark.parametrize("raw,method", [(p.values[0], p.values[1]) for p in TOKEN_TARGETS])
def test_token_targets_actually_route(raw, method):
    """Without this the whole issue would be moot: a path the router 404s
    carries no live credential, and "suppressing" it would prove nothing."""
    assert _match_level(raw, method=method) == "FULL", raw


def _redirect_slash_target(raw: str) -> str | None:
    """The target Starlette's ``redirect_slashes`` retries with, or ``None``.

    ``route.matches()`` does NOT model that retry. Starlette 1.10 checks
    trailing slashes in ``Router.app`` (routing.py:720) *after* the
    ``route.matches`` loop has already returned NONE: it strips the trailing
    ``/``, re-matches, and on any non-NONE result returns a ``RedirectResponse``
    (307) instead of a 404. So a trailing-slash token URL reads as NONE here
    while a real request still reaches the app — and uvicorn logs the ORIGINAL
    request line, token included, for that 307. Modelling the retry keeps this
    probe honest about production behaviour rather than quietly weakening the
    assertion to "FULL or PARTIAL".
    """
    path, sep, query = raw.partition("?")
    if not path.endswith("/"):
        return None
    return path[:-1] + (sep + query if sep else "")


@pytest.mark.parametrize(
    "raw,method", [(p.values[0], p.values[1]) for p in TOKEN_TARGET_VARIANTS]
)
def test_token_variants_are_real_request_shapes(raw, method):
    """The variants must be shapes a client can actually produce, not invented
    strings: each either routes FULL directly, or is a trailing-slash form that
    Starlette 307-redirects to a FULL route. A target that routes nowhere is a
    fabricated target and would make the suppression assertions below vacuous.
    """
    level = _match_level(raw, method=method)
    if level == "NONE":
        retry = _redirect_slash_target(raw)
        assert retry is not None, f"{raw} routes nowhere"
        assert _match_level(retry, method=method) == "FULL", retry
    else:
        assert level == "FULL", f"{raw} routed {level}"


@pytest.mark.parametrize(
    "raw,method", [(p.values[0], p.values[1]) for p in ENCODED_TOKEN_TARGETS]
)
def test_encoded_token_targets_actually_route(raw, method):
    assert _match_level(raw, method=method) == "FULL", raw


@pytest.mark.parametrize(
    "raw,method,routes", [(p.values[0], p.values[1], p.values[2]) for p in GUARD_TARGETS]
)
def test_guard_targets_actually_route(raw, method, routes):
    """Pins the guard's premise in BOTH directions: a target listed as a real
    route must route FULL (so its access line is one worth keeping), and a
    target listed as a non-route must NOT (so ``_match_level`` discriminates
    instead of reporting FULL for everything)."""
    level = _match_level(raw, method=method)
    assert level == ("FULL" if routes else "NONE"), f"{raw} routed {level}"


def test_matcher_control_rejects_a_bogus_target():
    """Anti-vacuity for ``_match_level`` itself: it is not a constant."""
    assert _match_level("/api/v1/definitely-not-a-credential-route") == "NONE"


# --- The fix: the three #408 surfaces are dropped -----------------------------------


@pytest.mark.parametrize("raw,method", [(p.values[0], p.values[1]) for p in TOKEN_TARGETS])
def test_filter_drops_status_subscriber_token_lines(raw, method):
    f = CredentialPathFilter()
    assert f.filter(_record(_access_line(raw, method=method))) is False, raw


@pytest.mark.parametrize(
    "raw,method", [(p.values[0], p.values[1]) for p in TOKEN_TARGET_VARIANTS]
)
def test_filter_drops_token_variants_including_wrong_token_and_error_statuses(raw, method):
    f = CredentialPathFilter()
    assert f.filter(_record(_access_line(raw, method=method))) is False, raw
    # A rejected request still logged the token that was presented, and a 500
    # still logged the request line (#222 pins the same rule for 404s).
    assert f.filter(_record(_access_line(raw, method=method, status=404))) is False, raw
    assert f.filter(_record(_access_line(raw, method=method, status=500))) is False, raw


@pytest.mark.parametrize(
    "raw,method", [(p.values[0], p.values[1]) for p in ENCODED_TOKEN_TARGETS]
)
def test_filter_drops_encoded_slug_token_lines(raw, method):
    f = CredentialPathFilter()
    assert f.filter(_record(_access_line(raw, method=method))) is False, raw


def test_filter_resolves_lazy_format_args_for_token_routes():
    # uvicorn logs (format, args); the target only exists after %-substitution,
    # so the match must run on getMessage() rather than record.msg.
    f = CredentialPathFilter()
    for raw, method in (
        (f"/api/v1/status/acme/subscribe/confirm?token={CONFIRM_TOKEN}", "GET"),
        (f"/api/v1/status/acme/unsubscribe?token={UNSUB_TOKEN}", "GET"),
        (f"/api/v1/public/status/acme/unsubscribe/{UNSUB_TOKEN}", "POST"),
    ):
        rec = _record(
            '%s - "%s %s HTTP/%s" %d', "1.2.3.4:5678", method, raw, "1.1", 200
        )
        assert f.filter(rec) is False, raw


def test_filter_drops_token_lines_even_when_the_route_errored():
    # A 500 on the confirm route still puts the token in the request target.
    f = CredentialPathFilter()
    rec = _record(
        _access_line(
            f"/api/v1/status/acme/subscribe/confirm?token={CONFIRM_TOKEN}", status=500
        )
    )
    assert f.filter(rec) is False


# --- Scoping: the public status surface must keep logging (constraint 3) -------------


@pytest.mark.parametrize(
    "raw,method,_routes", [(p.values[0], p.values[1], p.values[2]) for p in GUARD_TARGETS]
)
def test_filter_keeps_non_credential_status_routes(raw, method, _routes):
    """The over-suppression guard. A bare ``/api/v1/status/`` or
    ``/api/v1/public/status/`` prefix fails every one of these, and with it the
    access logging for the entire public status surface plus the authenticated
    subscriber routes."""
    f = CredentialPathFilter()
    assert f.filter(_record(_access_line(raw, method=method))) is True, raw


def test_filter_keeps_an_encoded_non_credential_status_route():
    """The #222 decode pass must not turn the guard list into a bypass: a target
    that decodes to a NON-credential status route keeps logging, while the
    encoded token routes above are still dropped."""
    f = CredentialPathFilter()
    assert f.filter(_record(_access_line("/api/v1/status%2Facme"))) is True
    assert f.filter(_record(_access_line("/api/v1/public/status%2Facme%2Fhistory"))) is True
    assert f.filter(_record(_access_line("/api/v1/status%2Facme%2Fbadge.svg"))) is True


def test_filter_still_drops_the_five_pre_existing_families():
    """Additivity pin: #79/#203/#222 suppression is unchanged at this head —
    the #408 alternatives are additive, never a replacement."""
    f = CredentialPathFilter()
    for raw in (
        f"/api/v1/ping/{CONFIRM_TOKEN}",
        f"/api/v1/ingest/{CONFIRM_TOKEN}",
        f"/api/v1/oncall/calendar/{CONFIRM_TOKEN}.ics",
        f"/api/v1/public/dashboards/{CONFIRM_TOKEN}",
        "/api/ws",
    ):
        assert f.filter(_record(_access_line(raw))) is False, raw
    # ...but \b keeps /api/ws precise: a longer word does not inherit the rule.
    assert f.filter(_record(_access_line("/api/wsx"))) is True


def test_filter_never_suppresses_exception_tracebacks():
    # exc_info is never inspected, so a real failure still logs its stack even
    # though the request line on a token route was dropped.
    f = CredentialPathFilter()
    boom = ValueError("failed confirming the status subscription")
    rec = _record("Exception in ASGI application", exc_info=(ValueError, boom, None))
    assert f.filter(rec) is True


def test_app_main_installation_suppresses_token_lines_end_to_end():
    """Through the real logger objects: the three #408 lines never reach a
    handler, while the public status page and an ordinary API line do."""
    captured: list[str] = []

    class Capture(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            captured.append(record.getMessage())

    access = logging.getLogger("uvicorn.access")
    prev_level = access.level
    handler = Capture()
    try:
        access.setLevel(logging.INFO)
        access.addHandler(handler)
        for method, target in (
            ("GET", f"/api/v1/status/acme/subscribe/confirm?token={CONFIRM_TOKEN}"),
            ("GET", f"/api/v1/status/acme/unsubscribe?token={UNSUB_TOKEN}"),
            ("POST", f"/api/v1/public/status/acme/unsubscribe/{UNSUB_TOKEN}"),
            # Must survive: the public status page and an ordinary API route.
            ("GET", "/api/v1/status/acme"),
            ("GET", "/api/v1/monitors"),
        ):
            access.info('%s - "%s %s HTTP/%s" %d', "1.2.3.4:5678", method, target, "1.1", 200)
    finally:
        access.removeHandler(handler)
        access.level = prev_level

    assert captured == [
        '1.2.3.4:5678 - "GET /api/v1/status/acme HTTP/1.1" 200',
        '1.2.3.4:5678 - "GET /api/v1/monitors HTTP/1.1" 200',
    ]


# --- nginx: the ingress layer, resolved through nginx's own matching order -----------


def _nginx_locations() -> list[tuple[str, str]]:
    """``(params, body)`` for every location in every server block, in
    declaration order — the order nginx tries regex locations in."""
    conf = _strip_comments(NGINX_CONF.read_text())
    entries: list[tuple[str, str]] = []
    for server_body in _server_bodies(conf):
        entries.extend(_location_entries(server_body))
    assert entries, "no location block found in nginx.conf"
    return entries


def _new_locations() -> list[tuple[str, str]]:
    """The two locations #408 added. Identified by their regex source rather
    than by index, so a reordering cannot silently retarget these assertions."""
    return [
        (params, body)
        for params, body in _nginx_locations()
        if params.startswith("~") and "/api/v1/" in params and "status" in params
    ]


# URIs nginx matches locations against — the request path only, query string
# excluded (nginx does not include it in the URI it matches).
NGINX_TOKEN_URIS = [
    "/api/v1/status/acme/subscribe/confirm",
    "/api/v1/status/acme/unsubscribe",
    "/api/v1/public/status/acme/unsubscribe/UNStok99notarealsecret",
    # The trailing-slash variant a mail client or scanner may produce, which
    # the app 307-redirects and which therefore still logs the token.
    "/api/v1/status/acme/unsubscribe/",
    "/api/v1/public/status/acme/unsubscribe/UNStok99notarealsecret/",
]

NGINX_SIBLING_URIS = [
    "/api/v1/status/acme",
    "/api/v1/status/acme/badge.svg",
    "/api/v1/status/acme/feed.xml",
    "/api/v1/status/acme/history.json",
    "/api/v1/status/acme/subscribe",
    "/api/v1/status-subscribers",
    "/api/v1/status-subscribers/notifications",
    "/api/v1/status-subscribers/7",
    "/api/v1/public/status/acme/history",
    "/api/v1/public/status/acme/calendar",
    "/api/v1/public/status/acme/maintenance",
    "/api/v1/public/status/acme/maintenance.ics",
    "/api/v1/public/status/acme/subscribe",
    # Rust Phase 3a cut /api/v1/monitors* over to the Rust backend (except
    # browser-runs, which stays on Python) — this Python-only sibling now
    # plays the arbitrary non-status API control instead.
    "/api/v1/monitors/7/browser-runs",
]


@requires_nginx_conf
def test_two_new_locations_exist():
    """Without this the tests below could pass by finding nothing: if the
    nginx half of the fix were reverted, the URI assertions would still pass
    against the generic ``/api/`` location."""
    assert len(_new_locations()) == 2, _new_locations()


@requires_nginx_conf
@pytest.mark.parametrize("uri", NGINX_TOKEN_URIS)
def test_nginx_token_uris_resolve_to_a_regex_location_with_access_log_off(uri):
    """The directive has to land in a block nginx actually SERVES these URIs
    from. ``nginx -t`` cannot show that — it only checks syntax — so this
    resolves each URI through nginx's real selection order and asserts the
    winning location is one of the two new regex blocks with logging off.

    A regex location beats the plain ``/api/`` prefix, so winning here is the
    proof that ``access_log off`` applies instead of the http-level ``main``
    format. ``proxy_pass`` with no URI component forwards the original request
    URI unchanged, exactly as ``/api/`` does.
    """
    resolved = _pick_location(_nginx_locations(), uri)
    assert resolved is not None, f"no location matches {uri}"
    params, body = resolved
    assert params.startswith("~"), (
        f"{uri} resolved to {params!r}, expected one of the two new #408 regex "
        "locations — the token would reach the http-level access log"
    )
    assert re.search(r"(?m)^[ \t]*access_log[ \t]+off[ \t]*;", body), (
        f"location {params!r} serves {uri} but does not turn access_log off"
    )
    assert "proxy_pass http://pulsegrid_rust;" in body, params
    assert "proxy_buffering off;" in body, params
    assert "proxy_cache off;" in body, params


@requires_nginx_conf
@pytest.mark.parametrize("uri", NGINX_TOKEN_URIS)
def test_nginx_token_uris_would_otherwise_have_hit_the_generic_api_location(uri):
    """Counterfactual control for the test above: with the two #408 locations
    SUBTRACTED from the parsed config, each of these URIs must resolve to the
    generic ``/api/`` prefix location.

    That is what makes the regex blocks a genuine override of a prefix match
    rather than the serving of a URI ``/api/`` would never have taken. Asserting
    only ``uri.startswith("/api/")`` would check the input data instead of the
    resolver, and would still pass if every location in the file were deleted.
    """
    new = _new_locations()
    assert new, "the #408 locations are gone, so there is nothing to subtract"
    without_new = [entry for entry in _nginx_locations() if entry not in new]
    assert len(without_new) == len(_nginx_locations()) - len(new), without_new
    resolved = _pick_location(without_new, uri)
    assert resolved is not None, f"no location matches {uri} without the new blocks"
    params, _body = resolved
    # Phase 5 cut the /api/v1/status/ and /api/v1/public/status/ surfaces
    # over to the Rust backend via dedicated prefix locations, so the
    # counterfactual fallback is now that prefix (still a plain prefix
    # match, never a regex) rather than the generic /api/.
    expected_fallback = {
        "/api/v1/status/acme/subscribe/confirm": "/api/v1/status/",
        "/api/v1/status/acme/unsubscribe": "/api/v1/status/",
        "/api/v1/status/acme/unsubscribe/": "/api/v1/status/",
        "/api/v1/public/status/acme/unsubscribe/UNStok99notarealsecret": (
            "/api/v1/public/status/"
        ),
        "/api/v1/public/status/acme/unsubscribe/UNStok99notarealsecret/": (
            "/api/v1/public/status/"
        ),
    }
    assert params.strip() == expected_fallback[uri], (
        f"{uri} resolved to {params!r} once the #408 locations were subtracted, "
        f"expected {expected_fallback[uri]!r} — this control no longer "
        "demonstrates a regex override of a prefix match"
    )


@requires_nginx_conf
@pytest.mark.parametrize("uri", NGINX_SIBLING_URIS)
def test_nginx_sibling_uris_do_not_resolve_to_a_token_regex_location(uri):
    """The nginx-side over-suppression guard: no #408 token regex location
    may take a public-status or member-subscriber route — siblings keep
    their normal (logging) location.

    Phase 5 cut these surfaces over to the Rust backend via dedicated
    prefix locations, so the expected winner is that prefix (or the
    generic ``/api/`` for the browser-runs control) — never a ``~`` regex
    block and never a block that silences the access log.
    """
    expected = {
        "/api/v1/status/acme": "/api/v1/status/",
        "/api/v1/status/acme/badge.svg": "/api/v1/status/",
        "/api/v1/status/acme/feed.xml": "/api/v1/status/",
        "/api/v1/status/acme/history.json": "/api/v1/status/",
        "/api/v1/status/acme/subscribe": "/api/v1/status/",
        "/api/v1/status-subscribers": "= /api/v1/status-subscribers",
        "/api/v1/status-subscribers/notifications": "/api/v1/status-subscribers/",
        "/api/v1/status-subscribers/7": "/api/v1/status-subscribers/",
        "/api/v1/public/status/acme/history": "/api/v1/public/status/",
        "/api/v1/public/status/acme/calendar": "/api/v1/public/status/",
        "/api/v1/public/status/acme/maintenance": "/api/v1/public/status/",
        "/api/v1/public/status/acme/maintenance.ics": "/api/v1/public/status/",
        "/api/v1/public/status/acme/subscribe": "/api/v1/public/status/",
        "/api/v1/monitors/7/browser-runs": "/api/",
    }
    resolved = _pick_location(_nginx_locations(), uri)
    assert resolved is not None, f"no location matches {uri}"
    params, body = resolved
    assert params.strip() == expected[uri], (
        f"{uri} resolved to {params!r} instead of {expected[uri]!r} — a #408 "
        "location is over-matching the public status surface"
    )
    assert not params.startswith("~"), f"{uri} resolved to regex {params!r}"
    assert "access_log off;" not in body, (
        f"location {params!r} serves sibling {uri} but silences the access log"
    )


@requires_nginx_conf
def test_nginx_new_locations_declare_no_add_header():
    """The #209 inheritance trap: one ``add_header`` inside a location drops
    every inherited security header there, silently, with ``nginx -t`` still
    passing. ``access_log off`` is not ``add_header``, so these blocks are safe
    — this pins that they stay that way. (test_issue209 asserts this file-wide
    already; it is restated because these are the blocks most likely to grow
    one.)"""
    for params, body in _new_locations():
        assert "add_header" not in body, f"location {params!r} declares add_header"


@requires_nginx_conf
def test_nginx_token_location_patterns_match_exactly_the_token_shapes():
    """Compiles the two new regexes straight out of the config and runs the
    match/no-match table against them. This is the content-level check that the
    regex itself is right: anchored, single-segment slug, no wider than the
    three routes. ``_pick_location`` proves selection; this proves the pattern."""
    patterns = [
        re.compile(_to_python_regex(params[1:].strip().strip("\"'")))
        for params, _body in _new_locations()
    ]
    assert len(patterns) == 2
    for uri in NGINX_TOKEN_URIS:
        assert any(p.match(uri) for p in patterns), uri
    for uri in NGINX_SIBLING_URIS:
        assert not any(p.match(uri) for p in patterns), uri


@requires_nginx_conf
def test_nginx_scoping_invariants_still_hold():
    """The #79/#203 invariant, restated: the fix is scoped to the token routes,
    so the http-level access log stays on and ``location /api/`` — which serves
    every other API route, including the whole guard list — is NOT silenced."""
    conf = NGINX_CONF.read_text()
    assert re.search(
        r"^\s*access_log\s+/var/log/nginx/access\.log\s+main\s*;", conf, re.M
    )
    api_body = next(
        body for params, body in _nginx_locations() if params.strip() == "/api/"
    )
    assert "access_log" not in api_body, "location /api/ must not be silenced"
