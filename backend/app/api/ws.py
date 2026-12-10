"""Realtime WebSocket endpoint (Milestone V2.1).

Streams org-scoped events (``check.completed``, ``incident.opened``,
``incident.resolved``) published by the worker and the check-now endpoint
to connected dashboard clients.

Auth: the client offers its access JWT as the ``Sec-WebSocket-Protocol``
handshake header value (a single subprotocol) and the server echoes it back
on accept. The JWT is never accepted as a ``?token=`` query parameter —
URLs with query strings land in nginx/uvicorn access logs, which would
persist a still-valid bearer credential (issue #79). Missing or invalid
credentials are accepted-then-closed with close code 1008 (policy
violation). The endpoint is mounted at the absolute path ``/api/ws`` — no
``/api/v1`` prefix.
"""
import contextlib
import logging
import re

import anyio
import jwt as pyjwt
from fastapi import APIRouter, WebSocket
from redis.asyncio.client import PubSub
from sqlalchemy import select
from starlette.websockets import WebSocketDisconnect

from app.core import events
from app.core.database import AsyncSessionLocal
from app.core.security import decode_token
from app.models import Membership, Organization, User

logger = logging.getLogger("pulsegrid.ws")

router = APIRouter()

# RFC 6455 subprotocol values are tokens: printable ASCII without spaces or
# separators. Only echo a credential back into the handshake response header
# when it satisfies this — access JWTs (base64url chars + ".") always do.
_SAFE_SUBPROTOCOL = re.compile(r"^[\x21-\x7e]{1,4096}$")


def _subprotocol_credential(ws: WebSocket) -> str | None:
    """Return the access JWT offered via ``Sec-WebSocket-Protocol``, if any.

    Browsers pass subprotocols to ``new WebSocket(url, [token])``; the
    handshake header may list several comma-separated offers, but this
    client sends exactly one, so the first entry is the credential.
    Returns None when absent or when the value is not a safe token to echo
    back — the connection then stays unauthenticated and is closed 1008.
    """
    raw = ws.headers.get("sec-websocket-protocol")
    if not raw:
        return None
    candidate = raw.split(",", 1)[0].strip()
    if not candidate or not _SAFE_SUBPROTOCOL.fullmatch(candidate):
        return None
    return candidate


async def _resolve_org_id(
    token: str | None, org_slug: str | None = None
) -> int | None:
    """Map an access token to its user's org id; None when invalid.

    Mirrors the HTTP auth deps (deps.get_current_user / get_current_membership)
    but runs outside the request lifecycle: WebSocket connections carry no
    Authorization header, so the JWT arrives via the Sec-WebSocket-Protocol
    handshake header (issue #79 — never as a query parameter).

    ``org_slug`` (from the ``?org=`` query parameter — a slug, never a
    credential, so #79's log-hygiene rule does not apply to it) selects
    one of the caller's orgs (issue #80). A slug the caller is not a
    member of resolves to None (close 1008) rather than silently falling
    back to another org's stream; without the parameter the first
    membership remains the default, as before.
    """
    if not token:
        return None
    try:
        payload = decode_token(token)
    except pyjwt.PyJWTError:
        return None
    if payload.get("type") != "access":
        return None
    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError):
        return None

    async with AsyncSessionLocal() as db:
        user = await db.get(User, user_id)
        if user is None:
            return None
        query = select(Membership).where(Membership.user_id == user.id)
        if org_slug:
            query = (
                query.join(Organization, Organization.id == Membership.org_id)
                .where(Organization.slug == org_slug)
            )
        else:
            query = query.order_by(Membership.id)
        membership = await db.scalar(query)
        if membership is None:
            return None
        return membership.org_id


async def _pump_events(pubsub: PubSub, ws: WebSocket) -> None:
    """Forward Redis pub/sub messages to the websocket until it closes."""
    while True:
        message = await pubsub.get_message(
            ignore_subscribe_messages=True, timeout=None
        )
        if message is None:
            return  # pubsub connection closed
        if message.get("type") != "message":
            continue
        data = message["data"]
        if isinstance(data, (bytes, bytearray)):
            data = data.decode("utf-8")
        await ws.send_text(data)


async def _watch_disconnect(ws: WebSocket) -> None:
    """Block until the client disconnects, then end the task group."""
    while True:
        message = await ws.receive()
        if message["type"] == "websocket.disconnect":
            raise WebSocketDisconnect(
                message.get("code", 1000), message.get("reason") or ""
            )


@router.websocket("/api/ws")
async def org_events_ws(ws: WebSocket) -> None:
    """Stream realtime events for the caller's organization.

    The access JWT is offered as the ``Sec-WebSocket-Protocol`` handshake
    header and echoed back on accept (issue #79 — a ``?token=`` query
    parameter would leak the credential into access logs). Missing/invalid
    credentials are accepted-then-closed with code 1008 so clients always
    observe the close code (rejecting before accept would surface as a
    failed handshake).

    An optional ``?org=<slug>`` query parameter selects one of the
    caller's orgs (issue #80); a slug they are not a member of is also
    closed with 1008 — the stream is never silently bound to a different
    org than the one requested. The slug is not a credential, so unlike
    the JWT it may ride in the URL.
    """
    token = _subprotocol_credential(ws)
    org_slug = ws.query_params.get("org", "").strip() or None
    org_id = await _resolve_org_id(token, org_slug)

    # Echo the offered subprotocol so the browser handshake completes; only
    # the charset-verified credential (or None) is ever echoed. Without a
    # usable credential we accept subprotocol-less — the 1008 close below
    # still reaches the client.
    await ws.accept(subprotocol=token)
    if org_id is None:
        await ws.close(code=1008)
        return

    await ws.send_json({"event": "connected", "org_id": org_id})

    channel = events.org_channel(org_id)
    try:
        pubsub = events.create_pubsub()
        await pubsub.subscribe(channel)
    except Exception:  # noqa: BLE001 — Redis down: refuse the stream cleanly
        logger.warning("ws: redis unavailable (org=%s)", org_id, exc_info=True)
        with contextlib.suppress(Exception):
            await ws.close(code=1011)
        return

    try:
        async with anyio.create_task_group() as tg:
            tg.start_soon(_pump_events, pubsub, ws)
            tg.start_soon(_watch_disconnect, ws)
    except WebSocketDisconnect:
        pass  # client went away — normal shutdown
    except Exception:  # noqa: BLE001 — pump/redis failure ends the stream
        logger.warning("ws: stream ended for org=%s", org_id, exc_info=True)
    finally:
        with contextlib.suppress(Exception):
            await pubsub.unsubscribe(channel)
        with contextlib.suppress(Exception):
            await pubsub.aclose()
        with contextlib.suppress(Exception):
            await ws.close()
