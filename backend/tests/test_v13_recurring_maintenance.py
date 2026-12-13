"""V13.1 recurring maintenance windows: pure expansion math
(``app.core.maintenance``), the recurrence API (create/patch/delete/preview,
series semantics, validation) and the worker materializer's idempotency +
suppression behavior."""
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app import worker
from app.core.database import AsyncSessionLocal
from app.core.maintenance import (
    as_utc,
    expand_occurrences,
    next_occurrence_at,
    normalize_weekdays,
)
from app.main import app
from app.models import MaintenanceNotice, MaintenanceWindow, Monitor

# --- helpers -------------------------------------------------------------------


async def _register_extra_client(email: str, org_name: str) -> AsyncClient:
    """A second authenticated client (different user/org) for RBAC tests."""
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


async def _create_monitor(client, name="Recurring Target"):
    resp = await client.post(
        "/api/v1/monitors", json={"name": name, "url": "https://example.com"}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_window(client, now: datetime, **overrides):
    payload = {
        "title": "Patch Tuesday",
        "starts_at": (now + timedelta(hours=1)).isoformat(),
        "ends_at": (now + timedelta(hours=3)).isoformat(),
    }
    payload.update(overrides)
    resp = await client.post("/api/v1/maintenance-windows", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _occurrences(window_id: int) -> list[MaintenanceWindow]:
    """Materialized occurrence rows pointing at ``window_id`` (detached)."""
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(MaintenanceWindow).where(
                    MaintenanceWindow.parent_id == window_id
                )
            )
        ).all()
    return [(row.id, row.starts_at, row.recurrence, row.parent_id) for row in rows]


def _naive(value: datetime) -> datetime:
    """SQLite hands back naive UTC datetimes; normalize for comparisons."""
    return value if value.tzinfo is None else value.replace(tzinfo=None)


def _stripped(pairs: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    """expand_occurrences returns aware UTC; tests assert against naive inputs."""
    return [(_naive(s), _naive(e)) for s, e in pairs]


# --- pure expansion: daily -------------------------------------------------------
def test_expand_daily_interval_one():
    start = datetime(2026, 3, 4, 2, 0)  # Wednesday 02:00
    end = start + timedelta(hours=2)
    until = start + timedelta(days=5, hours=1)
    out = expand_occurrences(start, end, "daily", until=until)
    assert [s for s, _ in _stripped(out)] == [start + timedelta(days=d) for d in range(1, 6)]
    # Duration is preserved on every occurrence.
    assert all(e - s == timedelta(hours=2) for s, e in _stripped(out))


def test_expand_daily_interval_three():
    start = datetime(2026, 3, 4, 2, 0)
    end = start + timedelta(hours=1)
    until = start + timedelta(days=10)
    out = expand_occurrences(start, end, "daily", interval=3, until=until)
    assert [s for s, _ in _stripped(out)] == [start + timedelta(days=d) for d in (3, 6, 9)]


def test_expand_respects_limit():
    start = datetime(2026, 3, 4, 2, 0)
    end = start + timedelta(hours=1)
    out = expand_occurrences(
        start, end, "daily", until=start + timedelta(days=30), limit=4
    )
    assert len(out) == 4


def test_expand_after_anchor_bounds_limit_by_window_not_lifetime():
    """Issue #160: the limit counted occurrences from the template's start,
    so a series older than the limit returned only its first N (all past)
    occurrences. Anchored at ``after``, the cap bounds the returned window:
    a 150-day-old daily series still yields the occurrences inside the
    horizon instead of nothing future-ward."""
    now = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    start = now - timedelta(days=150, hours=2)
    end = start + timedelta(hours=2)
    until = now + timedelta(days=5)
    out = expand_occurrences(start, end, "daily", until=until, after=now)
    starts = [s for s, _ in _stripped(out)]
    # k=150 lands exactly on now (skipped: candidate <= after); the next
    # five grid points run up to the until cutoff.
    assert starts == [start + timedelta(days=d) for d in range(151, 156)]
    assert all(s > now for s in starts)


def test_expand_after_anchor_limit_counts_only_post_anchor():
    """The default limit of 100 covers 100 *post-anchor* occurrences even
    though the series produced 400 before the anchor (#160)."""
    now = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    start = now - timedelta(days=400)
    end = start + timedelta(hours=1)
    out = expand_occurrences(
        start, end, "daily", after=now, until=now + timedelta(days=200)
    )
    assert len(out) == 100
    assert all(s > now for s, _ in _stripped(out))


# --- pure expansion: weekly ------------------------------------------------------
def test_expand_weekly_chronological_within_stride_week():
    # Template fires Monday 03:00; the rule also covers Wed + Fri.
    start = datetime(2026, 3, 2, 3, 0)  # Monday
    end = start + timedelta(hours=1)
    until = start + timedelta(days=15)
    out = expand_occurrences(start, end, "weekly", days="mon,wed,fri", until=until)
    starts = [s for s, _ in _stripped(out)]
    # Week 1: Wed (Mar 4), Fri (Mar 6) — Monday itself is the template.
    # Week 2: Mon (Mar 9), Wed (Mar 11), Fri (Mar 13).
    # Week 3: Mon (Mar 16) — inside the 15-day horizon (Mar 17 cutoff).
    assert starts == [
        datetime(2026, 3, 4, 3, 0),
        datetime(2026, 3, 6, 3, 0),
        datetime(2026, 3, 9, 3, 0),
        datetime(2026, 3, 11, 3, 0),
        datetime(2026, 3, 13, 3, 0),
        datetime(2026, 3, 16, 3, 0),
    ]


def test_expand_weekly_interval_two():
    start = datetime(2026, 3, 4, 5, 0)  # Wednesday
    end = start + timedelta(hours=1)
    until = start + timedelta(days=30)
    out = expand_occurrences(start, end, "weekly", interval=2, days="wed", until=until)
    # Biweekly from the template's week: Mar 18, Apr 1 (Mar 11 skipped).
    assert [s for s, _ in _stripped(out)] == [
        datetime(2026, 3, 18, 5, 0),
        datetime(2026, 4, 1, 5, 0),
    ]


def test_normalize_weekdays():
    assert normalize_weekdays("fri, MON ,fri,,bogus") == ("mon", "fri")
    assert normalize_weekdays(None) == ()
    assert normalize_weekdays("sun,sat") == ("sat", "sun")


# --- pure expansion: monthly -----------------------------------------------------
def test_expand_monthly_clamps_day():
    start = datetime(2026, 1, 31, 1, 0)  # 2026 is not a leap year
    end = start + timedelta(minutes=30)
    until = datetime(2026, 6, 1)
    out = expand_occurrences(start, end, "monthly", until=until)
    assert [s for s, _ in _stripped(out)] == [
        datetime(2026, 2, 28, 1, 0),
        datetime(2026, 3, 31, 1, 0),
        datetime(2026, 4, 30, 1, 0),
        datetime(2026, 5, 31, 1, 0),
    ]


def test_expand_monthly_leap_year():
    start = datetime(2028, 1, 31, 0, 0)  # 2028 IS a leap year
    end = start + timedelta(hours=1)
    out = expand_occurrences(start, end, "monthly", until=datetime(2028, 3, 1))
    assert [s for s, _ in _stripped(out)] == [datetime(2028, 2, 29, 0, 0)]


# --- recurrence_until + invalid rules --------------------------------------------
def test_expand_recurrence_until_is_inclusive():
    start = datetime(2026, 3, 4, 2, 0)
    end = start + timedelta(hours=1)
    last = start + timedelta(days=3)
    out = expand_occurrences(
        start, end, "daily", recurrence_until=last, until=start + timedelta(days=30)
    )
    assert [s for s, _ in _stripped(out)] == [start + timedelta(days=d) for d in (1, 2, 3)]


def test_expand_invalid_rules_return_empty():
    start = datetime(2026, 3, 4, 2, 0)
    end = start + timedelta(hours=1)
    assert expand_occurrences(start, end, "none") == []
    assert expand_occurrences(start, end, "hourly") == []
    assert expand_occurrences(start, end, "daily", interval=0) == []
    assert expand_occurrences(start, end, "daily", limit=0) == []
    assert expand_occurrences(end, start, "daily") == []  # ends before starts
    assert expand_occurrences(start, end, "weekly", days=None) == []
    assert expand_occurrences(start, end, "weekly", days="bogus") == []


# --- next_occurrence_at -----------------------------------------------------------
def test_next_occurrence_future_template_is_its_own_start():
    now = datetime(2026, 3, 4, 12, 0)
    start = now + timedelta(days=1)
    assert (
        next_occurrence_at(start, start + timedelta(hours=1), "daily", now=now)
        == as_utc(start)
    )


def test_next_occurrence_past_template_skips_to_first_future():
    now = datetime(2026, 3, 4, 12, 0)
    start = now - timedelta(days=10)
    # Daily occurrences land on the template's time-of-day; the one exactly
    # at ``now`` does not count as future, so the answer is +1 day.
    assert (
        next_occurrence_at(
            start, start + timedelta(hours=1), "daily", now=now
        )
        == as_utc(now + timedelta(days=1))
    )


def test_next_occurrence_none_for_one_off_and_expired():
    now = datetime(2026, 3, 4, 12, 0)
    start = now - timedelta(days=1)
    assert (
        next_occurrence_at(start, start + timedelta(hours=1), "none", now=now) is None
    )
    assert (
        next_occurrence_at(
            start,
            start + timedelta(hours=1),
            "daily",
            # Ends 12h after the (past) template start: no occurrence can
            # land after ``now`` anymore.
            recurrence_until=start + timedelta(hours=12),
            now=now,
        )
        is None
    )


# --- API: create + materialization -------------------------------------------------
async def test_create_recurring_materializes_next_90_days(auth_client):
    now = datetime.now(UTC)
    created = await _create_window(
        auth_client, now, recurrence="daily", recurrence_interval=1
    )
    assert created["recurrence"] == "daily"
    assert created["parent_id"] is None
    assert created["next_occurrence_at"] is not None

    # Default list hides the materialized occurrences.
    listed = await auth_client.get("/api/v1/maintenance-windows")
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    # ...but they exist and are visible with the flag: a daily rule started
    # ~1h from now fills the 90-day horizon with ~89-90 occurrences.
    with_occ = await auth_client.get(
        "/api/v1/maintenance-windows", params={"include_occurrences": "true"}
    )
    rows = with_occ.json()
    children = [r for r in rows if r["parent_id"] == created["id"]]
    assert 88 <= len(children) <= 90
    assert len(rows) == len(children) + 1
    assert all(r["recurrence"] == "none" for r in children)
    starts = sorted(r["starts_at"] for r in children)
    assert starts[0] > created["starts_at"]


async def test_create_recurring_validation(auth_client):
    now = datetime.now(UTC)
    base = {
        "starts_at": (now + timedelta(hours=1)).isoformat(),
        "ends_at": (now + timedelta(hours=3)).isoformat(),
    }
    # Weekly without weekdays is rejected.
    bad = await auth_client.post(
        "/api/v1/maintenance-windows",
        json={"title": "W", "recurrence": "weekly", **base},
    )
    assert bad.status_code == 422
    # Recurrence fields are not allowed on a one-off window.
    bad = await auth_client.post(
        "/api/v1/maintenance-windows",
        json={"title": "N", "recurrence": "none", "recurrence_interval": 5, **base},
    )
    assert bad.status_code == 422
    # recurrence_until must be after starts_at.
    bad = await auth_client.post(
        "/api/v1/maintenance-windows",
        json={
            "title": "U",
            "recurrence": "daily",
            "recurrence_until": now.isoformat(),
            **base,
        },
    )
    assert bad.status_code == 422
    # Interval is capped at 12.
    bad = await auth_client.post(
        "/api/v1/maintenance-windows",
        json={"title": "I", "recurrence": "daily", "recurrence_interval": 13, **base},
    )
    assert bad.status_code == 422
    # Weekday CSV gets normalized on the way in.
    ok = await auth_client.post(
        "/api/v1/maintenance-windows",
        json={
            "title": "OK",
            "recurrence": "weekly",
            "recurrence_days": "FRI, mon ,fri",
            **base,
        },
    )
    assert ok.status_code == 201, ok.text
    assert ok.json()["recurrence_days"] == "mon,fri"


# --- API: preview endpoint ----------------------------------------------------------
async def test_preview_occurrences(auth_client):
    now = datetime.now(UTC)
    created = await _create_window(auth_client, now, recurrence="daily")
    resp = await auth_client.get(
        f"/api/v1/maintenance-windows/{created['id']}/occurrences",
        params={"limit": 5},
    )
    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) == 5
    starts = [r["starts_at"] for r in rows]
    assert starts == sorted(starts)
    assert all(set(r) == {"starts_at", "ends_at"} for r in rows)
    # Every previewed occurrence starts after the template's own start.
    assert starts[0] > created["starts_at"]

    # until caps the preview (template starts ~1h out, so +1d/+2d fit but
    # not +3d inside a 3-day window).
    capped = await auth_client.get(
        f"/api/v1/maintenance-windows/{created['id']}/occurrences",
        params={"until": (now + timedelta(days=3)).isoformat()},
    )
    assert capped.status_code == 200
    assert len(capped.json()) == 2

    # A one-off window previews as empty.
    one_off = await _create_window(auth_client, now, title="Once")
    resp = await auth_client.get(
        f"/api/v1/maintenance-windows/{one_off['id']}/occurrences"
    )
    assert resp.status_code == 200
    assert resp.json() == []

    # until too far ahead / bad limit are rejected.
    far = await auth_client.get(
        f"/api/v1/maintenance-windows/{created['id']}/occurrences",
        params={"until": (now + timedelta(days=400)).isoformat()},
    )
    assert far.status_code == 422
    for bad_limit in (0, 101):
        resp = await auth_client.get(
            f"/api/v1/maintenance-windows/{created['id']}/occurrences",
            params={"limit": bad_limit},
        )
        assert resp.status_code == 422


# --- API: patch (series semantics) ----------------------------------------------------
async def test_patch_series_remakes_occurrences(auth_client):
    now = datetime.now(UTC)
    created = await _create_window(auth_client, now, recurrence="daily")
    resp = await auth_client.patch(
        f"/api/v1/maintenance-windows/{created['id']}",
        json={"recurrence_interval": 3},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["recurrence_interval"] == 3

    children = await _occurrences(created["id"])
    assert children
    starts = sorted(_naive(row[1]) for row in children)
    # The old daily occurrences are gone; the new ones stride 3 days apart.
    gaps = {(starts[i + 1] - starts[i]).days for i in range(len(starts) - 1)}
    assert gaps == {3}
    assert 28 <= len(children) <= 30


async def test_patch_title_only_keeps_occurrences(auth_client):
    now = datetime.now(UTC)
    created = await _create_window(auth_client, now, recurrence="daily")
    before = sorted(_naive(row[1]) for row in await _occurrences(created["id"]))
    resp = await auth_client.patch(
        f"/api/v1/maintenance-windows/{created['id']}", json={"title": "Renamed"}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["title"] == "Renamed"
    after = sorted(_naive(row[1]) for row in await _occurrences(created["id"]))
    assert before == after


async def test_patch_occurrence_row_rejected(auth_client):
    now = datetime.now(UTC)
    created = await _create_window(auth_client, now, recurrence="daily")
    children = await _occurrences(created["id"])
    resp = await auth_client.patch(
        f"/api/v1/maintenance-windows/{children[0][0]}", json={"title": "Nope"}
    )
    assert resp.status_code == 400
    assert "series" in resp.json()["detail"].lower()


async def test_patch_validation(auth_client):
    now = datetime.now(UTC)
    created = await _create_window(auth_client, now, recurrence="daily")
    url = f"/api/v1/maintenance-windows/{created['id']}"
    # ends_at before starts_at.
    bad = await auth_client.patch(
        url,
        json={
            "starts_at": (now + timedelta(hours=3)).isoformat(),
            "ends_at": (now + timedelta(hours=1)).isoformat(),
        },
    )
    assert bad.status_code == 422
    # Switching to weekly without weekdays.
    bad = await auth_client.patch(url, json={"recurrence": "weekly"})
    assert bad.status_code == 422
    # Back to one-off while a recurrence field is still set.
    bad = await auth_client.patch(
        url, json={"recurrence": "none", "recurrence_interval": 5}
    )
    assert bad.status_code == 422


# --- API: delete removes the whole series --------------------------------------------
async def test_delete_series_removes_occurrences(auth_client):
    now = datetime.now(UTC)
    created = await _create_window(auth_client, now, recurrence="daily")
    assert len(await _occurrences(created["id"])) > 0
    resp = await auth_client.delete(f"/api/v1/maintenance-windows/{created['id']}")
    assert resp.status_code == 204
    assert await _occurrences(created["id"]) == []
    listed = await auth_client.get(
        "/api/v1/maintenance-windows", params={"include_occurrences": "true"}
    )
    assert listed.json() == []


# --- API: cross-org isolation ----------------------------------------------------------
async def test_recurring_windows_are_org_scoped(auth_client):
    now = datetime.now(UTC)
    created = await _create_window(auth_client, now, recurrence="daily")
    other = await _register_extra_client("recur-other@test.io", "Recur Other Org")
    try:
        assert (await other.get("/api/v1/maintenance-windows")).json() == []
        assert (
            await other.get(f"/api/v1/maintenance-windows/{created['id']}/occurrences")
        ).status_code == 404
        assert (
            await other.patch(
                f"/api/v1/maintenance-windows/{created['id']}", json={"title": "X"}
            )
        ).status_code == 404
        assert (
            await other.delete(f"/api/v1/maintenance-windows/{created['id']}")
        ).status_code == 404
    finally:
        await other.aclose()


# --- worker materializer ----------------------------------------------------------------
async def test_materialize_is_idempotent(auth_client):
    # A template inserted directly (no API materialization) gets picked up
    # by the worker sweep; a second sweep inserts nothing new.
    now = datetime.now(UTC)
    async with AsyncSessionLocal() as db:
        template = MaintenanceWindow(
            org_id=1,
            title="Sweep template",
            starts_at=now,
            ends_at=now + timedelta(hours=2),
            recurrence="daily",
            recurrence_interval=1,
            created_by=None,
        )
        db.add(template)
        await db.commit()
        template_id = template.id

    async with AsyncSessionLocal() as db:
        first = await worker.materialize_maintenance_occurrences(db, now=now)
    assert first == 90  # +1d .. +90d inside the horizon

    async with AsyncSessionLocal() as db:
        second = await worker.materialize_maintenance_occurrences(db, now=now)
    assert second == 0

    children = await _occurrences(template_id)
    assert len(children) == 90
    assert all(row[2] == "none" and row[3] == template_id for row in children)


async def test_materialize_weekly_only_fires_on_selected_days(auth_client):
    now = datetime.now(UTC)
    async with AsyncSessionLocal() as db:
        template = MaintenanceWindow(
            org_id=1,
            title="Weekly sweep",
            starts_at=now,
            ends_at=now + timedelta(hours=1),
            recurrence="weekly",
            recurrence_interval=1,
            recurrence_days="mon,wed",
            created_by=None,
        )
        db.add(template)
        await db.commit()
        template_id = template.id

    async with AsyncSessionLocal() as db:
        count = await worker.materialize_maintenance_occurrences(db, now=now)
    assert count > 0
    children = await _occurrences(template_id)
    assert len(children) == count
    for _, starts_at, _, _ in children:
        start = _naive(starts_at)
        assert start.strftime("%a").lower() in ("mon", "wed")


async def test_materialized_occurrence_suppresses_monitor_checks(auth_client):
    # A daily template that started 24h ago materializes an occurrence at
    # ~now; the monitor's checks must be suppressed by that occurrence even
    # though the template row itself is long finished.
    monitor = await _create_monitor(auth_client)
    now = datetime.now(UTC)
    async with AsyncSessionLocal() as db:
        template = MaintenanceWindow(
            org_id=1,
            monitor_id=monitor["id"],
            title="Nightly maintenance",
            starts_at=now - timedelta(days=1),
            ends_at=now - timedelta(days=1) + timedelta(hours=2),
            recurrence="daily",
            created_by=None,
        )
        db.add(template)
        await db.commit()

    async with AsyncSessionLocal() as db:
        await worker.materialize_maintenance_occurrences(db, now=now)
        mon = await db.get(Monitor, monitor["id"])
        assert await worker._maintenance_suppresses(db, mon) is True


async def test_materialize_old_daily_template_still_fills_horizon(auth_client):
    """Issue #160: a daily template started >100 days ago exhausted the
    default expansion limit before the fix — every sweep expanded only its
    first 100 (past, already materialized) occurrences, so no future row
    was ever inserted and maintenance silently stopped suppressing checks.
    The sweep must still fill the whole horizon window and suppress."""
    monitor = await _create_monitor(auth_client)
    now = datetime.now(UTC)
    template_start = now - timedelta(days=150)
    async with AsyncSessionLocal() as db:
        template = MaintenanceWindow(
            org_id=1,
            monitor_id=monitor["id"],
            title="Long-running nightly",
            starts_at=template_start,
            ends_at=template_start + timedelta(hours=2),
            recurrence="daily",
            recurrence_interval=1,
            created_by=None,
        )
        db.add(template)
        await db.commit()
        template_id = template.id

    async with AsyncSessionLocal() as db:
        inserted = await worker.materialize_maintenance_occurrences(db, now=now)

    # The occurrence landing exactly on now is in-flight (started before
    # now, still running) and materialized too: now+0d .. now+90d = 91.
    assert inserted == 91
    children = await _occurrences(template_id)
    assert len(children) == 91
    assert all(row[2] == "none" and row[3] == template_id for row in children)
    now_naive = now.replace(tzinfo=None)
    future = sorted(_naive(row[1]) for row in children if _naive(row[1]) >= now_naive)
    assert future == [now_naive + timedelta(days=d) for d in range(91)]

    # A second sweep is idempotent despite the in-flight occurrence being
    # re-emitted on every anchored expansion.
    async with AsyncSessionLocal() as db:
        assert await worker.materialize_maintenance_occurrences(db, now=now) == 0

    # The in-flight occurrence covers the monitor right now — the exact
    # suppression loss #160 described.
    async with AsyncSessionLocal() as db:
        mon = await db.get(Monitor, monitor["id"])
        assert await worker._maintenance_suppresses(db, mon) is True


# --- Issue #131: non-schedule fields propagate to future occurrences -------------------

async def test_patch_notify_subscribers_propagates_to_occurrences(auth_client):
    """Turning notify_subscribers OFF on the template must stop future notice
    planning (#131). Before the fix, the template row was updated but
    materialized occurrences kept the old flag, so the planner still sent
    notices for them."""
    now = datetime.now(UTC)
    created = await _create_window(
        auth_client, now, recurrence="daily", notify_subscribers=True
    )

    # Materialize occurrences.
    async with AsyncSessionLocal() as db:
        await worker.materialize_maintenance_occurrences(db, now=now)

    # Verify occurrences were created with notify_subscribers=True.
    children = await _occurrences(created["id"])
    assert len(children) > 0

    # Check that occurrences have notify_subscribers=True.
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(MaintenanceWindow).where(
                    MaintenanceWindow.parent_id == created["id"],
                    MaintenanceWindow.starts_at > now,
                )
            )
        ).all()
        assert all(row.notify_subscribers is True for row in rows)

    # Patch the template to turn notify_subscribers OFF.
    resp = await auth_client.patch(
        f"/api/v1/maintenance-windows/{created['id']}",
        json={"notify_subscribers": False},
    )
    assert resp.status_code == 200, resp.text

    # Verify the template was updated.
    assert resp.json()["notify_subscribers"] is False

    # Verify future occurrences were updated (the fix).
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(MaintenanceWindow).where(
                    MaintenanceWindow.parent_id == created["id"],
                    MaintenanceWindow.starts_at > now,
                )
            )
        ).all()
        assert all(row.notify_subscribers is False for row in rows)


async def test_patch_is_public_propagates_to_occurrences(auth_client):
    """Turning is_public ON on the template must publish future occurrences
    (#131). Before the fix, the template row was updated but materialized
    occurrences kept is_public=False, so they never appeared in the public
    status payload."""
    now = datetime.now(UTC)
    created = await _create_window(
        auth_client, now, recurrence="daily", is_public=False
    )

    # Materialize occurrences.
    async with AsyncSessionLocal() as db:
        await worker.materialize_maintenance_occurrences(db, now=now)

    # Verify occurrences were created with is_public=False.
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(MaintenanceWindow).where(
                    MaintenanceWindow.parent_id == created["id"],
                    MaintenanceWindow.starts_at > now,
                )
            )
        ).all()
        assert all(row.is_public is False for row in rows)

    # Patch the template to turn is_public ON.
    resp = await auth_client.patch(
        f"/api/v1/maintenance-windows/{created['id']}",
        json={"is_public": True},
    )
    assert resp.status_code == 200, resp.text

    # Verify the template was updated.
    assert resp.json()["is_public"] is True

    # Verify future occurrences were updated (the fix).
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(MaintenanceWindow).where(
                    MaintenanceWindow.parent_id == created["id"],
                    MaintenanceWindow.starts_at > now,
                )
            )
        ).all()
        assert all(row.is_public is True for row in rows)


async def test_patch_title_propagates_to_occurrences(auth_client):
    """Retitling the template must update future occurrences (#131). Before
    the fix, the template row was updated but materialized occurrences kept
    the old title, so notices and calendar events announced the stale name."""
    now = datetime.now(UTC)
    created = await _create_window(auth_client, now, recurrence="daily")

    # Materialize occurrences.
    async with AsyncSessionLocal() as db:
        await worker.materialize_maintenance_occurrences(db, now=now)

    # Patch the template with a new title.
    new_title = "Retitled Maintenance Series"
    resp = await auth_client.patch(
        f"/api/v1/maintenance-windows/{created['id']}",
        json={"title": new_title},
    )
    assert resp.status_code == 200, resp.text

    # Verify the template was updated.
    assert resp.json()["title"] == new_title

    # Verify future occurrences were updated (the fix).
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(MaintenanceWindow).where(
                    MaintenanceWindow.parent_id == created["id"],
                    MaintenanceWindow.starts_at > now,
                )
            )
        ).all()
        assert all(row.title == new_title for row in rows)


async def test_patch_notify_subscribers_on_then_off_propagates_both_directions(auth_client):
    """The fix must work in both directions: turning notify_subscribers ON
    must start planning notices for future occurrences, and turning it OFF
    must stop planning them (#131). A fix that propagates in one direction
    only would silently suppress deliveries."""
    now = datetime.now(UTC)
    # Start with notify_subscribers=False.
    created = await _create_window(
        auth_client, now, recurrence="daily", notify_subscribers=False
    )

    # Materialize occurrences.
    async with AsyncSessionLocal() as db:
        await worker.materialize_maintenance_occurrences(db, now=now)

    # Verify occurrences start with notify_subscribers=False.
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(MaintenanceWindow).where(
                    MaintenanceWindow.parent_id == created["id"],
                    MaintenanceWindow.starts_at > now,
                )
            )
        ).all()
        assert all(row.notify_subscribers is False for row in rows)

    # Turn notify_subscribers ON.
    resp = await auth_client.patch(
        f"/api/v1/maintenance-windows/{created['id']}",
        json={"notify_subscribers": True},
    )
    assert resp.status_code == 200, resp.text

    # Verify occurrences were updated to True (direction 1: off -> on).
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(MaintenanceWindow).where(
                    MaintenanceWindow.parent_id == created["id"],
                    MaintenanceWindow.starts_at > now,
                )
            )
        ).all()
        assert all(row.notify_subscribers is True for row in rows)

    # Turn notify_subscribers OFF again.
    resp = await auth_client.patch(
        f"/api/v1/maintenance-windows/{created['id']}",
        json={"notify_subscribers": False},
    )
    assert resp.status_code == 200, resp.text

    # Verify occurrences were updated to False (direction 2: on -> off).
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(MaintenanceWindow).where(
                    MaintenanceWindow.parent_id == created["id"],
                    MaintenanceWindow.starts_at > now,
                )
            )
        ).all()
        assert all(row.notify_subscribers is False for row in rows)


@pytest.mark.asyncio
async def test_patch_notify_subscribers_propagates_and_replans_notices(
    auth_client: AsyncClient,
):
    """Regression test for #131: PATCHing notify_subscribers propagates to
    future occurrences and replans notices, preserving delivery history.

    This test verifies:
    1. Future occurrences get the new notify_subscribers flag.
    2. Pending notices are deleted when notify_subscribers turns off.
    3. Sent/failed/skipped notices are preserved (delivery history intact).
    4. Pending notices are recreated when notify_subscribers turns back on.
    """
    now = datetime.now(UTC)

    # Create a daily recurring window with notify_subscribers=True.
    created = await _create_window(
        auth_client,
        now,
        recurrence="daily",
        recurrence_interval=1,
        notify_subscribers=True,
    )

    # Materialize occurrences (future ones only).
    async with AsyncSessionLocal() as db:
        await worker.materialize_maintenance_occurrences(db, now=now)

    # Plan notices for the template and future occurrences.
    async with AsyncSessionLocal() as db:
        await worker.plan_maintenance_notices(db, now=now)

    # Verify pending notices exist for the template.
    async with AsyncSessionLocal() as db:
        template_notices = (
            await db.scalars(
                select(MaintenanceNotice).where(
                    MaintenanceNotice.window_id == created["id"],
                    MaintenanceNotice.status == "pending",
                )
            )
        ).all()
        # Window starts ~1h from now, so at least reminder_24h is planned.
        assert len(template_notices) >= 1

    # Mark one notice as sent to simulate delivery history.
    async with AsyncSessionLocal() as db:
        sent_notice = (
            await db.scalars(
                select(MaintenanceNotice).where(
                    MaintenanceNotice.window_id == created["id"],
                    MaintenanceNotice.status == "pending",
                )
            )
        ).first()
        assert sent_notice is not None, "Expected at least one pending notice"
        sent_notice.status = "sent"
        sent_notice.sent_at = now
        await db.commit()
        sent_notice_id = sent_notice.id
        sent_notice_kind = sent_notice.kind

    # Turn notify_subscribers OFF.
    resp = await auth_client.patch(
        f"/api/v1/maintenance-windows/{created['id']}",
        json={"notify_subscribers": False},
    )
    assert resp.status_code == 200, resp.text

    # Verify future occurrences were updated to False.
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(MaintenanceWindow).where(
                    MaintenanceWindow.parent_id == created["id"],
                    MaintenanceWindow.starts_at > now,
                )
            )
        ).all()
        assert all(row.notify_subscribers is False for row in rows)

    # Verify pending notices for the template were deleted.
    async with AsyncSessionLocal() as db:
        remaining_pending = (
            await db.scalars(
                select(MaintenanceNotice).where(
                    MaintenanceNotice.window_id == created["id"],
                    MaintenanceNotice.status == "pending",
                )
            )
        ).all()
        # No pending notices should remain for the template.
        assert len(remaining_pending) == 0

    # Verify the sent notice was preserved (delivery history intact).
    async with AsyncSessionLocal() as db:
        sent_row = (
            await db.scalars(
                select(MaintenanceNotice).where(
                    MaintenanceNotice.id == sent_notice_id,
                    MaintenanceNotice.kind == sent_notice_kind,
                    MaintenanceNotice.status == "sent",
                )
            )
        ).first()
        assert sent_row is not None
        assert sent_row.sent_at is not None

    # Turn notify_subscribers back ON and verify notices are replanned.
    resp = await auth_client.patch(
        f"/api/v1/maintenance-windows/{created['id']}",
        json={"notify_subscribers": True},
    )
    assert resp.status_code == 200, resp.text

    # Verify pending notices are recreated for the template.
    async with AsyncSessionLocal() as db:
        new_pending = (
            await db.scalars(
                select(MaintenanceNotice).where(
                    MaintenanceNotice.window_id == created["id"],
                    MaintenanceNotice.status == "pending",
                )
            )
        ).all()
        # At least one pending notice should be recreated.
        assert len(new_pending) >= 1

    # Verify the sent notice is still preserved.
    async with AsyncSessionLocal() as db:
        sent_row = (
            await db.scalars(
                select(MaintenanceNotice).where(
                    MaintenanceNotice.id == sent_notice_id,
                    MaintenanceNotice.kind == sent_notice_kind,
                    MaintenanceNotice.status == "sent",
                )
            )
        ).first()
        assert sent_row is not None
