"""Scheduled-report digest computation & email rendering (V7.4 / issue #126).

Shared by the manual run endpoint (``app.api.v1.scheduled_reports``) and the
worker's cadence sweep (``app.worker.run_due_reports``) so both produce an
identical digest and email body for the same report and window.

The helpers live in ``app.core`` — not in the API module — because the worker
imports only from ``app.core`` / ``app.models`` and never ``app.api.*`` (the
same rule ``app.core.recurrence`` follows). Keeping the digest + rendering
here lets the worker deliver scheduled reports on cadence without importing
the API layer.
"""
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    CheckResult,
    Incident,
    Monitor,
    Organization,
    ScheduledReport,
    SloTarget,
)

#: Trailing window (in days) each cadence covers when a run computes its
#: digest. ``daily`` = last 24h, ``weekly`` = last 7 days, ``monthly`` = last
#: 30 days. Canonical home is here (not ``app.schemas``) so the worker can
#: import it without crossing into the API/schema layer.
CADENCE_PERIOD_DAYS = {"daily": 1, "weekly": 7, "monthly": 30}


def report_period(
    report: ScheduledReport, now: datetime
) -> tuple[datetime, datetime]:
    """The ``(period_start, period_end)`` trailing window a run of *report*
    covers at time *now* — ``now`` back to the cadence's period length.

    Shared so the worker's cadence sweep and the manual run endpoint digest
    over — and stamp ``last_sent_at`` with — the same window (issue #126).
    """
    period_end = now
    period_start = period_end - timedelta(days=CADENCE_PERIOD_DAYS[report.cadence])
    return period_start, period_end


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
                    CheckResult.checked_at >= period_start,
                    CheckResult.checked_at < period_end,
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
        good = c.get("up", 0) + c.get("degraded", 0)
        rows.append(
            {
                "monitor_id": m.id,
                "name": m.name,
                "total_checks": total,
                "uptime_percent": round(100.0 * good / total, 2) if total else None,
                # Issue #185: price downtime per down cycle, not per region
                # row — a multi-region monitor would otherwise inflate it by
                # its region count.
                "downtime_minutes": round(
                    down_cycles.get(m.id, 0) * m.interval_seconds / 60.0, 1
                ),
                "incident_count": incident_counts.get(m.id, 0),
            }
        )
    return rows


async def _org_incident_total(
    db: AsyncSession,
    org_id: int,
    period_start: datetime,
    period_end: datetime,
) -> int:
    """Count every incident *org_id* started inside the period.

    Issue #175: the ``uptime_summary`` total used to be the sum of
    :func:`_uptime_rows`' per-monitor ``incident_count`` values, which
    under-reported the org. Heartbeat incidents carry ``heartbeat_id`` with a
    NULL ``monitor_id`` (see the ``Incident`` model — "exactly one of
    monitor_id / heartbeat_id is set"), so the per-monitor grouping drops
    them; an org with no monitors has no rows to sum at all.

    Counting the org-wide set instead — the same window and filter the
    ``incident_digest`` branch below uses — keeps the two report types in
    agreement on ``total_incidents``. Suppressed (V12.2 collateral)
    incidents are deliberately counted here: a report total is a census of
    what the org experienced, not a penalty, unlike scorecards which exclude
    them so a downstream service is not scored down for an upstream outage.
    """
    return (
        await db.scalar(
            select(func.count())
            .select_from(Incident)
            .where(
                Incident.org_id == org_id,
                Incident.started_at >= period_start,
                Incident.started_at < period_end,
            )
        )
    ) or 0


async def compute_report_digest(
    db: AsyncSession,
    org: Organization,
    report: ScheduledReport,
    period_start: datetime,
    period_end: datetime,
) -> dict:
    """Render the digest payload for *report* over the given period window.

    The caller supplies ``period_start``/``period_end`` (see
    :func:`report_period`) so the window it digests over is the same window
    the caller stamps ``last_sent_at`` with — no second ``now`` to drift.
    """
    if report.report_type == "uptime_summary":
        rows = await _uptime_rows(db, org.id, period_start, period_end)
        uptimes = [r["uptime_percent"] for r in rows if r["uptime_percent"] is not None]
        # Issue #175: the total is the org-wide incident count, not the sum of
        # the per-monitor rows — heartbeat incidents (NULL ``monitor_id``) are
        # invisible to that sum. See :func:`_org_incident_total`.
        total_incidents = await _org_incident_total(
            db, org.id, period_start, period_end
        )
        summary = {
            "monitor_count": len(rows),
            "total_checks": sum(r["total_checks"] for r in rows),
            "avg_uptime_percent": round(sum(uptimes) / len(uptimes), 2)
            if uptimes
            else None,
            "total_downtime_minutes": round(
                sum(r["downtime_minutes"] for r in rows), 1
            ),
            "total_incidents": total_incidents,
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


#: Maps ``report_type`` to the digest payload key holding its per-item rows.
_DETAIL_KEY = {
    "uptime_summary": "monitors",
    "slo_compliance": "slos",
    "incident_digest": "incidents",
}


def _fmt_value(value: Any) -> str:
    """Compact one-line rendering of a summary value (dicts/lists flattened)."""
    if isinstance(value, dict):
        return ", ".join(f"{k}={_fmt_value(v)}" for k, v in sorted(value.items()))
    if isinstance(value, list):
        return ", ".join(_fmt_value(v) for v in value)
    return str(value)


def _render_item(report_type: str, item: dict[str, Any]) -> str:
    """One compact detail line for a per-item digest row."""
    if report_type == "uptime_summary":
        return (
            f"{item.get('name', '?')}: uptime={item.get('uptime_percent')}%, "
            f"checks={item.get('total_checks')}, "
            f"downtime={item.get('downtime_minutes')}min, "
            f"incidents={item.get('incident_count')}"
        )
    if report_type == "slo_compliance":
        return (
            f"{item.get('name', '?')}: target={item.get('target_pct')}%, "
            f"measured={item.get('uptime_percent')}%, met={item.get('met')}"
        )
    # incident_digest
    return (
        f"{item.get('title', '?')} [{item.get('severity', '?')}] "
        f"({item.get('status', '?')})"
    )


def render_report_email(
    report: ScheduledReport, digest: dict[str, Any]
) -> tuple[str, str]:
    """Subject + plain-text body for a scheduled-report digest email.

    Renders the digest's ``summary`` block plus a compact per-item list so an
    executive mailbox gets the headline numbers without opening the dashboard.
    Pure formatting — never touches the DB or the network.
    """
    summary = digest.get("summary") or {}
    subject = f"[PulseGrid] {report.name} ({report.cadence} digest)"
    lines = [
        f"Report: {report.name}",
        f"Cadence: {report.cadence}",
        f"Type: {report.report_type}",
        "",
        "Summary:",
    ]
    for key in sorted(summary):
        lines.append(f"  {key}: {_fmt_value(summary[key])}")
    detail_key = _DETAIL_KEY.get(report.report_type)
    items = digest.get(detail_key) if detail_key else None
    if isinstance(items, list) and items:
        lines.append("")
        lines.append(f"Detail ({len(items)}):")
        for item in items:
            lines.append(f"  - {_render_item(report.report_type, item)}")
    lines.append("")
    lines.append("-- PulseGrid")
    return subject, "\n".join(lines)
