"""Issue #168: manual replay must not re-send superseded attempts.

Both manual replay endpoints (``POST /webhooks/{id}/deliveries/{id}/replay``
and ``POST /alert-channels/deliveries/{id}/retry``) validated only the
named row's status. A failed attempt keeps its ``failed`` status forever
(the replay writes a NEW row), so after a successful replay delivered the
logical event, replaying the OLD row again passed the status check and
re-sent the payload — a duplicate external delivery (and a duplicate
attempt number under concurrent replays). The worker sweeps already guard
against this with a superseded-attempt existence check; the handlers now
mirror it: only the group's *latest* attempt may be replayed, a
superseded row is a 409 and sends nothing.

Outbound HTTP uses a real local receiver for the webhook side (mirroring
``test_v14_webhook_retries.py``) and the mocked ``send_slack_alert``
seam for the notification side (mirroring ``test_v14_notification_ledger.py``).
"""
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from sqlalchemy import select

from app import worker
from app.core.database import AsyncSessionLocal
from app.models import AlertChannel, NotificationDelivery, WebhookDelivery, WebhookEndpoint
from app.worker import deliver_alert_notification, fire_webhook

SECRET = "whsec_test_signature_secret"
SLACK_URL = "https://hooks.slack.com/services/T000TEST/SECRET-not-in-ledger"


# --- Local webhook receiver ------------------------------------------------------


_received: list[dict] = []


class _Receiver(BaseHTTPRequestHandler):
    """Captures signed POSTs; replies with ``status_code`` (default 200)."""

    status_code = 200

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        _received.append({"body": body})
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


async def _rows_for(hook_id: int) -> list[WebhookDelivery]:
    async with AsyncSessionLocal() as db:
        return list(
            (
                await db.scalars(
                    select(WebhookDelivery)
                    .where(WebhookDelivery.endpoint_id == hook_id)
                    .order_by(WebhookDelivery.id)
                )
            ).all()
        )


async def _fire(auth_client, hook: dict, event: str = "incident.opened") -> None:
    async with AsyncSessionLocal() as db:
        org_id = (await db.get(WebhookEndpoint, hook["id"])).org_id
        await fire_webhook(db, org_id, event, {"event": event, "v": 1})


async def _create_channel(auth_client, **overrides) -> dict:
    payload = {"type": "slack", "config": {"webhook_url": SLACK_URL}}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/alert-channels", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _slack_fake(outcomes: list, calls: list):
    async def fake_send(url, payload):
        calls.append((url, payload))
        return outcomes.pop(0)

    return fake_send


async def _notif_rows(channel_id: int) -> list[NotificationDelivery]:
    async with AsyncSessionLocal() as db:
        return list(
            (
                await db.scalars(
                    select(NotificationDelivery)
                    .where(NotificationDelivery.channel_id == channel_id)
                    .order_by(NotificationDelivery.id)
                )
            ).all()
        )


# --- Webhook replay: superseded rows are refused ---------------------------------


async def test_replay_superseded_row_is_409_and_sends_nothing(
    auth_client, receiver
):
    # Issue #168 core scenario: attempt 1 fails, the replay delivers
    # attempt 2, replaying attempt 1 AGAIN must not re-send.
    _Receiver.status_code = 400
    hook = await _create_hook(auth_client, receiver)
    await _fire(auth_client, hook)
    rows = await _rows_for(hook["id"])
    assert rows[0].status == "failed"
    assert len(_received) == 1

    _Receiver.status_code = 200
    replay = await auth_client.post(
        f"/api/v1/webhooks/{hook['id']}/deliveries/{rows[0].id}/replay"
    )
    assert replay.status_code == 200, replay.text
    assert replay.json()["attempt"] == 2
    assert replay.json()["status"] == "delivered"
    assert len(_received) == 2

    # The old row is still ``failed`` (the replay wrote a new row), so
    # the status check alone would pass — the superseded guard must 409.
    again = await auth_client.post(
        f"/api/v1/webhooks/{hook['id']}/deliveries/{rows[0].id}/replay"
    )
    assert again.status_code == 409, again.text
    assert "superseded" in again.json()["detail"]
    assert len(await _rows_for(hook["id"])) == 2  # no new row
    assert len(_received) == 2  # nothing re-sent


async def test_replay_superseded_but_latest_failed_row_still_replays(
    auth_client, receiver
):
    # Positive control + strict-latest semantics: with attempt 2 now
    # terminal ``failed``, attempt 1 is superseded (409), but attempt 2
    # itself — the group's latest — remains replayable.
    _Receiver.status_code = 400
    hook = await _create_hook(auth_client, receiver)
    await _fire(auth_client, hook)
    rows = await _rows_for(hook["id"])
    assert rows[0].status == "failed"

    replay = await auth_client.post(
        f"/api/v1/webhooks/{hook['id']}/deliveries/{rows[0].id}/replay"
    )
    assert replay.status_code == 200, replay.text
    assert replay.json()["attempt"] == 2
    assert replay.json()["status"] == "failed"  # 400 is non-retryable
    second = (await _rows_for(hook["id"]))[1]

    superseded = await auth_client.post(
        f"/api/v1/webhooks/{hook['id']}/deliveries/{rows[0].id}/replay"
    )
    assert superseded.status_code == 409, superseded.text
    assert "superseded" in superseded.json()["detail"]

    _Receiver.status_code = 200
    latest = await auth_client.post(
        f"/api/v1/webhooks/{hook['id']}/deliveries/{second.id}/replay"
    )
    assert latest.status_code == 200, latest.text
    assert latest.json()["attempt"] == 3
    assert latest.json()["status"] == "delivered"
    assert len(await _rows_for(hook["id"])) == 3
    assert len(_received) == 3


# --- Alert-channel replay: same guard --------------------------------------------


async def test_notification_replay_superseded_is_409_and_sends_nothing(
    auth_client, monkeypatch
):
    calls: list = []
    monkeypatch.setattr(worker, "send_slack_alert", _slack_fake([400, 200], calls))
    channel = await _create_channel(auth_client)
    async with AsyncSessionLocal() as db:
        row = await db.get(AlertChannel, channel["id"])
        first = await deliver_alert_notification(
            db, row, "incident.opened", {"text": "boom"}, incident_id=7
        )
    assert first.status == "failed"
    assert len(calls) == 1

    replay = await auth_client.post(
        f"/api/v1/alert-channels/deliveries/{first.id}/retry"
    )
    assert replay.status_code == 200, replay.text
    assert replay.json()["attempt"] == 2
    assert replay.json()["status"] == "delivered"
    assert len(calls) == 2

    again = await auth_client.post(
        f"/api/v1/alert-channels/deliveries/{first.id}/retry"
    )
    assert again.status_code == 409, again.text
    assert "superseded" in again.json()["detail"]
    assert len(await _notif_rows(channel["id"])) == 2  # no new row
    assert len(calls) == 2  # nothing re-sent


async def test_notification_replay_superseded_but_latest_still_replays(
    auth_client, monkeypatch
):
    calls: list = []
    monkeypatch.setattr(worker, "send_slack_alert", _slack_fake([400, 400, 200], calls))
    channel = await _create_channel(auth_client)
    async with AsyncSessionLocal() as db:
        row = await db.get(AlertChannel, channel["id"])
        first = await deliver_alert_notification(
            db, row, "incident.opened", {"text": "boom"}, incident_id=7
        )
    assert first.status == "failed"

    replay = await auth_client.post(
        f"/api/v1/alert-channels/deliveries/{first.id}/retry"
    )
    assert replay.status_code == 200, replay.text
    assert replay.json()["attempt"] == 2
    assert replay.json()["status"] == "failed"  # 400 is non-retryable
    second_id = replay.json()["id"]

    superseded = await auth_client.post(
        f"/api/v1/alert-channels/deliveries/{first.id}/retry"
    )
    assert superseded.status_code == 409, superseded.text
    assert "superseded" in superseded.json()["detail"]

    latest = await auth_client.post(
        f"/api/v1/alert-channels/deliveries/{second_id}/retry"
    )
    assert latest.status_code == 200, latest.text
    assert latest.json()["attempt"] == 3
    assert latest.json()["status"] == "delivered"
    assert len(await _notif_rows(channel["id"])) == 3
    assert len(calls) == 3
