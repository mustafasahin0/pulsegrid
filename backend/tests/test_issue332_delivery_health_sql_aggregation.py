"""Issue #332: delivery health must count its five scalars per target in
SQL, not by loading every delivery-ledger row in the window into Python.

The report needs ``attempts``/``delivered``/``failed``/``last_error``/
``last_delivered_at`` per target, and the old ``_build_delivery_health``
got them by selecting whole ``WebhookDelivery`` /
``NotificationDelivery`` / ``SubscriberNotification`` rows — each one
carrying a ``payload_json`` TEXT column the report never reads — and
reducing them in Python. Two separate unbounded properties, and the tests
below keep them apart:

1. ``payload_json`` was projected on both grouped ledgers and never read;
2. there was no aggregation and no ``.limit()``, so the whole in-window
   ledger scan was materialised into Python (one ORM entity per row) and
   its cost grew with delivery volume.

``test_delivery_health_ledger_reads_are_bounded_aggregates`` is the
regression proof and FAILS at the unfixed head: it seeds 4000 ledger rows
carrying ~2 KB ``payload_json`` each, captures every SQL statement the
endpoint issues via ``before_cursor_execute``, and asserts that (a) no
statement projects ``payload_json``, (b) every statement reading a
delivery-ledger table is a grouped aggregate, and (c) ``totals.attempts``
is still exactly 4000 — the pushdown preserved the counting instead of
truncating it. Unlike issue #190 (a list slice, where a ``LIMIT`` is the
bound), the bound here is *aggregation*: a ``LIMIT`` on these statements
would silently drop counts, so the assertion is on ``GROUP BY`` and on the
projected column list, not on a row cap.

The rest are equivalence guards for the rewrite:

* orphan notification buckets (``channel_id IS NULL``) still reach the
  org totals — the exact regression a ``GROUP BY`` rewrite can introduce,
  and the one the issue self-flags;
* tie-heavy groups (identical timestamps, colliding attempt numbers,
  empty-string errors) still resolve to the same winner and the same
  ``last_error``;
* the ``days=`` window is applied inside the aggregate, so ranking sees
  only in-window rows and out-of-window errors never surface;
* a full differential replay of the deleted Python reduction over a
  seeded tie-heavy corpus agrees with the SQL output field for field, with
  and without a mid-series cutoff.
"""
import random
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import event, select

from app.core.database import AsyncSessionLocal, engine
from app.models import (
    AlertChannel,
    Membership,
    NotificationDelivery,
    StatusSubscriber,
    SubscriberNotification,
    User,
    WebhookDelivery,
    WebhookEndpoint,
)

NOW = datetime.now(UTC)
HEALTH_URL = "/api/v1/analytics/delivery-health"
LEDGER_TABLES = (
    "webhook_deliveries",
    "notification_deliveries",
    "subscriber_notifications",
)
# The issue measured 2 KB payloads; every seeded row here carries one so a
# projection of ``payload_json`` shows up in the captured SQL (and, at the
# unfixed head, in the bytes the endpoint drags through Python).
PAYLOAD_2K = '{"blob":"' + "x" * 2048 + '"}'
PAYLOAD_SMALL = '{"event":"incident.opened"}'

_LEDGER_STATUSES = ("delivered", "failed", "dead", "retry_scheduled")
_SUBSCRIBER_STATUSES = ("sent", "failed", "queued", "retry_scheduled")
# ``""`` is in here on purpose: the old ``note_error`` skipped falsy error
# text, and a SQL rewrite that only tested ``IS NOT NULL`` would let an
# empty string win as the newest error.
_ERRORS = (None, "", "HTTP 400", "HTTP 500", "HTTP 503")
# ``0`` is in here on purpose too: the Python key was ``(attempt or 1, id)``
# and the SQL mirror is ``COALESCE(NULLIF(attempt, 0), 1)``.
_ATTEMPTS = (0, 1, 1, 2, 2, 3)


def _at(**kwargs) -> datetime:
    return (NOW - timedelta(**kwargs)).replace(tzinfo=None)


async def _org_id() -> int:
    async with AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == "owner@test.io"))
        member = await db.scalar(
            select(Membership).where(Membership.user_id == user.id)
        )
        return member.org_id


async def _make_endpoint(auth_client, url: str) -> dict:
    resp = await auth_client.post(
        "/api/v1/webhooks", json={"url": url, "secret": "whsec_332_test"}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _make_channel(auth_client, type_: str, value: str) -> dict:
    config = {"webhook_url": value} if type_ == "slack" else {"emails": [value]}
    resp = await auth_client.post(
        "/api/v1/alert-channels", json={"type": type_, "config": config}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _subscribe(auth_client, channel: str, endpoint: str) -> int:
    resp = await auth_client.post(
        "/api/v1/public/status/test-org/subscribe",
        json={"channel": channel, "endpoint": endpoint},
    )
    assert resp.status_code in (200, 201), resp.text
    async with AsyncSessionLocal() as db:
        sub = await db.scalar(
            select(StatusSubscriber).where(StatusSubscriber.endpoint == endpoint)
        )
        assert sub is not None
        return sub.id


async def _make_incident(auth_client) -> dict:
    monitor = await auth_client.post(
        "/api/v1/monitors", json={"name": "Website", "url": "https://example.com"}
    )
    assert monitor.status_code == 201, monitor.text
    resp = await auth_client.post(
        "/api/v1/incidents",
        json={
            "monitor_id": monitor.json()["id"],
            "title": "DB down",
            "severity": "major",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _seed_webhook(endpoint_id, *, attempt, status, group_id, error=None, when):
    async with AsyncSessionLocal() as db:
        row = WebhookDelivery(
            endpoint_id=endpoint_id,
            event_type="incident.opened",
            payload_json=PAYLOAD_SMALL,
            response_status=200 if status == "delivered" else 500,
            success=status == "delivered",
            error_message=error,
            delivered_at=when,
            attempt=attempt,
            status=status,
            group_id=group_id,
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)
        return row.id


async def _seed_notification(
    org_id, channel_id, *, attempt, status, group_id, error=None, when
):
    async with AsyncSessionLocal() as db:
        row = NotificationDelivery(
            org_id=org_id,
            channel_id=channel_id,
            channel_type="slack" if channel_id else "email",
            event_type="incident.opened",
            status=status,
            attempt=attempt,
            group_id=group_id,
            error_message=error,
            response_status=200 if status == "delivered" else 500,
            payload_json=PAYLOAD_SMALL,
            created_at=when,
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)
        return row.id


def _target(report: dict, source: str, target_id):
    for t in report["targets"]:
        if t["source"] == source and t["target_id"] == target_id:
            return t
    raise AssertionError(f"target {source}/{target_id} missing: {report['targets']}")


def _norm_ts(value):
    """Normalise an API timestamp to an aware UTC datetime for comparison."""
    if value is None:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)


# --- Frozen oracle: the Python reduction issue #332 deleted ------------------------
#
# Reconstructed from ``git show <base>:backend/app/api/v1/analytics.py``
# (the ``_HealthBucket.note_*`` passes and the three per-source loops of
# the old ``_build_delivery_health``) and deliberately self-contained — no
# production helper is imported — so it stays an independent check instead
# of moving in lockstep with the fix. The one thing it reproduces that the
# old code did *not* do in Python is the window filter, which the old code
# applied in SQL; ``window_start`` is read back out of the response so both
# sides compare the same boundary to the microsecond.

_LEGACY_SOURCE_ORDER = {"webhook": 0, "notification": 1, "subscriber_webhook": 2}


def _legacy_utc(dt):
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _legacy_group_key(group_id, row_id):
    return group_id if group_id else f"row:{row_id}"


def _legacy_success_rate(delivered, attempts):
    return delivered / attempts if attempts else None


def _legacy_note_error(bucket, error, at, row_id):
    if not error or at is None:
        return
    key = (at, row_id)
    if bucket["_last_error_key"] is None or key > bucket["_last_error_key"]:
        bucket["_last_error_key"] = key
        bucket["last_error"] = error


def _legacy_note_delivered(bucket, at):
    if at is not None and (
        bucket["last_delivered_at"] is None or at > bucket["last_delivered_at"]
    ):
        bucket["last_delivered_at"] = at


def _legacy_note_outcome(bucket, status):
    bucket["attempts"] += 1
    if status == "delivered" or status == "sent":
        bucket["delivered"] += 1
    elif status in ("failed", "dead"):
        bucket["failed"] += 1
    # retry_scheduled / queued: in-flight, counted in attempts only.


def _legacy_health(
    *,
    endpoint_ids,
    channel_ids,
    webhook_sub_ids,
    webhook_rows,
    notification_rows,
    subscriber_rows,
    window_start,
):
    """Replay the deleted per-source Python passes; return (targets, totals)."""
    buckets: dict = {}

    def bucket(source, target_id):
        key = (source, target_id)
        if key not in buckets:
            buckets[key] = {
                "attempts": 0,
                "delivered": 0,
                "failed": 0,
                "last_error": None,
                "last_delivered_at": None,
                "_last_error_key": None,
            }
        return buckets[key]

    def in_window(ts):
        return ts is not None and ts >= window_start

    # Zero-activity targets still get a row (success rate null).
    for target_id in endpoint_ids:
        bucket("webhook", target_id)
    for target_id in channel_ids:
        bucket("notification", target_id)
    for target_id in webhook_sub_ids:
        bucket("subscriber_webhook", target_id)

    # (a) Webhook deliveries: logical by (endpoint_id, group key) in window.
    rows = [r for r in webhook_rows if in_window(r["delivered_at"])]
    latest: dict = {}
    for row in rows:
        key = (row["endpoint_id"], _legacy_group_key(row["group_id"], row["id"]))
        current = latest.get(key)
        if current is None or (row["attempt"] or 1, row["id"]) > (
            current["attempt"] or 1,
            current["id"],
        ):
            latest[key] = row
    for row in latest.values():
        _legacy_note_outcome(bucket("webhook", row["endpoint_id"]), row["status"])
    for row in rows:
        b = bucket("webhook", row["endpoint_id"])
        at = (
            _legacy_utc(row["delivered_at"])
            if row["delivered_at"] is not None
            else None
        )
        _legacy_note_error(b, row["error_message"], at, row["id"])
        if row["status"] == "delivered":
            _legacy_note_delivered(b, at)

    # (b) Alert notifications: logical by group key ALONE — the old dict was
    # not scoped per channel — with orphans landing in a target_id None
    # bucket that reaches the totals but no per-target row.
    rows = [r for r in notification_rows if in_window(r["created_at"])]
    latest = {}
    for row in rows:
        group_key = _legacy_group_key(row["group_id"], row["id"])
        current = latest.get(group_key)
        if current is None or (row["attempt"] or 1, row["id"]) > (
            current["attempt"] or 1,
            current["id"],
        ):
            latest[group_key] = row
    for row in latest.values():
        _legacy_note_outcome(bucket("notification", row["channel_id"]), row["status"])
    for row in rows:
        b = bucket("notification", row["channel_id"])
        at = _legacy_utc(row["created_at"]) if row["created_at"] is not None else None
        _legacy_note_error(b, row["error_message"], at, row["id"])
        if row["status"] == "delivered":
            _legacy_note_delivered(b, at)

    # (c) Subscriber-webhook rows count directly (no groups), and the old
    # JOIN dropped rows belonging to non-webhook subscribers.
    webhook_set = set(webhook_sub_ids)
    for row in subscriber_rows:
        if row["subscriber_id"] not in webhook_set or not in_window(row["created_at"]):
            continue
        b = bucket("subscriber_webhook", row["subscriber_id"])
        _legacy_note_outcome(b, row["status"])
        created = (
            _legacy_utc(row["created_at"]) if row["created_at"] is not None else None
        )
        _legacy_note_error(b, row["last_error"], created, row["id"])
        if row["status"] == "sent":
            _legacy_note_delivered(
                b,
                _legacy_utc(row["delivered_at"])
                if row["delivered_at"] is not None
                else created,
            )

    targets = [
        {
            "source": source,
            "target_id": target_id,
            "attempts": b["attempts"],
            "delivered": b["delivered"],
            "failed": b["failed"],
            "success_rate": _legacy_success_rate(b["delivered"], b["attempts"]),
            "last_error": b["last_error"],
            "last_delivered_at": b["last_delivered_at"],
        }
        for (source, target_id), b in buckets.items()
        if target_id is not None
    ]
    targets.sort(
        key=lambda t: (
            _LEGACY_SOURCE_ORDER.get(t["source"], 99),
            -t["attempts"],
            t["target_id"] or 0,
        )
    )

    # Org totals sum every bucket, including the orphan bucket.
    totals = {
        "attempts": 0,
        "delivered": 0,
        "failed": 0,
        "last_error": None,
        "last_delivered_at": None,
        "_last_error_key": None,
    }
    for b in buckets.values():
        totals["attempts"] += b["attempts"]
        totals["delivered"] += b["delivered"]
        totals["failed"] += b["failed"]
        if b["_last_error_key"] is not None and (
            totals["_last_error_key"] is None
            or b["_last_error_key"] > totals["_last_error_key"]
        ):
            totals["_last_error_key"] = b["_last_error_key"]
            totals["last_error"] = b["last_error"]
        _legacy_note_delivered(totals, b["last_delivered_at"])
    totals["success_rate"] = _legacy_success_rate(
        totals["delivered"], totals["attempts"]
    )
    return targets, totals


# --- Corpus ------------------------------------------------------------------------


def _stamps(rng, *, near_minutes=31 * 1440, far_minutes=90 * 1440, n=26):
    """A small pool of exact "minutes ago" values.

    Drawn from a narrow pool so many rows share a *byte-identical*
    timestamp: the ``(attempt, id)`` group tiebreak and the ``(ts, id)``
    error tiebreak then actually execute instead of being decided by
    distinct timestamps. ``near_minutes`` straddles the 30-day mark so the
    ``days=30`` variant has a genuine mid-series cutoff.
    """
    near = [rng.randrange(0, near_minutes) for _ in range(n)]
    far = [rng.randrange(near_minutes, far_minutes) for _ in range(n)]
    return sorted(set(near + far))


def _build_corpus(
    rng, *, endpoint_ids, channel_ids, webhook_sub_ids, other_sub_ids, stamps
):
    webhook_rows = []
    for _ in range(140):
        webhook_rows.append(
            {
                "endpoint_id": rng.choice(endpoint_ids),
                # ``""`` (not None) exercises the singleton branch: the
                # column has a Python-side uuid4 default, so an explicit
                # None would never reach the database as NULL.
                "group_id": rng.choice([f"g{i}" for i in range(8)] + ["", ""]),
                "attempt": rng.choice(_ATTEMPTS),
                "status": rng.choice(_LEDGER_STATUSES),
                "error_message": rng.choice(_ERRORS),
                "delivered_at": _at(minutes=rng.choice(stamps)),
                "id": None,
            }
        )
    notification_rows = []
    for _ in range(90):
        notification_rows.append(
            {
                # ``None`` is the orphan bucket: the channel was deleted and
                # the FK is ON DELETE SET NULL.
                "channel_id": rng.choice(channel_ids + [None, None]),
                "group_id": rng.choice([f"n{i}" for i in range(8)] + [""]),
                "attempt": rng.choice(_ATTEMPTS),
                "status": rng.choice(_LEDGER_STATUSES),
                "error_message": rng.choice(_ERRORS),
                "created_at": _at(minutes=rng.choice(stamps)),
                "id": None,
            }
        )
    subscriber_rows = []
    for _ in range(60):
        subscriber_rows.append(
            {
                "subscriber_id": rng.choice(webhook_sub_ids + other_sub_ids),
                "status": rng.choice(_SUBSCRIBER_STATUSES),
                # Deliberately unrelated to the row count: the report counts
                # rows, never this column, and a rewrite that summed it
                # would diverge here.
                "attempts": rng.randrange(0, 9),
                "last_error": rng.choice(_ERRORS),
                "delivered_at": rng.choice(
                    [None, _at(minutes=rng.choice(stamps)), _at(minutes=1)]
                ),
                "created_at": _at(minutes=rng.choice(stamps)),
                "id": None,
            }
        )
    return webhook_rows, notification_rows, subscriber_rows


async def _seed_corpus(
    *, webhook_rows, notification_rows, subscriber_rows, org_id, incident_id
):
    """Seed the corpus in one transaction and attach the database-assigned ids."""
    async with AsyncSessionLocal() as db:
        webhook_objs = [
            WebhookDelivery(
                endpoint_id=r["endpoint_id"],
                event_type="incident.opened",
                payload_json=PAYLOAD_SMALL,
                response_status=200 if r["status"] == "delivered" else 500,
                success=r["status"] == "delivered",
                error_message=r["error_message"],
                delivered_at=r["delivered_at"],
                attempt=r["attempt"],
                status=r["status"],
                group_id=r["group_id"],
            )
            for r in webhook_rows
        ]
        notification_objs = [
            NotificationDelivery(
                org_id=org_id,
                channel_id=r["channel_id"],
                channel_type="slack" if r["channel_id"] else "email",
                event_type="incident.opened",
                status=r["status"],
                attempt=r["attempt"],
                group_id=r["group_id"],
                error_message=r["error_message"],
                response_status=200 if r["status"] == "delivered" else 500,
                payload_json=PAYLOAD_SMALL,
                created_at=r["created_at"],
            )
            for r in notification_rows
        ]
        subscriber_objs = [
            SubscriberNotification(
                subscriber_id=r["subscriber_id"],
                incident_id=incident_id,
                event_type="incident.opened",
                status=r["status"],
                attempts=r["attempts"],
                last_error=r["last_error"],
                delivered_at=r["delivered_at"],
                created_at=r["created_at"],
            )
            for r in subscriber_rows
        ]
        db.add_all(webhook_objs + notification_objs + subscriber_objs)
        # flush (not commit) assigns the autoincrement PKs without expiring
        # them, so the oracle ranks by the same ids the database did.
        await db.flush()
        for rows, objs in (
            (webhook_rows, webhook_objs),
            (notification_rows, notification_objs),
            (subscriber_rows, subscriber_objs),
        ):
            for r, o in zip(rows, objs, strict=True):
                r["id"] = o.id
        await db.commit()


async def _read_back_ledger(*, org_id) -> dict:
    """Read the org's *actual* ledger rows back as plain dicts.

    The oracle's input has to be what the database really holds, not only
    the rows this test seeded: creating the incident makes the app dispatch
    real webhook and alert notifications (their failures show up in the
    captured worker log), and those rows are inside the window, so they
    must be counted on BOTH sides of the comparison. Feeding the oracle the
    in-memory corpus instead makes it disagree by exactly the dispatched
    rows — measured, not assumed: the first run of this test was off by 8
    attempts (api 125 vs oracle 117 at ``days=365``).

    Rows come back with the same dict keys the seeder used, so the frozen
    oracle stays byte-faithful to the deleted Python passes. Timestamps are
    naive UTC, exactly as SQLite stores and compares them.
    """
    async with AsyncSessionLocal() as db:
        endpoint_ids = list(
            await db.scalars(
                select(WebhookEndpoint)
                .where(WebhookEndpoint.org_id == org_id)
                .order_by(WebhookEndpoint.id)
            )
        )
        channel_ids = list(
            await db.scalars(
                select(AlertChannel)
                .where(AlertChannel.org_id == org_id)
                .order_by(AlertChannel.id)
            )
        )
        webhook_subs = list(
            await db.scalars(
                select(StatusSubscriber).where(
                    StatusSubscriber.org_id == org_id,
                    StatusSubscriber.channel == "webhook",
                )
            )
        )
        webhook_rows = [
            {
                "endpoint_id": r.endpoint_id,
                "group_id": r.group_id,
                "attempt": r.attempt,
                "status": r.status,
                "error_message": r.error_message,
                "delivered_at": r.delivered_at,
                "id": r.id,
            }
            for r in await db.scalars(
                select(WebhookDelivery)
                .join(
                    WebhookEndpoint, WebhookDelivery.endpoint_id == WebhookEndpoint.id
                )
                .where(WebhookEndpoint.org_id == org_id)
            )
        ]
        notification_rows = [
            {
                "channel_id": r.channel_id,
                "group_id": r.group_id,
                "attempt": r.attempt,
                "status": r.status,
                "error_message": r.error_message,
                "created_at": r.created_at,
                "id": r.id,
            }
            for r in await db.scalars(
                select(NotificationDelivery).where(
                    NotificationDelivery.org_id == org_id
                )
            )
        ]
        subscriber_rows = [
            {
                "subscriber_id": r.subscriber_id,
                "status": r.status,
                "attempts": r.attempts,
                "last_error": r.last_error,
                "delivered_at": r.delivered_at,
                "created_at": r.created_at,
                "id": r.id,
            }
            for r in await db.scalars(select(SubscriberNotification))
        ]
    return {
        "endpoint_ids": [e.id for e in endpoint_ids],
        "channel_ids": [c.id for c in channel_ids],
        "webhook_sub_ids": [s.id for s in webhook_subs],
        "webhook_rows": webhook_rows,
        "notification_rows": notification_rows,
        "subscriber_rows": subscriber_rows,
    }


def _assert_same(api_report, legacy_targets, legacy_totals, *, context):
    api_targets = api_report["targets"]
    assert len(api_targets) == len(legacy_targets), (
        f"{context}: target count api={len(api_targets)} "
        f"oracle={len(legacy_targets)}"
        f"\napi={[ (t['source'], t['target_id']) for t in api_targets ]}"
        f"\noracle={[ (t['source'], t['target_id']) for t in legacy_targets ]}"
    )
    by_key = {(t["source"], t["target_id"]): t for t in api_targets}
    for expected in legacy_targets:
        key = (expected["source"], expected["target_id"])
        actual = by_key.pop(key, None)
        assert actual is not None, f"{context}: unexpected oracle target {key}"
        for field in ("attempts", "delivered", "failed", "last_error"):
            assert actual[field] == expected[field], (
                f"{context}: target {key} {field} api={actual[field]!r} "
                f"oracle={expected[field]!r}"
            )
        actual_rate = actual["success_rate"]
        expected_rate = expected["success_rate"]
        if expected_rate is None or actual_rate is None:
            assert actual_rate == expected_rate, (
                f"{context}: target {key} success_rate api={actual_rate!r} "
                f"oracle={expected_rate!r}"
            )
        else:
            assert round(actual_rate, 12) == round(expected_rate, 12), (
                f"{context}: target {key} success_rate api={actual_rate!r} "
                f"oracle={expected_rate!r}"
            )
        assert _norm_ts(actual["last_delivered_at"]) == expected["last_delivered_at"], (
            f"{context}: target {key} last_delivered_at "
            f"api={actual['last_delivered_at']!r} "
            f"oracle={expected['last_delivered_at']!r}"
        )
    assert not by_key, f"{context}: extra api targets {sorted(by_key)}"

    api_totals = api_report["totals"]
    for field in ("attempts", "delivered", "failed", "last_error"):
        assert api_totals[field] == legacy_totals[field], (
            f"{context}: totals {field} api={api_totals[field]!r} "
            f"oracle={legacy_totals[field]!r}"
        )
    assert round(api_totals["success_rate"] or 0.0, 12) == round(
        legacy_totals["success_rate"] or 0.0, 12
    ), f"{context}: totals success_rate api={api_totals['success_rate']!r}"
    assert _norm_ts(api_totals["last_delivered_at"]) == legacy_totals[
        "last_delivered_at"
    ], f"{context}: totals last_delivered_at api={api_totals['last_delivered_at']!r}"


# --- 1. The regression proof -------------------------------------------------------


async def test_delivery_health_ledger_reads_are_bounded_aggregates(auth_client):
    """4000 ledger rows must not be materialised, and ``payload_json``
    must not be projected. FAILS at the unfixed head."""
    ep = await _make_endpoint(auth_client, "https://hooks.example.com/332-big")
    rows = 4000
    async with AsyncSessionLocal() as db:
        db.add_all(
            [
                WebhookDelivery(
                    endpoint_id=ep["id"],
                    event_type="incident.opened",
                    payload_json=PAYLOAD_2K,
                    response_status=500 if i % 4 == 0 else 200,
                    success=i % 4 != 0,
                    error_message=None if i % 4 else "HTTP 500",
                    delivered_at=_at(minutes=i % 120),
                    attempt=1,
                    status="failed" if i % 4 == 0 else "delivered",
                    group_id=f"g{i}",
                )
                for i in range(rows)
            ]
        )
        await db.commit()

    statements: list[str] = []

    def _record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    sync_engine = engine.sync_engine
    event.listen(sync_engine, "before_cursor_execute", _record)
    try:
        resp = await auth_client.get(HEALTH_URL, params={"days": 30})
    finally:
        event.remove(sync_engine, "before_cursor_execute", _record)
    assert resp.status_code == 200, resp.text
    report = resp.json()

    # (3) The counting survived the pushdown: every seeded row is its own
    # logical group, so all 4000 are still counted, and the whole ledger
    # collapsed into a single per-target row.
    webhook_targets = [t for t in report["targets"] if t["source"] == "webhook"]
    assert len(webhook_targets) == 1, webhook_targets
    assert webhook_targets[0]["attempts"] == rows
    assert report["totals"]["attempts"] == rows
    assert report["totals"]["delivered"] == rows - rows // 4
    assert report["totals"]["failed"] == rows // 4

    ledger_reads = [s for s in statements if any(t in s for t in LEDGER_TABLES)]
    assert ledger_reads, "the endpoint never read the delivery ledgers"
    assert len(ledger_reads) == 3, f"expected one read per ledger: {ledger_reads}"
    for s in ledger_reads:
        # (1) ``payload_json`` is never projected: the report does not read it.
        assert "payload_json" not in s, f"payload_json projected: {s[:400]}"
        # (2) Each ledger read is a grouped aggregate, so the database
        # returns one row per target instead of one entity per ledger row.
        assert "GROUP BY" in s.upper(), f"unaggregated ledger scan: {s[:400]}"


# --- 2. Orphan buckets still reach the totals --------------------------------------


async def test_delivery_health_totals_keep_orphan_notification_bucket(auth_client):
    """The trap the issue self-flags: a ``GROUP BY`` rewrite that drops
    ``channel_id IS NULL`` silently loses deliveries from the org totals.

    Under-delivery is a missed page, so this pins the orphan's contribution
    to ``totals`` — including ``totals.last_error``, which the pre-existing
    orphan coverage in ``test_v14_delivery_health.py`` does not check.
    """
    slack = await _make_channel(auth_client, "slack", "https://hooks.slack.com/332-a")
    email = await _make_channel(auth_client, "email", "oncall332@test.io")
    org_id = await _org_id()
    # Slack: attempt 1 failed with an error 3h ago, attempt 2 delivered 1h
    # ago, so this bucket's own newest error is the 3h-old one.
    await _seed_notification(
        org_id,
        slack["id"],
        attempt=1,
        status="failed",
        group_id="s1",
        error="HTTP 500",
        when=_at(hours=3),
    )
    await _seed_notification(
        org_id,
        slack["id"],
        attempt=2,
        status="delivered",
        group_id="s1",
        when=_at(hours=1),
    )
    # Orphan: the channel was deleted, so channel_id is NULL. Its error is
    # NEWER than slack's, so it must win the org-wide ``last_error`` — which
    # only happens if the NULL group still reaches the totals.
    await _seed_notification(
        org_id,
        None,
        attempt=1,
        status="failed",
        group_id="n-orphan",
        error="HTTP 400",
        when=_at(minutes=30),
    )

    report = (await auth_client.get(HEALTH_URL, params={"days": 30})).json()
    assert _target(report, "notification", slack["id"])["attempts"] == 1
    assert _target(report, "notification", email["id"])["attempts"] == 0
    # Orphans are counted in totals but listed in no per-target row.
    assert all(t["target_id"] is not None for t in report["targets"])
    per_target = sum(t["attempts"] for t in report["targets"])
    totals = report["totals"]
    assert per_target == 1, f"orphan leaked into a per-target row: {report['targets']}"
    assert totals["attempts"] == 2, "the orphan group vanished from the totals"
    assert totals["delivered"] == 1
    assert totals["failed"] == 1
    assert totals["last_error"] == "HTTP 400", (
        f"the orphan's newer error did not win the totals: {totals}"
    )
    assert _norm_ts(totals["last_delivered_at"]) == _at(hours=1).replace(tzinfo=UTC)


# --- 3. Tie-heavy groups -----------------------------------------------------------


async def test_delivery_health_tie_heavy_groups_resolve_like_python(auth_client):
    """Identical timestamps and colliding attempt numbers: the
    ``(attempt, id)`` tiebreak and the falsy-error skip both have to hold.
    """
    ep = await _make_endpoint(auth_client, "https://hooks.example.com/332-tie")
    same = _at(hours=2)
    # Group "tie": three rows, one timestamp, attempts colliding at 2.
    await _seed_webhook(
        ep["id"],
        attempt=2,
        status="failed",
        group_id="tie",
        error="HTTP 500",
        when=same,
    )
    await _seed_webhook(
        ep["id"], attempt=2, status="delivered", group_id="tie", when=same
    )
    # Newest row in the whole window (1 minute ago) but empty error text:
    # the falsy-error skip must drop it, or ``last_error`` becomes "" here.
    await _seed_webhook(
        ep["id"], attempt=0, status="dead", group_id="tie", error="", when=_at(minutes=1)
    )
    # Group "late": ranked by attempt number, NOT by recency — attempt 3 is
    # five hours old while attempt 1 delivered one hour ago.
    await _seed_webhook(
        ep["id"],
        attempt=3,
        status="failed",
        group_id="late",
        error="HTTP 400",
        when=_at(hours=5),
    )
    await _seed_webhook(
        ep["id"], attempt=1, status="delivered", group_id="late", when=_at(hours=1)
    )
    # A null-group singleton (empty group_id) keyed by its own row id.
    await _seed_webhook(
        ep["id"],
        attempt=1,
        status="dead",
        group_id="",
        error="HTTP 503",
        when=_at(minutes=5),
    )

    report = (await auth_client.get(HEALTH_URL, params={"days": 30})).json()
    t = _target(report, "webhook", ep["id"])
    # Three logical groups from six raw rows.
    assert t["attempts"] == 3
    # "tie" winner is attempt 2 / highest id -> delivered; "late" winner is
    # attempt 3 -> failed; the null-group singleton is dead, which counts
    # as failed too (the SQL uses ``IN ('failed', 'dead')``).
    assert t["delivered"] == 1
    assert t["failed"] == 2
    assert t["success_rate"] == pytest.approx(1 / 3)
    # Newest error-carrying row overall: "HTTP 503" 5 minutes ago beats
    # "HTTP 500" 2h ago and "HTTP 400" 5h ago; the empty string is skipped.
    assert t["last_error"] == "HTTP 503"
    assert _norm_ts(t["last_delivered_at"]) == _at(hours=1).replace(tzinfo=UTC)


# --- 4. The window is applied inside the aggregate ---------------------------------


async def test_delivery_health_window_cutoff_applies_inside_aggregate(auth_client):
    """Ranking must see only in-window rows: a group whose newest attempt
    fell out of the window is judged by its in-window attempt, and an
    out-of-window error never surfaces.
    """
    ep = await _make_endpoint(auth_client, "https://hooks.example.com/332-cut")
    # Group "cut": an in-window delivered attempt 1 and an out-of-window
    # failed attempt 9 carrying the newest error.
    await _seed_webhook(
        ep["id"], attempt=1, status="delivered", group_id="cut", when=_at(days=5)
    )
    await _seed_webhook(
        ep["id"],
        attempt=9,
        status="failed",
        group_id="cut",
        error="HTTP 502",
        when=_at(days=45),
    )
    # A group that is entirely out of window.
    await _seed_webhook(
        ep["id"],
        attempt=1,
        status="failed",
        group_id="old",
        error="HTTP 500",
        when=_at(days=60),
    )

    wide = (await auth_client.get(HEALTH_URL, params={"days": 90})).json()
    narrow = (await auth_client.get(HEALTH_URL, params={"days": 30})).json()

    w = _target(wide, "webhook", ep["id"])
    assert (w["attempts"], w["delivered"], w["failed"]) == (2, 0, 2)
    # "cut" is judged by attempt 9 (45d ago), which is newer than "old"'s
    # 60d ago — so the error is HTTP 502 even though the only *delivered*
    # row is 5 days old.
    assert w["last_error"] == "HTTP 502"
    assert _norm_ts(w["last_delivered_at"]) == _at(days=5).replace(tzinfo=UTC)
    assert wide["totals"]["attempts"] == 2

    n = _target(narrow, "webhook", ep["id"])
    assert (n["attempts"], n["delivered"], n["failed"]) == (1, 1, 0)
    # Both error rows were out of window.
    assert n["last_error"] is None
    assert _norm_ts(n["last_delivered_at"]) == _at(days=5).replace(tzinfo=UTC)
    assert narrow["totals"]["attempts"] == 1


# --- 5. Differential replay over a seeded tie-heavy corpus -------------------------


@pytest.mark.parametrize("days", [365, 30], ids=["no-cutoff", "mid-series-cutoff"])
async def test_delivery_health_matches_legacy_python_reduction(auth_client, days):
    """OLD Python reduction == NEW SQL aggregate, field for field.

    ``days=365`` puts the whole corpus inside the window; ``days=30`` cuts
    through it (the stamp pool straddles the 30-day mark), so the window
    filter is exercised on both sides of the boundary.
    """
    rng = random.Random(332 + days)
    endpoints = [
        await _make_endpoint(auth_client, f"https://hooks.example.com/332-d{i}")
        for i in range(3)
    ]
    channels = [
        await _make_channel(
            auth_client, "slack", f"https://hooks.slack.com/332-d{i}"
        )
        for i in range(2)
    ]
    channels.append(await _make_channel(auth_client, "email", "oncall332d@test.io"))
    webhook_subs = [
        await _subscribe(auth_client, "webhook", f"https://hooks.test.io/332-d{i}")
        for i in range(2)
    ]
    # An email subscriber: its rows must be dropped by the ledger join, on
    # both sides of the comparison.
    other_subs = [
        await _subscribe(auth_client, "email", f"ops332d{i}@test.io") for i in range(1)
    ]
    incident = await _make_incident(auth_client)
    org_id = await _org_id()

    stamps = _stamps(rng)
    webhook_rows, notification_rows, subscriber_rows = _build_corpus(
        rng,
        endpoint_ids=[e["id"] for e in endpoints],
        channel_ids=[c["id"] for c in channels],
        webhook_sub_ids=webhook_subs,
        other_sub_ids=other_subs,
        stamps=stamps,
    )
    await _seed_corpus(
        webhook_rows=webhook_rows,
        notification_rows=notification_rows,
        subscriber_rows=subscriber_rows,
        org_id=org_id,
        incident_id=incident["id"],
    )

    # Read the ledger back BEFORE the request, so the oracle's input is the
    # state the endpoint actually saw.
    readback = await _read_back_ledger(org_id=org_id)
    # Sanity: every row this test seeded is present (the incident dispatch
    # may have added more, and those count on both sides too).
    assert {r["id"] for r in webhook_rows} <= {
        r["id"] for r in readback["webhook_rows"]
    }
    assert {r["id"] for r in notification_rows} <= {
        r["id"] for r in readback["notification_rows"]
    }
    assert {r["id"] for r in subscriber_rows} <= {
        r["id"] for r in readback["subscriber_rows"]
    }

    resp = await auth_client.get(HEALTH_URL, params={"days": days})
    assert resp.status_code == 200, resp.text
    report = resp.json()

    legacy_targets, legacy_totals = _legacy_health(
        endpoint_ids=readback["endpoint_ids"],
        channel_ids=readback["channel_ids"],
        webhook_sub_ids=readback["webhook_sub_ids"],
        webhook_rows=readback["webhook_rows"],
        notification_rows=readback["notification_rows"],
        subscriber_rows=readback["subscriber_rows"],
        window_start=_norm_ts(report["window_start"]).replace(tzinfo=None),
    )
    _assert_same(report, legacy_targets, legacy_totals, context=f"days={days}")
