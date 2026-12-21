"""Keep URL-borne credentials out of uvicorn's logs (#79, #203, #222, #408).

Five route families carried their secret in the URL before #408 landed: the realtime
WebSocket (``/api/ws`` — the access JWT used to ride in ``?token=`` until
#79 moved it to the ``Sec-WebSocket-Protocol`` header, but stale clients
may still send it), heartbeat pings (``/api/v1/ping/<token>``), inbound
ingestion (``/api/v1/ingest/<token>``), the public on-call calendar feed
(``/api/v1/oncall/calendar/<token>.ics``, pretty URL
``/status/oncall/<token>.ics``), and the public dashboard share view
(``/api/v1/public/dashboards/<share_token>``, frontend page
``/d/<share_token>``). The ping/ingest/calendar/share tokens never
expire, and uvicorn writes the full request target — query string
included — to ``uvicorn.access`` for every HTTP request, plus WebSocket
handshake lines (path + query) to ``uvicorn.error``. Container logs are
routinely aggregated/shipped, so a credential in a URL becomes a
replayable bearer secret for anyone with log access.

#408 added a sixth family — the public status-page subscriber capability
tokens — across three routes: ``GET
/api/v1/status/<slug>/subscribe/confirm?token=…`` (the issue #98 double
opt-in link the confirmation email carries), ``GET
/api/v1/status/<slug>/unsubscribe?token=…``, and ``POST
/api/v1/public/status/<org_slug>/unsubscribe/<token>``. These are
*single-use capability* tokens rather than permanent credentials — the
confirm token is consumed on success, the unsubscribe token deactivates a
subscription — but the harm is the same shape and, for confirm, the harm
#98/#122 were filed to prevent: whoever reads the logs completes an opt-in
the address owner never performed, or opts an address out. Two of the three
carry the token in the **query string**, so their alternatives are anchored
on the literal route shape rather than on a token prefix; ``#403`` hashing
``confirm_token`` at rest does not help here, because the URL still carries
the plaintext that gets logged.

nginx mirrors this with ``access_log off`` on the same locations
(nginx/nginx.conf); this filter is the backend-side equivalent and also
covers direct :8000 access that bypasses nginx.

The OIDC SSO routes (``/api/v1/auth/oidc/``) are a seventh family: the
callback and link flows carry one-time authorization codes, states, and
link tokens, which a client could put in the query string as readily as
in the body, and the authorize redirect embeds the state in the URL.
Suppressing the whole prefix is the safe direction — these are
short-lived one-time secrets, and dropping a handful of access lines
costs less than a leaked code or state in aggregated logs.

uvicorn logs the request target from ``scope["raw_path"]`` — the RAW,
still-percent-encoded bytes (``get_path_with_query_string`` in
``uvicorn.protocols.utils``, used for both the HTTP access line and the
WebSocket handshake lines) — while the ASGI router matches the
once-decoded ``scope["path"]``, which uvicorn builds by calling
``unquote`` on the raw path exactly once in every HTTP and WebSocket
implementation. A percent-encoded variant of a credential path
(``/api/v1/ping%2F<token>``) therefore still routes to the
credential-bearing route while the log line carries the encoded form
that a raw-only match misses (#222). The filter matches BOTH the raw and
the single-decoded form, so it suppresses everything the raw match caught
plus exactly the variants the router would route — never less.

Decoding the whole message rather than only the request target means an
ordinary route whose QUERY STRING happens to contain an encoded
credential path (``?next=%2Fapi%2Fws``) is dropped too. That
over-suppression is deliberate: for a filter whose job is keeping
never-expiring bearer secrets out of aggregated container logs, losing
one ordinary access line is the acceptable direction, and isolating the
target would tie the filter to uvicorn's log format, which it does not
own. Decoding happens exactly once, matching the router — a
double-encoded target (``%252F``) is deliberately NOT suppressed,
because the router decodes it once to ``%2F`` and never reaches the
credential route.

Records are dropped rather than redacted, matching nginx's ``access_log
off``. The filter matches ``record.getMessage()`` only — exception
tracebacks live in ``record.exc_info`` and are never suppressed, so real
failures on these routes still log with their stacks.
"""
import logging
import re
from urllib.parse import unquote

# Request targets that may carry a credential: the WS endpoint and the
# token path prefixes (ping/ingest #79; oncall calendar + public
# dashboard share #203; status-subscriber confirm/unsubscribe #408).
# \b after /api/ws keeps the match precise (no other route starts with
# /api/ws); each token prefix ends in a slash so only the
# credential-bearing subtree is suppressed — the authenticated siblings
# (/api/v1/oncall/schedules/<id>/calendar-token and
# /api/v1/dashboards/...) and every other route keep logging.
#
# The #408 alternatives are anchored on the literal ROUTE SHAPE, never on
# a bare /api/v1/status/ or /api/v1/public/status/ prefix: the public
# status page (GET /api/v1/status/<slug>), its badge/feed/history routes,
# the tokenless POST .../subscribe, and the authenticated
# /api/v1/status-subscribers routes all live under those strings and must
# keep logging. [^/]+ is the slug/org_slug path segment, so the trailing
# slash after it is what keeps /api/v1/status-subscribers out (a bare
# prefix would match it — the same reason the five above end in slashes).
#
# - /status/<slug>/subscribe/confirm and /status/<slug>/unsubscribe carry
#   the token in the QUERY STRING. filter() searches the whole message, so
#   matching the path shape is enough to drop the line that also holds
#   ?token=…; the token itself needs no pattern. \b (not $) keeps this
#   precise — .../unsubscribeXYZ and the tokenless .../subscribe are not
#   matched — while still covering a trailing-slash variant, which the
#   router 307-redirects but whose request line still carries the token.
# - /public/status/<org_slug>/unsubscribe/ carries it in the PATH, so it
#   is a token prefix like the five above and ends in a slash.
_CREDENTIAL_PATH = re.compile(
    r"/api/ws\b|/api/v1/ping/|/api/v1/ingest/"
    r"|/api/v1/oncall/calendar/|/api/v1/public/dashboards/"
    r"|/api/v1/status/[^/]+/(subscribe/confirm|unsubscribe)\b"
    r"|/api/v1/public/status/[^/]+/unsubscribe/"
    r"|/api/v1/auth/oidc/"
)

# uvicorn.access logs every HTTP request line (path + query);
# uvicorn.error logs WebSocket handshake accept/reject lines (path + query).
_TARGET_LOGGERS = ("uvicorn.access", "uvicorn.error")


class CredentialPathFilter(logging.Filter):
    """Drop log records whose message mentions a credential-bearing path.

    Matches the raw request target AND its single-decoded form, because
    uvicorn logs the raw target while the router matches the decoded one
    (see the module docstring). ``record.exc_info`` is never inspected.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # noqa: BLE001 — a broken record must not break logging
            return True
        # Raw first: byte-identical to the pre-#222 check, so this change
        # can only ever suppress more than before, never less.
        if _CREDENTIAL_PATH.search(message):
            return False
        # Then the decoded form. Exactly one unquote, matching the single
        # decode the router applies, so the match stays co-extensive with
        # what actually routes. unquote() leaves invalid or truncated
        # sequences alone and never raises, and it does not treat "+" as a
        # space (that is unquote_plus), so ordinary targets are unaffected.
        if "%" not in message:
            return True
        return not _CREDENTIAL_PATH.search(unquote(message))


def install_credential_log_filters() -> None:
    """Attach the credential-path filter to uvicorn's loggers (idempotent).

    Called at ``app.main`` import time. uvicorn applies its dictConfig
    logging setup before importing the ASGI app, and dictConfig never
    clears logger filters, so filters installed here survive and apply to
    every record uvicorn logs while serving.
    """
    for name in _TARGET_LOGGERS:
        target = logging.getLogger(name)
        if not any(isinstance(f, CredentialPathFilter) for f in target.filters):
            target.addFilter(CredentialPathFilter())
