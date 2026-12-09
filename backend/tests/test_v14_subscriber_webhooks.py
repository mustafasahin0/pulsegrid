"""V14.3: status-subscriber webhook delivery via the worker sweep.

Covers ``deliver_subscriber_webhooks`` closing the "webhook rows stay
queued" gap: a queued webhook row POSTs the public incident payload
(with ``X-PulseGrid-Event`` / ``X-PulseGrid-Source`` headers and no
HMAC — subscribers have no secret) and lands ``sent``; 500 schedules a
retry via the shared backoff and a later sweep delivers; exhaustion
and non-retryable 4xx land terminal ``failed`` (the kept terminal
name — no ``dead`` for subscriber rows); inactive subscribers fail
without a POST; email rows are untouched by the sweep; the
incidents-router public-update fan-out row is delivered with
``event_type=incident.updated``; and the existing notifications read
exposes the new fields additively.

Outbound HTTP uses a real local receiver, mirroring ``test_webhooks.py``.
"""
import json
import threading
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models import StatusSubscriber, SubscriberNotification
from app.worker import deliver_subscriber_webhooks

NOW = datetime.now(UTC)
SUBSCRIBE_URL = "/api/v1/public/status/test-org/subscribe"


# --- Local webhook receiver ------------------------------------------------------


_received: list[dict] = []


class _Receiver(BaseHTTPRequestHandler):
    """Captures POSTs; replies with ``status_code`` (default 200)."""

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


async def _subscribe_webhook(auth_client, endpoint: str) -> dict:
    resp = await auth_client.post(
        SUBSCRIBE_URL, json={"channel": "webhook", "endpoint": endpoint}
    )
    assert resp.status_code in (200, 201), resp.text
    async with AsyncSessionLocal() as db:
        sub = await db.scalar(
            select(StatusSubscriber).where(StatusSubscriber.endpoint == endpoint)
        )
        assert sub is not None
        return {"id": sub.id, "endpoint": sub.endpoint, "channel": sub.channel}


async def _subscribe_email(auth_client, endpoint: str = "ops@test.io") -> dict:
    resp = await auth_client.post(
        SUBSCRIBE_URL, json={"channel": "email", "endpoint": endpoint}
    )
    assert resp.status_code in (200, 201), resp.text
    async with AsyncSessionLocal() as db:
        sub = await db.scalar(
            select(StatusSubscriber).where(StatusSubscriber.endpoint == endpoint)
        )
        assert sub is not None
        return {"id": sub.id, "endpoint": sub.endpoint, "channel": sub.channel}


async def _create_incident(auth_client, title="DB down"):
    monitor = await auth_client.post(
        "/api/v1/monitors", json={"name": "Website", "url": "https://example.com"}
    )
    assert monitor.status_code == 201, monitor.text
    resp = await auth_client.post(
        "/api/v1/incidents",
        json={
            "monitor_id": monitor.json()["id"],
            "title": title,
            "severity": "major",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _rows(subscriber_id: int | None = None) -> list[SubscriberNotification]:
    async with AsyncSessionLocal() as db:
        stmt = select(SubscriberNotification).order_by(SubscriberNotification.id)
        if subscriber_id is not None:
            stmt = stmt.where(
                SubscriberNotification.subscriber_id == subscriber_id
            )
        return list((await db.scalars(stmt)).all())


async def _seed_row(subscriber_id: int, incident_id: int, event_type="incident.opened"):
    async with AsyncSessionLocal() as db:
        row = SubscriberNotification(
            subscriber_id=subscriber_id,
            incident_id=incident_id,
            event_type=event_type,
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)
        return row.id


async def _clear_rows() -> None:
    async with AsyncSessionLocal() as db:
        rows = (await db.scalars(select(SubscriberNotification))).all()
        for row in rows:
            await db.delete(row)
        await db.commit()


# --- Queued row -> POST -> sent ----------------------------------------------------


async def test_queued_webhook_row_posts_and_sends(auth_client, receiver):
    sub = await _subscribe_webhook(auth_client, receiver)
    incident = await _create_incident(auth_client)

    rows = await _rows(sub["id"])
    assert len(rows) == 1
    assert rows[0].status == "queued"
    assert rows[0].attempts == 0
    assert rows[0].event_type == "incident.opened"

    async with AsyncSessionLocal() as db:
        assert await deliver_subscriber_webhooks(db, now=NOW) == 1

    rows = await _rows(sub["id"])
    assert rows[0].status == "sent"
    assert rows[0].attempts == 1
    assert rows[0].delivered_at is not None
    assert rows[0].last_error is None
    assert rows[0].next_attempt_at is None

    assert len(_received) == 1
    got = _received[0]
    assert got["headers"]["x-pulsegrid-event"] == "incident.opened"
    assert got["headers"]["x-pulsegrid-source"] == "status-subscription"
    # Subscribers have no secret: deliveries are NOT HMAC-signed.
    assert "x-pulsegrid-signature" not in got["headers"]
    payload = json.loads(got["body"])
    assert payload["event_type"] == "incident.opened"
    assert payload["status_page"] == "test-org"
    assert payload["incident"]["id"] == incident["id"]
    assert payload["incident"]["title"] == "DB down"
    assert payload["incident"]["severity"] == "major"
    assert payload["incident"]["status"] == "investigating"
    assert payload["incident"]["monitor_name"] == "Website"
    assert payload["incident"]["started_at"]


async def test_500_schedules_then_sweep_after_due_sends(auth_client, receiver):
    _Receiver.status_code = 500
    sub = await _subscribe_webhook(auth_client, receiver)
    await _create_incident(auth_client)

    async with AsyncSessionLocal() as db:
        assert await deliver_subscriber_webhooks(db, now=NOW) == 1
    row = (await _rows(sub["id"]))[0]
    assert row.status == "retry_scheduled"
    assert row.attempts == 1
    assert row.last_error == "HTTP 500"
    assert row.next_attempt_at is not None
    assert row.delivered_at is None

    # Not yet due: an immediate sweep is a no-op for this row.
    _Receiver.status_code = 200
    async with AsyncSessionLocal() as db:
        assert await deliver_subscriber_webhooks(db, now=NOW) == 0
    assert len(_received) == 1

    # After the backoff window the sweep re-POSTs and lands sent.
    async with AsyncSessionLocal() as db:
        assert (
            await deliver_subscriber_webhooks(db, now=NOW + timedelta(days=1)) == 1
        )
    row = (await _rows(sub["id"]))[0]
    assert row.status == "sent"
    assert row.attempts == 2
    assert row.delivered_at is not None
    assert row.last_error is None
    assert row.next_attempt_at is None
    assert len(_received) == 2
    assert _received[1]["body"] == _received[0]["body"]


async def test_exhaustion_lands_failed(auth_client, receiver):
    _Receiver.status_code = 500
    sub = await _subscribe_webhook(auth_client, receiver)
    await _create_incident(auth_client)

    # Attempts 1..3 schedule retries; attempt 4 exhausts -> failed
    # (the kept terminal name; there is no `dead` for subscriber rows).
    for day in range(4):
        async with AsyncSessionLocal() as db:
            assert (
                await deliver_subscriber_webhooks(
                    db, now=NOW + timedelta(days=day)
                )
                == 1
            )
    row = (await _rows(sub["id"]))[0]
    assert row.status == "failed"
    assert row.attempts == 4
    assert row.next_attempt_at is None
    assert row.delivered_at is None
    assert len(_received) == 4

    async with AsyncSessionLocal() as db:
        assert (
            await deliver_subscriber_webhooks(db, now=NOW + timedelta(days=30)) == 0
        )
    assert len(_received) == 4


async def test_400_is_terminal_failed(auth_client, receiver):
    _Receiver.status_code = 400
    sub = await _subscribe_webhook(auth_client, receiver)
    await _create_incident(auth_client)
    async with AsyncSessionLocal() as db:
        assert await deliver_subscriber_webhooks(db, now=NOW) == 1
    row = (await _rows(sub["id"]))[0]
    assert row.status == "failed"
    assert row.attempts == 1
    assert row.last_error == "HTTP 400"
    assert row.next_attempt_at is None
    async with AsyncSessionLocal() as db:
        assert (
            await deliver_subscriber_webhooks(db, now=NOW + timedelta(days=1)) == 0
        )
    assert len(_received) == 1


async def test_transport_error_is_retryable(auth_client):
    sub = await _subscribe_webhook(auth_client, "http://127.0.0.1:1/hook")
    await _create_incident(auth_client)
    async with AsyncSessionLocal() as db:
        assert await deliver_subscriber_webhooks(db, now=NOW) == 1
    row = (await _rows(sub["id"]))[0]
    assert row.status == "retry_scheduled"
    assert row.attempts == 1
    assert row.last_error
    assert row.next_attempt_at is not None


async def test_inactive_subscriber_fails_without_post(auth_client, receiver):
    sub = await _subscribe_webhook(auth_client, receiver)
    await _create_incident(auth_client)
    async with AsyncSessionLocal() as db:
        row = await db.get(StatusSubscriber, sub["id"])
        row.is_active = False
        await db.commit()
    async with AsyncSessionLocal() as db:
        assert await deliver_subscriber_webhooks(db, now=NOW) == 1
    assert _received == []
    row = (await _rows(sub["id"]))[0]
    assert row.status == "failed"
    assert row.attempts == 0
    assert row.last_error == "subscriber inactive"
    assert row.next_attempt_at is None


async def test_email_rows_untouched_by_sweep(auth_client, receiver):
    webhook_sub = await _subscribe_webhook(auth_client, receiver)
    email_sub = await _subscribe_email(auth_client)
    incident = await _create_incident(auth_client)
    # Replace fan-out rows with clean seeded rows for a precise assertion.
    await _clear_rows()
    await _seed_row(webhook_sub["id"], incident["id"])
    await _seed_row(email_sub["id"], incident["id"])

    async with AsyncSessionLocal() as db:
        assert await deliver_subscriber_webhooks(db, now=NOW) == 1
    assert len(_received) == 1
    webhook_row = (await _rows(webhook_sub["id"]))[0]
    email_row = (await _rows(email_sub["id"]))[0]
    assert webhook_row.status == "sent"
    assert email_row.status == "queued"
    assert email_row.attempts == 0
    assert email_row.delivered_at is None


async def test_public_update_fanout_row_delivered_by_sweep(auth_client, receiver):
    sub = await _subscribe_webhook(auth_client, receiver)
    incident = await _create_incident(auth_client)
    resp = await auth_client.post(
        f"/api/v1/incidents/{incident['id']}/updates",
        json={"message": "Mitigating now", "is_public": True},
    )
    assert resp.status_code == 201, resp.text

    rows = await _rows(sub["id"])
    assert [r.event_type for r in rows] == ["incident.opened", "incident.updated"]
    assert all(r.status == "queued" for r in rows)

    async with AsyncSessionLocal() as db:
        assert await deliver_subscriber_webhooks(db, now=NOW) == 2
    rows = await _rows(sub["id"])
    assert all(r.status == "sent" for r in rows)
    assert len(_received) == 2
    update_payload = json.loads(_received[1]["body"])
    assert update_payload["event_type"] == "incident.updated"
    assert _received[1]["headers"]["x-pulsegrid-event"] == "incident.updated"
    messages = [u["message"] for u in update_payload["incident"]["updates"]]
    # The open itself posts a public update too; ours is the latest.
    assert "Mitigating now" in messages
    assert messages[-1] == "Mitigating now"


async def test_notifications_read_exposes_new_fields(auth_client, receiver):
    _Receiver.status_code = 500
    sub = await _subscribe_webhook(auth_client, receiver)
    await _create_incident(auth_client)
    async with AsyncSessionLocal() as db:
        await deliver_subscriber_webhooks(db, now=NOW)

    resp = await auth_client.get("/api/v1/status-subscribers/notifications")
    assert resp.status_code == 200, resp.text
    rows = [r for r in resp.json() if r["subscriber_id"] == sub["id"]]
    assert len(rows) == 1
    row = rows[0]
    assert row["status"] == "retry_scheduled"
    assert row["event_type"] == "incident.opened"
    assert row["attempts"] == 1
    assert row["next_attempt_at"] is not None
    assert row["last_error"] == "HTTP 500"
    assert row["delivered_at"] is None
    assert row["channel"] == "webhook"
