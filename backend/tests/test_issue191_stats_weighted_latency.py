"""Issue #191: GET /monitors/{id}/stats must report a check-count-weighted
avg_latency_ms, not an unweighted mean of per-status averages.

The stats endpoint groups the last-24h CheckResult rows by status, takes SQL
AVG(latency_ms) per group, then combined those per-status averages with
equal weight regardless of group size — so a status with a single
extreme-latency check (typically a ``down`` timeout) could dominate the
reported mean: 100 up checks @ 10 ms plus 1 down check @ 1000 ms reported
505.0 ms instead of the true 19.8 ms. The sibling /metrics endpoint
averages the raw rows (skipping NULL latencies), so the two endpoints
disagreed about the same window.

The fix weights each per-status average by the number of checks in that
group that actually carry a latency (COUNT(latency_ms), which skips NULLs
exactly like SQL AVG), making sum(avg*n)/sum(n) the true overall mean over
non-NULL latencies — identical to /metrics' avg_ms.

Tests below seed uneven per-status counts through the real endpoints and
assert the weighted mean, NULL-latency exclusion, the all-NULL None
fallback, and that the 24h window still excludes old checks.
"""
from datetime import UTC, datetime, timedelta

from app.core.database import AsyncSessionLocal
from app.models import CheckResult

NOW = datetime.now(UTC)


# --- Helpers ---------------------------------------------------------------------
async def _create_monitor(auth_client, name="Stats Target"):
    resp = await auth_client.post(
        "/api/v1/monitors", json={"name": name, "url": "https://example.com"}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _seed_checks(
    monitor_id: int, rows: list[tuple[str, int | None, datetime]]
) -> None:
    """Insert (status, latency_ms, checked_at) rows directly.

    Naive UTC — SQLite strips tz on bind (same pattern as the SLO/region
    tests whose windows depend on these rows).
    """
    async with AsyncSessionLocal() as db:
        db.add_all(
            CheckResult(
                monitor_id=monitor_id,
                region="us-east",
                status=status,
                latency_ms=latency_ms,
                status_code=200 if status == "up" else None,
                checked_at=when.replace(tzinfo=None),
            )
            for status, latency_ms, when in rows
        )
        await db.commit()


# --- Tests -----------------------------------------------------------------------
async def test_stats_avg_latency_weighted_by_check_count(auth_client):
    """The issue's own example: 100 up @ 10 ms + 1 down @ 1000 ms.

    True mean = (100*10 + 1000) / 101 = 19.8 ms. The unweighted mean of the
    two per-status averages reported (10 + 1000) / 2 = 505.0 ms.
    """
    monitor_id = (await _create_monitor(auth_client))["id"]
    rows = [("up", 10, NOW - timedelta(minutes=i)) for i in range(100)]
    rows.append(("down", 1000, NOW - timedelta(minutes=100)))
    await _seed_checks(monitor_id, rows)

    stats = await auth_client.get(f"/api/v1/monitors/{monitor_id}/stats")
    assert stats.status_code == 200, stats.text
    body = stats.json()
    assert body["total_checks"] == 101
    assert body["up_checks"] == 100
    assert body["down_checks"] == 1
    # Weighted mean: 19.8. The unweighted mean of the per-status averages
    # would be 505.0 — a ~25x overstatement on this fixture.
    assert body["avg_latency_ms"] == 19.8
    # The sibling /metrics endpoint averages raw rows (NULL-skipping) and
    # must agree with /stats about the same window (issue #191).
    metrics = await auth_client.get(f"/api/v1/monitors/{monitor_id}/metrics")
    assert metrics.status_code == 200, metrics.text
    assert metrics.json()["overall"]["avg_ms"] == 19.8


async def test_stats_avg_latency_excludes_null_latency_rows(auth_client):
    """NULL latencies must be excluded from both a group's average and its
    weight — matching SQL AVG and /metrics' NULL-skipping.

    up: 3 checks @ 10 ms + 2 checks with NULL latency; down: 1 @ 1000 ms.
    Correct mean over non-NULL latencies = (3*10 + 1000) / 4 = 257.5.
    The old unweighted mean of per-status averages would give
    (10 + 1000) / 2 = 505.0, and weighting by total row count (including
    the NULL-latency rows) would give (10*5 + 1000) / 6 = 175.0.
    """
    monitor_id = (await _create_monitor(auth_client))["id"]
    rows = [
        ("up", 10, NOW - timedelta(minutes=3)),
        ("up", 10, NOW - timedelta(minutes=4)),
        ("up", 10, NOW - timedelta(minutes=5)),
        ("up", None, NOW - timedelta(minutes=6)),
        ("up", None, NOW - timedelta(minutes=7)),
        ("down", 1000, NOW - timedelta(minutes=8)),
    ]
    await _seed_checks(monitor_id, rows)

    stats = await auth_client.get(f"/api/v1/monitors/{monitor_id}/stats")
    assert stats.status_code == 200, stats.text
    body = stats.json()
    assert body["total_checks"] == 6
    assert body["avg_latency_ms"] == 257.5
    metrics = await auth_client.get(f"/api/v1/monitors/{monitor_id}/metrics")
    assert metrics.status_code == 200, metrics.text
    assert metrics.json()["overall"]["avg_ms"] == 257.5


async def test_stats_avg_latency_none_when_all_latencies_null(auth_client):
    """No latency data at all → avg_latency_ms stays None (unchanged)."""
    monitor_id = (await _create_monitor(auth_client))["id"]
    rows = [
        ("up", None, NOW - timedelta(minutes=1)),
        ("down", None, NOW - timedelta(minutes=2)),
    ]
    await _seed_checks(monitor_id, rows)

    stats = await auth_client.get(f"/api/v1/monitors/{monitor_id}/stats")
    assert stats.status_code == 200, stats.text
    body = stats.json()
    assert body["total_checks"] == 2
    assert body["avg_latency_ms"] is None


async def test_stats_avg_latency_window_still_excludes_old_checks(auth_client):
    """The 24h window must keep filtering: a 25h-old extreme check cannot
    distort the mean of the recent window."""
    monitor_id = (await _create_monitor(auth_client))["id"]
    rows = [
        ("up", 10, NOW - timedelta(minutes=5)),
        ("down", 999999, NOW - timedelta(hours=25)),
    ]
    await _seed_checks(monitor_id, rows)

    stats = await auth_client.get(f"/api/v1/monitors/{monitor_id}/stats")
    assert stats.status_code == 200, stats.text
    body = stats.json()
    assert body["total_checks"] == 1
    assert body["avg_latency_ms"] == 10.0
