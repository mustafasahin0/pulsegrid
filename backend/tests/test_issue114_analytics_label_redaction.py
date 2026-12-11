"""Issue #114: Delivery-health analytics labels leak Slack webhook URL and subscriber endpoints.

Held-out test derived from the issue text: GET /analytics/delivery-health
is readable by any org member and returns a target_label per notification
target. For Slack channels, the label must not contain the webhook URL
(a capability secret). Subscriber-webhook targets must not expose the
endpoint URL (which may embed a capability token). The same applies to the
CSV export and dead-letter list.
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
)

NOW = datetime.now(UTC)
HEALTH_URL = "/api/v1/analytics/delivery-health"
CSV_URL = "/api/v1/analytics/delivery-health/export.csv"
DEAD_URL = "/api/v1/analytics/deliveries/dead-letter"

# Secrets that must never appear in any label.
SLACK_WEBHOOK_SECRET = "T00000000/B00000000/XXXXXXXXXXXXXXXXXXXXXXXX"
SLACK_WEBHOOK_URL = f"https://hooks.slack.com/services/{SLACK_WEBHOOK_SECRET}"
SUBSCRIBER_ENDPOINT_TOKEN = "cap_secret_abc123"
SUBSCRIBER_ENDPOINT_URL = f"https://hooks.test.io/notify?token={SUBSCRIBER_ENDPOINT_TOKEN}"


def _at(**kwargs) -> datetime:
    return (NOW - timedelta(**kwargs)).replace(tzinfo=None)


async def _org_id() -> int:
    async with AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == "owner@test.io"))
        member = await db.scalar(
            select(Membership).where(Membership.user_id == user.id)
        )
        return member.org_id


async def _make_slack_channel(auth_client) -> dict:
    """Create a Slack channel with a known webhook URL containing a secret."""
    config = {"webhook_url": SLACK_WEBHOOK_URL}
    resp = await auth_client.post(
        "/api/v1/alert-channels", json={"type": "slack", "config": config}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _make_webhook_subscriber(auth_client) -> int:
    """Create a webhook subscriber with an endpoint URL containing a token."""
    resp = await auth_client.post(
        "/api/v1/public/status/test-org/subscribe",
        json={"channel": "webhook", "endpoint": SUBSCRIBER_ENDPOINT_URL},
    )
    assert resp.status_code in (200, 201), resp.text
    async with AsyncSessionLocal() as db:
        sub = await db.scalar(
            select(StatusSubscriber).where(
                StatusSubscriber.endpoint == SUBSCRIBER_ENDPOINT_URL
            )
        )
        assert sub is not None
        return sub.id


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


async def _seed_notification(org_id, channel_id, *, attempt, status, group_id, error=None, when):
    async with AsyncSessionLocal() as db:
        row = NotificationDelivery(
            org_id=org_id,
            channel_id=channel_id,
            channel_type="slack",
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


async def _seed_subscriber_row(subscriber_id, incident_id, *, status, when, attempts=0, error=None):
    async with AsyncSessionLocal() as db:
        row = SubscriberNotification(
            subscriber_id=subscriber_id,
            incident_id=incident_id,
            event_type="incident.opened",
            status=status,
            attempts=attempts,
            last_error=error,
            created_at=when,
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)
        return row.id


async def test_delivery_health_json_no_secret_in_labels(auth_client):
    """Delivery-health JSON must not leak Slack webhook URL or subscriber endpoint."""
    org_id = await _org_id()
    slack = await _make_slack_channel(auth_client)
    sub_id = await _make_webhook_subscriber(auth_client)
    incident = await _make_incident(auth_client)

    # Seed a notification delivery for the Slack channel.
    await _seed_notification(
        org_id, slack["id"], attempt=1, status="delivered", group_id="g1", when=_at(hours=1)
    )
    # Seed a subscriber notification row.
    await _seed_subscriber_row(
        sub_id, incident["id"], status="sent", when=_at(hours=1), attempts=1
    )

    resp = await auth_client.get(HEALTH_URL, params={"days": 30})
    assert resp.status_code == 200, resp.text
    report = resp.json()

    # Check all target labels for secret leakage.
    for target in report["targets"]:
        label = target.get("target_label", "")
        assert SLACK_WEBHOOK_SECRET not in label, (
            f"Slack webhook URL secret leaked in target_label: {label}"
        )
        assert SLACK_WEBHOOK_URL not in label, (
            f"Full Slack webhook URL leaked in target_label: {label}"
        )
        assert SUBSCRIBER_ENDPOINT_TOKEN not in label, (
            f"Subscriber endpoint token leaked in target_label: {label}"
        )
        assert SUBSCRIBER_ENDPOINT_URL not in label, (
            f"Full subscriber endpoint URL leaked in target_label: {label}"
        )


async def test_delivery_health_csv_no_secret_in_labels(auth_client):
    """CSV export must not leak Slack webhook URL or subscriber endpoint."""
    org_id = await _org_id()
    slack = await _make_slack_channel(auth_client)
    sub_id = await _make_webhook_subscriber(auth_client)
    incident = await _make_incident(auth_client)

    await _seed_notification(
        org_id, slack["id"], attempt=1, status="delivered", group_id="g1", when=_at(hours=1)
    )
    await _seed_subscriber_row(
        sub_id, incident["id"], status="sent", when=_at(hours=1), attempts=1
    )

    resp = await auth_client.get(CSV_URL, params={"days": 30})
    assert resp.status_code == 200, resp.text

    # Check the entire CSV content for secret leakage.
    csv_content = resp.text
    assert SLACK_WEBHOOK_SECRET not in csv_content, (
        "Slack webhook URL secret leaked in CSV export"
    )
    assert SLACK_WEBHOOK_URL not in csv_content, (
        "Full Slack webhook URL leaked in CSV export"
    )
    assert SUBSCRIBER_ENDPOINT_TOKEN not in csv_content, (
        "Subscriber endpoint token leaked in CSV export"
    )
    assert SUBSCRIBER_ENDPOINT_URL not in csv_content, (
        "Full subscriber endpoint URL leaked in CSV export"
    )

    # Also parse and check each target_label column explicitly.
    rows = list(csv.reader(io.StringIO(csv_content)))
    header_idx = next(i for i, r in enumerate(rows) if r[:2] == ["source", "target_id"])
    header = rows[header_idx]
    label_idx = header.index("target_label")
    for row in rows[header_idx + 1 :]:
        if len(row) > label_idx:
            label = row[label_idx]
            assert SLACK_WEBHOOK_SECRET not in label, (
                f"Slack webhook URL secret leaked in CSV target_label: {label}"
            )
            assert SUBSCRIBER_ENDPOINT_TOKEN not in label, (
                f"Subscriber endpoint token leaked in CSV target_label: {label}"
            )


async def test_dead_letter_no_secret_in_labels(auth_client):
    """Dead-letter list must not leak Slack webhook URL or subscriber endpoint."""
    org_id = await _org_id()
    slack = await _make_slack_channel(auth_client)
    sub_id = await _make_webhook_subscriber(auth_client)
    incident = await _make_incident(auth_client)

    # Seed a failed notification for the Slack channel.
    await _seed_notification(
        org_id, slack["id"], attempt=1, status="failed", group_id="g1", error="HTTP 500", when=_at(hours=1)
    )
    # Seed a failed subscriber notification.
    await _seed_subscriber_row(
        sub_id, incident["id"], status="failed", when=_at(hours=1), attempts=4, error="HTTP 500"
    )

    resp = await auth_client.get(DEAD_URL)
    assert resp.status_code == 200, resp.text
    items = resp.json()

    # Check all target labels for secret leakage.
    for item in items:
        label = item.get("target_label") or ""
        assert SLACK_WEBHOOK_SECRET not in label, (
            f"Slack webhook URL secret leaked in dead-letter target_label: {label}"
        )
        assert SLACK_WEBHOOK_URL not in label, (
            f"Full Slack webhook URL leaked in dead-letter target_label: {label}"
        )
        assert SUBSCRIBER_ENDPOINT_TOKEN not in label, (
            f"Subscriber endpoint token leaked in dead-letter target_label: {label}"
        )
        assert SUBSCRIBER_ENDPOINT_URL not in label, (
            f"Full subscriber endpoint URL leaked in dead-letter target_label: {label}"
        )


async def test_member_can_read_delivery_health_without_secrets(auth_client):
    """Any org member can read delivery-health; labels must still be safe."""
    await _make_slack_channel(auth_client)

    # Invite a member.
    resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": "member114@test.io", "role": "member"}
    )
    assert resp.status_code == 201, resp.text
    member_client = AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    )
    accept = await member_client.post(
        "/api/v1/auth/accept-invite",
        json={"token": resp.json()["token"], "password": "memberpass1", "name": "Member"},
    )
    assert accept.status_code == 200, accept.text
    member_client.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"

    try:
        # Member reads delivery-health.
        resp = await member_client.get(HEALTH_URL, params={"days": 30})
        assert resp.status_code == 200, resp.text
        report = resp.json()

        # Even though there may be no targets yet, verify the endpoint works
        # and no secrets are present in the response structure.
        report_str = str(report)
        assert SLACK_WEBHOOK_SECRET not in report_str
        assert SLACK_WEBHOOK_URL not in report_str
    finally:
        await member_client.aclose()
