"""Incident management: list, create, update status, timeline updates."""
import logging
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Response,
    status,
)
from sqlalchemy import case, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org, get_current_user
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.api.v1.runbooks import auto_attach_runbooks
from app.core.database import get_db
from app.core.events import publish_org_event
from app.core.recurrence import record_incident_recurrence
from app.core.remediation import run_remediation_from_events
from app.core.sql_time import delta_seconds
from app.models import (
    Heartbeat,
    Incident,
    IncidentUpdate,
    Monitor,
    Organization,
    Postmortem,
    SlaPolicy,
    User,
)
from app.schemas import (
    DEFAULT_ACK_TARGET_MINUTES,
    DEFAULT_RESOLVE_TARGET_MINUTES,
    SLA_SEVERITIES,
    IncidentCreateRequest,
    IncidentMetricsResponse,
    IncidentPatchRequest,
    IncidentRead,
    IncidentUpdateRead,
    IncidentUpdateRequest,
    PostmortemRead,
    PostmortemUpsertRequest,
    SeveritySlaMetrics,
)
from app.worker import (
    CheckEvents,
    dispatch_alerts,
    fan_out_incident_notifications,
    fire_webhook,
)

router = APIRouter(prefix="/incidents", tags=["incidents"])

logger = logging.getLogger("pulsegrid.api.incidents")

RESOLVED = "resolved"


async def _incident_target_payloads(
    db: AsyncSession, incident: Incident
) -> dict[str, Any]:
    """Build the ``monitor`` / ``heartbeat`` fields for an incident event.

    Monitor incidents carry a ``monitor`` payload and ``heartbeat: None``;
    V4.1 heartbeat incidents (``monitor_id`` NULL) carry a ``heartbeat``
    payload and ``monitor: None``. Mirrors the worker's event shape so
    Slack/email alerts and dashboards read identically.
    """
    if incident.heartbeat_id is not None:
        heartbeat = await db.get(Heartbeat, incident.heartbeat_id)
        return {
            "monitor": None,
            "heartbeat": (
                {"id": heartbeat.id, "name": heartbeat.name}
                if heartbeat
                else {"id": incident.heartbeat_id, "name": "?"}
            ),
        }
    monitor = (
        await db.get(Monitor, incident.monitor_id)
        if incident.monitor_id is not None
        else None
    )
    return {
        "monitor": (
            {
                "id": monitor.id,
                "name": monitor.name,
                "url": monitor.url,
                "method": monitor.method,
            }
            if monitor
            else {"id": incident.monitor_id, "name": "?", "url": "?", "method": "?"}
        ),
        "heartbeat": None,
    }


def _incident_event_payload(
    incident: Incident, event_name: str, targets: dict[str, Any]
) -> dict[str, Any]:
    """Assemble one incident lifecycle event payload.

    ``targets`` is the ``monitor``/``heartbeat`` pair spread inside the
    ``incident`` object: :func:`_incident_target_payloads` for the check,
    manual and template paths, or an explicit null pair for callers that
    know the incident has neither (inbound ingest, issue #125). Shared so
    every ``incident.opened`` raised by an *API path* carries an identical
    shape, and Slack/email alerts and dashboards read the same wherever the
    incident came from.

    The worker is deliberately not a caller: it builds its payloads inline
    and ``app.worker`` may not import ``app.api.*`` (see
    ``app/core/recurrence.py``), so its ``incident.opened`` omits the
    ``heartbeat`` key. Consumers already tolerate that (the dashboard reads
    ``monitor?.id ?? null``).
    """
    return {
        "event": event_name,
        "incident": {
            "id": incident.id,
            "title": incident.title,
            "severity": incident.severity,
            "status": incident.status,
            **targets,
        },
        "timestamp": datetime.now(UTC).isoformat(),
    }


async def _dispatch_incident_event(
    db: AsyncSession,
    org: Organization,
    incident: Incident,
    event_name: str,
    *,
    publish_live: bool = False,
) -> None:
    """Send an incident open/resolve event to the org's alert channels.

    Builds the same event shape the worker emits so Slack/email alerts read
    identically whether the incident came from a check or a manual action.

    Issue #115: also runs the org's remediation actions, the parity the
    worker's ``_process_monitor`` and probe-agent ingestion already have.
    Used by manual create, template declare and the manual reopen in
    ``patch_incident`` (issue #141), all of which open an
    ``incident.opened`` that no worker cycle would ever re-emit (an incident
    only opens here, and ``apply_check_results`` skips monitors with one
    already open), so skipping remediation here lost it permanently.
    ``run_remediation_from_events`` only acts on ``incident.opened``, so the
    ``incident.resolved`` dispatch in ``patch_incident`` stays a no-op for
    actions.

    ``publish_live`` mirrors the worker's open path, whose ``incident.opened``
    rides ``CheckEvents.live_events`` to connected dashboards (and the
    inbound-ingest path added by #125, which publishes it directly). It
    defaults to False so the callers that predate it keep their exact
    behaviour; only the #141 reopen opts in. The publish happens *first*
    because it never raises (``publish_org_event`` swallows every failure)
    while ``fire_webhook`` below can, and a dashboard that learns about the
    reopen before a webhook fault can drop the rest is better than one that
    never learns at all.
    """
    payload = _incident_event_payload(
        incident, event_name, await _incident_target_payloads(db, incident)
    )
    if publish_live:
        await publish_org_event(org.id, event_name, payload)
    events = CheckEvents(webhook_events=[(event_name, payload)])
    await dispatch_alerts(db, org.id, events)
    # V5.3: manually opened/resolved incidents reach org webhooks too.
    await fire_webhook(db, org.id, event_name, payload)
    # Issue #115: fire enabled remediation actions for an opened incident,
    # matching the worker's _process_monitor (webhooks -> alerts ->
    # remediation). No-op for incident.resolved — only incident_opened is a
    # supported trigger.
    await run_remediation_from_events(db, org.id, events.webhook_events)


async def _get_org_incident(
    db: AsyncSession, org: Organization, incident_id: int
) -> Incident:
    incident = await db.get(Incident, incident_id)
    if incident is None or incident.org_id != org.id:
        raise HTTPException(status_code=404, detail="Incident not found")
    return incident


@router.get("", response_model=list[IncidentRead])
async def list_incidents(
    incident_status: str | None = Query(default=None, alias="status"),
    monitor_id: int | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[Incident]:
    query = select(Incident).where(Incident.org_id == org.id)
    if incident_status:
        query = query.where(Incident.status == incident_status)
    if monitor_id is not None:
        query = query.where(Incident.monitor_id == monitor_id)
    query = query.order_by(Incident.started_at.desc()).limit(limit)
    return list((await db.scalars(query)).all())


@router.post(
    "", response_model=IncidentRead, status_code=status.HTTP_201_CREATED
)
async def create_incident(
    body: IncidentCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> Incident:
    monitor = await db.get(Monitor, body.monitor_id)
    if monitor is None or monitor.org_id != org.id:
        raise HTTPException(status_code=404, detail="Monitor not found")
    incident = Incident(
        org_id=org.id,
        monitor_id=body.monitor_id,
        title=body.title,
        severity=body.severity,
        status="investigating",
    )
    db.add(incident)
    await db.flush()
    # V11.2: fingerprint + cluster upsert — commits with the incident.
    await record_incident_recurrence(db, org.id, incident)
    db.add(
        IncidentUpdate(
            incident_id=incident.id,
            message="Incident opened manually.",
            status="investigating",
        )
    )
    await db.commit()
    # V7.1: runbooks triggered by this monitor (auto_attach) start a run.
    await auto_attach_runbooks(db, org, incident)
    await _dispatch_incident_event(db, org, incident, "incident.opened")
    return incident


# --- V7.3 metrics (registered before /{incident_id} so "metrics" is never
# --- matched as an incident_id) --------------------------------------------------------
def _compliance_rate(compliant: int, violations: int) -> float | None:
    """Percentage over the incidents that have the relevant timestamp."""
    total = compliant + violations
    if total == 0:
        return None
    return round(compliant / total * 100, 1)


def _to_minutes(seconds: float | Decimal | None) -> float | None:
    """Seconds -> rounded minutes for the response.

    ``AVG`` comes back as float on SQLite but as ``numeric``/Decimal on
    Postgres (``EXTRACT(EPOCH FROM ...)`` is numeric there), and Decimal
    does not divide by float — normalize at the boundary. (The dashboard
    endpoint's bare ``round(value, 1)`` tolerates Decimal natively; this
    division does not.)
    """
    if seconds is None:
        return None
    return round(float(seconds) / 60.0, 1)


@router.get("/metrics", response_model=IncidentMetricsResponse)
async def get_incident_metrics(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> IncidentMetricsResponse:
    """Org-wide incident metrics: MTTA / MTTR in minutes plus the SLA
    compliance breakdown by severity (V7.3).

    MTTA averages ``acknowledged_at - started_at`` over acknowledged
    incidents; MTTR averages ``resolved_at - started_at`` over resolved
    ones. Per severity, an incident is ack-compliant when acknowledged
    within the org's target (policy row, else the 15-minute default) and
    resolve-compliant when resolved within the resolve target (else the
    120-minute default); unacked / unresolved incidents count toward
    neither side and a rate stays None without samples.

    Issue #195: every aggregate is computed in SQL — one org-wide row
    (counts + ``AVG`` over per-dialect timestamp deltas) and one grouped
    row per severity with the policy targets folded into the ``CASE``
    predicates via ``COALESCE`` — so no query materialises the incident
    history. A NULL delta (missing timestamp) is skipped by ``AVG`` and
    matches no ``CASE`` branch, mirroring the pre-fix ``is not None``
    guards.
    """
    dialect = db.get_bind().dialect.name

    total_incidents, acknowledged_incidents, resolved_incidents, mtta, mttr = (
        await db.execute(
            select(
                func.count(),
                func.count(Incident.acknowledged_at),
                func.count(Incident.resolved_at),
                func.avg(
                    delta_seconds(
                        Incident.started_at, Incident.acknowledged_at, dialect
                    )
                ),
                func.avg(
                    delta_seconds(Incident.started_at, Incident.resolved_at, dialect)
                ),
            ).where(Incident.org_id == org.id)
        )
    ).one()

    # SLA policy targets per severity for the response — bounded by the
    # severity vocabulary, and needed even for severities with no
    # incidents (a policy without incidents still reports its targets).
    policies = {
        policy.severity: policy
        for policy in (
            await db.scalars(select(SlaPolicy).where(SlaPolicy.org_id == org.id))
        ).all()
    }

    # Per-severity compliance in one grouped row per severity: the LEFT
    # JOIN against the org's policy rows (unique per org+severity, so the
    # join stays one-to-one) feeds COALESCE(policy, default) into the
    # CASE predicates. Incidents missing a timestamp match no branch and
    # count toward neither side.
    ack_target = func.coalesce(SlaPolicy.ack_target_minutes, DEFAULT_ACK_TARGET_MINUTES)
    resolve_target = func.coalesce(
        SlaPolicy.resolve_target_minutes, DEFAULT_RESOLVE_TARGET_MINUTES
    )
    ack_minutes = (
        delta_seconds(Incident.started_at, Incident.acknowledged_at, dialect) / 60.0
    )
    resolve_minutes = (
        delta_seconds(Incident.started_at, Incident.resolved_at, dialect) / 60.0
    )
    acked = Incident.acknowledged_at.isnot(None)
    resolved = Incident.resolved_at.isnot(None)
    sla_rows = (
        await db.execute(
            select(
                Incident.severity,
                func.count(),
                func.sum(case((acked & (ack_minutes <= ack_target), 1), else_=0)),
                func.sum(case((acked & (ack_minutes > ack_target), 1), else_=0)),
                func.sum(case((resolved & (resolve_minutes <= resolve_target), 1), else_=0)),
                func.sum(case((resolved & (resolve_minutes > resolve_target), 1), else_=0)),
            )
            .join(
                SlaPolicy,
                (SlaPolicy.org_id == Incident.org_id)
                & (SlaPolicy.severity == Incident.severity),
                isouter=True,
            )
            .where(Incident.org_id == org.id)
            .group_by(Incident.severity)
        )
    ).all()
    sla_by_severity = {row[0]: row for row in sla_rows}

    by_severity: list[SeveritySlaMetrics] = []
    for severity in SLA_SEVERITIES:
        policy = policies.get(severity)
        ack_target_minutes = (
            policy.ack_target_minutes if policy else DEFAULT_ACK_TARGET_MINUTES
        )
        resolve_target_minutes = (
            policy.resolve_target_minutes
            if policy
            else DEFAULT_RESOLVE_TARGET_MINUTES
        )
        row = sla_by_severity.get(severity)
        total = row[1] if row else 0
        ack_compliant = row[2] if row else 0
        ack_violations = row[3] if row else 0
        resolve_compliant = row[4] if row else 0
        resolve_violations = row[5] if row else 0
        by_severity.append(
            SeveritySlaMetrics(
                severity=severity,
                total_incidents=total,
                ack_target_minutes=ack_target_minutes,
                resolve_target_minutes=resolve_target_minutes,
                ack_compliant=ack_compliant,
                ack_violations=ack_violations,
                ack_compliance_rate=_compliance_rate(ack_compliant, ack_violations),
                resolve_compliant=resolve_compliant,
                resolve_violations=resolve_violations,
                resolve_compliance_rate=_compliance_rate(
                    resolve_compliant, resolve_violations
                ),
            )
        )

    return IncidentMetricsResponse(
        total_incidents=total_incidents,
        acknowledged_incidents=acknowledged_incidents,
        resolved_incidents=resolved_incidents,
        mtta_minutes=_to_minutes(mtta),
        mttr_minutes=_to_minutes(mttr),
        by_severity=by_severity,
    )


@router.get("/{incident_id}", response_model=IncidentRead)
async def get_incident(
    incident_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> Incident:
    return await _get_org_incident(db, org, incident_id)


@router.patch("/{incident_id}", response_model=IncidentRead)
async def patch_incident(
    incident_id: int,
    body: IncidentPatchRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> Incident:
    """Patch an incident's title, severity and/or status.

    Issue #141: a ``resolved`` -> non-``resolved`` transition is a *reopen* —
    a fresh open lifecycle for the same incident — and it used to be silent in
    every way that matters. It dispatched nothing (no alert channels, no
    routing rules, no status subscribers, no outbound webhook, no remediation,
    no live event), and it kept the first lifecycle's ``acknowledged_at`` /
    ``acknowledged_by``, which left the incident escalation-dead (the worker's
    ``escalate_incidents`` sweep filters on ``acknowledged_at IS NULL``) and
    made ``POST /{id}/acknowledge`` answer 409 forever. No worker cycle
    compensates: ``apply_check_results`` only opens an incident when none is
    open, and the reopened row is no longer ``resolved``, so it is skipped —
    the manual reopen was the one open transition that notified nobody.

    The reopen now clears the acknowledgement and dispatches
    ``incident.opened`` through the same helper manual creation uses, exactly
    once per resolved -> open transition. It never fires for a title/severity
    edit, for a PATCH that leaves an already-open incident open, or for a
    re-resolve of an already-resolved incident, so no steady state can turn it
    into per-cycle or per-PATCH spam.

    Issue #181: the ``"Incident status changed to ..."`` timeline note now
    fires only when the status value actually changed. It used to be appended
    on every PATCH — including empty, title-only and severity-only payloads,
    and a status PATCH resending the current value — permanently dirtying the
    public timeline (``is_public`` defaults True) with notes claiming
    transitions that never happened. Real transitions keep exactly their note;
    the reopen path above is unaffected (a reopen is always a real
    transition).

    Known interaction with #140/#280 (deliberately NOT changed here): when the
    reopened incident is the worker's own down incident and the monitor is
    healthy, the next up cycle's auto-resolve branch is marker-eligible and
    closes it again — the notification above still went out once, but the reopen
    does not hold. #280 replaced the title comparison that used to decide this
    with the ``Incident.kind == "monitor_down"`` marker, which a manual reopen
    neither clears nor re-stamps, so "worker-opened" and "operator-reopened" are
    still indistinguishable on a reopened row. An operator-declared incident
    (manual create, template declare, inbound ingest) carries no marker, so
    #140's guard leaves it open — including one titled exactly
    ``"<monitor> is down"``, which the old title comparison DID close. Closing
    the reopen gap needs a transition hook or a new column; #140 logged the same
    missing discriminator and left it alone for that reason.

    Issue #199: the resolve transition is now claimed atomically — a single
    conditional UPDATE that only matches while the row is not resolved — so
    two concurrent resolve PATCHes produce exactly one ``incident.resolved``
    dispatch (one set of deliveries), one status-changed note and one stable
    ``resolved_at``. The rowcount-0 loser keeps this endpoint's existing
    sequential contract instead of #172's 409: re-PATCHing an already-resolved
    incident stays an idempotent 200 with no dispatch. See the claim block
    below for the mechanics.
    """
    incident = await _get_org_incident(db, org, incident_id)
    was_resolved = incident.status == RESOLVED
    # Issue #181: capture the pre-patch status *value* — the note below must
    # key on an actual change, not on the PATCH happening at all.
    previous_status = incident.status
    data = body.model_dump(exclude_unset=True)
    # Issue #199: the resolve transition is an atomic claim, not a
    # read-check-write. Two responders closing out the same open incident at
    # the same moment used to both snapshot ``was_resolved=False`` from their
    # own read and both run to commit: two ``incident.resolved`` dispatches
    # (duplicate Slack/email + webhook deliveries for one transition), two
    # status-changed notes, and a second ``resolved_at`` overwriting the
    # first. The transition is now claimed with a single conditional UPDATE
    # that only matches while the row is not resolved — evaluated against the
    # latest committed row at statement time, so the loser's claim matches 0
    # rows (the mechanics of #172's acknowledge claim, on the resolve path).
    # Unlike that endpoint, a resolve loser is NOT a 409: re-PATCHing an
    # already-resolved incident has always been an idempotent 200, and a
    # blanket 409 would regress idempotent close-out for clients. The loser
    # therefore rolls back its (still empty) claim transaction, re-reads the
    # fresh row and falls through to the idempotent path below — no dispatch,
    # no note, no ``resolved_at`` overwrite, any title/severity edits still
    # applied exactly as a sequential re-PATCH applies them. The claim runs
    # before the setattr loop so no ORM mutation is pending when it executes
    # (an autoflushed status write would defeat the guard).
    if not was_resolved and data.get("status") == RESOLVED:
        # Scalar capture: a loser's rollback() below expires every ORM object
        # in the session, and attribute access on an expired instance would
        # attempt IO outside the greenlet context (#172's comment, same rule).
        org_id = org.id
        claim_at = datetime.now(UTC)
        result = await db.execute(
            update(Incident)
            .where(
                Incident.id == incident_id,
                Incident.org_id == org_id,
                Incident.status != RESOLVED,
            )
            .values(status=RESOLVED, resolved_at=claim_at)
            .execution_options(synchronize_session=False)
        )
        if result.rowcount == 0:
            # Lost the claim: the incident was resolved (or deleted) between
            # our read and this UPDATE. Re-read with an explicit select so the
            # answer stays precise — 404 only for a truly gone row — then fall
            # through with the fresh row: it is already resolved, so the
            # existing guards below make this an idempotent no-op.
            await db.rollback()
            fresh = (
                await db.execute(
                    select(Incident).where(
                        Incident.id == incident_id,
                        Incident.org_id == org_id,
                    )
                )
            ).scalar_one_or_none()
            if fresh is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Incident not found",
                )
            incident = fresh
            was_resolved = incident.status == RESOLVED
            previous_status = incident.status
        else:
            # Winner: keep the in-memory row in step with the claim so the
            # flush at commit writes the claimed values rather than stamping
            # a second ``resolved_at``.
            incident.status = RESOLVED
            incident.resolved_at = claim_at
    for field, value in data.items():
        setattr(incident, field, value)
    if incident.status == RESOLVED and incident.resolved_at is None:
        incident.resolved_at = datetime.now(UTC)
    elif incident.status != RESOLVED:
        incident.resolved_at = None
    # Issue #141: resolved -> open is a reopen, i.e. a new open lifecycle.
    is_reopen = was_resolved and incident.status != RESOLVED
    if is_reopen:
        # The acknowledgement belongs to the closed lifecycle. Keeping it made
        # the reopened incident un-escalatable and permanently un-acknowledgeable.
        incident.acknowledged_at = None
        incident.acknowledged_by = None
    # Issue #181: the status-changed note records a *transition*. It used to be
    # appended unconditionally, so every empty-body, title-only or
    # severity-only PATCH — and any status PATCH resending the current value —
    # added a public note (``IncidentUpdate.is_public`` defaults True) claiming
    # a status change that never happened: permanent noise on the public status
    # page, the RSS feed and postmortem exports, indistinguishable from a real
    # transition. Gate it on an actual value change, mirroring the
    # resolved-event dispatch guard below, which has always keyed on the
    # transition. A reopen (#141) is always a real transition, so its status
    # note and acknowledgement-cleared note still fire together.
    if incident.status != previous_status:
        db.add(
            IncidentUpdate(
                incident_id=incident.id,
                message=f"Incident status changed to {incident.status}.",
                status=incident.status,
            )
        )
    if is_reopen:
        db.add(
            IncidentUpdate(
                incident_id=incident.id,
                message="Incident reopened; acknowledgement cleared.",
                status=incident.status,
            )
        )
    await db.commit()
    if incident.status == RESOLVED and not was_resolved:
        await _dispatch_incident_event(db, org, incident, "incident.resolved")
    elif is_reopen:
        await _dispatch_incident_event(
            db, org, incident, "incident.opened", publish_live=True
        )
    return incident


@router.post("/{incident_id}/acknowledge", response_model=IncidentRead)
async def acknowledge_incident(
    incident_id: int,
    org: Organization = Depends(get_current_org),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Incident:
    """Acknowledge an incident (V3.2).

    Stamps acknowledged_at / acknowledged_by (MTTA input for the dashboard
    stats), appends a timeline note, and publishes ``incident.updated`` on
    the org's realtime stream. Any org member may acknowledge.

    Issue #172: the repeat guard is an atomic claim, not a read-check-write.
    Two members acknowledging at the same moment used to both pass the
    ``acknowledged_at is None`` check and both commit — two timeline notes,
    and the second stamp overwriting the first (corrupting the MTTA
    attribution the stamp exists for). The acknowledgement is now claimed
    with a single conditional UPDATE that only matches while
    ``acknowledged_at IS NULL``; the rowcount-0 loser gets the 409 this
    endpoint always promised, and only the winner appends the timeline note
    and publishes the event. The in-memory pre-check below is a fast path
    for the sequential case, not the guard — a stale read passes it and
    still loses the claim.
    """
    incident = await _get_org_incident(db, org, incident_id)
    # Scalar captures: the claim loser's rollback() below expires every ORM
    # object in the session, and attribute access on an expired instance
    # would attempt IO outside the greenlet context.
    org_id = org.id
    if incident.acknowledged_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Incident already acknowledged",
        )
    ack_at = datetime.now(UTC)
    claim = (
        update(Incident)
        .where(
            Incident.id == incident_id,
            Incident.org_id == org_id,
            Incident.acknowledged_at.is_(None),
        )
        .values(acknowledged_at=ack_at, acknowledged_by=user.id)
        .execution_options(synchronize_session=False)
    )
    result = await db.execute(claim)
    if result.rowcount == 0:
        # Lost the claim race: a concurrent acknowledge stamped the row
        # between our read and this UPDATE (or the incident was deleted
        # underneath us). Discard the empty transaction and re-read so the
        # answer stays precise — 404 only for a truly gone row, the
        # promised 409 otherwise. No timeline note and no publish for a
        # loser.
        await db.rollback()
        gone = (
            await db.execute(
                select(Incident.id).where(
                    Incident.id == incident_id, Incident.org_id == org_id
                )
            )
        ).first()
        if gone is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Incident not found",
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Incident already acknowledged",
        )
    db.add(
        IncidentUpdate(
            incident_id=incident.id,
            message=f"Incident acknowledged by {user.full_name or user.email}.",
            status=incident.status,
        )
    )
    await db.commit()
    await db.refresh(incident)

    await publish_org_event(
        org.id,
        "incident.updated",
        {
            "event": "incident.updated",
            "incident": {
                "id": incident.id,
                "title": incident.title,
                "severity": incident.severity,
                "status": incident.status,
                "acknowledged_at": ack_at.isoformat(),
                "acknowledged_by": user.id,
                **await _incident_target_payloads(db, incident),
            },
            "timestamp": datetime.now(UTC).isoformat(),
        },
    )
    return incident


@router.post(
    "/{incident_id}/updates",
    response_model=IncidentUpdateRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_incident_update(
    incident_id: int,
    body: IncidentUpdateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> IncidentUpdate:
    incident = await _get_org_incident(db, org, incident_id)
    update = IncidentUpdate(
        incident_id=incident.id,
        message=body.message,
        status=incident.status,
        is_public=body.is_public,
    )
    db.add(update)
    await db.commit()
    # V6.3: a public update is a broadcast too — queue rows for the org's
    # active subscribers. Best-effort: never fail the update over fan-out.
    if body.is_public:
        try:
            await fan_out_incident_notifications(
                db, org.id, [incident.id], event_type="incident.updated"
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "subscriber fan-out error for update (org %s): %s", org.id, exc
            )
    return update


@router.get("/{incident_id}/updates", response_model=list[IncidentUpdateRead])
async def list_incident_updates(
    incident_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[IncidentUpdate]:
    incident = await _get_org_incident(db, org, incident_id)
    result = await db.scalars(
        select(IncidentUpdate)
        .where(IncidentUpdate.incident_id == incident.id)
        .order_by(IncidentUpdate.created_at)
    )
    return list(result.all())


# --- Postmortems (V4.4) ----------------------------------------------------------------
def _markdown_dt(value: datetime | None) -> str:
    """Compact UTC timestamp for the Markdown export (em dash when unset)."""
    return value.strftime("%Y-%m-%d %H:%M UTC") if value else "—"


async def _get_org_postmortem(
    db: AsyncSession, org: Organization, incident_id: int
) -> tuple[Incident, Postmortem]:
    incident = await _get_org_incident(db, org, incident_id)
    postmortem = await db.scalar(
        select(Postmortem).where(Postmortem.incident_id == incident.id)
    )
    if postmortem is None:
        raise HTTPException(status_code=404, detail="Postmortem not found")
    return incident, postmortem


def _postmortem_markdown(
    incident: Incident,
    target_label: str,
    updates: list[IncidentUpdate],
    postmortem: Postmortem,
) -> str:
    """Render a postmortem as a standalone Markdown document (V4.4)."""
    lines = [
        f"# Postmortem: {incident.title}",
        "",
        f"- **Incident:** #{incident.id}",
        f"- **Source:** {target_label}",
        f"- **Severity:** {incident.severity}",
        f"- **Status:** {incident.status}",
        f"- **Started:** {_markdown_dt(incident.started_at)}",
        f"- **Resolved:** {_markdown_dt(incident.resolved_at)}",
        f"- **Visibility:** {'public' if postmortem.is_public else 'internal'}",
        f"- **Published:** {_markdown_dt(postmortem.published_at)}",
        "",
        "## Summary",
        "",
        postmortem.summary or "_No summary recorded._",
        "",
        "## Root cause",
        "",
        postmortem.root_cause or "_No root cause recorded._",
        "",
        "## Impact",
        "",
        postmortem.impact or "_No impact recorded._",
        "",
        "## Timeline",
        "",
    ]
    if updates:
        for u in updates:
            lines.append(
                f"- **{_markdown_dt(u.created_at)}** ({u.status}) {u.message}"
            )
    else:
        lines.append("_No timeline updates recorded._")

    lines += ["", "## Action items", ""]
    items = postmortem.action_items
    if items:
        for item in items:
            title = str(item.get("title", "")).strip() or "(untitled)"
            owner = str(item.get("owner") or "").strip()
            suffix = f" — {owner}" if owner else ""
            box = "x" if item.get("done") else " "
            lines.append(f"- [{box}] {title}{suffix}")
    else:
        lines.append("_No action items recorded._")

    lines += [
        "",
        "---",
        f"_Generated by PulseGrid on "
        f"{datetime.now(UTC).strftime('%Y-%m-%d')}._",
        "",
    ]
    return "\n".join(lines)


@router.get("/{incident_id}/postmortem", response_model=PostmortemRead)
async def get_postmortem(
    incident_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> Postmortem:
    """Fetch the incident's postmortem (404 when none exists yet)."""
    _, postmortem = await _get_org_postmortem(db, org, incident_id)
    return postmortem


@router.put("/{incident_id}/postmortem", response_model=PostmortemRead)
async def put_postmortem(
    incident_id: int,
    body: PostmortemUpsertRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> Postmortem:
    """Create or replace the incident's postmortem (upsert, V4.4).

    Flipping ``is_public`` to True stamps ``published_at`` the first time;
    later edits keep the original publish timestamp. The audit row is staged
    on the same session so it commits (or rolls back) with the postmortem.

    Concurrent first-time PUTs are race-safe (#155): the INSERT runs inside
    a SAVEPOINT, so the loser of a check-then-insert race collides on the
    unique ``postmortems.incident_id``, rolls back only its own insert,
    re-reads the winner's row and applies this request's fields to it —
    last-writer-wins — instead of surfacing an unhandled IntegrityError 500
    and losing the second writer's payload.
    """
    incident = await _get_org_incident(db, org, incident_id)
    postmortem = await db.scalar(
        select(Postmortem).where(Postmortem.incident_id == incident.id)
    )
    created = postmortem is None
    if created:
        postmortem = Postmortem(org_id=org.id, incident_id=incident.id)
        # Race-safe upsert (#155): the probe above is check-then-act — two
        # concurrent first-time PUTs (two editors saving the blank form, or
        # a client retry racing the original) both see None and both INSERT,
        # and the loser's commit violates the unique constraint on
        # ``postmortems.incident_id``, which used to escape as an unhandled
        # IntegrityError 500 at the commit below — losing the second
        # writer's payload entirely. The INSERT runs inside a SAVEPOINT
        # (mirroring #150's dependency fix and the quota provisioning in
        # usage.py), so a collision rolls back only the losing insert; the
        # loser re-reads the winner's row and falls through to the update
        # path below — last-writer-wins: exactly one postmortem row is
        # stored, carrying this request's fields, and the audit records the
        # effective outcome (``postmortem.update``). A collision the
        # re-read cannot attribute to the race (the row is absent) is
        # re-raised to stay visible, never masked.
        try:
            async with db.begin_nested():
                db.add(postmortem)
                await db.flush()
        except IntegrityError:
            winner = await db.scalar(
                select(Postmortem).where(Postmortem.incident_id == incident.id)
            )
            if winner is None:
                raise
            postmortem = winner
            created = False
    postmortem.summary = body.summary
    postmortem.root_cause = body.root_cause
    postmortem.impact = body.impact
    postmortem.action_items = [item.model_dump() for item in body.action_items]
    if body.is_public and postmortem.published_at is None:
        postmortem.published_at = datetime.now(UTC)
    postmortem.is_public = body.is_public
    await record_audit(
        db,
        org.id,
        "postmortem.create" if created else "postmortem.update",
        resource_type="postmortem",
        resource_id=incident.id,
        actor_user_id=actor_id,
        metadata={"incident_id": incident.id, "is_public": body.is_public},
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(postmortem)
    return postmortem


@router.get("/{incident_id}/postmortem.md", include_in_schema=False)
async def get_postmortem_markdown(
    incident_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Download the incident's postmortem as a Markdown file (V4.4)."""
    incident, postmortem = await _get_org_postmortem(db, org, incident_id)
    updates = list(
        (
            await db.scalars(
                select(IncidentUpdate)
                .where(IncidentUpdate.incident_id == incident.id)
                .order_by(IncidentUpdate.created_at, IncidentUpdate.id)
            )
        ).all()
    )
    if incident.heartbeat_id is not None:
        heartbeat = await db.get(Heartbeat, incident.heartbeat_id)
        target = (
            f"Heartbeat: {heartbeat.name if heartbeat else incident.heartbeat_id}"
        )
    elif incident.monitor_id is not None:
        monitor = await db.get(Monitor, incident.monitor_id)
        target = f"Monitor: {monitor.name if monitor else incident.monitor_id}"
    else:
        target = "Unknown"
    markdown = _postmortem_markdown(incident, target, updates, postmortem)
    return Response(
        content=markdown,
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": (
                f'attachment; filename="postmortem-{incident.id}.md"'
            )
        },
    )
