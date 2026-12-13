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

A stream is bounded by its credential (issue #184): the JWT is resolved once
at connect, but the socket does not outlive it. The token's own ``exp`` is a
hard deadline, and the membership the stream was resolved through is
re-checked periodically, so an already-open socket can never keep delivering
org events after the same token has stopped working on every HTTP endpoint.
"""
import contextlib
import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime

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

#: How often an open stream re-checks that its credential still resolves to
#: the org it is bound to (issue #184). The hard stop is the token's own
#: ``exp``, enforced unconditionally by the expiry watchdog; this interval
#: only bounds how long a revoked membership or a deleted user can keep
#: receiving that org's events inside a still-valid token window.
_REVALIDATE_INTERVAL_SECONDS = 60.0


class _CredentialNoLongerValid(Exception):
    """Raised inside the stream task group when the credential must not keep
    streaming (issue #184): the access token aged out, or it no longer
    resolves to the org the socket is bound to.

    Carried out of the task group as a signal, never as a crash: the handler
    turns it into the same 1008 close the handshake uses, so a client cannot
    tell an aged-out stream from a rejected one and must renew to resume.
    """


@dataclass(frozen=True)
class _StreamAuth:
    """The credential facts an open stream is bound to.

    Resolved once at connect and re-derived on every revalidation tick.
    """

    org_id: int
    expires_at: datetime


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


async def _resolve_stream_auth(
    token: str | None, org_slug: str | None = None
) -> _StreamAuth | None:
    """Map an access token to its user's org id and expiry; None when invalid.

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

    ``expires_at`` is the token's own ``exp`` (issue #184): the stream is
    bound to it, so a credential with no ``exp`` claim is rejected rather
    than bound to an unbounded window. An already-expired token never gets
    here — ``decode_token`` raises and the handshake close follows.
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
        expires_at = datetime.fromtimestamp(int(payload["exp"]), UTC)
    except (KeyError, TypeError, ValueError, OSError, OverflowError):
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
        return _StreamAuth(org_id=membership.org_id, expires_at=expires_at)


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


async def _enforce_token_expiry(expires_at: datetime) -> None:
    """End the stream the moment the access token's ``exp`` passes (#184).

    Deliberately pure arithmetic on the payload decoded at connect — no
    database, no Redis — so the bound is unconditional: it holds even while
    the DB or Redis is unreachable and the membership revalidation below
    cannot run. Before this task the socket outlived its credential for as
    long as the client kept it open, which is the window a leaked or
    browser-saved token could stream org events through.
    """
    remaining = (expires_at - datetime.now(UTC)).total_seconds()
    if remaining > 0:
        await anyio.sleep(remaining)
    raise _CredentialNoLongerValid("access token expired")


async def _revalidate_membership(
    token: str, org_slug: str | None, org_id: int
) -> None:
    """Periodically re-check that the credential still owns this stream (#184).

    A token stays cryptographically valid until ``exp``, so a user removed
    from the org (or deleted outright) would otherwise keep receiving that
    org's events for the rest of the token's lifetime. Ends the stream when
    the credential no longer resolves to the org the socket is bound to —
    including a default-org stream whose first membership moved on to a
    different org, which is a context change the client must reconnect for.

    A revalidation that *fails* (DB unreachable) is logged and skipped
    rather than fatal: the expiry watchdog above still bounds the stream,
    and dropping a healthy connection over one failed query would turn a
    database blip into a dashboard outage.
    """
    while True:
        await anyio.sleep(_REVALIDATE_INTERVAL_SECONDS)
        try:
            current = await _resolve_stream_auth(token, org_slug)
        except Exception:  # noqa: BLE001 — infra blip must not kill a live stream
            logger.warning("ws: membership revalidation failed", exc_info=True)
            continue
        if current is None or current.org_id != org_id:
            raise _CredentialNoLongerValid(
                "credential no longer resolves to the stream org"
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

    The stream does not outlive its credential (issue #184): it ends with
    the same 1008 when the token's ``exp`` passes mid-stream or when the
    membership it was resolved through stops existing, so a saved or leaked
    token cannot keep a live org feed open past its API window.
    """
    token = _subprotocol_credential(ws)
    org_slug = ws.query_params.get("org", "").strip() or None
    auth = await _resolve_stream_auth(token, org_slug)

    # Echo the offered subprotocol so the browser handshake completes; only
    # the charset-verified credential (or None) is ever echoed. Without a
    # usable credential we accept subprotocol-less — the 1008 close below
    # still reaches the client.
    await ws.accept(subprotocol=token)
    if auth is None:
        await ws.close(code=1008)
        return

    await ws.send_json({"event": "connected", "org_id": auth.org_id})

    channel = events.org_channel(auth.org_id)
    try:
        pubsub = events.create_pubsub()
        await pubsub.subscribe(channel)
    except Exception:  # noqa: BLE001 — Redis down: refuse the stream cleanly
        logger.warning("ws: redis unavailable (org=%s)", auth.org_id, exc_info=True)
        with contextlib.suppress(Exception):
            await ws.close(code=1011)
        return

    close_code = 1000
    try:
        async with anyio.create_task_group() as tg:
            tg.start_soon(_pump_events, pubsub, ws)
            tg.start_soon(_watch_disconnect, ws)
            # Both watchdogs end the group by raising; the close happens here
            # so no task ever sends on a socket another task is closing.
            tg.start_soon(_enforce_token_expiry, auth.expires_at)
            tg.start_soon(_revalidate_membership, token, org_slug, auth.org_id)
    except WebSocketDisconnect:
        pass  # client went away — normal shutdown
    except BaseExceptionGroup as group:
        # anyio reports every task failure as a group, even a lone one, so
        # the credential verdict arrives wrapped rather than bare.
        if any(isinstance(exc, _CredentialNoLongerValid) for exc in group.exceptions):
            close_code = 1008
            logger.info(
                "ws: closing stream, credential no longer valid (org=%s)",
                auth.org_id,
            )
        else:
            logger.warning(
                "ws: stream ended for org=%s", auth.org_id, exc_info=True
            )
    except Exception:  # noqa: BLE001 — pump/redis failure ends the stream
        logger.warning("ws: stream ended for org=%s", auth.org_id, exc_info=True)
    finally:
        with contextlib.suppress(Exception):
            await pubsub.unsubscribe(channel)
        with contextlib.suppress(Exception):
            await pubsub.aclose()
        with contextlib.suppress(Exception):
            await ws.close(code=close_code)
