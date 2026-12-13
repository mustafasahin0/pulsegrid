"""Regression tests for issue #184: the ``/api/ws`` org stream never
revalidated the access token after connect.

Before the fix the handler resolved the JWT exactly once (``_resolve_org_id``
before ``accept``) and then forwarded Redis org events for the life of the
socket: ``_pump_events`` blocked in ``get_message(timeout=None)`` with no
expiry deadline, no maximum lifetime and no membership re-check. A stream
opened moments before the token's 30-minute ``exp`` therefore kept receiving
org events (``check.completed`` monitor name/url/method and error text,
``incident.*`` titles) long after the same token was rejected by every HTTP
endpoint — a leaked or browser-saved credential had an unbounded live-feed
window through an already-open socket.

The fix bounds the stream by its credential:

- ``_enforce_token_expiry`` sleeps until the token's own ``exp`` (decoded at
  connect) and ends the task group. It is pure arithmetic — no database, no
  Redis — so the deadline holds even while both are unreachable;
- ``_revalidate_membership`` re-resolves the credential every
  ``_REVALIDATE_INTERVAL_SECONDS`` and ends the stream when it no longer
  resolves to the org the socket is bound to;
- both surface as the handler's existing 1008 policy-violation close, so a
  client cannot mistake an aged-out stream for a healthy one.

Covered here:
  1. a token that expires mid-stream closes the socket with 1008 instead of
     delivering an org event published after expiry — the discriminating
     case: at the unfixed head the same ``receive()`` returns the event
     frame and the socket stays open;
  2. an already-expired token is still refused at the handshake (the half of
     the issue ``decode_token`` already covered, pinned so it cannot regress
     while the mid-stream half is being fixed);
  3. a revoked membership ends a stream that still holds a valid token;
  4. the revalidation tick does NOT cut a healthy stream — many ticks
     elapse while frames keep arriving (over-closing guard).
"""
import asyncio
import json

from starlette.testclient import TestClient

from app.api import ws as ws_mod
from app.core import events as events_mod
from app.core.config import settings
from app.core.security import create_access_token
from app.main import app

CHANNEL = "org:1:events"

#: A realistic ``check.completed`` frame — the payload class the issue names
#: as carrying monitor name/url/method and error text to a stale socket.
CHECK_COMPLETED = {
    "event": "check.completed",
    "monitor": {
        "id": 1,
        "name": "Website",
        "url": "https://example.com",
        "method": "GET",
    },
    "status": "up",
    "latency_ms": 42,
    "status_code": 200,
    "error": None,
    "timestamp": "2026-12-13T00:00:00+00:00",
}


class ScriptedPubSub:
    """PubSub stand-in delivering ``(delay, payload)`` frames on a timeline.

    Tests run without Redis (conftest points ``REDIS_URL`` at a dead port),
    so ``events_mod.create_pubsub`` is monkeypatched to this. ``get_message``
    blocks like a real pubsub between frames and for as long as the stream is
    expected to stay open, which is what lets a test distinguish "the socket
    ended on its own" from "the socket ended early".

    A frame whose delivery is cancelled mid-delay is never handed to the pump
    — that is exactly the property test 1 asserts about post-expiry events.
    """

    def __init__(self, script: list[tuple[float, dict]]):
        self._script = list(script)
        self.subscribed: list[str] = []
        #: Payloads actually handed to the pump, in order.
        self.delivered: list[dict] = []

    async def subscribe(self, *channels: str) -> None:
        self.subscribed.extend(channels)

    async def get_message(self, ignore_subscribe_messages: bool = False, timeout=None):
        if self._script:
            delay, payload = self._script.pop(0)
            if delay:
                await asyncio.sleep(delay)
            self.delivered.append(payload)
            return {"type": "message", "channel": CHANNEL, "data": json.dumps(payload)}
        await asyncio.sleep(3600)  # block like a real pubsub until cancelled
        return None

    async def unsubscribe(self, *channels: str) -> None:
        pass

    async def aclose(self) -> None:
        pass


async def _owner_user_id(client) -> int:
    resp = await client.get("/api/v1/auth/me")
    assert resp.status_code == 200, resp.text
    return int(resp.json()["user"]["id"])


def _session_token(client) -> str:
    """The bare access JWT the ``auth_client`` fixture authenticated with."""
    return client.headers["Authorization"].removeprefix("Bearer ")


async def _delete_all_memberships() -> None:
    """Revoke every membership row directly — there is no member-removal
    endpoint, and a revoked membership is the state test 3 needs."""
    from sqlalchemy import delete

    from app.core.database import AsyncSessionLocal
    from app.models import Membership

    async with AsyncSessionLocal() as db:
        await db.execute(delete(Membership))
        await db.commit()


async def test_ws_stream_ends_when_access_token_expires_midstream(
    auth_client, monkeypatch
):
    """Issue #184: the stream must end at the token's ``exp``, not at the
    client's convenience.

    The token is minted valid (so the handshake succeeds and ``connected`` is
    delivered) and expires ~3s later. An org event is scheduled for 4s —
    after expiry. Fixed: the pump is torn down at expiry and the client
    observes the 1008 close. Unfixed: the pump is still blocked in
    ``get_message``, delivers the 4s event and the socket stays open, so this
    receive() hands back the event frame instead of a close.
    """
    user_id = await _owner_user_id(auth_client)
    # 0.05 minutes = 3 seconds: the shortest lifetime this minter can express
    # while still minting a token that is valid at connect time (``exp`` has
    # whole-second granularity, so it stays usable for 2-3s).
    monkeypatch.setattr(settings, "access_token_expire_minutes", 0.05)
    token = create_access_token(user_id)

    fake = ScriptedPubSub([(4.0, CHECK_COMPLETED)])
    monkeypatch.setattr(events_mod, "create_pubsub", lambda: fake)

    with TestClient(app).websocket_connect("/api/ws", subprotocols=[token]) as ws:
        assert ws.receive_json() == {"event": "connected", "org_id": 1}
        msg = ws.receive()
        assert msg["type"] == "websocket.close", (
            "stream outlived its access token: the client should see the "
            f"1008 close at expiry, got {msg!r}"
        )
        assert msg["code"] == 1008

    # The post-expiry event was never pumped: the stream ended first.
    assert fake.delivered == []


async def test_ws_already_expired_token_rejected_at_handshake(auth_client, monkeypatch):
    """The pre-existing half of #184, pinned: a token whose ``exp`` has
    already passed is refused with 1008 at connect and never reaches the
    pump. ``decode_token`` raises on expiry, so the gap the fix closes is
    expiry *after* connect (test 1); this test keeps the handshake half from
    regressing while that half is being worked on."""
    user_id = await _owner_user_id(auth_client)
    # A negative lifetime mints a token whose ``exp`` is already in the past.
    monkeypatch.setattr(settings, "access_token_expire_minutes", -1)
    token = create_access_token(user_id)

    fake = ScriptedPubSub([])
    monkeypatch.setattr(events_mod, "create_pubsub", lambda: fake)

    with TestClient(app).websocket_connect("/api/ws", subprotocols=[token]) as ws:
        msg = ws.receive()
        assert msg["type"] == "websocket.close"
        assert msg["code"] == 1008

    assert fake.subscribed == []  # refused before any stream was opened


async def test_ws_stream_ends_when_membership_revoked(auth_client, monkeypatch):
    """Issue #184: a token that is still cryptographically valid must not
    outlive the membership it was resolved through. Removing the caller's
    membership ends the stream on the next revalidation tick."""
    # 50ms so the tick lands well inside the test instead of at 60s.
    monkeypatch.setattr(ws_mod, "_REVALIDATE_INTERVAL_SECONDS", 0.05)
    token = _session_token(auth_client)

    fake = ScriptedPubSub([])
    monkeypatch.setattr(events_mod, "create_pubsub", lambda: fake)

    with TestClient(app).websocket_connect("/api/ws", subprotocols=[token]) as ws:
        assert ws.receive_json() == {"event": "connected", "org_id": 1}
        await _delete_all_memberships()
        msg = ws.receive()
        assert msg["type"] == "websocket.close", (
            f"a revoked membership kept streaming: got {msg!r}"
        )
        assert msg["code"] == 1008


async def test_ws_stream_survives_revalidation_with_valid_credential(
    auth_client, monkeypatch
):
    """Over-closing guard: the periodic revalidation must not cut a healthy
    stream. Many ticks elapse between the two frames below (50ms interval,
    300ms gap) while the credential and its membership stay intact, so both
    frames must still arrive."""
    monkeypatch.setattr(ws_mod, "_REVALIDATE_INTERVAL_SECONDS", 0.05)
    token = _session_token(auth_client)

    fake = ScriptedPubSub([(0.0, CHECK_COMPLETED), (0.3, CHECK_COMPLETED)])
    monkeypatch.setattr(events_mod, "create_pubsub", lambda: fake)

    with TestClient(app).websocket_connect("/api/ws", subprotocols=[token]) as ws:
        assert ws.receive_json() == {"event": "connected", "org_id": 1}
        assert ws.receive_json() == CHECK_COMPLETED
        # ~6 revalidation ticks run during this gap; a stream cut early would
        # hand back a close here instead of the frame.
        assert ws.receive_json() == CHECK_COMPLETED

    assert fake.subscribed == [CHANNEL]
