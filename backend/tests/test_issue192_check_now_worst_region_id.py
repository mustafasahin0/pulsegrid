"""Issue #192: the check-now response must carry the WORST region's persisted
row id, not the first region's.

POST /monitors/{id}/check-now returns the aggregated worst-region outcome
(worst status wins, max latency across regions) via ``_aggregate_results``,
but used to stamp it with ``results[0].id`` — the FIRST region's history
row. When the first region was not the worst, the returned ``id`` pointed
at a row whose region/status/latency contradicted the response body, so
clients correlating the returned id with /history saw contradictory data.

Covers:
- second region worst: the response id resolves to that region's own row
- first region worst: unchanged (the id stays the first row's)
- single-region monitor: unchanged (the id is the only row's)
"""
from datetime import UTC, datetime

from app import worker
from app.models import CheckResult


async def _create(auth_client, **payload):
    resp = await auth_client.post("/api/v1/monitors", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _fake_execute_check(canned_results):
    """Build an ``execute_check`` stub returning canned results in call order.

    ``run_monitor_checks`` gathers the per-region coroutines in region
    order, so call N corresponds to region N — the same determinism the
    V4.3 aggregation tests in ``test_regions_percentiles`` rely on.
    """
    calls = {"n": 0}

    async def fake_execute_check(client, monitor):
        canned = canned_results[calls["n"]]
        calls["n"] += 1
        return CheckResult(monitor_id=monitor.id, checked_at=datetime.now(UTC), **canned)

    return fake_execute_check


UP = {"status": "up", "latency_ms": 25, "status_code": 200, "error_message": None}
DOWN = {
    "status": "down",
    "latency_ms": 500,
    "status_code": None,
    "error_message": "connection refused",
}


async def test_check_now_returns_worst_region_row_id(monkeypatch, auth_client):
    """Second region worst: the response id must be THAT region's own row."""
    created = await _create(
        auth_client,
        name="WorstNotFirst",
        url="https://example.com",
        regions=["us-east", "eu-west"],
    )
    monitor_id = created["id"]

    # us-east up, eu-west down — the worst region is NOT the first.
    monkeypatch.setattr(worker, "execute_check", _fake_execute_check([UP, DOWN]))

    resp = await auth_client.post(f"/api/v1/monitors/{monitor_id}/check-now")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "down"
    assert body["region"] == "eu-west"  # worst region wins, not the first

    history = (
        await auth_client.get(f"/api/v1/monitors/{monitor_id}/history")
    ).json()
    assert len(history) == 2
    by_region = {row["region"]: row for row in history}

    # The response id must be the worst region's own persisted row...
    assert body["id"] == by_region["eu-west"]["id"]
    # ...not the first region's row, which is what the pre-fix code
    # borrowed (results[0].id) and which contradicted the response body.
    assert body["id"] != by_region["us-east"]["id"]

    # The row the id resolves to must carry the fields the body describes.
    row = next(r for r in history if r["id"] == body["id"])
    assert row["region"] == body["region"]
    assert row["status"] == body["status"]
    assert row["latency_ms"] == body["latency_ms"]
    assert row["error_message"] == body["error_message"]


async def test_check_now_first_region_worst_id_unchanged(monkeypatch, auth_client):
    """First region worst: the id stays the first region's row (no overcorrection)."""
    created = await _create(
        auth_client,
        name="WorstFirst",
        url="https://example.com",
        regions=["us-east", "eu-west"],
    )
    monitor_id = created["id"]

    monkeypatch.setattr(worker, "execute_check", _fake_execute_check([DOWN, UP]))

    resp = await auth_client.post(f"/api/v1/monitors/{monitor_id}/check-now")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "down"
    assert body["region"] == "us-east"

    history = (
        await auth_client.get(f"/api/v1/monitors/{monitor_id}/history")
    ).json()
    by_region = {row["region"]: row for row in history}
    assert body["id"] == by_region["us-east"]["id"]


async def test_check_now_single_region_id_is_its_row(monkeypatch, auth_client):
    """Single-region monitor: the aggregated id is that one row's id."""
    created = await _create(
        auth_client, name="SingleRegion", url="https://example.com"
    )
    monitor_id = created["id"]

    degraded = {
        "status": "degraded",
        "latency_ms": 900,
        "status_code": 200,
        "error_message": None,
    }
    monkeypatch.setattr(worker, "execute_check", _fake_execute_check([degraded]))

    resp = await auth_client.post(f"/api/v1/monitors/{monitor_id}/check-now")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "degraded"

    history = (
        await auth_client.get(f"/api/v1/monitors/{monitor_id}/history")
    ).json()
    assert len(history) == 1
    assert body["id"] == history[0]["id"]
