"""Monitor CRUD, check-now, history and stats."""
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.core.database import get_db
from app.models import CheckResult, Monitor, Organization
from app.schemas import (
    CheckResultRead,
    MonitorCreateRequest,
    MonitorRead,
    MonitorStats,
    MonitorUpdateRequest,
)
from app.worker import apply_check_result, execute_check

router = APIRouter(prefix="/monitors", tags=["monitors"])


async def _get_org_monitor(
    db: AsyncSession, org: Organization, monitor_id: int
) -> Monitor:
    monitor = await db.get(Monitor, monitor_id)
    if monitor is None or monitor.org_id != org.id:
        raise HTTPException(status_code=404, detail="Monitor not found")
    return monitor


@router.get("", response_model=list[MonitorRead])
async def list_monitors(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[Monitor]:
    result = await db.scalars(
        select(Monitor).where(Monitor.org_id == org.id).order_by(Monitor.id)
    )
    return list(result.all())


@router.post(
    "", response_model=MonitorRead, status_code=status.HTTP_201_CREATED
)
async def create_monitor(
    body: MonitorCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> Monitor:
    count = await db.scalar(
        select(func.count()).select_from(Monitor).where(Monitor.org_id == org.id)
    )
    if count >= org.max_monitors:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Monitor limit reached for plan (max {org.max_monitors}). "
            "Upgrade your plan to add more.",
        )
    monitor = Monitor(org_id=org.id, **body.model_dump())
    db.add(monitor)
    await db.commit()
    return monitor


@router.get("/{monitor_id}", response_model=MonitorRead)
async def get_monitor(
    monitor_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> Monitor:
    return await _get_org_monitor(db, org, monitor_id)


@router.patch("/{monitor_id}", response_model=MonitorRead)
async def update_monitor(
    monitor_id: int,
    body: MonitorUpdateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> Monitor:
    monitor = await _get_org_monitor(db, org, monitor_id)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(monitor, field, value)
    await db.commit()
    return monitor


@router.delete("/{monitor_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_monitor(
    monitor_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> None:
    monitor = await _get_org_monitor(db, org, monitor_id)
    await db.delete(monitor)
    await db.commit()


@router.post("/{monitor_id}/check-now", response_model=CheckResultRead)
async def check_now(
    monitor_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> CheckResult:
    """Run a single synthetic check immediately and record the result."""
    monitor = await _get_org_monitor(db, org, monitor_id)
    async with httpx.AsyncClient() as client:
        result = await execute_check(client, monitor)
    await apply_check_result(db, monitor, result)
    await db.commit()
    return result


@router.get("/{monitor_id}/history", response_model=list[CheckResultRead])
async def monitor_history(
    monitor_id: int,
    limit: int = Query(default=100, ge=1, le=1000),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[CheckResult]:
    await _get_org_monitor(db, org, monitor_id)
    result = await db.scalars(
        select(CheckResult)
        .where(CheckResult.monitor_id == monitor_id)
        .order_by(CheckResult.checked_at.desc())
        .limit(limit)
    )
    return list(result.all())


@router.get("/{monitor_id}/stats", response_model=MonitorStats)
async def monitor_stats(
    monitor_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> MonitorStats:
    monitor = await _get_org_monitor(db, org, monitor_id)
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    rows = (
        (
            await db.execute(
                select(CheckResult.status, func.count(), func.avg(CheckResult.latency_ms))
                .where(
                    CheckResult.monitor_id == monitor_id,
                    CheckResult.checked_at >= since,
                )
                .group_by(CheckResult.status)
            )
        )
        .unique()
        .all()
    )
    up = sum(count for status_, count, _ in rows if status_ == "up")
    down = sum(count for status_, count, _ in rows if status_ == "down")
    total = up + down
    latencies = [avg for status_, _, avg in rows if avg is not None]
    avg_latency = (
        round(sum(latencies) / len(latencies), 2) if latencies else None
    )
    return MonitorStats(
        monitor_id=monitor_id,
        total_checks=total,
        up_checks=up,
        down_checks=down,
        uptime_percent=round(100.0 * up / total, 2) if total else 100.0,
        avg_latency_ms=avg_latency,
        last_status=monitor.last_status,
    )