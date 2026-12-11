"""Issue #89: worker logs and stored errors must not leak secret-bearing URLs.

Four outbound-delivery paths wrote the destination URL into worker logs,
and three of them also persisted an exception string that can embed it:

* ``send_slack_alert`` logged the whole incoming-webhook URL — a
  credential, since possession alone allows posting to the channel —
  plus the raw httpx exception.
* ``deliver_webhook`` logged ``hook.url`` on success, on a non-2xx
  rejection and on a transport error, and stored ``error_message``
  built from the exception.
* ``execute_remediation_action`` logged ``action.url`` on success and
  failure, and stored ``run.error`` built from the exception.
* ``deliver_subscriber_webhooks`` logged ``subscriber.endpoint`` on
  success, SSRF-block, retry and failure, and stored ``last_error``
  built from the exception.

The stored columns are not operator-only: ``WebhookDeliveryRead``,
``RemediationRunRead`` and ``SubscriberNotificationRead`` return
``error_message`` / ``error`` / ``last_error`` to *every* org member, so
the leak reached past the logs. Two mechanisms put those URLs there:

1. The ``logger`` calls passed the URL (or the raw exception, whose
   string can carry it) as a format argument.
2. ``f"SSRFBlocked: {exc}"`` and ``f"{type(exc).__name__}: {exc}"``
   persist the exception text, and the SSRF guard's own messages used to
   quote the destination (:func:`app.core.ssrf._parse_url` raised
   ``SSRF guard: invalid URL <url!r>``), while httpx error strings can
   embed the request URL too.

Mechanism 2 needed closing at the source, not only in the scrubber: a
destination with no ``scheme://`` run — ``//host:NOTAPORT/<token>``,
``http:/<token>/hook`` or the schemeless ``host:NOTAPORT/<token>``, all
storable in a row created before #62 — produces a guard message no
``scheme://`` pattern can match, and ``repr`` switches to ``"``
delimiters when the URL contains an apostrophe, which truncated the old
pattern mid-URL. ``_parse_url`` now stops quoting the destination on
*every* branch — the schemeless shapes reach the scheme branch, whose
quoted token was the host, or the secret itself when it sat first — and
``strip_urls`` stays as the second layer for any other exception text
that embeds a URL.

The fix follows the pattern ``_post_json_alert`` already established for
Telegram/Discord/Teams: logs carry the row id and the exception *type*
only, and stored values are URL-stripped before persistence.

Transport failures use a real closed loopback port and the SSRF path a
genuinely malformed URL, so every case below exercises the production
code path rather than a fake. The suite-wide SSRF opt-in
(``SSRF_ALLOW_PRIVATE_TARGETS`` in ``conftest.py``) keeps
``pin_http_url`` from doing DNS on the loopback targets.
"""
import logging
import socket
import threading
import uuid
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.redact import REDACTED_URL, strip_urls
from app.core.remediation import execute_remediation_action
from app.core.ssrf import SSRFBlocked, pin_http_url
from app.models import (
    Incident,
    Organization,
    RemediationAction,
    StatusSubscriber,
    SubscriberNotification,
    WebhookEndpoint,
)
from app.worker import (
    deliver_subscriber_webhooks,
    deliver_webhook,
    send_slack_alert,
)

NOW = datetime.now(UTC)

#: One distinct capability-style secret per path, so a failing assertion
#: still says *which* delivery path leaked.
SLACK_SECRET = "slackwebhook-SUPERSECRET89"
HOOK_SECRET = "hookcap-SUPERSECRET89"
ACTION_SECRET = "remedcap-SUPERSECRET89"
SUB_SECRET = "subcap-SUPERSECRET89"

SUBSCRIBE_URL = "/api/v1/public/status/test-org/subscribe"

#: Loggers the four paths write through.
_PATH_LOGGERS = ("pulsegrid.worker", "pulsegrid.remediation")


# --- Log capture -------------------------------------------------------------------


class _Capture(logging.Handler):
    """Collects every formatted record the delivery paths emit."""

    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.lines.append(record.getMessage())
        except Exception:  # noqa: BLE001 — a broken record must not fail a test
            pass


@pytest.fixture()
def logs():
    """Capture worker/remediation log output for the duration of a test."""
    capture = _Capture()
    targets = [logging.getLogger(name) for name in _PATH_LOGGERS]
    previous = [(t.level, t.propagate) for t in targets]
    for target in targets:
        target.setLevel(logging.DEBUG)
        target.addHandler(capture)
    try:
        yield capture.lines
    finally:
        for target in targets:
            target.removeHandler(capture)
        for target, (level, propagate) in zip(targets, previous, strict=True):
            target.setLevel(level)
            target.propagate = propagate


# --- Local receiver / closed port --------------------------------------------------


class _Receiver(BaseHTTPRequestHandler):
    """Captures POSTs; replies with ``status_code`` (default 200)."""

    status_code = 200

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        self.rfile.read(length)
        self.send_response(type(self).status_code)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *args):  # keep pytest output clean
        pass


@pytest.fixture()
def receiver():
    server = HTTPServer(("127.0.0.1", 0), _Receiver)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    _Receiver.status_code = 200
    yield server.server_address[1]
    server.shutdown()
    server.server_close()
    thread.join(timeout=2)


def _closed_port() -> int:
    """A bound-then-released loopback port: connecting to it raises."""
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


# --- Helpers -----------------------------------------------------------------------


def _assert_no_url(values, url: str, secret: str) -> None:
    """Neither the destination URL nor its embedded secret may appear."""
    for value in values:
        text = value or ""
        assert url not in text, f"destination URL leaked: {text!r}"
        assert secret not in text, f"embedded secret leaked: {text!r}"


async def _org_id(db) -> int:
    return (await db.scalars(select(Organization))).first().id


async def _make_hook(db, url: str) -> WebhookEndpoint:
    hook = WebhookEndpoint(
        org_id=await _org_id(db), url=url, secret="x" * 12, is_active=True
    )
    db.add(hook)
    await db.commit()
    await db.refresh(hook)
    return hook


async def _make_action(db, url: str) -> RemediationAction:
    action = RemediationAction(
        org_id=await _org_id(db),
        name="restart-api",
        url=url,
        method="POST",
        headers={},
        enabled=True,
    )
    db.add(action)
    await db.commit()
    await db.refresh(action)
    return action


async def _make_subscriber(db, endpoint: str) -> StatusSubscriber:
    sub = StatusSubscriber(
        org_id=await _org_id(db),
        channel="webhook",
        endpoint=endpoint,
        unsubscribe_token=uuid.uuid4().hex,
        is_active=True,
    )
    db.add(sub)
    await db.commit()
    await db.refresh(sub)
    return sub


async def _queued_row(db, subscriber_id: int) -> SubscriberNotification:
    incident = Incident(org_id=(await db.get(StatusSubscriber, subscriber_id)).org_id,
                        title="DB down", severity="major")
    db.add(incident)
    await db.commit()
    await db.refresh(incident)
    row = SubscriberNotification(
        subscriber_id=subscriber_id,
        incident_id=incident.id,
        event_type="incident.opened",
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


# --- The scrubber itself (app.core.redact.strip_urls) ------------------------------


def test_strip_urls_removes_query_and_path_tokens():
    """A capability token in either position goes with the URL."""
    text = (
        "ConnectError: All connection attempts failed for url "
        "'https://hooks.example.com/hooks/T000/B000/TOKEN123?sig=abc'"
    )
    cleaned = strip_urls(text)
    assert "TOKEN123" not in cleaned
    assert "hooks.example.com" not in cleaned
    # What makes it diagnosable survives.
    assert "ConnectError" in cleaned
    assert "All connection attempts failed" in cleaned


def test_strip_urls_handles_every_position_a_secret_can_sit_in():
    # Path token (Slack/Discord/Teams incoming webhooks).
    assert "SECURL" not in strip_urls("failed: https://x.example/v1/x/SECURL")
    # Query token (status-subscriber endpoints).
    assert "QTOK" not in strip_urls("failed: https://x.example/sub?token=QTOK")
    # Userinfo — the one place a *password* can hide in a URL.
    assert "UPASS" not in strip_urls("failed: https://user:UPASS@x.example/hook")
    # Several URLs in one summary.
    out = strip_urls("tried https://a.example/ONE then https://b.example/TWO")
    assert "ONE" not in out and "TWO" not in out
    assert out.count(REDACTED_URL) == 2


def test_strip_urls_removes_the_ssrf_guard_message_destination():
    """The exact production message shape that reached the stored column."""
    raw = "SSRF guard: invalid URL 'https://status.example.com:NOTAPORT/SUBSECRET'"
    cleaned = strip_urls(f"SSRFBlocked: {raw}")
    assert "SUBSECRET" not in cleaned
    assert "status.example.com" not in cleaned
    # The guard's own diagnosis is still readable.
    assert cleaned.startswith("SSRFBlocked: SSRF guard: invalid URL")


def test_strip_urls_leaves_non_url_text_untouched():
    for text in (
        "HTTP 500",
        "ConnectError: All connection attempts failed",
        "cooldown active (30s since last attempt, window 60s)",
        "subscriber inactive",
        "",
    ):
        assert strip_urls(text) == text
    # "no value yet" passes through, matching redact_headers_json.
    assert strip_urls(None) is None


def test_strip_urls_is_scheme_agnostic():
    """Any ``scheme://`` run goes — the scheme is not what makes it safe."""
    out = strip_urls("failed: postgres://user:PGPASS@db.internal:5432/app")
    assert "PGPASS" not in out and "db.internal" not in out


def test_strip_urls_does_not_truncate_at_a_quote_inside_the_destination():
    """``repr`` switches to ``"`` delimiters when the URL contains ``'``.

    ``'`` is a legal RFC 3986 sub-delim and ``urlparse`` accepts it in a
    path, so the destination can carry one. Stopping the match at the
    first quote ends it at the apostrophe and leaves the rest of the URL
    — token included — behind.
    """
    url = "https://status.example.com:99999/a'SUBSECRET"
    raw = f"SSRF guard: invalid URL {url!r}"
    # The repr form is what the message used to look like; assert on it
    # rather than hand-escaping the delimiters.
    assert raw.startswith("SSRF guard: invalid URL \"")
    cleaned = strip_urls(raw)
    assert "SUBSECRET" not in cleaned
    assert "status.example.com" not in cleaned
    assert "99999" not in cleaned


def test_strip_urls_leaves_the_guard_message_it_replaces_intact():
    """The source fix keeps the diagnosis readable, so stripping is a no-op."""
    raw = "SSRFBlocked: SSRF guard: invalid URL (malformed, or port out of range)"
    assert strip_urls(raw) == raw
    assert strip_urls("SSRFBlocked: SSRF guard: URL has no host") == (
        "SSRFBlocked: SSRF guard: URL has no host"
    )


# --- The guard's own messages (the source of mechanism 2) ---------------------------


@pytest.mark.parametrize(
    "url",
    [
        # Scheme-relative: ``urlparse`` accepts it and ``.port`` raises.
        "//hooks.example.com:NOTAPORT/HOOKEKRIT89",
        # A single slash: a scheme with no host at all.
        "http:/ACTSEKRIT89/restart",
        # An apostrophe in the path plus an out-of-range port, so ``repr``
        # quotes with ``"`` and the old pattern truncated mid-URL.
        "https://status.example.com:99999/a'SUBSEKRIT89",
        # Schemeless: the host lands in the *scheme* position and there is
        # no netloc, so ``.port`` never raises — the scheme branch fires.
        "hooks.example.com:NOTAPORT/HOOKEKRIT89",
        # Schemeless with the secret first: the token itself becomes the
        # (lowercased) scheme token.
        "ACTSEKRIT89:hook",
        # Control: the scheme-anchored shape the scrubber always covered.
        "https://hooks.example.com:NOTAPORT/HOOKSECRET89",
    ],
)
async def test_ssrf_guard_message_never_quotes_the_destination(url):
    """The guard must not put the destination in the exception text.

    ``pin_http_url`` runs ``_parse_url`` *before* the
    ``ssrf_allow_private_targets`` opt-out, so these raise under the
    suite-wide opt-in too — the config a self-hosted deployment uses. All
    of these shapes are storable in a row created before #62, and the
    delivery paths store ``str(exc)`` verbatim.
    """
    with pytest.raises(SSRFBlocked) as excinfo:
        await pin_http_url(url)
    message = str(excinfo.value)
    assert "SSRF" in message
    # Compared case-insensitively on purpose: ``urlparse`` lowercases the
    # scheme, so a message quoting ``<token>:hook`` carries the secret in a
    # case the caller's own value does not match.
    lowered = message.lower()
    for fragment in (
        "hooks.example.com",
        "status.example.com",
        "HOOKEKRIT89",
        "ACTSEKRIT89",
        "SUBSEKRIT89",
        "HOOKSECRET89",
        "NOTAPORT",
        "99999",
    ):
        assert fragment.lower() not in lowered, (
            f"{fragment!r} leaked into {message!r}"
        )


# --- Generic webhook delivery (worker.deliver_webhook) -----------------------------


async def test_webhook_success_log_omits_endpoint_url(auth_client, receiver, logs):
    """A delivered webhook must not write its URL to the logs."""
    url = f"http://127.0.0.1:{receiver}/deliver/{HOOK_SECRET}/hook"
    async with AsyncSessionLocal() as db:
        hook = await _make_hook(db, url)
        delivery = await deliver_webhook(db, hook, "webhook.test", {})
    assert delivery.status == "delivered"
    _assert_no_url(logs, url, HOOK_SECRET)


async def test_webhook_rejected_log_omits_endpoint_url(auth_client, receiver, logs):
    """A non-2xx rejection must not write its URL to the logs."""
    _Receiver.status_code = 500
    url = f"http://127.0.0.1:{receiver}/deliver/{HOOK_SECRET}/hook"
    async with AsyncSessionLocal() as db:
        hook = await _make_hook(db, url)
        delivery = await deliver_webhook(db, hook, "webhook.test", {})
    assert delivery.status == "retry_scheduled"
    assert delivery.error_message == "HTTP 500"
    _assert_no_url(logs, url, HOOK_SECRET)


async def test_webhook_transport_error_omits_url_from_log_and_stored_error(
    auth_client, logs
):
    """The failure branch logged ``hook.url`` *and* the exception text."""
    url = f"http://127.0.0.1:{_closed_port()}/deliver/{HOOK_SECRET}/hook"
    async with AsyncSessionLocal() as db:
        hook = await _make_hook(db, url)
        delivery = await deliver_webhook(db, hook, "webhook.test", {})
    assert delivery.success is False
    assert delivery.response_status is None
    assert delivery.error_message
    # The exception type stays diagnosable; the URL must not.
    assert "ConnectError" in delivery.error_message
    _assert_no_url([delivery.error_message], url, HOOK_SECRET)
    _assert_no_url(logs, url, HOOK_SECRET)


async def test_webhook_ssrf_stored_error_omits_endpoint_url(auth_client, logs):
    """A blocked delivery's stored error and log must not carry the URL.

    A malformed port makes the SSRF guard reject the destination before
    any request, which is how a pre-fix stored row could already carry an
    unparseable one.
    """
    url = f"https://hooks.example.com:NOTAPORT/{HOOK_SECRET}"
    async with AsyncSessionLocal() as db:
        hook = await _make_hook(db, url)
        delivery = await deliver_webhook(db, hook, "webhook.test", {})
    assert delivery.status == "dead"
    assert "SSRF" in (delivery.error_message or "")
    _assert_no_url([delivery.error_message], url, HOOK_SECRET)
    _assert_no_url(logs, url, HOOK_SECRET)


async def test_webhook_scheme_relative_destination_omits_url(auth_client, logs):
    """``//host:NOTAPORT/<token>`` has no ``scheme://`` run to match.

    A row created before #62 can hold a scheme-relative destination;
    ``_parse_url`` rejects it on the port and the guard's message used to
    quote the whole thing into ``error_message`` and the worker log.
    """
    url = f"//hooks.example.com:NOTAPORT/{HOOK_SECRET}"
    async with AsyncSessionLocal() as db:
        hook = await _make_hook(db, url)
        delivery = await deliver_webhook(db, hook, "webhook.test", {})
    assert delivery.status == "dead"
    assert "SSRF" in (delivery.error_message or "")
    assert "hooks.example.com" not in (delivery.error_message or "")
    _assert_no_url([delivery.error_message], url, HOOK_SECRET)
    _assert_no_url(logs, url, HOOK_SECRET)
    assert "hooks.example.com" not in "\n".join(logs)


async def test_webhook_schemeless_destination_omits_url(auth_client, logs):
    """``host:NOTAPORT/<token>`` puts the host in the *scheme* position.

    There is no netloc, so ``.port`` never raises and ``_parse_url``
    rejects on the scheme branch — whose message used to quote the host
    (and, for a ``<token>:hook`` destination, the token itself) into
    ``error_message`` and the worker log. Neither message has a
    ``scheme://`` run for ``strip_urls`` to match.
    """
    url = f"hooks.example.com:NOTAPORT/{HOOK_SECRET}"
    async with AsyncSessionLocal() as db:
        hook = await _make_hook(db, url)
        delivery = await deliver_webhook(db, hook, "webhook.test", {})
    assert delivery.status == "dead"
    assert "SSRF" in (delivery.error_message or "")
    assert "hooks.example.com" not in (delivery.error_message or "")
    _assert_no_url([delivery.error_message], url, HOOK_SECRET)
    _assert_no_url(logs, url, HOOK_SECRET)
    assert "hooks.example.com" not in "\n".join(logs)


# --- Slack alert (worker.send_slack_alert) -----------------------------------------


async def test_slack_alert_failure_log_omits_webhook_url(logs):
    """The Slack URL is a credential and was logged verbatim on failure."""
    # Loopback + closed port keeps this hermetic (no DNS, no real Slack);
    # the assertion is on the URL and the token it carries, not the host.
    url = f"http://127.0.0.1:{_closed_port()}/services/T000/B000/{SLACK_SECRET}"
    assert await send_slack_alert(url, {"text": "[PulseGrid] down"}) is None
    _assert_no_url(logs, url, SLACK_SECRET)


# --- Remediation (core.remediation.execute_remediation_action) ---------------------


async def test_remediation_success_log_omits_action_url(auth_client, receiver, logs):
    url = f"http://127.0.0.1:{receiver}/restart/{ACTION_SECRET}"
    async with AsyncSessionLocal() as db:
        action = await _make_action(db, url)
        run = await execute_remediation_action(db, action)
    assert run.status == "success"
    _assert_no_url(logs, url, ACTION_SECRET)


async def test_remediation_failure_log_omits_action_url(auth_client, receiver, logs):
    _Receiver.status_code = 503
    url = f"http://127.0.0.1:{receiver}/restart/{ACTION_SECRET}"
    async with AsyncSessionLocal() as db:
        action = await _make_action(db, url)
        run = await execute_remediation_action(db, action)
    assert run.status == "failed"
    assert run.error == "HTTP 503"
    _assert_no_url(logs, url, ACTION_SECRET)


async def test_remediation_transport_error_omits_url_from_log_and_stored_error(
    auth_client, logs
):
    url = f"http://127.0.0.1:{_closed_port()}/restart/{ACTION_SECRET}"
    async with AsyncSessionLocal() as db:
        action = await _make_action(db, url)
        run = await execute_remediation_action(db, action)
    assert run.status == "failed"
    assert run.response_code is None
    # Existing contract (test_v12_remediation): the type prefix stays.
    assert run.error.startswith("ConnectError:")
    _assert_no_url([run.error], url, ACTION_SECRET)
    _assert_no_url(logs, url, ACTION_SECRET)


async def test_remediation_ssrf_stored_error_omits_action_url(auth_client, logs):
    url = f"https://hooks.example.com:NOTAPORT/{ACTION_SECRET}"
    async with AsyncSessionLocal() as db:
        action = await _make_action(db, url)
        run = await execute_remediation_action(db, action)
    assert run.status == "failed"
    assert "SSRF" in (run.error or "")
    _assert_no_url([run.error], url, ACTION_SECRET)
    _assert_no_url(logs, url, ACTION_SECRET)


async def test_remediation_host_less_destination_omits_url(auth_client, logs):
    """``http:/<token>/restart`` parses to a scheme with no host.

    The guard's "has no host" message used to quote the destination, so
    the path's token reached ``run.error`` — which
    ``GET /remediation-actions/{id}/runs`` and the ``…/test`` response
    both return to every org member — and the worker log.
    """
    url = f"http:/{ACTION_SECRET}/restart"
    async with AsyncSessionLocal() as db:
        action = await _make_action(db, url)
        run = await execute_remediation_action(db, action)
    assert run.status == "failed"
    assert "SSRF" in (run.error or "")
    _assert_no_url([run.error], url, ACTION_SECRET)
    _assert_no_url(logs, url, ACTION_SECRET)


# --- Status-subscriber webhooks (worker.deliver_subscriber_webhooks) ---------------


async def test_subscriber_success_log_omits_endpoint_url(auth_client, receiver, logs):
    endpoint = f"http://127.0.0.1:{receiver}/sub/{SUB_SECRET}"
    async with AsyncSessionLocal() as db:
        sub = await _make_subscriber(db, endpoint)
        row = await _queued_row(db, sub.id)
        assert await deliver_subscriber_webhooks(db, now=NOW) == 1
        await db.refresh(row)
    assert row.status == "sent"
    assert row.last_error is None
    _assert_no_url(logs, endpoint, SUB_SECRET)
    # The row is still identifiable — by id, not by destination.
    joined = "\n".join(logs)
    assert row.event_type in joined
    assert str(row.id) in joined


async def test_subscriber_retry_log_omits_endpoint_url(auth_client, receiver, logs):
    """The retry branch logged the endpoint plus the error message."""
    _Receiver.status_code = 500
    endpoint = f"http://127.0.0.1:{receiver}/sub/{SUB_SECRET}"
    async with AsyncSessionLocal() as db:
        sub = await _make_subscriber(db, endpoint)
        row = await _queued_row(db, sub.id)
        assert await deliver_subscriber_webhooks(db, now=NOW) == 1
        await db.refresh(row)
    assert row.status == "retry_scheduled"
    assert row.last_error == "HTTP 500"
    _assert_no_url(logs, endpoint, SUB_SECRET)


async def test_subscriber_transport_error_omits_url_from_log_and_stored_error(
    auth_client, logs
):
    endpoint = f"http://127.0.0.1:{_closed_port()}/sub/{SUB_SECRET}"
    async with AsyncSessionLocal() as db:
        sub = await _make_subscriber(db, endpoint)
        row = await _queued_row(db, sub.id)
        assert await deliver_subscriber_webhooks(db, now=NOW) == 1
        await db.refresh(row)
    assert row.status == "retry_scheduled"
    assert row.last_error
    assert "ConnectError" in row.last_error
    _assert_no_url([row.last_error], endpoint, SUB_SECRET)
    _assert_no_url(logs, endpoint, SUB_SECRET)


async def test_subscriber_ssrf_stored_error_omits_endpoint_url(auth_client, logs):
    """The SSRF-block branch logged the endpoint and the URL-quoting error."""
    endpoint = f"https://status.example.com:NOTAPORT/{SUB_SECRET}"
    async with AsyncSessionLocal() as db:
        sub = await _make_subscriber(db, endpoint)
        row = await _queued_row(db, sub.id)
        assert await deliver_subscriber_webhooks(db, now=NOW) == 1
        await db.refresh(row)
    assert row.status == "failed"
    assert "SSRF" in (row.last_error or "")
    _assert_no_url([row.last_error], endpoint, SUB_SECRET)
    _assert_no_url(logs, endpoint, SUB_SECRET)


async def test_subscriber_quote_bearing_destination_omits_url(auth_client, logs):
    """An apostrophe in the endpoint path used to truncate the scrubber.

    ``repr`` switches to ``"`` delimiters when the string contains ``'``,
    and the old pattern stopped at the first quote — so the match ended at
    the apostrophe and stored, and logged, the remainder of the endpoint,
    token included.
    """
    endpoint = f"https://status.example.com:99999/a'{SUB_SECRET}"
    async with AsyncSessionLocal() as db:
        sub = await _make_subscriber(db, endpoint)
        row = await _queued_row(db, sub.id)
        assert await deliver_subscriber_webhooks(db, now=NOW) == 1
        await db.refresh(row)
    assert row.status == "failed"
    assert "SSRF" in (row.last_error or "")
    assert "status.example.com" not in (row.last_error or "")
    _assert_no_url([row.last_error], endpoint, SUB_SECRET)
    _assert_no_url(logs, endpoint, SUB_SECRET)
    assert "status.example.com" not in "\n".join(logs)


# --- The delivery paths must stay otherwise intact ---------------------------------


async def test_fix_does_not_change_delivery_outcomes(auth_client, receiver, logs):
    """Guard against the redaction dropping a real signal: a successful
    delivery still records its status, and the logs still say *what*
    happened (id + event), just never *where*."""
    url = f"http://127.0.0.1:{receiver}/deliver/{HOOK_SECRET}/hook"
    async with AsyncSessionLocal() as db:
        hook = await _make_hook(db, url)
        delivery = await deliver_webhook(db, hook, "webhook.test", {})
        await db.refresh(delivery)
    assert delivery.status == "delivered"
    assert delivery.success is True
    assert delivery.response_status == 200
    assert delivery.error_message is None
    # Still identifiable in the logs by its row id and event name.
    joined = "\n".join(logs)
    assert "webhook.test" in joined
    assert str(hook.id) in joined
