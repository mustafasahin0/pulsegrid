"""Structured logging, correlation context, and secret redaction.

Stdlib ``logging`` only — no structlog, no log-shipping dependency. The
``JsonFormatter`` preserves every ``logger.*`` call site: only the
*emission* format changes when ``LOG_FORMAT=json``, and the default
``text`` format keeps the historical ``%(asctime)s %(levelname)s
%(name)s: %(message)s`` shape byte-for-shape.

Correlation is carried in ``ContextVar``\\ s (``request_id`` everywhere via
``RequestIdMiddleware``, ``org_id``/``monitor_id`` where already resolved)
and merged into records by the formatters. ``JsonFormatter`` only ever
serializes the fixed core fields plus ``extra={...}`` entries whose key
starts with ``pg_`` — never ``record.args`` and never the record's
``__dict__`` wholesale — so request bodies, headers, and tokens cannot
leak through an extra field by accident.

Redaction is enforced at the filter layer (``RedactingLogFilter``), which
scrubs URLs/bearer/credential patterns out of the *message* via
``app.core.redact.scrub_log_message`` before formatting, in both formats.
It never touches ``record.exc_info``. ``CredentialPathFilter``
(``app.core.accesslog``) keeps dropping credential-path records before
formatting; both filters coexist on the same loggers.

uvicorn integration: uvicorn applies its dictConfig *before* importing
the app, so ``configure_logging`` must replace the root handler set (its
own handlers are removed and the pulsegrid handler added) while leaving
the ``uvicorn.*`` loggers' handlers intact — only the redaction filter is
attached to those, exactly as ``install_credential_log_filters`` does.
``configure_logging`` is idempotent (a handler tagged
``_pulsegrid_configured`` short-circuits) and is called at import time
and again in the backend lifespan / worker ``main()`` so a dictConfig
reset can never leave the process unconfigured.
"""
import contextvars
import json
import logging
import re
import sys
import traceback
import uuid
from collections.abc import MutableMapping
from datetime import UTC, datetime
from typing import Any

from app.core.redact import scrub_log_message

#: The historical human-readable format (worker ``main()`` before this
#: module; uvicorn's default shape). Preserved byte-for-shape.
TEXT_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"

#: Loggers whose handlers bypass the root handler (uvicorn dictConfig).
_UVICORN_LOGGERS = ("uvicorn.access", "uvicorn.error")

# --- Correlation context -------------------------------------------------------

request_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "pulsegrid_request_id", default=None
)
org_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "pulsegrid_org_id", default=None
)
monitor_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "pulsegrid_monitor_id", default=None
)


def set_correlation(
    *,
    request_id: str | None = None,
    org_id: str | None = None,
    monitor_id: str | None = None,
) -> None:
    """Set correlation fields for the current context (task-local).

    Only the fields explicitly passed are set; omitted fields keep their
    current value. Values are stringified so callers may pass integer
    org/monitor ids directly.
    """
    if request_id is not None:
        request_id_var.set(str(request_id))
    if org_id is not None:
        org_id_var.set(str(org_id))
    if monitor_id is not None:
        monitor_id_var.set(str(monitor_id))


def clear_correlation() -> None:
    """Reset every correlation field to ``None`` for the current context."""
    request_id_var.set(None)
    org_id_var.set(None)
    monitor_id_var.set(None)


# --- Formatters ----------------------------------------------------------------


class JsonFormatter(logging.Formatter):
    """Emit one JSON object per line.

    Core fields: ``ts`` (ISO-8601 UTC), ``level``, ``logger``, ``msg``,
    ``service``. Correlation fields (``request_id``, ``org_id``,
    ``monitor_id``) appear only when set in the current context — absence,
    not ``null``, keeps aggregation queries clean. ``extra={...}`` entries
    prefixed ``pg_`` are merged with the prefix stripped; all other
    extras are ignored. ``exc_info`` renders as a ``traceback`` string.
    """

    def __init__(self, service: str) -> None:
        super().__init__()
        self.service = service

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "service": self.service,
        }
        if (value := request_id_var.get()) is not None:
            payload["request_id"] = value
        if (value := org_id_var.get()) is not None:
            payload["org_id"] = value
        if (value := monitor_id_var.get()) is not None:
            payload["monitor_id"] = value
        for key, value in vars(record).items():
            if key.startswith("pg_") and len(key) > 3:
                payload[key[3:]] = value
        if record.exc_info and record.exc_info[0] is not None:
            payload["traceback"] = "".join(
                traceback.format_exception(*record.exc_info)
            )
        return json.dumps(payload, default=str)


# --- Redaction filter ----------------------------------------------------------


class RedactingLogFilter(logging.Filter):
    """Scrub URLs, bearer tokens, and credential assignments from messages.

    Rewrites ``record.msg`` to the scrubbed string and clears
    ``record.args`` when anything was replaced, so ``getMessage()`` cannot
    re-interpolate a secret. ``record.exc_info`` is never touched.
    Fails open: any exception inside the filter returns ``True``.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # noqa: BLE001 — broken record must not break logging
            return True
        try:
            scrubbed = scrub_log_message(message)
        except Exception:  # noqa: BLE001 — fail open, never drop logs
            return True
        if scrubbed != message:
            record.msg = scrubbed
            record.args = ()
        return True


# --- Configuration -------------------------------------------------------------


def _is_pulsegrid_handler(handler: logging.Handler) -> bool:
    return bool(getattr(handler, "_pulsegrid_configured", False))


def _attach_redacting_filter(logger: logging.Logger) -> None:
    if not any(isinstance(f, RedactingLogFilter) for f in logger.filters):
        logger.addFilter(RedactingLogFilter())


def configure_logging(
    service: str,
    *,
    log_format: str | None = None,
    log_level: str | None = None,
) -> None:
    """Configure stdout logging for *service* (``"backend"``/``"worker"``).

    Idempotent: if the root logger already carries a pulsegrid handler,
    no-op (tests import the app repeatedly; double configuration must not
    duplicate lines). Replaces the root handler set with a single
    ``StreamHandler(sys.stdout)`` — uvicorn's dictConfig runs before the
    app import, so its root handlers must go — and attaches
    ``RedactingLogFilter`` to the root handler and to the ``uvicorn.*``
    loggers, whose handlers bypass root. ``CredentialPathFilter`` is
    never removed; the two filters coexist.
    """
    from app.core.config import settings

    root = logging.getLogger()
    if any(_is_pulsegrid_handler(h) for h in root.handlers):
        # Already configured (possibly with a different format/level);
        # still make sure the uvicorn loggers carry the redaction filter.
        for name in _UVICORN_LOGGERS:
            _attach_redacting_filter(logging.getLogger(name))
        return

    fmt = (log_format if log_format is not None else settings.log_format).lower()
    level_name = log_level if log_level is not None else settings.log_level
    level = getattr(logging, level_name.upper(), logging.INFO)

    handler = logging.StreamHandler(sys.stdout)
    handler._pulsegrid_configured = True  # type: ignore[attr-defined]
    handler.addFilter(RedactingLogFilter())
    if fmt == "json":
        handler.setFormatter(JsonFormatter(service))
    else:
        handler.setFormatter(logging.Formatter(TEXT_FORMAT))
    handler.setLevel(level)

    for existing in list(root.handlers):
        root.removeHandler(existing)
    root.addHandler(handler)
    root.setLevel(level)
    for name in _UVICORN_LOGGERS:
        _attach_redacting_filter(logging.getLogger(name))


# --- Correlation middleware ----------------------------------------------------

_VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


class RequestIdMiddleware:
    """Pure-ASGI middleware assigning a request id to every HTTP request.

    Reuses a valid incoming ``X-Request-ID`` (conservative regex);
    otherwise generates ``uuid4().hex``. Sets ``request_id_var`` for the
    duration of the app call and echoes the id on the response as
    ``X-Request-ID``. The var is reset in a ``finally`` — contextvars
    are task-local, but the reset keeps ASGI task reuse explicit and
    prevents one request's id leaking into the next log line.

    Registered after CORS in ``app.main`` so it is innermost: CORS stays
    outermost and 429 responses still carry CORS headers.
    """

    def __init__(self, app: Any) -> None:
        self._inner_app = app

    async def __call__(
        self, scope: MutableMapping[str, Any], receive: Any, send: Any
    ) -> None:
        if scope["type"] != "http":
            await self._inner_app(scope, receive, send)
            return
        incoming = ""
        for key, value in scope.get("headers", []):
            if key.lower() == b"x-request-id":
                incoming = value.decode("latin-1")
                break
        request_id = (
            incoming if _VALID_REQUEST_ID.match(incoming) else uuid.uuid4().hex
        )
        token = request_id_var.set(request_id)
        try:

            async def send_with_header(message: MutableMapping[str, Any]) -> None:
                if message["type"] == "http.response.start":
                    headers = list(message.get("headers", []))
                    if not any(k.lower() == b"x-request-id" for k, _ in headers):
                        headers.append(
                            (b"x-request-id", request_id.encode("latin-1"))
                        )
                    message["headers"] = headers
                await send(message)

            await self._inner_app(scope, receive, send_with_header)
        finally:
            request_id_var.reset(token)
