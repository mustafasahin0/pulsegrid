"""Maintenance windows: schedule/cancel planned-maintenance periods (V3.2).

While a window is active it suppresses incident opening (and the alerts
derived from it) for the monitors it covers — a window with ``monitor_id``
set covers one monitor, a NULL ``monitor_id`` covers the whole org. Checks
keep running and recording results regardless.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org, get_current_user
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.models import MaintenanceWindow, Monitor, Organization, User
from app.schemas import (
    MaintenanceWindowCreateRequest,
    MaintenanceWindowRead,
)

router = APIRouter(prefix="/maintenance-windows", tags=["maintenance"])


@router.get("", response_model=list[MaintenanceWindowRead])
async def list_maintenance_windows(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[MaintenanceWindow]:
    rows = await db.scalars(
        select(MaintenanceWindow)
        .where(MaintenanceWindow.org_id == org.id)
        .order_by(MaintenanceWindow.starts_at.desc())
    )
    return list(rows.all())


@router.post(
    "",
    response_model=MaintenanceWindowRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_maintenance_window(
    body: MaintenanceWindowCreateRequest,
    org: Organization = Depends(get_current_org),
    user: User = Depends(get_current_user),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> MaintenanceWindow:
    if body.monitor_id is not None:
        monitor = await db.get(Monitor, body.monitor_id)
        if monitor is None or monitor.org_id != org.id:
            raise HTTPException(status_code=404, detail="Monitor not found")
    window = MaintenanceWindow(
        org_id=org.id,
        monitor_id=body.monitor_id,
        title=body.title,
        starts_at=body.starts_at,
        ends_at=body.ends_at,
        created_by=user.id,
    )
    db.add(window)
    await db.flush()  # assign PK so the audit row can reference it
    await record_audit(
        db,
        org.id,
        "maintenance_window.create",
        resource_type="maintenance_window",
        resource_id=window.id,
        actor_user_id=actor_id,
        metadata={"title": window.title, "monitor_id": window.monitor_id},
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(window)
    return window


@router.delete("/{window_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_maintenance_window(
    window_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    window = await db.get(MaintenanceWindow, window_id)
    if window is None or window.org_id != org.id:
        raise HTTPException(
            status_code=404, detail="Maintenance window not found"
        )
    await record_audit(
        db,
        org.id,
        "maintenance_window.delete",
        resource_type="maintenance_window",
        resource_id=window.id,
        actor_user_id=actor_id,
        metadata={"title": window.title},
        ip_address=ip_addr,
    )
    await db.delete(window)
    await db.commit()
