"""Public (no-auth) status page payload for a tenant slug."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models import CheckResult, Incident, Monitor, Organization
from app.schemas import (
    StatusCheck,
    StatusIncident,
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

    since = datetime.now(timezone.utc) - timedelta(hours=24)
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

    open_incidents = (
        await db.execute(
            select(Incident, Monitor.name)
            .join(Monitor, Monitor.id == Incident.monitor_id)
            .where(Incident.org_id == org.id, Incident.status != "resolved")
            .order_by(Incident.started_at.desc())
        )
    ).unique().all()

    return StatusPageResponse(
        org_name=org.name,
        org_slug=org.slug,
        generated_at=datetime.now(timezone.utc),
        monitors=[
            StatusMonitor(
                id=m.id,
                name=m.name,
                is_active=m.is_active,
                last_status=m.last_status,
                last_checked_at=m.last_checked_at,
                uptime_percent_24h=(
                    round(
                        100.0 * totals[m.id].get("up", 0)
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
            StatusIncident(
                id=inc.id,
                monitor_id=inc.monitor_id,
                monitor_name=name,
                title=inc.title,
                severity=inc.severity,
                status=inc.status,
                started_at=inc.started_at,
            )
            for inc, name in open_incidents
        ],
    )