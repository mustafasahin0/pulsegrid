"""Keep URL-borne credentials out of uvicorn's logs (issues #79, #203).

Five route families carry their secret in the URL itself: the realtime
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

nginx mirrors this with ``access_log off`` on the same locations
(nginx/nginx.conf); this filter is the backend-side equivalent and also
covers direct :8000 access that bypasses nginx.

Records are dropped rather than redacted, matching nginx's ``access_log
off``. The filter matches ``record.getMessage()`` only — exception
tracebacks live in ``record.exc_info`` and are never suppressed, so real
failures on these routes still log with their stacks.
"""
import logging
import re

# Request targets that may carry a credential: the WS endpoint and the
# token path prefixes (ping/ingest #79; oncall calendar + public
# dashboard share #203). \b after /api/ws keeps the match precise (no
# other route starts with /api/ws); each token prefix ends in a slash so
# only the credential-bearing subtree is suppressed — the authenticated
# siblings (/api/v1/oncall/schedules/<id>/calendar-token and
# /api/v1/dashboards/...) and every other route keep logging.
_CREDENTIAL_PATH = re.compile(
    r"/api/ws\b|/api/v1/ping/|/api/v1/ingest/"
    r"|/api/v1/oncall/calendar/|/api/v1/public/dashboards/"
)

# uvicorn.access logs every HTTP request line (path + query);
# uvicorn.error logs WebSocket handshake accept/reject lines (path + query).
_TARGET_LOGGERS = ("uvicorn.access", "uvicorn.error")


class CredentialPathFilter(logging.Filter):
    """Drop log records whose message mentions a credential-bearing path."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # noqa: BLE001 — a broken record must not break logging
            return True
        return not _CREDENTIAL_PATH.search(message)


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
