"""V7.4: scheduled reports & executive digests.

CRUD for recurring report definitions plus an on-demand run endpoint:
POST ``/scheduled-reports/{id}/run`` computes a live digest for the
cadence's trailing period (daily = 1 day, weekly = 7, monthly = 30),
stores it as a ``report_runs`` row and stamps ``last_sent_at``.

Digest payloads (stored in ``report_runs.summary_json``):

- ``uptime_summary`` — per-monitor uptime / downtime / incident counts
  (same formulas as the V3.4 SLA export) plus an org summary.
- ``slo_compliance`` — each SLO target with its measured uptime over the
  period and whether the target was met.
- ``incident_digest`` — incidents started within the period with
  per-severity counts.

Mutations are writer-gated (owner/admin) and audited.
"""
import json
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.models import (
    CheckResult,
    Incident,
    Monitor,
    Organization,
    ReportRun,
    ScheduledReport,
    SloTarget,
)
from app.schemas import (
    CADENCE_PERIOD_DAYS,
    ReportRunRead,
    ScheduledReportCreateRequest,
    ScheduledReportPatchRequest,
    ScheduledReportRead,
)

router = APIRouter(prefix="/scheduled-reports", tags=["scheduled-reports"])


async def _get_org_report(
    db: AsyncSession, org: Organization, report_id: int
) -> ScheduledReport:
    report = await db.get(ScheduledReport, report_id)
    if report is None or report.org_id != org.id:
        raise HTTPException(status_code=404, detail="Scheduled report not found")
    return report


def _run_read(run: ReportRun) -> ReportRunRead:
    """Build the run response manually — ``summary`` is the parsed
    ``summary_json`` payload, not an ORM column."""
    return ReportRunRead(
        id=run.id,
        report_id=run.report_id,
        period_start=run.period_start,
        period_end=run.period_end,
        summary=json.loads(run.summary_json),
        status=run.status,
        created_at=run.created_at,
    )


async def _uptime_rows(
    db: AsyncSession,
    org_id: int,
    period_start: datetime,
    period_end: datetime,
) -> list[dict]:
    """Per-monitor uptime / downtime / incident rows over the period —
    same formulas as the V3.4 SLA export (app/api/v1/reports.py)."""
    monitors = (
        await db.scalars(
            select(Monitor).where(Monitor.org_id == org_id).order_by(Monitor.name)
        )
    ).all()
    counts: dict[int, dict[str, int]] = {}
    incident_counts: dict[int, int] = {}
    if monitors:
        ids = [m.id for m in monitors]
        check_rows = (
            await db.execute(
                select(CheckResult.monitor_id, CheckResult.status, func.count())
                .where(
                    CheckResult.monitor_id.in_(ids),
                    CheckResult.checked_at >= period_start,
                    CheckResult.checked_at < period_end,
                )
                .group_by(CheckResult.monitor_id, CheckResult.status)
            )
        ).all()
        for monitor_id, status_, count in check_rows:
            counts.setdefault(monitor_id, {})[status_] = count

        incident_rows = (
            await db.execute(
                select(Incident.monitor_id, func.count())
                .where(
                    Incident.org_id == org_id,
                    Incident.started_at >= period_start,
                    Incident.started_at < period_end,
                )
                .group_by(Incident.monitor_id)
            )
        ).all()
        incident_counts = {
            monitor_id: count for monitor_id, count in incident_rows if monitor_id
        }

    rows: list[dict] = []
    for m in monitors:
        c = counts.get(m.id, {})
        total = sum(c.values())
        down = c.get("down", 0)
        good = c.get("up", 0) + c.get("degraded", 0)
        rows.append(
            {
                "monitor_id": m.id,
                "name": m.name,
                "total_checks": total,
                "uptime_percent": round(100.0 * good / total, 2) if total else None,
                "downtime_minutes": round(down * m.interval_seconds / 60.0, 1),
                "incident_count": incident_counts.get(m.id, 0),
            }
        )
    return rows


async def _compute_digest(
    db: AsyncSession, org: Organization, report: ScheduledReport
) -> dict:
    """Render the digest payload for the report's cadence period."""
    period_end = datetime.now(UTC)
    period_start = period_end - timedelta(days=CADENCE_PERIOD_DAYS[report.cadence])

    if report.report_type == "uptime_summary":
        rows = await _uptime_rows(db, org.id, period_start, period_end)
        uptimes = [r["uptime_percent"] for r in rows if r["uptime_percent"] is not None]
        summary = {
            "monitor_count": len(rows),
            "total_checks": sum(r["total_checks"] for r in rows),
            "avg_uptime_percent": round(sum(uptimes) / len(uptimes), 2)
            if uptimes
            else None,
            "total_downtime_minutes": round(
                sum(r["downtime_minutes"] for r in rows), 1
            ),
            "total_incidents": sum(r["incident_count"] for r in rows),
        }
        return {"monitors": rows, "summary": summary}

    if report.report_type == "slo_compliance":
        targets = (
            await db.scalars(
                select(SloTarget)
                .where(SloTarget.org_id == org.id)
                .order_by(SloTarget.name)
            )
        ).all()
        uptime_by_monitor = {
            r["monitor_id"]: r["uptime_percent"]
            for r in await _uptime_rows(db, org.id, period_start, period_end)
        }
        rows = []
        for slo in targets:
            measured = uptime_by_monitor.get(slo.monitor_id)
            rows.append(
                {
                    "slo_id": slo.id,
                    "name": slo.name,
                    "monitor_id": slo.monitor_id,
                    "target_pct": slo.target_pct,
                    "uptime_percent": measured,
                    "met": measured is not None and measured >= slo.target_pct,
                }
            )
        met = sum(1 for r in rows if r["met"])
        summary = {
            "slo_count": len(rows),
            "met_count": met,
            "compliance_rate": round(100.0 * met / len(rows), 2) if rows else None,
        }
        return {"slos": rows, "summary": summary}

    # incident_digest
    incidents = (
        await db.scalars(
            select(Incident)
            .where(
                Incident.org_id == org.id,
                Incident.started_at >= period_start,
                Incident.started_at < period_end,
            )
            .order_by(Incident.started_at.desc(), Incident.id.desc())
        )
    ).all()
    by_severity = {"critical": 0, "major": 0, "minor": 0}
    rows = []
    for inc in incidents:
        if inc.severity in by_severity:
            by_severity[inc.severity] += 1
        rows.append(
            {
                "id": inc.id,
                "title": inc.title,
                "severity": inc.severity,
                "status": inc.status,
                "started_at": inc.started_at.isoformat() if inc.started_at else None,
                "resolved_at": inc.resolved_at.isoformat() if inc.resolved_at else None,
            }
        )
    resolved = sum(1 for inc in incidents if inc.status == "resolved")
    summary = {
        "total_incidents": len(rows),
        "resolved": resolved,
        "open": len(rows) - resolved,
        "by_severity": by_severity,
    }
    return {"incidents": rows, "summary": summary}


@router.get("", response_model=list[ScheduledReportRead])
async def list_scheduled_reports(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[ScheduledReport]:
    rows = (
        await db.scalars(
            select(ScheduledReport)
            .where(ScheduledReport.org_id == org.id)
            .order_by(ScheduledReport.name, ScheduledReport.id)
        )
    ).all()
    return list(rows)


@router.post(
    "", response_model=ScheduledReportRead, status_code=status.HTTP_201_CREATED
)
async def create_scheduled_report(
    body: ScheduledReportCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> ScheduledReport:
    report = ScheduledReport(
        org_id=org.id,
        name=body.name,
        cadence=body.cadence,
        report_type=body.report_type,
        recipients_json=json.dumps(body.recipients),
    )
    db.add(report)
    await db.flush()
    await record_audit(
        db,
        org.id,
        "scheduled_report.create",
        resource_type="scheduled_report",
        resource_id=report.id,
        actor_user_id=actor_id,
        metadata={
            "name": report.name,
            "cadence": report.cadence,
            "report_type": report.report_type,
            "recipients": body.recipients,
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(report)
    return report


@router.get("/{report_id}", response_model=ScheduledReportRead)
async def get_scheduled_report(
    report_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> ScheduledReport:
    return await _get_org_report(db, org, report_id)


@router.patch("/{report_id}", response_model=ScheduledReportRead)
async def patch_scheduled_report(
    report_id: int,
    body: ScheduledReportPatchRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> ScheduledReport:
    report = await _get_org_report(db, org, report_id)
    updates = body.model_dump(exclude_unset=True)
    changed = sorted(updates.keys())
    if "recipients" in updates:
        report.recipients_json = json.dumps(updates.pop("recipients"))
    for field, value in updates.items():
        setattr(report, field, value)
    await record_audit(
        db,
        org.id,
        "scheduled_report.update",
        resource_type="scheduled_report",
        resource_id=report.id,
        actor_user_id=actor_id,
        metadata={
            "name": report.name,
            "changed": changed,
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(report)
    return report


@router.delete("/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_scheduled_report(
    report_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    report = await _get_org_report(db, org, report_id)
    await record_audit(
        db,
        org.id,
        "scheduled_report.delete",
        resource_type="scheduled_report",
        resource_id=report.id,
        actor_user_id=actor_id,
        metadata={"name": report.name},
        ip_address=ip_addr,
    )
    await db.delete(report)
    await db.commit()


@router.post("/{report_id}/run", response_model=ReportRunRead)
async def run_scheduled_report(
    report_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> ReportRunRead:
    report = await _get_org_report(db, org, report_id)
    period_end = datetime.now(UTC)
    period_start = period_end - timedelta(days=CADENCE_PERIOD_DAYS[report.cadence])
    digest = await _compute_digest(db, org, report)
    run = ReportRun(
        report_id=report.id,
        period_start=period_start,
        period_end=period_end,
        summary_json=json.dumps(digest),
        status="completed",
    )
    report.last_sent_at = period_end
    db.add(run)
    await db.flush()
    await record_audit(
        db,
        org.id,
        "scheduled_report.run",
        resource_type="scheduled_report",
        resource_id=report.id,
        actor_user_id=actor_id,
        metadata={
            "name": report.name,
            "report_type": report.report_type,
            "cadence": report.cadence,
            "run_id": run.id,
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(run)
    await db.refresh(report)
    return _run_read(run)


@router.get("/{report_id}/runs", response_model=list[ReportRunRead])
async def list_report_runs(
    report_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[ReportRunRead]:
    report = await _get_org_report(db, org, report_id)
    runs = (
        await db.scalars(
            select(ReportRun)
            .where(ReportRun.report_id == report.id)
            .order_by(ReportRun.created_at.desc(), ReportRun.id.desc())
        )
    ).all()
    return [_run_read(run) for run in runs]
