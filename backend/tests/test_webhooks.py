"""V5.3: signed outbound webhooks & delivery logs.

Covers HMAC-SHA256 signature verification against a real local HTTP
receiver, test-fire delivery logging (success, non-2xx, unreachable),
event filtering (subscription list / NULL = all / empty = none / inactive),
the ``heartbeat.missed`` webhook event end-to-end, the audit trail, secret
reveal, cascade delete and org isolation.
"""
import hashlib
import hmac
import json
import threading
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import AuditLog, Heartbeat, WebhookDelivery, WebhookEndpoint
from app.worker import check_heartbeats, fire_webhook

# Known signing secret so tests can recompute the expected HMAC themselves.
SECRET = "whsec_test_signature_secret"
NOW = datetime.now(UTC)


# --- Local webhook receiver ------------------------------------------------------

_received: list[dict] = []


class _Receiver(BaseHTTPRequestHandler):
    """Captures signed POSTs; replies with ``status_code`` (default 200)."""

    status_code = 200

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        _received.append(
            {
                "headers": {k.lower(): v for k, v in self.headers.items()},
                "body": body,
            }
        )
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
    _received.clear()
    _Receiver.status_code = 200
    yield f"http://127.0.0.1:{server.server_address[1]}/hook"
    server.shutdown()
    server.server_close()
    thread.join(timeout=2)


# --- Helpers ---------------------------------------------------------------------


async def _create_hook(auth_client, url: str, **overrides) -> dict:
    payload = {"url": url, "secret": SECRET}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/webhooks", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _register_extra_client(email: str, org_name: str) -> AsyncClient:
    """A second authenticated client (different user/org) for isolation tests."""
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    resp = await ac.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "supersecret1",
            "full_name": "Other Owner",
            "org_name": org_name,
        },
    )
    assert resp.status_code == 201, resp.text
    ac.headers["Authorization"] = f"Bearer {resp.json()['access_token']}"
    return ac


# --- Signature & delivery log ------------------------------------------------------


async def test_test_fire_signature_and_delivery_log(auth_client, receiver):
    hook = await _create_hook(
        auth_client,
        receiver,
        name="Primary",
        events=["webhook.test", "incident.opened"],
    )
    assert hook["name"] == "Primary"
    assert hook["events"] == ["webhook.test", "incident.opened"]
    assert "secret" not in hook  # full secret never returned by CRUD

    resp = await auth_client.post(f"/api/v1/webhooks/{hook['id']}/test")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["delivered"] is True
    assert body["status_code"] == 200
    assert body["error"] is None

    # The receiver saw exactly one signed POST with a valid HMAC-SHA256.
    assert len(_received) == 1
    got = _received[0]
    expected = hmac.new(SECRET.encode(), got["body"], hashlib.sha256).hexdigest()
    assert got["headers"]["x-pulsegrid-signature"] == f"sha256={expected}"
    assert got["headers"]["x-pulsegrid-event"] == "webhook.test"
    payload = json.loads(got["body"])
    assert payload["event"] == "webhook.test"
    assert payload["org"] == "test-org"

    # ...and the attempt is in the delivery log.
    deliveries = await auth_client.get(f"/api/v1/webhooks/{hook['id']}/deliveries")
    assert deliveries.status_code == 200
    rows = deliveries.json()
    assert len(rows) == 1
    assert rows[0]["event_type"] == "webhook.test"
    assert rows[0]["success"] is True
    assert rows[0]["response_status"] == 200
    assert rows[0]["error_message"] is None
    assert rows[0]["payload_json"] == got["body"].decode()

    # The signing secret is fetchable on demand for the copy button.
    secret = await auth_client.get(f"/api/v1/webhooks/{hook['id']}/secret")
    assert secret.status_code == 200
    assert secret.json() == {"secret": SECRET}


async def test_test_fire_bypasses_subscription(auth_client, receiver):
    # An explicit test fire always delivers, even when the event is not
    # in the subscription list.
    hook = await _create_hook(auth_client, receiver, events=["incident.opened"])
    resp = await auth_client.post(f"/api/v1/webhooks/{hook['id']}/test")
    assert resp.json()["delivered"] is True
    assert len(_received) == 1


async def test_failed_delivery_is_logged(auth_client, receiver):
    _Receiver.status_code = 500
    hook = await _create_hook(auth_client, receiver)
    resp = await auth_client.post(f"/api/v1/webhooks/{hook['id']}/test")
    body = resp.json()
    assert body["delivered"] is False
    assert body["status_code"] == 500
    rows = (await auth_client.get(f"/api/v1/webhooks/{hook['id']}/deliveries")).json()
    assert len(rows) == 1
    assert rows[0]["success"] is False
    assert rows[0]["response_status"] == 500
    assert "500" in rows[0]["error_message"]


async def test_unreachable_endpoint_is_logged(auth_client):
    # Port 1 on localhost refuses connections immediately.
    hook = await _create_hook(auth_client, "http://127.0.0.1:1/hook")
    resp = await auth_client.post(f"/api/v1/webhooks/{hook['id']}/test")
    body = resp.json()
    assert body["delivered"] is False
    assert body["status_code"] is None
    assert body["error"]
    rows = (await auth_client.get(f"/api/v1/webhooks/{hook['id']}/deliveries")).json()
    assert len(rows) == 1
    assert rows[0]["success"] is False
    assert rows[0]["response_status"] is None
    assert rows[0]["error_message"]


# --- Event filtering -----------------------------------------------------------------


async def test_event_filtering(auth_client, receiver):
    subscribed = await _create_hook(auth_client, receiver, events=["incident.resolved"])
    everything = await _create_hook(auth_client, receiver, events=None)  # NULL => all
    muted = await _create_hook(auth_client, receiver, events=[])
    inactive = await _create_hook(
        auth_client, receiver, events=["incident.opened"], is_active=False
    )
    payload = {"event": "probe", "n": 1}

    async with AsyncSessionLocal() as db:
        org_id = (await db.get(WebhookEndpoint, subscribed["id"])).org_id
        # incident.opened: only the everything-hook (NULL list) qualifies;
        # subscribed excludes it, muted is empty, inactive is never selected.
        await fire_webhook(db, org_id, "incident.opened", payload)
        assert len(_received) == 1
        # incident.resolved: subscribed + everything qualify.
        await fire_webhook(db, org_id, "incident.resolved", payload)
        assert len(_received) == 3

    # Delivery logs mirror exactly what was delivered (newest first).
    sub_rows = (
        await auth_client.get(f"/api/v1/webhooks/{subscribed['id']}/deliveries")
    ).json()
    assert [r["event_type"] for r in sub_rows] == ["incident.resolved"]
    all_rows = (
        await auth_client.get(f"/api/v1/webhooks/{everything['id']}/deliveries")
    ).json()
    assert [r["event_type"] for r in all_rows] == [
        "incident.resolved",
        "incident.opened",
    ]
    assert (
        await auth_client.get(f"/api/v1/webhooks/{muted['id']}/deliveries")
    ).json() == []
    assert (
        await auth_client.get(f"/api/v1/webhooks/{inactive['id']}/deliveries")
    ).json() == []


# --- Event sources (API paths) --------------------------------------------------------


async def test_manual_incident_fires_webhook(auth_client, receiver):
    monitor = await auth_client.post(
        "/api/v1/monitors", json={"name": "Manual", "url": "https://a.example"}
    )
    assert monitor.status_code == 201, monitor.text
    await _create_hook(auth_client, receiver, events=["incident.opened"])
    created = await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor.json()["id"], "title": "Manual", "severity": "major"},
    )
    assert created.status_code == 201, created.text
    assert len(_received) == 1
    assert _received[0]["headers"]["x-pulsegrid-event"] == "incident.opened"
    incident = json.loads(_received[0]["body"])["incident"]
    assert incident["title"] == "Manual"


async def _make_heartbeat_overdue(auth_client) -> dict:
    hb = await auth_client.post(
        "/api/v1/heartbeats",
        json={"name": "nightly-etl", "expected_interval_seconds": 60, "grace_seconds": 0},
    )
    assert hb.status_code == 201, hb.text
    heartbeat_data = hb.json()
    # Make the heartbeat overdue (last ping two hours ago; SQLite strips tz
    # on bind, so seed naive UTC like the other seed helpers).
    async with AsyncSessionLocal() as db:
        heartbeat = await db.get(Heartbeat, heartbeat_data["id"])
        heartbeat.last_ping_at = (NOW - timedelta(hours=2)).replace(tzinfo=None)
        await db.commit()
    return heartbeat_data


async def test_heartbeat_missed_event_fires(auth_client, receiver):
    await _create_hook(auth_client, receiver, events=["heartbeat.missed"])
    heartbeat_data = await _make_heartbeat_overdue(auth_client)

    async with AsyncSessionLocal() as db:
        results = await check_heartbeats(db)
        fired: list[str] = []
        for org_id, events in results:
            for event_name, payload in events.webhook_events:
                fired.append(event_name)
                await fire_webhook(db, org_id, event_name, payload)

    # The missed check-in opens an incident AND emits heartbeat.missed...
    assert "heartbeat.missed" in fired
    assert "incident.opened" in fired
    # ...but only the heartbeat.missed subscriber received anything.
    assert len(_received) == 1
    assert _received[0]["headers"]["x-pulsegrid-event"] == "heartbeat.missed"
    body = json.loads(_received[0]["body"])
    assert body["heartbeat"]["id"] == heartbeat_data["id"]


async def test_ping_recovery_fires_resolved_webhook(auth_client, receiver):
    await _create_hook(auth_client, receiver, events=["incident.resolved"])
    heartbeat_data = await _make_heartbeat_overdue(auth_client)
    async with AsyncSessionLocal() as db:
        await check_heartbeats(db)  # opens the incident

    # The cron job checks in: auto-resolve fires incident.resolved via the
    # public ping endpoint.
    ping = await auth_client.post(f"/api/v1/ping/{heartbeat_data['token']}")
    assert ping.status_code == 200, ping.text
    assert len(_received) == 1
    assert _received[0]["headers"]["x-pulsegrid-event"] == "incident.resolved"
    body = json.loads(_received[0]["body"])
    assert body["incident"]["status"] == "resolved"


# --- Validation, audit, lifecycle ------------------------------------------------------


async def test_event_validation_and_patch(auth_client):
    bad = await auth_client.post(
        "/api/v1/webhooks",
        json={"url": "https://hooks.example.com/x", "events": ["incident.opened", "nope.bad"]},
    )
    assert bad.status_code == 422

    hook = await _create_hook(auth_client, "https://hooks.example.com/y")
    assert hook["events"] is None  # default: every event
    assert hook["name"] is None

    patched = await auth_client.patch(
        f"/api/v1/webhooks/{hook['id']}",
        json={"name": "Renamed", "events": ["heartbeat.missed"]},
    )
    assert patched.status_code == 200
    assert patched.json()["name"] == "Renamed"
    assert patched.json()["events"] == ["heartbeat.missed"]

    # null events => back to "all events"
    patched = await auth_client.patch(
        f"/api/v1/webhooks/{hook['id']}", json={"events": None}
    )
    assert patched.status_code == 200
    assert patched.json()["events"] is None


async def test_webhook_audit_trail(auth_client):
    hook = await _create_hook(auth_client, "https://hooks.example.com/audit")
    deleted = await auth_client.delete(f"/api/v1/webhooks/{hook['id']}")
    assert deleted.status_code == 204

    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(AuditLog).where(
                    AuditLog.action.in_(["webhook.create", "webhook.delete"])
                )
            )
        ).all()
    by_action = {row.action: row for row in rows}
    assert set(by_action) == {"webhook.create", "webhook.delete"}
    assert by_action["webhook.create"].resource_type == "webhook"
    assert by_action["webhook.delete"].resource_type == "webhook"


async def test_delete_cascades_deliveries(auth_client, receiver):
    hook = await _create_hook(auth_client, receiver)
    resp = await auth_client.post(f"/api/v1/webhooks/{hook['id']}/test")
    assert resp.json()["delivered"] is True
    deleted = await auth_client.delete(f"/api/v1/webhooks/{hook['id']}")
    assert deleted.status_code == 204

    async with AsyncSessionLocal() as db:
        rows = (await db.scalars(select(WebhookDelivery))).all()
        assert rows == []


async def test_webhook_org_isolation(auth_client):
    hook = await _create_hook(auth_client, "https://hooks.example.com/iso")
    other = await _register_extra_client("wh-other@test.io", "WH Other Org")
    try:
        listed = await other.get("/api/v1/webhooks")
        assert listed.status_code == 200
        assert listed.json() == []
        for resp in (
            await other.get(f"/api/v1/webhooks/{hook['id']}/deliveries"),
            await other.get(f"/api/v1/webhooks/{hook['id']}/secret"),
            await other.post(f"/api/v1/webhooks/{hook['id']}/test"),
            await other.delete(f"/api/v1/webhooks/{hook['id']}"),
        ):
            assert resp.status_code == 404
        # The owner's webhook is untouched.
        intact = await auth_client.get("/api/v1/webhooks")
        assert [h["id"] for h in intact.json()] == [hook["id"]]
    finally:
        await other.aclose()
