"""Realtime WebSocket endpoint (Milestone V2.1).

Streams org-scoped events (``check.completed``, ``incident.opened``,
``incident.resolved``) published by the worker and the check-now endpoint
to connected dashboard clients.

Auth is via ``?token=<access JWT>``; missing or invalid tokens are rejected
with close code 1008 (policy violation). The endpoint is mounted at the
absolute path ``/api/ws`` — no ``/api/v1`` prefix.
"""
import contextlib
import logging

import anyio
import jwt as pyjwt
from fastapi import APIRouter, WebSocket
from redis.asyncio.client import PubSub
from sqlalchemy import select
from starlette.websockets import WebSocketDisconnect

from app.core import events
from app.core.database import AsyncSessionLocal
from app.core.security import decode_token
from app.models import Membership, User

logger = logging.getLogger("pulsegrid.ws")

router = APIRouter()


async def _resolve_org_id(token: str | None) -> int | None:
    """Map an access token to its user's org id; None when invalid.

    Mirrors the HTTP auth deps (deps.get_current_user / get_current_membership)
    but runs outside the request lifecycle: WebSocket connections carry no
    Authorization header, so the JWT arrives as a query parameter.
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
        membership = await db.scalar(
            select(Membership)
            .where(Membership.user_id == user.id)
            .order_by(Membership.id)
        )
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

    Query params: ``token`` — a valid access JWT. Missing/invalid tokens are
    accepted-then-closed with code 1008 so clients always observe the close
    code (rejecting before accept would surface as a failed handshake).
    """
    org_id = await _resolve_org_id(ws.query_params.get("token"))

    await ws.accept()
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
