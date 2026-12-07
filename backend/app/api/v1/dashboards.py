"""Custom dashboards & shareable views (V6.4).

Two routers live here:

* ``/api/v1/dashboards`` — org-scoped CRUD plus a live-data endpoint that
  computes each configured widget on demand.
* ``/api/v1/public/dashboards/{share_token}`` — read-only public view of
  dashboards explicitly marked ``is_public``. Unknown tokens and private
  dashboards both 404 with the same detail, so the token never becomes an
  oracle for "exists but switched off".

Widget specs are stored as JSON and never trusted: every spec is
re-validated through :class:`DashboardWidget` at compute time, and
malformed entries are skipped rather than failing the whole response.
"""
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.api.v1.slos import compute_slo_metrics
from app.core.database import get_db
from app.models import (
    CheckResult,
    CustomDashboard,
    Incident,
    Monitor,
    MonitorGroup,
    Organization,
    SloTarget,
)
from app.schemas import (
    CustomDashboardCreateRequest,
    CustomDashboardPatchRequest,
    CustomDashboardRead,
    DashboardDataResponse,
    DashboardWidget,
    PublicDashboardResponse,
    WidgetData,
)

router = APIRouter(prefix="/dashboards", tags=["dashboards"])
public_router = APIRouter(prefix="/public/dashboards", tags=["dashboards"])

# Heading shown when a widget spec doesn't override it with ``title``.
_DEFAULT_TITLES = {
    "uptime_summary": "Uptime summary",
    "open_incidents": "Open incidents",
    "slo_summary": "SLO summary",
    "monitor_group_status": "Monitor groups",
}

# Cap on the incident rows embedded in the open_incidents widget (the
# open_count / by_severity tallies still cover every open incident).
_MAX_INCIDENT_ROWS = 20


async def _get_org_dashboard(
    db: AsyncSession, org: Organization, dashboard_id: int
) -> CustomDashboard:
    dashboard = await db.get(CustomDashboard, dashboard_id)
    if dashboard is None or dashboard.org_id != org.id:
        raise HTTPException(status_code=404, detail="Dashboard not found")
    return dashboard


async def _validate_widget_scopes(
    db: AsyncSession, org: Organization, widgets: list[DashboardWidget]
) -> None:
    """Reject widget specs referencing monitors/groups outside the org."""
    for widget in widgets:
        if widget.monitor_id is not None:
            monitor = await db.get(Monitor, widget.monitor_id)
            if monitor is None or monitor.org_id != org.id:
                raise HTTPException(status_code=404, detail="Monitor not found")
        if widget.group_id is not None:
            group = await db.get(MonitorGroup, widget.group_id)
            if group is None or group.org_id != org.id:
                raise HTTPException(status_code=404, detail="Group not found")


def _monitor_filter(org: Organization, widget: DashboardWidget):
    """Monitor select predicate for a widget's scope (org / monitor / group)."""
    if widget.monitor_id is not None:
        return (Monitor.id == widget.monitor_id) & (Monitor.org_id == org.id)
    if widget.group_id is not None:
        return (Monitor.org_id == org.id) & (Monitor.group_id == widget.group_id)
    return Monitor.org_id == org.id


async def _uptime_summary(
    db: AsyncSession, org: Organization, widget: DashboardWidget
) -> dict[str, Any]:
    """Monitor-state counts plus 24h check uptime for the widget's scope.

    Follows the house convention (status page / SLOs): degraded checks
    count as good. ``uptime_pct_24h`` is None when there are no checks.
    """
    monitor_filter = _monitor_filter(org, widget)
    rows = (
        await db.execute(select(Monitor.id, Monitor.last_status).where(monitor_filter))
    ).all()
    up = sum(1 for _, status_value in rows if status_value == "up")
    down = sum(1 for _, status_value in rows if status_value == "down")
    degraded = sum(1 for _, status_value in rows if status_value == "degraded")

    cutoff = datetime.now(UTC) - timedelta(hours=24)
    counts = dict(
        (
            await db.execute(
                select(CheckResult.status, func.count())
                .join(Monitor, CheckResult.monitor_id == Monitor.id)
                .where(monitor_filter, CheckResult.checked_at >= cutoff)
                .group_by(CheckResult.status)
            )
        ).all()
    )
    checks_24h = sum(counts.values())
    good = counts.get("up", 0) + counts.get("degraded", 0)

    if widget.monitor_id is not None:
        scope = "monitor"
    elif widget.group_id is not None:
        scope = "group"
    else:
        scope = "org"

    return {
        "scope": scope,
        "total_monitors": len(rows),
        "up_monitors": up,
        "down_monitors": down,
        "degraded_monitors": degraded,
        "checks_24h": checks_24h,
        "uptime_pct_24h": round(100.0 * good / checks_24h, 2) if checks_24h else None,
    }


async def _open_incidents(
    db: AsyncSession, org: Organization, widget: DashboardWidget
) -> dict[str, Any]:
    """Open-incident count, severity breakdown and the newest incident rows."""
    filters = [Incident.org_id == org.id, Incident.status != "resolved"]
    if widget.monitor_id is not None:
        filters.append(Incident.monitor_id == widget.monitor_id)
    elif widget.group_id is not None:
        filters.append(
            Incident.monitor_id.in_(
                select(Monitor.id).where(
                    Monitor.org_id == org.id, Monitor.group_id == widget.group_id
                )
            )
        )

    open_count = (
        await db.execute(select(func.count()).select_from(Incident).where(*filters))
    ).scalar_one()
    severity_rows = (
        await db.execute(
            select(Incident.severity, func.count()).where(*filters).group_by(
                Incident.severity
            )
        )
    ).all()
    by_severity = {"critical": 0, "major": 0, "minor": 0}
    for severity, count in severity_rows:
        by_severity[severity] = count

    incident_rows = (
        await db.execute(
            select(Incident).where(*filters).order_by(Incident.started_at.desc()).limit(
                _MAX_INCIDENT_ROWS
            )
        )
    ).scalars().all()

    return {
        "open_count": open_count,
        "by_severity": by_severity,
        "incidents": [
            {
                "id": incident.id,
                "title": incident.title,
                "severity": incident.severity,
                "status": incident.status,
                "started_at": incident.started_at,
            }
            for incident in incident_rows
        ],
    }


async def _slo_summary(
    db: AsyncSession, org: Organization, widget: DashboardWidget
) -> dict[str, Any]:
    """Per-SLO live metrics reusing the shared error-budget math (V5.2)."""
    filters = [SloTarget.org_id == org.id]
    if widget.monitor_id is not None:
        filters.append(SloTarget.monitor_id == widget.monitor_id)
    elif widget.group_id is not None:
        filters.append(
            SloTarget.monitor_id.in_(
                select(Monitor.id).where(
                    Monitor.org_id == org.id, Monitor.group_id == widget.group_id
                )
            )
        )
    slos = (
        await db.execute(select(SloTarget).where(*filters).order_by(SloTarget.id))
    ).scalars().all()

    # Monitor names/intervals in one query (avoids per-row lazy loads).
    monitor_rows: dict[int, tuple[str | None, int]] = {}
    if slos:
        monitor_rows = {
            row[0]: (row[1], row[2])
            for row in (
                await db.execute(
                    select(Monitor.id, Monitor.name, Monitor.interval_seconds).where(
                        Monitor.id.in_([slo.monitor_id for slo in slos])
                    )
                )
            ).all()
        }

    tallies = {"healthy": 0, "warning": 0, "exhausted": 0}
    slo_rows: list[dict[str, Any]] = []
    for slo in slos:
        monitor_name, interval_seconds = monitor_rows.get(
            slo.monitor_id, (None, 60)
        )
        cutoff = datetime.now(UTC) - timedelta(days=slo.window_days)
        counts = {"total": 0, "up": 0, "degraded": 0, "down": 0}
        check_rows = (
            await db.execute(
                select(CheckResult.status, func.count())
                .where(
                    CheckResult.monitor_id == slo.monitor_id,
                    CheckResult.checked_at >= cutoff,
                )
                .group_by(CheckResult.status)
            )
        ).all()
        for status_value, count in check_rows:
            counts[status_value] = counts.get(status_value, 0) + count
            counts["total"] += count
        metrics = compute_slo_metrics(
            slo.target_pct, slo.window_days, slo.burn_rate_threshold, interval_seconds,
            counts,
        )
        tallies[metrics["status"]] = tallies.get(metrics["status"], 0) + 1
        slo_rows.append(
            {
                "id": slo.id,
                "name": slo.name,
                "monitor_name": monitor_name,
                "target_pct": slo.target_pct,
                "current_uptime_pct": metrics["current_uptime_pct"],
                "error_budget_remaining_pct": metrics["error_budget_remaining_pct"],
                "burn_rate": metrics["burn_rate"],
                "status": metrics["status"],
            }
        )

    return {
        "slo_count": len(slos),
        "healthy": tallies["healthy"],
        "warning": tallies["warning"],
        "exhausted": tallies["exhausted"],
        "slos": slo_rows,
    }


async def _monitor_group_status(
    db: AsyncSession, org: Organization, widget: DashboardWidget
) -> dict[str, Any]:
    """Per-group monitor tallies; group scope narrows to one group."""
    groups = (
        await db.execute(
            select(MonitorGroup)
            .where(MonitorGroup.org_id == org.id)
            .order_by(MonitorGroup.id)
        )
    ).scalars().all()
    if widget.group_id is not None:
        groups = [group for group in groups if group.id == widget.group_id]
    elif widget.monitor_id is not None:
        # A monitor-scoped widget shows only the group that monitor sits in.
        monitor = await db.get(Monitor, widget.monitor_id)
        groups = [
            group
            for group in groups
            if monitor is not None and group.id == monitor.group_id
        ]

    tally_rows = (
        await db.execute(
            select(Monitor.group_id, Monitor.last_status, func.count())
            .where(Monitor.org_id == org.id)
            .group_by(Monitor.group_id, Monitor.last_status)
        )
    ).all()
    tallies: dict[int | None, dict[str, int]] = {}
    for group_id, last_status, count in tally_rows:
        bucket = tallies.setdefault(
            group_id, {"up": 0, "down": 0, "degraded": 0, "total": 0}
        )
        bucket["total"] += count
        if last_status in ("up", "down", "degraded"):
            bucket[last_status] += count

    group_rows = []
    for group in groups:
        bucket = tallies.get(group.id, {"up": 0, "down": 0, "degraded": 0, "total": 0})
        group_rows.append(
            {
                "id": group.id,
                "name": group.name,
                "color": group.color,
                "up": bucket["up"],
                "down": bucket["down"],
                "degraded": bucket["degraded"],
                "total": bucket["total"],
            }
        )

    result: dict[str, Any] = {"groups": group_rows}
    if widget.group_id is None and widget.monitor_id is None:
        ungrouped = tallies.get(None, {"total": 0})
        result["ungrouped_monitors"] = ungrouped["total"]
    return result


async def _compute_widget(
    db: AsyncSession, org: Organization, spec: dict[str, Any]
) -> WidgetData | None:
    """Validate one stored widget spec and compute its live data.

    Malformed specs (unknown type, missing fields) are skipped rather than
    failing the whole response — ``widgets_json`` may predate a widget type
    being renamed or removed.
    """
    try:
        widget = DashboardWidget.model_validate(spec)
    except ValidationError:
        return None
    if widget.type == "uptime_summary":
        data = await _uptime_summary(db, org, widget)
    elif widget.type == "open_incidents":
        data = await _open_incidents(db, org, widget)
    elif widget.type == "slo_summary":
        data = await _slo_summary(db, org, widget)
    else:
        data = await _monitor_group_status(db, org, widget)
    return WidgetData(
        type=widget.type, title=widget.title or _DEFAULT_TITLES[widget.type], data=data
    )


@router.get("", response_model=list[CustomDashboardRead])
async def list_dashboards(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[CustomDashboard]:
    dashboards = (
        await db.scalars(
            select(CustomDashboard)
            .where(CustomDashboard.org_id == org.id)
            .order_by(CustomDashboard.created_at.desc(), CustomDashboard.id.desc())
        )
    ).all()
    return list(dashboards)


@router.post(
    "", response_model=CustomDashboardRead, status_code=status.HTTP_201_CREATED
)
async def create_dashboard(
    body: CustomDashboardCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> CustomDashboard:
    await _validate_widget_scopes(db, org, body.widgets)
    dashboard = CustomDashboard(
        org_id=org.id,
        name=body.name,
        description=body.description,
        is_public=False,
        share_token=secrets.token_urlsafe(24),
        created_by_id=actor_id,
    )
    dashboard.widgets = [widget.model_dump(exclude_none=True) for widget in body.widgets]
    db.add(dashboard)
    await db.flush()  # assign the PK so the audit row can reference it
    await record_audit(
        db,
        org.id,
        "dashboard.create",
        resource_type="dashboard",
        resource_id=dashboard.id,
        actor_user_id=actor_id,
        metadata={"name": dashboard.name, "widgets": len(dashboard.widgets)},
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(dashboard)
    return dashboard


@router.get("/{dashboard_id}", response_model=CustomDashboardRead)
async def get_dashboard(
    dashboard_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> CustomDashboard:
    return await _get_org_dashboard(db, org, dashboard_id)


@router.patch("/{dashboard_id}", response_model=CustomDashboardRead)
async def update_dashboard(
    dashboard_id: int,
    body: CustomDashboardPatchRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> CustomDashboard:
    dashboard = await _get_org_dashboard(db, org, dashboard_id)
    updates = body.model_dump(exclude_unset=True)
    # name and is_public are NOT NULL — an explicit null is a client error,
    # not a "clear" (description is the only clearable field).
    for field in ("name", "is_public"):
        if field in updates and updates[field] is None:
            raise HTTPException(status_code=422, detail=f"{field} cannot be null")
    # widgets is handled below (validated + re-scoped); explicit null is a
    # no-op — a dashboard always keeps its (possibly empty) widget list.
    widgets = updates.pop("widgets", None)
    if widgets is not None:
        specs = [DashboardWidget.model_validate(item) for item in widgets]
        await _validate_widget_scopes(db, org, specs)
        updates["widgets"] = [
            widget.model_dump(exclude_none=True) for widget in specs
        ]
    for field, value in updates.items():
        setattr(dashboard, field, value)
    await record_audit(
        db,
        org.id,
        "dashboard.update",
        resource_type="dashboard",
        resource_id=dashboard.id,
        actor_user_id=actor_id,
        metadata={"name": dashboard.name, "changed": sorted(updates)},
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(dashboard)
    return dashboard


@router.delete("/{dashboard_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_dashboard(
    dashboard_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    dashboard = await _get_org_dashboard(db, org, dashboard_id)
    dashboard_name = dashboard.name
    await db.delete(dashboard)
    await record_audit(
        db,
        org.id,
        "dashboard.delete",
        resource_type="dashboard",
        resource_id=dashboard.id,
        actor_user_id=actor_id,
        metadata={"name": dashboard_name},
        ip_address=ip_addr,
    )
    await db.commit()


@router.get("/{dashboard_id}/data", response_model=DashboardDataResponse)
async def get_dashboard_data(
    dashboard_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> DashboardDataResponse:
    dashboard = await _get_org_dashboard(db, org, dashboard_id)
    widgets: list[WidgetData] = []
    for spec in dashboard.widgets:
        widget_data = await _compute_widget(db, org, spec)
        if widget_data is not None:
            widgets.append(widget_data)
    return DashboardDataResponse(
        dashboard_id=dashboard.id,
        generated_at=datetime.now(UTC),
        widgets=widgets,
    )


@public_router.get("/{share_token}", response_model=PublicDashboardResponse)
async def get_public_dashboard(
    share_token: str,
    db: AsyncSession = Depends(get_db),
) -> PublicDashboardResponse:
    dashboard = (
        await db.scalars(
            select(CustomDashboard).where(
                CustomDashboard.share_token == share_token,
                CustomDashboard.is_public.is_(True),
            )
        )
    ).first()
    if dashboard is None:
        # Same 404 for unknown tokens and private dashboards — enumeration-safe.
        raise HTTPException(status_code=404, detail="Dashboard not found")
    org = await db.get(Organization, dashboard.org_id)
    widgets: list[WidgetData] = []
    for spec in dashboard.widgets:
        widget_data = await _compute_widget(db, org, spec)
        if widget_data is not None:
            widgets.append(widget_data)
    return PublicDashboardResponse(
        id=dashboard.id,
        name=dashboard.name,
        description=dashboard.description,
        org_name=org.name if org is not None else "",
        generated_at=datetime.now(UTC),
        widgets=widgets,
    )
