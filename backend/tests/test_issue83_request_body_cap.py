"""Issue #83: public ingest and heartbeat-ping endpoints must not buffer
unbounded request bodies in memory.

Both public token-authenticated endpoints read the *entire* request body
(``await request.body()``) into memory before truncating it for storage, so
a holder of an ingest/ping token — or anyone who guesses or leaks one — can
make the backend buffer an arbitrarily large (or endless) body per request.
The directly published backend port bypasses nginx's 1m
``client_max_body_size`` mitigation, so nothing else bounds the read.

Both endpoints now stream-read the body under a hard byte cap (inclusive)
and answer 413 the moment the cap is passed; bytes past the cap are never
buffered. The streaming tests drive the real endpoints with a lazily-pulled
body generator: ``httpx.ASGITransport`` feeds the ASGI receive channel one
chunk per ``receive()`` call, so ``pulled`` records exactly how much of the
body the handler actually drew — a bounded handler stops near the cap
instead of draining the generator.
"""

from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.api.v1.heartbeats import PING_BODY_SNIPPET_LIMIT, PING_MAX_BODY_BYTES
from app.api.v1.inbound import INGEST_BODY_LIMIT, INGEST_MAX_BODY_BYTES
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import Heartbeat, InboundEvent

BASE = "/api/v1/inbound-integrations"

# 16 KiB — finer than either cap, so the pull counts below are exact.
_CHUNK = 1 << 14


async def _create_integration(auth_client, name: str = "Sentry", **overrides):
    resp = await auth_client.post(BASE, json={"name": name, **overrides})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_heartbeat(auth_client, name: str = "Nightly backup"):
    resp = await auth_client.post("/api/v1/heartbeats", json={"name": name})
    assert resp.status_code == 201, resp.text
    return resp.json()


def _anonymous() -> AsyncClient:
    """A client without auth headers — the public endpoints' real caller."""
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")


async def _endless_body(pulled: list[int], max_chunks: int = 256):
    """Yield endless 16-KiB chunks, recording how many were actually drawn.

    ``max_chunks`` bounds the generator so a misbehaving (unbounded) handler
    fails the assertion instead of hanging the test.
    """
    while pulled[0] < max_chunks:
        pulled[0] += 1
        yield b"x" * _CHUNK


# --- Public ingest ------------------------------------------------------------------
async def test_ingest_declared_oversized_body_rejected_with_413(auth_client):
    """A Content-Length over the cap is rejected without buffering anything."""
    integration = await _create_integration(auth_client)
    ac = _anonymous()
    resp = await ac.post(
        f"/api/v1/ingest/{integration['ingest_token']}",
        content=b"x" * (INGEST_MAX_BODY_BYTES + 1),
    )
    assert resp.status_code == 413, resp.text
    # The rejected body is never stored.
    async with AsyncSessionLocal() as db:
        count = await db.scalar(select(func.count()).select_from(InboundEvent))
    assert count == 0


async def test_ingest_streamed_oversized_body_read_stops_near_cap(auth_client):
    """The bounded read stops drawing at the cap instead of draining the body."""
    integration = await _create_integration(auth_client)
    ac = _anonymous()
    pulled: list[int] = [0]
    resp = await ac.post(
        f"/api/v1/ingest/{integration['ingest_token']}",
        content=_endless_body(pulled),
    )
    assert resp.status_code == 413, resp.text
    # Cap is inclusive: at most cap/_CHUNK + 1 chunks were drawn — never the
    # generator's 256-chunk (4 MiB) supply.
    assert pulled[0] <= INGEST_MAX_BODY_BYTES // _CHUNK + 1


async def test_ingest_body_at_cap_accepted_and_stored_truncated(auth_client):
    """A body of exactly the cap is read whole; storage truncation is unchanged."""
    integration = await _create_integration(auth_client)
    ac = _anonymous()
    resp = await ac.post(
        f"/api/v1/ingest/{integration['ingest_token']}",
        content=b"a" * INGEST_MAX_BODY_BYTES,
    )
    assert resp.status_code == 200, resp.text
    events = (
        await auth_client.get(f"{BASE}/{integration['id']}/events")
    ).json()
    assert len(events) == 1
    assert len(events[0]["payload_json"]) == INGEST_BODY_LIMIT


# --- Public heartbeat ping ------------------------------------------------------------
async def test_ping_oversized_body_rejected_with_413_without_checkin(auth_client):
    """An oversized ping body is rejected atomically — no partial check-in."""
    hb = await _create_heartbeat(auth_client)
    ac = _anonymous()
    resp = await ac.post(
        f"/api/v1/ping/{hb['token']}", content=b"x" * (PING_MAX_BODY_BYTES + 1)
    )
    assert resp.status_code == 413, resp.text
    async with AsyncSessionLocal() as db:
        row = await db.get(Heartbeat, hb["id"])
        assert row.status == "pending"
        assert row.last_ping_at is None
        assert row.last_payload is None


async def test_ping_streamed_oversized_body_read_stops_near_cap(auth_client):
    """The bounded read stops drawing at the cap instead of draining the body."""
    hb = await _create_heartbeat(auth_client)
    ac = _anonymous()
    pulled: list[int] = [0]
    resp = await ac.post(f"/api/v1/ping/{hb['token']}", content=_endless_body(pulled))
    assert resp.status_code == 413, resp.text
    assert pulled[0] <= PING_MAX_BODY_BYTES // _CHUNK + 1


async def test_ping_body_under_cap_still_records_truncated_snippet(auth_client):
    """Bodies between the snippet limit and the cap behave exactly as before."""
    hb = await _create_heartbeat(auth_client)
    ac = _anonymous()
    body = b"job=backup " + b"x" * 3000  # > snippet limit, < cap
    resp = await ac.post(f"/api/v1/ping/{hb['token']}", content=body)
    assert resp.status_code == 200, resp.text
    async with AsyncSessionLocal() as db:
        row = await db.get(Heartbeat, hb["id"])
        assert row.status == "up"
        assert row.last_payload == body.decode()[:PING_BODY_SNIPPET_LIMIT]


# --- Token validation precedes any body read ------------------------------------------
async def test_unknown_tokens_rejected_before_body_is_read():
    """Unknown tokens get their 404 without the handler touching the body."""
    ac = _anonymous()
    resp = await ac.post(
        "/api/v1/ingest/no-such-token", content=b"x" * (INGEST_MAX_BODY_BYTES + 1)
    )
    assert resp.status_code == 404, resp.text
    resp = await ac.post(
        "/api/v1/ping/no-such-token", content=b"x" * (PING_MAX_BODY_BYTES + 1)
    )
    assert resp.status_code == 404, resp.text
