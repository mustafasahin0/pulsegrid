"""V12.3: weekly reliability scorecards.

``GET /scorecards?weeks=N`` (N bounded 1-26, default 8) returns one
scorecard per monitor group — the org's "service" units — plus a synthetic
``Ungrouped`` row for monitors without a group. (The V7.2 ``services``
catalog is a separate concept and is not scored here.) Each card carries
the trailing ``N`` 7-day week buckets (oldest -> newest, anchored at the
request time) and, per week, a 0-100 score built from four components:

==============  ========  ====================================================
Component       Weight    Definition
==============  ========  ====================================================
uptime          40        % of good checks (``up`` + ``degraded`` count as
                          good — the V3.4/V5.2 convention). Included only
                          when the group logged >=1 check that week.
error_budget    25        Mean remaining error-budget % of the week across
                          the group's SLO-covered monitors (strictest target
                          per monitor; downtime = down checks x interval).
                          Included only when >=1 SLO-covered monitor has
                          checks that week.
mttr            20        Linear 100 -> 0 over the mean resolution time of
                          the incidents that *resolved* that week, hitting 0
                          at 240 minutes (4 h). Included only when >=1
                          incident resolved that week.
incident_count  15        100 - 25 per incident that *started* that week
                          (floor 0). Always included on a scored week.
==============  ========  ====================================================

Excluded components are dropped and the remaining weights renormalized, so
the score is always a weighted mean of what the week actually observed.
Incidents with ``suppressed_by_dependency`` (V12.2 collateral failures)
are excluded from both incident components — a downstream service should
not be scored for an upstream outage. A week with no checks and no
incidents at all is "no data": its score and grade are None.

Grade from the rounded score: A >= 90, B >= 80, C >= 70, D >= 60, else F.
``trend_delta`` is current - previous week (None when either is missing).
``GET /scorecards/export.csv`` renders the same data as a flat CSV. All
queries are org-scoped; any member may read (no writer role needed).
"""
import io
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_org
from app.core.csv_sanitize import SanitizingCsvWriter
from app.core.database import get_db
from app.models import (
    CheckResult,
    Incident,
    Monitor,
    MonitorGroup,
    Organization,
    SloTarget,
)
from app.schemas import (
    ScorecardReport,
    ScorecardWeekRead,
    ServiceScorecardRead,
)

router = APIRouter(prefix="/scorecards", tags=["scorecards"])

WEEK_DAYS = 7
# Component weights (percent) — documented in the module docstring and
# echoed in every report response + the CSV meta rows.
SCORE_WEIGHTS: dict[str, int] = {
    "uptime": 40,
    "error_budget": 25,
    "mttr": 20,
    "incident_count": 15,
}
# MTTR decays linearly from 100 points to 0 over this many minutes.
MTTR_ZERO_SCORE_MINUTES = 240.0
# Points deducted per incident that started in the week (floor 0).
INCIDENT_PENALTY_POINTS = 25.0
UNGROUPED_NAME = "Ungrouped"


# --- Pure scoring math (unit-testable, no DB) ------------------------------------


def grade_for_score(score: float) -> str:
    """Letter grade for a 0-100 score: A >= 90, B >= 80, C >= 70, D >= 60, F."""
    if score >= 90:
        return "A"
    if score >= 80:
        return "B"
    if score >= 70:
        return "C"
    if score >= 60:
        return "D"
    return "F"


def mttr_component(mttr_minutes: float) -> float:
    """Recovery-speed component: 100 at 0 min, linear to 0 at 4 h, floor 0."""
    return max(0.0, 100.0 * (1.0 - mttr_minutes / MTTR_ZERO_SCORE_MINUTES))


def incident_component(incident_count: int) -> float:
    """Incident-volume component: 100 at zero, -25 per incident, floor 0."""
    return max(0.0, 100.0 - INCIDENT_PENALTY_POINTS * incident_count)


def weighted_score(components: dict[str, float | None]) -> float | None:
    """Weighted mean over the *included* (non-None) components.

    Excluded components are dropped and the remaining weights
    renormalized, so a week that only observed uptime + incident volume is
    scored on exactly those. Returns None when nothing was observed.
    """
    included = {name: value for name, value in components.items() if value is not None}
    if not included:
        return None
    total_weight = sum(SCORE_WEIGHTS[name] for name in included)
    return round(
        sum(SCORE_WEIGHTS[name] * value for name, value in included.items())
        / total_weight,
        1,
    )


def _as_utc(value: datetime) -> datetime:
    """SQLite hands back naive datetimes (stored UTC wall time); Postgres is
    aware. Normalize so week-bucket comparisons work on both backends."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


# --- Report building ----------------------------------------------------------------


async def _build_report(
    db: AsyncSession, org: Organization, weeks: int
) -> ScorecardReport:
    now = datetime.now(UTC)
    window_start = now - timedelta(weeks=weeks)
    # Trailing 7-day buckets, oldest -> newest; the newest ends at `now`.
    buckets = [
        (now - timedelta(weeks=k + 1), now - timedelta(weeks=k))
        for k in range(weeks - 1, -1, -1)
    ]

    groups = list(
        (
            await db.scalars(
                select(MonitorGroup)
                .where(MonitorGroup.org_id == org.id)
                .order_by(MonitorGroup.name, MonitorGroup.id)
            )
        ).all()
    )
    monitors = list(
        (await db.scalars(select(Monitor).where(Monitor.org_id == org.id))).all()
    )
    monitor_by_id = {m.id: m for m in monitors}
    # Membership buckets keyed by group id (+ None = ungrouped). A monitor
    # whose group_id dangles (group deleted) also lands in the ungrouped
    # bucket rather than disappearing from the report.
    members: dict[int | None, list[Monitor]] = {group.id: [] for group in groups}
    members[None] = []
    for monitor in monitors:
        bucket = members.get(monitor.group_id)
        if bucket is None:
            bucket = members[None]
        bucket.append(monitor)

    # Strictest SLO target per monitor (min target_pct) for the budget math.
    strictest_target: dict[int, float] = {}
    for monitor_id, target_pct in (
        await db.execute(
            select(SloTarget.monitor_id, SloTarget.target_pct).where(
                SloTarget.org_id == org.id
            )
        )
    ).all():
        if monitor_id not in strictest_target or target_pct < strictest_target[monitor_id]:
            strictest_target[monitor_id] = target_pct

    all_monitor_ids = [m.id for m in monitors]
    # Incidents touching the window in either endpoint (started OR resolved):
    # one query, then bucketed per week/group in Python.
    window_incidents: list[Incident] = []
    if all_monitor_ids:
        window_incidents = list(
            (
                await db.scalars(
                    select(Incident).where(
                        Incident.org_id == org.id,
                        Incident.monitor_id.isnot(None),
                        Incident.monitor_id.in_(all_monitor_ids),
                        (Incident.started_at >= window_start)
                        | (Incident.resolved_at >= window_start),
                    )
                )
            ).all()
        )

    # One grouped check-tally query per week across the whole org (at most
    # 26 small queries regardless of group count); groups filter in Python.
    # Issue #185: the fourth column is the distinct checked_at count per
    # (monitor, status) group — every per-region row of one cycle shares a
    # stamp (worker V4.3), so the "down" group's distinct count is the
    # number of down CYCLES the error budget is priced in, not region rows.
    week_tallies: list[list[tuple[int, str, int, int]]] = []
    if all_monitor_ids:
        for week_start, week_end in buckets:
            rows = (
                await db.execute(
                    select(
                        CheckResult.monitor_id,
                        CheckResult.status,
                        func.count(),
                        func.count(func.distinct(CheckResult.checked_at)),
                    )
                    .where(
                        CheckResult.monitor_id.in_(all_monitor_ids),
                        CheckResult.checked_at >= week_start,
                        CheckResult.checked_at < week_end,
                    )
                    .group_by(CheckResult.monitor_id, CheckResult.status)
                )
            ).all()
            week_tallies.append(list(rows))
    else:
        week_tallies = [[] for _ in buckets]

    # Scorecard targets: every group with >=1 monitor (name order), then the
    # Ungrouped pseudo-row last. Empty groups get no card.
    targets: list[tuple[int | None, str, str | None, list[Monitor]]] = [
        (group.id, group.name, group.color, members[group.id])
        for group in groups
        if members[group.id]
    ]
    if members[None]:
        targets.append((None, UNGROUPED_NAME, None, members[None]))

    scorecards: list[ServiceScorecardRead] = []
    for group_id, name, color, group_monitors in targets:
        group_monitor_ids = {m.id for m in group_monitors}
        week_reads: list[ScorecardWeekRead] = []
        for bucket_index, (week_start, week_end) in enumerate(buckets):
            counts: dict[int, dict[str, int]] = {}
            # Issue #185: down cycles per monitor (distinct checked_at stamps
            # carrying a down row) — the unit the error-budget downtime is
            # priced in. ``tally["down"]`` stays the pooled row census for
            # ``checks_down`` / uptime, which keep their historical semantics.
            down_cycles: dict[int, int] = {}
            for monitor_id, check_status, count, distinct_stamps in week_tallies[
                bucket_index
            ]:
                if monitor_id not in group_monitor_ids:
                    continue
                tally = counts.setdefault(monitor_id, {"total": 0, "down": 0})
                tally["total"] += count
                if check_status == "down":
                    tally["down"] += count
                    down_cycles[monitor_id] = distinct_stamps
            checks_total = sum(t["total"] for t in counts.values())
            checks_down = sum(t["down"] for t in counts.values())

            # Suppressed (V12.2 collateral) incidents never count against the
            # downstream service — same philosophy as the worker's dispatch skip.
            started = [
                incident
                for incident in window_incidents
                if incident.monitor_id in group_monitor_ids
                and not incident.suppressed_by_dependency
                and week_start <= _as_utc(incident.started_at) < week_end
            ]
            resolved = [
                incident
                for incident in window_incidents
                if incident.monitor_id in group_monitor_ids
                and not incident.suppressed_by_dependency
                and incident.resolved_at is not None
                and week_start <= _as_utc(incident.resolved_at) < week_end
            ]

            if checks_total == 0 and not started and not resolved:
                # No-data week: nothing was observed, nothing is scored.
                week_reads.append(
                    ScorecardWeekRead(
                        week_start=week_start,
                        week_end=week_end,
                        score=None,
                        grade=None,
                        uptime_pct=None,
                        checks_total=0,
                        checks_down=0,
                        incident_count=0,
                        mttr_minutes=None,
                        error_budget_remaining_pct=None,
                    )
                )
                continue

            # Uptime: good = up + degraded (total - down), V3.4 convention.
            good = checks_total - checks_down
            uptime_pct = round(100.0 * good / checks_total, 2) if checks_total else None

            mttr_minutes: float | None = None
            if resolved:
                durations = [
                    max(
                        0.0,
                        (_as_utc(i.resolved_at) - _as_utc(i.started_at)).total_seconds()
                        / 60.0,
                    )
                    for i in resolved
                ]
                mttr_minutes = round(sum(durations) / len(durations), 1)

            budget_samples: list[float] = []
            for monitor_id, tally in counts.items():
                target = strictest_target.get(monitor_id)
                if target is None or tally["total"] == 0:
                    continue  # no SLO, or no checks to judge it by
                monitor = monitor_by_id[monitor_id]
                allowed = WEEK_DAYS * 1440 * (100.0 - target) / 100.0
                # Issue #185: per down CYCLE, not per region row — a
                # multi-region monitor would otherwise burn its weekly
                # budget up to the region count times too fast.
                downtime = (
                    down_cycles.get(monitor_id, 0) * monitor.interval_seconds / 60.0
                )
                if allowed <= 0:  # 100% target: any downtime exhausts it
                    budget_samples.append(100.0 if downtime <= 0 else 0.0)
                else:
                    budget_samples.append(
                        min(100.0, max(0.0, 100.0 * (allowed - downtime) / allowed))
                    )
            budget_pct = (
                round(sum(budget_samples) / len(budget_samples), 2)
                if budget_samples
                else None
            )

            score = weighted_score(
                {
                    "uptime": uptime_pct,
                    "error_budget": budget_pct,
                    "mttr": mttr_component(mttr_minutes) if mttr_minutes is not None else None,
                    "incident_count": incident_component(len(started)),
                }
            )
            week_reads.append(
                ScorecardWeekRead(
                    week_start=week_start,
                    week_end=week_end,
                    score=score,
                    grade=grade_for_score(score) if score is not None else None,
                    uptime_pct=uptime_pct,
                    checks_total=checks_total,
                    checks_down=checks_down,
                    incident_count=len(started),
                    mttr_minutes=mttr_minutes,
                    error_budget_remaining_pct=budget_pct,
                )
            )

        current = week_reads[-1]
        previous = week_reads[-2] if len(week_reads) >= 2 else None
        trend_delta = (
            round(current.score - previous.score, 1)
            if current.score is not None
            and previous is not None
            and previous.score is not None
            else None
        )
        scorecards.append(
            ServiceScorecardRead(
                group_id=group_id,
                name=name,
                color=color,
                monitor_count=len(group_monitors),
                weeks=week_reads,
                current_score=current.score,
                current_grade=current.grade,
                trend_delta=trend_delta,
            )
        )

    return ScorecardReport(
        weeks=weeks,
        window_start=window_start,
        generated_at=now,
        weights=SCORE_WEIGHTS,
        scorecards=scorecards,
    )


def _render_csv(report: ScorecardReport, org: Organization) -> str:
    """Flat CSV: meta rows (incl. the component weights), then one row per
    (scorecard, week) with the per-week trend delta vs the previous bucket."""
    buf = io.StringIO()
    writer = SanitizingCsvWriter(buf)
    writer.writerow(["scorecards_report", org.name])
    writer.writerow(["weeks", report.weeks])
    writer.writerow(["window_start", report.window_start.isoformat()])
    writer.writerow(["generated_at", report.generated_at.isoformat()])
    for component, weight in report.weights.items():
        writer.writerow([f"weight_{component}", weight])
    writer.writerow([])

    writer.writerow(
        [
            "group_id",
            "name",
            "monitor_count",
            "week_start",
            "week_end",
            "score",
            "grade",
            "uptime_pct",
            "checks_total",
            "checks_down",
            "incident_count",
            "mttr_minutes",
            "error_budget_remaining_pct",
            "trend_delta",
        ]
    )
    for card in report.scorecards:
        for index, week in enumerate(card.weeks):
            delta = ""
            if index > 0:
                previous = card.weeks[index - 1]
                if week.score is not None and previous.score is not None:
                    delta = round(week.score - previous.score, 1)
            writer.writerow(
                [
                    card.group_id if card.group_id is not None else "",
                    card.name,
                    card.monitor_count,
                    week.week_start.isoformat(),
                    week.week_end.isoformat(),
                    week.score if week.score is not None else "",
                    week.grade if week.grade is not None else "",
                    week.uptime_pct if week.uptime_pct is not None else "",
                    week.checks_total,
                    week.checks_down,
                    week.incident_count,
                    week.mttr_minutes if week.mttr_minutes is not None else "",
                    (
                        week.error_budget_remaining_pct
                        if week.error_budget_remaining_pct is not None
                        else ""
                    ),
                    delta,
                ]
            )
    return buf.getvalue()


# --- Endpoints -------------------------------------------------------------------------


@router.get("", response_model=ScorecardReport)
async def get_scorecards(
    weeks: int = Query(default=8, ge=1, le=26),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> ScorecardReport:
    """Weekly reliability scorecards per monitor group (+ Ungrouped row).

    Readable by any member; see the module docstring for the scoring math.
    """
    return await _build_report(db, org, weeks)


@router.get("/export.csv")
async def export_scorecards_csv(
    weeks: int = Query(default=8, ge=1, le=26),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """The same scorecard data as a downloadable flat CSV."""
    report = await _build_report(db, org, weeks)
    filename = f"scorecards-{org.slug}-{weeks}w.csv"
    return Response(
        content=_render_csv(report, org),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
