"""V7.4 tests: scheduled reports & executive digests.

Covers:
- Report CRUD: create 201 (defaults: is_active true, recipients parsed,
  last_sent_at None), list ordering, get, patch (name / is_active /
  recipients) + explicit-null 422, delete 204 + 404s, audit trail
  (scheduled_report.create/update/delete)
- Validation: bad cadence / report_type / recipient email / empty name
  422; RBAC: member 403 on mutations but 200 on reads, anonymous 401
- Org isolation: fresh org sees [], cross-org 404s on every endpoint
- Run endpoint: uptime_summary digest math (uptime / downtime / incident
  counts), report_runs row + last_sent_at stamping, runs listing
  (newest first, second run appends), audit trail (scheduled_report.run)
- Digest content per report type: slo_compliance (met flags + compliance
  rate) and incident_digest (rows + by_severity / resolved / open)
"""
import json
from datetime import UTC, datetime, timedelta

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import (
    AuditLog,
    CheckResult,
    Incident,
    Organization,
    ReportRun,
    ScheduledReport,
)


# --- Helpers ---------------------------------------------------------------------
async def _create_monitor(auth_client, name: str = "Website"):
    resp = await auth_client.post(
        "/api/v1/monitors",
        json={"name": name, "url": "https://example.com", "monitor_type": "http"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_incident(auth_client, monitor_id: int, title: str, severity: str):
    resp = await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor_id, "title": title, "severity": severity},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_report(
    auth_client,
    name: str = "Daily uptime",
    cadence: str = "daily",
    report_type: str = "uptime_summary",
    recipients: list[str] | None = None,
):
    resp = await auth_client.post(
        "/api/v1/scheduled-reports",
        json={
            "name": name,
            "cadence": cadence,
            "report_type": report_type,
            "recipients": recipients if recipients is not None else [],
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _register_extra_client(email: str, org_name: str) -> AsyncClient:
    """A second authenticated client (different user/org) for isolation tests."""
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


async def _make_member(auth_client, email: str, name: str) -> AsyncClient:
    """Invite + accept as a plain member; returns the client."""
    resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": "member"}
    )
    assert resp.status_code == 201, resp.text
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    accept = await ac.post(
        "/api/v1/auth/accept-invite",
        json={"token": resp.json()["token"], "password": "teammatepass1", "name": name},
    )
    assert accept.status_code == 200, accept.text
    ac.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    return ac


async def _seed_checks(
    monitor_id: int,
    *,
    up: int = 0,
    degraded: int = 0,
    down: int = 0,
    age_hours: float = 1.0,
) -> None:
    """Insert check results inside a 1-day (daily) cadence window."""
    now = datetime.now(UTC).replace(tzinfo=None)
    rows = []
    i = 0
    for status, count in (("up", up), ("degraded", degraded), ("down", down)):
        for _ in range(count):
            rows.append(
                CheckResult(
                    monitor_id=monitor_id,
                    status=status,
                    latency_ms=10,
                    status_code=200 if status != "down" else 500,
                    checked_at=now - timedelta(minutes=age_hours * 60, seconds=i),
                )
            )
            i += 1
    async with AsyncSessionLocal() as db:
        db.add_all(rows)
        await db.commit()


async def _audit_actions(resource_type: str) -> list[str]:
    """Audit actions for the test org only (extra-org rows are ignored)."""
    async with AsyncSessionLocal() as db:
        org_id = await db.scalar(
            select(Organization.id).where(Organization.name == "Test Org")
        )
        rows = (
            await db.scalars(
                select(AuditLog.action)
                .where(
                    AuditLog.resource_type == resource_type,
                    AuditLog.org_id == org_id,
                )
                .order_by(AuditLog.id)
            )
        ).all()
    return list(rows)


# --- CRUD + audit ------------------------------------------------------------------
async def test_report_crud_and_audit(auth_client):
    created = await _create_report(
        auth_client,
        name="Weekly digest",
        cadence="weekly",
        report_type="incident_digest",
        recipients=["ops@test.io", "cto@test.io"],
    )
    assert created["id"] > 0
    assert created["cadence"] == "weekly"
    assert created["report_type"] == "incident_digest"
    assert created["recipients"] == ["ops@test.io", "cto@test.io"]
    assert created["is_active"] is True
    assert created["last_sent_at"] is None
    report_id = created["id"]

    # A second report so list ordering (by name) is observable.
    await _create_report(auth_client, name="Alpha uptime")

    listing = await auth_client.get("/api/v1/scheduled-reports")
    assert listing.status_code == 200, listing.text
    names = [r["name"] for r in listing.json()]
    assert names == ["Alpha uptime", "Weekly digest"]

    single = await auth_client.get(f"/api/v1/scheduled-reports/{report_id}")
    assert single.status_code == 200, single.text
    assert single.json()["name"] == "Weekly digest"

    # Patch: rename, deactivate, change recipients.
    patched = await auth_client.patch(
        f"/api/v1/scheduled-reports/{report_id}",
        json={"name": "Weekly exec digest", "is_active": False, "recipients": ["ceo@test.io"]},
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["name"] == "Weekly exec digest"
    assert body["is_active"] is False
    assert body["recipients"] == ["ceo@test.io"]

    # Explicit null on any field is a 422 (all columns are NOT NULL).
    null_resp = await auth_client.patch(
        f"/api/v1/scheduled-reports/{report_id}", json={"name": None}
    )
    assert null_resp.status_code == 422, null_resp.text

    # Delete: 204 then 404 everywhere.
    deleted = await auth_client.delete(f"/api/v1/scheduled-reports/{report_id}")
    assert deleted.status_code == 204, deleted.text
    gone = await auth_client.get(f"/api/v1/scheduled-reports/{report_id}")
    assert gone.status_code == 404
    runs_gone = await auth_client.get(f"/api/v1/scheduled-reports/{report_id}/runs")
    assert runs_gone.status_code == 404

    actions = await _audit_actions("scheduled_report")
    assert "scheduled_report.create" in actions
    assert actions.count("scheduled_report.create") == 2
    assert "scheduled_report.update" in actions
    assert "scheduled_report.delete" in actions


async def test_validation_and_rbac(auth_client):
    # Invalid cadence / report_type / recipient / empty name.
    for payload in (
        {"name": "X", "cadence": "hourly", "report_type": "uptime_summary"},
        {"name": "X", "cadence": "daily", "report_type": "sales"},
        {"name": "X", "cadence": "daily", "report_type": "uptime_summary",
         "recipients": ["not-an-email"]},
        {"name": "", "cadence": "daily", "report_type": "uptime_summary"},
    ):
        resp = await auth_client.post("/api/v1/scheduled-reports", json=payload)
        assert resp.status_code == 422, (payload, resp.text)

    report = await _create_report(auth_client)
    member = await _make_member(auth_client, "member4v4@test.io", "Member")

    # Members may read but not mutate (create / patch / delete / run).
    assert (await member.get("/api/v1/scheduled-reports")).status_code == 200
    assert (
        await member.get(f"/api/v1/scheduled-reports/{report['id']}")
    ).status_code == 200
    assert (
        await member.get(f"/api/v1/scheduled-reports/{report['id']}/runs")
    ).status_code == 200
    assert (
        await member.post(
            "/api/v1/scheduled-reports",
            json={"name": "Nope", "cadence": "daily", "report_type": "uptime_summary"},
        )
    ).status_code == 403
    assert (
        await member.patch(f"/api/v1/scheduled-reports/{report['id']}", json={"is_active": False})
    ).status_code == 403
    assert (
        await member.delete(f"/api/v1/scheduled-reports/{report['id']}")
    ).status_code == 403
    assert (
        await member.post(f"/api/v1/scheduled-reports/{report['id']}/run")
    ).status_code == 403

    # Anonymous: 401 across the board.
    anon = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    assert (await anon.get("/api/v1/scheduled-reports")).status_code == 401
    assert (
        await anon.get(f"/api/v1/scheduled-reports/{report['id']}/runs")
    ).status_code == 401
    assert (
        await anon.post(f"/api/v1/scheduled-reports/{report['id']}/run")
    ).status_code == 401


async def test_org_isolation(auth_client):
    report = await _create_report(auth_client)
    other = await _register_extra_client("other4v4@test.io", "Other Org V74")

    empty = await other.get("/api/v1/scheduled-reports")
    assert empty.status_code == 200
    assert empty.json() == []

    foreign_id = report["id"]
    assert (
        await other.get(f"/api/v1/scheduled-reports/{foreign_id}")
    ).status_code == 404
    assert (
        await other.get(f"/api/v1/scheduled-reports/{foreign_id}/runs")
    ).status_code == 404
    assert (
        await other.patch(f"/api/v1/scheduled-reports/{foreign_id}", json={"is_active": False})
    ).status_code == 404
    assert (
        await other.delete(f"/api/v1/scheduled-reports/{foreign_id}")
    ).status_code == 404
    assert (
        await other.post(f"/api/v1/scheduled-reports/{foreign_id}/run")
    ).status_code == 404

    # The owning org's report is untouched.
    intact = await auth_client.get(f"/api/v1/scheduled-reports/{foreign_id}")
    assert intact.status_code == 200


# --- Run endpoint ------------------------------------------------------------------
async def test_run_uptime_summary(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    await _seed_checks(monitor["id"], up=7, degraded=1, down=2)
    await _create_incident(auth_client, monitor["id"], "API down", "major")

    report = await _create_report(auth_client, name="Daily API uptime")
    run = await auth_client.post(f"/api/v1/scheduled-reports/{report['id']}/run")
    assert run.status_code == 200, run.text
    body = run.json()
    assert body["report_id"] == report["id"]
    assert body["status"] == "completed"

    digest = body["summary"]
    summary = digest["summary"]
    # 7 up + 1 degraded out of 10 checks; downtime = 2 down × 60s / 60.
    assert summary["monitor_count"] == 1
    assert summary["total_checks"] == 10
    assert summary["avg_uptime_percent"] == 80.0
    assert summary["total_downtime_minutes"] == 2.0
    assert summary["total_incidents"] == 1

    monitors = digest["monitors"]
    assert len(monitors) == 1
    row = monitors[0]
    assert row["monitor_id"] == monitor["id"]
    assert row["uptime_percent"] == 80.0
    assert row["downtime_minutes"] == 2.0
    assert row["incident_count"] == 1

    # last_sent_at got stamped and the run is listed (newest first).
    refreshed = await auth_client.get(f"/api/v1/scheduled-reports/{report['id']}")
    assert refreshed.status_code == 200
    assert refreshed.json()["last_sent_at"] is not None

    runs = await auth_client.get(f"/api/v1/scheduled-reports/{report['id']}/runs")
    assert runs.status_code == 200, runs.text
    assert len(runs.json()) == 1
    assert runs.json()[0]["id"] == body["id"]

    # A second run appends a new row.
    second = await auth_client.post(f"/api/v1/scheduled-reports/{report['id']}/run")
    assert second.status_code == 200, second.text
    runs2 = await auth_client.get(f"/api/v1/scheduled-reports/{report['id']}/runs")
    listed = runs2.json()
    assert len(listed) == 2
    assert listed[0]["id"] == second.json()["id"]

    # Period window matches the daily cadence (~1 day back).
    period = datetime.fromisoformat(body["period_start"].replace("Z", "+00:00"))
    end = datetime.fromisoformat(body["period_end"].replace("Z", "+00:00"))
    assert timedelta(hours=23) < end - period <= timedelta(hours=25)

    # Runs die with the report (ORM cascade — SQLite doesn't enforce FKs).
    await auth_client.delete(f"/api/v1/scheduled-reports/{report['id']}")
    async with AsyncSessionLocal() as db:
        assert await db.scalar(
            select(ReportRun).where(ReportRun.report_id == report["id"])
        ) is None

    actions = await _audit_actions("scheduled_report")
    assert actions.count("scheduled_report.run") == 2


async def test_run_empty_org(auth_client):
    report = await _create_report(auth_client)
    run = await auth_client.post(f"/api/v1/scheduled-reports/{report['id']}/run")
    assert run.status_code == 200, run.text
    digest = run.json()["summary"]
    summary = digest["summary"]
    assert summary["monitor_count"] == 0
    assert summary["avg_uptime_percent"] is None
    assert summary["total_checks"] == 0
    assert digest["monitors"] == []


async def test_run_slo_compliance(auth_client):
    monitor = await _create_monitor(auth_client, "Web")
    await _seed_checks(monitor["id"], up=99, down=1)  # 99% uptime
    slo_resp = await auth_client.post(
        "/api/v1/slos",
        json={"name": "Web 99", "monitor_id": monitor["id"], "target_pct": 99.0},
    )
    assert slo_resp.status_code == 201, slo_resp.text
    slo_miss_resp = await auth_client.post(
        "/api/v1/slos",
        json={"name": "Web 99.9", "monitor_id": monitor["id"], "target_pct": 99.9},
    )
    assert slo_miss_resp.status_code == 201, slo_miss_resp.text

    report = await _create_report(
        auth_client, name="Monthly SLO", cadence="monthly", report_type="slo_compliance"
    )
    run = await auth_client.post(f"/api/v1/scheduled-reports/{report['id']}/run")
    assert run.status_code == 200, run.text
    digest = run.json()["summary"]
    slos = {row["name"]: row for row in digest["slos"]}
    assert set(slos) == {"Web 99", "Web 99.9"}
    assert slos["Web 99"]["met"] is True
    assert slos["Web 99.9"]["met"] is False
    assert slos["Web 99"]["uptime_percent"] == 99.0
    summary = digest["summary"]
    assert summary["slo_count"] == 2
    assert summary["met_count"] == 1
    assert summary["compliance_rate"] == 50.0


async def test_run_incident_digest(auth_client):
    monitor = await _create_monitor(auth_client, "DB")
    await _create_incident(auth_client, monitor["id"], "DB primary down", "critical")
    await _create_incident(auth_client, monitor["id"], "DB replica lag", "major")

    # Resolve one incident directly so resolved/open counts are observable.
    resolved_id = None
    async with AsyncSessionLocal() as db:
        incident = await db.scalar(
            select(Incident).where(Incident.title == "DB replica lag")
        )
        assert incident is not None
        resolved_id = incident.id
        incident.status = "resolved"
        incident.resolved_at = datetime.now(UTC)
        await db.commit()

    report = await _create_report(
        auth_client, name="Incident digest", report_type="incident_digest"
    )
    run = await auth_client.post(f"/api/v1/scheduled-reports/{report['id']}/run")
    assert run.status_code == 200, run.text
    digest = run.json()["summary"]
    assert len(digest["incidents"]) == 2
    titles = {row["title"] for row in digest["incidents"]}
    assert titles == {"DB primary down", "DB replica lag"}
    row = next(r for r in digest["incidents"] if r["id"] == resolved_id)
    assert row["status"] == "resolved"
    assert row["resolved_at"] is not None

    summary = digest["summary"]
    assert summary["total_incidents"] == 2
    assert summary["resolved"] == 1
    assert summary["open"] == 1
    assert summary["by_severity"] == {"critical": 1, "major": 1, "minor": 0}


async def test_weekly_and_monthly_windows(auth_client):
    """Weekly / monthly reports cover 7 / 30-day trailing windows."""
    monitor = await _create_monitor(auth_client, "Old")
    # A check 3 days old: inside a weekly (7d) window, outside a daily one.
    now = datetime.now(UTC).replace(tzinfo=None)
    async with AsyncSessionLocal() as db:
        db.add(
            CheckResult(
                monitor_id=monitor["id"],
                status="up",
                latency_ms=5,
                status_code=200,
                checked_at=now - timedelta(days=3),
            )
        )
        await db.commit()

    daily = await _create_report(auth_client, name="Daily")
    weekly = await _create_report(
        auth_client, name="Weekly", cadence="weekly"
    )
    monthly = await _create_report(
        auth_client, name="Monthly", cadence="monthly"
    )

    daily_run = await auth_client.post(f"/api/v1/scheduled-reports/{daily['id']}/run")
    assert daily_run.status_code == 200
    assert daily_run.json()["summary"]["summary"]["total_checks"] == 0

    weekly_run = await auth_client.post(f"/api/v1/scheduled-reports/{weekly['id']}/run")
    assert weekly_run.status_code == 200
    assert weekly_run.json()["summary"]["summary"]["total_checks"] == 1

    monthly_run = await auth_client.post(f"/api/v1/scheduled-reports/{monthly['id']}/run")
    assert monthly_run.status_code == 200
    assert monthly_run.json()["summary"]["summary"]["total_checks"] == 1

    # summary_json round-trips through the stored text column.
    async with AsyncSessionLocal() as db:
        stored = await db.scalar(
            select(ReportRun).where(ReportRun.id == monthly_run.json()["id"])
        )
        assert isinstance(stored, ReportRun)
        assert json.loads(stored.summary_json)["summary"]["total_checks"] == 1
        assert isinstance(
            await db.get(ScheduledReport, daily["id"]), ScheduledReport
        )
