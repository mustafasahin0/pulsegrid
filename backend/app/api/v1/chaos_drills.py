"""Chaos / GameDay drills & fault injection exercises (V10.1).

Org-scoped CRUD for planned resilience exercises plus the exercise
lifecycle and a statistics endpoint under ``/api/v1/chaos-drills``:

* ``POST /{id}/start`` — moves a ``planned`` drill to ``running`` and
  stamps ``started_at``.
* ``POST /{id}/complete`` — moves a ``running`` drill to ``completed``,
  stamps ``ended_at`` and records the ``passed`` verdict and
  ``outcome_notes``.
* ``GET /summary`` — total plus counts by status and the pass rate over
  completed drills.

The lifecycle is a strict state machine: ``planned`` → ``running`` →
``completed``. Starting a drill that is not ``planned`` (or completing
one that is not ``running``) is a 409 — the transition endpoints keep
``started_at`` / ``ended_at`` / ``passed`` consistent with ``status``,
so PATCH deliberately does not touch them.

``summary`` is declared before ``/{drill_id}`` so FastAPI matches the
literal segment first (an int path converter would otherwise swallow it
and 422) — same convention as deployments' ``correlate`` (V9.1) and
external-dependencies' ``summary`` (V8.2).
"""
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.models import ChaosDrill, Organization, Service
from app.schemas import (
    ChaosDrillCompleteRequest,
    ChaosDrillCreateRequest,
    ChaosDrillPatchRequest,
    ChaosDrillRead,
    ChaosDrillSummary,
)

router = APIRouter(prefix="/chaos-drills", tags=["chaos-drills"])


async def _get_org_drill(
    db: AsyncSession, org: Organization, drill_id: int
) -> ChaosDrill:
    drill = await db.get(ChaosDrill, drill_id)
    if drill is None or drill.org_id != org.id:
        raise HTTPException(status_code=404, detail="Chaos drill not found")
    return drill


async def _validate_service(
    db: AsyncSession, org: Organization, service_id: int | None
) -> None:
    """A drill's service must exist and belong to the org (404 otherwise)."""
    if service_id is None:
        return
    service = await db.get(Service, service_id)
    if service is None or service.org_id != org.id:
        raise HTTPException(status_code=404, detail="Service not found")


# --- Summary -----------------------------------------------------------------------
# Registered before /{drill_id} so "summary" is not parsed as an id.
@router.get("/summary", response_model=ChaosDrillSummary)
async def drill_summary(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> ChaosDrillSummary:
    """Total drills, counts by status, and the pass rate over completed
    drills (percent, one decimal; ``None`` when nothing completed yet)."""
    rows = (
        await db.execute(
            select(ChaosDrill.status, func.count(ChaosDrill.id))
            .where(ChaosDrill.org_id == org.id)
            .group_by(ChaosDrill.status)
        )
    ).all()
    counts = {row[0]: row[1] for row in rows}
    planned = counts.get("planned", 0)
    running = counts.get("running", 0)
    completed = counts.get("completed", 0)
    passed = (
        await db.scalar(
            select(func.count())
            .select_from(ChaosDrill)
            .where(ChaosDrill.org_id == org.id, ChaosDrill.passed.is_(True))
        )
        or 0
    )
    return ChaosDrillSummary(
        total=planned + running + completed,
        planned=planned,
        running=running,
        completed=completed,
        passed=passed,
        failed=completed - passed,
        pass_rate=round(passed / completed * 100, 1) if completed else None,
    )


# --- CRUD ----------------------------------------------------------------------------
@router.get("", response_model=list[ChaosDrillRead])
async def list_drills(
    # Aliased so the query string is ?status=... while the module-level
    # ``status`` (fastapi.status) stays available for HTTP codes.
    status_filter: str | None = Query(default=None, alias="status"),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[ChaosDrill]:
    """The drill board — newest first, optionally filtered by status."""
    query = select(ChaosDrill).where(ChaosDrill.org_id == org.id)
    if status_filter is not None:
        query = query.where(ChaosDrill.status == status_filter)
    query = query.order_by(ChaosDrill.created_at.desc(), ChaosDrill.id.desc())
    return list((await db.scalars(query)).all())


@router.post("", response_model=ChaosDrillRead, status_code=status.HTTP_201_CREATED)
async def create_drill(
    body: ChaosDrillCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> ChaosDrill:
    await _validate_service(db, org, body.service_id)
    drill = ChaosDrill(
        org_id=org.id,
        name=body.name,
        service_id=body.service_id,
        drill_type=body.drill_type,
        hypothesis=body.hypothesis,
        status="planned",
        created_by_id=actor_id,
    )
    db.add(drill)
    await db.flush()  # assign the PK so the audit row can reference it
    await record_audit(
        db,
        org.id,
        "chaos_drill.create",
        resource_type="chaos_drill",
        resource_id=drill.id,
        actor_user_id=actor_id,
        metadata={
            "name": drill.name,
            "drill_type": drill.drill_type,
            "service_id": drill.service_id,
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(drill)
    return drill


@router.get("/{drill_id}", response_model=ChaosDrillRead)
async def get_drill(
    drill_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> ChaosDrill:
    return await _get_org_drill(db, org, drill_id)


@router.patch("/{drill_id}", response_model=ChaosDrillRead)
async def update_drill(
    drill_id: int,
    body: ChaosDrillPatchRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> ChaosDrill:
    drill = await _get_org_drill(db, org, drill_id)
    updates = body.model_dump(exclude_unset=True)
    # NOT NULL columns reject explicit nulls at the schema level; a
    # service relink is validated here (explicit null detaches).
    if "service_id" in updates:
        await _validate_service(db, org, updates["service_id"])
    for field, value in updates.items():
        setattr(drill, field, value)
    await record_audit(
        db,
        org.id,
        "chaos_drill.update",
        resource_type="chaos_drill",
        resource_id=drill.id,
        actor_user_id=actor_id,
        metadata={"name": drill.name, "changed": sorted(updates)},
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(drill)
    return drill


@router.delete("/{drill_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_drill(
    drill_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    drill = await _get_org_drill(db, org, drill_id)
    name = drill.name
    await db.delete(drill)
    await record_audit(
        db,
        org.id,
        "chaos_drill.delete",
        resource_type="chaos_drill",
        resource_id=drill.id,
        actor_user_id=actor_id,
        metadata={"name": name},
        ip_address=ip_addr,
    )
    await db.commit()


# --- Lifecycle -------------------------------------------------------------------------
@router.post("/{drill_id}/start", response_model=ChaosDrillRead)
async def start_drill(
    drill_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> ChaosDrill:
    """Begin the exercise: ``planned`` → ``running``, stamp ``started_at``.

    409 when the drill is not ``planned`` — re-starting a running drill
    would clobber its start stamp, and a completed drill is over. The
    transition is an atomic conditional update (the status guard rides in
    the UPDATE's WHERE, re-checked at write time), so two concurrent
    starts cannot both win: the loser 409s instead of re-stamping.
    """
    drill = await _get_org_drill(db, org, drill_id)
    # Spend atomically: only the first caller to flip ``planned`` →
    # ``running`` wins (same idiom as the refresh-token spend in auth.py).
    won = await db.execute(
        update(ChaosDrill)
        .where(
            ChaosDrill.id == drill.id,
            ChaosDrill.org_id == org.id,
            ChaosDrill.status == "planned",
        )
        .values(status="running", started_at=datetime.now(UTC))
    )
    if won.rowcount != 1:
        current = await db.scalar(
            select(ChaosDrill.status).where(ChaosDrill.id == drill.id)
        )
        if current is None:  # deleted between the read and the update
            raise HTTPException(status_code=404, detail="Chaos drill not found")
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Drill is {current}, not planned",
        )
    await record_audit(
        db,
        org.id,
        "chaos_drill.start",
        resource_type="chaos_drill",
        resource_id=drill.id,
        actor_user_id=actor_id,
        metadata={"name": drill.name, "drill_type": drill.drill_type},
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(drill)
    return drill


@router.post("/{drill_id}/complete", response_model=ChaosDrillRead)
async def complete_drill(
    drill_id: int,
    body: ChaosDrillCompleteRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> ChaosDrill:
    """Record the verdict: ``running`` → ``completed``, stamp
    ``ended_at`` and persist ``passed`` / ``outcome_notes``.

    409 when the drill is not ``running`` — completing a planned drill
    would skip the exercise, and completing twice would rewrite the
    verdict of a closed drill. The transition is an atomic conditional
    update (the status guard rides in the UPDATE's WHERE, re-checked at
    write time), so two concurrent completes cannot both win: the loser
    409s and the first verdict stands.
    """
    drill = await _get_org_drill(db, org, drill_id)
    # Spend atomically: only the first caller to flip ``running`` →
    # ``completed`` writes the verdict (same idiom as the refresh-token
    # spend in auth.py).
    won = await db.execute(
        update(ChaosDrill)
        .where(
            ChaosDrill.id == drill.id,
            ChaosDrill.org_id == org.id,
            ChaosDrill.status == "running",
        )
        .values(
            status="completed",
            ended_at=datetime.now(UTC),
            passed=body.passed,
            outcome_notes=body.outcome_notes,
        )
    )
    if won.rowcount != 1:
        current = await db.scalar(
            select(ChaosDrill.status).where(ChaosDrill.id == drill.id)
        )
        if current is None:  # deleted between the read and the update
            raise HTTPException(status_code=404, detail="Chaos drill not found")
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Drill is {current}, not running",
        )
    await record_audit(
        db,
        org.id,
        "chaos_drill.complete",
        resource_type="chaos_drill",
        resource_id=drill.id,
        actor_user_id=actor_id,
        metadata={
            "name": drill.name,
            "passed": body.passed,
            "outcome_notes": body.outcome_notes,
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(drill)
    return drill
