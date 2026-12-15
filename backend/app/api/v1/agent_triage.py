"""Agentic incident triage — read-back of agent runs and the human decision loop.

Two routers live here:

* ``/api/v1/incidents/{incident_id}/investigations`` — trigger a triage run
  for one incident (writer) and list that incident's runs (any member).
* ``/api/v1/agent-investigations`` and
  ``/api/v1/agent-proposed-actions`` — org-wide history, one run's full
  trace, and the approve/reject endpoints for a proposed action.

The engine (``app.core.agent_triage``) does all the work: it collects the
telemetry, synthesizes a summary, and *proposes* follow-up actions. Nothing
here mutates tenant data on the agent's behalf — an ``owner``/``admin``
approves a proposal, and only then does the engine execute it. Reads are
open to any org member because the trace contains no secrets (evidence is
redacted before it is persisted); every write requires ``WriterRole``.

Tenant isolation: every query filters on ``org_id``, and a row belonging to
another org is indistinguishable from a missing one — 404, never 403, so
these endpoints do not confirm that another tenant's investigation exists.

There is no auto-trigger: the plan lists worker-driven dispatch as a
non-goal, so a run only ever starts from an explicit ``POST`` here.
"""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.agent_triage import (
    AgentActionConflict,
    AgentActionInvalid,
    AgentActionTargetMissing,
    AgentActionUnsupported,
    approve_proposed_action,
    reject_proposed_action,
    run_incident_investigation,
)
from app.core.database import get_db
from app.models import (
    AgentInvestigation,
    AgentInvestigationStep,
    AgentProposedAction,
    Incident,
    Organization,
)
from app.schemas import (
    AgentInvestigationDetailRead,
    AgentInvestigationListResponse,
    AgentInvestigationRead,
    AgentProposedActionRead,
    AgentProposedActionRejectRequest,
)

router = APIRouter(tags=["agent-triage"])
incident_router = APIRouter(
    prefix="/incidents/{incident_id}/investigations", tags=["agent-triage"]
)

# Status filter values accepted on the history endpoint. Mirrors the model's
# documented set; ``Literal`` turns an unknown value into a FastAPI 422
# before any query runs.
InvestigationStatusFilter = Literal["running", "completed", "failed"]


async def _get_org_incident(db: AsyncSession, org: Organization, incident_id: int) -> Incident:
    incident = await db.get(Incident, incident_id)
    if incident is None or incident.org_id != org.id:
        raise HTTPException(status_code=404, detail="Incident not found")
    return incident


async def _get_org_investigation(
    db: AsyncSession, org: Organization, investigation_id: int
) -> AgentInvestigation:
    investigation = (
        await db.execute(
            select(AgentInvestigation).where(
                AgentInvestigation.id == investigation_id,
                AgentInvestigation.org_id == org.id,
            )
        )
    ).scalar_one_or_none()
    if investigation is None:
        raise HTTPException(status_code=404, detail="Investigation not found")
    return investigation


async def _incident_titles(
    db: AsyncSession, org_id: int, incident_ids: set[int]
) -> dict[int, str]:
    """Batch-resolve incident titles so a list never issues N queries."""
    if not incident_ids:
        return {}
    rows = (
        await db.execute(
            select(Incident.id, Incident.title).where(
                Incident.org_id == org_id, Incident.id.in_(incident_ids)
            )
        )
    ).all()
    return {row[0]: row[1] for row in rows}


async def _derived_counts(
    db: AsyncSession, org_id: int, investigation_ids: list[int]
) -> dict[int, tuple[int, int]]:
    """``{investigation_id: (step_count, pending_action_count)}`` in two queries.

    Computed with grouped SQL rather than ORM relationship loads: the list
    endpoint must not lazy-load ``steps`` / ``proposed_actions`` per row
    (an N+1 that also cannot work here — async lazy loading raises
    ``MissingGreenlet``).
    """
    if not investigation_ids:
        return {}
    step_rows = (
        await db.execute(
            select(
                AgentInvestigationStep.investigation_id, func.count(AgentInvestigationStep.id)
            )
            .where(
                AgentInvestigationStep.org_id == org_id,
                AgentInvestigationStep.investigation_id.in_(investigation_ids),
            )
            .group_by(AgentInvestigationStep.investigation_id)
        )
    ).all()
    pending_rows = (
        await db.execute(
            select(
                AgentProposedAction.investigation_id,
                func.count(AgentProposedAction.id),
            )
            .where(
                AgentProposedAction.org_id == org_id,
                AgentProposedAction.investigation_id.in_(investigation_ids),
                AgentProposedAction.status == "pending",
            )
            .group_by(AgentProposedAction.investigation_id)
        )
    ).all()
    counts: dict[int, tuple[int, int]] = {
        investigation_id: (0, 0) for investigation_id in investigation_ids
    }
    for investigation_id, steps in step_rows:
        _, pending = counts.get(investigation_id, (0, 0))
        counts[investigation_id] = (steps, pending)
    for investigation_id, pending in pending_rows:
        steps, _ = counts.get(investigation_id, (0, 0))
        counts[investigation_id] = (steps, pending)
    return counts


async def _list_response(
    db: AsyncSession,
    org: Organization,
    *,
    incident_id: int | None = None,
    status_filter: str | None = None,
    limit: int,
    offset: int,
) -> AgentInvestigationListResponse:
    conditions = [AgentInvestigation.org_id == org.id]
    if incident_id is not None:
        conditions.append(AgentInvestigation.incident_id == incident_id)
    if status_filter is not None:
        conditions.append(AgentInvestigation.status == status_filter)
    total = (
        await db.execute(
            select(func.count())
            .select_from(AgentInvestigation)
            .where(*conditions)
        )
    ).scalar_one()
    rows = (
        await db.execute(
            select(AgentInvestigation)
            .where(*conditions)
            .order_by(
                AgentInvestigation.created_at.desc(), AgentInvestigation.id.desc()
            )
            .limit(limit)
            .offset(offset)
        )
    ).scalars().all()
    investigation_ids = [row.id for row in rows]
    counts = await _derived_counts(db, org.id, investigation_ids)
    titles = await _incident_titles(
        db, org.id, {row.incident_id for row in rows}
    )
    items = [
        AgentInvestigationRead.model_validate(row).model_copy(
            update={
                "incident_title": titles.get(row.incident_id),
                "step_count": counts.get(row.id, (0, 0))[0],
                "pending_action_count": counts.get(row.id, (0, 0))[1],
            }
        )
        for row in rows
    ]
    return AgentInvestigationListResponse(
        items=items, total=total, limit=limit, offset=offset
    )


async def _investigation_detail(
    db: AsyncSession, org: Organization, investigation_id: int
) -> AgentInvestigationDetailRead:
    """Re-read one run with its children eagerly loaded.

    The children are fetched with ``selectinload`` instead of being read off
    the ORM object the engine just wrote: a relationship that was never
    touched cannot be lazy-loaded from an async session, and the create path
    must not depend on whether the flush happened to populate it.
    """
    loaded = (
        await db.execute(
            select(AgentInvestigation)
            .where(
                AgentInvestigation.id == investigation_id,
                AgentInvestigation.org_id == org.id,
            )
            .options(
                selectinload(AgentInvestigation.steps),
                selectinload(AgentInvestigation.proposed_actions),
            )
        )
    ).scalar_one_or_none()
    if loaded is None:
        raise HTTPException(status_code=404, detail="Investigation not found")
    title = (
        await db.execute(
            select(Incident.title).where(
                Incident.id == loaded.incident_id, Incident.org_id == org.id
            )
        )
    ).scalar_one_or_none()
    return AgentInvestigationDetailRead.model_validate(loaded).model_copy(
        update={
            "incident_title": title,
            # The children are already loaded, so the counts a list row would
            # need a GROUP BY for are free here — and reporting 0 on the detail
            # form while returning six steps would contradict the list form.
            "step_count": len(loaded.steps),
            "pending_action_count": sum(
                1 for action in loaded.proposed_actions if action.status == "pending"
            ),
        }
    )


@incident_router.post(
    "",
    response_model=AgentInvestigationDetailRead,
    status_code=status.HTTP_201_CREATED,
)
async def trigger_incident_investigation(
    incident_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_user_id: int | None = Depends(get_actor_id),
    ip_address: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> AgentInvestigationDetailRead:
    """Run the triage agent over one incident and return the full trace.

    Writer-only: a run reads telemetry and *proposes* mutations, and the
    proposal queue is something a read-only member should not be able to
    fill. There is no de-duplication window — every call is a deliberate new
    run, and re-running after new telemetry arrives is the intended way to
    refresh a conclusion. The audit row records who triggered it and which
    engine produced the summary; ``AGENT_LLM_API_KEY`` is a server-side
    setting and never appears in a response, a trace, or an audit row.
    """
    incident = await _get_org_incident(db, org, incident_id)
    investigation = await run_incident_investigation(
        db, org=org, incident=incident, actor_user_id=actor_user_id
    )
    investigation_id = investigation.id
    org_id = org.id
    await record_audit(
        db,
        org_id,
        "agent_investigation.triggered",
        resource_type="agent_investigation",
        resource_id=investigation_id,
        actor_user_id=actor_user_id,
        ip_address=ip_address,
        metadata={
            "incident_id": incident.id,
            "status": investigation.status,
            "provider": investigation.provider,
            "model_name": investigation.model_name,
            "fallback_reason": investigation.fallback_reason,
            "confidence_score": investigation.confidence_score,
        },
    )
    await db.commit()
    return await _investigation_detail(db, org, investigation_id)


@incident_router.get("", response_model=AgentInvestigationListResponse)
async def list_incident_investigations(
    incident_id: int,
    org: Organization = Depends(get_current_org),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> AgentInvestigationListResponse:
    """Triage history for one incident, newest first (any org member)."""
    incident = await _get_org_incident(db, org, incident_id)
    return await _list_response(
        db, org, incident_id=incident.id, limit=limit, offset=offset
    )


@router.get("/agent-investigations", response_model=AgentInvestigationListResponse)
async def list_investigations(
    org: Organization = Depends(get_current_org),
    incident_id: int | None = Query(None),
    status_filter: InvestigationStatusFilter | None = Query(None, alias="status"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> AgentInvestigationListResponse:
    """Org-wide triage history, newest first, with optional filters."""
    return await _list_response(
        db,
        org,
        incident_id=incident_id,
        status_filter=status_filter,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/agent-investigations/{investigation_id}",
    response_model=AgentInvestigationDetailRead,
)
async def get_investigation(
    investigation_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> AgentInvestigationDetailRead:
    """One run with its full tool trace and every proposal (any org member)."""
    await _get_org_investigation(db, org, investigation_id)
    return await _investigation_detail(db, org, investigation_id)


@router.post(
    "/agent-proposed-actions/{action_id}/approve",
    response_model=AgentProposedActionRead,
)
async def approve_agent_action(
    action_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_user_id: int | None = Depends(get_actor_id),
    ip_address: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> AgentProposedActionRead:
    """Approve one proposal and execute it.

    Writer-only, and the only path in this module that mutates tenant data —
    the agent proposes, a human disposes. The engine claims the proposal
    atomically (``pending -> approved``) before running the executor, so two
    writers approving at the same moment execute it once; the loser gets a
    409. The audit row and the executed resource land in the same commit.

    ``reason``-style free text is not part of this request: an approval is
    recorded by who did it and what ran.
    """
    try:
        outcome = await approve_proposed_action(
            db, org=org, action_id=action_id, actor_user_id=actor_user_id
        )
    except AgentActionConflict as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    except AgentActionTargetMissing as exc:
        # The engine may have claimed the proposal and then parked it
        # ``failed`` because its target is gone for good (a deleted runbook,
        # a deleted parent investigation). Commit that park rather than
        # rolling it back: a rolled-back row stays ``pending`` forever and
        # can never be executed, so it would sit in the queue as a permanent
        # dead end. When the proposal itself was missing nothing was written
        # and this commit is a no-op.
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except (AgentActionInvalid, AgentActionUnsupported) as exc:
        # The engine parked the proposal as ``failed`` and flushed it. Commit
        # that so the row does not stay ``approved`` with nothing executed —
        # a decline and a failure must stay distinguishable in the UI.
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    action = outcome.action
    org_id = org.id
    incident_id = await db.scalar(
        select(AgentInvestigation.incident_id).where(
            AgentInvestigation.id == action.investigation_id,
            AgentInvestigation.org_id == org_id,
        )
    )
    await record_audit(
        db,
        org_id,
        "agent_action.approved",
        resource_type="agent_proposed_action",
        resource_id=action.id,
        actor_user_id=actor_user_id,
        ip_address=ip_address,
        metadata={
            "action_type": action.action_type,
            "investigation_id": action.investigation_id,
            "incident_id": incident_id,
            "execution_result": action.execution_result,
            "executed_resource_id": action.executed_resource_id,
        },
    )
    await db.commit()
    return AgentProposedActionRead.model_validate(action)


@router.post(
    "/agent-proposed-actions/{action_id}/reject",
    response_model=AgentProposedActionRead,
)
async def reject_agent_action(
    action_id: int,
    body: AgentProposedActionRejectRequest | None = None,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_user_id: int | None = Depends(get_actor_id),
    ip_address: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> AgentProposedActionRead:
    """Decline one proposal without executing anything.

    ``body.reason`` is stored on the proposal row (``execution_result``),
    not in the audit metadata: it is free text the decider typed and may
    quote anything, while the audit row's job here is to record *who* declined
    *what*. The rejection is claimed with the same atomic ``pending`` guard as
    an approval, so a decision can never be recorded twice.

    The body is optional: a reason is worth recording but must not be a
    precondition for declining, so a bare ``POST`` (no body, or ``{}``) is a
    valid decision rather than a 422.
    """
    try:
        action = await reject_proposed_action(
            db,
            org=org,
            action_id=action_id,
            actor_user_id=actor_user_id,
            reason=body.reason if body is not None else None,
        )
    except AgentActionConflict as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    except AgentActionTargetMissing as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc

    await record_audit(
        db,
        org.id,
        "agent_action.rejected",
        resource_type="agent_proposed_action",
        resource_id=action.id,
        actor_user_id=actor_user_id,
        ip_address=ip_address,
        metadata={
            "action_type": action.action_type,
            "investigation_id": action.investigation_id,
        },
    )
    await db.commit()
    return AgentProposedActionRead.model_validate(action)
