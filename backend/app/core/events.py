"""Redis-backed realtime event bus (Milestone V2.1).

Publishes org-scoped JSON events to Redis channels ``org:{org_id}:events``.
The worker and the check-now endpoint publish; the ``/api/ws`` WebSocket
endpoint subscribes and fans events out to connected dashboard clients.

Every publish path degrades gracefully when Redis is unavailable so tests
and single-node deployments without Redis keep working.
"""
import json
import logging
from typing import Any

from redis.asyncio import Redis
from redis.asyncio.client import PubSub

from app.core.config import settings

logger = logging.getLogger("pulsegrid.events")

# Events streamed to dashboards in real time. Webhook-only events
# (e.g. check.status_changed, heartbeat.missed) are deliberately excluded from
# the live stream — this allow-list is the single gate every publish path
# passes through (``publish_org_event``), and ``/api/ws`` forwards whatever
# reaches the org channel unfiltered.
#
# Every name a producer appends to ``CheckEvents.live_events`` (or publishes
# directly) must appear here, or the event is silently dropped: an unlisted
# name makes ``publish_org_event`` return False without touching Redis, and
# callers ignore that return value. Issue #165 was exactly this — the V4.2
# escalation sweep appends ``incident.escalated`` to ``live_events`` *only*
# (never ``webhook_events``), so the allow-list was its sole delivery path
# and connected dashboards never saw a step advance.
LIVE_EVENTS = frozenset(
    {
        "check.completed",
        "incident.opened",
        "incident.resolved",
        "incident.updated",
        # V4.2: an escalation policy advanced to its next step.
        "incident.escalated",
        # V4.1: heartbeat check-in state transitions.
        "heartbeat.down",
        "heartbeat.up",
    }
)


def org_channel(org_id: int) -> str:
    """Redis channel name for an organization's realtime event stream."""
    return f"org:{org_id}:events"


_redis: Redis | None = None


def get_redis() -> Redis:
    """Lazily created shared client (includes the connection pool)."""
    global _redis
    if _redis is None:
        _redis = Redis.from_url(
            settings.redis_url, socket_connect_timeout=2, socket_timeout=2
        )
    return _redis


def create_pubsub() -> PubSub:
    """Dedicated pubsub connection for one WebSocket stream.

    A module-level function so tests can monkeypatch it to run without Redis.
    """
    return get_redis().pubsub()


async def publish_org_event(
    org_id: int, event_name: str, payload: dict[str, Any]
) -> bool:
    """Publish one live event to the org channel; never raises.

    Returns True when the event was handed to Redis, False when skipped
    (not a live event) or when Redis is unavailable.
    """
    if event_name not in LIVE_EVENTS:
        return False
    try:
        await get_redis().publish(org_channel(org_id), json.dumps(payload, default=str))
        return True
    except Exception:  # noqa: BLE001 — realtime delivery must never break checks
        logger.warning(
            "redis publish failed (%s, org=%s); event dropped",
            event_name,
            org_id,
            exc_info=True,
        )
        return False
