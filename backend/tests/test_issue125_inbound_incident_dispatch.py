"""Regression tests for #125: incidents auto-created by inbound ingest never
dispatched alerts, webhooks, remediation or live events.

The issue's repro, in its own words: *"Configuring an enabled alert
channel/webhook/remediation action and ingesting an alert into an auto-create
integration therefore creates a critical incident with zero notifications and
no timeline update."*

``ingest_alert`` (``app.api.v1.inbound``) stored the ``InboundEvent`` and, when
``auto_create_incident`` was set, the ``Incident`` — and then returned
``IngestResponse``. The module imported no dispatch/fire/remediation/publish
helper at all, so:

* no alert channel and no public status subscriber was notified
  (``dispatch_alerts``),
* no outbound webhook fired (``fire_webhook``),
* no enabled remediation action ran (``run_remediation_from_events``),
* no live dashboard event was published (``publish_org_event``),
* and the incident carried no opening ``IncidentUpdate`` timeline row, which
  every other incident-opening path adds (manual ``POST /incidents``, the
  worker's monitor and heartbeat transitions, template declare).

The loss is permanent: an inbound incident has no monitor and no heartbeat, so
the worker's ``_process_monitor`` and the heartbeat scan never see it and no
later cycle re-emits ``incident.opened``.

Every test follows that repro — configure the channels, ingest one alert into
an ``auto_create_incident`` integration, assert the incident reached them
exactly once. Outbound HTTP is faked through the seams the rest of the suite
already uses (``app.worker.send_slack_alert`` and
``app.core.remediation._make_client``); the webhook test binds a throwaway
loopback receiver, exactly as ``test_webhooks.py`` does.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app import worker
from app.api.v1 import inbound as inbound_mod
from app.core import events as events_mod
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import (
    Incident,
    IncidentUpdate,
    NotificationDelivery,
    RemediationRun,
    WebhookDelivery,
)

INGEST = "/api/v1/ingest"
INTEGRATIONS = "/api/v1/inbound-integrations"
REMEDIATION_URL = "https://remediate.test.io/hook"
SLACK_URL = "https://hooks.slack.com/services/T000TEST/SECRET-not-in-ledger"
HOOK_SECRET = "whsec_test_issue125"


# --- Faked outbound HTTP (same seams as test_issue115 / test_v14) ----------------


class _FakeResponse:
    def __init__(self, status_code: int):
        self.status_code = status_code


class _FakeClient:
    """Stand-in for httpx.AsyncClient; records every ``request`` call."""

    calls: list[dict] = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def request(self, method, url, content=None, headers=None):
        type(self).calls.append({"method": method, "url": url, "content": content})
        return _FakeResponse(200)


@pytest.fixture()
def fake_remediation_http(monkeypatch):
    """Capture remediation action HTTP without touching a socket."""
    _FakeClient.calls = []
    monkeypatch.setattr("app.core.remediation._make_client", _FakeClient)
    return _FakeClient


@pytest.fixture()
def slack(monkeypatch):
    """Capture alert-channel sends; records ``(url, payload)`` per attempt."""
    calls: list[tuple[str, dict]] = []

    async def fake_send(url, payload):
        calls.append((url, payload))
        return 200

    monkeypatch.setattr(worker, "send_slack_alert", fake_send)
    return calls


# --- Loopback webhook receiver (same pattern as test_webhooks.py) -----------------

_webhook_posts: list[dict] = []


class _Receiver(BaseHTTPRequestHandler):
    """Captures signed POSTs and replies 200."""

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        _webhook_posts.append(
            {
                "headers": {k.lower(): v for k, v in self.headers.items()},
                "body": self.rfile.read(length),
            }
        )
        self.send_response(200)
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
    _webhook_posts.clear()
    yield f"http://127.0.0.1:{server.server_address[1]}/hook"
    server.shutdown()
    server.server_close()
    thread.join(timeout=2)


@pytest.fixture()
def live(monkeypatch):
    """Capture ``publish_org_event`` writes; records ``(channel, json)``."""
    published: list[tuple[str, str]] = []

    class _FakeRedis:
        async def publish(self, channel, data):
            published.append((channel, data))
            return 1

    # conftest points REDIS_URL at a dead port, so the real publish would
    # silently degrade to False; patching the client seam keeps the real
    # ``publish_org_event`` (and its LIVE_EVENTS filter) in the path.
    monkeypatch.setattr(events_mod, "get_redis", lambda: _FakeRedis())
    return published


# --- Helpers ---------------------------------------------------------------------


async def _create_channel(auth_client) -> dict:
    resp = await auth_client.post(
        "/api/v1/alert-channels",
        json={"type": "slack", "config": {"webhook_url": SLACK_URL}},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_hook(auth_client, url: str, **overrides) -> dict:
    payload = {"url": url, "secret": HOOK_SECRET, "events": ["incident.opened"]}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/webhooks", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_action(auth_client, name: str, **overrides) -> dict:
    payload = {"name": name, "url": REMEDIATION_URL}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/remediation-actions", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_integration(auth_client, name: str = "Datadog", **overrides) -> dict:
    resp = await auth_client.post(
        INTEGRATIONS, json={"name": name, **overrides}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_monitor(auth_client, name: str) -> dict:
    resp = await auth_client.post(
        "/api/v1/monitors",
        json={"name": name, "url": "127.0.0.1:1", "monitor_type": "tcp"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _ingest(token: str, body: dict | None = None):
    """POST the public ingest URL — anonymous, the token is the credential."""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as ac:
        return await ac.post(f"{INGEST}/{token}", json=body if body is not None else {})


async def _incident(incident_id: int) -> Incident:
    async with AsyncSessionLocal() as db:
        row = await db.get(Incident, incident_id)
        assert row is not None
        return row


async def _rows(model, **filters) -> list:
    async with AsyncSessionLocal() as db:
        stmt = select(model).order_by(model.id)
        for column, value in filters.items():
            stmt = stmt.where(getattr(model, column) == value)
        return list((await db.scalars(stmt)).all())


async def _timeline(incident_id: int) -> list[IncidentUpdate]:
    return await _rows(IncidentUpdate, incident_id=incident_id)


# --- The issue's repro: every channel fires for an ingested incident ----------------


async def test_ingest_auto_create_incident_dispatches_every_channel(
    auth_client, receiver, fake_remediation_http, slack, live
):
    """The issue's exact repro, end to end.

    An enabled Slack channel, an outbound webhook subscribed to
    ``incident.opened`` and an enabled org-wide remediation action are all
    configured, then one alert is ingested into an ``auto_create_incident``
    integration. On the buggy code the incident was committed and the handler
    returned, so *every* delivery assertion below fails: no Slack call, no
    webhook POST, no ``RemediationRun``, no live event and no timeline row.
    """
    channel = await _create_channel(auth_client)
    hook = await _create_hook(auth_client, receiver, name="Ops")
    action = await _create_action(auth_client, "Page on-call")
    integration = await _create_integration(auth_client, "Datadog")

    resp = await _ingest(
        integration["ingest_token"],
        {"title": "API error spike", "severity": "critical", "external_id": "ext-42"},
    )
    assert resp.status_code == 200, resp.text
    incident_id = resp.json()["incident_id"]
    assert incident_id is not None, resp.text
    incident = await _incident(incident_id)

    # 1. Alert channel (and the V6.3 subscriber fan-out ledger) fired once.
    assert len(slack) == 1, slack
    assert slack[0][0] == SLACK_URL
    assert "API error spike" in slack[0][1]["text"]
    assert "critical" in slack[0][1]["text"]
    deliveries = await _rows(NotificationDelivery, channel_id=channel["id"])
    assert len(deliveries) == 1, [d.status for d in deliveries]
    assert deliveries[0].event_type == "incident.opened"
    assert deliveries[0].incident_id == incident_id
    assert deliveries[0].status == "delivered"
    assert deliveries[0].response_status == 200

    # 2. Outbound webhook: exactly one signed POST, and the payload carries
    #    the incident with null monitor/heartbeat targets.
    assert len(_webhook_posts) == 1, _webhook_posts
    assert _webhook_posts[0]["headers"]["x-pulsegrid-event"] == "incident.opened"
    sent = json.loads(_webhook_posts[0]["body"])
    assert sent["event"] == "incident.opened"
    assert sent["incident"]["id"] == incident_id
    assert sent["incident"]["title"] == "API error spike"
    assert sent["incident"]["severity"] == "critical"
    assert sent["incident"]["monitor"] is None
    assert sent["incident"]["heartbeat"] is None
    hook_rows = await _rows(WebhookDelivery, endpoint_id=hook["id"])
    assert len(hook_rows) == 1
    assert hook_rows[0].event_type == "incident.opened"
    assert hook_rows[0].status == "delivered"
    assert hook_rows[0].response_status == 200

    # 3. Remediation: the org-wide action fired exactly once for this incident.
    assert len(fake_remediation_http.calls) == 1, fake_remediation_http.calls
    assert fake_remediation_http.calls[0]["url"] == REMEDIATION_URL
    runs = await _rows(RemediationRun, action_id=action["id"])
    assert len(runs) == 1
    assert runs[0].incident_id == incident_id
    assert runs[0].status == "success"

    # 4. Live dashboard stream: exactly one incident.opened on the org channel.
    assert len(live) == 1, live
    channel_name, payload_json = live[0]
    assert channel_name == f"org:{incident.org_id}:events"
    published = json.loads(payload_json)
    assert published["event"] == "incident.opened"
    assert published["incident"]["id"] == incident_id

    # 5. Timeline: the opening IncidentUpdate row the other paths all add.
    timeline = await _timeline(incident_id)
    assert len(timeline) == 1
    assert timeline[0].status == "investigating"
    assert "Datadog" in timeline[0].message


async def test_ingest_fires_each_channel_once_per_incident(
    auth_client, receiver, fake_remediation_http, slack, live
):
    """One ingest == one incident == one delivery per channel.

    Guards the fix against double-dispatch (the handler must not notify twice
    for the same event) while still notifying once per *incident*: a second
    alert opens a second incident and fires the channels again.
    """
    channel = await _create_channel(auth_client)
    hook = await _create_hook(auth_client, receiver, name="Ops")
    action = await _create_action(auth_client, "Page on-call")
    integration = await _create_integration(auth_client, "Datadog")

    first = await _ingest(
        integration["ingest_token"], {"title": "First", "severity": "critical"}
    )
    assert first.status_code == 200, first.text
    assert len(slack) == 1
    assert len(_webhook_posts) == 1
    assert len(fake_remediation_http.calls) == 1
    assert len(live) == 1
    assert len(await _rows(NotificationDelivery, channel_id=channel["id"])) == 1
    assert len(await _rows(WebhookDelivery, endpoint_id=hook["id"])) == 1
    assert len(await _rows(RemediationRun, action_id=action["id"])) == 1

    second = await _ingest(
        integration["ingest_token"], {"title": "Second", "severity": "warning"}
    )
    assert second.status_code == 200, second.text
    assert second.json()["incident_id"] != first.json()["incident_id"]
    assert len(slack) == 2
    assert len(_webhook_posts) == 2
    assert len(fake_remediation_http.calls) == 2
    assert len(live) == 2
    run_ids = {run.incident_id for run in await _rows(RemediationRun)}
    assert run_ids == {first.json()["incident_id"], second.json()["incident_id"]}


async def test_monitor_scoped_action_does_not_fire_for_inbound_incident(
    auth_client, receiver, fake_remediation_http, slack, live
):
    """Scoping guard for the new dispatch, not a pre-fix-passing guard.

    An action narrowed to a monitor must not fire for an inbound incident:
    ``maybe_run_remediation`` matches org-wide (``monitor_id`` NULL) actions
    only when the incident has no monitor. The *scoped* half of this assertion
    holds before the fix too (nothing fired at all), but the test as a whole
    **fails at the merge-base** — it also asserts the monitor-less channels do
    fire, which is exactly what #125 was missing.
    """
    monitor = await _create_monitor(auth_client, "ScopedTarget")
    channel = await _create_channel(auth_client)
    hook = await _create_hook(auth_client, receiver, name="Scoped Ops")
    action = await _create_action(
        auth_client, "Only for ScopedTarget", monitor_id=monitor["id"]
    )
    integration = await _create_integration(auth_client, "Scoped")

    resp = await _ingest(
        integration["ingest_token"], {"title": "Inbound alert", "severity": "critical"}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["incident_id"] is not None

    # The scoped action stays silent...
    assert fake_remediation_http.calls == []
    assert await _rows(RemediationRun, action_id=action["id"]) == []
    # ...while the monitor-less channels still fire — the guard is about
    # scoping, not about dispatch being skipped for inbound incidents.
    assert len(slack) == 1
    assert len(_webhook_posts) == 1
    assert len(live) == 1
    assert len(await _rows(NotificationDelivery, channel_id=channel["id"])) == 1
    assert len(await _rows(WebhookDelivery, endpoint_id=hook["id"])) == 1


async def test_ingest_without_auto_create_dispatches_nothing(
    auth_client, receiver, fake_remediation_http, slack, live
):
    """Over-fire guard: with ``auto_create_incident=false`` there is no
    incident, so there is nothing to dispatch and no channel may be hit."""
    channel = await _create_channel(auth_client)
    hook = await _create_hook(auth_client, receiver, name="Ops")
    action = await _create_action(auth_client, "Page on-call")
    integration = await _create_integration(
        auth_client, "Cron Job", auto_create_incident=False
    )

    resp = await _ingest(
        integration["ingest_token"], {"title": "Job late", "severity": "warning"}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["incident_id"] is None

    assert slack == []
    assert _webhook_posts == []
    assert fake_remediation_http.calls == []
    assert live == []
    assert await _rows(NotificationDelivery, channel_id=channel["id"]) == []
    assert await _rows(WebhookDelivery, endpoint_id=hook["id"]) == []
    assert await _rows(RemediationRun, action_id=action["id"]) == []


async def test_ingest_succeeds_when_dispatch_raises(
    auth_client, receiver, caplog, monkeypatch
):
    """Best-effort guard: the event and incident are committed *before*
    dispatch runs, so a notification fault must not turn the ingest into a
    500 — that would make the sending system retry and duplicate the incident.

    Also pins the issue #89 log discipline: the failure summary never carries
    the destination URL (a webhook URL is a capability token).
    """

    async def boom(*args, **kwargs):
        raise RuntimeError(f"endpoint {REMEDIATION_URL} exploded")

    monkeypatch.setattr(inbound_mod, "fire_webhook", boom)
    integration = await _create_integration(auth_client, "Flaky")

    with caplog.at_level("WARNING", logger="pulsegrid.api.inbound"):
        resp = await _ingest(
            integration["ingest_token"], {"title": "Still stored", "severity": "info"}
        )

    assert resp.status_code == 200, resp.text
    incident_id = resp.json()["incident_id"]
    assert incident_id is not None
    # The incident, its event link and its timeline row all survived.
    timeline = await _timeline(incident_id)
    assert len(timeline) == 1
    events = await _rows(inbound_mod.InboundEvent, incident_id=incident_id)
    assert len(events) == 1
    # The URL in the exception text is stripped from the log line.
    assert "inbound incident dispatch failed" in caplog.text
    assert REMEDIATION_URL not in caplog.text


async def test_webhook_fault_does_not_suppress_the_other_channels(
    auth_client,
    receiver,
    fake_remediation_http,
    slack,
    live,
    caplog,
    monkeypatch,
):
    """A fault in one channel group must not silently drop the other three.

    ``fire_webhook`` is made to raise. The realistic escape is a DB error on
    its endpoint select or on ``deliver_webhook``'s own commit — both outside
    the ``SSRFBlocked`` / ``httpx.HTTPError`` pair ``deliver_webhook`` catches.
    Alert channels, remediation and the live stream must still deliver: nothing
    re-emits ``incident.opened`` for a monitor-less incident, and a channel
    that never ran writes no ledger row for either retry sweep.
    """

    async def boom(*args, **kwargs):
        raise RuntimeError("webhook endpoint select blew up")

    monkeypatch.setattr(inbound_mod, "fire_webhook", boom)
    channel = await _create_channel(auth_client)
    hook = await _create_hook(auth_client, receiver, name="Ops")
    action = await _create_action(auth_client, "Page on-call")
    integration = await _create_integration(auth_client, "Datadog")

    with caplog.at_level("WARNING", logger="pulsegrid.api.inbound"):
        resp = await _ingest(
            integration["ingest_token"],
            {"title": "Partial fan-out", "severity": "critical"},
        )

    assert resp.status_code == 200, resp.text
    incident_id = resp.json()["incident_id"]
    assert incident_id is not None

    # The other three channels delivered despite the webhook fault...
    assert len(slack) == 1
    assert len(await _rows(NotificationDelivery, channel_id=channel["id"])) == 1
    assert len(fake_remediation_http.calls) == 1
    runs = await _rows(RemediationRun, action_id=action["id"])
    assert len(runs) == 1
    assert runs[0].incident_id == incident_id
    assert len(live) == 1

    # ...the webhook group is the one that failed, and it is logged as such.
    assert _webhook_posts == []
    assert await _rows(WebhookDelivery, endpoint_id=hook["id"]) == []
    assert "inbound incident dispatch failed (webhooks" in caplog.text
