"""V12.4: structured action items — CRUD, filters, summary, incident scope.

Org-isolated and RBAC-consistent with incidents: any member can read,
creating/editing/deleting requires owner or admin (``WriterRole``).
Linked incidents, postmortems and owners are validated against the
caller's org (404 when missing or foreign). ``completed_at`` is stamped
by the API on the transition to ``done`` and cleared when an item is
reopened; "overdue" means ``due_date`` strictly before today with a
status other than ``done``.
"""
from datetime import UTC, date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.core.database import get_db
from app.models import (
    ActionItem,
    Incident,
    Membership,
    Organization,
    Postmortem,
    User,
)
from app.schemas import (
    ActionItemCreateRequest,
    ActionItemPatchRequest,
    ActionItemRead,
    ActionItemSummary,
)

router = APIRouter(prefix="/action-items", tags=["action-items"])
# Incident-scoped reads live under the incidents namespace (same pattern
# as runbooks.incident_router); writes go through the main router with
# ``incident_id`` in the body.
incident_router = APIRouter(
    prefix="/incidents/{incident_id}/action-items", tags=["action-items"]
)


def _today() -> date:
    return datetime.now(UTC).date()


async def _get_org_item(
    db: AsyncSession, org: Organization, item_id: int
) -> ActionItem:
    item = await db.get(ActionItem, item_id)
    if item is None or item.org_id != org.id:
        raise HTTPException(status_code=404, detail="Action item not found")
    return item


async def _validate_links(
    db: AsyncSession,
    org: Organization,
    *,
    incident_id: int | None,
    postmortem_id: int | None,
    owner_user_id: int | None,
) -> None:
    """Every linked row must exist in the caller's org (404 otherwise)."""
    if incident_id is not None:
        incident = await db.get(Incident, incident_id)
        if incident is None or incident.org_id != org.id:
            raise HTTPException(status_code=404, detail="Incident not found")
    if postmortem_id is not None:
        postmortem = await db.get(Postmortem, postmortem_id)
        if postmortem is None or postmortem.org_id != org.id:
            raise HTTPException(status_code=404, detail="Postmortem not found")
    if owner_user_id is not None:
        membership = await db.scalar(
            select(Membership).where(
                Membership.user_id == owner_user_id,
                Membership.org_id == org.id,
            )
        )
        if membership is None:
            raise HTTPException(
                status_code=404,
                detail="Owner is not a member of this organization",
            )


async def _owner_names(
    db: AsyncSession, items: list[ActionItem]
) -> dict[int, str]:
    """Batch-resolve owner display names (full name, else email)."""
    ids = {item.owner_user_id for item in items if item.owner_user_id is not None}
    if not ids:
        return {}
    rows = (
        await db.execute(select(User.id, User.full_name, User.email).where(User.id.in_(ids)))
    ).all()
    return {row.id: (row.full_name or row.email) for row in rows}


def _to_read(item: ActionItem, owner_name: str | None) -> ActionItemRead:
    return ActionItemRead(
        id=item.id,
        org_id=item.org_id,
        incident_id=item.incident_id,
        postmortem_id=item.postmortem_id,
        owner_user_id=item.owner_user_id,
        owner_name=owner_name,
        title=item.title,
        description=item.description,
        priority=item.priority,
        status=item.status,
        due_date=item.due_date,
        created_at=item.created_at,
        completed_at=item.completed_at,
    )


def _overdue_clause():
    """due_date strictly before today, status not done."""
    return (ActionItem.due_date < _today()) & (ActionItem.status != "done")


@router.get("", response_model=list[ActionItemRead])
async def list_action_items(
    item_status: str | None = Query(default=None, alias="status"),
    owner: int | None = Query(default=None),
    overdue: bool | None = Query(default=None),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[ActionItemRead]:
    query = select(ActionItem).where(ActionItem.org_id == org.id)
    if item_status:
        query = query.where(ActionItem.status == item_status)
    if owner is not None:
        query = query.where(ActionItem.owner_user_id == owner)
    if overdue is True:
        query = query.where(_overdue_clause())
    elif overdue is False:
        query = query.where(
            ActionItem.due_date.is_(None)
            | (ActionItem.due_date >= _today())
            | (ActionItem.status == "done")
        )
    items = (
        await db.scalars(
            query.order_by(ActionItem.created_at.desc(), ActionItem.id.desc())
        )
    ).all()
    names = await _owner_names(db, items)
    return [_to_read(item, names.get(item.owner_user_id)) for item in items]


@router.get("/summary", response_model=ActionItemSummary)
async def action_item_summary(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> ActionItemSummary:
    # Declared before /{item_id} so "summary" is never parsed as an id.
    rows = (
        await db.execute(
            select(ActionItem.status, func.count())
            .where(ActionItem.org_id == org.id)
            .group_by(ActionItem.status)
        )
    ).all()
    counts = {item_status: count for item_status, count in rows}
    overdue = await db.scalar(
        select(func.count()).where(ActionItem.org_id == org.id, _overdue_clause())
    )
    return ActionItemSummary(
        open=counts.get("open", 0),
        in_progress=counts.get("in_progress", 0),
        done=counts.get("done", 0),
        overdue=overdue or 0,
    )


@router.get("/{item_id}", response_model=ActionItemRead)
async def get_action_item(
    item_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> ActionItemRead:
    item = await _get_org_item(db, org, item_id)
    names = await _owner_names(db, [item])
    return _to_read(item, names.get(item.owner_user_id))


@router.post(
    "", response_model=ActionItemRead, status_code=status.HTTP_201_CREATED
)
async def create_action_item(
    body: ActionItemCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> ActionItemRead:
    await _validate_links(
        db,
        org,
        incident_id=body.incident_id,
        postmortem_id=body.postmortem_id,
        owner_user_id=body.owner_user_id,
    )
    item = ActionItem(
        org_id=org.id,
        title=body.title,
        description=body.description,
        incident_id=body.incident_id,
        postmortem_id=body.postmortem_id,
        owner_user_id=body.owner_user_id,
        priority=body.priority,
        status=body.status,
        due_date=body.due_date,
        # An item born done is already complete — stamp it immediately.
        completed_at=datetime.now(UTC) if body.status == "done" else None,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    names = await _owner_names(db, [item])
    return _to_read(item, names.get(item.owner_user_id))


@router.patch("/{item_id}", response_model=ActionItemRead)
async def patch_action_item(
    item_id: int,
    body: ActionItemPatchRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> ActionItemRead:
    item = await _get_org_item(db, org, item_id)
    data = body.model_dump(exclude_unset=True)
    if data:
        # title/priority/status are non-nullable columns — an explicit
        # null for them is a client error, not a "clear" request.
        for field in ("title", "priority", "status"):
            if field in data and data[field] is None:
                raise HTTPException(
                    status_code=422, detail=f"{field} cannot be null"
                )
        await _validate_links(
            db,
            org,
            incident_id=data.get("incident_id"),
            postmortem_id=data.get("postmortem_id"),
            owner_user_id=data.get("owner_user_id"),
        )
        old_status = item.status
        for field, value in data.items():
            setattr(item, field, value)
        new_status = data.get("status")
        # completed_at tracks the done transition: stamped when an item
        # becomes done, cleared when a done item is reopened. Patching
        # other fields (or re-sending the same status) leaves it alone.
        if new_status is not None and new_status != old_status:
            if new_status == "done":
                item.completed_at = datetime.now(UTC)
            elif old_status == "done":
                item.completed_at = None
    await db.commit()
    await db.refresh(item)
    names = await _owner_names(db, [item])
    return _to_read(item, names.get(item.owner_user_id))


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_action_item(
    item_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> None:
    item = await _get_org_item(db, org, item_id)
    await db.delete(item)
    await db.commit()


@incident_router.get("", response_model=list[ActionItemRead])
async def list_incident_action_items(
    incident_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[ActionItemRead]:
    incident = await db.get(Incident, incident_id)
    if incident is None or incident.org_id != org.id:
        raise HTTPException(status_code=404, detail="Incident not found")
    items = (
        await db.scalars(
            select(ActionItem)
            .where(ActionItem.org_id == org.id, ActionItem.incident_id == incident_id)
            .order_by(ActionItem.created_at.asc(), ActionItem.id.asc())
        )
    ).all()
    names = await _owner_names(db, items)
    return [_to_read(item, names.get(item.owner_user_id)) for item in items]
