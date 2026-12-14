"""Issue #363 regression tests: the open-events count survives the page cap.

The issue body describes the failure precisely: the anomalies dashboard
derives its open-events badge from the loaded page
(``events.filter((e) => e.status === "open").length``), so the badge counts
only the newest 50 rows. An org whose unacknowledged events aged out of the
newest 50 sees a false all-clear (badge = 0) while anomalies sit
unacknowledged — and with no pagination control there is no way to page to
them, hence no way to acknowledge them from the UI.

Repro from the issue: 60 events seeded, the 10 OLDEST ``status="open"``,
the 50 newest acknowledged. The default request's page (newest 50) contains
zero open rows, so a page-length badge computes 0 while 10 events are truly
open.

The fix wraps the list in an ``AnomalyEventListResponse`` envelope
(``items`` / ``total`` / ``limit`` / ``offset``), mirroring
``AuditLogListResponse`` and the #364/#350 config-snapshot precedent, so the
client can badge the org's true open count (the ``status=open`` request's
``total``) and page to events past the first page.

Assertions are derived from the ISSUE BODY, not from the implementation.
The load-bearing guard is: the ``total`` of a ``status=open`` request must
equal the org's true open count even when no open row appears on the
returned page. This fails on the pre-fix head (bare list, no total at all)
and passes post-fix.
"""
from datetime import UTC, datetime, timedelta

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import AnomalyEvent, AnomalyRule, Monitor, Organization

BASE = "/api/v1/anomalies/events"

#: The issue's repro shape: 60 events, the 10 oldest open, 50 newest acked.
SEED_COUNT = 60
OPEN_COUNT = 10
DEFAULT_LIMIT = 50

#: Distinct timestamps so ordering is deterministic independent of id tie-break.
BASE_TIME = datetime(2026, 12, 14, 12, 0, 0, tzinfo=UTC)


async def _org_id(name: str) -> int:
    async with AsyncSessionLocal() as db:
        return (
            await db.scalars(select(Organization.id).where(Organization.name == name))
        ).one()


async def _seed_monitor_rule(org_id: int) -> tuple[int, int]:
    """Create one monitor + one anomaly rule for the org (FK targets)."""
    async with AsyncSessionLocal() as db:
        monitor = Monitor(
            org_id=org_id,
            name="latency-probe-363",
            url="https://api.test.io/health",
            method="GET",
            interval_seconds=60,
            timeout_ms=5000,
            expected_status=200,
        )
        db.add(monitor)
        await db.flush()
        rule = AnomalyRule(
            org_id=org_id,
            monitor_id=monitor.id,
            metric="latency_ms",
            z_score_threshold=2.0,
            baseline_window_hours=24,
            is_active=True,
        )
        db.add(rule)
        await db.flush()
        monitor_id, rule_id = monitor.id, rule.id
        await db.commit()
    return monitor_id, rule_id


async def _seed_issue_repro_events(org_id: int, monitor_id: int, rule_id: int) -> None:
    """Seed the issue's exact shape: the 10 OLDEST events open, newest 50 acked.

    Ordering is ``detected_at`` desc, so the default page (newest 50) holds
    only acknowledged rows — exactly the state that made the page-length
    badge read 0 while 10 events were truly open.
    """
    async with AsyncSessionLocal() as db:
        rows = [
            AnomalyEvent(
                org_id=org_id,
                rule_id=rule_id,
                monitor_id=monitor_id,
                observed_value=100.0 + index,
                baseline_mean=50.0,
                baseline_stddev=10.0,
                z_score=2.5 + (index * 0.01),
                status="open" if index < OPEN_COUNT else "acknowledged",
                detected_at=BASE_TIME + timedelta(minutes=index),
            )
            for index in range(SEED_COUNT)
        ]
        db.add_all(rows)
        await db.commit()


# --- The issue's repro: the badge count survives the page cap -------------------


async def test_open_total_survives_beyond_the_newest_page(auth_client):
    """The issue's exact failure: open events aged out of the newest page.

    60 events, the 10 oldest open, the 50 newest acknowledged. The default
    page (newest 50) contains zero open rows, so the old page-length badge
    computed 0. The ``status=open`` request's ``total`` must still be 10 —
    the org's true open count — and a ``limit=1`` page still reports it.
    """
    org_id = await _org_id("Test Org")
    monitor_id, rule_id = await _seed_monitor_rule(org_id)
    await _seed_issue_repro_events(org_id, monitor_id, rule_id)

    # The default page: newest 50, all acknowledged — the state that made
    # the old badge read 0.
    default_page = await auth_client.get(BASE)
    assert default_page.status_code == 200, default_page.text
    body = default_page.json()
    assert len(body["items"]) == DEFAULT_LIMIT
    assert not any(e["status"] == "open" for e in body["items"]), (
        "seed broken: the newest page should hold only acknowledged rows"
    )

    # The badge's dedicated request: the true open count, not the page length.
    badge = await auth_client.get(BASE, params={"status": "open", "limit": 1})
    assert badge.status_code == 200, badge.text
    badge_body = badge.json()
    assert badge_body["total"] == OPEN_COUNT, (
        f"total={badge_body['total']} must equal the org's true open count "
        f"({OPEN_COUNT}) even though the newest page holds none"
    )
    # The page itself is bounded — the total is what carries the count.
    assert len(badge_body["items"]) == 1


async def test_envelope_shape_and_echoed_parameters(auth_client):
    """The envelope carries items/total/limit/offset and echoes the request."""
    org_id = await _org_id("Test Org")
    monitor_id, rule_id = await _seed_monitor_rule(org_id)
    await _seed_issue_repro_events(org_id, monitor_id, rule_id)

    resp = await auth_client.get(BASE, params={"limit": 10, "offset": 20})
    assert resp.status_code == 200, resp.text
    body = resp.json()

    assert "items" in body, f"response is not an envelope: {list(body.keys())}"
    assert "total" in body
    assert "limit" in body
    assert "offset" in body
    assert body["limit"] == 10
    assert body["offset"] == 20
    # True org-wide count, not the page length.
    assert body["total"] == SEED_COUNT
    assert len(body["items"]) == 10


async def test_total_reflects_status_and_monitor_filters(auth_client):
    """``total`` counts the filtered set, so filtered views stay truthful."""
    org_id = await _org_id("Test Org")
    monitor_id, rule_id = await _seed_monitor_rule(org_id)
    await _seed_issue_repro_events(org_id, monitor_id, rule_id)

    open_page = await auth_client.get(BASE, params={"status": "open"})
    assert open_page.status_code == 200
    assert open_page.json()["total"] == OPEN_COUNT
    assert len(open_page.json()["items"]) == OPEN_COUNT

    acked_page = await auth_client.get(BASE, params={"status": "acknowledged"})
    assert acked_page.status_code == 200
    assert acked_page.json()["total"] == SEED_COUNT - OPEN_COUNT

    monitor_page = await auth_client.get(BASE, params={"monitor_id": monitor_id})
    assert monitor_page.status_code == 200
    assert monitor_page.json()["total"] == SEED_COUNT


async def test_total_is_stable_across_pages_and_pages_are_disjoint(auth_client):
    """Paging to the oldest events keeps the same total; pages do not overlap."""
    org_id = await _org_id("Test Org")
    monitor_id, rule_id = await _seed_monitor_rule(org_id)
    await _seed_issue_repro_events(org_id, monitor_id, rule_id)

    first = await auth_client.get(BASE, params={"limit": 25, "offset": 0})
    second = await auth_client.get(BASE, params={"limit": 25, "offset": 25})
    third = await auth_client.get(BASE, params={"limit": 25, "offset": 50})
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert third.status_code == 200, third.text

    first_body = first.json()
    second_body = second.json()
    third_body = third.json()
    assert first_body["total"] == SEED_COUNT
    assert second_body["total"] == SEED_COUNT
    assert third_body["total"] == SEED_COUNT

    # The oldest page reaches the open events the default page cannot see.
    oldest_ids = {e["id"] for e in third_body["items"]}
    open_page = await auth_client.get(BASE, params={"status": "open"})
    open_ids = {e["id"] for e in open_page.json()["items"]}
    assert open_ids <= oldest_ids, (
        "the open events must be reachable by paging to the oldest page"
    )

    all_ids = (
        [e["id"] for e in first_body["items"]]
        + [e["id"] for e in second_body["items"]]
        + [e["id"] for e in third_body["items"]]
    )
    assert len(all_ids) == SEED_COUNT
    assert len(set(all_ids)) == SEED_COUNT


async def test_total_is_scoped_to_the_callers_org(auth_client):
    """A foreign org's total counts only its own events — never ours."""
    org_id = await _org_id("Test Org")
    monitor_id, rule_id = await _seed_monitor_rule(org_id)
    await _seed_issue_repro_events(org_id, monitor_id, rule_id)

    foreign = AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    )
    resp = await foreign.post(
        "/api/v1/auth/register",
        json={
            "email": "other363@test.io",
            "password": "supersecret1",
            "full_name": "Other Owner",
            "org_name": "Other Org 363",
        },
    )
    assert resp.status_code == 201, resp.text
    foreign.headers["Authorization"] = f"Bearer {resp.json()['access_token']}"

    body = (await foreign.get(BASE)).json()
    assert body["total"] == 0
    assert body["items"] == []
    badge = (await foreign.get(BASE, params={"status": "open"})).json()
    assert badge["total"] == 0
