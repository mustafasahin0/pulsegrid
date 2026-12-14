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

V15.4 adds a public ``text/calendar`` (.ics) feed per schedule: an
owner/admin mints a stable token (``POST /oncall/schedules/{id}/
calendar-token``; revoke via DELETE sets it NULL — rotation is
revoke + mint), and anyone holding the token can fetch
``GET /oncall/calendar/{token}.ics`` unauthenticated. The feed
carries one all-day VEVENT per day for the next 90 days naming the
responder at that day's handoff instant (an override covering that
instant wins), with stable UIDs ``<schedule-id>-<date>@pulsegrid``.
"""
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.core.maintenance import IcsEvent, to_ics
from app.models import OnCallOverride, OnCallSchedule, Organization
from app.schemas import (
    OnCallCalendarTokenRead,
    OnCallCurrent,
    OnCallOverrideCreateRequest,
    OnCallOverrideRead,
    OnCallResponder,
    OnCallScheduleCreateRequest,
    OnCallSchedulePatchRequest,
    OnCallScheduleRead,
)

router = APIRouter(prefix="/oncall-schedules", tags=["oncall"])
#: V15.4 token mint/revoke + the public feed (literal /oncall/... paths).
calendar_router = APIRouter(prefix="/oncall", tags=["oncall-calendar"])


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


def _pick_override(
    rows: list[OnCallOverride], instant: datetime
) -> OnCallOverride | None:
    """Latest override covering ``instant`` (rows newest-first), or None."""
    return next(
        (o for o in rows if _utc(o.starts_at) <= instant < _utc(o.ends_at)), None
    )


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
    return _pick_override(rows, now)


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
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> OnCallSchedule:
    schedule = await _get_org_schedule(db, org, schedule_id)
    updates = body.model_dump(exclude_unset=True)
    # Issue #216: capture the changed field NAMES now, before the
    # participants pop below — roster names/emails stay out of the audit
    # metadata (create records the roster COUNT only).
    changed = sorted(updates)
    if "participants" in updates:
        # Replaced wholesale via the model property (ordered JSON list).
        schedule.participants = updates.pop("participants")
    for field, value in updates.items():
        setattr(schedule, field, value)
    await record_audit(
        db,
        org.id,
        "oncall.update",
        resource_type="oncall_schedule",
        resource_id=schedule.id,
        actor_user_id=actor_id,
        # Same shape as create: roster COUNT only — participant names and
        # emails stay out of the durable metadata.
        metadata={
            "name": schedule.name,
            "participants": len(schedule.participants),
            "changed": changed,
        },
        ip_address=ip_addr,
    )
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


# --- V15.4: public .ics calendar feed -------------------------------------------

#: Feed horizon: one all-day event per day for the next 90 days.
CALENDAR_HORIZON_DAYS = 90


def _calendar_events(
    schedule: OnCallSchedule,
    override_rows: list[OnCallOverride],
    now: datetime,
) -> list[IcsEvent]:
    """Expand the next 90 days into per-day on-call events (V15.4).

    Each UTC date gets one all-day event naming whoever is on call
    at that date's handoff instant (``handoff_hour_utc``): an
    override covering the instant wins over the rotation slot.
    Days with no participants and no covering override are skipped.
    UIDs are stable per schedule+date so calendar clients
    de-duplicate repeat fetches.
    """
    participants = schedule.participants
    today = _utc(now).date()
    events: list[IcsEvent] = []
    for offset in range(CALENDAR_HORIZON_DAYS):
        day = today + timedelta(days=offset)
        day_start = datetime(day.year, day.month, day.day, tzinfo=UTC)
        instant = day_start + timedelta(hours=schedule.handoff_hour_utc)
        override = _pick_override(override_rows, instant)
        if override is not None:
            name = override.responder_name
            email = override.responder_email
            source = "override"
        elif participants:
            index, _ = _current_slot(
                schedule.created_at,
                schedule.rotation_type,
                schedule.handoff_hour_utc,
                len(participants),
                instant,
            )
            person = participants[index]
            name = str(person.get("name") or "Unknown")
            email = str(person.get("email") or "")
            source = "rotation"
        else:
            continue
        events.append(
            IcsEvent(
                uid=f"{schedule.id}-{day:%Y%m%d}@pulsegrid",
                dtstart=day_start,
                dtend=day_start + timedelta(days=1),
                summary=f"On call: {name}",
                description=(
                    f"Schedule: {schedule.name}\n"
                    f"Responder: {name} <{email}>\n"
                    f"Source: {source}"
                ),
                all_day=True,
            )
        )
    return events


@calendar_router.post(
    "/schedules/{schedule_id}/calendar-token",
    response_model=OnCallCalendarTokenRead,
)
async def mint_calendar_token(
    schedule_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> OnCallCalendarTokenRead:
    """Mint-or-return the schedule's public feed token (owner/admin).

    Stable across calls until revoked — minting again after a mint
    returns the same token; rotation is DELETE (revoke) + POST
    (mint). Issue #182: every call appends exactly one audit row —
    ``create`` on the first mint, ``reveal`` on a re-return, which hands
    the live bearer token back to the caller just the same. The token is
    never written to the audit log.
    """
    schedule = await _get_org_schedule(db, org, schedule_id)
    if not schedule.calendar_token:
        schedule.calendar_token = secrets.token_urlsafe(32)
        action = "oncall.calendar_token.create"
    else:
        # Re-returning the same live token is a credential retrieval too
        # (issue #182) — audit it instead of silently committing.
        action = "oncall.calendar_token.reveal"
    await record_audit(
        db,
        org.id,
        action,
        resource_type="oncall_schedule",
        resource_id=schedule.id,
        actor_user_id=actor_id,
        metadata={"name": schedule.name, "schedule_id": schedule.id},
        ip_address=ip_addr,
    )
    await db.commit()
    token = schedule.calendar_token
    return OnCallCalendarTokenRead(
        schedule_id=schedule.id,
        token=token,
        feed_path=f"/api/v1/oncall/calendar/{token}.ics",
    )


@calendar_router.delete(
    "/schedules/{schedule_id}/calendar-token",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def revoke_calendar_token(
    schedule_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Revoke the schedule's feed token (owner/admin; idempotent)."""
    schedule = await _get_org_schedule(db, org, schedule_id)
    if schedule.calendar_token:
        schedule.calendar_token = None
        await record_audit(
            db,
            org.id,
            "oncall.calendar_token.revoke",
            resource_type="oncall_schedule",
            resource_id=schedule.id,
            actor_user_id=actor_id,
            metadata={"name": schedule.name, "schedule_id": schedule.id},
            ip_address=ip_addr,
        )
    await db.commit()


@calendar_router.get("/calendar/{token}.ics", include_in_schema=False)
async def public_oncall_calendar(
    token: str, db: AsyncSession = Depends(get_db)
) -> Response:
    """RFC 5545 ``text/calendar`` feed for one schedule (V15.4).

    Public — no auth; possession of the token is the credential.
    Unknown/revoked tokens 404. nginx maps the pretty
    ``/status/oncall/{token}.ics`` URL onto this path.
    """
    schedule = await db.scalar(
        select(OnCallSchedule).where(OnCallSchedule.calendar_token == token)
    )
    if schedule is None:
        raise HTTPException(status_code=404, detail="Calendar feed not found")
    now = datetime.now(UTC)
    override_rows = (
        await db.scalars(
            select(OnCallOverride)
            .where(OnCallOverride.schedule_id == schedule.id)
            .order_by(OnCallOverride.starts_at.desc(), OnCallOverride.id.desc())
        )
    ).all()
    events = _calendar_events(schedule, list(override_rows), now)
    return Response(
        content=to_ics(
            events,
            "",
            dtstamp=now,
            calname=f"{schedule.name} on-call",
        ),
        media_type="text/calendar; charset=utf-8",
        headers={
            "Content-Disposition": (
                f'attachment; filename="pulsegrid-oncall-{schedule.id}.ics"'
            ),
            "Cache-Control": "max-age=60",
        },
    )
