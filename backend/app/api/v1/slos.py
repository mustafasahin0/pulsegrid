"""V5.2: SLOs & error budgets.

CRUD for the org's service-level objectives (``/api/v1/slos``). Every
response carries live metrics computed from CheckResult rows in the
trailing ``window_days``: current uptime, error-budget minutes (total /
remaining / remaining %), burn rate and a healthy / warning / exhausted
status.

The math mirrors the V3.4 SLA report: ``degraded`` checks count as good,
and each down check CYCLE represents one monitor interval of downtime
(issue #185: a cycle, not a per-region row — a multi-region monitor
writes one row per region per cycle sharing a ``checked_at`` stamp).
Status rules: an exhausted budget (remaining <= 0) wins first; otherwise
a burn rate at or above the SLO's threshold flags "warning".
"""
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.models import CheckResult, Monitor, Organization, SloTarget
from app.schemas import (
    SloTargetCreateRequest,
    SloTargetRead,
    SloTargetUpdateRequest,
)

router = APIRouter(prefix="/slos", tags=["slos"])


async def _get_org_slo(
    db: AsyncSession, org: Organization, slo_id: int
) -> SloTarget:
    slo = await db.get(SloTarget, slo_id)
    if slo is None or slo.org_id != org.id:
        raise HTTPException(status_code=404, detail="SLO not found")
    return slo


async def _get_org_monitor(
    db: AsyncSession, org: Organization, monitor_id: int
) -> Monitor:
    monitor = await db.get(Monitor, monitor_id)
    if monitor is None or monitor.org_id != org.id:
        raise HTTPException(status_code=404, detail="Monitor not found")
    return monitor


def compute_slo_metrics(
    target_pct: float,
    window_days: int,
    burn_rate_threshold: float,
    interval_seconds: int,
    counts: dict[str, int],
    down_cycles: int,
) -> dict[str, object]:
    """Error-budget math for one SLO window (pure — unit-testable).

    ``counts`` holds CheckResult tallies for the window: ``total``, ``up``,
    ``degraded`` and ``down``. ``down_cycles`` is the number of DOWN
    check cycles in the window — distinct ``checked_at`` stamps carrying a
    ``down`` row (issue #185). A multi-region monitor writes one row per
    region per cycle and every row of a cycle shares one stamp, so
    downtime must be priced per cycle (``down_cycles``), never per region
    row (``counts["down"]``), or a 3-region monitor burns 3x its budget
    for the same physical outage. Returns the computed fields of
    :class:`app.schemas.SloTargetRead`.

    Burn rate is the ratio of the actual unavailability rate to the
    unavailability the target allows (1.0 = exactly on target), so it can
    cross ``burn_rate_threshold`` while budget remains — the "warning"
    signal. Remaining minutes instead track physical downtime (down
    cycles x monitor interval), so "exhausted" reflects real outage time.
    """
    total = counts["total"]
    good = counts["up"] + counts["degraded"]

    total_minutes = window_days * 1440 * (100.0 - target_pct) / 100.0
    downtime_minutes = down_cycles * interval_seconds / 60.0
    remaining_minutes = total_minutes - downtime_minutes

    if total:
        uptime_pct = round(100.0 * good / total, 2)
        burn = round((100.0 * (total - good) / total) / (100.0 - target_pct), 4)
    else:
        uptime_pct = None
        burn = 0.0

    if remaining_minutes <= 0:
        slo_status = "exhausted"
    elif burn >= burn_rate_threshold:
        slo_status = "warning"
    else:
        slo_status = "healthy"

    return {
        "current_uptime_pct": uptime_pct,
        "error_budget_total_minutes": round(total_minutes, 2),
        "error_budget_remaining_minutes": round(remaining_minutes, 2),
        "error_budget_remaining_pct": round(
            100.0 * remaining_minutes / total_minutes, 2
        ),
        "burn_rate": burn,
        "status": slo_status,
    }


async def _read(
    db: AsyncSession, slo: SloTarget, monitor: Monitor
) -> SloTargetRead:
    """Build the response for one SLO with metrics from its live window."""
    cutoff = datetime.now(UTC) - timedelta(days=slo.window_days)
    rows = (
        await db.execute(
            select(
                CheckResult.status,
                func.count(),
                # Issue #185: distinct checked_at stamps per status group.
                # All per-region rows of one cycle share one stamp (worker
                # V4.3), so the "down" group's distinct count is the number
                # of down CYCLES in the window — the unit downtime is
                # priced in, not region rows (mirrors
                # worker._consecutive_down_cycles).
                func.count(func.distinct(CheckResult.checked_at)),
            )
            .where(
                CheckResult.monitor_id == slo.monitor_id,
                CheckResult.checked_at >= cutoff,
            )
            .group_by(CheckResult.status)
        )
    ).all()
    counts = {"total": 0, "up": 0, "degraded": 0, "down": 0}
    down_cycles = 0
    for check_status, count, distinct_stamps in rows:
        counts["total"] += count
        if check_status in counts:
            counts[check_status] += count
        if check_status == "down":
            down_cycles = distinct_stamps
    metrics = compute_slo_metrics(
        slo.target_pct,
        slo.window_days,
        slo.burn_rate_threshold,
        monitor.interval_seconds,
        counts,
        down_cycles,
    )
    return SloTargetRead(
        id=slo.id,
        org_id=slo.org_id,
        monitor_id=slo.monitor_id,
        monitor_name=monitor.name,
        name=slo.name,
        target_pct=slo.target_pct,
        window_days=slo.window_days,
        burn_rate_threshold=slo.burn_rate_threshold,
        created_at=slo.created_at,
        **metrics,  # type: ignore[arg-type]
    )


# --- Authenticated CRUD ----------------------------------------------------------


@router.get("", response_model=list[SloTargetRead])
async def list_slos(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[SloTargetRead]:
    result = await db.scalars(
        select(SloTarget)
        .where(SloTarget.org_id == org.id)
        .options(selectinload(SloTarget.monitor))
        .order_by(SloTarget.id)
    )
    return [await _read(db, slo, slo.monitor) for slo in result.all()]


@router.post(
    "", response_model=SloTargetRead, status_code=status.HTTP_201_CREATED
)
async def create_slo(
    body: SloTargetCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> SloTargetRead:
    monitor = await _get_org_monitor(db, org, body.monitor_id)
    slo = SloTarget(
        org_id=org.id,
        monitor_id=monitor.id,
        name=body.name,
        target_pct=body.target_pct,
        window_days=body.window_days,
        burn_rate_threshold=body.burn_rate_threshold,
    )
    db.add(slo)
    await db.flush()  # assign PK so the audit row can reference it
    await record_audit(
        db,
        org.id,
        "slo.create",
        resource_type="slo",
        resource_id=slo.id,
        actor_user_id=actor_id,
        metadata={
            "name": slo.name,
            "monitor_id": monitor.id,
            "target_pct": slo.target_pct,
            "window_days": slo.window_days,
        },
        ip_address=ip_addr,
    )
    await db.commit()
    return await _read(db, slo, monitor)


@router.patch("/{slo_id}", response_model=SloTargetRead)
async def update_slo(
    slo_id: int,
    body: SloTargetUpdateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> SloTargetRead:
    slo = await _get_org_slo(db, org, slo_id)
    updates = body.model_dump(exclude_unset=True)
    # Resolve the monitor for the response explicitly — lazy-loading the
    # relationship would trip MissingGreenlet under async.
    monitor: Monitor | None = None
    if "monitor_id" in updates:
        monitor = await _get_org_monitor(db, org, updates.pop("monitor_id"))
        slo.monitor_id = monitor.id
    else:
        monitor = await db.get(Monitor, slo.monitor_id)
    if monitor is None:  # defensive: orphaned row without FK enforcement
        raise HTTPException(status_code=404, detail="Monitor not found")
    for field, value in updates.items():
        setattr(slo, field, value)
    await db.commit()
    return await _read(db, slo, monitor)


@router.delete("/{slo_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_slo(
    slo_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    slo = await _get_org_slo(db, org, slo_id)
    await record_audit(
        db,
        org.id,
        "slo.delete",
        resource_type="slo",
        resource_id=slo.id,
        actor_user_id=actor_id,
        metadata={"name": slo.name},
        ip_address=ip_addr,
    )
    await db.delete(slo)
    await db.commit()
