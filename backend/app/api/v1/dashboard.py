"""Organization dashboard aggregates (V3.2).

GET /dashboard/stats returns monitor health counts plus the MTTA (mean time
to acknowledge) and MTTR (mean time to resolve) averages derived from the
org's incidents.
"""
from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_org
from app.core.database import get_db
from app.models import Incident, Monitor, Organization
from app.schemas import DashboardStats

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


def _to_utc(value: datetime | None) -> datetime | None:
    """SQLite round-trips datetimes as naive values; assume UTC so the
    duration arithmetic below is safe on every dialect."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def _average_seconds(deltas: list[float]) -> float | None:
    if not deltas:
        return None
    return round(sum(deltas) / len(deltas), 1)


@router.get("/stats", response_model=DashboardStats)
async def dashboard_stats(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> DashboardStats:
    monitors = (
        await db.scalars(select(Monitor).where(Monitor.org_id == org.id))
    ).all()
    incidents = (
        await db.scalars(select(Incident).where(Incident.org_id == org.id))
    ).all()

    open_incidents = 0
    mtta: list[float] = []
    mttr: list[float] = []
    for incident in incidents:
        if incident.status != "resolved":
            open_incidents += 1
        started = _to_utc(incident.started_at)
        if started is None:
            continue
        acknowledged = _to_utc(incident.acknowledged_at)
        if acknowledged is not None:
            mtta.append((acknowledged - started).total_seconds())
        resolved = _to_utc(incident.resolved_at)
        if resolved is not None:
            mttr.append((resolved - started).total_seconds())

    return DashboardStats(
        total_monitors=len(monitors),
        active_monitors=sum(1 for m in monitors if m.is_active),
        up_monitors=sum(1 for m in monitors if m.last_status == "up"),
        down_monitors=sum(1 for m in monitors if m.last_status == "down"),
        degraded_monitors=sum(1 for m in monitors if m.last_status == "degraded"),
        open_incidents=open_incidents,
        mtta_seconds=_average_seconds(mtta),
        mttr_seconds=_average_seconds(mttr),
    )
