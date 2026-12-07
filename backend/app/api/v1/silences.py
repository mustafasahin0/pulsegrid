"""Alert silences & notification suppression (V6.1).

A silence suppresses incident alert dispatch — alert channels and
status-page subscribers — while its window is active (``starts_at <= now
<= ends_at`` and ``is_active``). Scope filters: ``monitor_id`` NULL is
org-wide (a value covers only that monitor); ``match_severity`` NULL
covers every severity. ``GET /active`` lists the silences suppressing
right now; ``POST /{id}/expire`` ends one early (``is_active`` flips to
false — the window is kept for the audit trail). Dispatch-time matching
lives in ``worker.is_alert_silenced``.
"""
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org, get_current_user
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.models import AlertSilence, Monitor, Organization, User
from app.schemas import (
    AlertSilenceCreateRequest,
    AlertSilencePatchRequest,
    AlertSilenceRead,
)

router = APIRouter(prefix="/silences", tags=["silences"])


def _utc(dt: datetime) -> datetime:
    """Normalize a datetime to aware UTC.

    SQLite strips tzinfo on read (and stores wall-clock), so naive
    datetimes coming out of the database are treated as UTC — the same
    convention as ``worker._as_utc`` and ``oncall._utc``.
    """
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


async def _get_org_silence(
    db: AsyncSession, org: Organization, silence_id: int
) -> AlertSilence:
    silence = await db.get(AlertSilence, silence_id)
    if silence is None or silence.org_id != org.id:
        raise HTTPException(status_code=404, detail="Silence not found")
    return silence


async def _check_monitor(db: AsyncSession, org: Organization, monitor_id: int | None) -> None:
    if monitor_id is not None:
        monitor = await db.get(Monitor, monitor_id)
        if monitor is None or monitor.org_id != org.id:
            raise HTTPException(status_code=404, detail="Monitor not found")


@router.get("", response_model=list[AlertSilenceRead])
async def list_silences(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[AlertSilence]:
    rows = await db.scalars(
        select(AlertSilence)
        .where(AlertSilence.org_id == org.id)
        .order_by(AlertSilence.starts_at.desc(), AlertSilence.id.desc())
    )
    return list(rows.all())


@router.get("/active", response_model=list[AlertSilenceRead])
async def list_active_silences(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[AlertSilence]:
    """Silences suppressing right now: active and window covering ``now``."""
    now = datetime.now(UTC)
    rows = await db.scalars(
        select(AlertSilence)
        .where(
            AlertSilence.org_id == org.id,
            AlertSilence.is_active.is_(True),
            AlertSilence.starts_at <= now,
            AlertSilence.ends_at >= now,
        )
        .order_by(AlertSilence.ends_at)
    )
    return list(rows.all())


@router.post(
    "",
    response_model=AlertSilenceRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_silence(
    body: AlertSilenceCreateRequest,
    org: Organization = Depends(get_current_org),
    user: User = Depends(get_current_user),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> AlertSilence:
    await _check_monitor(db, org, body.monitor_id)
    silence = AlertSilence(
        org_id=org.id,
        name=body.name,
        monitor_id=body.monitor_id,
        match_severity=body.match_severity,
        reason=body.reason,
        # Store UTC wall-clock so SQLite (which drops offsets) stays consistent.
        starts_at=_utc(body.starts_at),
        ends_at=_utc(body.ends_at),
        created_by_id=user.id,
    )
    db.add(silence)
    await db.flush()  # assign PK so the audit row can reference it
    await record_audit(
        db,
        org.id,
        "silence.create",
        resource_type="alert_silence",
        resource_id=silence.id,
        actor_user_id=actor_id,
        metadata={
            "name": silence.name,
            "monitor_id": silence.monitor_id,
            "match_severity": silence.match_severity,
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(silence)
    return silence


@router.patch("/{silence_id}", response_model=AlertSilenceRead)
async def update_silence(
    silence_id: int,
    body: AlertSilencePatchRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> AlertSilence:
    silence = await _get_org_silence(db, org, silence_id)
    updates = body.model_dump(exclude_unset=True)
    if "monitor_id" in updates:
        await _check_monitor(db, org, updates["monitor_id"])
    changed: dict[str, object] = {}
    for field, value in updates.items():
        if field in ("starts_at", "ends_at"):
            # Explicit null on a required bound is a no-op, not a wipe.
            if value is None:
                continue
            value = _utc(value)
        setattr(silence, field, value)
        changed[field] = value
    if _utc(silence.ends_at) <= _utc(silence.starts_at):
        raise HTTPException(
            status_code=422, detail="ends_at must be after starts_at"
        )
    await record_audit(
        db,
        org.id,
        "silence.update",
        resource_type="alert_silence",
        resource_id=silence.id,
        actor_user_id=actor_id,
        metadata={"name": silence.name, "changed": sorted(changed)},
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(silence)
    return silence


@router.post("/{silence_id}/expire", response_model=AlertSilenceRead)
async def expire_silence(
    silence_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> AlertSilence:
    """Deactivate a silence early — stops suppressing immediately."""
    silence = await _get_org_silence(db, org, silence_id)
    silence.is_active = False
    await record_audit(
        db,
        org.id,
        "silence.expire",
        resource_type="alert_silence",
        resource_id=silence.id,
        actor_user_id=actor_id,
        metadata={
            "name": silence.name,
            "suppressed_count": silence.suppressed_count,
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(silence)
    return silence


@router.delete("/{silence_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_silence(
    silence_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    silence = await _get_org_silence(db, org, silence_id)
    await record_audit(
        db,
        org.id,
        "silence.delete",
        resource_type="alert_silence",
        resource_id=silence.id,
        actor_user_id=actor_id,
        metadata={"name": silence.name, "suppressed_count": silence.suppressed_count},
        ip_address=ip_addr,
    )
    await db.delete(silence)
    await db.commit()
