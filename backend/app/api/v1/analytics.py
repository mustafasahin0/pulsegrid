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

V14.4 adds delivery health on the same router:
``GET /analytics/delivery-health?days=`` aggregates logical deliveries
(webhooks, alert notifications, subscriber webhooks) per target — see
``DeliveryHealthReport`` for the precise counting rule — with a flat
CSV export at ``/delivery-health/export.csv``, and
``GET /analytics/deliveries/dead-letter?limit=`` lists the unified
dead-letter queue (latest terminal attempt per logical delivery,
plus failed subscriber rows), each tagged with its ``source`` and the
ids the V14.1/V14.2 replay endpoints need.
"""
import io
import json
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import case, func, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_org
from app.api.v1.monitors import _percentile
from app.api.v1.oncall import _current_slot, _utc
from app.core.csv_sanitize import SanitizingCsvWriter
from app.core.database import get_db
from app.models import (
    AlertChannel,
    AlertSilence,
    CheckResult,
    Incident,
    IncidentUpdate,
    Membership,
    Monitor,
    NotificationDelivery,
    OnCallOverride,
    OnCallSchedule,
    Organization,
    StatusSubscriber,
    SubscriberNotification,
    User,
    WebhookDelivery,
    WebhookEndpoint,
)
from app.schemas import (
    AckLatencyStats,
    AlertFatigueReport,
    AlertFatigueUserStats,
    DeadLetterItem,
    DeliveryHealthReport,
    DeliveryHealthTarget,
    DeliveryHealthTotals,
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
        # Issue #194: count down/up transitions in SQL instead of loading
        # every check row as a full ORM object. A flap is one transition
        # between "down" and any other status (a chronically-down monitor
        # that never recovers has 0 flaps), so a window LAG over the
        # down-flag partitioned by monitor — ordered exactly like the old
        # Python scan (checked_at, id) — reproduces the counter inside the
        # database. The report then receives at most one aggregated row
        # per monitor, keeping memory and transferred rows bounded no
        # matter how long the check history is (30s probe interval x a
        # 365-day window is ~10.5M rows per region per monitor).
        down_flag = case((CheckResult.status == "down", 1), else_=0)
        prev_down = func.lag(down_flag).over(
            partition_by=CheckResult.monitor_id,
            order_by=(CheckResult.checked_at, CheckResult.id),
        )
        windowed = (
            select(
                CheckResult.monitor_id.label("monitor_id"),
                down_flag.label("down_flag"),
                prev_down.label("prev_down"),
            )
            .where(
                CheckResult.monitor_id.in_(counts),
                CheckResult.checked_at >= cutoff,
            )
            .subquery()
        )
        flap_rows = (
            await db.execute(
                select(windowed.c.monitor_id, func.count().label("flaps"))
                .where(
                    windowed.c.prev_down.isnot(None),
                    windowed.c.prev_down != windowed.c.down_flag,
                )
                .group_by(windowed.c.monitor_id)
            )
        ).all()
        flaps = {row.monitor_id: row.flaps for row in flap_rows}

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
    writer = SanitizingCsvWriter(buf)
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


# --- V14.4: delivery health & dead-letter console -----------------------------------
#
# Counting rule (precise; mirrored in DeliveryHealthReport's docstring):
# a logical delivery is counted in the trailing window when it has at
# least one attempt row inside the window, and its outcome is its
# latest attempt *inside the window* (max attempt number, then id).
# Webhooks/notifications group by group_id (null group = singleton per
# row); subscriber rows count directly. `attempts` counts logical
# deliveries, `success_rate` is delivered/attempts (null at zero).

_SOURCE_ORDER = {"webhook": 0, "notification": 1, "subscriber_webhook": 2}


def _success_rate(delivered: int, attempts: int) -> float | None:
    return delivered / attempts if attempts else None


def _channel_label(channel: AlertChannel) -> str:
    try:
        config = json.loads(channel.config_json)
    except (TypeError, ValueError):
        config = {}
    if not isinstance(config, dict):
        config = {}
    if channel.type == "slack":
        # Webhook URLs are capability secrets (possession authorises
        # posting to the channel); use a generic label like Discord/Teams.
        return "Slack"
    if channel.type == "telegram":
        # Never label with the bot token — the chat id is the
        # human-meaningful, non-secret identifier (V15.2).
        chat_id = config.get("chat_id")
        return f"Telegram chat {chat_id}" if chat_id else "Telegram"
    if channel.type in ("discord", "teams"):
        # Webhook URLs are secrets; labels stay generic.
        return "Discord" if channel.type == "discord" else "Microsoft Teams"
    emails = config.get("emails")
    if isinstance(emails, list) and emails:
        return ", ".join(str(e) for e in emails)
    return "Email"


def _endpoint_label(endpoint: WebhookEndpoint) -> str:
    """Non-secret delivery-analytics label for an outbound webhook endpoint.

    Issue #124: ``endpoint.url`` is a capability secret — a Slack/Discord/
    Teams incoming-webhook URL authorises posting to that channel by
    possession alone, and any receiver URL may carry a token in its path or
    query — and the labels built here flow into ``/analytics/delivery-health``
    (plus its CSV export) and ``/analytics/deliveries/dead-letter``, all
    readable by *any* org member. Falling back to the raw URL therefore
    re-created, on the analytics side, exactly the exposure that
    ``GET /webhooks`` masking (#124) and the alert-channel/subscriber labels
    (#114, and Discord/Teams before it) close.

    A user-chosen ``name`` is not a secret and stays — it is the
    human-meaningful label the console shows. An unnamed endpoint falls back
    to its id using the same convention as the monitor and runbook labels
    (``Monitor #<id>``, ``Runbook #<id>``), so a target row is still
    identifiable and replayable without ever quoting the destination.
    """
    if endpoint.name:
        return endpoint.name
    return f"Webhook #{endpoint.id}"


class _HealthBucket:
    """Mutable per-target counters while aggregating window rows."""

    def __init__(self) -> None:
        self.attempts = 0
        self.delivered = 0
        self.failed = 0
        self.last_error: str | None = None
        self._last_error_key: tuple[datetime, int] | None = None
        self.last_delivered_at: datetime | None = None

    def load_aggregate(self, row) -> None:
        """Assign the five scalars from one SQL-aggregate row (issue #332).

        Replaces the ``note_outcome``/``note_error``/``note_delivered``
        passes this class used to drive off every ledger row: each
        ``(source, target_id)`` key now arrives from exactly one grouped
        database row (the query groups by target), so this assigns rather
        than accumulates. The SQL mirrors the old arithmetic exactly —
        ``attempts``/``delivered``/``failed`` count each logical group's
        latest attempt only, while ``last_error`` and ``last_delivered_at``
        were read off *every* row in the window and still are (``err_rn``
        / ``MAX``), including attempts a later one superseded.
        """
        self.attempts = int(row.attempts or 0)
        self.delivered = int(row.delivered or 0)
        self.failed = int(row.failed or 0)
        self.last_error = row.last_error
        self.last_delivered_at = (
            _utc(row.last_delivered_at)
            if row.last_delivered_at is not None
            else None
        )
        # The same ``(timestamp, id)`` key the old ``note_error`` compared,
        # so the org-totals loop below still picks the globally newest
        # error across buckets (including the orphan notification bucket).
        self._last_error_key = (
            (_utc(row.last_error_ts), row.last_error_id)
            if row.last_error_ts is not None and row.last_error_id is not None
            else None
        )

    def note_delivered(self, at: datetime | None) -> None:
        if at is not None and (
            self.last_delivered_at is None or at > self.last_delivered_at
        ):
            self.last_delivered_at = at

    def to_target(
        self, source: str, target_id: int | None, label: str
    ) -> DeliveryHealthTarget:
        return DeliveryHealthTarget(
            source=source,
            target_id=target_id,
            target_label=label,
            attempts=self.attempts,
            delivered=self.delivered,
            failed=self.failed,
            success_rate=_success_rate(self.delivered, self.attempts),
            last_error=self.last_error,
            last_delivered_at=self.last_delivered_at,
        )


def _group_key(group_id: str | None, row_id: int) -> str:
    # Reference implementation for the SQL mirror ``_group_key_expr``
    # (which ``_dead_letter_items`` and ``_health_aggregate`` both build
    # on). No Python caller remains since issue #332 moved every grouping
    # into SQL; the helper stays so the two documented mirrors keep a
    # named source of truth.
    return group_id if group_id else f"row:{row_id}"


def _health_error_flag(error_col, ts_col):
    """SQL mirror of the ``note_error`` skip rule (issue #332).

    The Python pass that used to drive this ignored a ledger row when its
    error text was falsy (``None`` *or* ``""``) or when its timestamp was
    ``None``. Both halves have to survive the rewrite, or a blank error
    string starts counting as the newest error.
    """
    return case(
        (error_col.isnot(None) & (error_col != "") & ts_col.isnot(None), 1),
        else_=0,
    )


def _health_aggregate(
    *,
    row_id,
    target_id,
    status,
    ts,
    error_message,
    delivered_ts,
    rank_partitions=None,
    rank_order=None,
    join=(),
    where=(),
):
    """One SQL-aggregate row per ``(source, target_id)`` for a ledger.

    Issue #332: ``_build_delivery_health`` loaded *every* ledger row in
    the window into Python to reduce five scalars per target, and each row
    drags ``payload_json`` (a TEXT column this report never reads) along
    with it. This pushes the whole reduction into the database and
    projects only the columns it needs, so the response shape is unchanged
    while the scan stops being unbounded in row count and in bytes.

    It mirrors the old arithmetic exactly:

    * ``attempts``/``delivered``/``failed`` count only each logical
      group's newest attempt. ``rank_order=None`` selects the subscriber
      ledger, whose rows have no groups and all count directly.
    * ``last_error``/``last_delivered_at`` were read off *every* row in
      the window — including attempts a later one superseded — and the
      ungated ``MAX``/``err_rn`` columns do the same. Gating them would
      silently under-report.
    * Grouping by ``target_id`` keeps the orphan notification bucket
      (``channel_id IS NULL``): NULLs form one group, so those rows still
      reach the org totals even though no per-target row lists them.

    Only the columns named above are projected — never ``payload_json``.
    """
    has_error = _health_error_flag(error_message, ts)
    cols = [
        row_id.label("row_id"),
        target_id.label("target_id"),
        status.label("status"),
        error_message.label("error_message"),
        has_error.label("has_error"),
        ts.label("ts"),
        delivered_ts.label("delivered_ts"),
        # Newest *error-carrying* row per target, tie-broken by id exactly
        # as the Python ``(timestamp, id)`` tuple comparison did. The
        # ``has_error`` half of the partition is what makes ``err_rn = 1``
        # mean "newest row that actually carries an error"; the outer
        # ``has_error = 1`` guard drops the other partition's own rank-1.
        func.row_number()
        .over(
            partition_by=[target_id, has_error],
            order_by=[ts.desc(), row_id.desc()],
        )
        .label("err_rn"),
    ]
    if rank_order is not None:
        cols.append(
            func.row_number()
            .over(partition_by=rank_partitions, order_by=rank_order)
            .label("rn")
        )
    stmt = select(*cols)
    if join:
        stmt = stmt.join(*join)
    windowed = stmt.where(*where).subquery()
    # ``rn = 1`` is a logical group's newest attempt; ``true()`` counts
    # every row for the ungated subscriber ledger.
    gate = windowed.c.rn == 1 if rank_order is not None else true()
    newest_error = (windowed.c.has_error == 1) & (windowed.c.err_rn == 1)
    st = windowed.c.status
    return (
        select(
            windowed.c.target_id.label("target_id"),
            func.sum(case((gate, 1), else_=0)).label("attempts"),
            func.sum(case((gate & st.in_(("delivered", "sent")), 1), else_=0)).label(
                "delivered"
            ),
            func.sum(case((gate & st.in_(("failed", "dead")), 1), else_=0)).label(
                "failed"
            ),
            func.max(case((newest_error, windowed.c.error_message), else_=None)).label(
                "last_error"
            ),
            func.max(windowed.c.delivered_ts).label("last_delivered_at"),
            func.max(case((newest_error, windowed.c.ts), else_=None)).label(
                "last_error_ts"
            ),
            func.max(case((newest_error, windowed.c.row_id), else_=None)).label(
                "last_error_id"
            ),
        )
        .group_by(windowed.c.target_id)
    )


async def _build_delivery_health(
    db: AsyncSession, org: Organization, days: int
) -> DeliveryHealthReport:
    """Compute delivery health for one org/window (V14.4; see counting rule)."""
    window_start = datetime.now(UTC) - timedelta(days=days)
    buckets: dict[tuple[str, int | None], _HealthBucket] = {}
    labels: dict[tuple[str, int | None], str] = {}

    def bucket(source: str, target_id: int | None, label: str) -> _HealthBucket:
        key = (source, target_id)
        labels.setdefault(key, label)
        if key not in buckets:
            buckets[key] = _HealthBucket()
        return buckets[key]

    # Zero-activity targets still get a row (success rate null).
    endpoints = (
        await db.scalars(
            select(WebhookEndpoint)
            .where(WebhookEndpoint.org_id == org.id)
            .order_by(WebhookEndpoint.id)
        )
    ).all()
    for ep in endpoints:
        # Issue #124: never label with the endpoint URL (a capability
        # secret); the helper falls back to the endpoint id.
        bucket("webhook", ep.id, _endpoint_label(ep))
    channels = (
        await db.scalars(
            select(AlertChannel)
            .where(AlertChannel.org_id == org.id)
            .order_by(AlertChannel.id)
        )
    ).all()
    for ch in channels:
        bucket("notification", ch.id, _channel_label(ch))
    subscribers = (
        await db.scalars(
            select(StatusSubscriber).where(
                StatusSubscriber.org_id == org.id,
                StatusSubscriber.channel == "webhook",
            )
        )
    ).all()
    for sub in subscribers:
        # Endpoint URLs may embed capability tokens; use a generic label.
        bucket("subscriber_webhook", sub.id, "Subscriber Webhook")

    # (a) Webhook deliveries: logical by group_id within the window.
    # Issue #124: labels come from the non-secret name/id, never ep.url
    # (a capability secret) — see ``_endpoint_label``.
    # Issue #332: reduced in SQL, so no ledger row (and none of its
    # ``payload_json``) is materialised here.
    endpoint_labels = {ep.id: _endpoint_label(ep) for ep in endpoints}
    webhook_agg = await db.execute(
        _health_aggregate(
            row_id=WebhookDelivery.id,
            target_id=WebhookDelivery.endpoint_id,
            status=WebhookDelivery.status,
            ts=WebhookDelivery.delivered_at,
            error_message=WebhookDelivery.error_message,
            delivered_ts=case(
                (WebhookDelivery.status == "delivered", WebhookDelivery.delivered_at),
                else_=None,
            ),
            rank_partitions=[
                WebhookDelivery.endpoint_id,
                _group_key_expr(WebhookDelivery),
            ],
            rank_order=_latest_attempt_order(WebhookDelivery),
            join=(
                WebhookEndpoint,
                WebhookDelivery.endpoint_id == WebhookEndpoint.id,
            ),
            where=(
                WebhookEndpoint.org_id == org.id,
                WebhookDelivery.delivered_at >= window_start,
            ),
        )
    )
    for row in webhook_agg.all():
        b = bucket("webhook", row.target_id, endpoint_labels.get(row.target_id, ""))
        b.load_aggregate(row)

    # (b) Alert notifications: logical by group_id within the window.
    # Orphan groups (channel deleted -> channel_id NULL) aggregate into
    # a bucket with target_id None: counted in org totals, listed in
    # no per-target row. ``GROUP BY channel_id`` keeps that NULL group,
    # so the rewrite preserves it rather than dropping the rows.
    # NOTE: the logical-group rank is keyed on the group alone — *not*
    # scoped by ``channel_id`` — because the Python dict it replaces was.
    channel_labels = {ch.id: _channel_label(ch) for ch in channels}
    notification_agg = await db.execute(
        _health_aggregate(
            row_id=NotificationDelivery.id,
            target_id=NotificationDelivery.channel_id,
            status=NotificationDelivery.status,
            ts=NotificationDelivery.created_at,
            error_message=NotificationDelivery.error_message,
            delivered_ts=case(
                (
                    NotificationDelivery.status == "delivered",
                    NotificationDelivery.created_at,
                ),
                else_=None,
            ),
            rank_partitions=[_group_key_expr(NotificationDelivery)],
            rank_order=_latest_attempt_order(NotificationDelivery),
            where=(
                NotificationDelivery.org_id == org.id,
                NotificationDelivery.created_at >= window_start,
            ),
        )
    )
    for row in notification_agg.all():
        b = bucket(
            "notification",
            row.target_id,
            channel_labels.get(row.target_id, "") if row.target_id else "",
        )
        b.load_aggregate(row)

    # (c) Subscriber-webhook rows: counted directly (no groups), so the
    # aggregate runs ungated and without a rank window.
    subscriber_labels = {s.id: "Subscriber Webhook" for s in subscribers}
    subscriber_agg = await db.execute(
        _health_aggregate(
            row_id=SubscriberNotification.id,
            target_id=SubscriberNotification.subscriber_id,
            status=SubscriberNotification.status,
            ts=SubscriberNotification.created_at,
            error_message=SubscriberNotification.last_error,
            delivered_ts=case(
                (
                    SubscriberNotification.status == "sent",
                    func.coalesce(
                        SubscriberNotification.delivered_at,
                        SubscriberNotification.created_at,
                    ),
                ),
                else_=None,
            ),
            join=(
                StatusSubscriber,
                SubscriberNotification.subscriber_id == StatusSubscriber.id,
            ),
            where=(
                StatusSubscriber.org_id == org.id,
                StatusSubscriber.channel == "webhook",
                SubscriberNotification.created_at >= window_start,
            ),
        )
    )
    for row in subscriber_agg.all():
        b = bucket(
            "subscriber_webhook",
            row.target_id,
            subscriber_labels.get(row.target_id, ""),
        )
        b.load_aggregate(row)

    targets = [
        b.to_target(source, target_id, labels.get((source, target_id), ""))
        for (source, target_id), b in buckets.items()
        if target_id is not None
    ]
    targets.sort(
        key=lambda t: (
            _SOURCE_ORDER.get(t.source, 99),
            -t.attempts,
            t.target_id or 0,
        )
    )

    # Org totals sum every bucket, including the orphan notification
    # bucket (target_id None) that no per-target row lists.
    totals_bucket = _HealthBucket()
    for b in buckets.values():
        totals_bucket.attempts += b.attempts
        totals_bucket.delivered += b.delivered
        totals_bucket.failed += b.failed
        if b._last_error_key is not None and (
            totals_bucket._last_error_key is None
            or b._last_error_key > totals_bucket._last_error_key
        ):
            totals_bucket._last_error_key = b._last_error_key
            totals_bucket.last_error = b.last_error
        totals_bucket.note_delivered(b.last_delivered_at)
    totals = DeliveryHealthTotals(
        attempts=totals_bucket.attempts,
        delivered=totals_bucket.delivered,
        failed=totals_bucket.failed,
        success_rate=_success_rate(
            totals_bucket.delivered, totals_bucket.attempts
        ),
        last_error=totals_bucket.last_error,
        last_delivered_at=totals_bucket.last_delivered_at,
    )
    return DeliveryHealthReport(
        days=days, window_start=window_start, totals=totals, targets=targets
    )


def _render_delivery_health_csv(report: DeliveryHealthReport, org: Organization) -> str:
    """Flat CSV rendering: meta/totals rows, then the per-target section."""
    buf = io.StringIO()
    writer = SanitizingCsvWriter(buf)
    writer.writerow(["delivery_health_report", org.name])
    writer.writerow(["window_days", report.days])
    writer.writerow(["window_start", report.window_start.isoformat()])
    writer.writerow(["generated_at", datetime.now(UTC).isoformat()])
    writer.writerow(["total_attempts", report.totals.attempts])
    writer.writerow(["total_delivered", report.totals.delivered])
    writer.writerow(["total_failed", report.totals.failed])
    writer.writerow(
        [
            "success_rate",
            f"{report.totals.success_rate:.2f}"
            if report.totals.success_rate is not None
            else "",
        ]
    )
    writer.writerow(["last_error", report.totals.last_error or ""])
    writer.writerow(
        [
            "last_delivered_at",
            report.totals.last_delivered_at.isoformat()
            if report.totals.last_delivered_at is not None
            else "",
        ]
    )
    writer.writerow([])
    writer.writerow(
        [
            "source",
            "target_id",
            "target_label",
            "attempts",
            "delivered",
            "failed",
            "success_rate",
            "last_error",
            "last_delivered_at",
        ]
    )
    for t in report.targets:
        writer.writerow(
            [
                t.source,
                t.target_id if t.target_id is not None else "",
                t.target_label,
                t.attempts,
                t.delivered,
                t.failed,
                f"{t.success_rate:.2f}" if t.success_rate is not None else "",
                t.last_error or "",
                t.last_delivered_at.isoformat()
                if t.last_delivered_at is not None
                else "",
            ]
        )
    return buf.getvalue()


def _group_key_expr(model):
    """SQL mirror of ``_group_key`` (issue #190): rows sharing a
    non-empty ``group_id`` form one logical delivery; a null/empty
    ``group_id`` is a singleton keyed by the row id."""
    return func.coalesce(
        func.nullif(model.group_id, ""),
        func.concat("row:", model.id),
    )


def _latest_attempt_order(model) -> list:
    """SQL mirror of the ``(row.attempt or 1, row.id)`` maximum that
    selects a group's latest attempt (issue #190). The attempt column is
    NOT NULL with default 1, but the Python code defensively folds
    0/None to 1 — ``COALESCE(NULLIF(attempt, 0), 1)`` reproduces that
    exactly. Both keys descend, so ``ROW_NUMBER() = 1`` is the latest."""
    effective_attempt = func.coalesce(func.nullif(model.attempt, 0), 1)
    return [effective_attempt.desc(), model.id.desc()]


async def _dead_letter_items(
    db: AsyncSession, org: Organization, limit: int
) -> list[DeadLetterItem]:
    """Unified dead-letter list (V14.4): latest terminal attempt per
    logical delivery for webhooks/notifications, plus failed
    subscriber-webhook rows, newest first.

    Issue #190: the latest-per-group selection runs in SQL (window
    function, ``rn = 1``) and every source query carries the ``LIMIT``
    itself, so a request reads at most ``limit`` rows per source instead
    of materialising the org's entire delivery history in Python. The
    merged result is unchanged: each source contributes at most ``limit``
    items to the merged top-``limit``, and each per-source query returns
    exactly its own top-``limit`` rows in merge-key order
    (``occurred_at DESC, id DESC``), so re-sorting the (<= 3 * limit)
    merged rows and slicing reproduces the old full-history computation —
    including the stable-sort tie-break (webhook, notification,
    subscriber append order) for equal ``(occurred_at, delivery_id)``.
    """
    items: list[DeadLetterItem] = []

    endpoints = (
        await db.scalars(
            select(WebhookEndpoint)
            .where(WebhookEndpoint.org_id == org.id)
            .order_by(WebhookEndpoint.id)
        )
    ).all()
    # Issue #124: labels come from the non-secret name/id, never ep.url
    # (a capability secret) — see ``_endpoint_label``.
    endpoint_labels = {ep.id: _endpoint_label(ep) for ep in endpoints}
    # Issue #190: bounded candidate query — the window function keeps
    # only each group's latest attempt, and LIMIT bounds the rows that
    # cross into Python (was: every delivery row the org ever produced).
    webhook_sub = (
        select(
            WebhookDelivery.id,
            WebhookDelivery.endpoint_id,
            WebhookDelivery.event_type,
            WebhookDelivery.status,
            WebhookDelivery.attempt,
            WebhookDelivery.error_message,
            WebhookDelivery.delivered_at,
            # Webhook groups are scoped per endpoint (the Python key was
            # ``(endpoint_id, _group_key(...))``).
            func.row_number()
            .over(
                partition_by=[
                    WebhookDelivery.endpoint_id,
                    _group_key_expr(WebhookDelivery),
                ],
                order_by=_latest_attempt_order(WebhookDelivery),
            )
            .label("rn"),
        )
        .join(
            WebhookEndpoint,
            WebhookDelivery.endpoint_id == WebhookEndpoint.id,
        )
        .where(WebhookEndpoint.org_id == org.id)
        .subquery()
    )
    webhook_rows = (
        await db.execute(
            select(
                webhook_sub.c.id,
                webhook_sub.c.endpoint_id,
                webhook_sub.c.event_type,
                webhook_sub.c.status,
                webhook_sub.c.attempt,
                webhook_sub.c.error_message,
                webhook_sub.c.delivered_at,
            )
            .where(
                webhook_sub.c.rn == 1,
                webhook_sub.c.status.in_(("failed", "dead")),
            )
            .order_by(webhook_sub.c.delivered_at.desc(), webhook_sub.c.id.desc())
            .limit(limit)
        )
    ).all()
    for row in webhook_rows:
        items.append(
            DeadLetterItem(
                source="webhook",
                delivery_id=row.id,
                endpoint_id=row.endpoint_id,
                target_label=endpoint_labels.get(row.endpoint_id),
                event_type=row.event_type,
                status=row.status,
                attempt=row.attempt or 1,
                error_message=row.error_message,
                occurred_at=_utc(row.delivered_at)
                if row.delivered_at is not None
                else datetime.now(UTC),
            )
        )

    channels = (
        await db.scalars(
            select(AlertChannel)
            .where(AlertChannel.org_id == org.id)
            .order_by(AlertChannel.id)
        )
    ).all()
    channel_labels = {ch.id: _channel_label(ch) for ch in channels}
    notification_sub = (
        select(
            NotificationDelivery.id,
            NotificationDelivery.channel_id,
            NotificationDelivery.event_type,
            NotificationDelivery.status,
            NotificationDelivery.attempt,
            NotificationDelivery.error_message,
            NotificationDelivery.created_at,
            # Notification groups are org-wide (the Python key was just
            # ``_group_key(...)``), not scoped per channel.
            func.row_number()
            .over(
                partition_by=[_group_key_expr(NotificationDelivery)],
                order_by=_latest_attempt_order(NotificationDelivery),
            )
            .label("rn"),
        )
        .where(NotificationDelivery.org_id == org.id)
        .subquery()
    )
    notification_rows = (
        await db.execute(
            select(
                notification_sub.c.id,
                notification_sub.c.channel_id,
                notification_sub.c.event_type,
                notification_sub.c.status,
                notification_sub.c.attempt,
                notification_sub.c.error_message,
                notification_sub.c.created_at,
            )
            .where(
                notification_sub.c.rn == 1,
                notification_sub.c.status.in_(("failed", "dead")),
            )
            .order_by(notification_sub.c.created_at.desc(), notification_sub.c.id.desc())
            .limit(limit)
        )
    ).all()
    for row in notification_rows:
        items.append(
            DeadLetterItem(
                source="notification",
                delivery_id=row.id,
                channel_id=row.channel_id,
                target_label=channel_labels.get(row.channel_id)
                if row.channel_id is not None
                else None,
                event_type=row.event_type,
                status=row.status,
                attempt=row.attempt or 1,
                error_message=row.error_message,
                occurred_at=_utc(row.created_at)
                if row.created_at is not None
                else datetime.now(UTC),
            )
        )

    # Issue #190: failed subscriber rows are not grouped — bound the
    # query itself with the merge-key order and LIMIT (was: all failed
    # rows, sorted and sliced in Python).
    subscriber_rows = (
        await db.scalars(
            select(SubscriberNotification)
            .join(
                StatusSubscriber,
                SubscriberNotification.subscriber_id == StatusSubscriber.id,
            )
            .where(
                StatusSubscriber.org_id == org.id,
                StatusSubscriber.channel == "webhook",
                SubscriberNotification.status == "failed",
            )
            .order_by(
                SubscriberNotification.created_at.desc(),
                SubscriberNotification.id.desc(),
            )
            .limit(limit)
        )
    ).all()
    for row in subscriber_rows:
        items.append(
            DeadLetterItem(
                source="subscriber_webhook",
                delivery_id=row.id,
                subscriber_id=row.subscriber_id,
                event_type=row.event_type or "incident.opened",
                status=row.status,
                attempt=row.attempts or 0,
                error_message=row.last_error,
                occurred_at=_utc(row.created_at)
                if row.created_at is not None
                else datetime.now(UTC),
            )
        )

    items.sort(
        key=lambda i: (i.occurred_at, i.delivery_id), reverse=True
    )
    return items[:limit]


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


@router.get("/delivery-health", response_model=DeliveryHealthReport)
async def delivery_health(
    days: int = Query(default=30, ge=1, le=365),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> DeliveryHealthReport:
    """Logical-delivery health per target over the trailing window (V14.4).

    Readable by any member; see ``DeliveryHealthReport`` for the
    counting rule.
    """
    return await _build_delivery_health(db, org, days)


@router.get("/delivery-health/export.csv")
async def export_delivery_health_csv(
    days: int = Query(default=30, ge=1, le=365),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """The same delivery-health data as a downloadable flat CSV."""
    report = await _build_delivery_health(db, org, days)
    filename = f"delivery-health-{org.slug}-{days}d.csv"
    return Response(
        content=_render_delivery_health_csv(report, org),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/deliveries/dead-letter", response_model=list[DeadLetterItem])
async def dead_letter_deliveries(
    limit: int = Query(default=50, ge=1, le=200),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[DeadLetterItem]:
    """Unified dead-letter queue, newest first (V14.4).

    Latest terminal attempt per logical webhook/notification delivery
    plus failed subscriber-webhook rows, each tagged with ``source``
    and the ids the V14.1/V14.2 replay endpoints need.
    """
    return await _dead_letter_items(db, org, limit)
