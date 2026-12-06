"""Public (no-auth) status page payload for a tenant slug."""
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models import CheckResult, Incident, IncidentUpdate, Monitor, Organization
from app.schemas import (
    StatusCheck,
    StatusIncident,
    StatusIncidentUpdate,
    StatusMonitor,
    StatusPageResponse,
)

router = APIRouter(prefix="/status", tags=["status"])


@router.get("/{slug}", response_model=StatusPageResponse)
async def public_status_page(
    slug: str, db: AsyncSession = Depends(get_db)
) -> StatusPageResponse:
    org = await db.scalar(select(Organization).where(Organization.slug == slug))
    if org is None:
        raise HTTPException(status_code=404, detail="Status page not found")

    monitors = (
        await db.scalars(
            select(Monitor).where(Monitor.org_id == org.id).order_by(Monitor.name)
        )
    ).all()

    since = datetime.now(UTC) - timedelta(hours=24)
    uptime_rows = (
        await db.execute(
            select(CheckResult.monitor_id, CheckResult.status, func.count())
            .join(Monitor, Monitor.id == CheckResult.monitor_id)
            .where(Monitor.org_id == org.id, CheckResult.checked_at >= since)
            .group_by(CheckResult.monitor_id, CheckResult.status)
        )
    ).unique().all()
    totals: dict[int, dict[str, int]] = {}
    for monitor_id, status_, count in uptime_rows:
        totals.setdefault(monitor_id, {})[status_] = count

    recent = (
        await db.execute(
            select(CheckResult, Monitor.name)
            .join(Monitor, Monitor.id == CheckResult.monitor_id)
            .where(Monitor.org_id == org.id)
            .order_by(CheckResult.checked_at.desc())
            .limit(50)
        )
    ).unique().all()

    # Open incidents plus anything resolved in the last 7 days.
    resolved_cutoff = datetime.now(UTC) - timedelta(days=7)
    incident_rows = (
        await db.execute(
            select(Incident, Monitor.name)
            .join(Monitor, Monitor.id == Incident.monitor_id)
            .where(
                Incident.org_id == org.id,
                or_(
                    Incident.status != "resolved",
                    Incident.resolved_at >= resolved_cutoff,
                ),
            )
            .order_by(Incident.started_at.desc())
        )
    ).unique().all()

    # Public timeline updates for those incidents, in one query.
    incidents = [inc for inc, _ in incident_rows]
    updates_by_incident: dict[int, list[IncidentUpdate]] = {}
    if incidents:
        update_rows = (
            await db.scalars(
                select(IncidentUpdate)
                .where(
                    IncidentUpdate.incident_id.in_([i.id for i in incidents]),
                    IncidentUpdate.is_public.is_(True),
                )
                .order_by(IncidentUpdate.created_at)
            )
        ).all()
        for u in update_rows:
            updates_by_incident.setdefault(u.incident_id, []).append(u)

    def _to_status_incident(inc: Incident, monitor_name: str) -> StatusIncident:
        return StatusIncident(
            id=inc.id,
            monitor_id=inc.monitor_id,
            monitor_name=monitor_name,
            title=inc.title,
            severity=inc.severity,
            status=inc.status,
            started_at=inc.started_at,
            resolved_at=inc.resolved_at,
            updates=[
                StatusIncidentUpdate(
                    id=u.id, message=u.message, status=u.status, created_at=u.created_at
                )
                for u in updates_by_incident.get(inc.id, [])
            ],
        )

    return StatusPageResponse(
        org_name=org.name,
        org_slug=org.slug,
        generated_at=datetime.now(UTC),
        monitors=[
            StatusMonitor(
                id=m.id,
                name=m.name,
                is_active=m.is_active,
                last_status=m.last_status,
                last_checked_at=m.last_checked_at,
                uptime_percent_24h=(
                    round(
                        100.0
                        * (totals[m.id].get("up", 0) + totals[m.id].get("degraded", 0))
                        / sum(totals[m.id].values()),
                        2,
                    )
                    if m.id in totals and sum(totals[m.id].values())
                    else None
                ),
            )
            for m in monitors
        ],
        recent_checks=[
            StatusCheck(
                monitor_id=check.monitor_id,
                monitor_name=name,
                status=check.status,
                latency_ms=check.latency_ms,
                status_code=check.status_code,
                checked_at=check.checked_at,
            )
            for check, name in recent
        ],
        open_incidents=[
            _to_status_incident(inc, name)
            for inc, name in incident_rows
            if inc.status != "resolved"
        ],
        recently_resolved_incidents=[
            _to_status_incident(inc, name)
            for inc, name in incident_rows
            if inc.status == "resolved"
        ],
    )
