"""V14.1: webhook retries, dead-letter queue & manual replay.

Covers the shared retry helpers, transient-failure scheduling and the
worker sweep chain (500 -> retry_scheduled -> sweep -> 200 delivered,
shared ``group_id``), non-retryable 400s, transport-error retryability,
exhaustion to the distinct ``dead`` status (including ``max_attempts=1``
legacy single-shot), sweep behaviour for future / inactive endpoints,
the manual replay endpoint (success, 409 on non-terminal, 404 foreign,
member 403), the ``?status=`` delivery filter, the no-schedule test
fire, ``success``/``status`` back-compat sync, and ``max_attempts``
create/patch validation.

Outbound HTTP uses a real local receiver, mirroring ``test_webhooks.py``.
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
from app.core.delivery import compute_backoff_seconds, is_retryable
from app.main import app
from app.models import WebhookDelivery, WebhookEndpoint
from app.worker import deliver_webhook, fire_webhook, retry_due_webhook_deliveries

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


async def _make_teammate(auth_client, email: str, role: str = "member") -> AsyncClient:
    resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": role}
    )
    assert resp.status_code == 201, resp.text
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    accept = await ac.post(
        "/api/v1/auth/accept-invite",
        json={"token": resp.json()["token"], "password": "teammatepass1", "name": "T"},
    )
    assert accept.status_code == 200, accept.text
    ac.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    return ac


async def _deliveries(auth_client, hook_id: int, **params) -> list[dict]:
    resp = await auth_client.get(f"/api/v1/webhooks/{hook_id}/deliveries", params=params)
    assert resp.status_code == 200, resp.text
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


async def _make_due(hook_id: int) -> None:
    """Move every scheduled row for the hook to due-in-the-past (naive UTC)."""
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(WebhookDelivery).where(
                    WebhookDelivery.endpoint_id == hook_id,
                    WebhookDelivery.next_attempt_at.is_not(None),
                )
            )
        ).all()
        for row in rows:
            row.next_attempt_at = (NOW - timedelta(seconds=1)).replace(tzinfo=None)
        await db.commit()


async def _set_active(hook_id: int, active: bool) -> None:
    async with AsyncSessionLocal() as db:
        hook = await db.get(WebhookEndpoint, hook_id)
        hook.is_active = active
        await db.commit()


# --- Shared helpers (unit) --------------------------------------------------------


def test_compute_backoff_seconds():
    assert compute_backoff_seconds(1) == 30
    assert compute_backoff_seconds(2) == 60
    assert compute_backoff_seconds(3) == 120
    assert compute_backoff_seconds(4) == 240
    assert compute_backoff_seconds(20) == 3600  # capped
    assert compute_backoff_seconds(2, base=10, cap=25) == 20
    assert compute_backoff_seconds(3, base=10, cap=25) == 25
    assert compute_backoff_seconds(0) == 30  # clamped to first attempt


def test_is_retryable():
    assert is_retryable(None) is True  # transport error
    assert is_retryable(429) is True
    assert is_retryable(500) is True
    assert is_retryable(503) is True
    assert is_retryable(400) is False
    assert is_retryable(404) is False
    assert is_retryable(422) is False
    assert is_retryable(200) is False  # success is not a retry
    assert is_retryable(204) is False
    assert is_retryable(302) is False


# --- Transient failure -> scheduled -> sweep -> delivered -------------------------


async def test_transient_500_scheduled_then_sweep_delivers(auth_client, receiver):
    _Receiver.status_code = 500
    hook = await _create_hook(auth_client, receiver)
    async with AsyncSessionLocal() as db:
        org_id = (await db.get(WebhookEndpoint, hook["id"])).org_id
        await fire_webhook(db, org_id, "incident.opened", {"event": "incident.opened", "n": 1})

    rows = await _rows_for(hook["id"])
    assert len(rows) == 1
    first = rows[0]
    assert first.attempt == 1
    assert first.status == "retry_scheduled"
    assert first.success is False  # back-compat: success == (status == delivered)
    assert first.response_status == 500
    assert first.group_id
    assert first.next_attempt_at is not None
    assert first.duration_ms is not None and first.duration_ms >= 0
    # First backoff is base 30s from ~now; only assert it is in the future-ish
    # window relative to the seed time of this test.
    assert first.next_attempt_at.replace(tzinfo=UTC) >= NOW

    # Sweep before the scheduled time: nothing fires.
    _Receiver.status_code = 200
    async with AsyncSessionLocal() as db:
        assert await retry_due_webhook_deliveries(db, now=NOW) == 0
    assert len(_received) == 1

    # Make it due and sweep: new attempt row, same group, verbatim payload.
    await _make_due(hook["id"])
    async with AsyncSessionLocal() as db:
        assert await retry_due_webhook_deliveries(db, now=NOW) == 1

    rows = await _rows_for(hook["id"])
    assert len(rows) == 2
    second = rows[1]
    assert second.attempt == 2
    assert second.group_id == first.group_id
    assert second.status == "delivered"
    assert second.success is True
    assert second.response_status == 200
    assert second.next_attempt_at is None
    assert second.payload_json == first.payload_json
    assert second.duration_ms is not None and second.duration_ms >= 0
    # The retry POSTed identical bytes with a valid recomputed signature.
    assert len(_received) == 2
    assert _received[1]["body"] == _received[0]["body"]
    expected = hmac.new(SECRET.encode(), _received[1]["body"], hashlib.sha256).hexdigest()
    assert _received[1]["headers"]["x-pulsegrid-signature"] == f"sha256={expected}"

    # Sweeping again is a no-op: the scheduled row is superseded.
    async with AsyncSessionLocal() as db:
        assert await retry_due_webhook_deliveries(db, now=NOW) == 0
    assert len(await _rows_for(hook["id"])) == 2
    assert len(_received) == 2


async def test_sweep_ignores_future_next_attempt(auth_client, receiver):
    _Receiver.status_code = 500
    hook = await _create_hook(auth_client, receiver)
    async with AsyncSessionLocal() as db:
        org_id = (await db.get(WebhookEndpoint, hook["id"])).org_id
        await fire_webhook(db, org_id, "incident.opened", {"event": "x"})

    async with AsyncSessionLocal() as db:
        # Handler passes now=NOW; scheduled in the future relative to it.
        assert await retry_due_webhook_deliveries(db, now=NOW - timedelta(days=1)) == 0
    assert len(await _rows_for(hook["id"])) == 1


async def test_sweep_inactive_endpoint_goes_dead_without_post(auth_client, receiver):
    _Receiver.status_code = 500
    hook = await _create_hook(auth_client, receiver)
    async with AsyncSessionLocal() as db:
        org_id = (await db.get(WebhookEndpoint, hook["id"])).org_id
        await fire_webhook(db, org_id, "incident.opened", {"event": "x"})
    received_before = len(_received)

    await _set_active(hook["id"], False)
    await _make_due(hook["id"])
    async with AsyncSessionLocal() as db:
        assert await retry_due_webhook_deliveries(db, now=NOW) == 1

    assert len(_received) == received_before  # no POST
    rows = await _rows_for(hook["id"])
    assert len(rows) == 2
    dead = rows[1]
    assert dead.attempt == 2
    assert dead.status == "dead"
    assert dead.success is False
    assert dead.error_message == "endpoint inactive"
    assert dead.group_id == rows[0].group_id

    # And it does not fire again on the next sweep.
    async with AsyncSessionLocal() as db:
        assert await retry_due_webhook_deliveries(db, now=NOW) == 0


# --- Terminal outcomes ------------------------------------------------------------


async def test_400_is_terminal_no_retry(auth_client, receiver):
    _Receiver.status_code = 400
    hook = await _create_hook(auth_client, receiver)
    async with AsyncSessionLocal() as db:
        org_id = (await db.get(WebhookEndpoint, hook["id"])).org_id
        await fire_webhook(db, org_id, "incident.opened", {"event": "x"})
    rows = await _rows_for(hook["id"])
    assert len(rows) == 1
    assert rows[0].status == "failed"
    assert rows[0].success is False
    assert rows[0].next_attempt_at is None
    async with AsyncSessionLocal() as db:
        assert await retry_due_webhook_deliveries(db, now=NOW + timedelta(days=1)) == 0
    assert len(await _rows_for(hook["id"])) == 1


async def test_transport_error_is_retryable(auth_client):
    # Port 1 refuses connections immediately -> httpx ConnectError (None).
    hook = await _create_hook(auth_client, "http://127.0.0.1:1/hook")
    async with AsyncSessionLocal() as db:
        org_id = (await db.get(WebhookEndpoint, hook["id"])).org_id
        await fire_webhook(db, org_id, "incident.opened", {"event": "x"})
    rows = await _rows_for(hook["id"])
    assert len(rows) == 1
    assert rows[0].status == "retry_scheduled"
    assert rows[0].response_status is None
    assert rows[0].success is False
    assert rows[0].error_message
    assert rows[0].next_attempt_at is not None


async def test_exhaustion_goes_dead_at_max_attempts(auth_client, receiver):
    _Receiver.status_code = 500
    hook = await _create_hook(auth_client, receiver, max_attempts=2)
    async with AsyncSessionLocal() as db:
        org_id = (await db.get(WebhookEndpoint, hook["id"])).org_id
        await fire_webhook(db, org_id, "incident.opened", {"event": "x"})
    rows = await _rows_for(hook["id"])
    assert [r.status for r in rows] == ["retry_scheduled"]

    await _make_due(hook["id"])
    async with AsyncSessionLocal() as db:
        assert await retry_due_webhook_deliveries(db, now=NOW) == 1
    rows = await _rows_for(hook["id"])
    assert [r.attempt for r in rows] == [1, 2]
    assert rows[1].status == "dead"  # distinct dead status for exhaustion
    assert rows[1].success is False
    assert rows[1].next_attempt_at is None
    assert rows[1].group_id == rows[0].group_id


async def test_max_attempts_1_is_legacy_single_shot_dead(auth_client, receiver):
    _Receiver.status_code = 500
    hook = await _create_hook(auth_client, receiver, max_attempts=1)
    async with AsyncSessionLocal() as db:
        org_id = (await db.get(WebhookEndpoint, hook["id"])).org_id
        await fire_webhook(db, org_id, "incident.opened", {"event": "x"})
    rows = await _rows_for(hook["id"])
    assert len(rows) == 1
    assert rows[0].attempt == 1
    # Retryable but already at max_attempts -> dead-letter, no schedule.
    assert rows[0].status == "dead"
    assert rows[0].next_attempt_at is None


async def test_deliver_webhook_direct_attempt_and_schedule_kwargs(auth_client, receiver):
    _Receiver.status_code = 503
    hook = await _create_hook(auth_client, receiver, max_attempts=3)
    async with AsyncSessionLocal() as db:
        row = await db.get(WebhookEndpoint, hook["id"])
        delivery = await deliver_webhook(
            db, row, "incident.opened", {"a": 1}, attempt=2, group_id="g-fixed"
        )
    assert delivery.attempt == 2
    assert delivery.group_id == "g-fixed"
    assert delivery.status == "retry_scheduled"
    assert delivery.payload_json == '{"a":1}'


# --- Test fire: no scheduling -----------------------------------------------------


async def test_test_fire_does_not_schedule_retry(auth_client, receiver):
    _Receiver.status_code = 500
    hook = await _create_hook(auth_client, receiver, max_attempts=5)
    resp = await auth_client.post(f"/api/v1/webhooks/{hook['id']}/test")
    assert resp.status_code == 200, resp.text
    assert resp.json()["delivered"] is False  # synchronous result stays truthful
    rows = await _rows_for(hook["id"])
    assert len(rows) == 1
    assert rows[0].status == "failed"  # terminal only — never retry_scheduled
    assert rows[0].next_attempt_at is None
    assert rows[0].attempt == 1
    async with AsyncSessionLocal() as db:
        assert await retry_due_webhook_deliveries(db, now=NOW + timedelta(days=1)) == 0


async def test_test_fire_success_status_and_sync(auth_client, receiver):
    hook = await _create_hook(auth_client, receiver)
    resp = await auth_client.post(f"/api/v1/webhooks/{hook['id']}/test")
    assert resp.json()["delivered"] is True
    rows = await _rows_for(hook["id"])
    assert rows[0].status == "delivered"
    assert rows[0].success is True
    assert rows[0].attempt == 1
    assert rows[0].group_id


# --- Manual replay ----------------------------------------------------------------


async def test_replay_terminal_row_succeeds(auth_client, receiver):
    _Receiver.status_code = 400
    hook = await _create_hook(auth_client, receiver)
    async with AsyncSessionLocal() as db:
        org_id = (await db.get(WebhookEndpoint, hook["id"])).org_id
        await fire_webhook(db, org_id, "incident.opened", {"event": "x", "v": 7})
    rows = await _rows_for(hook["id"])
    assert rows[0].status == "failed"

    _Receiver.status_code = 200
    resp = await auth_client.post(
        f"/api/v1/webhooks/{hook['id']}/deliveries/{rows[0].id}/replay"
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["duration_ms"] is not None
    assert body["attempt"] == 2
    assert body["status"] == "delivered"
    assert body["success"] is True
    assert body["group_id"] == rows[0].group_id
    assert body["payload_json"] == rows[0].payload_json
    # Verbatim bytes again.
    assert _received[-1]["body"].decode() == rows[0].payload_json


async def test_replay_dead_row_creates_next_attempt(auth_client, receiver):
    _Receiver.status_code = 500
    hook = await _create_hook(auth_client, receiver, max_attempts=1)
    async with AsyncSessionLocal() as db:
        org_id = (await db.get(WebhookEndpoint, hook["id"])).org_id
        await fire_webhook(db, org_id, "incident.opened", {"event": "x"})
    rows = await _rows_for(hook["id"])
    assert rows[0].status == "dead"

    _Receiver.status_code = 200
    resp = await auth_client.post(
        f"/api/v1/webhooks/{hook['id']}/deliveries/{rows[0].id}/retry"
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["attempt"] == 2
    assert resp.json()["status"] == "delivered"
    assert resp.json()["group_id"] == rows[0].group_id


async def test_replay_scheduled_row_is_409(auth_client, receiver):
    _Receiver.status_code = 500
    hook = await _create_hook(auth_client, receiver)
    async with AsyncSessionLocal() as db:
        org_id = (await db.get(WebhookEndpoint, hook["id"])).org_id
        await fire_webhook(db, org_id, "incident.opened", {"event": "x"})
    rows = await _rows_for(hook["id"])
    assert rows[0].status == "retry_scheduled"
    resp = await auth_client.post(
        f"/api/v1/webhooks/{hook['id']}/deliveries/{rows[0].id}/retry"
    )
    assert resp.status_code == 409
    assert len(await _rows_for(hook["id"])) == 1  # nothing created


async def test_replay_delivered_row_is_409(auth_client, receiver):
    hook = await _create_hook(auth_client, receiver)
    resp = await auth_client.post(f"/api/v1/webhooks/{hook['id']}/test")
    assert resp.json()["delivered"] is True
    rows = await _rows_for(hook["id"])
    assert rows[0].status == "delivered"
    replay = await auth_client.post(
        f"/api/v1/webhooks/{hook['id']}/deliveries/{rows[0].id}/retry"
    )
    assert replay.status_code == 409


async def test_replay_foreign_and_missing_are_404(auth_client, receiver):
    _Receiver.status_code = 400
    hook = await _create_hook(auth_client, receiver)
    async with AsyncSessionLocal() as db:
        org_id = (await db.get(WebhookEndpoint, hook["id"])).org_id
        await fire_webhook(db, org_id, "incident.opened", {"event": "x"})
    rows = await _rows_for(hook["id"])
    other = await _register_extra_client("v14-other@test.io", "V14 Other Org")
    try:
        # Foreign org: webhook itself is invisible -> 404.
        resp = await other.post(
            f"/api/v1/webhooks/{hook['id']}/deliveries/{rows[0].id}/retry"
        )
        assert resp.status_code == 404
        # Owner, but delivery belongs to another endpoint / does not exist.
        other_hook = await _create_hook(auth_client, receiver)
        resp = await auth_client.post(
            f"/api/v1/webhooks/{other_hook['id']}/deliveries/{rows[0].id}/retry"
        )
        assert resp.status_code == 404
        resp = await auth_client.post(
            f"/api/v1/webhooks/{hook['id']}/deliveries/999999/retry"
        )
        assert resp.status_code == 404
    finally:
        await other.aclose()


async def test_replay_member_is_403(auth_client, receiver):
    _Receiver.status_code = 400
    hook = await _create_hook(auth_client, receiver)
    async with AsyncSessionLocal() as db:
        org_id = (await db.get(WebhookEndpoint, hook["id"])).org_id
        await fire_webhook(db, org_id, "incident.opened", {"event": "x"})
    rows = await _rows_for(hook["id"])
    member = await _make_teammate(auth_client, "v14-member@test.io")
    try:
        # Members may read the log...
        assert (
            await member.get(f"/api/v1/webhooks/{hook['id']}/deliveries")
        ).status_code == 200
        # ...but replay is a writer action.
        resp = await member.post(
            f"/api/v1/webhooks/{hook['id']}/deliveries/{rows[0].id}/retry"
        )
        assert resp.status_code == 403
    finally:
        await member.aclose()


# --- ?status= filter & read schema ---------------------------------------------------


async def test_status_filter_and_read_fields(auth_client, receiver):
    # One scheduled (500), one failed... use distinct hooks for clarity.
    _Receiver.status_code = 500
    scheduled_hook = await _create_hook(auth_client, receiver)
    async with AsyncSessionLocal() as db:
        org_id = (await db.get(WebhookEndpoint, scheduled_hook["id"])).org_id
        await fire_webhook(db, org_id, "incident.opened", {"event": "x"})

    rows = await _deliveries(auth_client, scheduled_hook["id"], status="retry_scheduled")
    assert len(rows) == 1
    assert rows[0]["attempt"] == 1
    assert rows[0]["status"] == "retry_scheduled"
    assert rows[0]["next_attempt_at"] is not None
    assert rows[0]["group_id"]
    assert rows[0]["success"] is False

    assert await _deliveries(auth_client, scheduled_hook["id"], status="delivered") == []
    assert await _deliveries(auth_client, scheduled_hook["id"], status="dead") == []
    # No filter returns everything; bogus status filters to empty (neighbour
    # pattern, cf. maintenance notices).
    assert len(await _deliveries(auth_client, scheduled_hook["id"])) == 1
    assert await _deliveries(auth_client, scheduled_hook["id"], status="bogus") == []

    _Receiver.status_code = 200
    ok_hook = await _create_hook(auth_client, receiver)
    await auth_client.post(f"/api/v1/webhooks/{ok_hook['id']}/test")
    delivered = await _deliveries(auth_client, ok_hook["id"], status="delivered")
    assert len(delivered) == 1
    assert delivered[0]["success"] is True
    assert delivered[0]["next_attempt_at"] is None


# --- max_attempts create/patch --------------------------------------------------------


async def test_max_attempts_default_create_patch_and_bounds(auth_client):
    hook = await _create_hook(auth_client, "https://hooks.example.com/x")
    assert hook["max_attempts"] == 5  # default

    hook = await _create_hook(
        auth_client, "https://hooks.example.com/y", max_attempts=3
    )
    assert hook["max_attempts"] == 3

    patched = await auth_client.patch(
        f"/api/v1/webhooks/{hook['id']}", json={"max_attempts": 10}
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["max_attempts"] == 10

    patched = await auth_client.patch(
        f"/api/v1/webhooks/{hook['id']}", json={"max_attempts": 1}
    )
    assert patched.json()["max_attempts"] == 1

    # Explicit null leaves the value unchanged (NOT NULL column).
    patched = await auth_client.patch(
        f"/api/v1/webhooks/{hook['id']}", json={"max_attempts": None}
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["max_attempts"] == 1

    for bad in (0, 11, -1):
        resp = await auth_client.post(
            "/api/v1/webhooks",
            json={"url": "https://hooks.example.com/z", "max_attempts": bad},
        )
        assert resp.status_code == 422, bad
        resp = await auth_client.patch(
            f"/api/v1/webhooks/{hook['id']}", json={"max_attempts": bad}
        )
        assert resp.status_code == 422, bad


async def test_success_syncs_with_status_across_outcomes(auth_client, receiver):
    # delivered -> success True; failed/dead/retry_scheduled -> False.
    _Receiver.status_code = 200
    ok = await _create_hook(auth_client, receiver)
    await auth_client.post(f"/api/v1/webhooks/{ok['id']}/test")

    _Receiver.status_code = 400
    bad = await _create_hook(auth_client, receiver)
    async with AsyncSessionLocal() as db:
        org_id = (await db.get(WebhookEndpoint, bad["id"])).org_id
        await fire_webhook(db, org_id, "incident.opened", {"event": "x"})

    rows = (
        await auth_client.get(f"/api/v1/webhooks/{ok['id']}/deliveries")
    ).json() + (await auth_client.get(f"/api/v1/webhooks/{bad['id']}/deliveries")).json()
    assert {r["status"] for r in rows} == {"delivered", "failed"}
    for row in rows:
        parsed = json.loads(row["payload_json"])
        assert isinstance(parsed, dict)
        assert row["success"] is (row["status"] == "delivered")
