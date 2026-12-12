"""Incident templates & quick-declare workflows (V8.4).

Org-scoped CRUD for reusable incident declaration blueprints plus a
one-click ``POST /api/v1/incident-templates/{id}/declare`` that opens an
incident from a template: per-call overrides (title / message / severity /
is_public / monitor_id) fall back to the template's defaults, the initial
incident update is added when a message is present, and a template's
default runbook is attached as an in-progress run.

Slugs follow the runbooks convention (V7.1): derived from the name when
omitted, unique per org — enforced by the ``uq_incident_templates_org_slug``
constraint (migration 0059) with the API layer translating violations into
409s.
"""
import re

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.api.v1.incidents import _dispatch_incident_event
from app.api.v1.runbooks import auto_attach_runbooks
from app.core.database import get_db
from app.core.recurrence import record_incident_recurrence
from app.models import (
    Incident,
    IncidentRunbookRun,
    IncidentTemplate,
    IncidentUpdate,
    Monitor,
    Organization,
    Runbook,
)
from app.schemas import (
    IncidentTemplateCreateRequest,
    IncidentTemplateDeclareRequest,
    IncidentTemplateDeclareResponse,
    IncidentTemplatePatchRequest,
    IncidentTemplateRead,
)

router = APIRouter(prefix="/incident-templates", tags=["incident-templates"])

# Same slug rules as runbooks (V7.1) / monitor groups (V6.2): lowercase
# alphanumeric with single hyphens, no leading/trailing hyphens.
_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def _slugify(name: str) -> str:
    """Derive a slug from a template name ('Database Outage!' → 'database-outage')."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


async def _slug_taken(
    db: AsyncSession, org: Organization, slug: str, *, exclude_id: int | None = None
) -> bool:
    query = select(IncidentTemplate.id).where(
        IncidentTemplate.org_id == org.id, IncidentTemplate.slug == slug
    )
    if exclude_id is not None:
        query = query.where(IncidentTemplate.id != exclude_id)
    return (await db.scalars(query)).first() is not None


async def _get_org_template(
    db: AsyncSession, org: Organization, template_id: int
) -> IncidentTemplate:
    template = await db.get(IncidentTemplate, template_id)
    if template is None or template.org_id != org.id:
        raise HTTPException(status_code=404, detail="Template not found")
    return template


async def _validate_default_runbook(
    db: AsyncSession, org: Organization, runbook_id: int | None
) -> None:
    """A default runbook must exist and belong to the org (404 otherwise)."""
    if runbook_id is None:
        return
    runbook = await db.get(Runbook, runbook_id)
    if runbook is None or runbook.org_id != org.id:
        raise HTTPException(status_code=404, detail="Runbook not found")


# --- Template CRUD ---------------------------------------------------------------------
@router.get("", response_model=list[IncidentTemplateRead])
async def list_incident_templates(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[IncidentTemplate]:
    query = (
        select(IncidentTemplate)
        .where(IncidentTemplate.org_id == org.id)
        .order_by(IncidentTemplate.name, IncidentTemplate.id)
    )
    return list((await db.scalars(query)).all())


@router.post(
    "", response_model=IncidentTemplateRead, status_code=status.HTTP_201_CREATED
)
async def create_incident_template(
    body: IncidentTemplateCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> IncidentTemplate:
    slug = body.slug or _slugify(body.name)
    if not slug or not _SLUG_RE.match(slug):
        raise HTTPException(
            status_code=422,
            detail="Could not derive a slug from the name — provide one explicitly",
        )
    if await _slug_taken(db, org, slug):
        raise HTTPException(status_code=409, detail="Slug already in use")
    await _validate_default_runbook(db, org, body.default_runbook_id)

    template = IncidentTemplate(
        org_id=org.id,
        name=body.name,
        slug=slug,
        default_title=body.default_title,
        default_severity=body.default_severity,
        default_message=body.default_message,
        is_public=body.is_public,
        default_runbook_id=body.default_runbook_id,
        created_by_id=actor_id,
    )
    db.add(template)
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
            select(IncidentTemplate.id).where(
                IncidentTemplate.org_id == org_id, IncidentTemplate.slug == slug
            )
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
        "incident_template.create",
        resource_type="incident_template",
        resource_id=template.id,
        actor_user_id=actor_id,
        metadata={
            "name": template.name,
            "slug": slug,
            "default_severity": template.default_severity,
            "default_runbook_id": template.default_runbook_id,
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(template)
    return template


@router.get("/{template_id}", response_model=IncidentTemplateRead)
async def get_incident_template(
    template_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> IncidentTemplate:
    return await _get_org_template(db, org, template_id)


@router.patch("/{template_id}", response_model=IncidentTemplateRead)
async def update_incident_template(
    template_id: int,
    body: IncidentTemplatePatchRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> IncidentTemplate:
    template = await _get_org_template(db, org, template_id)
    updates = body.model_dump(exclude_unset=True)
    # NOT NULL columns reject explicit nulls at the schema level; slug also
    # gets its uniqueness check here (excluding this template).
    # default_message / default_runbook_id are the clearable fields.
    if "slug" in updates and await _slug_taken(
        db, org, updates["slug"], exclude_id=template.id
    ):
        raise HTTPException(status_code=409, detail="Slug already in use")
    if "default_runbook_id" in updates:
        await _validate_default_runbook(db, org, updates["default_runbook_id"])
    for field, value in updates.items():
        setattr(template, field, value)
    await record_audit(
        db,
        org.id,
        "incident_template.update",
        resource_type="incident_template",
        resource_id=template.id,
        actor_user_id=actor_id,
        metadata={"name": template.name, "changed": sorted(updates)},
        ip_address=ip_addr,
    )
    # Same race as create: renaming onto a slug that was concurrently taken
    # surfaces here as the unique-constraint violation (migration 0059).
    # ``org_id`` is captured before the try and the re-probe excludes the
    # path-param ``template_id`` — ``rollback()`` expires ORM instances, so
    # ``template`` must not be touched afterwards.
    org_id = org.id
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        contested = updates.get("slug")
        if contested:
            winner = await db.scalar(
                select(IncidentTemplate.id).where(
                    IncidentTemplate.org_id == org_id,
                    IncidentTemplate.slug == contested,
                    IncidentTemplate.id != template_id,
                )
            )
            if winner is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Slug already in use",
                ) from None
        # Not a slug race — a genuine integrity failure stays visible.
        raise
    await db.refresh(template)
    return template


@router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_incident_template(
    template_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    template = await _get_org_template(db, org, template_id)
    template_name = template.name
    await db.delete(template)
    await record_audit(
        db,
        org.id,
        "incident_template.delete",
        resource_type="incident_template",
        resource_id=template.id,
        actor_user_id=actor_id,
        metadata={"name": template_name},
        ip_address=ip_addr,
    )
    await db.commit()


# --- Quick-declare ---------------------------------------------------------------------
@router.post(
    "/{template_id}/declare",
    response_model=IncidentTemplateDeclareResponse,
    status_code=status.HTTP_201_CREATED,
)
async def declare_incident_from_template(
    template_id: int,
    body: IncidentTemplateDeclareRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> IncidentTemplateDeclareResponse:
    """Open an incident from a template in one call.

    Every override falls back to the template's defaults; an explicit
    ``message: null`` declares without an initial update. The template's
    default runbook is attached as an in-progress run when it still
    resolves within the org (a dangling reference — e.g. the runbook was
    deleted — skips the attachment instead of failing the declare). The
    ``is_public`` flag applies to the initial incident update; incidents
    themselves carry no public flag.
    """
    template = await _get_org_template(db, org, template_id)
    overrides = body.model_dump(exclude_unset=True)
    title = overrides.get("title") or template.default_title
    severity = overrides.get("severity") or template.default_severity
    # An explicit null message suppresses the initial update; an omitted
    # one falls back to the template's default_message.
    message = overrides["message"] if "message" in overrides else template.default_message
    is_public = (
        overrides["is_public"] if "is_public" in overrides else template.is_public
    )
    monitor_id = overrides.get("monitor_id")
    if monitor_id is not None:
        monitor = await db.get(Monitor, monitor_id)
        if monitor is None or monitor.org_id != org.id:
            raise HTTPException(status_code=404, detail="Monitor not found")

    incident = Incident(
        org_id=org.id,
        monitor_id=monitor_id,
        title=title,
        severity=severity,
        status="investigating",
    )
    db.add(incident)
    await db.flush()  # assign the PK
    # V11.2: fingerprint + cluster upsert (same transaction).
    await record_incident_recurrence(db, org.id, incident)

    if message:
        db.add(
            IncidentUpdate(
                incident_id=incident.id,
                message=message,
                status="investigating",
                is_public=is_public,
            )
        )

    runbook_run_id: int | None = None
    if template.default_runbook_id is not None:
        runbook = await db.get(Runbook, template.default_runbook_id)
        if runbook is not None and runbook.org_id == org.id:
            run = IncidentRunbookRun(incident_id=incident.id, runbook_id=runbook.id)
            db.add(run)
            await db.flush()
            runbook_run_id = run.id

    await record_audit(
        db,
        org.id,
        "incident_template.declare",
        resource_type="incident_template",
        resource_id=template.id,
        actor_user_id=actor_id,
        metadata={
            "name": template.name,
            "incident_id": incident.id,
            "severity": severity,
            "runbook_run_id": runbook_run_id,
        },
        ip_address=ip_addr,
    )
    await db.commit()
    # V7.1 parity: monitor auto-attach runbooks also fire for declared
    # incidents, same as a manually opened incident.
    await auto_attach_runbooks(db, org, incident)
    await _dispatch_incident_event(db, org, incident, "incident.opened")
    return IncidentTemplateDeclareResponse(
        incident=incident, runbook_run_id=runbook_run_id
    )
