"""Maintenance windows: schedule/cancel planned-maintenance periods (V3.2).

While a window is active it suppresses incident opening (and the alerts
derived from it) for the monitors it covers — a window with ``monitor_id``
set covers one monitor, a NULL ``monitor_id`` covers the whole org. Checks
keep running and recording results regardless.

V13.1 adds recurrence: a template row (``recurrence != 'none'``,
``parent_id`` NULL) defines the rule and is occurrence #1; later
occurrences are materialized as ordinary rows pointing at the template via
``parent_id``. The list endpoint hides occurrences by default (pass
``include_occurrences=true`` to see them), PATCH/DELETE operate on the
series, and ``GET /{id}/occurrences`` previews the rule without touching
the database.

V13.2 adds two window flags (``is_public`` — shown on the org's status
page, ``notify_subscribers`` — the worker plans email notices) and the
``GET /notices`` endpoint listing the planned maintenance notices.

V13.3 adds ``GET /calendar`` — every maintenance occurrence (one-offs,
materialized series occurrences and virtual expansions of templates the
worker has not materialized yet) overlapping a date range, for the
dashboard month-calendar view.
"""
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org, get_current_user
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.core.maintenance import (
    RECURRING_RECURRENCES,
    as_utc,
    expand_occurrences,
    next_occurrence_at,
    normalize_days_csv,
)
from app.models import MaintenanceNotice, MaintenanceWindow, Monitor, Organization, User
from app.schemas import (
    MAX_MAINTENANCE_DURATION,
    MaintenanceCalendarEvent,
    MaintenanceNoticeRead,
    MaintenanceOccurrencePreview,
    MaintenanceWindowCreateRequest,
    MaintenanceWindowPatchRequest,
    MaintenanceWindowRead,
)
from app.worker import materialize_maintenance_occurrences, plan_maintenance_notices

router = APIRouter(prefix="/maintenance-windows", tags=["maintenance"])

#: Longest ``until`` the occurrence-preview endpoint accepts, in days.
MAX_PREVIEW_DAYS = 365

#: Longest calendar range the ``/calendar`` endpoint accepts, in days.
MAX_CALENDAR_DAYS = 366

#: Cap on virtual occurrences expanded per template — covers a daily rule
#: across the widest allowed calendar range.
_CALENDAR_EXPANSION_LIMIT = 500

#: Fields a PATCH may change that require re-materializing the series.
_SCHEDULE_FIELDS = (
    "starts_at",
    "ends_at",
    "monitor_id",
    "recurrence",
    "recurrence_interval",
    "recurrence_days",
    "recurrence_until",
)


def _window_read(window: MaintenanceWindow, now: datetime) -> MaintenanceWindowRead:
    """ORM row -> read schema, with ``next_occurrence_at`` filled in."""
    read = MaintenanceWindowRead.model_validate(window)
    if window.recurrence in RECURRING_RECURRENCES:
        read.next_occurrence_at = next_occurrence_at(
            window.starts_at,
            window.ends_at,
            window.recurrence,
            window.recurrence_interval,
            window.recurrence_days,
            window.recurrence_until,
            now=now,
        )
    return read


async def _get_org_window(db: AsyncSession, org: Organization, window_id: int):
    window = await db.get(MaintenanceWindow, window_id)
    if window is None or window.org_id != org.id:
        raise HTTPException(status_code=404, detail="Maintenance window not found")
    return window


@router.get("", response_model=list[MaintenanceWindowRead])
async def list_maintenance_windows(
    org: Organization = Depends(get_current_org),
    include_occurrences: bool = Query(
        default=False,
        description="Include materialized occurrences of recurring templates",
    ),
    db: AsyncSession = Depends(get_db),
) -> list[MaintenanceWindowRead]:
    stmt = select(MaintenanceWindow).where(MaintenanceWindow.org_id == org.id)
    if not include_occurrences:
        stmt = stmt.where(MaintenanceWindow.parent_id.is_(None))
    rows = (await db.scalars(stmt.order_by(MaintenanceWindow.starts_at.desc()))).all()
    now = datetime.now(UTC)
    return [_window_read(window, now) for window in rows]


@router.get("/notices", response_model=list[MaintenanceNoticeRead])
async def list_maintenance_notices(
    org: Organization = Depends(get_current_org),
    window_id: int | None = Query(default=None, description="Filter by window"),
    notice_status: str | None = Query(
        default=None,
        alias="status",
        description="Filter by delivery status (pending|sent|failed|skipped)",
    ),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> list[MaintenanceNoticeRead]:
    """Planned maintenance notices for the org, newest first (V13.2)."""
    stmt = select(MaintenanceNotice).where(MaintenanceNotice.org_id == org.id)
    if window_id is not None:
        stmt = stmt.where(MaintenanceNotice.window_id == window_id)
    if notice_status is not None:
        stmt = stmt.where(MaintenanceNotice.status == notice_status)
    rows = (
        await db.scalars(
            stmt.order_by(
                MaintenanceNotice.scheduled_for.desc(), MaintenanceNotice.id.desc()
            ).limit(limit)
        )
    ).all()
    return list(rows)


def _event_status(start: datetime, end: datetime, now: datetime) -> str:
    """Lifecycle label for one occurrence relative to ``now``."""
    if end < now:
        return "ended"
    if start > now:
        return "upcoming"
    return "active"


@router.get("/calendar", response_model=list[MaintenanceCalendarEvent])
async def maintenance_calendar(
    org: Organization = Depends(get_current_org),
    start: datetime | None = Query(
        default=None,
        description="Range start (defaults to the first of the current month)",
    ),
    end: datetime | None = Query(
        default=None,
        description="Range end (defaults to the first of the next month)",
    ),
    db: AsyncSession = Depends(get_db),
) -> list[MaintenanceCalendarEvent]:
    """Every maintenance occurrence overlapping ``start..end`` (V13.3).

    One-off windows contribute a single event; recurring templates
    contribute their materialized occurrences *plus* a virtual expansion of
    the rule, so the calendar is correct even before the worker has
    materialized the series. Events are deduped by start time, enriched
    with the monitor name, and sorted chronologically.
    """
    now = datetime.now(UTC)
    if start is None or end is None:
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        if end is None:
            end = (
                month_start.replace(year=month_start.year + 1, month=1)
                if month_start.month == 12
                else month_start.replace(month=month_start.month + 1)
            )
        if start is None:
            start = month_start
    start = as_utc(start)
    end = as_utc(end)
    if end <= start:
        raise HTTPException(status_code=422, detail="end must be after start")
    if end - start > timedelta(days=MAX_CALENDAR_DAYS):
        raise HTTPException(
            status_code=422,
            detail=f"range must be at most {MAX_CALENDAR_DAYS} days",
        )

    windows = (
        await db.scalars(
            select(MaintenanceWindow).where(MaintenanceWindow.org_id == org.id)
        )
    ).all()
    monitor_rows = (
        await db.execute(
            select(Monitor.id, Monitor.name).where(Monitor.org_id == org.id)
        )
    ).all()
    monitor_names = dict(monitor_rows)

    children_by_parent: dict[int, list[MaintenanceWindow]] = {}
    for window in windows:
        if window.parent_id is not None:
            children_by_parent.setdefault(window.parent_id, []).append(window)
    recurring_ids = {
        window.id
        for window in windows
        if window.parent_id is None and window.recurrence in RECURRING_RECURRENCES
    }

    events: list[MaintenanceCalendarEvent] = []

    def add(
        window: MaintenanceWindow,
        occ_start: datetime,
        occ_end: datetime,
        recurring: bool,
    ) -> None:
        if occ_start > end or occ_end < start:
            return  # does not overlap the requested range
        events.append(
            MaintenanceCalendarEvent(
                id=window.id,
                occurrence_start=occ_start,
                title=window.title,
                starts_at=occ_start,
                ends_at=occ_end,
                monitor_id=window.monitor_id,
                monitor_name=(
                    monitor_names.get(window.monitor_id)
                    if window.monitor_id is not None
                    else None
                ),
                is_recurring=recurring,
                status=_event_status(occ_start, occ_end, now),
            )
        )

    for window in windows:
        if window.parent_id is not None:
            # Occurrence rows are emitted through their template — unless
            # the template is gone or no longer recurring (rule downgraded),
            # in which case the historical rows stand on their own.
            if window.parent_id not in recurring_ids:
                add(window, as_utc(window.starts_at), as_utc(window.ends_at), True)
            continue
        if window.recurrence not in RECURRING_RECURRENCES:
            add(window, as_utc(window.starts_at), as_utc(window.ends_at), False)
            continue
        # Template row: occurrence #1, then the materialized children, then
        # virtual expansions for anything the worker has not created yet.
        add(window, as_utc(window.starts_at), as_utc(window.ends_at), True)
        virtual = expand_occurrences(
            window.starts_at,
            window.ends_at,
            window.recurrence,
            window.recurrence_interval,
            window.recurrence_days,
            window.recurrence_until,
            until=end,
            limit=_CALENDAR_EXPANSION_LIMIT,
            # Anchor at the requested range, not the template's start
            # (Issue #160): the 500 cap used to count occurrences from
            # starts_at, so very old series vanished from the calendar
            # view. One template duration before the range start is the
            # longest an occurrence can begin before the range and still
            # overlap it (occurrences preserve the template's duration).
            after=start - (as_utc(window.ends_at) - as_utc(window.starts_at)),
        )
        virtual_starts = {occ_start for occ_start, _ in virtual}
        for child in children_by_parent.get(window.id, []):
            child_start = as_utc(child.starts_at)
            if child_start in virtual_starts:
                continue  # already covered by the virtual expansion
            add(child, child_start, as_utc(child.ends_at), True)
        for occ_start, occ_end in virtual:
            add(window, occ_start, occ_end, True)

    events.sort(key=lambda event: (event.occurrence_start, event.id))
    return events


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
) -> MaintenanceWindowRead:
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
        recurrence=body.recurrence,
        recurrence_interval=body.recurrence_interval,
        recurrence_days=body.recurrence_days,
        recurrence_until=body.recurrence_until,
        is_public=body.is_public,
        notify_subscribers=body.notify_subscribers,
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
        metadata={
            "title": window.title,
            "monitor_id": window.monitor_id,
            "recurrence": window.recurrence,
        },
        ip_address=ip_addr,
    )
    # Materialize the next 90 days of occurrences right away so the series
    # suppresses alerts without waiting for the next worker cycle. Plan the
    # subscriber notices for the same horizon immediately (V13.2).
    await materialize_maintenance_occurrences(db)
    await plan_maintenance_notices(db)
    await db.commit()
    await db.refresh(window)
    return _window_read(window, datetime.now(UTC))


@router.patch(
    "/{window_id}",
    response_model=MaintenanceWindowRead,
)
async def patch_maintenance_window(
    window_id: int,
    body: MaintenanceWindowPatchRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> MaintenanceWindowRead:
    window = await _get_org_window(db, org, window_id)
    if window.parent_id is not None:
        raise HTTPException(
            status_code=400,
            detail="Edit the series, not an occurrence",
        )
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        return _window_read(window, datetime.now(UTC))

    # Merge onto the current state and validate the whole rule together.
    merged = {
        name: changes.get(name, getattr(window, name))
        for name in (
            "title",
            "monitor_id",
            "starts_at",
            "ends_at",
            "recurrence",
            "recurrence_interval",
            "recurrence_days",
            "recurrence_until",
        )
    }
    starts_at = as_utc(merged["starts_at"])
    ends_at = as_utc(merged["ends_at"])
    if ends_at <= starts_at:
        raise HTTPException(
            status_code=422, detail="ends_at must be after starts_at"
        )
    if ends_at - starts_at > MAX_MAINTENANCE_DURATION:
        raise HTTPException(
            status_code=422,
            detail="maintenance window duration must be 30 days or less",
        )
    merged["recurrence_days"] = normalize_days_csv(merged["recurrence_days"])
    if merged["recurrence"] == "weekly" and not merged["recurrence_days"]:
        raise HTTPException(
            status_code=422,
            detail=(
                "weekly recurrence requires at least one valid weekday "
                "(mon,tue,wed,thu,fri,sat,sun)"
            ),
        )
    if merged["recurrence_until"] is not None:
        recurrence_until = as_utc(merged["recurrence_until"])
        if recurrence_until <= starts_at:
            raise HTTPException(
                status_code=422,
                detail="recurrence_until must be after starts_at",
            )
        merged["recurrence_until"] = recurrence_until
    if merged["recurrence"] == "none" and (
        merged["recurrence_interval"] != 1
        or merged["recurrence_days"] is not None
        or merged["recurrence_until"] is not None
    ):
        raise HTTPException(
            status_code=422,
            detail=(
                "recurrence fields are only allowed when recurrence is "
                "daily, weekly or monthly"
            ),
        )
    if merged["monitor_id"] is not None:
        monitor = await db.get(Monitor, merged["monitor_id"])
        if monitor is None or monitor.org_id != org.id:
            raise HTTPException(status_code=404, detail="Monitor not found")

    def _cmp(value):
        return as_utc(value) if isinstance(value, datetime) else value

    schedule_changed = any(
        _cmp(merged[name]) != _cmp(getattr(window, name))
        for name in _SCHEDULE_FIELDS
    )
    if schedule_changed:
        # Drop the not-yet-started occurrences of the old rule; the worker
        # (and this request) re-materialize them from the new one. Occurrences
        # that already started stay as historical rows. Their planned notices
        # go too — SQLite has no FK cascade to do it for us. The template's
        # own notices are scheduled against the old start, so they go as
        # well; the planner below recreates them from the new schedule (the
        # ``(window_id, kind)`` existence check would otherwise keep the
        # stale rows forever).
        await db.execute(
            delete(MaintenanceNotice).where(
                or_(
                    MaintenanceNotice.window_id == window.id,
                    MaintenanceNotice.window_id.in_(
                        select(MaintenanceWindow.id).where(
                            MaintenanceWindow.parent_id == window.id,
                            MaintenanceWindow.starts_at > datetime.now(UTC),
                        )
                    ),
                )
            )
        )
        await db.execute(
            delete(MaintenanceWindow)
            .where(
                MaintenanceWindow.parent_id == window.id,
                MaintenanceWindow.starts_at > datetime.now(UTC),
            )
            # No child rows are loaded in this session, and we commit right
            # after — skip SQLAlchemy's Python-side criteria evaluation
            # (it would compare naive SQLite values against the aware cutoff).
            .execution_options(synchronize_session=False)
        )

    # Capture the pre-mutation value of notify_subscribers so we can detect
    # an actual transition later (not just key presence in changes).
    old_notify_subscribers = window.notify_subscribers

    for name, value in changes.items():
        setattr(window, name, value)
    await record_audit(
        db,
        org.id,
        "maintenance_window.update",
        resource_type="maintenance_window",
        resource_id=window.id,
        actor_user_id=actor_id,
        metadata={"title": window.title, "changes": sorted(changes)},
        ip_address=ip_addr,
    )
    if schedule_changed:
        await materialize_maintenance_occurrences(db)
        # Re-plan the subscriber notices against the new schedule (V13.2).
        await plan_maintenance_notices(db)
    else:
        # Non-schedule fields (title, is_public, notify_subscribers) changed.
        # Propagate them to future occurrences so they don't keep stale values
        # (#131). Without this, a template edit only updates the template row
        # and leaves every already-materialized future occurrence with the old
        # title / flags.
        propagatable = {"title", "is_public", "notify_subscribers"}
        if propagatable & changes.keys():
            # Update future occurrences with the new template values.
            await db.execute(
                update(MaintenanceWindow)
                .where(
                    MaintenanceWindow.parent_id == window.id,
                    MaintenanceWindow.starts_at > datetime.now(UTC),
                )
                .values(
                    title=window.title,
                    is_public=window.is_public,
                    notify_subscribers=window.notify_subscribers,
                )
                .execution_options(synchronize_session=False)
            )
            # If notify_subscribers actually changed (not just re-sent), replan
            # notices for template and future occurrences: delete pending notices
            # so the planner can recreate them from the new flag state. The status
            # filter preserves sent/failed/skipped delivery history.
            if old_notify_subscribers != window.notify_subscribers:
                await db.execute(
                    delete(MaintenanceNotice)
                    .where(
                        MaintenanceNotice.status == "pending",
                        or_(
                            MaintenanceNotice.window_id == window.id,
                            MaintenanceNotice.window_id.in_(
                                select(MaintenanceWindow.id).where(
                                    MaintenanceWindow.parent_id == window.id,
                                    MaintenanceWindow.starts_at > datetime.now(UTC),
                                )
                            ),
                        ),
                    )
                    .execution_options(synchronize_session=False)
                )
                await plan_maintenance_notices(db)
    await db.commit()
    await db.refresh(window)
    return _window_read(window, datetime.now(UTC))


@router.get("/{window_id}/occurrences", response_model=list[MaintenanceOccurrencePreview])
async def preview_maintenance_occurrences(
    window_id: int,
    until: datetime | None = Query(
        default=None,
        description=(
            "Only return occurrences starting at or before this time "
            f"(at most {MAX_PREVIEW_DAYS} days ahead)"
        ),
    ),
    limit: int = Query(default=50, ge=1, le=100),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[MaintenanceOccurrencePreview]:
    window = await _get_org_window(db, org, window_id)
    if window.recurrence not in RECURRING_RECURRENCES:
        return []
    now = datetime.now(UTC)
    if until is not None:
        until = as_utc(until)
        if until > now + timedelta(days=MAX_PREVIEW_DAYS):
            raise HTTPException(
                status_code=422,
                detail=f"until must be at most {MAX_PREVIEW_DAYS} days ahead",
            )
    occurrences = expand_occurrences(
        window.starts_at,
        window.ends_at,
        window.recurrence,
        window.recurrence_interval,
        window.recurrence_days,
        window.recurrence_until,
        until=until,
        limit=limit,
    )
    return [
        MaintenanceOccurrencePreview(starts_at=start, ends_at=end)
        for start, end in occurrences
    ]


@router.delete("/{window_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_maintenance_window(
    window_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    window = await _get_org_window(db, org, window_id)
    if window.parent_id is not None:
        # Mirror the PATCH guard (#167): occurrences belong to their series
        # and are deleted with it, via the template id. Deleting a single
        # child row would leave the template and its siblings intact, and
        # the materializer would simply re-insert the occurrence on its next
        # sweep — a 204 that silently does nothing observable.
        raise HTTPException(
            status_code=400,
            detail="Delete the series, not an occurrence",
        )
    # Delete the whole series: planned notices and materialized occurrences
    # first (SQLite does not enforce the FK CASCADE unless the pragma is
    # enabled, and the model relationship carries no ORM cascade).
    await db.execute(
        delete(MaintenanceNotice).where(
            or_(
                MaintenanceNotice.window_id == window.id,
                MaintenanceNotice.window_id.in_(
                    select(MaintenanceWindow.id).where(
                        MaintenanceWindow.parent_id == window.id
                    )
                ),
            )
        )
    )
    await db.execute(
        delete(MaintenanceWindow).where(MaintenanceWindow.parent_id == window.id)
    )
    await record_audit(
        db,
        org.id,
        "maintenance_window.delete",
        resource_type="maintenance_window",
        resource_id=window.id,
        actor_user_id=actor_id,
        metadata={"title": window.title, "series": window.recurrence != "none"},
        ip_address=ip_addr,
    )
    await db.delete(window)
    await db.commit()
