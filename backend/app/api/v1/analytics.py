"""Alert fatigue analytics (V11.3) — team health computed from existing data.

``GET /analytics/alert-fatigue?days=30`` aggregates, for the caller's org
over the trailing window:

- **pages received** per user — the on-call responder (rotation slot, or an
  active override) at each incident's ``started_at``, matched to org users
  by participant email;
- **off-hours pages** — incidents that started between 22:00 and 07:00 in
  the org timezone (the first on-call schedule's ``timezone``; UTC fallback
  when unset or invalid);
- **ack latency** p50/p90 — nearest-rank percentiles of
  ``acknowledged_at - started_at`` in minutes;
- **noisiest monitors** — top 5 by incident count (flap count from
  check-result down/up flips as tiebreak) with rule-based tuning
  suggestions (raise threshold / damp flapping / add silence);
- **auto-resolved-within-5-min ratio** — resolved incidents whose recovery
  was written by an auto-resolve path (``IncidentUpdate`` message contains
  "auto-resolved") within five minutes of starting, over all resolutions.

``GET /analytics/alert-fatigue/export.csv`` renders the same report as a
CSV download. Everything is computed from existing rows — no cache table.
"""
import csv
import io
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_org
from app.api.v1.monitors import _percentile
from app.api.v1.oncall import _current_slot, _utc
from app.core.database import get_db
from app.models import (
    AlertSilence,
    CheckResult,
    Incident,
    IncidentUpdate,
    Membership,
    Monitor,
    OnCallOverride,
    OnCallSchedule,
    Organization,
    User,
)
from app.schemas import (
    AckLatencyStats,
    AlertFatigueReport,
    AlertFatigueUserStats,
    NoisiestMonitorStats,
)

router = APIRouter(prefix="/analytics", tags=["analytics"])

#: Only the top N noisiest monitors are reported.
NOISIEST_LIMIT = 5
#: "Auto-resolved within five minutes" threshold.
FAST_RESOLVE_MINUTES = 5
#: Off-hours window: local hour >= 22 or < 7.
OFF_HOURS_FROM = 22
OFF_HOURS_UNTIL = 7
#: Every auto-resolve path (worker recovery, SSL warning resolve, heartbeat
#: check-in) writes an update message containing this marker; manual
#: resolutions write "Incident status changed to ...", which never does.
AUTO_RESOLVED_MARKER = "auto-resolved"


def _is_off_hours(at_utc: datetime, tz) -> bool:
    """True when ``at_utc`` falls in the 22:00–07:00 local window."""
    hour = at_utc.astimezone(tz).hour
    return hour >= OFF_HOURS_FROM or hour < OFF_HOURS_UNTIL


async def _org_timezone(db: AsyncSession, org: Organization) -> tuple[object, str]:
    """(tzinfo, name) for off-hours math: first on-call schedule's timezone.

    Organizations have no timezone column of their own; the on-call
    schedule timezone is the only org-level setting, so it doubles as the
    org's local time. Invalid or missing values fall back to UTC.
    """
    schedule = await db.scalar(
        select(OnCallSchedule)
        .where(OnCallSchedule.org_id == org.id)
        .order_by(OnCallSchedule.id)
        .limit(1)
    )
    name = (schedule.timezone if schedule else "") or "UTC"
    try:
        return ZoneInfo(name), name
    except (ZoneInfoNotFoundError, ValueError):
        return UTC, "UTC"


def _override_email(overrides: list[OnCallOverride], at: datetime) -> str | None:
    """Responder email of the latest override covering ``at``, else None.

    Mirrors ``oncall._active_override`` (latest ``starts_at`` wins, ties go
    to the higher id) but over preloaded rows to avoid a query per incident.
    """
    best: OnCallOverride | None = None
    best_key: tuple[datetime, int] | None = None
    for override in overrides:
        if not (_utc(override.starts_at) <= at < _utc(override.ends_at)):
            continue
        key = (_utc(override.starts_at), override.id)
        if best is None or (best_key is not None and key > best_key):
            best, best_key = override, key
    return best.responder_email if best is not None else None


def _count_flaps(rows: list[CheckResult]) -> dict[int, int]:
    """Down/up flip count per monitor over time-ordered check rows.

    A flap is one transition between "down" and any other status; a
    chronically-down monitor that never recovers has 0 flaps.
    """
    flaps: dict[int, int] = {}
    prev_monitor: int | None = None
    prev_down: bool | None = None
    for row in rows:
        down = row.status == "down"
        if (
            row.monitor_id == prev_monitor
            and prev_down is not None
            and down != prev_down
        ):
            flaps[row.monitor_id] = flaps.get(row.monitor_id, 0) + 1
        prev_monitor = row.monitor_id
        prev_down = down
    return flaps


def _silence_covers(
    silences: list[AlertSilence],
    monitor_id: int,
    severities: set[str],
    now: datetime,
) -> bool:
    """True when an active silence already suppresses this monitor's alerts.

    Follows the maintenance-window convention (``starts_at <= now <=
    ends_at``, inclusive); a silence with ``match_severity`` set only
    counts when the monitor actually had incidents of that severity.
    """
    for silence in silences:
        if not silence.is_active:
            continue
        if silence.monitor_id is not None and silence.monitor_id != monitor_id:
            continue
        if not (_utc(silence.starts_at) <= now <= _utc(silence.ends_at)):
            continue
        if silence.match_severity is None or silence.match_severity in severities:
            return True
    return False


def _monitor_suggestions(
    incident_count: int,
    flap_count: int,
    fast_auto_count: int,
    days: int,
    silence_covers: bool,
) -> list[str]:
    """Rule-based tuning hints for one noisy monitor (max 3)."""
    suggestions: list[str] = []
    if incident_count >= 5:
        suggestions.append(
            f"{incident_count} incidents in {days} days — raise the failure "
            "threshold or check interval to page less often."
        )
    if flap_count >= 3:
        suggestions.append(
            f"{flap_count} up/down flips — require consecutive failures "
            "(flap smoothing) before opening an incident."
        )
    if fast_auto_count >= 2 and fast_auto_count * 2 >= incident_count:
        suggestions.append(
            "Most incidents auto-resolve within 5 minutes — likely transient "
            "noise; widen the threshold or add a maintenance silence."
        )
    if (incident_count >= 5 or flap_count >= 3) and not silence_covers:
        suggestions.append(
            "No active silence covers this monitor — add one for known-noisy "
            "periods."
        )
    return suggestions[:3]


async def _build_report(
    db: AsyncSession, org: Organization, days: int
) -> AlertFatigueReport:
    """Compute the full alert-fatigue report for one org/window."""
    now = datetime.now(UTC)
    cutoff = now - timedelta(days=days)
    tz, tz_name = await _org_timezone(db, org)

    incidents = (
        await db.scalars(
            select(Incident)
            .where(Incident.org_id == org.id, Incident.started_at >= cutoff)
            .order_by(Incident.id)
        )
    ).all()

    # --- ack latency percentiles ------------------------------------------------
    ack_minutes: list[float] = []
    for incident in incidents:
        if incident.acknowledged_at is not None:
            delta = _utc(incident.acknowledged_at) - _utc(incident.started_at)
            ack_minutes.append(max(0.0, delta.total_seconds() / 60))

    # --- auto-resolved-within-5-min ratio ---------------------------------------
    auto_ids = set(
        await db.scalars(
            select(IncidentUpdate.incident_id)
            .join(Incident, IncidentUpdate.incident_id == Incident.id)
            .where(
                Incident.org_id == org.id,
                Incident.started_at >= cutoff,
                IncidentUpdate.message.contains(AUTO_RESOLVED_MARKER),
            )
        )
    )
    resolved = [i for i in incidents if i.resolved_at is not None]
    fast_auto_ids = {
        i.id
        for i in resolved
        if i.id in auto_ids
        and _utc(i.resolved_at) - _utc(i.started_at)
        <= timedelta(minutes=FAST_RESOLVE_MINUTES)
    }
    ratio = (
        len(fast_auto_ids) / len(resolved) if resolved else None
    )

    # --- off-hours incidents ------------------------------------------------------
    off_hours_incidents = sum(
        1 for i in incidents if _is_off_hours(_utc(i.started_at), tz)
    )

    # --- pages received per user (on-call rotation + overrides) -------------------
    org_users = (
        await db.scalars(
            select(User)
            .join(Membership, Membership.user_id == User.id)
            .where(Membership.org_id == org.id)
            .order_by(User.id)
        )
    ).all()
    users_by_email = {u.email.strip().lower(): u for u in org_users}

    schedules = (
        await db.scalars(
            select(OnCallSchedule)
            .where(OnCallSchedule.org_id == org.id)
            .order_by(OnCallSchedule.id)
        )
    ).all()
    overrides_by_schedule: dict[int, list[OnCallOverride]] = {}
    if schedules:
        override_rows = (
            await db.scalars(
                select(OnCallOverride)
                .join(
                    OnCallSchedule, OnCallOverride.schedule_id == OnCallSchedule.id
                )
                .where(OnCallSchedule.org_id == org.id)
                .order_by(OnCallOverride.starts_at, OnCallOverride.id)
            )
        ).all()
        for override in override_rows:
            overrides_by_schedule.setdefault(override.schedule_id, []).append(
                override
            )

    pages: dict[int, int] = {}
    off_hours_pages: dict[int, int] = {}
    for incident in incidents:
        started = _utc(incident.started_at)
        off_hours = _is_off_hours(started, tz)
        counted: set[int] = set()  # one page per user per incident
        for schedule in schedules:
            participants = schedule.participants
            if not participants:
                continue
            responder_email = _override_email(
                overrides_by_schedule.get(schedule.id, []), started
            )
            if responder_email is None:
                index, _ = _current_slot(
                    _utc(schedule.created_at),
                    schedule.rotation_type,
                    schedule.handoff_hour_utc,
                    len(participants),
                    started,
                )
                responder_email = str(
                    participants[index].get("email", "")
                ).strip().lower()
            user = users_by_email.get(responder_email.strip().lower())
            if user is None or user.id in counted:
                continue
            counted.add(user.id)
            pages[user.id] = pages.get(user.id, 0) + 1
            if off_hours:
                off_hours_pages[user.id] = off_hours_pages.get(user.id, 0) + 1

    user_stats = sorted(
        (
            AlertFatigueUserStats(
                user_id=user.id,
                full_name=user.full_name,
                email=user.email,
                pages_received=pages.get(user.id, 0),
                off_hours_pages=off_hours_pages.get(user.id, 0),
            )
            for user in org_users
        ),
        key=lambda row: (-row.pages_received, row.email),
    )

    # --- noisiest monitors --------------------------------------------------------
    counts: dict[int, int] = {}
    severities_by_monitor: dict[int, set[str]] = {}
    fast_auto_by_monitor: dict[int, int] = {}
    for incident in incidents:
        if incident.monitor_id is None:
            continue
        counts[incident.monitor_id] = counts.get(incident.monitor_id, 0) + 1
        severities_by_monitor.setdefault(incident.monitor_id, set()).add(
            incident.severity
        )
        if incident.id in fast_auto_ids:
            fast_auto_by_monitor[incident.monitor_id] = (
                fast_auto_by_monitor.get(incident.monitor_id, 0) + 1
            )

    flaps: dict[int, int] = {}
    if counts:
        check_rows = (
            await db.scalars(
                select(CheckResult)
                .where(
                    CheckResult.monitor_id.in_(counts),
                    CheckResult.checked_at >= cutoff,
                )
                .order_by(
                    CheckResult.monitor_id, CheckResult.checked_at, CheckResult.id
                )
            )
        ).all()
        flaps = _count_flaps(list(check_rows))

    monitor_rows = (
        await db.scalars(select(Monitor).where(Monitor.id.in_(counts)))
        if counts
        else []
    )
    names = {m.id: m.name for m in monitor_rows}
    silences = (
        await db.scalars(select(AlertSilence).where(AlertSilence.org_id == org.id))
    ).all()

    ranked = sorted(
        counts.items(), key=lambda item: (-item[1], -flaps.get(item[0], 0), item[0])
    )[:NOISIEST_LIMIT]
    noisiest = [
        NoisiestMonitorStats(
            monitor_id=monitor_id,
            name=names.get(monitor_id, f"Monitor #{monitor_id}"),
            incident_count=incident_count,
            flap_count=flaps.get(monitor_id, 0),
            fast_auto_resolved_count=fast_auto_by_monitor.get(monitor_id, 0),
            suggestions=_monitor_suggestions(
                incident_count,
                flaps.get(monitor_id, 0),
                fast_auto_by_monitor.get(monitor_id, 0),
                days,
                _silence_covers(
                    silences,
                    monitor_id,
                    severities_by_monitor.get(monitor_id, set()),
                    now,
                ),
            ),
        )
        for monitor_id, incident_count in ranked
    ]

    return AlertFatigueReport(
        days=days,
        window_start=cutoff,
        timezone=tz_name,
        total_incidents=len(incidents),
        off_hours_incidents=off_hours_incidents,
        resolved_count=len(resolved),
        auto_resolved_fast_count=len(fast_auto_ids),
        auto_resolved_fast_ratio=ratio,
        ack_latency=AckLatencyStats(
            acknowledged_count=len(ack_minutes),
            p50_minutes=_percentile(ack_minutes, 50),
            p90_minutes=_percentile(ack_minutes, 90),
        ),
        users=user_stats,
        noisiest_monitors=noisiest,
    )


def _render_csv(report: AlertFatigueReport, org: Organization) -> str:
    """Flat CSV rendering of the report: meta rows, then per-monitor and
    per-user sections separated by blank lines."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["alert_fatigue_report", org.name])
    writer.writerow(["window_days", report.days])
    writer.writerow(["window_start", report.window_start.isoformat()])
    writer.writerow(["timezone", report.timezone])
    writer.writerow(["generated_at", datetime.now(UTC).isoformat()])
    writer.writerow(["total_incidents", report.total_incidents])
    writer.writerow(["off_hours_incidents", report.off_hours_incidents])
    writer.writerow(["resolved_count", report.resolved_count])
    writer.writerow(["auto_resolved_fast_count", report.auto_resolved_fast_count])
    writer.writerow(
        [
            "auto_resolved_fast_ratio",
            f"{report.auto_resolved_fast_ratio:.2f}"
            if report.auto_resolved_fast_ratio is not None
            else "",
        ]
    )
    writer.writerow(["ack_latency_samples", report.ack_latency.acknowledged_count])
    writer.writerow(["ack_latency_p50_minutes", report.ack_latency.p50_minutes])
    writer.writerow(["ack_latency_p90_minutes", report.ack_latency.p90_minutes])
    writer.writerow([])

    writer.writerow(
        [
            "monitor_id",
            "name",
            "incident_count",
            "flap_count",
            "fast_auto_resolved_count",
            "suggestions",
        ]
    )
    for monitor in report.noisiest_monitors:
        writer.writerow(
            [
                monitor.monitor_id,
                monitor.name,
                monitor.incident_count,
                monitor.flap_count,
                monitor.fast_auto_resolved_count,
                "; ".join(monitor.suggestions),
            ]
        )
    writer.writerow([])

    writer.writerow(
        ["user_id", "name", "email", "pages_received", "off_hours_pages"]
    )
    for user in report.users:
        writer.writerow(
            [
                user.user_id,
                user.full_name,
                user.email,
                user.pages_received,
                user.off_hours_pages,
            ]
        )
    return buf.getvalue()


@router.get("/alert-fatigue", response_model=AlertFatigueReport)
async def alert_fatigue(
    days: int = Query(default=30, ge=1, le=365),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> AlertFatigueReport:
    return await _build_report(db, org, days)


@router.get("/alert-fatigue/export.csv")
async def export_alert_fatigue_csv(
    days: int = Query(default=30, ge=1, le=365),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> Response:
    report = await _build_report(db, org, days)
    filename = f"alert-fatigue-{org.slug}-{days}d.csv"
    return Response(
        content=_render_csv(report, org),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
