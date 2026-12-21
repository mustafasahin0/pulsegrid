"""Purge-engine tests for feature/data-retention.

All fixtures seed rows directly through ``AsyncSessionLocal`` and drive
``purge_org`` / ``purge_all`` with a fixed ``now`` so cutoffs are exact.
The global window defaults are never shrunk below their validated minima,
so tests use 30-day windows and rows seeded 31+ days in the past.
"""
import json
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from sqlalchemy import func, select

from app.core import retention as retention_module
from app.core.database import AsyncSessionLocal, engine
from app.core.retention import purge_all, purge_org, resolve_effective_days
from app.models import (
    AgentInvestigation,
    AgentInvestigationStep,
    AgentProposedAction,
    AnomalyEvent,
    AuditLog,
    Base,
    CheckResult,
    ExternalDependency,
    ExternalDependencyEvent,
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

NOW = datetime(2026, 6, 1, tzinfo=UTC)
OLD = NOW - timedelta(days=31)  # outside a 30-day window
VERY_OLD = NOW - timedelta(days=100)  # outside a 90-day window
FRESH = NOW - timedelta(days=10)  # inside a 30-day window


@pytest_asyncio.fixture(autouse=True)
async def _reset_schema():
    """Fresh schema per test — these tests seed via AsyncSessionLocal,
    not the HTTP ``client`` fixture that drops/recreates tables."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield


async def _seed_org(db, name="Org A", **windows) -> int:
    org = Organization(name=name, slug=name.lower().replace(" ", "-"))
    db.add(org)
    await db.flush()
    if windows:
        db.add(OrgRetentionSettings(org_id=org.id, **windows))
    await db.commit()
    return org.id


async def _make_monitor(db, org_id: int, name="M1") -> int:
    monitor = Monitor(org_id=org_id, name=name, url="https://example.com")
    db.add(monitor)
    await db.commit()
    return monitor.id


async def _count(db, model, **filters) -> int:
    query = select(func.count()).select_from(model)
    for column, value in filters.items():
        query = query.where(getattr(model, column) == value)
    return int(await db.scalar(query) or 0)


async def test_window_boundary_is_strict_lt():
    """Rows exactly at the cutoff survive; only ``ts < cutoff`` is purged."""
    async with AsyncSessionLocal() as db:
        org_id = await _seed_org(db, check_results_days=30)
        monitor_id = await _make_monitor(db, org_id)
        cutoff = NOW - timedelta(days=30)
        db.add_all(
            [
                CheckResult(
                    monitor_id=monitor_id,
                    status="up",
                    checked_at=cutoff - timedelta(seconds=1),
                ),
                CheckResult(monitor_id=monitor_id, status="up", checked_at=cutoff),
                CheckResult(
                    monitor_id=monitor_id,
                    status="up",
                    checked_at=cutoff + timedelta(seconds=1),
                ),
            ]
        )
        await db.commit()

        results = await purge_org(db, org_id, now=NOW)

    assert results["check_results"] == 1
    async with AsyncSessionLocal() as db:
        assert await _count(db, CheckResult) == 2


async def test_org_scoping_direct_and_join_tables():
    async with AsyncSessionLocal() as db:
        org_a = await _seed_org(db, "Org A", audit_logs_days=90)
        org_b = await _seed_org(db, "Org B", audit_logs_days=90)
        db.add_all(
            [
                AuditLog(org_id=org_a, action="x", resource_type="t", created_at=VERY_OLD),
                AuditLog(org_id=org_b, action="x", resource_type="t", created_at=VERY_OLD),
            ]
        )
        # Join-scoped: webhook deliveries resolve org through the endpoint.
        endpoint_a = WebhookEndpoint(org_id=org_a, url="https://a.example", secret="s")
        endpoint_b = WebhookEndpoint(org_id=org_b, url="https://b.example", secret="s")
        db.add_all([endpoint_a, endpoint_b])
        await db.flush()
        db.add_all(
            [
                WebhookDelivery(
                    endpoint_id=endpoint_a.id,
                    event_type="e",
                    payload_json="{}",
                    success=True,
                    status="delivered",
                    delivered_at=VERY_OLD,
                ),
                WebhookDelivery(
                    endpoint_id=endpoint_b.id,
                    event_type="e",
                    payload_json="{}",
                    success=True,
                    status="delivered",
                    delivered_at=VERY_OLD,
                ),
            ]
        )
        await db.commit()

        await purge_org(db, org_a, now=NOW)

    async with AsyncSessionLocal() as db:
        assert await _count(db, AuditLog, org_id=org_a) == 0
        assert await _count(db, AuditLog, org_id=org_b) == 1
        assert await _count(db, WebhookDelivery) == 1


async def test_delivery_safety_excludes_retry_scheduled_and_scheduled_rows():
    async with AsyncSessionLocal() as db:
        org_id = await _seed_org(db, webhook_deliveries_days=30, notification_deliveries_days=30)
        endpoint = WebhookEndpoint(org_id=org_id, url="https://a.example", secret="s")
        db.add(endpoint)
        await db.flush()
        db.add_all(
            [
                WebhookDelivery(
                    endpoint_id=endpoint.id,
                    event_type="e",
                    payload_json="{}",
                    success=True,
                    status="delivered",
                    delivered_at=OLD,
                ),
                WebhookDelivery(
                    endpoint_id=endpoint.id,
                    event_type="e",
                    payload_json="{}",
                    success=False,
                    status="retry_scheduled",
                    delivered_at=OLD,
                    next_attempt_at=NOW + timedelta(minutes=5),
                ),
                # Terminal status but a retry is still scheduled — kept.
                WebhookDelivery(
                    endpoint_id=endpoint.id,
                    event_type="e",
                    payload_json="{}",
                    success=True,
                    status="delivered",
                    delivered_at=OLD,
                    next_attempt_at=NOW + timedelta(minutes=5),
                ),
                NotificationDelivery(
                    org_id=org_id,
                    channel_type="slack",
                    event_type="e",
                    status="queued",
                    payload_json="{}",
                    created_at=OLD,
                ),
                NotificationDelivery(
                    org_id=org_id,
                    channel_type="slack",
                    event_type="e",
                    status="dead",
                    payload_json="{}",
                    created_at=OLD,
                ),
            ]
        )
        await db.commit()

        results = await purge_org(db, org_id, now=NOW)

    assert results["webhook_deliveries"] == 1
    assert results["notification_deliveries"] == 1
    async with AsyncSessionLocal() as db:
        assert await _count(db, WebhookDelivery) == 2
        assert await _count(db, NotificationDelivery) == 1


async def test_subscriber_notification_queued_excluded():
    async with AsyncSessionLocal() as db:
        org_id = await _seed_org(db, subscriber_notifications_days=30)
        monitor_id = await _make_monitor(db, org_id)
        incident = Incident(org_id=org_id, monitor_id=monitor_id, title="Down")
        subscriber = StatusSubscriber(
            org_id=org_id, endpoint="https://hook.example", unsubscribe_token="t" * 64
        )
        db.add_all([incident, subscriber])
        await db.flush()
        db.add_all(
            [
                SubscriberNotification(
                    subscriber_id=subscriber.id, incident_id=incident.id, status="queued", created_at=OLD
                ),
                SubscriberNotification(
                    subscriber_id=subscriber.id, incident_id=incident.id, status="sent", created_at=OLD
                ),
            ]
        )
        await db.commit()

        results = await purge_org(db, org_id, now=NOW)

    assert results["subscriber_notifications"] == 1


async def test_check_results_slo_window_clamp():
    """An SLO window longer than retention keeps rows retention would drop."""
    async with AsyncSessionLocal() as db:
        org_id = await _seed_org(db, check_results_days=30)
        monitor_id = await _make_monitor(db, org_id)
        db.add(
            SloTarget(
                org_id=org_id,
                monitor_id=monitor_id,
                name="99.9",
                target_pct=99.9,
                window_days=90,
            )
        )
        db.add_all(
            [
                # Older than the 30-day retention cutoff but inside the
                # 90-day SLO window: the clamp keeps it.
                CheckResult(
                    monitor_id=monitor_id, status="up", checked_at=NOW - timedelta(days=50)
                ),
                # Older than both cutoffs.
                CheckResult(
                    monitor_id=monitor_id, status="up", checked_at=NOW - timedelta(days=100)
                ),
            ]
        )
        await db.commit()

        results = await purge_org(db, org_id, now=NOW)

    assert results["check_results"] == 1
    async with AsyncSessionLocal() as db:
        assert await _count(db, CheckResult) == 1


async def test_check_results_unresolved_incident_evidence_window():
    async with AsyncSessionLocal() as db:
        org_id = await _seed_org(db, check_results_days=30)
        monitor_id = await _make_monitor(db, org_id)
        db.add(
            Incident(
                org_id=org_id,
                monitor_id=monitor_id,
                title="Open incident",
                status="investigating",
                started_at=NOW - timedelta(days=40),
            )
        )
        db.add(
            Incident(
                org_id=org_id,
                monitor_id=monitor_id,
                title="Resolved incident",
                status="resolved",
                started_at=NOW - timedelta(days=40),
                resolved_at=NOW - timedelta(days=35),
            )
        )
        db.add_all(
            [
                # At/after an unresolved incident's start: evidence, kept.
                CheckResult(
                    monitor_id=monitor_id, status="down", checked_at=NOW - timedelta(days=35)
                ),
                # Before every incident's start: ordinary history, purged.
                CheckResult(
                    monitor_id=monitor_id, status="up", checked_at=NOW - timedelta(days=45)
                ),
            ]
        )
        await db.commit()

        results = await purge_org(db, org_id, now=NOW)

    assert results["check_results"] == 1
    async with AsyncSessionLocal() as db:
        assert await _count(db, CheckResult) == 1


async def test_batching_deletes_all_rows_in_batches():
    async with AsyncSessionLocal() as db:
        org_id = await _seed_org(db, audit_logs_days=90)
        db.add_all(
            AuditLog(org_id=org_id, action="x", resource_type="t", created_at=VERY_OLD)
            for _ in range(5)
        )
        await db.commit()

        results = await purge_org(db, org_id, now=NOW, batch_size=2)

    assert results["audit_logs"] == 5
    async with AsyncSessionLocal() as db:
        assert await _count(db, AuditLog) == 0


async def test_per_table_cap_limits_deletions():
    async with AsyncSessionLocal() as db:
        org_id = await _seed_org(db, audit_logs_days=90)
        db.add_all(
            AuditLog(org_id=org_id, action="x", resource_type="t", created_at=VERY_OLD)
            for _ in range(5)
        )
        await db.commit()

        results = await purge_org(
            db, org_id, now=NOW, batch_size=2, max_rows_per_org_per_run=3
        )

    assert results["audit_logs"] == 3
    async with AsyncSessionLocal() as db:
        assert await _count(db, AuditLog) == 2


async def test_dry_run_counts_without_deleting():
    async with AsyncSessionLocal() as db:
        org_id = await _seed_org(db, audit_logs_days=90)
        db.add_all(
            AuditLog(org_id=org_id, action="x", resource_type="t", created_at=VERY_OLD)
            for _ in range(3)
        )
        await db.commit()

        results = await purge_org(db, org_id, now=NOW, dry_run=True)

    assert results["audit_logs"] == 3
    async with AsyncSessionLocal() as db:
        assert await _count(db, AuditLog) == 3


async def test_purge_all_disabled_is_noop(monkeypatch):
    monkeypatch.setattr(retention_module.settings, "retention_enabled", False)
    async with AsyncSessionLocal() as db:
        org_id = await _seed_org(db, audit_logs_days=90)
        db.add(
            AuditLog(org_id=org_id, action="x", resource_type="t", created_at=VERY_OLD)
        )
        await db.commit()

        assert await purge_all(db, now=NOW) == {}

    async with AsyncSessionLocal() as db:
        assert await _count(db, AuditLog) == 1


async def test_purge_all_stamps_last_purged_and_audits_counts_only():
    async with AsyncSessionLocal() as db:
        org_id = await _seed_org(db, audit_logs_days=90)
        db.add_all(
            AuditLog(org_id=org_id, action="x", resource_type="t", created_at=VERY_OLD)
            for _ in range(2)
        )
        await db.commit()

        results = await purge_all(db, now=NOW)

    assert results[org_id]["audit_logs"] == 2
    async with AsyncSessionLocal() as db:
        row = await db.scalar(
            select(OrgRetentionSettings).where(OrgRetentionSettings.org_id == org_id)
        )
        # SQLite stores no tzinfo; compare as naive UTC.
        assert row.last_purged_at == NOW.replace(tzinfo=None)
        # The purge audit row itself was written after the audit purge,
        # so it survives its own run.
        purge_rows = (
            await db.execute(
                select(AuditLog).where(AuditLog.action == "retention.purge")
            )
        ).scalars().all()
        assert len(purge_rows) == 1
        metadata = json.loads(purge_rows[0].metadata_json)
        assert metadata == {"audit_logs": 2}
        assert purge_rows[0].actor_user_id is None


async def test_investigation_children_deleted_with_parent_running_kept():
    async with AsyncSessionLocal() as db:
        org_id = await _seed_org(db, agent_investigations_days=30)
        monitor_id = await _make_monitor(db, org_id)
        incident = Incident(org_id=org_id, monitor_id=monitor_id, title="Down")
        db.add(incident)
        await db.flush()
        done = AgentInvestigation(
            org_id=org_id, incident_id=incident.id, status="completed", started_at=OLD
        )
        running = AgentInvestigation(
            org_id=org_id, incident_id=incident.id, status="running", started_at=OLD
        )
        db.add_all([done, running])
        await db.flush()
        db.add_all(
            [
                AgentInvestigationStep(
                    investigation_id=done.id, org_id=org_id, step_order=1, tool_name="t"
                ),
                AgentProposedAction(
                    investigation_id=done.id,
                    org_id=org_id,
                    action_type="acknowledge_incident",
                    title="Ack",
                ),
                AgentInvestigationStep(
                    investigation_id=running.id, org_id=org_id, step_order=1, tool_name="t"
                ),
            ]
        )
        await db.commit()

        results = await purge_org(db, org_id, now=NOW)

    assert results["agent_investigations"] == 1
    async with AsyncSessionLocal() as db:
        assert await _count(db, AgentInvestigation) == 1
        assert await _count(db, AgentInvestigationStep) == 1
        assert await _count(db, AgentProposedAction) == 0


async def test_open_anomaly_and_period_and_pending_exclusions():
    async with AsyncSessionLocal() as db:
        org_id = await _seed_org(
            db,
            anomaly_events_days=30,
            report_runs_days=30,
            remediation_runs_days=30,
        )
        monitor_id = await _make_monitor(db, org_id)
        from app.models import AnomalyRule

        db.add(AnomalyRule(org_id=org_id, monitor_id=monitor_id))
        report = ScheduledReport(org_id=org_id, name="R", cadence="daily", report_type="uptime_summary")
        action = RemediationAction(org_id=org_id, name="A", url="https://x.example")
        db.add_all([report, action])
        await db.flush()
        rule = await db.scalar(select(AnomalyRule).where(AnomalyRule.monitor_id == monitor_id))
        rule_id = rule.id
        db.add_all(
            [
                AnomalyEvent(
                    org_id=org_id,
                    rule_id=rule_id,
                    monitor_id=monitor_id,
                    observed_value=1.0,
                    baseline_mean=0.0,
                    baseline_stddev=1.0,
                    z_score=9.0,
                    status="open",
                    detected_at=OLD,
                ),
                AnomalyEvent(
                    org_id=org_id,
                    rule_id=rule_id,
                    monitor_id=monitor_id,
                    observed_value=1.0,
                    baseline_mean=0.0,
                    baseline_stddev=1.0,
                    z_score=9.0,
                    status="acknowledged",
                    detected_at=OLD,
                ),
                # Period still inside the window: not old, despite old created_at.
                ReportRun(
                    report_id=report.id,
                    period_start=NOW - timedelta(days=20),
                    period_end=NOW - timedelta(days=10),
                    created_at=OLD,
                ),
                ReportRun(
                    report_id=report.id,
                    period_start=NOW - timedelta(days=60),
                    period_end=NOW - timedelta(days=45),
                    created_at=OLD,
                ),
                RemediationRun(action_id=action.id, status="pending", created_at=OLD),
                RemediationRun(action_id=action.id, status="success", created_at=OLD),
            ]
        )
        await db.commit()

        results = await purge_org(db, org_id, now=NOW)

    assert results["anomaly_events"] == 1
    assert results["report_runs"] == 1
    assert results["remediation_runs"] == 1


async def test_join_and_direct_tables_purge():
    async with AsyncSessionLocal() as db:
        org_a = await _seed_org(db, "Org A", synthetic_runs_days=30, external_dependency_events_days=30, monitor_revisions_days=30)
        workflow = SyntheticWorkflow(org_id=org_a, name="W")
        dependency = ExternalDependency(org_id=org_a, name="D")
        monitor_a = await _make_monitor(db, org_a)
        db.add_all([workflow, dependency])
        await db.flush()
        db.add_all(
            [
                SyntheticRun(workflow_id=workflow.id, status="up", ran_at=OLD),
                ExternalDependencyEvent(
                    dependency_id=dependency.id,
                    previous_status="operational",
                    new_status="outage",
                    recorded_at=OLD,
                ),
                MonitorRevision(
                    org_id=org_a,
                    monitor_id=monitor_a,
                    version=1,
                    snapshot_json="{}",
                    change_summary="init",
                    created_at=OLD,
                ),
            ]
        )
        await db.commit()

        results = await purge_org(db, org_a, now=NOW)

    assert results["synthetic_runs"] == 1
    assert results["external_dependency_events"] == 1
    assert results["monitor_revisions"] == 1
    async with AsyncSessionLocal() as db:
        assert await _count(db, SyntheticRun) == 0
        assert await _count(db, ExternalDependencyEvent) == 0
        assert await _count(db, MonitorRevision) == 0


async def test_invalid_stored_window_skips_only_its_table():
    async with AsyncSessionLocal() as db:
        # check_results_days=5 is below the 30-day minimum — written
        # directly, bypassing the API/config guards, to prove fail-closed.
        org_id = await _seed_org(db, check_results_days=5, audit_logs_days=90)
        monitor_id = await _make_monitor(db, org_id)
        db.add_all(
            [
                CheckResult(monitor_id=monitor_id, status="up", checked_at=OLD),
                AuditLog(org_id=org_id, action="x", resource_type="t", created_at=VERY_OLD),
            ]
        )
        await db.commit()

        results = await purge_org(db, org_id, now=NOW)

    assert results["check_results"] == 0
    assert results["audit_logs"] == 1
    async with AsyncSessionLocal() as db:
        assert await _count(db, CheckResult) == 1


async def test_org_without_settings_row_purges_on_globals():
    async with AsyncSessionLocal() as db:
        org_id = await _seed_org(db)  # no settings row at all
        # Global audit_logs default is 365 days.
        db.add(
            AuditLog(
                org_id=org_id,
                action="x",
                resource_type="t",
                created_at=NOW - timedelta(days=400),
            )
        )
        await db.commit()

        results = await purge_all(db, now=NOW)

    assert results[org_id]["audit_logs"] == 1
    async with AsyncSessionLocal() as db:
        # Only the purge's own audit row remains.
        assert await _count(db, AuditLog, action="retention.purge") == 1
        assert await _count(db, AuditLog) == 1
        # purge_all must not write a settings row for orgs that never had one.
        assert await _count(db, OrgRetentionSettings) == 0


def test_resolve_effective_days_inherit_override_and_validate():
    from app.core.config import settings

    assert resolve_effective_days(None, settings)["check_results_days"] == 90
    assert resolve_effective_days(None, settings)["audit_logs_days"] == 365

    row = OrgRetentionSettings(check_results_days=45)
    assert resolve_effective_days(row, settings)["check_results_days"] == 45
    assert resolve_effective_days(row, settings)["audit_logs_days"] == 365

    bad = OrgRetentionSettings(check_results_days=5)
    with pytest.raises(ValueError):
        resolve_effective_days(bad, settings)
