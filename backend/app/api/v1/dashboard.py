"""Organization dashboard aggregates (V3.2).

GET /dashboard/stats returns monitor health counts plus the MTTA (mean time
to acknowledge) and MTTR (mean time to resolve) averages derived from the
org's incidents.

Issue #195: the counts and averages are computed in SQL — grouped monitor
counts, an open-incident count predicate, and ``AVG`` over per-dialect
timestamp deltas — so a request never materialises the org's monitor or
incident history. Incidents are append-only, so the previous
load-everything-then-count-in-Python shape grew with history on every
dashboard home load.
"""
from fastapi import APIRouter, Depends
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_org
from app.core.database import get_db
from app.core.sql_time import delta_seconds
from app.models import Incident, Monitor, Organization
from app.schemas import DashboardStats

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

RESOLVED = "resolved"


@router.get("/stats", response_model=DashboardStats)
async def dashboard_stats(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> DashboardStats:
    dialect = db.get_bind().dialect.name

    # Monitor health: one row per (last_status, is_active) pair — bounded
    # by the handful of statuses a monitor can hold, never by history.
    monitor_rows = (
        await db.execute(
            select(Monitor.last_status, Monitor.is_active, func.count())
            .where(Monitor.org_id == org.id)
            .group_by(Monitor.last_status, Monitor.is_active)
        )
    ).all()
    total_monitors = sum(count for _, _, count in monitor_rows)
    active_monitors = sum(count for _, is_active, count in monitor_rows if is_active)
    status_counts: dict[str | None, int] = {}
    for last_status, _is_active, count in monitor_rows:
        status_counts[last_status] = status_counts.get(last_status, 0) + count

    # Incident aggregates over the full history in a single row: the open
    # count and the MTTA / MTTR averages. A NULL delta (missing
    # acknowledge/resolve timestamp) is skipped by AVG, exactly like the
    # pre-fix ``if acknowledged is not None`` guards.
    open_incidents, mtta_seconds, mttr_seconds = (
        await db.execute(
            select(
                func.count(case((Incident.status != RESOLVED, 1))),
                func.avg(
                    delta_seconds(
                        Incident.started_at, Incident.acknowledged_at, dialect
                    )
                ),
                func.avg(
                    delta_seconds(Incident.started_at, Incident.resolved_at, dialect)
                ),
            ).where(Incident.org_id == org.id)
        )
    ).one()

    return DashboardStats(
        total_monitors=total_monitors,
        active_monitors=active_monitors,
        up_monitors=status_counts.get("up", 0),
        down_monitors=status_counts.get("down", 0),
        degraded_monitors=status_counts.get("degraded", 0),
        open_incidents=open_incidents,
        mtta_seconds=round(mtta_seconds, 1) if mtta_seconds is not None else None,
        mttr_seconds=round(mttr_seconds, 1) if mttr_seconds is not None else None,
    )
