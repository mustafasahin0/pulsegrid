"""Unified global search & saved queries (V10.4).

Two concerns live here:

* ``GET /api/v1/search?q=...&types=...`` — org-scoped,
  case-insensitive substring search across monitors (name/URL),
  incidents (title), services (name/slug/description), runbooks
  (name/slug/description) and deployments (version/summary/commit
  SHA). Results come back grouped by entity type; each group is
  capped at ``_MAX_PER_TYPE`` matches, and ``total`` is the sum of
  the returned (capped) counts. Any org member may search.
* ``/api/v1/search/saved`` CRUD — named queries a user saves for
  later. Rows are scoped to **both** the org and the saving user
  (personal resources): another user in the same org gets a 404,
  so like acknowledging an incident or creating a maintenance
  window, saved searches are member-writable (no WriterRole).

Matching uses ``ilike`` with an explicit escape character, which
SQLAlchemy renders as ``ILIKE`` on PostgreSQL and
``lower(col) LIKE lower(pat)`` on SQLite — the same behavior on
both dialects, including the in-memory pytest DB.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_org, get_current_user, require_human_principal
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.models import (
    Deployment,
    Incident,
    Monitor,
    Organization,
    Runbook,
    SavedSearch,
    Service,
    User,
)
from app.schemas import (
    SEARCH_ENTITY_TYPES,
    GlobalSearchResponse,
    SavedSearchCreateRequest,
    SavedSearchPatchRequest,
    SavedSearchRead,
    SearchTypeResults,
)

router = APIRouter(prefix="/search", tags=["search"])

#: Per-type match cap — keeps one huge table from dominating a search
#: response (and ``total`` is documented as the sum of capped counts).
_MAX_PER_TYPE = 50

#: The escaped ``%pattern%`` is shared by every group; the escape
#: character is passed explicitly to ``ilike`` so it behaves the same
#: on PostgreSQL (ILIKE ... ESCAPE) and SQLite (lower(col) LIKE ...).
_ESCAPE = "\\"


def _like_pattern(query: str) -> str:
    """Substring pattern with LIKE metacharacters escaped.

    Backslash first (it's the escape character itself), then ``%``
    and ``_`` so user text can't widen the match.
    """
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _parse_types(types: str | None) -> list[str]:
    """Validate the comma-separated ``types`` query parameter.

    ``None`` selects every entity type; otherwise the parts are split,
    trimmed, emptied out and deduped (order preserved — cosmetic only,
    results always come back grouped). Unknown types and an empty
    selection are 422s.
    """
    if types is None:
        return list(SEARCH_ENTITY_TYPES)
    requested: dict[str, None] = {}
    for part in types.split(","):
        part = part.strip()
        if part:
            requested.setdefault(part, None)
    if not requested:
        raise HTTPException(status_code=422, detail="At least one entity type is required")
    unknown = sorted(t for t in requested if t not in SEARCH_ENTITY_TYPES)
    if unknown:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Unknown entity types: {', '.join(unknown)} "
                f"(allowed: {', '.join(SEARCH_ENTITY_TYPES)})"
            ),
        )
    return list(requested)


# --- global search ---------------------------------------------------------------
@router.get("", response_model=GlobalSearchResponse)
async def global_search(
    q: str = Query(min_length=1, max_length=200),
    types: str | None = Query(default=None),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> GlobalSearchResponse:
    """Case-insensitive, org-scoped search grouped by entity type."""
    query = q.strip()
    if not query:
        raise HTTPException(status_code=422, detail="Query must not be empty")
    selected = _parse_types(types)
    pattern = _like_pattern(query)

    results: dict[str, SearchTypeResults] = {}

    if "monitors" in selected:
        rows = (
            await db.scalars(
                select(Monitor)
                .where(
                    Monitor.org_id == org.id,
                    or_(
                        Monitor.name.ilike(pattern, escape=_ESCAPE),
                        Monitor.url.ilike(pattern, escape=_ESCAPE),
                    ),
                )
                .order_by(Monitor.created_at.desc(), Monitor.id.desc())
                .limit(_MAX_PER_TYPE)
            )
        ).all()
        results["monitors"] = SearchTypeResults(
            count=len(rows),
            items=[
                {
                    "id": m.id,
                    "title": m.name,
                    "subtitle": m.url,
                    "status": m.last_status,
                    "severity": None,
                    "timestamp": m.created_at,
                }
                for m in rows
            ],
        )

    if "incidents" in selected:
        rows = (
            await db.scalars(
                select(Incident)
                .where(
                    Incident.org_id == org.id,
                    Incident.title.ilike(pattern, escape=_ESCAPE),
                )
                .order_by(Incident.started_at.desc(), Incident.id.desc())
                .limit(_MAX_PER_TYPE)
            )
        ).all()
        results["incidents"] = SearchTypeResults(
            count=len(rows),
            items=[
                {
                    "id": i.id,
                    "title": i.title,
                    "subtitle": None,
                    "status": i.status,
                    "severity": i.severity,
                    "timestamp": i.started_at,
                }
                for i in rows
            ],
        )

    if "services" in selected:
        rows = (
            await db.scalars(
                select(Service)
                .where(
                    Service.org_id == org.id,
                    or_(
                        Service.name.ilike(pattern, escape=_ESCAPE),
                        Service.slug.ilike(pattern, escape=_ESCAPE),
                        Service.description.ilike(pattern, escape=_ESCAPE),
                    ),
                )
                .order_by(Service.name.asc(), Service.id.asc())
                .limit(_MAX_PER_TYPE)
            )
        ).all()
        results["services"] = SearchTypeResults(
            count=len(rows),
            items=[
                {
                    "id": s.id,
                    "title": s.name,
                    "subtitle": s.tier,
                    "status": None,
                    "severity": None,
                    "timestamp": s.created_at,
                }
                for s in rows
            ],
        )

    if "runbooks" in selected:
        rows = (
            await db.scalars(
                select(Runbook)
                .where(
                    Runbook.org_id == org.id,
                    or_(
                        Runbook.name.ilike(pattern, escape=_ESCAPE),
                        Runbook.slug.ilike(pattern, escape=_ESCAPE),
                        Runbook.description.ilike(pattern, escape=_ESCAPE),
                    ),
                )
                .order_by(Runbook.name.asc(), Runbook.id.asc())
                .limit(_MAX_PER_TYPE)
            )
        ).all()
        results["runbooks"] = SearchTypeResults(
            count=len(rows),
            items=[
                {
                    "id": r.id,
                    "title": r.name,
                    "subtitle": r.slug,
                    "status": None,
                    "severity": None,
                    "timestamp": r.updated_at,
                }
                for r in rows
            ],
        )

    if "deployments" in selected:
        rows = (
            await db.scalars(
                select(Deployment)
                .where(
                    Deployment.org_id == org.id,
                    or_(
                        Deployment.version.ilike(pattern, escape=_ESCAPE),
                        Deployment.summary.ilike(pattern, escape=_ESCAPE),
                        Deployment.commit_sha.ilike(pattern, escape=_ESCAPE),
                    ),
                )
                .order_by(Deployment.deployed_at.desc(), Deployment.id.desc())
                .limit(_MAX_PER_TYPE)
            )
        ).all()
        results["deployments"] = SearchTypeResults(
            count=len(rows),
            items=[
                {
                    "id": d.id,
                    "title": d.version,
                    "subtitle": d.summary,
                    "status": d.status,
                    "severity": None,
                    "timestamp": d.deployed_at,
                }
                for d in rows
            ],
        )

    return GlobalSearchResponse(
        query=query,
        total=sum(group.count for group in results.values()),
        results=results,
    )


# --- saved queries (personal: org + user scoped) ----------------------------------
async def _get_own_saved_search(
    db: AsyncSession, org: Organization, user: User, saved_id: int
) -> SavedSearch:
    saved = await db.get(SavedSearch, saved_id)
    if saved is None or saved.org_id != org.id or saved.user_id != user.id:
        raise HTTPException(status_code=404, detail="Saved search not found")
    return saved


@router.get("/saved", response_model=list[SavedSearchRead])
async def list_saved_searches(
    org: Organization = Depends(get_current_org),
    user: User = Depends(get_current_user),
    # Saved searches are personal to a human user: human-only (#64).
    _human: None = Depends(require_human_principal),
    db: AsyncSession = Depends(get_db),
) -> list[SavedSearch]:
    """The caller's saved queries — alphabetical by name."""
    query = (
        select(SavedSearch)
        .where(SavedSearch.org_id == org.id, SavedSearch.user_id == user.id)
        .order_by(SavedSearch.name.asc(), SavedSearch.id.asc())
    )
    return list((await db.scalars(query)).all())


@router.post(
    "/saved", response_model=SavedSearchRead, status_code=status.HTTP_201_CREATED
)
async def create_saved_search(
    body: SavedSearchCreateRequest,
    org: Organization = Depends(get_current_org),
    user: User = Depends(get_current_user),
    _human: None = Depends(require_human_principal),
    actor_id: int | None = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> SavedSearch:
    saved = SavedSearch(
        org_id=org.id,
        user_id=user.id,
        name=body.name,
        query=body.query,
    )
    saved.entity_types = body.entity_types  # property serializes to JSON
    db.add(saved)
    await db.flush()  # assign the PK so the audit row can reference it
    await record_audit(
        db,
        org.id,
        "saved_search.create",
        resource_type="saved_search",
        resource_id=saved.id,
        actor_user_id=actor_id,
        metadata={"name": saved.name, "entity_types": saved.entity_types},
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(saved)
    return saved


@router.get("/saved/{saved_id}", response_model=SavedSearchRead)
async def get_saved_search(
    saved_id: int,
    org: Organization = Depends(get_current_org),
    user: User = Depends(get_current_user),
    _human: None = Depends(require_human_principal),
    db: AsyncSession = Depends(get_db),
) -> SavedSearch:
    return await _get_own_saved_search(db, org, user, saved_id)


@router.patch("/saved/{saved_id}", response_model=SavedSearchRead)
async def update_saved_search(
    saved_id: int,
    body: SavedSearchPatchRequest,
    org: Organization = Depends(get_current_org),
    user: User = Depends(get_current_user),
    _human: None = Depends(require_human_principal),
    actor_id: int | None = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> SavedSearch:
    saved = await _get_own_saved_search(db, org, user, saved_id)
    updates = body.model_dump(exclude_unset=True)
    changed = sorted(updates)
    if "entity_types" in updates:
        saved.entity_types = updates.pop("entity_types")
    for field, value in updates.items():
        setattr(saved, field, value)
    await record_audit(
        db,
        org.id,
        "saved_search.update",
        resource_type="saved_search",
        resource_id=saved.id,
        actor_user_id=actor_id,
        metadata={"name": saved.name, "changed": changed},
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(saved)
    return saved


@router.delete("/saved/{saved_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_saved_search(
    saved_id: int,
    org: Organization = Depends(get_current_org),
    user: User = Depends(get_current_user),
    _human: None = Depends(require_human_principal),
    actor_id: int | None = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    saved = await _get_own_saved_search(db, org, user, saved_id)
    name = saved.name
    await db.delete(saved)
    await record_audit(
        db,
        org.id,
        "saved_search.delete",
        resource_type="saved_search",
        resource_id=saved.id,
        actor_user_id=actor_id,
        metadata={"name": name},
        ip_address=ip_addr,
    )
    await db.commit()
