"""Issue #190: the dead-letter endpoint must apply its ``limit`` in the
database, not materialise the org's entire delivery history in Python.

The old ``_dead_letter_items`` loaded every WebhookDelivery /
NotificationDelivery row (plus every failed SubscriberNotification row)
the org had ever produced, picked the latest attempt per logical group
in Python, and only then sliced ``[:limit]`` — cost and memory grew
with total historical delivery volume on every call. The fix pushes the
latest-per-group selection into SQL (window function, ``rn = 1``) and
gives each source query its own ``LIMIT``.

Two assertions here:

1. ``test_dead_letter_top_n_matches_full_history`` — with more dead
   groups than the limit, the merged top-N is exactly the full-history
   order (all three sources interleaved, older groups excluded), so the
   SQL pushdown did not change the result.
2. ``test_dead_letter_delivery_queries_carry_limit`` — every SQL
   statement a dead-letter request issues against the three delivery
   tables carries a LIMIT. This FAILS at the unfixed head (those
   statements have no LIMIT at all), so it is the regression proof.

Seed layout: 19 dead items with distinct ages, webhook groups at
minutes-ago ≡ 1 (mod 3), subscriber rows ≡ 2, notification rows ≡ 0 —
insertion order fixes the autoincrement ids, and no two items share a
timestamp, so the expected merged order is fully deterministic.
"""
from datetime import UTC, datetime, timedelta

from sqlalchemy import event, select

from app.core.database import AsyncSessionLocal, engine
from app.models import (
    Membership,
    NotificationDelivery,
    StatusSubscriber,
    SubscriberNotification,
    User,
    WebhookDelivery,
)

NOW = datetime.now(UTC)
DEAD_URL = "/api/v1/analytics/deliveries/dead-letter"
DELIVERY_TABLES = (
    "webhook_deliveries",
    "notification_deliveries",
    "subscriber_notifications",
)
SUB_ENDPOINT = "https://hooks.test.io/190"


def _at(minutes: int) -> datetime:
    return (NOW - timedelta(minutes=minutes)).replace(tzinfo=None)


async def _org_id() -> int:
    async with AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == "owner@test.io"))
        member = await db.scalar(
            select(Membership).where(Membership.user_id == user.id)
        )
        return member.org_id


async def _seed_webhook(endpoint_id, *, group_id, when) -> int:
    async with AsyncSessionLocal() as db:
        row = WebhookDelivery(
            endpoint_id=endpoint_id,
            event_type="incident.opened",
            payload_json='{"event":"incident.opened"}',
            response_status=500,
            success=False,
            error_message="HTTP 500",
            delivered_at=when,
            attempt=1,
            status="dead",
            group_id=group_id,
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)
        return row.id


async def _seed_notification(org_id, *, group_id, when) -> int:
    async with AsyncSessionLocal() as db:
        row = NotificationDelivery(
            org_id=org_id,
            channel_id=None,
            channel_type="slack",
            event_type="incident.opened",
            status="dead",
            attempt=1,
            group_id=group_id,
            error_message="HTTP 503",
            response_status=500,
            payload_json='{"text":"boom"}',
            created_at=when,
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)
        return row.id


async def _seed_subscriber(subscriber_id, incident_id, *, when) -> int:
    async with AsyncSessionLocal() as db:
        row = SubscriberNotification(
            subscriber_id=subscriber_id,
            incident_id=incident_id,
            event_type="incident.opened",
            status="failed",
            attempts=4,
            last_error="HTTP 500",
            created_at=when,
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)
        return row.id


async def _seed_history(auth_client):
    """Seed 19 dead items (8 webhook groups, 5 subscriber rows, 6
    notification rows) at distinct ages; returns {minutes_ago: row_id}
    maps per source. The incident is created FIRST so its fan-out cannot
    dispatch to the endpoint/subscriber seeded below."""
    monitor = await auth_client.post(
        "/api/v1/monitors", json={"name": "Website", "url": "https://example.com"}
    )
    assert monitor.status_code == 201, monitor.text
    incident = await auth_client.post(
        "/api/v1/incidents",
        json={
            "monitor_id": monitor.json()["id"],
            "title": "DB down",
            "severity": "major",
        },
    )
    assert incident.status_code == 201, incident.text
    incident_id = incident.json()["id"]

    ep = await auth_client.post(
        "/api/v1/webhooks",
        json={"url": "https://hooks.example.com/x", "secret": "whsec_issue190"},
    )
    assert ep.status_code == 201, ep.text
    ep_id = ep.json()["id"]

    sub = await auth_client.post(
        "/api/v1/public/status/test-org/subscribe",
        json={"channel": "webhook", "endpoint": SUB_ENDPOINT},
    )
    assert sub.status_code in (200, 201), sub.text
    async with AsyncSessionLocal() as db:
        subscriber_row = await db.scalar(
            select(StatusSubscriber).where(
                StatusSubscriber.endpoint == SUB_ENDPOINT
            )
        )
        assert subscriber_row is not None
        sub_id = subscriber_row.id
    org_id = await _org_id()

    wh_ids: dict[int, int] = {}
    for i, minutes in enumerate((1, 4, 7, 10, 13, 16, 19, 22), start=1):
        wh_ids[minutes] = await _seed_webhook(
            ep_id, group_id=f"wh{i}", when=_at(minutes)
        )
    sub_ids: dict[int, int] = {}
    for minutes in (2, 5, 8, 11, 14):
        sub_ids[minutes] = await _seed_subscriber(
            sub_id, incident_id, when=_at(minutes)
        )
    nt_ids: dict[int, int] = {}
    for i, minutes in enumerate((3, 6, 9, 12, 15, 18), start=1):
        nt_ids[minutes] = await _seed_notification(
            org_id, group_id=f"nt{i}", when=_at(minutes)
        )
    return wh_ids, sub_ids, nt_ids


async def test_dead_letter_top_n_matches_full_history(auth_client):
    wh_ids, sub_ids, nt_ids = await _seed_history(auth_client)

    # limit=7 → the seven newest dead items: ages 1..7 minutes,
    # interleaved across all three sources (wh, sub, nt, wh, sub, nt,
    # wh). The 12 older items must be excluded.
    resp = await auth_client.get(DEAD_URL, params={"limit": 7})
    assert resp.status_code == 200, resp.text
    items = resp.json()
    assert [(i["source"], i["delivery_id"]) for i in items] == [
        ("webhook", wh_ids[1]),
        ("subscriber_webhook", sub_ids[2]),
        ("notification", nt_ids[3]),
        ("webhook", wh_ids[4]),
        ("subscriber_webhook", sub_ids[5]),
        ("notification", nt_ids[6]),
        ("webhook", wh_ids[7]),
    ]

    # The full history (limit=200 ≥ 19 items) still lists everything,
    # newest first — the SQL pushdown must not drop or reorder rows.
    full = (await auth_client.get(DEAD_URL, params={"limit": 200})).json()
    assert len(full) == 19
    assert [(i["source"], i["delivery_id"]) for i in full] == [
        ("webhook", wh_ids[1]),
        ("subscriber_webhook", sub_ids[2]),
        ("notification", nt_ids[3]),
        ("webhook", wh_ids[4]),
        ("subscriber_webhook", sub_ids[5]),
        ("notification", nt_ids[6]),
        ("webhook", wh_ids[7]),
        ("subscriber_webhook", sub_ids[8]),
        ("notification", nt_ids[9]),
        ("webhook", wh_ids[10]),
        ("subscriber_webhook", sub_ids[11]),
        ("notification", nt_ids[12]),
        ("webhook", wh_ids[13]),
        ("subscriber_webhook", sub_ids[14]),
        ("notification", nt_ids[15]),
        ("webhook", wh_ids[16]),
        ("notification", nt_ids[18]),
        ("webhook", wh_ids[19]),
        ("webhook", wh_ids[22]),
    ]


async def test_dead_letter_delivery_queries_carry_limit(auth_client):
    await _seed_history(auth_client)

    statements: list[str] = []

    def _record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    sync_engine = engine.sync_engine
    event.listen(sync_engine, "before_cursor_execute", _record)
    try:
        resp = await auth_client.get(DEAD_URL, params={"limit": 5})
    finally:
        event.remove(sync_engine, "before_cursor_execute", _record)

    assert resp.status_code == 200, resp.text
    assert len(resp.json()) == 5

    delivery_reads = [
        s for s in statements if any(t in s for t in DELIVERY_TABLES)
    ]
    # All three sources must be read — and every read must be bounded in
    # SQL. At the unfixed head the delivery statements carry no LIMIT at
    # all, which fails this assertion.
    for table in DELIVERY_TABLES:
        assert any(table in s for s in delivery_reads), f"no query read {table}"
    for s in delivery_reads:
        assert "LIMIT" in s.upper(), f"unbounded delivery query: {s}"
