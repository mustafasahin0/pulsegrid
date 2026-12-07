"""V4.3 tests: multi-region probes, failure-threshold confirmation, and
p50/p95/p99 latency percentiles.

Covers:
- failure_threshold: an incident only opens after N consecutive failed cycles
- regional check tagging: one CheckResult row per configured region, sharing
  a single cycle stamp
- GET /monitors/{id}/metrics: p50/p95/p99/avg/uptime overall and per region
- schema validation for regions and failure_threshold
- worker aggregation: worst-region status wins for the cycle outcome
"""
import socket
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app import worker
from app.core.database import AsyncSessionLocal
from app.models import CheckResult, Incident, IncidentUpdate, Monitor

NOW = datetime.now(UTC)


# --- Helpers ---------------------------------------------------------------------
async def _create(auth_client, **payload):
    resp = await auth_client.post("/api/v1/monitors", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _open_incidents() -> list[Incident]:
    async with AsyncSessionLocal() as db:
        return list(
            (await db.scalars(select(Incident).where(Incident.status != "resolved"))).all()
        )


async def _closed_port() -> int:
    """A port nothing listens on (bind then close) for deterministic down checks."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    return port


async def _seed_check(
    monitor_id: int, region: str, status: str, latency_ms: int | None, when: datetime
) -> None:
    """Insert a check result directly (naive UTC — SQLite strips tz on bind)."""
    async with AsyncSessionLocal() as db:
        db.add(
            CheckResult(
                monitor_id=monitor_id,
                region=region,
                status=status,
                latency_ms=latency_ms,
                status_code=200 if status == "up" else None,
                checked_at=when.replace(tzinfo=None),
            )
        )
        await db.commit()


# --- Tests -----------------------------------------------------------------------
async def test_failure_threshold_delays_incident(auth_client):
    """Incidents open only after `failure_threshold` consecutive down cycles."""
    created = await _create(
        auth_client,
        name="Threshold",
        url="https://example.com",
        failure_threshold=3,
    )
    monitor_id = created["id"]
    assert created["failure_threshold"] == 3

    async def run_cycle(index: int, status: str):
        """One synthetic cycle at a distinct, past timestamp."""
        when = NOW - timedelta(minutes=10 - index)
        async with AsyncSessionLocal() as db:
            monitor = await db.get(Monitor, monitor_id)
            result = CheckResult(
                monitor_id=monitor_id,
                status=status,
                latency_ms=10,
                error_message="connection refused" if status == "down" else None,
                checked_at=when,
            )
            events = await worker.apply_check_results(db, monitor, [result])
            await db.commit()
            return events

    # Two consecutive down cycles are below the threshold of 3.
    await run_cycle(0, "down")
    await run_cycle(1, "down")
    assert await _open_incidents() == []

    # An up cycle in between resets the consecutive-failure streak.
    await run_cycle(2, "up")
    await run_cycle(3, "down")
    await run_cycle(4, "down")
    assert await _open_incidents() == []

    # The third consecutive down cycle opens the incident.
    events = await run_cycle(5, "down")
    incidents = await _open_incidents()
    assert len(incidents) == 1
    assert incidents[0].title == "Threshold is down"
    assert any(name == "incident.opened" for name, _ in events.webhook_events)

    async with AsyncSessionLocal() as db:
        update = (
            await db.scalars(
                select(IncidentUpdate).where(
                    IncidentUpdate.incident_id == incidents[0].id
                )
            )
        ).first()
    assert update is not None
    assert "confirmed after 3 consecutive failed checks" in update.message

    # Further down cycles do not open duplicate incidents.
    await run_cycle(6, "down")
    assert len(await _open_incidents()) == 1


async def test_check_now_runs_one_check_per_region(auth_client):
    """Every configured region produces its own tagged, persisted CheckResult."""
    port = await _closed_port()
    created = await _create(
        auth_client,
        name="MultiRegion",
        url=f"127.0.0.1:{port}",
        monitor_type="tcp",
        regions=["us-east", "eu-west", "ap-south"],
    )
    assert created["regions"] == ["us-east", "eu-west", "ap-south"]
    assert created["failure_threshold"] == 1

    resp = await auth_client.post(f"/api/v1/monitors/{created['id']}/check-now")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    # Aggregated response: worst region wins; all regions are down here.
    assert body["status"] == "down"
    assert body["monitor_id"] == created["id"]
    assert body["region"] == "us-east"  # ties resolve to the first region

    history = await auth_client.get(f"/api/v1/monitors/{created['id']}/history")
    rows = history.json()
    assert len(rows) == 3
    assert sorted(r["region"] for r in rows) == ["ap-south", "eu-west", "us-east"]
    assert all(r["status"] == "down" for r in rows)
    # All regions share one cycle stamp.
    assert len({r["checked_at"] for r in rows}) == 1

    # Default threshold of 1: the down cycle opens an incident immediately.
    assert len(await _open_incidents()) == 1


async def test_aggregate_worst_region_wins(monkeypatch, auth_client):
    """run_monitor_checks tags one result per region; aggregation takes the worst."""
    created = await _create(
        auth_client,
        name="Agg",
        url="https://example.com",
        regions=["us-east", "eu-west"],
    )
    monitor_id = created["id"]

    calls = {"n": 0}

    async def fake_execute_check(client, monitor):
        # First region down, second up — deterministic under gather.
        calls["n"] += 1
        down = calls["n"] == 1
        return CheckResult(
            monitor_id=monitor.id,
            status="down" if down else "up",
            latency_ms=500 if down else 25,
            error_message="connection refused" if down else None,
            checked_at=NOW,
        )

    monkeypatch.setattr(worker, "execute_check", fake_execute_check)

    async with AsyncSessionLocal() as db:
        monitor = await db.get(Monitor, monitor_id)
        results = await worker.run_monitor_checks(None, monitor)
        assert [r.region for r in results] == ["us-east", "eu-west"]
        # One shared cycle stamp across regions.
        assert len({r.checked_at for r in results}) == 1

        aggregate = worker._aggregate_results(results)
        assert aggregate.status == "down"  # worst status wins
        assert aggregate.latency_ms == 500  # max non-None latency
        assert aggregate.error_message == "connection refused"

        events = await worker.apply_check_results(db, monitor, results)
        await db.commit()
        assert monitor.last_status == "down"

    # Threshold 1: the down aggregate opens an incident immediately.
    assert len(await _open_incidents()) == 1
    assert any(name == "incident.opened" for name, _ in events.webhook_events)


async def test_metrics_percentiles_overall_and_per_region(auth_client):
    """GET /metrics computes p50/p95/p99/avg/uptime overall and per region."""
    created = await _create(auth_client, name="Metrics", url="https://example.com")
    monitor_id = created["id"]

    # us-east: 10 up checks, latencies 10..100 ms.
    for i in range(10):
        await _seed_check(
            monitor_id, "us-east", "up", (i + 1) * 10, NOW - timedelta(minutes=i)
        )
    # eu-west: 3 up checks (200/300/400 ms) + 1 down check (no latency).
    for i, latency in enumerate([200, 300, 400]):
        await _seed_check(
            monitor_id, "eu-west", "up", latency, NOW - timedelta(minutes=i)
        )
    await _seed_check(monitor_id, "eu-west", "down", None, NOW - timedelta(minutes=3))
    # One stale row outside the 7-day window (but inside 30 days).
    await _seed_check(
        monitor_id, "us-east", "up", 999, NOW - timedelta(days=10)
    )

    resp = await auth_client.get(f"/api/v1/monitors/{monitor_id}/metrics?days=7")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["monitor_id"] == monitor_id
    assert body["days"] == 7

    overall = body["overall"]
    assert overall["total_checks"] == 14
    # Sorted latencies: 10..100, 200, 300, 400 (n=13).
    assert overall["p50_ms"] == 70.0  # rank ceil(0.5 * 13) = 7
    assert overall["p95_ms"] == 400.0  # rank ceil(0.95 * 13) = 13
    assert overall["p99_ms"] == 400.0
    assert overall["avg_ms"] == 111.54  # 1450 / 13
    assert overall["uptime_pct"] == 92.86  # 13 of 14 up/degraded

    regions = body["regions"]
    assert sorted(regions) == ["eu-west", "us-east"]
    us_east = regions["us-east"]
    assert us_east["total_checks"] == 10
    assert us_east["p50_ms"] == 50.0
    assert us_east["p95_ms"] == 100.0
    assert us_east["p99_ms"] == 100.0
    assert us_east["avg_ms"] == 55.0
    assert us_east["uptime_pct"] == 100.0
    eu_west = regions["eu-west"]
    assert eu_west["total_checks"] == 4
    assert eu_west["p50_ms"] == 300.0
    assert eu_west["p95_ms"] == 400.0
    assert eu_west["p99_ms"] == 400.0
    assert eu_west["avg_ms"] == 300.0
    assert eu_west["uptime_pct"] == 75.0  # 3 of 4 up

    # days=30 includes the stale row.
    resp = await auth_client.get(f"/api/v1/monitors/{monitor_id}/metrics?days=30")
    body = resp.json()
    assert body["overall"]["total_checks"] == 15
    assert body["overall"]["p99_ms"] == 999.0
    assert body["regions"]["us-east"]["total_checks"] == 11


async def test_regions_and_threshold_validation(auth_client):
    """regions / failure_threshold are validated on create and update."""
    # Unknown region -> 422.
    resp = await auth_client.post(
        "/api/v1/monitors",
        json={"name": "Bad", "url": "https://example.com", "regions": ["moon"]},
    )
    assert resp.status_code == 422

    # Empty region list -> 422.
    resp = await auth_client.post(
        "/api/v1/monitors",
        json={"name": "Bad", "url": "https://example.com", "regions": []},
    )
    assert resp.status_code == 422

    # failure_threshold must be >= 1.
    resp = await auth_client.post(
        "/api/v1/monitors",
        json={"name": "Bad", "url": "https://example.com", "failure_threshold": 0},
    )
    assert resp.status_code == 422

    # Defaults: us-east only, threshold 1.
    created = await _create(auth_client, name="Defaults", url="https://example.com")
    assert created["regions"] == ["us-east"]
    assert created["failure_threshold"] == 1

    # Duplicates are deduped, order preserved.
    created = await _create(
        auth_client,
        name="Dedupe",
        url="https://example.com",
        regions=["eu-west", "us-east", "eu-west"],
    )
    assert created["regions"] == ["eu-west", "us-east"]

    # PATCH updates regions and threshold.
    resp = await auth_client.patch(
        f"/api/v1/monitors/{created['id']}",
        json={"regions": ["ap-south"], "failure_threshold": 5},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["regions"] == ["ap-south"]
    assert resp.json()["failure_threshold"] == 5

    # PATCH with an unknown region / empty list / null threshold -> 422.
    for bad in [{"regions": ["mars"]}, {"regions": []}, {"failure_threshold": None}]:
        resp = await auth_client.patch(f"/api/v1/monitors/{created['id']}", json=bad)
        assert resp.status_code == 422, bad
