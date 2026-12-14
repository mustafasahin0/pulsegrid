"""V5.1: synthetic multi-step API workflows.

CRUD for the org's workflows (``/api/v1/workflows``), on-demand execution
(``POST /api/v1/workflows/{id}/run-now``) and run history
(``GET /api/v1/workflows/{id}/runs``). Scheduled execution lives in the
worker (:func:`app.worker.run_due_workflows`), which runs every active
workflow whose interval has elapsed and persists one ``SyntheticRun`` per
execution with per-step results.

Issue #113: a step's ``headers`` / ``body`` carry the credentials for the
API under test, and ``GET /workflows`` is open to every org member while
every mutation — run-now included — is ``WriterRole``-gated. The
member-facing read therefore masks them for everyone but a *human* writer
role (:func:`app.core.redact.can_reveal_credentials`), mirroring #70
(custom monitor headers), #87 (routing targets) and #97 (subscriber
endpoints). See :func:`_workflow_read`.
"""
import json
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    WriterRole,
    get_current_membership,
    get_current_org,
    is_api_key_principal,
)
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.core.redact import (
    REDACTED_VALUE,
    can_reveal_credentials,
    is_redacted,
    redact_headers,
    redacted_value_keys,
)
from app.models import Membership, Organization, SyntheticRun, SyntheticWorkflow
from app.schemas import (
    SyntheticRunRead,
    SyntheticWorkflowCreateRequest,
    SyntheticWorkflowRead,
    SyntheticWorkflowUpdateRequest,
    WorkflowStep,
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


# --- Credential redaction (issue #113) --------------------------------------------


def _masked_step(step: WorkflowStep) -> WorkflowStep:
    """A copy of *step* with its two credential-bearing fields masked.

    ``headers`` loses every *value* and keeps its keys (``redact_headers``),
    and ``body`` is replaced whole. ``None``/``""`` mean the step simply
    has no headers or no body, so those pass through untouched rather than
    growing a mask — ``redact_headers_json``'s "no value yet" convention.

    ``model_copy`` rather than a rebuild: the remaining fields stay
    byte-exact and no validator re-runs, so a legacy or hand-edited row
    (the ORM's ``steps`` property already tolerates corrupt JSON) reads
    back instead of failing validation on a member-facing GET.
    """
    headers = step.headers if not step.headers else redact_headers(step.headers)
    body = step.body if not step.body else REDACTED_VALUE
    return step.model_copy(update={"headers": headers, "body": body})


def _workflow_read(
    workflow: SyntheticWorkflow, *, reveal_secrets: bool
) -> SyntheticWorkflowRead:
    """Serialize a workflow row, masking step credentials when not revealed.

    Issue #113: ``WorkflowStep.headers`` / ``WorkflowStep.body`` carry the
    credentials for the API under test — static ``Authorization`` /
    ``X-API-Key`` headers, and login-step bodies holding usernames,
    passwords or tokens — while ``GET /workflows`` depends only on
    ``get_current_org`` and every mutation, run-now included, is
    ``WriterRole``-gated. A read-only member could therefore harvest
    third-party credentials it could never create or rotate.

    Full steps go only to a *human* writer role
    (:func:`~app.core.redact.can_reveal_credentials`) — the tier that
    configures them. Everyone else, API keys of either scope included (a
    ``write``-scoped key's synthetic ``admin`` membership passes
    ``WriterRole`` but is a stored credential itself), receives the shared
    mask.

    Every header *value* is masked and the body is masked whole, because
    both are arbitrary user-chosen free text: #70's reasoning applies with
    full force here, since a deny-list of header or body *field names*
    (``Authorization``, ``password``, ``client_secret`` …) is bypassed by
    the first non-standard name (``X-Auth-Token``, ``{"x": "…"}``, a
    form-encoded or raw payload). Masking values while keeping the keys —
    and keeping the rest of the step — preserves the response shape, so a
    member can still see what each step does without learning any of it.

    The mask is applied to the response object, never to the ORM row:
    writing it back would dirty the live instance and could persist the
    mask over the real credential, silently breaking the worker's
    scheduled runs and run-now, both of which authenticate with these
    headers and bodies.
    """
    read = SyntheticWorkflowRead.model_validate(workflow)
    if not reveal_secrets:
        read.steps = [_masked_step(step) for step in read.steps]
    return read


def _reveal_for(request: Request, membership: Membership) -> bool:
    """May this caller see full workflow step credentials?

    A human writer role only — mirroring ``routing_rules._reveal_for``
    (#87) and the monitor (#70) and subscriber (#97) member reads.
    """
    return can_reveal_credentials(
        membership.role, is_api_key=is_api_key_principal(request)
    )


# --- Write side: refusing a mask submitted back (issue #371) ----------------------


def _reject_masked_steps(steps: list[dict[str, Any]]) -> None:
    """Refuse a workflow whose step credentials are the read-side mask.

    ``_workflow_read`` masks every header *value* and the whole ``body``
    for everyone but a human writer role (:func:`_reveal_for`, #113) —
    including a ``write``-scoped API key, whose synthetic ``admin``
    membership passes ``WriterRole`` but is masked on reads. Both writes
    then serialized what they were given straight into ``steps_json``, so
    a read-modify-write round trip — GET the workflow, PATCH the steps
    back, which is exactly what the dashboard edit form and any
    automation script does — overwrote the real ``Authorization`` /
    ``X-API-Key`` headers and login bodies with ``********`` and answered
    **200**. The damage is invisible afterwards by construction: the next
    read masks the literal mask again, so the workflow just fails every
    scheduled run and run-now with a 401 from the API under test, with no
    trace left of the write that caused it.

    Refusing the whole request rather than dropping the affected steps the
    way ``config_as_code._guard_withheld_credentials`` does for an *import*
    (#228) is deliberate. An import is a bulk channel with a per-item
    report (``ConfigImportItem.detail``) and can preserve a stored value
    per key; a PATCH has no report channel — its response *is* the
    resource row — and ``steps`` is replaced wholesale with no stable
    identity, so "keep the old value" would have to guess which step the
    client meant and would silently invent a mapping. A 422 naming the
    step index and the field is the contract #234 settled on for
    ``remediation.url`` and #124 for ``webhooks.url``, and it breaks no
    legitimate client: a human writer reads real values back, so only the
    principal that would destroy a credential can reach this error.
    """
    for index, step in enumerate(steps):
        if not isinstance(step, dict):
            continue
        masked_headers = redacted_value_keys(step.get("headers"))
        if masked_headers:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=(
                    ", ".join(
                        f"steps[{index}].headers.{key}" for key in masked_headers
                    )
                    + " cannot be set to a redacted value"
                ),
            )
        if is_redacted(step.get("body")):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"steps[{index}].body cannot be set to a redacted value",
            )


# --- Authenticated CRUD ----------------------------------------------------------


@router.get("", response_model=list[SyntheticWorkflowRead])
async def list_workflows(
    request: Request,
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> list[SyntheticWorkflowRead]:
    """The org's workflows — member-facing read.

    Issue #113: step header/body credentials are masked for everyone but a
    human writer role; a write-scoped API key's synthetic admin membership
    is masked too.
    """
    result = await db.scalars(
        select(SyntheticWorkflow)
        .where(SyntheticWorkflow.org_id == org.id)
        .order_by(SyntheticWorkflow.id)
    )
    reveal_secrets = _reveal_for(request, membership)
    return [
        _workflow_read(workflow, reveal_secrets=reveal_secrets)
        for workflow in result.all()
    ]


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
) -> SyntheticWorkflowRead:
    # The schema validated every step (incl. the extract_var/extract_path
    # pair); serialize them straight into the JSON text column. Hoisted so
    # the #371 guard can inspect the exact payload that gets stored.
    steps_payload = [step.model_dump() for step in body.steps]
    # Issue #371: a create is a legitimate carrier for the mask too — a
    # client that round-trips a masked GET into a fresh workflow (or
    # copies one) would otherwise bake ``********`` in as the credential
    # from the very first run, with nothing to preserve it against.
    _reject_masked_steps(steps_payload)
    workflow = SyntheticWorkflow(
        org_id=org.id,
        name=body.name,
        interval_seconds=body.interval_seconds,
        steps_json=json.dumps(steps_payload),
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
    # WriterRole-gated echo-back — the asymmetry #70/#87/#97 already
    # encode: this caller just submitted these credentials, and the
    # dashboard edit form is populated from this response, so masking it
    # would let a writer's next save persist masks over the real values.
    return _workflow_read(workflow, reveal_secrets=True)


@router.patch("/{workflow_id}", response_model=SyntheticWorkflowRead)
async def update_workflow(
    workflow_id: int,
    body: SyntheticWorkflowUpdateRequest,
    request: Request,
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> SyntheticWorkflowRead:
    workflow = await _get_org_workflow(db, org, workflow_id)
    updates = body.model_dump(exclude_unset=True)
    # Issue #216: capture the changed field NAMES now, before the steps
    # pop below — step headers/bodies carry the credentials for the API
    # under test (#113) and never enter the audit metadata.
    changed = sorted(updates)
    if "steps" in updates:
        # Issue #371: before the wholesale replace lands the mask, not
        # after — a PATCH that carries the steps read back from a masked
        # GET must not overwrite the real headers/bodies with ``********``.
        _reject_masked_steps(updates["steps"])
        # Steps are replaced wholesale — already revalidated by the schema.
        workflow.steps_json = json.dumps(updates.pop("steps"))
    for field, value in updates.items():
        setattr(workflow, field, value)
    await record_audit(
        db,
        org.id,
        "workflow.update",
        resource_type="workflow",
        resource_id=workflow.id,
        actor_user_id=actor_id,
        # Name + changed field names only; step credentials stay out
        # of the durable metadata (#113).
        metadata={"name": workflow.name, "changed": changed},
        ip_address=ip_addr,
    )
    await db.commit()
    # Issue #254: a PATCH need not carry steps at all (e.g. renaming or
    # toggling ``is_active``), so the step credentials echoed back here are
    # pre-existing rather than submitted by this caller — a write-scoped
    # key's PATCH response must not become a harvest channel, so only a
    # human writer role sees them (#76's PATCH rule, mirrored from
    # webhooks.update #124). The list path already gates on the same helper.
    return _workflow_read(workflow, reveal_secrets=_reveal_for(request, membership))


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
