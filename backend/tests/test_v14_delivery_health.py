"""V14.4: delivery health aggregation, CSV export & dead-letter console.

Counting rule under test (see ``DeliveryHealthReport``): for webhooks
and notifications, a logical delivery is counted in the window when it
has an attempt row inside the window, and its outcome is its latest
attempt inside the window (max attempt, then id) — ``delivered`` /
terminal ``failed``-``dead`` / in-flight ``retry_scheduled``.
``attempts`` counts logical deliveries (groups), not raw rows.
Subscriber-webhook rows count directly. Per-target rows include
zero-activity targets (success rate null); org totals also include
orphan notification groups whose channel was deleted.

Covers aggregation math per source, the success-rate null case,
window/days bounds (422), CSV shape, dead-letter ordering/limit/source
tags and replay ids, member reads, anonymous 401, and foreign-org
isolation.
"""
import csv
import io
from datetime import UTC, datetime, timedelta

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import (
    Membership,
    NotificationDelivery,
    StatusSubscriber,
    SubscriberNotification,
    User,
    WebhookDelivery,
)

NOW = datetime.now(UTC)
HEALTH_URL = "/api/v1/analytics/delivery-health"
CSV_URL = "/api/v1/analytics/delivery-health/export.csv"
DEAD_URL = "/api/v1/analytics/deliveries/dead-letter"


def _at(**kwargs) -> datetime:
    return (NOW - timedelta(**kwargs)).replace(tzinfo=None)


async def _org_id() -> int:
    async with AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == "owner@test.io"))
        member = await db.scalar(
            select(Membership).where(Membership.user_id == user.id)
        )
        return member.org_id


async def _make_endpoint(auth_client, url="https://hooks.example.com/x") -> dict:
    resp = await auth_client.post(
        "/api/v1/webhooks", json={"url": url, "secret": "whsec_health_test"}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _make_channel(auth_client, type_="slack", config=None) -> dict:
    if config is None:
        config = (
            {"webhook_url": "https://hooks.slack.com/services/TEST"}
            if type_ == "slack"
            else {"emails": ["oncall@test.io"]}
        )
    resp = await auth_client.post(
        "/api/v1/alert-channels", json={"type": type_, "config": config}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _seed_webhook(endpoint_id, *, attempt, status, group_id, error=None, when):
    async with AsyncSessionLocal() as db:
        row = WebhookDelivery(
            endpoint_id=endpoint_id,
            event_type="incident.opened",
            payload_json='{"event":"incident.opened"}',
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
    org_id, channel_id, *, attempt, status, group_id, error=None, when, type_="slack"
):
    async with AsyncSessionLocal() as db:
        row = NotificationDelivery(
            org_id=org_id,
            channel_id=channel_id,
            channel_type=type_,
            event_type="incident.opened",
            status=status,
            attempt=attempt,
            group_id=group_id,
            error_message=error,
            response_status=200 if status == "delivered" else 500,
            payload_json='{"text":"boom"}',
            created_at=when,
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)
        return row.id


async def _make_incident(auth_client):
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


async def _subscribe(auth_client, channel, endpoint):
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


async def _seed_subscriber_row(subscriber_id, incident_id, *, status, when, attempts=0, error=None, delivered_at=None):
    async with AsyncSessionLocal() as db:
        row = SubscriberNotification(
            subscriber_id=subscriber_id,
            incident_id=incident_id,
            event_type="incident.opened",
            status=status,
            attempts=attempts,
            last_error=error,
            delivered_at=delivered_at,
            created_at=when,
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)
        return row.id


def _target(report, source, target_id):
    for t in report["targets"]:
        if t["source"] == source and t["target_id"] == target_id:
            return t
    raise AssertionError(f"target {source}/{target_id} missing: {report['targets']}")


def _parse_ts(value):
    return datetime.fromisoformat(value)


# --- Webhook logical counting ------------------------------------------------------


async def test_health_webhook_logical_group_counting(auth_client):
    ep = await _make_endpoint(auth_client)
    other = await _make_endpoint(auth_client, "https://hooks.example.com/idle")

    # g1: retry_scheduled then delivered -> one logical delivered.
    await _seed_webhook(ep["id"], attempt=1, status="retry_scheduled", group_id="g1", error="HTTP 500", when=_at(hours=3))
    await _seed_webhook(ep["id"], attempt=2, status="delivered", group_id="g1", when=_at(hours=2))
    # g2: terminal failed at attempt 1.
    await _seed_webhook(ep["id"], attempt=1, status="failed", group_id="g2", error="HTTP 400", when=_at(hours=1))
    # g3: schedules then dead at attempt 4 -> one logical failed.
    await _seed_webhook(ep["id"], attempt=1, status="retry_scheduled", group_id="g3", error="HTTP 500", when=_at(hours=2, minutes=30))
    await _seed_webhook(ep["id"], attempt=4, status="dead", group_id="g3", error="HTTP 503", when=_at(minutes=30))
    # g4: in-flight retry_scheduled only.
    await _seed_webhook(ep["id"], attempt=1, status="retry_scheduled", group_id="g4", error="HTTP 500", when=_at(minutes=10))

    resp = await auth_client.get(HEALTH_URL, params={"days": 30})
    assert resp.status_code == 200, resp.text
    report = resp.json()
    assert report["days"] == 30
    assert _parse_ts(report["window_start"]) >= NOW - timedelta(days=30, hours=1)

    target = _target(report, "webhook", ep["id"])
    assert target["attempts"] == 4  # logical groups, not 6 raw rows
    assert target["delivered"] == 1
    assert target["failed"] == 2  # g2 failed + g3 dead
    assert target["success_rate"] == 0.25
    # Most recent error in window is g4's retry_scheduled attempt (10 min ago).
    assert target["last_error"] == "HTTP 500"
    assert _parse_ts(target["last_delivered_at"]) == _at(hours=2).replace(tzinfo=UTC)

    idle = _target(report, "webhook", other["id"])
    assert idle["attempts"] == 0
    assert idle["delivered"] == 0
    assert idle["failed"] == 0
    assert idle["success_rate"] is None
    assert idle["last_error"] is None
    assert idle["last_delivered_at"] is None

    totals = report["totals"]
    assert totals["attempts"] == 4
    assert totals["delivered"] == 1
    assert totals["failed"] == 2
    assert totals["success_rate"] == 0.25


# --- Notification counting incl. orphan bucket -------------------------------------


async def test_health_notification_counting_and_orphan_totals(auth_client):
    org_id = await _org_id()
    slack = await _make_channel(auth_client)
    email = await _make_channel(auth_client, "email")

    await _seed_notification(org_id, slack["id"], attempt=1, status="retry_scheduled", group_id="n1", error="HTTP 500", when=_at(hours=2))
    await _seed_notification(org_id, slack["id"], attempt=2, status="delivered", group_id="n1", when=_at(hours=1))
    # Orphan group: channel since deleted (channel_id NULL) — totals only.
    await _seed_notification(org_id, None, attempt=1, status="failed", group_id="n-orphan", error="HTTP 400", when=_at(minutes=30))

    report = (await auth_client.get(HEALTH_URL, params={"days": 30})).json()
    slack_t = _target(report, "notification", slack["id"])
    assert slack_t["attempts"] == 1
    assert slack_t["delivered"] == 1
    assert slack_t["failed"] == 0
    assert slack_t["success_rate"] == 1.0

    email_t = _target(report, "notification", email["id"])
    assert email_t["attempts"] == 0
    assert email_t["success_rate"] is None

    totals = report["totals"]
    assert totals["attempts"] == 2  # includes the orphan group
    assert totals["delivered"] == 1
    assert totals["failed"] == 1
    assert totals["success_rate"] == 0.5


# --- Subscriber rows count directly -------------------------------------------------


async def test_health_subscriber_rows_count_directly(auth_client):
    incident = await _make_incident(auth_client)
    sub_id = await _subscribe(auth_client, "webhook", "https://hooks.test.io/pulse")
    email_sub_id = await _subscribe(auth_client, "email", "ops@test.io")

    await _seed_subscriber_row(sub_id, incident["id"], status="sent", when=_at(hours=3), attempts=1, delivered_at=_at(hours=3))
    await _seed_subscriber_row(sub_id, incident["id"], status="failed", when=_at(hours=2), attempts=4, error="HTTP 500")
    await _seed_subscriber_row(sub_id, incident["id"], status="queued", when=_at(hours=1))
    await _seed_subscriber_row(sub_id, incident["id"], status="retry_scheduled", when=_at(minutes=30), attempts=1, error="HTTP 503")
    # Email-channel rows never count toward subscriber-webhook health.
    await _seed_subscriber_row(email_sub_id, incident["id"], status="sent", when=_at(hours=1))

    report = (await auth_client.get(HEALTH_URL, params={"days": 30})).json()
    target = _target(report, "subscriber_webhook", sub_id)
    assert target["attempts"] == 4
    assert target["delivered"] == 1
    assert target["failed"] == 1
    assert target["success_rate"] == 0.25
    assert target["last_error"] == "HTTP 503"
    assert _parse_ts(target["last_delivered_at"]) == _at(hours=3).replace(tzinfo=UTC)
    assert not any(
        t["source"] == "subscriber_webhook" and t["target_id"] == email_sub_id
        for t in report["targets"]
    )


# --- Window + bounds -----------------------------------------------------------------


async def test_health_window_and_days_bounds(auth_client):
    ep = await _make_endpoint(auth_client)
    await _seed_webhook(ep["id"], attempt=1, status="delivered", group_id="old", when=_at(days=40))

    report30 = (await auth_client.get(HEALTH_URL, params={"days": 30})).json()
    assert _target(report30, "webhook", ep["id"])["attempts"] == 0
    report90 = (await auth_client.get(HEALTH_URL, params={"days": 90})).json()
    t90 = _target(report90, "webhook", ep["id"])
    assert t90["attempts"] == 1
    assert t90["delivered"] == 1
    assert t90["success_rate"] == 1.0

    for bad in (0, 366, -1):
        assert (await auth_client.get(HEALTH_URL, params={"days": bad})).status_code == 422
        assert (await auth_client.get(CSV_URL, params={"days": bad})).status_code == 422
    assert (await auth_client.get(HEALTH_URL, params={"days": "abc"})).status_code == 422
    assert (await auth_client.get(HEALTH_URL, params={"days": 1})).status_code == 200
    assert (await auth_client.get(HEALTH_URL, params={"days": 365})).status_code == 200


# --- CSV export -----------------------------------------------------------------------


async def test_health_csv_shape(auth_client):
    org_id = await _org_id()
    ep = await _make_endpoint(auth_client)
    idle = await _make_endpoint(auth_client, "https://hooks.example.com/idle")
    slack = await _make_channel(auth_client)
    await _seed_webhook(ep["id"], attempt=1, status="delivered", group_id="c1", when=_at(hours=1))
    await _seed_webhook(ep["id"], attempt=1, status="failed", group_id="c2", error="HTTP 400", when=_at(hours=2))
    await _seed_notification(org_id, slack["id"], attempt=1, status="retry_scheduled", group_id="c3", error="HTTP 500", when=_at(minutes=30))

    resp = await auth_client.get(CSV_URL, params={"days": 30})
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("text/csv")
    assert 'filename="delivery-health-test-org-30d.csv"' in resp.headers["content-disposition"]

    rows = list(csv.reader(io.StringIO(resp.text)))
    assert rows[0] == ["delivery_health_report", "Test Org"]
    assert ["window_days", "30"] in rows
    header_idx = next(i for i, r in enumerate(rows) if r[:2] == ["source", "target_id"])
    header = rows[header_idx]
    assert header == [
        "source",
        "target_id",
        "target_label",
        "attempts",
        "delivered",
        "failed",
        "success_rate",
        "last_error",
        "last_delivered_at",
    ]
    data = {tuple(r[:2]): r for r in rows[header_idx + 1 :] if r}
    ep_row = data[("webhook", str(ep["id"]))]
    assert ep_row[3:7] == ["2", "1", "1", "0.50"]
    assert ep_row[7] == "HTTP 400"
    assert ep_row[8]  # last_delivered_at present
    idle_row = data[("webhook", str(idle["id"]))]
    assert idle_row[3:6] == ["0", "0", "0"]
    assert idle_row[6] == ""  # null rate renders empty
    slack_row = data[("notification", str(slack["id"]))]
    assert slack_row[3:6] == ["1", "0", "0"]
    assert slack_row[7] == "HTTP 500"


# --- Dead-letter console ---------------------------------------------------------------


async def test_dead_letter_unified_ordering_sources_and_limit(auth_client):
    org_id = await _org_id()
    # Incident first: creating it must not dispatch to the endpoint/
    # channel seeded below (their rows here are seeded manually).
    incident = await _make_incident(auth_client)
    ep = await _make_endpoint(auth_client)
    slack = await _make_channel(auth_client)
    sub_id = await _subscribe(auth_client, "webhook", "https://hooks.test.io/dead")

    # Webhooks: dead (1h ago), failed (3h ago); delivered/retry excluded.
    await _seed_webhook(ep["id"], attempt=1, status="retry_scheduled", group_id="d1", error="HTTP 500", when=_at(hours=2))
    dead_wh = await _seed_webhook(ep["id"], attempt=2, status="dead", group_id="d1", error="HTTP 500", when=_at(hours=1))
    failed_wh = await _seed_webhook(ep["id"], attempt=1, status="failed", group_id="d2", error="HTTP 400", when=_at(hours=3))
    await _seed_webhook(ep["id"], attempt=1, status="delivered", group_id="d3", when=_at(minutes=5))
    await _seed_webhook(ep["id"], attempt=1, status="retry_scheduled", group_id="d4", error="HTTP 500", when=_at(minutes=1))
    # Notifications: dead orphan newest (30m), failed (2h).
    dead_nt = await _seed_notification(org_id, None, attempt=4, status="dead", group_id="dn1", error="HTTP 503", when=_at(minutes=30))
    failed_nt = await _seed_notification(org_id, slack["id"], attempt=1, status="failed", group_id="dn2", error="HTTP 400", when=_at(hours=2))
    await _seed_notification(org_id, slack["id"], attempt=1, status="delivered", group_id="dn3", when=_at(minutes=2))
    # Subscriber: failed (90m) included; sent/queued excluded.
    failed_sub = await _seed_subscriber_row(sub_id, incident["id"], status="failed", when=_at(minutes=90), attempts=4, error="HTTP 500")
    await _seed_subscriber_row(sub_id, incident["id"], status="sent", when=_at(minutes=10), attempts=1)

    resp = await auth_client.get(DEAD_URL)
    assert resp.status_code == 200, resp.text
    items = resp.json()
    assert [(i["source"], i["delivery_id"]) for i in items] == [
        ("notification", dead_nt),
        ("webhook", dead_wh),
        ("subscriber_webhook", failed_sub),
        ("notification", failed_nt),
        ("webhook", failed_wh),
    ]
    by_key = {(i["source"], i["delivery_id"]): i for i in items}
    wh = by_key[("webhook", dead_wh)]
    assert wh["endpoint_id"] == ep["id"]
    assert wh["channel_id"] is None
    assert wh["status"] == "dead"
    assert wh["attempt"] == 2
    assert wh["error_message"] == "HTTP 500"
    assert wh["event_type"] == "incident.opened"
    nt = by_key[("notification", failed_nt)]
    assert nt["channel_id"] == slack["id"]
    assert nt["endpoint_id"] is None
    orphan = by_key[("notification", dead_nt)]
    assert orphan["channel_id"] is None
    assert orphan["status"] == "dead"
    sub_item = by_key[("subscriber_webhook", failed_sub)]
    assert sub_item["subscriber_id"] == sub_id
    assert sub_item["status"] == "failed"
    assert sub_item["attempt"] == 4
    assert sub_item["error_message"] == "HTTP 500"

    limited = (await auth_client.get(DEAD_URL, params={"limit": 2})).json()
    assert [(i["source"], i["delivery_id"]) for i in limited] == [
        ("notification", dead_nt),
        ("webhook", dead_wh),
    ]
    assert (await auth_client.get(DEAD_URL, params={"limit": 0})).status_code == 422
    assert (await auth_client.get(DEAD_URL, params={"limit": 201})).status_code == 422


# --- RBAC + isolation ------------------------------------------------------------------


async def _make_teammate(auth_client, email: str) -> AsyncClient:
    resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": "member"}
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


async def test_health_member_reads_and_foreign_isolation(auth_client):
    ep = await _make_endpoint(auth_client)
    await _seed_webhook(ep["id"], attempt=1, status="dead", group_id="iso1", error="HTTP 500", when=_at(hours=1))

    member = await _make_teammate(auth_client, "v144-member@test.io")
    try:
        assert (await member.get(HEALTH_URL)).status_code == 200
        assert (await member.get(CSV_URL)).status_code == 200
        assert (await member.get(DEAD_URL)).status_code == 200
    finally:
        await member.aclose()

    other = await _register_extra_client("v144-other@test.io", "V144 Other")
    try:
        report = (await other.get(HEALTH_URL)).json()
        assert report["totals"]["attempts"] == 0
        assert report["totals"]["success_rate"] is None
        assert report["targets"] == []
        assert (await other.get(DEAD_URL)).json() == []
    finally:
        await other.aclose()

    # Anonymous: a fresh client with no Authorization header (the
    # shared `client` fixture object carries auth_client's header).
    anon = AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    )
    try:
        assert (await anon.get(HEALTH_URL)).status_code == 401
        assert (await anon.get(DEAD_URL)).status_code == 401
        assert (await anon.get(CSV_URL)).status_code == 401
    finally:
        await anon.aclose()
