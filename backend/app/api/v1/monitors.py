"""Monitor CRUD, check-now, history and stats."""
from datetime import UTC, datetime, timedelta

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.core.events import publish_org_event
from app.models import CheckResult, EscalationPolicy, Monitor, Organization
from app.schemas import (
    CheckResultRead,
    MonitorCreateRequest,
    MonitorRead,
    MonitorStats,
    MonitorUpdateRequest,
)
from app.worker import apply_check_result, dispatch_alerts, execute_check

router = APIRouter(prefix="/monitors", tags=["monitors"])


async def _get_org_monitor(
    db: AsyncSession, org: Organization, monitor_id: int
) -> Monitor:
    monitor = await db.get(Monitor, monitor_id)
    if monitor is None or monitor.org_id != org.id:
        raise HTTPException(status_code=404, detail="Monitor not found")
    return monitor


async def _check_escalation_policy(
    db: AsyncSession, org: Organization, policy_id: int
) -> None:
    """400 when the referenced escalation policy doesn't exist in this org."""
    exists = await db.scalar(
        select(EscalationPolicy.id).where(
            EscalationPolicy.id == policy_id,
            EscalationPolicy.org_id == org.id,
        )
    )
    if exists is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Escalation policy not found",
        )


async def _attach_latest_ssl_days(
    db: AsyncSession, monitors: list[Monitor]
) -> list[Monitor]:
    """Stamp each monitor with ``ssl_expiry_days`` from its latest check.

    The attribute is response-only (not a mapped column); MonitorRead picks
    it up via from_attributes. One query covers the whole list.
    """
    if not monitors:
        return monitors
    ids = [m.id for m in monitors]
    latest_ids = (
        select(func.max(CheckResult.id))
        .where(CheckResult.monitor_id.in_(ids))
        .group_by(CheckResult.monitor_id)
    )
    rows = (
        await db.execute(
            select(CheckResult.monitor_id, CheckResult.ssl_expiry_days).where(
                CheckResult.id.in_(latest_ids)
            )
        )
    ).all()
    latest = {monitor_id: days for monitor_id, days in rows}
    for monitor in monitors:
        monitor.ssl_expiry_days = latest.get(monitor.id)
    return monitors


@router.get("", response_model=list[MonitorRead])
async def list_monitors(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[Monitor]:
    result = await db.scalars(
        select(Monitor).where(Monitor.org_id == org.id).order_by(Monitor.id)
    )
    return await _attach_latest_ssl_days(db, list(result.all()))


@router.post(
    "", response_model=MonitorRead, status_code=status.HTTP_201_CREATED
)
async def create_monitor(
    body: MonitorCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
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
    if body.escalation_policy_id is not None:
        await _check_escalation_policy(db, org, body.escalation_policy_id)
    monitor = Monitor(org_id=org.id, **body.model_dump())
    db.add(monitor)
    await db.flush()  # assign PK so the audit row can reference it
    await record_audit(
        db,
        org.id,
        "monitor.create",
        resource_type="monitor",
        resource_id=monitor.id,
        actor_user_id=actor_id,
        metadata={"name": monitor.name, "method": monitor.method},
        ip_address=ip_addr,
    )
    await db.commit()
    return (await _attach_latest_ssl_days(db, [monitor]))[0]


@router.get("/{monitor_id}", response_model=MonitorRead)
async def get_monitor(
    monitor_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> Monitor:
    monitor = await _get_org_monitor(db, org, monitor_id)
    return (await _attach_latest_ssl_days(db, [monitor]))[0]


@router.patch("/{monitor_id}", response_model=MonitorRead)
async def update_monitor(
    monitor_id: int,
    body: MonitorUpdateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> Monitor:
    monitor = await _get_org_monitor(db, org, monitor_id)
    updates = body.model_dump(exclude_unset=True)
    if updates.get("escalation_policy_id") is not None:
        await _check_escalation_policy(db, org, updates["escalation_policy_id"])
    for field, value in updates.items():
        setattr(monitor, field, value)
    await db.commit()
    return (await _attach_latest_ssl_days(db, [monitor]))[0]


@router.delete("/{monitor_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_monitor(
    monitor_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    monitor = await _get_org_monitor(db, org, monitor_id)
    await record_audit(
        db,
        org.id,
        "monitor.delete",
        resource_type="monitor",
        resource_id=monitor.id,
        actor_user_id=actor_id,
        metadata={"name": monitor.name},
        ip_address=ip_addr,
    )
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
    events = await apply_check_result(db, monitor, result)
    await db.commit()
    # Notify alert channels (Slack/email) on incident open/resolve transitions.
    await dispatch_alerts(db, org.id, events)
    # Stream the outcome to connected dashboards (no-op when Redis is down).
    for event_name, payload in events.live_events:
        await publish_org_event(org.id, event_name, payload)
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
    since = datetime.now(UTC) - timedelta(hours=24)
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
    degraded = sum(count for status_, count, _ in rows if status_ == "degraded")
    total = up + down + degraded
    latencies = [avg for status_, _, avg in rows if avg is not None]
    avg_latency = (
        round(sum(latencies) / len(latencies), 2) if latencies else None
    )
    return MonitorStats(
        monitor_id=monitor_id,
        total_checks=total,
        up_checks=up,
        down_checks=down,
        degraded_checks=degraded,
        # Degraded checks still count as available for uptime purposes.
        uptime_percent=round(100.0 * (up + degraded) / total, 2) if total else 100.0,
        avg_latency_ms=avg_latency,
        last_status=monitor.last_status,
    )
