"""Issue #417: nginx ``error_log`` records plaintext URL-borne tokens on
upstream failure.

The token-log suppression shipped in #79/#203/#222/#408 covers **access
logs** (``access_log off`` on the credential-bearing locations, plus the
uvicorn-side ``CredentialPathFilter``), but not nginx's ``error_log``. The
single ``error_log /var/log/nginx/error.log warn;`` at the top of
``nginx/nginx.conf`` (main context, inherited by every location) writes the
full request line for upstream failures::

    upstream sent no data while reading response header from upstream,
    client: ..., server: ..., request: "GET /api/v1/ping/<TOKEN> HTTP/1.1", ...

So the same capability tokens the access-log suppression was written to keep
out of aggregated container logs — heartbeat pings, inbound ingest, on-call
calendar feeds, dashboard share tokens, status-subscriber confirm/unsubscribe
tokens, and WebSocket handshakes — leaked back in through the error log on
exactly the failure path (502/504) where operators look first.

The fix mirrors the access-log layer at the location level: every location
that already suppresses the access log for a credential-bearing URL also
declares ``error_log /dev/null;``, discarding the request-line-bearing error
record for that location only. nginx's ``error_log`` is inheritable — a
location-level directive overrides the inherited main-context one for that
location — so every other location keeps ``warn``-level upstream-failure
diagnostics in ``/var/log/nginx/error.log``. The trade-off, documented in
``nginx.conf``: upstream-failure diagnostics are lost *only* for the
token-bearing routes, where the request line itself is the credential.

Pinned here:

1. Every credential-bearing URI (the same set the ``access_log off``
   locations cover) resolves — through nginx's own location-selection
   order — to a location declaring ``error_log /dev/null;`` (and still
   ``access_log off;``).
2. Non-token locations declare no ``error_log`` override at all, so they
   keep inheriting the main-context ``warn`` file logging.
3. The config-wide ``error_log`` inventory is exactly: one main-context
   ``/var/log/nginx/error.log warn;`` plus ``/dev/null`` directives inside
   token locations — no location re-enables a real file at a level that
   would emit request lines.
"""
import re

import pytest

from tests.test_issue209_http_security_headers import (
    NGINX_CONF,
    _location_entries,
    _pick_location,
    _server_bodies,
    _strip_comments,
    requires_nginx_conf,
)

TOKEN = "S3cretTokenNotARealSecret"

#: Request paths (query string excluded — nginx matches locations against
#: the URI only) whose URL may carry a credential. This is the union of the
#: ``access_log off`` locations in nginx.conf: the WS handshake, the
#: ping/ingest token prefixes, the on-call calendar and dashboard-share
#: prefixes, the two #408 status-subscriber regexes, the pretty
#: ``/status/oncall/<token>.ics`` feed, the ``/d/<token>`` share page, and
#: the OIDC SSO prefix (callback codes, states, and link tokens).
TOKEN_URIS = [
    "/api/ws",
    "/api/ws/socket",
    f"/api/v1/ping/{TOKEN}",
    f"/api/v1/ingest/{TOKEN}",
    f"/api/v1/oncall/calendar/{TOKEN}.ics",
    f"/api/v1/public/dashboards/{TOKEN}",
    "/api/v1/status/acme/subscribe/confirm",
    "/api/v1/status/acme/unsubscribe",
    f"/api/v1/public/status/acme/unsubscribe/{TOKEN}",
    f"/status/oncall/{TOKEN}.ics",
    f"/d/{TOKEN}",
    "/api/v1/auth/oidc/callback",
    "/api/v1/auth/oidc/link",
    "/api/v1/auth/oidc/acme/sso/authorize",
]

#: Token URIs with the trailing-slash variants a client or scanner may
#: produce; nginx still serves them from the same locations. The two
#: anchored pretty-URL regexes (``/status/oncall/<token>.ics`` and
#: ``/d/<token>``) need the explicit ``/?`` — without it a trailing slash
#: falls through to the ``/`` catch-all with no log suppression at all.
TOKEN_URI_VARIANTS = [
    "/api/v1/status/acme/subscribe/confirm/",
    "/api/v1/status/acme/unsubscribe/",
    f"/api/v1/public/status/acme/unsubscribe/{TOKEN}/",
    f"/status/oncall/{TOKEN}.ics/",
    f"/d/{TOKEN}/",
]

#: URIs with no credential in the URL: upstream-failure diagnostics for
#: these must keep flowing to the real error log.
GUARD_URIS = [
    "/api/v1/monitors",
    "/api/v1/status/acme",
    "/api/v1/status/acme/badge.svg",
    "/api/v1/status/acme/subscribe",
    "/api/v1/public/status/acme/history",
    "/api/v1/status-subscribers",
    "/login",
    "/status/acme",
    "/nginx/healthz",
]


def _nginx_locations() -> list[tuple[str, str]]:
    conf = _strip_comments(NGINX_CONF.read_text())
    entries: list[tuple[str, str]] = []
    for server_body in _server_bodies(conf):
        entries.extend(_location_entries(server_body))
    assert entries, "no location block found in nginx.conf"
    return entries


def _error_log_directives(body: str) -> list[str]:
    return re.findall(r"(?m)^[ \t]*error_log[ \t]+([^;]+);", body)


@requires_nginx_conf
@pytest.mark.parametrize("uri", TOKEN_URIS + TOKEN_URI_VARIANTS)
def test_token_uris_resolve_to_location_with_error_log_suppressed(uri):
    """The winning location must discard error records — otherwise a 502 on
    a token URL writes the token-bearing request line to error.log."""
    resolved = _pick_location(_nginx_locations(), uri)
    assert resolved is not None, f"no location matches {uri}"
    params, body = resolved
    assert _error_log_directives(body) == ["/dev/null"], (
        f"location {params!r} serves token URI {uri} but its error_log "
        f"directives are {_error_log_directives(body)!r}, expected "
        "['/dev/null'] — upstream failures on this route would log the "
        "plaintext token in the request line"
    )
    # Both layers, always together: access suppression without error
    # suppression (or vice versa) is the #417 half-fix.
    assert re.search(r"(?m)^[ \t]*access_log[ \t]+off[ \t]*;", body), (
        f"location {params!r} serves token URI {uri} but does not turn "
        "access_log off"
    )


@requires_nginx_conf
@pytest.mark.parametrize("uri", GUARD_URIS)
def test_non_token_uris_inherit_the_real_error_log(uri):
    """Over-suppression guard: a guard URI's winning location must declare
    NO error_log override, so upstream-failure diagnostics keep landing in
    /var/log/nginx/error.log at warn level."""
    resolved = _pick_location(_nginx_locations(), uri)
    assert resolved is not None, f"no location matches {uri}"
    params, body = resolved
    assert not _error_log_directives(body), (
        f"location {params!r} serves non-token URI {uri} but overrides "
        f"error_log ({_error_log_directives(body)!r}) — upstream-failure "
        "diagnostics for ordinary routes would be lost"
    )


@requires_nginx_conf
def test_exactly_the_token_locations_suppress_error_log():
    """No silent drift: the set of locations with an error_log override is
    exactly the access_log-off set (11 blocks). A new token-bearing
    location added without error_log suppression — or a token location
    losing it — fails here even before its URI is probed."""
    suppressed = [
        params
        for params, body in _nginx_locations()
        if _error_log_directives(body)
    ]
    assert len(suppressed) == 11, (
        f"expected exactly 11 locations with an error_log override "
        f"(the access_log-off token set), got {len(suppressed)}: {suppressed}"
    )
    for params, body in _nginx_locations():
        if _error_log_directives(body):
            assert _error_log_directives(body) == ["/dev/null"], (
                f"location {params!r} overrides error_log to "
                f"{_error_log_directives(body)!r}, expected ['/dev/null']"
            )
            assert re.search(r"(?m)^[ \t]*access_log[ \t]+off[ \t]*;", body), (
                f"location {params!r} suppresses error_log but not "
                "access_log — the two must stay paired"
            )


@requires_nginx_conf
def test_config_wide_error_log_inventory_is_main_warn_plus_dev_null():
    """Every error_log directive in the file, scanned comment-free:

    - exactly one main-context ``error_log /var/log/nginx/error.log warn;``
      (the diagnostics source for all non-token locations), and
    - no other directive targeting a real file at any level: a location
      re-enabling a file (even at ``crit``) would still be one directive
      away from a request-line leak and breaks the pairing invariant.
    """
    conf = _strip_comments(NGINX_CONF.read_text())
    directives = re.findall(r"(?m)^[ \t]*error_log[ \t]+([^;]+);", conf)
    assert directives, "no error_log directive found in nginx.conf"
    real_file = [d for d in directives if not d.startswith("/dev/null")]
    assert real_file == ["/var/log/nginx/error.log warn"], (
        f"expected exactly one real-file error_log "
        f"('/var/log/nginx/error.log warn'), got {real_file!r} "
        f"(all directives: {directives!r})"
    )
    for directive in directives:
        if directive.startswith("/dev/null"):
            assert directive == "/dev/null", (
                f"error_log directive {directive!r} is not exactly "
                "'/dev/null' — a level/format parameter here is a "
                "request-line leak waiting to happen"
            )
