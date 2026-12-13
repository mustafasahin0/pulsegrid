"""Issue #175 regression tests: SLA / scheduled uptime report totals count
heartbeat incidents.

A heartbeat incident carries ``heartbeat_id`` and a NULL ``monitor_id`` (the
``Incident`` model documents "exactly one of monitor_id / heartbeat_id is
set"), so the ``GROUP BY Incident.monitor_id`` bucket it lands in is never
read by a per-monitor row. Both the V3.4 SLA export
(``app/api/v1/reports.py``) and the scheduled ``uptime_summary`` digest
(``app/core/reports.py``) derived ``summary.total_incidents`` by summing
those per-monitor rows, so a heartbeat-only window reported ``0`` while the
``incident_digest`` for the same org and period reported ``1``.

The incidents here are opened through the real worker path
(``worker.check_heartbeats``) instead of being hand-seeded, so the rows have
exactly the production shape: ``monitor_id is None``, ``heartbeat_id`` set.
"""
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app import worker
from app.core.database import AsyncSessionLocal
from app.models import Heartbeat, Incident


# --- Helpers ---------------------------------------------------------------------
async def _create_monitor(client, name: str = "Website"):
    resp = await client.post(
        "/api/v1/monitors",
        json={"name": name, "url": "https://example.com", "monitor_type": "http"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_heartbeat(client, name: str = "Nightly backup"):
    resp = await client.post("/api/v1/heartbeats", json={"name": name})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _expire_heartbeat(client, heartbeat_id: int) -> Incident:
    """Push the heartbeat past its check-in window and let the worker flag it.

    Returns the incident row the worker opened (read back in a fresh session —
    ``check_heartbeats`` commits), asserting it has the production heartbeat
    shape: no monitor, just a ``heartbeat_id``.
    """
    async with AsyncSessionLocal() as db:
        hb = await db.get(Heartbeat, heartbeat_id)
        assert hb is not None
        # Default interval 3600s + 60s grace: two hours back is overdue.
        hb.last_ping_at = (datetime.now(UTC) - timedelta(hours=2)).replace(tzinfo=None)
        await db.commit()

    async with AsyncSessionLocal() as db:
        await worker.check_heartbeats(db)

    async with AsyncSessionLocal() as db:
        incident = await db.scalar(
            select(Incident).where(Incident.heartbeat_id == heartbeat_id)
        )
    assert incident is not None, "worker did not open a heartbeat incident"
    # The whole point of the issue: heartbeat incidents have no monitor_id, so
    # no per-monitor report row can ever pick them up.
    assert incident.monitor_id is None
    return incident


async def _create_report(
    client, name: str, report_type: str = "uptime_summary", cadence: str = "daily"
):
    resp = await client.post(
        "/api/v1/scheduled-reports",
        json={
            "name": name,
            "cadence": cadence,
            "report_type": report_type,
            "recipients": [],
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _run_digest(client, report_id: int) -> dict:
    """Run a scheduled report and return its digest payload."""
    resp = await client.post(f"/api/v1/scheduled-reports/{report_id}/run")
    assert resp.status_code == 200, resp.text
    return resp.json()["summary"]


async def _sla_json(client, days: int = 30) -> dict:
    resp = await client.get(
        "/api/v1/reports/sla", params={"days": days, "format": "json"}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


# --- SLA export --------------------------------------------------------------------
async def test_sla_total_counts_heartbeat_incident(auth_client):
    """A heartbeat-only incident window reaches the SLA summary total.

    Before the fix the total was the sum of the per-monitor rows, which cannot
    see a NULL ``monitor_id`` bucket, so this reported 0.
    """
    monitor = await _create_monitor(auth_client, "SLA Target")
    hb = await _create_heartbeat(auth_client, "Nightly backup")
    await _expire_heartbeat(auth_client, hb["id"])

    report = await _sla_json(auth_client)
    assert report["summary"]["total_incidents"] == 1
    # Per-monitor rows stay monitor-scoped: the heartbeat is not this
    # monitor's incident.
    row = next(m for m in report["monitors"] if m["monitor_id"] == monitor["id"])
    assert row["incident_count"] == 0


async def test_sla_csv_summary_row_counts_heartbeat_incident(auth_client):
    """The CSV download carries the same corrected total as the JSON export."""
    await _create_monitor(auth_client, "SLA Target")
    hb = await _create_heartbeat(auth_client, "Nightly backup")
    await _expire_heartbeat(auth_client, hb["id"])

    resp = await auth_client.get(
        "/api/v1/reports/sla", params={"days": 30, "format": "csv"}
    )
    assert resp.status_code == 200, resp.text
    lines = resp.text.strip().splitlines()
    assert lines[0] == (
        "monitor_id,name,total_checks,uptime_percent,downtime_minutes,incident_count"
    )
    summary_row = next(line for line in lines if line.startswith("summary,"))
    # Last column of the summary row is total_incidents.
    assert summary_row.split(",")[-1] == "1"


async def test_sla_total_counts_heartbeat_incident_without_any_monitor(
    auth_client,
):
    """An org with no monitors has no per-monitor rows to sum at all.

    The incident queries used to sit behind ``if monitors:``, so this org's
    heartbeat incident was invisible to the total on both axes.
    """
    hb = await _create_heartbeat(auth_client, "Nightly backup")
    await _expire_heartbeat(auth_client, hb["id"])

    report = await _sla_json(auth_client)
    assert report["monitors"] == []
    assert report["summary"]["monitor_count"] == 0
    assert report["summary"]["total_incidents"] == 1


async def test_sla_counts_monitor_and_heartbeat_incidents_together(auth_client):
    """Both incident kinds are counted, and the per-monitor row is unchanged."""
    monitor = await _create_monitor(auth_client, "API")
    inc = await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor["id"], "title": "API down", "severity": "major"},
    )
    assert inc.status_code == 201, inc.text
    hb = await _create_heartbeat(auth_client, "ETL run")
    await _expire_heartbeat(auth_client, hb["id"])

    report = await _sla_json(auth_client)
    row = next(m for m in report["monitors"] if m["monitor_id"] == monitor["id"])
    assert row["incident_count"] == 1
    assert report["summary"]["total_incidents"] == 2


# --- Scheduled uptime_summary digest ------------------------------------------------
async def test_uptime_summary_total_counts_heartbeat_incident(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    hb = await _create_heartbeat(auth_client, "ETL run")
    await _expire_heartbeat(auth_client, hb["id"])

    report = await _create_report(auth_client, "Daily uptime")
    digest = await _run_digest(auth_client, report["id"])
    assert digest["summary"]["total_incidents"] == 1
    # Per-monitor rows stay monitor-scoped.
    assert digest["monitors"][0]["monitor_id"] == monitor["id"]
    assert digest["monitors"][0]["incident_count"] == 0


async def test_uptime_summary_total_counts_heartbeat_incident_without_any_monitor(
    auth_client,
):
    hb = await _create_heartbeat(auth_client, "Nightly backup")
    await _expire_heartbeat(auth_client, hb["id"])

    report = await _create_report(auth_client, "Daily uptime")
    digest = await _run_digest(auth_client, report["id"])
    assert digest["monitors"] == []
    assert digest["summary"]["monitor_count"] == 0
    assert digest["summary"]["total_incidents"] == 1


async def test_uptime_summary_and_incident_digest_agree(auth_client):
    """The issue's acceptance criterion: same org, same period, same total.

    With only a heartbeat incident in the window the SLA/uptime summaries used
    to report 0 while ``incident_digest`` reported 1.
    """
    await _create_monitor(auth_client, "API")
    hb = await _create_heartbeat(auth_client, "Nightly backup")
    await _expire_heartbeat(auth_client, hb["id"])

    uptime_report = await _create_report(auth_client, "Uptime", "uptime_summary")
    uptime_digest = await _run_digest(auth_client, uptime_report["id"])
    uptime_total = uptime_digest["summary"]["total_incidents"]

    digest_report = await _create_report(auth_client, "Digest", "incident_digest")
    digest_payload = await _run_digest(auth_client, digest_report["id"])
    digest_total = digest_payload["summary"]["total_incidents"]

    assert uptime_total == 1
    assert digest_total == 1
    assert uptime_total == digest_total


async def test_uptime_summary_counts_monitor_and_heartbeat_incidents(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    inc = await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor["id"], "title": "API down", "severity": "major"},
    )
    assert inc.status_code == 201, inc.text
    hb = await _create_heartbeat(auth_client, "ETL run")
    await _expire_heartbeat(auth_client, hb["id"])

    report = await _create_report(auth_client, "Daily uptime")
    digest = await _run_digest(auth_client, report["id"])
    assert digest["monitors"][0]["incident_count"] == 1
    assert digest["summary"]["total_incidents"] == 2


async def test_uptime_summary_total_ignores_incidents_outside_window(auth_client):
    """The org-wide count is still windowed — an old incident must not leak in."""
    await _create_monitor(auth_client, "API")
    hb = await _create_heartbeat(auth_client, "Nightly backup")
    incident = await _expire_heartbeat(auth_client, hb["id"])

    # Push the heartbeat incident outside the daily (1-day) cadence window.
    async with AsyncSessionLocal() as db:
        row = await db.get(Incident, incident.id)
        assert row is not None
        row.started_at = (datetime.now(UTC) - timedelta(days=5)).replace(tzinfo=None)
        await db.commit()

    report = await _create_report(auth_client, "Daily uptime", cadence="daily")
    digest = await _run_digest(auth_client, report["id"])
    assert digest["summary"]["total_incidents"] == 0

    # ...but a monthly report (30-day window) still sees it.
    monthly = await _create_report(
        auth_client, "Monthly uptime", cadence="monthly"
    )
    monthly_digest = await _run_digest(auth_client, monthly["id"])
    assert monthly_digest["summary"]["total_incidents"] == 1


async def test_sla_total_ignores_incidents_outside_window(auth_client):
    """Same windowing guarantee for the SLA export's ``days`` parameter."""
    await _create_monitor(auth_client, "API")
    hb = await _create_heartbeat(auth_client, "Nightly backup")
    incident = await _expire_heartbeat(auth_client, hb["id"])

    async with AsyncSessionLocal() as db:
        row = await db.get(Incident, incident.id)
        assert row is not None
        row.started_at = (datetime.now(UTC) - timedelta(days=45)).replace(tzinfo=None)
        await db.commit()

    # 30-day window: outside.
    assert (await _sla_json(auth_client, days=30))["summary"]["total_incidents"] == 0
    # 60-day window: inside.
    assert (await _sla_json(auth_client, days=60))["summary"]["total_incidents"] == 1
