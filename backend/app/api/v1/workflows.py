"""V5.1: synthetic multi-step API workflows.

CRUD for the org's workflows (``/api/v1/workflows``), on-demand execution
(``POST /api/v1/workflows/{id}/run-now``) and run history
(``GET /api/v1/workflows/{id}/runs``). Scheduled execution lives in the
worker (:func:`app.worker.run_due_workflows`), which runs every active
workflow whose interval has elapsed and persists one ``SyntheticRun`` per
execution with per-step results.
"""
import json

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.models import Organization, SyntheticRun, SyntheticWorkflow
from app.schemas import (
    SyntheticRunRead,
    SyntheticWorkflowCreateRequest,
    SyntheticWorkflowRead,
    SyntheticWorkflowUpdateRequest,
)
from app.worker import run_synthetic_workflow

router = APIRouter(prefix="/workflows", tags=["workflows"])


async def _get_org_workflow(
    db: AsyncSession, org: Organization, workflow_id: int
) -> SyntheticWorkflow:
    workflow = await db.get(SyntheticWorkflow, workflow_id)
    if workflow is None or workflow.org_id != org.id:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return workflow


# --- Authenticated CRUD ----------------------------------------------------------


@router.get("", response_model=list[SyntheticWorkflowRead])
async def list_workflows(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[SyntheticWorkflow]:
    result = await db.scalars(
        select(SyntheticWorkflow)
        .where(SyntheticWorkflow.org_id == org.id)
        .order_by(SyntheticWorkflow.id)
    )
    return list(result.all())


@router.post(
    "", response_model=SyntheticWorkflowRead, status_code=status.HTTP_201_CREATED
)
async def create_workflow(
    body: SyntheticWorkflowCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> SyntheticWorkflow:
    workflow = SyntheticWorkflow(
        org_id=org.id,
        name=body.name,
        interval_seconds=body.interval_seconds,
        # The schema validated every step (incl. the extract_var/extract_path
        # pair); serialize them straight into the JSON text column.
        steps_json=json.dumps([step.model_dump() for step in body.steps]),
        is_active=body.is_active,
    )
    db.add(workflow)
    await db.flush()  # assign PK so the audit row can reference it
    await record_audit(
        db,
        org.id,
        "workflow.create",
        resource_type="workflow",
        resource_id=workflow.id,
        actor_user_id=actor_id,
        metadata={"name": workflow.name, "step_count": len(body.steps)},
        ip_address=ip_addr,
    )
    await db.commit()
    return workflow


@router.patch("/{workflow_id}", response_model=SyntheticWorkflowRead)
async def update_workflow(
    workflow_id: int,
    body: SyntheticWorkflowUpdateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> SyntheticWorkflow:
    workflow = await _get_org_workflow(db, org, workflow_id)
    updates = body.model_dump(exclude_unset=True)
    if "steps" in updates:
        # Steps are replaced wholesale — already revalidated by the schema.
        workflow.steps_json = json.dumps(updates.pop("steps"))
    for field, value in updates.items():
        setattr(workflow, field, value)
    await db.commit()
    return workflow


@router.delete("/{workflow_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_workflow(
    workflow_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    workflow = await _get_org_workflow(db, org, workflow_id)
    await record_audit(
        db,
        org.id,
        "workflow.delete",
        resource_type="workflow",
        resource_id=workflow.id,
        actor_user_id=actor_id,
        metadata={"name": workflow.name},
        ip_address=ip_addr,
    )
    await db.delete(workflow)
    await db.commit()


# --- Execution & run history --------------------------------------------------------


@router.post("/{workflow_id}/run-now", response_model=SyntheticRunRead)
async def run_workflow_now(
    workflow_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> SyntheticRun:
    """Execute the workflow immediately and persist the run.

    Same runner and persistence rules as the worker's scheduled sweep; the
    response carries the per-step results for instant feedback.
    """
    workflow = await _get_org_workflow(db, org, workflow_id)
    async with httpx.AsyncClient() as client:
        run = await run_synthetic_workflow(client, workflow)
    db.add(run)
    workflow.last_status = run.status
    workflow.last_duration_ms = run.total_duration_ms
    workflow.last_run_at = run.ran_at
    await db.commit()
    return run


@router.get("/{workflow_id}/runs", response_model=list[SyntheticRunRead])
async def list_workflow_runs(
    workflow_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[SyntheticRun]:
    """Recent runs for *workflow_id*, newest first (drives the history drawer)."""
    workflow = await _get_org_workflow(db, org, workflow_id)
    result = await db.scalars(
        select(SyntheticRun)
        .where(SyntheticRun.workflow_id == workflow.id)
        .order_by(SyntheticRun.ran_at.desc(), SyntheticRun.id.desc())
        .limit(limit)
    )
    return list(result.all())
