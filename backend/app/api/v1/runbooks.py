"""Incident runbooks & checklist execution (V7.1).

Two routers live here:

* ``/api/v1/runbooks`` — org-scoped CRUD for reusable response runbooks:
  an ordered checklist of steps plus an optional trigger monitor. Slugs
  follow the monitor-groups convention (V6.2): derived from the name when
  omitted, unique per org — enforced by the ``uq_runbooks_org_slug``
  constraint (migration 0059) with the API layer translating violations
  into 409s.
* ``/api/v1/incidents`` (runbook endpoints) — attach a runbook to an
  incident, list its runs, and check steps off. A run auto-completes (and
  stamps ``completed_at``) when every step is checked off.

:func:`auto_attach_runbooks` is imported by ``incidents.py`` and starts
runs for runbooks whose ``trigger_monitor_id`` matches a manually opened
incident's monitor (only when ``auto_attach`` is set). It is deliberately
NOT wired into the worker's automatic incident paths — runbook execution
stays a human decision there.

SQLite (tests) does not enforce FK ``ON DELETE CASCADE``, so deleting a
runbook explicitly removes its incident runs first — the monitor-groups
precedent from V6.2.
"""
import re
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import ValidationError
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.models import (
    Incident,
    IncidentRunbookRun,
    Monitor,
    Organization,
    Runbook,
)
from app.schemas import (
    IncidentRunbookRunPatchRequest,
    IncidentRunbookRunRead,
    RunbookCreateRequest,
    RunbookPatchRequest,
    RunbookRead,
    RunbookStep,
)

router = APIRouter(prefix="/runbooks", tags=["runbooks"])
# Incident-side runbook endpoints — same /incidents prefix as incidents.py
# so the paths read /api/v1/incidents/{id}/runbooks...
incident_router = APIRouter(prefix="/incidents", tags=["runbooks"])

# Same slug rules as monitor groups (V6.2): lowercase alphanumeric with
# single hyphens, no leading/trailing hyphens.
_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def _slugify(name: str) -> str:
    """Derive a slug from a runbook name ('Database Outage!' → 'database-outage')."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


async def _slug_taken(
    db: AsyncSession, org: Organization, slug: str, *, exclude_id: int | None = None
) -> bool:
    query = select(Runbook.id).where(Runbook.org_id == org.id, Runbook.slug == slug)
    if exclude_id is not None:
        query = query.where(Runbook.id != exclude_id)
    return (await db.scalars(query)).first() is not None


async def _get_org_runbook(
    db: AsyncSession, org: Organization, runbook_id: int
) -> Runbook:
    runbook = await db.get(Runbook, runbook_id)
    if runbook is None or runbook.org_id != org.id:
        raise HTTPException(status_code=404, detail="Runbook not found")
    return runbook


async def _get_org_incident(
    db: AsyncSession, org: Organization, incident_id: int
) -> Incident:
    incident = await db.get(Incident, incident_id)
    if incident is None or incident.org_id != org.id:
        raise HTTPException(status_code=404, detail="Incident not found")
    return incident


def _runbook_steps(runbook: Runbook) -> list[RunbookStep]:
    """Serialize the runbook's steps, skipping malformed stored specs.

    Steps written through the API are always valid; this only guards
    against hand-edited rows so a run read never 500s (widget-spec
    convention from V6.4).
    """
    steps: list[RunbookStep] = []
    for spec in runbook.steps:
        try:
            steps.append(RunbookStep.model_validate(spec))
        except ValidationError:
            continue
    return steps


def _run_read(
    run: IncidentRunbookRun, runbook: Runbook | None
) -> IncidentRunbookRunRead:
    """Build the run response, embedding the runbook's live step list."""
    return IncidentRunbookRunRead(
        id=run.id,
        incident_id=run.incident_id,
        runbook_id=run.runbook_id,
        runbook_name=runbook.name if runbook else f"Runbook #{run.runbook_id}",
        steps=_runbook_steps(runbook) if runbook else [],
        completed_steps=run.completed_steps,
        status=run.status,
        started_at=run.started_at,
        completed_at=run.completed_at,
    )


async def _runs_for_incident(
    db: AsyncSession, incident_id: int
) -> list[tuple[IncidentRunbookRun, Runbook | None]]:
    runs = (
        await db.scalars(
            select(IncidentRunbookRun)
            .where(IncidentRunbookRun.incident_id == incident_id)
            .order_by(IncidentRunbookRun.started_at, IncidentRunbookRun.id)
        )
    ).all()
    pairs: list[tuple[IncidentRunbookRun, Runbook | None]] = []
    for run in runs:
        runbook = await db.get(Runbook, run.runbook_id)
        pairs.append((run, runbook))
    return pairs


async def _validate_trigger_monitor(
    db: AsyncSession, org: Organization, monitor_id: int | None
) -> None:
    """A trigger monitor must exist and belong to the org (404 otherwise)."""
    if monitor_id is None:
        return
    monitor = await db.get(Monitor, monitor_id)
    if monitor is None or monitor.org_id != org.id:
        raise HTTPException(status_code=404, detail="Monitor not found")


async def auto_attach_runbooks(
    db: AsyncSession, org: Organization, incident: Incident
) -> int:
    """Start runs for every auto-attach runbook triggered by this incident.

    Called when an incident is opened manually (V7.1). A runbook fires
    when ``auto_attach`` is set and its ``trigger_monitor_id`` matches the
    incident's monitor. Returns the number of runs started; incidents
    without a monitor (heartbeat incidents) never match.
    """
    if incident.monitor_id is None:
        return 0
    candidates = (
        await db.scalars(
            select(Runbook).where(
                Runbook.org_id == org.id,
                Runbook.trigger_monitor_id == incident.monitor_id,
                Runbook.auto_attach.is_(True),
            )
        )
    ).all()
    started = 0
    for runbook in candidates:
        existing = await db.scalar(
            select(IncidentRunbookRun.id).where(
                IncidentRunbookRun.incident_id == incident.id,
                IncidentRunbookRun.runbook_id == runbook.id,
            )
        )
        if existing is not None:
            continue
        # The SELECT guard above is check-then-act (#170): a concurrent attach
        # can commit a run for this pair between the guard and this INSERT.
        # The uq_incident_runbook_runs_pair constraint (migration 0065) now
        # rejects the loser, so stage each candidate in its own SAVEPOINT —
        # otherwise an uncaught IntegrityError would poison the outer
        # transaction and 500 the caller (incident creation commits the
        # incident *before* calling this function). Skipping the candidate is
        # fail-open, not suppression: the winning run already exists, which is
        # exactly what auto-attach wanted, and no delivery is silenced.
        run = IncidentRunbookRun(incident_id=incident.id, runbook_id=runbook.id)
        try:
            async with db.begin_nested():
                db.add(run)
                await db.flush()
        except IntegrityError:
            # No expunge needed: on this SAVEPOINT rollback SQLAlchemy 2.x
            # restores the session state, detaching the rejected INSERT —
            # the next candidate's flush and the commit below never retry it
            # (proven by test_auto_attach_race_skips_loser_and_keeps_attaching,
            # which would re-raise the loser's IntegrityError at commit if it
            # stayed pending; expunging here in fact raises InvalidRequestError
            # because the instance is already gone from the session).
            continue
        started += 1
    if started:
        await db.commit()
    return started


# --- Runbook CRUD -------------------------------------------------------------------
@router.get("", response_model=list[RunbookRead])
async def list_runbooks(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[Runbook]:
    query = (
        select(Runbook)
        .where(Runbook.org_id == org.id)
        .order_by(Runbook.name, Runbook.id)
    )
    return list((await db.scalars(query)).all())


@router.post("", response_model=RunbookRead, status_code=status.HTTP_201_CREATED)
async def create_runbook(
    body: RunbookCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> Runbook:
    slug = body.slug or _slugify(body.name)
    if not slug or not _SLUG_RE.match(slug):
        raise HTTPException(
            status_code=422,
            detail="Could not derive a slug from the name — provide one explicitly",
        )
    if await _slug_taken(db, org, slug):
        raise HTTPException(status_code=409, detail="Slug already in use")
    await _validate_trigger_monitor(db, org, body.trigger_monitor_id)

    runbook = Runbook(
        org_id=org.id,
        name=body.name,
        slug=slug,
        description=body.description,
        trigger_monitor_id=body.trigger_monitor_id,
        auto_attach=body.auto_attach,
        created_by_id=actor_id,
    )
    runbook.steps = [step.model_dump(exclude_none=True) for step in body.steps]
    db.add(runbook)
    # The probe above is check-then-act: a concurrent create can commit the
    # same (org_id, slug) between our SELECT and this flush. The unique
    # constraint (migration 0059) is the real gate — translate the violation
    # into the same 409 the probe raises. Capture ``org_id`` before the try:
    # ``rollback()`` expires ORM instances and reloading them would need a
    # greenlet sync that this async session cannot do.
    org_id = org.id
    try:
        await db.flush()  # assign the PK so the audit row can reference it
    except IntegrityError:
        await db.rollback()
        winner = await db.scalar(
            select(Runbook.id).where(Runbook.org_id == org_id, Runbook.slug == slug)
        )
        if winner is None:
            # Not this race — a genuine integrity failure stays visible.
            raise
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Slug already in use"
        ) from None
    await record_audit(
        db,
        org.id,
        "runbook.create",
        resource_type="runbook",
        resource_id=runbook.id,
        actor_user_id=actor_id,
        metadata={
            "name": runbook.name,
            "slug": slug,
            "steps": len(runbook.steps),
            "auto_attach": runbook.auto_attach,
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(runbook)
    return runbook


@router.get("/{runbook_id}", response_model=RunbookRead)
async def get_runbook(
    runbook_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> Runbook:
    return await _get_org_runbook(db, org, runbook_id)


@router.patch("/{runbook_id}", response_model=RunbookRead)
async def update_runbook(
    runbook_id: int,
    body: RunbookPatchRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> Runbook:
    runbook = await _get_org_runbook(db, org, runbook_id)
    updates = body.model_dump(exclude_unset=True)
    # name and slug are NOT NULL — an explicit null is a client error, not
    # a "clear" (description / trigger_monitor_id are the clearable fields).
    for field in ("name", "slug", "auto_attach"):
        if field in updates and updates[field] is None:
            raise HTTPException(status_code=422, detail=f"{field} cannot be null")
    # slug: validate uniqueness against the org (excluding this runbook).
    if "slug" in updates and await _slug_taken(db, org, updates["slug"], exclude_id=runbook.id):
        raise HTTPException(status_code=409, detail="Slug already in use")
    # steps replaces the whole checklist; explicit null is a no-op — a
    # runbook always keeps its (possibly empty) step list.
    steps = updates.pop("steps", None)
    if steps is not None:
        updates["steps"] = [
            step.model_dump(exclude_none=True)
            for step in (RunbookStep.model_validate(item) for item in steps)
        ]
    if "trigger_monitor_id" in updates:
        await _validate_trigger_monitor(db, org, updates["trigger_monitor_id"])
    for field, value in updates.items():
        if field == "steps":
            runbook.steps = value
        else:
            setattr(runbook, field, value)
    await record_audit(
        db,
        org.id,
        "runbook.update",
        resource_type="runbook",
        resource_id=runbook.id,
        actor_user_id=actor_id,
        metadata={"name": runbook.name, "changed": sorted(updates)},
        ip_address=ip_addr,
    )
    # Same race as create: renaming onto a slug that was concurrently taken
    # surfaces here as the unique-constraint violation (migration 0059).
    # ``org_id`` is captured before the try and the re-probe excludes the
    # path-param ``runbook_id`` — ``rollback()`` expires ORM instances, so
    # ``runbook`` must not be touched afterwards.
    org_id = org.id
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        contested = updates.get("slug")
        if contested:
            winner = await db.scalar(
                select(Runbook.id).where(
                    Runbook.org_id == org_id,
                    Runbook.slug == contested,
                    Runbook.id != runbook_id,
                )
            )
            if winner is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Slug already in use",
                ) from None
        # Not a slug race — a genuine integrity failure stays visible.
        raise
    await db.refresh(runbook)
    return runbook


@router.delete("/{runbook_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_runbook(
    runbook_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    runbook = await _get_org_runbook(db, org, runbook_id)
    runbook_name = runbook.name
    # SQLite (tests) does not enforce FK ON DELETE CASCADE — drop the
    # incident runs explicitly first (monitor-groups precedent, V6.2).
    await db.execute(
        delete(IncidentRunbookRun).where(
            IncidentRunbookRun.runbook_id == runbook.id
        )
    )
    await db.delete(runbook)
    await record_audit(
        db,
        org.id,
        "runbook.delete",
        resource_type="runbook",
        resource_id=runbook.id,
        actor_user_id=actor_id,
        metadata={"name": runbook_name},
        ip_address=ip_addr,
    )
    await db.commit()


# --- Incident runbook runs ------------------------------------------------------------
@incident_router.get(
    "/{incident_id}/runbooks", response_model=list[IncidentRunbookRunRead]
)
async def list_incident_runbooks(
    incident_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[IncidentRunbookRunRead]:
    incident = await _get_org_incident(db, org, incident_id)
    pairs = await _runs_for_incident(db, incident.id)
    return [_run_read(run, runbook) for run, runbook in pairs]


@incident_router.post(
    "/{incident_id}/runbooks/{runbook_id}/attach",
    response_model=IncidentRunbookRunRead,
    status_code=status.HTTP_201_CREATED,
)
async def attach_incident_runbook(
    incident_id: int,
    runbook_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> IncidentRunbookRunRead:
    """Attach a runbook to an incident and start a run (409 if already on)."""
    incident = await _get_org_incident(db, org, incident_id)
    runbook = await _get_org_runbook(db, org, runbook_id)
    existing = await db.scalar(
        select(IncidentRunbookRun.id).where(
            IncidentRunbookRun.incident_id == incident.id,
            IncidentRunbookRun.runbook_id == runbook.id,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=409, detail="Runbook already attached to this incident"
        )
    run = IncidentRunbookRun(incident_id=incident.id, runbook_id=runbook.id)
    try:
        async with db.begin_nested():
            db.add(run)
            await db.flush()  # assign the PK + started_at default
    except IntegrityError:
        # Check-then-act race (#170): a concurrent attach committed this
        # (incident, runbook) pair between the SELECT guard above and this
        # INSERT, and the uq_incident_runbook_runs_pair constraint (migration
        # 0065) caught the loser. Re-read the pair and attribute the collision
        # as the same 409 the sequential guard returns — the loser's audit row
        # is never written.
        winner_id = await db.scalar(
            select(IncidentRunbookRun.id).where(
                IncidentRunbookRun.incident_id == incident.id,
                IncidentRunbookRun.runbook_id == runbook.id,
            )
        )
        if winner_id is not None:
            raise HTTPException(
                status_code=409, detail="Runbook already attached to this incident"
            ) from None
        # The pair has no winner, so the collision came from something other
        # than a concurrent attach. This table's only unique key is that
        # constraint, so this cannot happen with the current schema — keep it
        # visible (a bare 500) instead of masking an unknown defect as a 409.
        raise
    await record_audit(
        db,
        org.id,
        "runbook.attach",
        resource_type="runbook_run",
        resource_id=run.id,
        actor_user_id=actor_id,
        metadata={
            "incident_id": incident.id,
            "runbook_id": runbook.id,
            "runbook": runbook.name,
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(run)
    return _run_read(run, runbook)


@incident_router.patch(
    "/{incident_id}/runbooks/{run_id}", response_model=IncidentRunbookRunRead
)
async def update_incident_runbook_run(
    incident_id: int,
    run_id: int,
    body: IncidentRunbookRunPatchRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> IncidentRunbookRunRead:
    """Check steps off / uncheck them, or flip the run's status.

    Completing every step auto-completes the run and stamps
    ``completed_at``; moving the status away from ``completed`` clears the
    stamp again.
    """
    incident = await _get_org_incident(db, org, incident_id)
    run = await db.get(IncidentRunbookRun, run_id)
    if run is None or run.incident_id != incident.id:
        raise HTTPException(status_code=404, detail="Runbook run not found")
    runbook = await db.get(Runbook, run.runbook_id)
    updates = body.model_dump(exclude_unset=True)

    if updates.get("completed_steps") is not None:
        total = len(runbook.steps) if runbook else 0
        for index in updates["completed_steps"]:
            if index < 0 or index >= total:
                raise HTTPException(
                    status_code=422,
                    detail=f"completed step index {index} is out of range",
                )
        run.completed_steps = updates["completed_steps"]
    if updates.get("status") is not None:
        run.status = updates["status"]

    # Auto-complete: every step checked off on an in-progress run finishes it.
    if runbook is not None and run.status == "in_progress":
        total = len(runbook.steps)
        if total > 0 and set(run.completed_steps) >= set(range(total)):
            run.status = "completed"
    # completed_at is stamped exactly while the run is completed.
    if run.status == "completed":
        if run.completed_at is None:
            run.completed_at = datetime.now(UTC)
    else:
        run.completed_at = None

    await record_audit(
        db,
        org.id,
        "runbook_run.update",
        resource_type="runbook_run",
        resource_id=run.id,
        actor_user_id=actor_id,
        metadata={
            "incident_id": incident.id,
            "runbook_id": run.runbook_id,
            "changed": sorted(updates),
            "status": run.status,
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(run)
    return _run_read(run, runbook)
