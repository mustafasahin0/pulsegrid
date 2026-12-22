"""Data retention: effective-window resolution and the purge job.

Pure-ish helpers shared by the worker (``purge_all``) and the settings
API (``resolve_effective_days``). All cutoffs are computed in Python
(``now - timedelta(days=...)``, UTC-aware) and bound as parameters —
never SQL interval arithmetic — so the in-memory SQLite tests and
PostgreSQL agree. Every predicate is strictly ``< cutoff``: a row
exactly at the cutoff, and any row with a NULL timestamp, survives.

Org scoping is resolved per table through an explicit join/subquery on
``org_id`` — never delete by timestamp alone. Safety exclusions keep
in-flight or still-referenced data (retry-scheduled deliveries, open
incidents/anomalies, running investigations, pending remediation,
report periods still inside the window, and ``check_results`` inside
an unresolved incident's evidence window or an SLO window).

Plan-tier caps are deliberately not enforced here: ``Organization.plan``
is billing-owned and nothing tenant-facing writes it.
"""
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, exists, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, settings
from app.models import (
    AgentInvestigation,
    AgentInvestigationStep,
    AgentProposedAction,
    AnomalyEvent,
    AuditLog,
    BrowserRun,
    CheckResult,
    ExternalDependency,
    ExternalDependencyEvent,
    InboundEvent,
    Incident,
    Monitor,
    MonitorRevision,
    NotificationDelivery,
    Organization,
    OrgRetentionSettings,
    RemediationAction,
    RemediationRun,
    ReportRun,
    ScheduledReport,
    SloTarget,
    StatusSubscriber,
    SubscriberNotification,
    SyntheticRun,
    SyntheticWorkflow,
    WebhookDelivery,
    WebhookEndpoint,
)

logger = logging.getLogger(__name__)

#: (settings-row field, global Settings attribute, min days, max days).
#: Single source of truth shared by config validation, the PATCH schema
#: bounds, and ``resolve_effective_days``.
WINDOWS: tuple[tuple[str, str, int, int], ...] = (
    ("check_results_days", "retention_check_results_days", 30, 365),
    ("synthetic_runs_days", "retention_synthetic_runs_days", 30, 365),
    ("webhook_deliveries_days", "retention_webhook_deliveries_days", 30, 365),
    (
        "notification_deliveries_days",
        "retention_notification_deliveries_days",
        30,
        365,
    ),
    (
        "subscriber_notifications_days",
        "retention_subscriber_notifications_days",
        30,
        365,
    ),
    ("anomaly_events_days", "retention_anomaly_events_days", 30, 365),
    ("audit_logs_days", "retention_audit_logs_days", 90, 1825),
    ("report_runs_days", "retention_report_runs_days", 30, 730),
    ("inbound_events_days", "retention_inbound_events_days", 30, 365),
    (
        "external_dependency_events_days",
        "retention_external_dependency_events_days",
        30,
        365,
    ),
    ("remediation_runs_days", "retention_remediation_runs_days", 30, 730),
    ("agent_investigations_days", "retention_agent_investigations_days", 30, 365),
    ("monitor_revisions_days", "retention_monitor_revisions_days", 7, 365),
)


def _as_utc(value: datetime) -> datetime:
    """Naive datetimes are treated as UTC (SQLite stores no offset)."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _effective_days_for_field(
    settings_row: OrgRetentionSettings | None,
    global_settings: Settings,
    window: tuple[str, str, int, int],
) -> int:
    field_name, global_attr, minimum, maximum = window
    value = getattr(global_settings, global_attr)
    if settings_row is not None:
        stored = getattr(settings_row, field_name)
        if stored is not None:
            value = stored
    if not isinstance(value, int) or not minimum <= value <= maximum:
        raise ValueError(f"{field_name} must be between {minimum} and {maximum} days")
    return value


def resolve_effective_days(
    settings_row: OrgRetentionSettings | None,
    global_settings: Settings,
) -> dict[str, int]:
    """Stored value when set, else the global default — validated.

    Raises ``ValueError`` on an out-of-bounds stored value so callers
    fail closed (purge skips the table; the API surfaces the error)
    rather than purging on a corrupt window.
    """
    return {
        window[0]: _effective_days_for_field(settings_row, global_settings, window)
        for window in WINDOWS
    }


def _delivery_safety(model: Any) -> Callable[..., list[Any]]:
    """Exclude non-terminal delivery rows and rows awaiting a retry."""

    def _safety(db: Any, org_id: int, cutoff: datetime, now: datetime) -> list[Any]:
        return [
            model.status.notin_(("retry_scheduled", "queued", "pending")),
            model.next_attempt_at.is_(None),
        ]

    return _safety


@dataclass
class TableSpec:
    """One purgeable table: model, timestamp, window field, scoping."""

    key: str
    model: Any
    ts_attr: str
    window_field: str
    #: Build the org-scoped candidate select (ids only) for this table.
    scope: Callable[[int], Any]
    #: Extra safety predicates (model columns, cutoff-aware).
    safety: Callable[..., list[Any]] = field(
        default=lambda db, org_id, cutoff, now: []
    )
    #: Delete dependent child rows for a batch of parent ids first.
    #: SQLite does not enforce FK cascades and ORM ``delete()`` statements
    #: do not fire ORM cascades, so investigation children are removed
    #: explicitly instead of relying on ON DELETE CASCADE.
    pre_delete: Callable[..., Any] | None = None
    #: ``check_results`` gets a dedicated purge (SLO clamp + incident
    #: evidence window); all other tables use the generic batch loop.
    special: bool = False


def _join_scope(model: Any, parent: Any, fk: Any, parent_org: Any) -> Callable[[int], Any]:
    def _scope(org_id: int) -> Any:
        return select(model.id).join(parent, fk == parent.id).where(parent_org == org_id)

    return _scope


def _direct_scope(model: Any) -> Callable[[int], Any]:
    def _scope(org_id: int) -> Any:
        return select(model.id).where(model.org_id == org_id)

    return _scope


async def _delete_investigation_children(db: AsyncSession, batch_ids: list[int]) -> None:
    await db.execute(
        delete(AgentInvestigationStep).where(
            AgentInvestigationStep.investigation_id.in_(batch_ids)
        )
    )
    await db.execute(
        delete(AgentProposedAction).where(
            AgentProposedAction.investigation_id.in_(batch_ids)
        )
    )


def _report_runs_safety(db: Any, org_id: int, cutoff: datetime, now: datetime) -> list[Any]:
    # A run covering a period still inside the window is not "old".
    return [ReportRun.period_end < cutoff]


TABLE_SPECS: tuple[TableSpec, ...] = (
    TableSpec(
        key="check_results",
        model=CheckResult,
        ts_attr="checked_at",
        window_field="check_results_days",
        scope=lambda org_id: select(CheckResult.id),
        special=True,
    ),
    TableSpec(
        key="synthetic_runs",
        model=SyntheticRun,
        ts_attr="ran_at",
        window_field="synthetic_runs_days",
        scope=_join_scope(
            SyntheticRun, SyntheticWorkflow, SyntheticRun.workflow_id, SyntheticWorkflow.org_id
        ),
    ),
    TableSpec(
        key="webhook_deliveries",
        model=WebhookDelivery,
        ts_attr="delivered_at",
        window_field="webhook_deliveries_days",
        scope=_join_scope(
            WebhookDelivery, WebhookEndpoint, WebhookDelivery.endpoint_id, WebhookEndpoint.org_id
        ),
        safety=_delivery_safety(WebhookDelivery),
    ),
    TableSpec(
        key="notification_deliveries",
        model=NotificationDelivery,
        ts_attr="created_at",
        window_field="notification_deliveries_days",
        scope=_direct_scope(NotificationDelivery),
        safety=_delivery_safety(NotificationDelivery),
    ),
    TableSpec(
        key="subscriber_notifications",
        model=SubscriberNotification,
        ts_attr="created_at",
        window_field="subscriber_notifications_days",
        scope=_join_scope(
            SubscriberNotification,
            StatusSubscriber,
            SubscriberNotification.subscriber_id,
            StatusSubscriber.org_id,
        ),
        safety=_delivery_safety(SubscriberNotification),
    ),
    TableSpec(
        key="anomaly_events",
        model=AnomalyEvent,
        ts_attr="detected_at",
        window_field="anomaly_events_days",
        scope=_direct_scope(AnomalyEvent),
        safety=lambda db, org_id, cutoff, now: [AnomalyEvent.status != "open"],
    ),
    TableSpec(
        key="audit_logs",
        model=AuditLog,
        ts_attr="created_at",
        window_field="audit_logs_days",
        scope=_direct_scope(AuditLog),
    ),
    TableSpec(
        key="report_runs",
        model=ReportRun,
        ts_attr="created_at",
        window_field="report_runs_days",
        scope=_join_scope(
            ReportRun, ScheduledReport, ReportRun.report_id, ScheduledReport.org_id
        ),
        safety=_report_runs_safety,
    ),
    TableSpec(
        key="inbound_events",
        model=InboundEvent,
        ts_attr="received_at",
        window_field="inbound_events_days",
        scope=_direct_scope(InboundEvent),
    ),
    TableSpec(
        key="external_dependency_events",
        model=ExternalDependencyEvent,
        ts_attr="recorded_at",
        window_field="external_dependency_events_days",
        scope=_join_scope(
            ExternalDependencyEvent,
            ExternalDependency,
            ExternalDependencyEvent.dependency_id,
            ExternalDependency.org_id,
        ),
    ),
    TableSpec(
        key="remediation_runs",
        model=RemediationRun,
        ts_attr="created_at",
        window_field="remediation_runs_days",
        scope=_join_scope(
            RemediationRun,
            RemediationAction,
            RemediationRun.action_id,
            RemediationAction.org_id,
        ),
        safety=lambda db, org_id, cutoff, now: [RemediationRun.status != "pending"],
    ),
    TableSpec(
        key="agent_investigations",
        model=AgentInvestigation,
        ts_attr="started_at",
        window_field="agent_investigations_days",
        scope=_direct_scope(AgentInvestigation),
        safety=lambda db, org_id, cutoff, now: [
            AgentInvestigation.status != "running"
        ],
        pre_delete=_delete_investigation_children,
    ),
    TableSpec(
        key="monitor_revisions",
        model=MonitorRevision,
        ts_attr="created_at",
        window_field="monitor_revisions_days",
        scope=_direct_scope(MonitorRevision),
    ),
    # V18: browser runs purge on the global retention_browser_runs_days
    # window only — there is no per-org OrgRetentionSettings column, so
    # ``purge_org`` falls back to the global setting (see below).
    TableSpec(
        key="browser_runs",
        model=BrowserRun,
        ts_attr="ran_at",
        window_field="browser_runs_days",
        scope=_direct_scope(BrowserRun),
    ),
)


def _candidate_ids(spec: TableSpec, org_id: int, cutoff: datetime, now: datetime) -> Any:
    """Org-scoped candidate id select: ts < cutoff plus safety predicates."""
    ts = getattr(spec.model, spec.ts_attr)
    query = spec.scope(org_id).where(ts < cutoff)
    for predicate in spec.safety(None, org_id, cutoff, now):
        query = query.where(predicate)
    return query.order_by(ts, spec.model.id)


async def _purge_generic(
    db: AsyncSession,
    spec: TableSpec,
    org_id: int,
    *,
    now: datetime,
    days: int,
    dry_run: bool,
    batch_size: int,
    cap: int,
) -> int:
    cutoff = now - timedelta(days=days)
    if dry_run:
        count = await db.scalar(
            select(func.count()).select_from(_candidate_ids(spec, org_id, cutoff, now).subquery())
        )
        return int(count or 0)
    deleted = 0
    while deleted < cap:
        remaining = cap - deleted
        batch = min(batch_size, remaining)
        batch_ids = list(
            (await db.scalars(_candidate_ids(spec, org_id, cutoff, now).limit(batch))).all()
        )
        if not batch_ids:
            break
        if spec.pre_delete is not None:
            await spec.pre_delete(db, batch_ids)
        await db.execute(delete(spec.model).where(spec.model.id.in_(batch_ids)))
        deleted += len(batch_ids)
        if len(batch_ids) < batch:
            break
    await db.commit()
    return deleted


async def _purge_check_results(
    db: AsyncSession,
    org_id: int,
    *,
    now: datetime,
    days: int,
    dry_run: bool,
    batch_size: int,
    cap: int,
) -> int:
    """Retention + SLO-window clamp + unresolved-incident evidence window.

    SLO windows are computed live from raw rows, so a monitor's cutoff
    is clamped to ``now - SloTarget.window_days`` (longest window wins).
    Rows at/after an unresolved incident's ``started_at`` on the same
    monitor are kept regardless of age.
    """
    retention_cutoff = now - timedelta(days=days)
    slo_rows = (
        await db.execute(
            select(SloTarget.monitor_id, func.max(SloTarget.window_days))
            .join(Monitor, SloTarget.monitor_id == Monitor.id)
            .where(Monitor.org_id == org_id)
            .group_by(SloTarget.monitor_id)
        )
    ).all()
    slo_windows = {int(mid): int(window) for mid, window in slo_rows}
    monitor_ids = list(
        (await db.scalars(select(Monitor.id).where(Monitor.org_id == org_id))).all()
    )
    groups: dict[datetime, list[int]] = {}
    for monitor_id in monitor_ids:
        cutoff = retention_cutoff
        if monitor_id in slo_windows:
            # The SLO window needs rows back to now - window_days, so
            # when it is longer than the retention window the cutoff
            # must move EARLIER (min), never later.
            cutoff = min(cutoff, now - timedelta(days=slo_windows[monitor_id]))
        groups.setdefault(cutoff, []).append(monitor_id)

    incident_guard = ~exists(
        select(1).where(
            Incident.monitor_id == CheckResult.monitor_id,
            Incident.status != "resolved",
            Incident.started_at <= CheckResult.checked_at,
        )
    )

    def _candidate(cutoff: datetime, group_ids: list[int]) -> Any:
        return (
            select(CheckResult.id)
            .where(
                CheckResult.monitor_id.in_(group_ids),
                CheckResult.checked_at < cutoff,
                incident_guard,
            )
            .order_by(CheckResult.checked_at, CheckResult.id)
        )

    total = 0
    for cutoff, group_ids in groups.items():
        if dry_run:
            count = await db.scalar(
                select(func.count()).select_from(_candidate(cutoff, group_ids).subquery())
            )
            total += int(count or 0)
            continue
        while total < cap:
            remaining = cap - total
            batch = min(batch_size, remaining)
            batch_ids = list(
                (await db.scalars(_candidate(cutoff, group_ids).limit(batch))).all()
            )
            if not batch_ids:
                break
            await db.execute(delete(CheckResult).where(CheckResult.id.in_(batch_ids)))
            total += len(batch_ids)
            if len(batch_ids) < batch:
                break
    if not dry_run:
        await db.commit()
    return total


async def purge_org(
    db: AsyncSession,
    org_id: int,
    *,
    now: datetime,
    dry_run: bool = False,
    batch_size: int | None = None,
    max_rows_per_org_per_run: int | None = None,
) -> dict[str, int]:
    """Purge one org's expired rows table by table; commit per table.

    A bad stored window or a DB error for one table rolls back and the
    remaining tables still purge — never raise out of the purge pass.
    Returns per-table deleted (or, in dry-run, counted) rows.
    """
    now = _as_utc(now)
    batch = batch_size if batch_size is not None else settings.retention_batch_size
    cap = (
        max_rows_per_org_per_run
        if max_rows_per_org_per_run is not None
        else settings.retention_max_rows_per_org_per_run
    )
    row = await db.scalar(
        select(OrgRetentionSettings).where(OrgRetentionSettings.org_id == org_id)
    )
    # Resolve every window ONCE, before the first per-table commit
    # expires the settings row. An invalid stored window skips only its
    # own table (fail closed per table, never crash the pass).
    days_by_field: dict[str, int | None] = {}
    for window in WINDOWS:
        try:
            days_by_field[window[0]] = _effective_days_for_field(row, settings, window)
        except ValueError:
            days_by_field[window[0]] = None
    # V18: browser_runs has no per-org window; use the global default.
    days_by_field.setdefault(
        "browser_runs_days", getattr(settings, "retention_browser_runs_days", 30)
    )
    results: dict[str, int] = {}
    for spec in TABLE_SPECS:
        try:
            days = days_by_field.get(spec.window_field)
            if days is None:
                logger.warning(
                    "retention: skipping %s for org %s: invalid window",
                    spec.key,
                    org_id,
                )
                results[spec.key] = 0
                continue
            if spec.special:
                results[spec.key] = await _purge_check_results(
                    db,
                    org_id,
                    now=now,
                    days=days,
                    dry_run=dry_run,
                    batch_size=batch,
                    cap=cap,
                )
            else:
                results[spec.key] = await _purge_generic(
                    db,
                    spec,
                    org_id,
                    now=now,
                    days=days,
                    dry_run=dry_run,
                    batch_size=batch,
                    cap=cap,
                )
        except Exception:  # noqa: BLE001 — one table must not kill the run
            await db.rollback()
            logger.exception(
                "retention purge failed for %s (org %s)", spec.key, org_id
            )
            results[spec.key] = 0
    return results


async def purge_all(
    db: AsyncSession,
    *,
    now: datetime | None = None,
    dry_run: bool | None = None,
    force: bool = False,
) -> dict[int, dict[str, int]]:
    """Purge every org, least-recently-purged first (fairness).

    Orgs without a settings row purge on global defaults without one
    being written. ``dry_run=None`` follows ``retention_dry_run``;
    ``retention_enabled=False`` no-ops unless ``force`` is given. After
    a real run with deletions, one ``retention.purge`` audit row
    (counts only) is staged and ``last_purged_at`` stamped, committed
    together — the audit row is written after the audit-log purge, so
    it survives its own run.
    """
    if not settings.retention_enabled and not force:
        return {}
    now = _as_utc(now) if now is not None else datetime.now(UTC)
    if dry_run is None:
        dry_run = settings.retention_dry_run
    org_ids = list((await db.scalars(select(Organization.id))).all())
    rows = list(
        (await db.scalars(select(OrgRetentionSettings))).all()
    )
    rows_by_org = {row.org_id: row for row in rows}
    # NULLS FIRST, then oldest first, then id — neglected orgs go first.
    ordered = sorted(
        rows,
        key=lambda row: (
            row.last_purged_at is not None,
            row.last_purged_at or datetime.min.replace(tzinfo=UTC),
            row.org_id,
        ),
    )
    sequence: list[tuple[int, OrgRetentionSettings | None]] = [
        (row.org_id, row) for row in ordered
    ]
    sequence.extend(
        (org_id, None) for org_id in sorted(org_ids) if org_id not in rows_by_org
    )
    results: dict[int, dict[str, int]] = {}
    for org_id, row in sequence:
        try:
            per_table = await purge_org(db, org_id, now=now, dry_run=dry_run)
        except Exception:  # noqa: BLE001 — keep purging other orgs
            await db.rollback()
            logger.exception("retention purge failed for org %s", org_id)
            continue
        results[org_id] = per_table
        total = sum(per_table.values())
        if total and not dry_run:
            try:
                from app.api.v1.audit import record_audit

                await record_audit(
                    db,
                    org_id,
                    "retention.purge",
                    resource_type="org_retention_settings",
                    resource_id=org_id,
                    actor_user_id=None,
                    metadata={key: count for key, count in per_table.items() if count},
                )
                if row is not None:
                    # update() statement: the per-table commits inside
                    # purge_org expired the ORM row, so do not touch it.
                    await db.execute(
                        update(OrgRetentionSettings)
                        .where(OrgRetentionSettings.org_id == org_id)
                        .values(last_purged_at=now)
                    )
                await db.commit()
            except Exception:  # noqa: BLE001 — stamping is best-effort
                await db.rollback()
                logger.exception(
                    "retention: failed to stamp/audit purge for org %s", org_id
                )
    return results
