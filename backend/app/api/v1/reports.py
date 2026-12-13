"""V3.4: SLA report export — per-monitor uptime, checks, downtime & incidents.

GET /reports/sla?days=30&format=csv|json returns a downloadable report for
the caller's org over the trailing ``days`` window:

- ``uptime_percent``: (up + degraded) / total checks, rounded to 2 decimals
  (None when the monitor has no checks in the window).
- ``downtime_minutes``: estimated as down checks × monitor interval / 60 —
  each failed check represents one interval of unavailability.
- ``incident_count``: incidents opened (started_at) within the window.
- ``summary.total_incidents``: every incident the org started in the window,
  counted org-wide — so heartbeat incidents (NULL ``monitor_id``, issue
  #175) appear in the total even though no per-monitor row can carry them.

CSV is served as an attachment (Content-Disposition) with a per-monitor row
per line plus a summary row; JSON returns the SlaReport schema.
"""
import io
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_org
from app.core.csv_sanitize import SanitizingCsvWriter
from app.core.database import get_db
from app.models import CheckResult, Incident, Monitor, Organization
from app.schemas import SlaMonitorRow, SlaReport, SlaSummary

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/sla")
async def export_sla_report(
    days: int = Query(default=30, ge=1, le=365),
    format: str = Query(default="csv", pattern="^(csv|json)$"),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> Response:
    cutoff = datetime.now(UTC) - timedelta(days=days)
    monitors = (
        await db.scalars(
            select(Monitor).where(Monitor.org_id == org.id).order_by(Monitor.name)
        )
    ).all()

    counts: dict[int, dict[str, int]] = {}
    incident_counts: dict[int, int] = {}
    # Issue #185: down CYCLES per monitor, not down region rows — every
    # per-region row of one cycle shares a checked_at stamp (worker V4.3),
    # so the distinct-stamp count on the "down" group is the number of
    # physical down cycles the downtime minutes are priced in.
    down_cycles: dict[int, int] = {}
    if monitors:
        ids = [m.id for m in monitors]
        check_rows = (
            await db.execute(
                select(
                    CheckResult.monitor_id,
                    CheckResult.status,
                    func.count(),
                    func.count(func.distinct(CheckResult.checked_at)),
                )
                .where(
                    CheckResult.monitor_id.in_(ids),
                    CheckResult.checked_at >= cutoff,
                )
                .group_by(CheckResult.monitor_id, CheckResult.status)
            )
        ).all()
        for monitor_id, status_, count, distinct_stamps in check_rows:
            counts.setdefault(monitor_id, {})[status_] = count
            if status_ == "down":
                down_cycles[monitor_id] = distinct_stamps

        incident_rows = (
            await db.execute(
                select(Incident.monitor_id, func.count())
                .where(
                    Incident.org_id == org.id,
                    Incident.started_at >= cutoff,
                )
                .group_by(Incident.monitor_id)
            )
        ).all()
        # Issue #175: drop the NULL ``monitor_id`` bucket — heartbeat
        # incidents carry ``heartbeat_id`` instead (see the ``Incident``
        # model), so no per-monitor row can ever claim them. They are still
        # counted in the org-wide total below.
        incident_counts = {
            monitor_id: count for monitor_id, count in incident_rows if monitor_id
        }

    # Issue #175: the summary total counts the org-wide incident set, not the
    # sum of the per-monitor rows above. Heartbeat incidents have a NULL
    # ``monitor_id`` and would vanish from a per-monitor sum (an org with no
    # monitors at all also has no per-monitor rows to sum). This is the same
    # window and filter the scheduled ``incident_digest`` report uses, so the
    # two report types now agree on ``total_incidents``. Suppressed
    # (V12.2 collateral) incidents are deliberately counted here: a report
    # total is a census of what the org experienced, not a penalty — unlike
    # scorecards, which exclude them so a downstream service is not scored
    # down for an upstream outage.
    total_incidents = (
        await db.scalar(
            select(func.count())
            .select_from(Incident)
            .where(
                Incident.org_id == org.id,
                Incident.started_at >= cutoff,
            )
        )
    ) or 0

    rows: list[SlaMonitorRow] = []
    for m in monitors:
        c = counts.get(m.id, {})
        total = sum(c.values())
        good = c.get("up", 0) + c.get("degraded", 0)
        rows.append(
            SlaMonitorRow(
                monitor_id=m.id,
                name=m.name,
                total_checks=total,
                uptime_percent=round(100.0 * good / total, 2) if total else None,
                # Issue #185: price downtime per down cycle, not per region
                # row — a multi-region monitor would otherwise inflate it by
                # its region count.
                downtime_minutes=round(
                    down_cycles.get(m.id, 0) * m.interval_seconds / 60.0, 1
                ),
                incident_count=incident_counts.get(m.id, 0),
            )
        )

    uptimes = [r.uptime_percent for r in rows if r.uptime_percent is not None]
    summary = SlaSummary(
        monitor_count=len(rows),
        total_checks=sum(r.total_checks for r in rows),
        avg_uptime_percent=round(sum(uptimes) / len(uptimes), 2) if uptimes else None,
        total_downtime_minutes=round(sum(r.downtime_minutes for r in rows), 1),
        total_incidents=total_incidents,
    )

    if format == "json":
        report = SlaReport(
            org_name=org.name,
            org_slug=org.slug,
            days=days,
            generated_at=datetime.now(UTC),
            monitors=rows,
            summary=summary,
        )
        return Response(content=report.model_dump_json(), media_type="application/json")

    buf = io.StringIO()
    writer = SanitizingCsvWriter(buf)
    writer.writerow(
        [
            "monitor_id",
            "name",
            "total_checks",
            "uptime_percent",
            "downtime_minutes",
            "incident_count",
        ]
    )
    for r in rows:
        writer.writerow(
            [
                r.monitor_id,
                r.name,
                r.total_checks,
                "" if r.uptime_percent is None else r.uptime_percent,
                r.downtime_minutes,
                r.incident_count,
            ]
        )
    writer.writerow([])
    writer.writerow(
        [
            "summary",
            f"{org.name} — last {days} days",
            summary.total_checks,
            "" if summary.avg_uptime_percent is None else summary.avg_uptime_percent,
            summary.total_downtime_minutes,
            summary.total_incidents,
        ]
    )
    filename = f"sla-report-{org.slug}-{days}d.csv"
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
