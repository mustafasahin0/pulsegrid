"""On-call schedules & rotation overrides (V5.4).

A schedule holds an ordered participant list and rotates the active
responder at fixed UTC handoff boundaries — every day (``daily``) or every
7 days on the schedule's creation weekday (``weekly``), at
``handoff_hour_utc``. ``GET /{id}/current`` resolves who is on call right
now: an active override (``starts_at <= now < ends_at``, latest wins)
takes precedence over the computed rotation slot.

Rotation math is stateless and anchored to ``created_at``: handoff #k
happens ``k`` steps after the first boundary and participant
``k % len(participants)`` covers slot ``k``.
"""
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.models import OnCallOverride, OnCallSchedule, Organization
from app.schemas import (
    OnCallCurrent,
    OnCallOverrideCreateRequest,
    OnCallOverrideRead,
    OnCallResponder,
    OnCallScheduleCreateRequest,
    OnCallSchedulePatchRequest,
    OnCallScheduleRead,
)

router = APIRouter(prefix="/oncall-schedules", tags=["oncall"])


def _utc(dt: datetime) -> datetime:
    """Normalize a datetime to aware UTC.

    SQLite strips tzinfo on read (and stores wall-clock), so naive
    datetimes coming out of the database are treated as UTC — the same
    convention as ``worker._as_utc``.
    """
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _first_handoff(created: datetime, hour: int, weekly: bool) -> datetime:
    """First handoff boundary strictly after ``created`` (all UTC).

    Daily rotations hand off every day at ``hour``; weekly rotations hand
    off every 7 days at ``hour`` on the schedule's creation weekday.
    """
    day = created.replace(hour=hour, minute=0, second=0, microsecond=0)
    if day <= created:
        day += timedelta(days=1)
    if weekly:
        # Shift forward to the next occurrence of the creation weekday.
        day += timedelta(days=(created.weekday() - day.weekday()) % 7)
    return day


def _current_slot(
    created: datetime,
    rotation_type: str,
    handoff_hour_utc: int,
    participant_count: int,
    now: datetime,
) -> tuple[int, datetime]:
    """(participant index, next handoff) for the slot active at ``now``.

    Pure function — ``now`` and ``created`` must be comparable (aware
    UTC). Callers only invoke it with ``participant_count >= 1``.
    """
    weekly = rotation_type == "weekly"
    first = _first_handoff(_utc(created), handoff_hour_utc, weekly)
    if now < first:
        return 0, first
    step = timedelta(days=7 if weekly else 1)
    k = int((now - first) // step)
    return k % participant_count, first + (k + 1) * step


async def _get_org_schedule(
    db: AsyncSession, org: Organization, schedule_id: int
) -> OnCallSchedule:
    schedule = await db.get(OnCallSchedule, schedule_id)
    if schedule is None or schedule.org_id != org.id:
        raise HTTPException(status_code=404, detail="On-call schedule not found")
    return schedule


async def _active_override(
    db: AsyncSession, schedule: OnCallSchedule, now: datetime
) -> OnCallOverride | None:
    """Latest override covering ``now``, or None."""
    rows = (
        await db.scalars(
            select(OnCallOverride)
            .where(OnCallOverride.schedule_id == schedule.id)
            .order_by(OnCallOverride.starts_at.desc(), OnCallOverride.id.desc())
        )
    ).all()
    return next(
        (o for o in rows if _utc(o.starts_at) <= now < _utc(o.ends_at)), None
    )


@router.get("", response_model=list[OnCallScheduleRead])
async def list_schedules(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[OnCallSchedule]:
    schedules = (
        await db.scalars(
            select(OnCallSchedule)
            .where(OnCallSchedule.org_id == org.id)
            .order_by(OnCallSchedule.id)
        )
    ).all()
    return list(schedules)


@router.post(
    "", response_model=OnCallScheduleRead, status_code=status.HTTP_201_CREATED
)
async def create_schedule(
    body: OnCallScheduleCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> OnCallSchedule:
    schedule = OnCallSchedule(
        org_id=org.id,
        name=body.name,
        timezone=body.timezone,
        rotation_type=body.rotation_type,
        handoff_hour_utc=body.handoff_hour_utc,
    )
    schedule.participants = [p.model_dump() for p in body.participants]
    db.add(schedule)
    await db.flush()  # assign PK so the audit row can reference it
    await record_audit(
        db,
        org.id,
        "oncall.create",
        resource_type="oncall_schedule",
        resource_id=schedule.id,
        actor_user_id=actor_id,
        metadata={
            "name": schedule.name,
            "rotation_type": schedule.rotation_type,
            "participants": len(schedule.participants),
        },
        ip_address=ip_addr,
    )
    await db.commit()
    return schedule


@router.patch("/{schedule_id}", response_model=OnCallScheduleRead)
async def update_schedule(
    schedule_id: int,
    body: OnCallSchedulePatchRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> OnCallSchedule:
    schedule = await _get_org_schedule(db, org, schedule_id)
    updates = body.model_dump(exclude_unset=True)
    if "participants" in updates:
        # Replaced wholesale via the model property (ordered JSON list).
        schedule.participants = updates.pop("participants")
    for field, value in updates.items():
        setattr(schedule, field, value)
    await db.commit()
    return schedule


@router.delete("/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_schedule(
    schedule_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    schedule = await _get_org_schedule(db, org, schedule_id)
    await record_audit(
        db,
        org.id,
        "oncall.delete",
        resource_type="oncall_schedule",
        resource_id=schedule.id,
        actor_user_id=actor_id,
        metadata={"name": schedule.name},
        ip_address=ip_addr,
    )
    await db.delete(schedule)
    await db.commit()


@router.get(
    "/{schedule_id}/overrides", response_model=list[OnCallOverrideRead]
)
async def list_overrides(
    schedule_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[OnCallOverride]:
    schedule = await _get_org_schedule(db, org, schedule_id)
    rows = (
        await db.scalars(
            select(OnCallOverride)
            .where(OnCallOverride.schedule_id == schedule.id)
            .order_by(OnCallOverride.starts_at.desc(), OnCallOverride.id.desc())
        )
    ).all()
    return list(rows)


@router.post(
    "/{schedule_id}/overrides",
    response_model=OnCallOverrideRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_override(
    schedule_id: int,
    body: OnCallOverrideCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> OnCallOverride:
    schedule = await _get_org_schedule(db, org, schedule_id)
    override = OnCallOverride(
        schedule_id=schedule.id,
        responder_name=body.responder_name,
        responder_email=body.responder_email,
        # Store UTC wall-clock so SQLite (which drops offsets) stays consistent.
        starts_at=_utc(body.starts_at),
        ends_at=_utc(body.ends_at),
        reason=body.reason,
    )
    db.add(override)
    await db.commit()
    return override


@router.delete(
    "/{schedule_id}/overrides/{override_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_override(
    schedule_id: int,
    override_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> None:
    schedule = await _get_org_schedule(db, org, schedule_id)
    override = await db.get(OnCallOverride, override_id)
    if override is None or override.schedule_id != schedule.id:
        raise HTTPException(status_code=404, detail="Override not found")
    await db.delete(override)
    await db.commit()


@router.get("/{schedule_id}/current", response_model=OnCallCurrent)
async def get_current(
    schedule_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> OnCallCurrent:
    schedule = await _get_org_schedule(db, org, schedule_id)
    now = datetime.now(UTC)

    override = await _active_override(db, schedule, now)
    if override is not None:
        return OnCallCurrent(
            schedule_id=schedule.id,
            responder=OnCallResponder(
                name=override.responder_name, email=override.responder_email
            ),
            source="override",
            active_override=OnCallOverrideRead.model_validate(override),
            next_handoff_at=_utc(override.ends_at),
        )

    participants = schedule.participants
    if not participants:
        return OnCallCurrent(
            schedule_id=schedule.id,
            responder=None,
            source="none",
            active_override=None,
            next_handoff_at=None,
        )
    index, next_handoff = _current_slot(
        schedule.created_at,
        schedule.rotation_type,
        schedule.handoff_hour_utc,
        len(participants),
        now,
    )
    person = participants[index]
    return OnCallCurrent(
        schedule_id=schedule.id,
        responder=OnCallResponder(
            name=str(person.get("name") or "Unknown"),
            email=str(person.get("email") or ""),
        ),
        source="rotation",
        active_override=None,
        next_handoff_at=next_handoff,
    )
