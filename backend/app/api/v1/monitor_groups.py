"""Monitor group CRUD (V6.2).

Groups are named, colored folders for organizing an org's monitors.
``monitors.group_id`` is the only link: deleting a group ungroups its
monitors (they stay alive) — the router does the UPDATE explicitly
because SQLite (tests) doesn't enforce FK ``ON DELETE SET NULL``.
"""
import re

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.models import Monitor, MonitorGroup, Organization
from app.schemas import (
    MonitorGroupCreateRequest,
    MonitorGroupPatchRequest,
    MonitorGroupRead,
)

router = APIRouter(prefix="/monitor-groups", tags=["monitor-groups"])

_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def _slugify(name: str) -> str:
    """Derive a URL-safe slug from a group name: lowercase, non-alphanumeric
    runs collapsed to single dashes, leading/trailing dashes trimmed."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


async def _get_org_group(
    db: AsyncSession, org: Organization, group_id: int
) -> MonitorGroup:
    group = await db.get(MonitorGroup, group_id)
    if group is None or group.org_id != org.id:
        raise HTTPException(status_code=404, detail="Monitor group not found")
    return group


async def _slug_taken(
    db: AsyncSession, org: Organization, slug: str, *, exclude_id: int | None = None
) -> bool:
    stmt = select(MonitorGroup.id).where(
        MonitorGroup.org_id == org.id, MonitorGroup.slug == slug
    )
    if exclude_id is not None:
        stmt = stmt.where(MonitorGroup.id != exclude_id)
    return await db.scalar(stmt) is not None


@router.get("", response_model=list[MonitorGroupRead])
async def list_groups(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[MonitorGroup]:
    result = await db.scalars(
        select(MonitorGroup)
        .where(MonitorGroup.org_id == org.id)
        .order_by(MonitorGroup.name, MonitorGroup.id)
    )
    return list(result.all())


@router.post("", response_model=MonitorGroupRead, status_code=status.HTTP_201_CREATED)
async def create_group(
    body: MonitorGroupCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> MonitorGroup:
    slug = body.slug or _slugify(body.name)
    if not slug or not _SLUG_RE.match(slug):
        raise HTTPException(
            status_code=422,
            detail=(
                "Could not derive a slug from the name — provide one explicitly "
                "(lowercase letters, digits and single dashes)"
            ),
        )
    if await _slug_taken(db, org, slug):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Slug already in use"
        )
    group = MonitorGroup(
        org_id=org.id,
        name=body.name,
        slug=slug,
        description=body.description,
        color=body.color,
    )
    db.add(group)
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
            select(MonitorGroup.id).where(
                MonitorGroup.org_id == org_id, MonitorGroup.slug == slug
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
        "monitor_group.create",
        resource_type="monitor_group",
        resource_id=group.id,
        actor_user_id=actor_id,
        metadata={"name": group.name, "slug": group.slug},
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(group)
    return group


@router.get("/{group_id}", response_model=MonitorGroupRead)
async def get_group(
    group_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> MonitorGroup:
    return await _get_org_group(db, org, group_id)


@router.patch("/{group_id}", response_model=MonitorGroupRead)
async def update_group(
    group_id: int,
    body: MonitorGroupPatchRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> MonitorGroup:
    group = await _get_org_group(db, org, group_id)
    updates = body.model_dump(exclude_unset=True)
    if updates.get("slug") is not None and await _slug_taken(
        db, org, updates["slug"], exclude_id=group.id
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Slug already in use"
        )
    for field, value in updates.items():
        setattr(group, field, value)
    await record_audit(
        db,
        org.id,
        "monitor_group.update",
        resource_type="monitor_group",
        resource_id=group.id,
        actor_user_id=actor_id,
        metadata={"name": group.name, "changed": sorted(updates)},
        ip_address=ip_addr,
    )
    # Same race as create: renaming onto a slug that was concurrently taken
    # surfaces here as the unique-constraint violation (migration 0059).
    # ``org_id`` is captured before the try and the re-probe excludes the
    # path-param ``group_id`` — ``rollback()`` expires ORM instances, so
    # ``group`` must not be touched afterwards.
    org_id = org.id
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        contested = updates.get("slug")
        if contested:
            winner = await db.scalar(
                select(MonitorGroup.id).where(
                    MonitorGroup.org_id == org_id,
                    MonitorGroup.slug == contested,
                    MonitorGroup.id != group_id,
                )
            )
            if winner is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Slug already in use",
                ) from None
        # Not a slug race — a genuine integrity failure stays visible.
        raise
    await db.refresh(group)
    return group


@router.delete("/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_group(
    group_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    group = await _get_org_group(db, org, group_id)
    # Explicitly ungroup first: deleting a group never deletes its
    # monitors. The UPDATE keeps PostgreSQL and SQLite behaving
    # identically (SQLite doesn't enforce FK ON DELETE SET NULL).
    await db.execute(
        update(Monitor)
        .where(Monitor.group_id == group.id)
        .values(group_id=None)
    )
    await record_audit(
        db,
        org.id,
        "monitor_group.delete",
        resource_type="monitor_group",
        resource_id=group.id,
        actor_user_id=actor_id,
        metadata={"name": group.name, "slug": group.slug},
        ip_address=ip_addr,
    )
    await db.delete(group)
    await db.commit()
