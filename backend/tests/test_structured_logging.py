"""Structured logging: JsonFormatter, RedactingLogFilter, configure_logging,
RequestIdMiddleware, and CredentialPathFilter coexistence (self-observability)."""
import json
import logging
import uuid

import pytest
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from app.core import logging_config
from app.core.accesslog import CredentialPathFilter, install_credential_log_filters
from app.core.logging_config import (
    JsonFormatter,
    RedactingLogFilter,
    RequestIdMiddleware,
    clear_correlation,
    configure_logging,
    request_id_var,
    set_correlation,
)
from app.core.redact import REDACTED_URL, REDACTED_VALUE


def _record(msg, *args, name="pulsegrid.test", exc_info=None, **extra):
    record = logging.LogRecord(name, logging.INFO, __file__, 1, msg, args, exc_info)
    for key, value in extra.items():
        setattr(record, key, value)
    return record


def _format(record, service="backend"):
    return JsonFormatter(service).format(record)


@pytest.fixture(autouse=True)
def _clear_correlation():
    clear_correlation()
    yield
    clear_correlation()


# --- JsonFormatter --------------------------------------------------------------


def test_json_formatter_plain_record_has_core_keys_and_no_correlation():
    payload = json.loads(_format(_record("hello %s", "world")))
    assert payload["msg"] == "hello world"
    assert payload["level"] == "INFO"
    assert payload["logger"] == "pulsegrid.test"
    assert payload["service"] == "backend"
    assert payload["ts"].endswith("+00:00")  # ISO-8601 UTC
    assert "request_id" not in payload
    assert "org_id" not in payload
    assert "monitor_id" not in payload


def test_json_formatter_includes_correlation_only_when_set():
    set_correlation(request_id="req-1", org_id=42)
    payload = json.loads(_format(_record("x")))
    assert payload["request_id"] == "req-1"
    assert payload["org_id"] == "42"
    assert "monitor_id" not in payload


def test_json_formatter_merges_only_pg_prefixed_extras():
    record = _record(
        "checked",
        pg_check_duration_ms=42,
        secret_field="must-not-appear",
        pg_nested={"a": 1},
    )
    payload = json.loads(_format(record))
    assert payload["check_duration_ms"] == 42
    assert payload["nested"] == {"a": 1}
    assert "secret_field" not in payload


def test_json_formatter_non_serializable_extra_falls_back_to_str():
    class Odd:
        def __str__(self):
            return "odd-value"

    payload = json.loads(_format(_record("x", pg_odd=Odd())))
    assert payload["odd"] == "odd-value"


def test_json_formatter_exc_info_becomes_traceback_field():
    try:
        raise RuntimeError("boom")
    except RuntimeError:
        import sys

        record = _record("failed", exc_info=sys.exc_info())
    payload = json.loads(_format(record))
    assert "RuntimeError: boom" in payload["traceback"]


# --- RedactingLogFilter ----------------------------------------------------------


def test_redacting_filter_scrubs_urls_and_bearer_tokens():
    record = _record(
        "posting to https://hooks.example/secret?token=abc Authorization: Bearer xyz123"
    )
    assert RedactingLogFilter().filter(record) is True
    scrubbed = record.getMessage()
    assert REDACTED_URL in scrubbed
    assert "hooks.example" not in scrubbed
    assert REDACTED_VALUE in scrubbed
    assert "xyz123" not in scrubbed


def test_redacting_filter_scrubs_credential_assignments():
    record = _record("login password=hunter2 token: abc secret=zzz")
    assert RedactingLogFilter().filter(record) is True
    scrubbed = record.getMessage()
    assert "hunter2" not in scrubbed and "abc" not in scrubbed and "zzz" not in scrubbed
    assert scrubbed.count(REDACTED_VALUE) == 3


def test_redacting_filter_clears_args_after_rewrite():
    record = _record("token=%s", "supersecret")
    assert RedactingLogFilter().filter(record) is True
    assert record.args == ()
    assert "supersecret" not in record.getMessage()


def test_redacting_filter_leaves_exc_info_untouched():
    try:
        raise RuntimeError("boom")
    except RuntimeError:
        import sys

        record = _record("failed https://x.example/t", exc_info=sys.exc_info())
    RedactingLogFilter().filter(record)
    assert record.exc_info is not None
    assert record.exc_info[0] is RuntimeError


def test_redacting_filter_fails_open_on_broken_getmessage():
    class Broken(logging.LogRecord):
        def getMessage(self):
            raise RuntimeError("broken")

    record = Broken("n", logging.INFO, __file__, 1, "%s", ("a",), None)
    assert RedactingLogFilter().filter(record) is True


# --- configure_logging ------------------------------------------------------------


def test_configure_logging_idempotent_single_root_handler():
    # pytest adds its own capture handlers around each test, so count
    # only handlers tagged by configure_logging.
    def pulsegrid_handlers():
        return [
            h
            for h in logging.getLogger().handlers
            if getattr(h, "_pulsegrid_configured", False)
        ]

    configure_logging("backend", log_format="json", log_level="DEBUG")
    assert len(pulsegrid_handlers()) == 1
    configure_logging("backend", log_format="json", log_level="DEBUG")
    assert len(pulsegrid_handlers()) == 1
    assert any(
        isinstance(f, RedactingLogFilter) for f in pulsegrid_handlers()[0].filters
    )


def test_configure_logging_attaches_redaction_to_uvicorn_loggers():
    configure_logging("backend", log_format="text", log_level="INFO")
    for name in ("uvicorn.access", "uvicorn.error"):
        assert any(
            isinstance(f, RedactingLogFilter) for f in logging.getLogger(name).filters
        )


# --- CredentialPathFilter + JSON coexistence --------------------------------------


def test_credential_path_filter_suppresses_with_json_handler_attached():
    configure_logging("backend", log_format="json", log_level="INFO")
    install_credential_log_filters()
    access = logging.getLogger("uvicorn.access")
    assert any(isinstance(f, CredentialPathFilter) for f in access.filters)
    assert any(isinstance(f, RedactingLogFilter) for f in access.filters)
    record = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        '127.0.0.1:0 - "GET /api/v1/ping/SECRETPINGTOKEN HTTP/1.1" 200',
        (),
        None,
    )
    assert CredentialPathFilter().filter(record) is False


# --- RequestIdMiddleware ------------------------------------------------------------


def _request_id_app():
    return Starlette(
        routes=[Route("/", lambda req: JSONResponse({"request_id": request_id_var.get()}))],
        middleware=[Middleware(RequestIdMiddleware)],
    )


def test_request_id_middleware_echoes_valid_incoming_id():
    client = TestClient(_request_id_app())
    resp = client.get("/", headers={"X-Request-ID": "req-abc_123.4"})
    assert resp.status_code == 200
    assert resp.headers["x-request-id"] == "req-abc_123.4"
    assert resp.json()["request_id"] == "req-abc_123.4"


def test_request_id_middleware_replaces_invalid_incoming_id():
    client = TestClient(_request_id_app())
    resp = client.get("/", headers={"X-Request-ID": "bad id with spaces " + "x" * 200})
    assert resp.headers["x-request-id"]
    assert resp.headers["x-request-id"] != "bad id with spaces " + "x" * 200
    # Generated id is uuid4().hex (32 hex chars).
    assert len(resp.headers["x-request-id"]) == 32
    int(resp.headers["x-request-id"], 16)


def test_request_id_middleware_generates_when_absent():
    client = TestClient(_request_id_app())
    resp = client.get("/")
    generated = resp.headers["x-request-id"]
    assert len(generated) == 32
    int(generated, 16)


def test_request_id_var_reset_after_request():
    client = TestClient(_request_id_app())
    client.get("/")
    assert request_id_var.get() is None


def test_uuid_module_sanity():
    assert uuid.uuid4().hex
    assert logging_config.request_id_var is request_id_var
