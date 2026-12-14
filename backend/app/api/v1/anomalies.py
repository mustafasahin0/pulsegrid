"""V8.1: anomaly detection & latency baseline alerts.

CRUD for per-monitor anomaly rules plus an on-demand evaluation endpoint:
POST ``/anomalies/evaluate/{monitor_id}`` computes the baseline mean and
standard deviation (population) from the monitor's check-result latencies
inside the rule's ``baseline_window_hours`` window, derives a z-score for
the observed value and raises an ``anomaly_events`` row whenever
``abs(z_score) >= z_score_threshold``.

The observed value defaults to the monitor's latest recorded latency
(``last_latency_ms``, falling back to the most recent check result) and
can be overridden per request. A window with fewer than two samples has
no meaningful spread, and a zero-variance baseline cannot prove an
anomaly — both yield ``z_score = None`` / ``0.0`` respectively and never
raise events.

Mutations are writer-gated (owner/admin) and audited.
"""
import statistics
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.models import (
    AnomalyEvent,
    AnomalyRule,
    CheckResult,
    Monitor,
    Organization,
)
from app.schemas import (
    AnomalyEvaluateRequest,
    AnomalyEvaluateResponse,
    AnomalyEvaluationResult,
    AnomalyEventListResponse,
    AnomalyEventRead,
    AnomalyEventStatus,
    AnomalyRuleCreateRequest,
    AnomalyRulePatchRequest,
    AnomalyRuleRead,
)

router = APIRouter(prefix="/anomalies", tags=["anomalies"])

# Baselines with fewer samples have no meaningful spread (and a
# zero-variance baseline cannot prove an anomaly), so evaluations skip
# event creation in both cases.
_MIN_BASELINE_SAMPLES = 2


async def _get_org_rule(
    db: AsyncSession, org: Organization, rule_id: int
) -> AnomalyRule:
    rule = await db.get(AnomalyRule, rule_id)
    if rule is None or rule.org_id != org.id:
        raise HTTPException(status_code=404, detail="Anomaly rule not found")
    return rule


async def _get_org_monitor(
    db: AsyncSession, org: Organization, monitor_id: int
) -> Monitor:
    monitor = await db.get(Monitor, monitor_id)
    if monitor is None or monitor.org_id != org.id:
        raise HTTPException(status_code=404, detail="Monitor not found")
    return monitor


async def _resolve_observed_value(
    db: AsyncSession, monitor: Monitor, body: AnomalyEvaluateRequest
) -> float:
    """Explicit observed value wins; otherwise the monitor's latest
    recorded latency (``last_latency_ms``, then the newest check result)."""
    if body.observed_value is not None:
        return float(body.observed_value)
    if monitor.last_latency_ms is not None:
        return float(monitor.last_latency_ms)
    latest = await db.scalar(
        select(CheckResult.latency_ms)
        .where(
            CheckResult.monitor_id == monitor.id,
            CheckResult.latency_ms.is_not(None),
        )
        .order_by(CheckResult.checked_at.desc(), CheckResult.id.desc())
        .limit(1)
    )
    if latest is None:
        raise HTTPException(
            status_code=400,
            detail="No observed value available — pass observed_value",
        )
    return float(latest)


async def _baseline_values(
    db: AsyncSession, rule: AnomalyRule
) -> list[float]:
    """Latency samples inside the rule's trailing baseline window."""
    cutoff = datetime.now(UTC) - timedelta(hours=rule.baseline_window_hours)
    rows = (
        await db.scalars(
            select(CheckResult.latency_ms)
            .where(
                CheckResult.monitor_id == rule.monitor_id,
                CheckResult.latency_ms.is_not(None),
                CheckResult.checked_at >= cutoff,
            )
        )
    ).all()
    return [float(value) for value in rows]


async def _evaluate_rule(
    db: AsyncSession,
    org: Organization,
    rule: AnomalyRule,
    observed: float,
) -> tuple[AnomalyEvaluationResult, AnomalyEvent | None]:
    """Compare one observed value against the rule's baseline; raise an
    event when the z-score crosses the threshold. Returns the result and
    the freshly created event (if any) — committed by the caller."""
    values = await _baseline_values(db, rule)
    sample_count = len(values)
    if sample_count < _MIN_BASELINE_SAMPLES:
        return (
            AnomalyEvaluationResult(
                rule_id=rule.id,
                monitor_id=rule.monitor_id,
                metric=rule.metric,
                observed_value=observed,
                baseline_mean=None,
                baseline_stddev=None,
                z_score=None,
                z_score_threshold=rule.z_score_threshold,
                sample_count=sample_count,
                is_anomaly=False,
            ),
            None,
        )

    mean = statistics.fmean(values)
    stddev = statistics.pstdev(values)
    if stddev <= 1e-12:
        # Zero-variance baseline: nothing statistically anomalous.
        z_score = 0.0
    else:
        z_score = (observed - mean) / stddev
    is_anomaly = abs(z_score) >= rule.z_score_threshold

    event: AnomalyEvent | None = None
    if is_anomaly:
        event = AnomalyEvent(
            org_id=org.id,
            rule_id=rule.id,
            monitor_id=rule.monitor_id,
            observed_value=observed,
            baseline_mean=mean,
            baseline_stddev=stddev,
            z_score=z_score,
            status="open",
        )
        db.add(event)
        await db.flush()
        # detected_at is a server default — load it before the response
        # model reads it (async sessions can't lazy-load implicitly).
        await db.refresh(event)

    return (
        AnomalyEvaluationResult(
            rule_id=rule.id,
            monitor_id=rule.monitor_id,
            metric=rule.metric,
            observed_value=observed,
            baseline_mean=mean,
            baseline_stddev=stddev,
            z_score=z_score,
            z_score_threshold=rule.z_score_threshold,
            sample_count=sample_count,
            is_anomaly=is_anomaly,
            event=AnomalyEventRead.model_validate(event) if event else None,
        ),
        event,
    )


# --- Rules CRUD -------------------------------------------------------------------
@router.get("/rules", response_model=list[AnomalyRuleRead])
async def list_anomaly_rules(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[AnomalyRule]:
    rows = (
        await db.scalars(
            select(AnomalyRule)
            .where(AnomalyRule.org_id == org.id)
            .order_by(AnomalyRule.id)
        )
    ).all()
    return list(rows)


@router.post(
    "/rules", response_model=AnomalyRuleRead, status_code=status.HTTP_201_CREATED
)
async def create_anomaly_rule(
    body: AnomalyRuleCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> AnomalyRule:
    await _get_org_monitor(db, org, body.monitor_id)
    rule = AnomalyRule(
        org_id=org.id,
        monitor_id=body.monitor_id,
        metric=body.metric,
        z_score_threshold=body.z_score_threshold,
        baseline_window_hours=body.baseline_window_hours,
    )
    db.add(rule)
    await db.flush()
    await record_audit(
        db,
        org.id,
        "anomaly_rule.create",
        resource_type="anomaly_rule",
        resource_id=rule.id,
        actor_user_id=actor_id,
        metadata={
            "monitor_id": rule.monitor_id,
            "metric": rule.metric,
            "z_score_threshold": rule.z_score_threshold,
            "baseline_window_hours": rule.baseline_window_hours,
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(rule)
    return rule


@router.get("/rules/{rule_id}", response_model=AnomalyRuleRead)
async def get_anomaly_rule(
    rule_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> AnomalyRule:
    return await _get_org_rule(db, org, rule_id)


@router.patch("/rules/{rule_id}", response_model=AnomalyRuleRead)
async def patch_anomaly_rule(
    rule_id: int,
    body: AnomalyRulePatchRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> AnomalyRule:
    rule = await _get_org_rule(db, org, rule_id)
    updates = body.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(rule, field, value)
    await record_audit(
        db,
        org.id,
        "anomaly_rule.update",
        resource_type="anomaly_rule",
        resource_id=rule.id,
        actor_user_id=actor_id,
        metadata={"changed": sorted(updates.keys())},
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(rule)
    return rule


@router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_anomaly_rule(
    rule_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    rule = await _get_org_rule(db, org, rule_id)
    await record_audit(
        db,
        org.id,
        "anomaly_rule.delete",
        resource_type="anomaly_rule",
        resource_id=rule.id,
        actor_user_id=actor_id,
        metadata={"monitor_id": rule.monitor_id},
        ip_address=ip_addr,
    )
    await db.delete(rule)
    await db.commit()


# --- Evaluation -------------------------------------------------------------------
@router.post("/evaluate/{monitor_id}", response_model=AnomalyEvaluateResponse)
async def evaluate_monitor(
    monitor_id: int,
    body: AnomalyEvaluateRequest | None = None,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> AnomalyEvaluateResponse:
    """Evaluate the monitor's active anomaly rules (or one explicit rule)
    against the observed value and raise events for threshold breaches."""
    monitor = await _get_org_monitor(db, org, monitor_id)
    body = body or AnomalyEvaluateRequest()

    if body.rule_id is not None:
        rule = await db.get(AnomalyRule, body.rule_id)
        if (
            rule is None
            or rule.org_id != org.id
            or rule.monitor_id != monitor.id
        ):
            raise HTTPException(status_code=404, detail="Anomaly rule not found")
        rules = [rule]
    else:
        rules = list(
            await db.scalars(
                select(AnomalyRule)
                .where(
                    AnomalyRule.org_id == org.id,
                    AnomalyRule.monitor_id == monitor.id,
                    AnomalyRule.is_active.is_(True),
                )
                .order_by(AnomalyRule.id)
            )
        )

    # A monitor without matching rules is a no-op, not an error; the
    # observed value is only needed when there is something to compare it
    # against.
    observed: float | None = None
    results: list[AnomalyEvaluationResult] = []
    events: list[AnomalyEvent] = []
    if rules:
        observed = await _resolve_observed_value(db, monitor, body)
        for rule in rules:
            result, event = await _evaluate_rule(db, org, rule, observed)
            results.append(result)
            if event is not None:
                events.append(event)

    await record_audit(
        db,
        org.id,
        "anomaly.evaluate",
        resource_type="anomaly_rule",
        resource_id=monitor_id,
        actor_user_id=actor_id,
        metadata={
            "monitor_id": monitor.id,
            "observed_value": observed,
            "rules_evaluated": len(results),
            "events_created": len(events),
        },
        ip_address=ip_addr,
    )
    await db.commit()
    return AnomalyEvaluateResponse(
        monitor_id=monitor.id,
        results=results,
        events=[AnomalyEventRead.model_validate(e) for e in events],
    )


# --- Events -------------------------------------------------------------------------
@router.get("/events", response_model=AnomalyEventListResponse)
async def list_anomaly_events(
    event_status: AnomalyEventStatus | None = Query(default=None, alias="status"),
    monitor_id: int | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> AnomalyEventListResponse:
    """Recent anomaly events for the org, newest first, with the true total.

    Issue #235: ``limit`` / ``offset`` bound the page. ``AnomalyEvent`` rows
    are append-only (every rule trip inserts a row) and nothing in
    ``backend/app`` prunes them, so an unbounded list made one GET cost the
    org's entire anomaly history on each anomalies dashboard page load. The
    bounds mirror ``GET /audit-logs`` and #217/#208's paged lists: same
    parameter names, same default 50 and maximum 200, and the same
    ``detected_at`` desc + ``id`` desc ordering that ``offset`` pages through.

    The default is 50 (not the tighter 20 used by ``list_workflow_runs``) to
    match the established paged-list convention. Issue #363 reverses #235's
    bare-list response shape — the same reversal #364 made for config
    snapshots in #350 — because the anomalies dashboard derives its
    open-events badge from the loaded page: any unacknowledged event older
    than the newest 50 rows vanished from the badge count and the badge
    showed a false all-clear. The envelope (``items`` / ``total`` / ``limit``
    / ``offset``, mirroring ``AuditLogListResponse``) lets the client report
    the org's true open count and page past the first page; the bounding
    itself is unchanged.
    """
    conditions = [AnomalyEvent.org_id == org.id]
    if event_status is not None:
        conditions.append(AnomalyEvent.status == event_status)
    if monitor_id is not None:
        conditions.append(AnomalyEvent.monitor_id == monitor_id)
    total = await db.scalar(
        select(func.count()).select_from(AnomalyEvent).where(*conditions)
    )
    rows = (
        await db.scalars(
            select(AnomalyEvent)
            .where(*conditions)
            .order_by(AnomalyEvent.detected_at.desc(), AnomalyEvent.id.desc())
            .offset(offset)
            .limit(limit)
        )
    ).all()
    return AnomalyEventListResponse(
        items=[AnomalyEventRead.model_validate(row) for row in rows],
        total=total or 0,
        limit=limit,
        offset=offset,
    )


@router.post("/events/{event_id}/ack", response_model=AnomalyEventRead)
async def acknowledge_anomaly_event(
    event_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> AnomalyEvent:
    event = await db.get(AnomalyEvent, event_id)
    if event is None or event.org_id != org.id:
        raise HTTPException(status_code=404, detail="Anomaly event not found")
    if event.status != "acknowledged":
        event.status = "acknowledged"
        await record_audit(
            db,
            org.id,
            "anomaly_event.ack",
            resource_type="anomaly_event",
            resource_id=event.id,
            actor_user_id=actor_id,
            metadata={
                "rule_id": event.rule_id,
                "monitor_id": event.monitor_id,
                "z_score": event.z_score,
            },
            ip_address=ip_addr,
        )
        await db.commit()
        await db.refresh(event)
    return event
