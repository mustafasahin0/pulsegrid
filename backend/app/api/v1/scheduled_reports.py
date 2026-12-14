"""V7.4: scheduled reports & executive digests.

CRUD for recurring report definitions plus an on-demand run endpoint. The
digest is delivered to the report's recipients and the run is recorded:

- POST ``/scheduled-reports/{id}/run`` computes a live digest for the
  cadence's trailing period (daily = 1 day, weekly = 7, monthly = 30),
  emails it to the report's recipients, stores it as a ``report_runs`` row
  and stamps ``last_sent_at`` — but only when the digest actually reached
  them (a failed send raises 502 and leaves no run / no stamp, issue #126).
- The worker (``app.worker.run_due_reports``) runs every active report whose
  cadence has elapsed on that same schedule, sharing the digest computation
  and email rendering in ``app.core.reports``.

Digest payloads (stored in ``report_runs.summary_json``):

- ``uptime_summary`` — per-monitor uptime / downtime / incident counts
  (same formulas as the V3.4 SLA export) plus an org summary. The summary's
  ``total_incidents`` is counted org-wide (issue #175), so it matches
  ``incident_digest``'s total and includes heartbeat incidents that no
  per-monitor row can carry.
- ``slo_compliance`` — each SLO target with its measured uptime over the
  period and whether the target was met.
- ``incident_digest`` — incidents started within the period with
  per-severity counts.

Mutations are writer-gated (owner/admin) and audited.
"""
import json
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.core.reports import compute_report_digest, render_report_email, report_period
from app.models import (
    Organization,
    ReportRun,
    ScheduledReport,
)
from app.schemas import (
    ReportRunRead,
    ScheduledReportCreateRequest,
    ScheduledReportPatchRequest,
    ScheduledReportRead,
)
from app.worker import send_email_alert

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
    now = datetime.now(UTC)
    period_start, period_end = report_period(report, now)
    digest = await compute_report_digest(db, org, report, period_start, period_end)
    # Deliver the digest to the report's recipients before recording the run
    # (issue #126). A report with no recipients has nobody to reach, so the
    # run is still recorded — the digest is computed and stored for the
    # dashboard's run history either way.
    recipients = report.recipients
    if recipients:
        subject, body = render_report_email(report, digest)
        sent = await send_email_alert(recipients, subject, body)
        if not sent:
            # Honest failure: do not stamp ``last_sent_at`` or persist a run
            # for a digest that never reached anyone — the caller can retry.
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to deliver the report digest to its recipients",
            )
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
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[ReportRunRead]:
    """Recent runs for *report_id*, newest first (drives the history drawer).

    Issue #217: ``limit`` / ``offset`` bound the page. ``ReportRun`` rows are
    appended one per manual run and nothing in ``backend/app`` prunes them
    (only the parent's ``ON DELETE CASCADE`` removes any), so the unbounded
    list made one GET cost the sum of the whole run history — and every row
    carries ``summary_json``, the full rendered digest (per-monitor uptime
    stats, incident counts, summary JSON). The bounds mirror
    ``GET /audit-logs`` and #208's config-snapshot list: same parameter
    names, same default 50 and maximum 200, and the same
    ``created_at`` desc + ``id`` desc ordering that ``offset`` pages through.

    The default is 50 rather than the tighter 20/100 shape used by
    ``list_workflow_runs`` deliberately: the reports-page drawer has no
    pagination UI, so a small default would silently hide history users can
    see today. 50 keeps every realistic history intact on the first page.

    ``summary_json`` deliberately stays on the row. The issue's second
    suggestion (metadata-only list, digest served from a per-run fetch) is a
    response-schema change with a far wider blast radius than the defect
    requires, and #208 is the in-repo precedent for why it is unsafe: a
    credential-redaction test reads the payload field off the LIST endpoint.
    So this fix bounds the transfer and changes nothing about what a row
    contains — ``test_every_row_keeps_summary`` pins that.

    The tenant predicate is untouched: ``_get_org_report`` still 404s a
    foreign ``report_id`` before any row is read.
    """
    report = await _get_org_report(db, org, report_id)
    runs = (
        await db.scalars(
            select(ReportRun)
            .where(ReportRun.report_id == report.id)
            .order_by(ReportRun.created_at.desc(), ReportRun.id.desc())
            .offset(offset)
            .limit(limit)
        )
    ).all()
    return [_run_read(run) for run in runs]
