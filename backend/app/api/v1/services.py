"""Service catalog & dependency graph (V7.2).

``/api/v1/services`` — org-scoped CRUD for the service catalog: services
carry a tier (``tier1``/``tier2``/``tier3``), an optional owner email,
repo URL and description. Slugs follow the monitor-groups convention
(V6.2): derived from the name when omitted, unique per org — enforced by
the ``uq_services_org_slug`` constraint (migration 0059) with the API
layer translating violations into 409s.

Two relationship kinds hang off a service:

* **monitor links** (``service_monitors``) — POST/DELETE
  ``/services/{id}/monitors/{monitor_id}``. A service's computed health
  is the worst ``last_status`` among its *active* linked monitors
  (``down`` > ``degraded`` > ``up``; no signal reads as ``unknown``).
  One row per (service, monitor) pair — ``uq_service_monitors_pair``
  (migration 0060).
* **dependency edges** (``service_dependencies``) — POST
  ``/services/{id}/dependencies`` (self-dependencies and cycles rejected
  with 422, duplicates with 409) and DELETE
  ``/services/{id}/dependencies/{dep_id}``. One row per
  (service, depends_on_service) pair — ``uq_service_dependencies_pair``
  (migration 0060). The duplicate probe and the cycle walk are both
  check-then-act, so concurrent creates are race-guarded (#153): the
  constraints back the duplicate 409s (savepoint translation, #150's
  pattern), and opposite-edge creates are serialized with a row lock on
  both endpoint services plus a post-flush cycle re-check.

``GET /services/graph`` returns every node with its computed health, all
edges, and — per unhealthy node — the transitive downstream services its
failure would impact.

SQLite (tests) does not enforce FK ``ON DELETE CASCADE``, so deleting a
service explicitly removes its monitor links and dependency edges (as
either endpoint) first — the runbook precedent from V7.1.
"""
import re

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.models import (
    Monitor,
    Organization,
    Service,
    ServiceDependency,
    ServiceMonitor,
)
from app.schemas import (
    ServiceCreateRequest,
    ServiceDependencyCreateRequest,
    ServiceDependencyRead,
    ServiceGraphEdge,
    ServiceGraphNode,
    ServiceGraphResponse,
    ServiceHealth,
    ServiceMonitorRead,
    ServicePatchRequest,
    ServiceRead,
)

router = APIRouter(prefix="/services", tags=["services"])


class _CycleRaceDetected(Exception):
    """Internal signal: ``create_dependency``'s post-flush cycle re-check
    caught a competitor's committed opposite edge.

    Raised INSIDE the savepoint context manager so its ``__exit__`` rolls
    the staged edge back (``ROLLBACK TO SAVEPOINT``) before the signal is
    converted to the documented 422. A root-level ``session.rollback()``
    after a RELEASEd savepoint is a silent no-op on the SQLite test engine
    (the SAVEPOINT opens SQLite's transaction outside pysqlite's implicit
    transaction bookkeeping, so the Session never issues the DBAPI
    rollback), which would leave the cycle persisted — verified empirically
    while writing #153's regression tests.
    """

# Same slug rules as monitor groups (V6.2) and runbooks (V7.1).
_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

# ``last_status`` values that count as a health signal.
_HEALTH_SIGNALS = ("up", "degraded", "down")


def _slugify(name: str) -> str:
    """Derive a slug from a service name ('Checkout API!' → 'checkout-api')."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


async def _slug_taken(
    db: AsyncSession, org: Organization, slug: str, *, exclude_id: int | None = None
) -> bool:
    query = select(Service.id).where(Service.org_id == org.id, Service.slug == slug)
    if exclude_id is not None:
        query = query.where(Service.id != exclude_id)
    return (await db.scalars(query)).first() is not None


async def _get_org_service(
    db: AsyncSession, org: Organization, service_id: int
) -> Service:
    service = await db.get(Service, service_id)
    if service is None or service.org_id != org.id:
        raise HTTPException(status_code=404, detail="Service not found")
    return service


async def _get_org_monitor(
    db: AsyncSession, org: Organization, monitor_id: int
) -> Monitor:
    monitor = await db.get(Monitor, monitor_id)
    if monitor is None or monitor.org_id != org.id:
        raise HTTPException(status_code=404, detail="Monitor not found")
    return monitor


def _aggregate_health(monitors: list[Monitor]) -> str:
    """Worst ``last_status`` among the *active* monitors: down > degraded >
    up. No linked monitors — or none ever checked — reads as ``unknown``.
    """
    signals = [
        m.last_status
        for m in monitors
        if m.is_active and m.last_status in _HEALTH_SIGNALS
    ]
    if not signals:
        return "unknown"
    if "down" in signals:
        return "down"
    if "degraded" in signals:
        return "degraded"
    return "up"


def _monitor_read(monitor: Monitor) -> ServiceMonitorRead:
    return ServiceMonitorRead(
        id=monitor.id,
        name=monitor.name,
        url=monitor.url,
        is_active=monitor.is_active,
        last_status=monitor.last_status,
        last_checked_at=monitor.last_checked_at,
    )


async def _monitors_by_service(
    db: AsyncSession, service_ids: list[int]
) -> dict[int, list[Monitor]]:
    """Linked monitors per service id (sorted by monitor id).

    Link rows whose monitor no longer exists are skipped defensively —
    SQLite (tests) does not enforce the FK.
    """
    result: dict[int, list[Monitor]] = {sid: [] for sid in service_ids}
    if not service_ids:
        return result
    links = (
        await db.execute(
            select(ServiceMonitor.service_id, ServiceMonitor.monitor_id).where(
                ServiceMonitor.service_id.in_(service_ids)
            )
        )
    ).all()
    monitor_ids = [monitor_id for _, monitor_id in links]
    monitors: dict[int, Monitor] = {}
    if monitor_ids:
        rows = (
            await db.scalars(
                select(Monitor).where(Monitor.id.in_(monitor_ids))
            )
        ).all()
        monitors = {m.id: m for m in rows}
    for service_id, monitor_id in links:
        monitor = monitors.get(monitor_id)
        if monitor is not None:
            result[service_id].append(monitor)
    for monitors_list in result.values():
        monitors_list.sort(key=lambda m: m.id)
    return result


async def _reaches_via_dependencies(
    db: AsyncSession, org_id: int, start_id: int, goal_id: int
) -> bool:
    """True when ``start_id`` depends (transitively) on ``goal_id``.

    Walks the ``depends_on`` edges breadth-first. Adding an edge
    S → D would close a cycle exactly when D already reaches S.
    """
    visited: set[int] = set()
    frontier = [start_id]
    while frontier:
        current = frontier.pop()
        if current == goal_id:
            return True
        if current in visited:
            continue
        visited.add(current)
        nexts = (
            await db.scalars(
                select(ServiceDependency.depends_on_service_id).where(
                    ServiceDependency.org_id == org_id,
                    ServiceDependency.service_id == current,
                )
            )
        ).all()
        frontier.extend(nexts)
    return False


def _reverse_adjacency(edges: list[ServiceDependency]) -> dict[int, list[int]]:
    """``dependents[x]`` = services that (directly) depend on ``x``."""
    dependents: dict[int, list[int]] = {}
    for edge in edges:
        dependents.setdefault(edge.depends_on_service_id, []).append(edge.service_id)
    return dependents


def _collect_dependents(
    dependents: dict[int, list[int]], root_id: int
) -> set[int]:
    """Transitive dependents of ``root_id`` (BFS over the reverse graph)."""
    seen: set[int] = set()
    frontier = [root_id]
    while frontier:
        current = frontier.pop()
        for dependent in dependents.get(current, []):
            if dependent not in seen:
                seen.add(dependent)
                frontier.append(dependent)
    return seen


# --- Service CRUD -------------------------------------------------------------------
@router.get("", response_model=list[ServiceRead])
async def list_services(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[Service]:
    query = (
        select(Service)
        .where(Service.org_id == org.id)
        .order_by(Service.tier, Service.name, Service.id)
    )
    return list((await db.scalars(query)).all())


@router.post("", response_model=ServiceRead, status_code=status.HTTP_201_CREATED)
async def create_service(
    body: ServiceCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> Service:
    slug = body.slug or _slugify(body.name)
    if not slug or not _SLUG_RE.match(slug):
        raise HTTPException(
            status_code=422,
            detail="Could not derive a slug from the name — provide one explicitly",
        )
    if await _slug_taken(db, org, slug):
        raise HTTPException(status_code=409, detail="Slug already in use")

    service = Service(
        org_id=org.id,
        name=body.name,
        slug=slug,
        tier=body.tier,
        owner_email=body.owner_email,
        repo_url=body.repo_url,
        description=body.description,
    )
    db.add(service)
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
            select(Service.id).where(Service.org_id == org_id, Service.slug == slug)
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
        "service.create",
        resource_type="service",
        resource_id=service.id,
        actor_user_id=actor_id,
        metadata={"name": service.name, "slug": slug, "tier": service.tier},
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(service)
    return service


# Declared before /{service_id} so "graph" is not parsed as an int id.
@router.get("/graph", response_model=ServiceGraphResponse)
async def get_service_graph(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> ServiceGraphResponse:
    """All services with computed health, dependency edges, and impact.

    ``impacted_services`` on a node lists the transitive dependents
    affected *right now* — non-empty only while the node is down or
    degraded.
    """
    services = list(
        (
            await db.scalars(
                select(Service)
                .where(Service.org_id == org.id)
                .order_by(Service.tier, Service.name, Service.id)
            )
        ).all()
    )
    service_ids = [s.id for s in services]
    monitors_by_service = await _monitors_by_service(db, service_ids)
    edges = list(
        (
            await db.scalars(
                select(ServiceDependency)
                .where(ServiceDependency.org_id == org.id)
                .order_by(ServiceDependency.id)
            )
        ).all()
    )

    dependencies: dict[int, list[int]] = {}
    for edge in edges:
        dependencies.setdefault(edge.service_id, []).append(
            edge.depends_on_service_id
        )
    dependents = _reverse_adjacency(edges)
    unhealthy = {
        s.id
        for s in services
        if _aggregate_health(monitors_by_service.get(s.id, []))
        in ("down", "degraded")
    }
    impacted_by_node = {
        uid: sorted(_collect_dependents(dependents, uid)) for uid in unhealthy
    }

    nodes = [
        ServiceGraphNode(
            id=service.id,
            name=service.name,
            slug=service.slug,
            tier=service.tier,
            health=ServiceHealth(
                status=_aggregate_health(monitors_by_service.get(service.id, [])),
                monitors=[
                    _monitor_read(m) for m in monitors_by_service.get(service.id, [])
                ],
            ),
            dependencies=dependencies.get(service.id, []),
            dependents=dependents.get(service.id, []),
            impacted_services=impacted_by_node.get(service.id, []),
        )
        for service in services
    ]
    return ServiceGraphResponse(
        nodes=nodes,
        edges=[
            ServiceGraphEdge(
                id=edge.id,
                service_id=edge.service_id,
                depends_on_service_id=edge.depends_on_service_id,
                relationship_type=edge.relationship_type,
            )
            for edge in edges
        ],
    )


@router.get("/{service_id}", response_model=ServiceRead)
async def get_service(
    service_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> Service:
    return await _get_org_service(db, org, service_id)


@router.patch("/{service_id}", response_model=ServiceRead)
async def update_service(
    service_id: int,
    body: ServicePatchRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> Service:
    service = await _get_org_service(db, org, service_id)
    updates = body.model_dump(exclude_unset=True)
    # name / slug / tier are NOT NULL — the schema rejects explicit nulls
    # (owner_email / repo_url / description are the clearable fields).
    if "slug" in updates and await _slug_taken(
        db, org, updates["slug"], exclude_id=service.id
    ):
        raise HTTPException(status_code=409, detail="Slug already in use")
    for field, value in updates.items():
        setattr(service, field, value)
    await record_audit(
        db,
        org.id,
        "service.update",
        resource_type="service",
        resource_id=service.id,
        actor_user_id=actor_id,
        metadata={"name": service.name, "changed": sorted(updates)},
        ip_address=ip_addr,
    )
    # Same race as create: renaming onto a slug that was concurrently taken
    # surfaces here as the unique-constraint violation (migration 0059).
    # ``org_id`` is captured before the try and the re-probe excludes the
    # path-param ``service_id`` — ``rollback()`` expires ORM instances, so
    # ``service`` must not be touched afterwards.
    org_id = org.id
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        contested = updates.get("slug")
        if contested:
            winner = await db.scalar(
                select(Service.id).where(
                    Service.org_id == org_id,
                    Service.slug == contested,
                    Service.id != service_id,
                )
            )
            if winner is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Slug already in use",
                ) from None
        # Not a slug race — a genuine integrity failure stays visible.
        raise
    await db.refresh(service)
    return service


@router.delete("/{service_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_service(
    service_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    service = await _get_org_service(db, org, service_id)
    service_name = service.name
    # SQLite (tests) does not enforce FK ON DELETE CASCADE — drop the
    # monitor links and dependency edges (as either endpoint) explicitly
    # first (runbook precedent, V7.1).
    await db.execute(
        delete(ServiceMonitor).where(ServiceMonitor.service_id == service.id)
    )
    await db.execute(
        delete(ServiceDependency).where(
            ServiceDependency.org_id == org.id,
            (
                ServiceDependency.service_id == service.id
            )
            | (ServiceDependency.depends_on_service_id == service.id),
        )
    )
    await db.delete(service)
    await record_audit(
        db,
        org.id,
        "service.delete",
        resource_type="service",
        resource_id=service.id,
        actor_user_id=actor_id,
        metadata={"name": service_name},
        ip_address=ip_addr,
    )
    await db.commit()


# --- Monitor links -------------------------------------------------------------------
@router.post(
    "/{service_id}/monitors/{monitor_id}",
    response_model=ServiceMonitorRead,
    status_code=status.HTTP_201_CREATED,
)
async def link_monitor(
    service_id: int,
    monitor_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> ServiceMonitorRead:
    """Link one of the org's monitors to a service (409 if already on).

    Concurrent duplicate links are race-safe (#153): the probe below is
    check-then-act, so the INSERT runs inside a SAVEPOINT (mirroring
    #150's dependency-create fix) and collides on
    ``uq_service_monitors_pair`` (migration 0060) — the loser rolls back
    only its own insert, re-reads the pair, and returns the same 409 a
    sequential second link gets, never an unhandled IntegrityError 500 and
    never a silently committed twin row.
    """
    service = await _get_org_service(db, org, service_id)
    monitor = await _get_org_monitor(db, org, monitor_id)
    existing = await db.scalar(
        select(ServiceMonitor.id).where(
            ServiceMonitor.service_id == service.id,
            ServiceMonitor.monitor_id == monitor.id,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=409, detail="Monitor already linked to this service"
        )
    # The probe above is check-then-act (#153): two concurrent POSTs for
    # the same pair can each observe "no row" and both INSERT. The unique
    # constraint (migration 0060) is the real gate — the INSERT runs inside
    # a SAVEPOINT so a collision rolls back only the losing insert; the
    # loser then re-reads the pair and returns the documented 409. A
    # collision the re-read cannot attribute is re-raised to stay visible,
    # never masked as a clean 409.
    try:
        async with db.begin_nested():
            db.add(ServiceMonitor(service_id=service.id, monitor_id=monitor.id))
            await db.flush()
    except IntegrityError:
        winner = await db.scalar(
            select(ServiceMonitor.id).where(
                ServiceMonitor.service_id == service.id,
                ServiceMonitor.monitor_id == monitor.id,
            )
        )
        if winner is not None:
            raise HTTPException(
                status_code=409,
                detail="Monitor already linked to this service",
            ) from None
        raise
    await record_audit(
        db,
        org.id,
        "service.monitor.link",
        resource_type="service",
        resource_id=service.id,
        actor_user_id=actor_id,
        metadata={"monitor_id": monitor.id, "monitor": monitor.name},
        ip_address=ip_addr,
    )
    await db.commit()
    return _monitor_read(monitor)


@router.delete(
    "/{service_id}/monitors/{monitor_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def unlink_monitor(
    service_id: int,
    monitor_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    service = await _get_org_service(db, org, service_id)
    link = await db.scalar(
        select(ServiceMonitor).where(
            ServiceMonitor.service_id == service.id,
            ServiceMonitor.monitor_id == monitor_id,
        )
    )
    if link is None:
        raise HTTPException(
            status_code=404, detail="Monitor is not linked to this service"
        )
    await db.delete(link)
    await record_audit(
        db,
        org.id,
        "service.monitor.unlink",
        resource_type="service",
        resource_id=service.id,
        actor_user_id=actor_id,
        metadata={"monitor_id": monitor_id},
        ip_address=ip_addr,
    )
    await db.commit()


# --- Dependency edges -------------------------------------------------------------------
@router.post(
    "/{service_id}/dependencies",
    response_model=ServiceDependencyRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_dependency(
    service_id: int,
    body: ServiceDependencyCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> ServiceDependencyRead:
    """Record that ``service_id`` depends on ``body.depends_on_service_id``.

    Self-dependencies and edges that would close a cycle are rejected
    with 422; duplicate edges with 409.

    Concurrent creates are race-safe (#153): both endpoint service rows
    are locked (ordered by id) for the lifetime of the transaction, so two
    opposite-edge creates (A→B and B→A) serialize — the second racer's
    cycle probe and the post-flush re-check below run only after the first
    racer commits, and the cycle is rejected with the documented 422.
    Duplicate same-edge creates collide on ``uq_service_dependencies_pair``
    (migration 0060) inside a SAVEPOINT and translate to the documented
    409 (#150's pattern).
    """
    service = await _get_org_service(db, org, service_id)
    if body.depends_on_service_id == service.id:
        raise HTTPException(
            status_code=422, detail="A service cannot depend on itself"
        )
    target = await db.get(Service, body.depends_on_service_id)
    if target is None or target.org_id != org.id:
        raise HTTPException(status_code=404, detail="Service not found")
    # Issue #153: serialize concurrent edge creates that touch the same
    # services. Two opposite edges (A→B and B→A) are DISTINCT pairs, so
    # the unique constraint below cannot catch them, and both racers can
    # pass the cycle probe before either commits — persisting the cycle
    # this endpoint promises to reject with 422. Locking both endpoint
    # rows (ordered by id, so two racers can never deadlock) makes the
    # second racer's probe/cycle-check run only after the first commits.
    # On SQLite (the test suite's engine) ``FOR UPDATE`` compiles to a
    # plain SELECT (issue #78 precedent); the post-flush cycle re-check
    # below is what catches a late-committed competitor there.
    await db.execute(
        select(Service.id)
        .where(Service.id.in_(sorted((service.id, target.id))))
        .order_by(Service.id)
        .with_for_update()
    )
    existing = await db.scalar(
        select(ServiceDependency.id).where(
            ServiceDependency.service_id == service.id,
            ServiceDependency.depends_on_service_id == target.id,
        )
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="Dependency already exists")
    # Cycle check: the edge S → D is safe only when D cannot already
    # reach S through existing depends_on edges.
    if await _reaches_via_dependencies(db, org.id, target.id, service.id):
        raise HTTPException(
            status_code=422, detail="This dependency would create a cycle"
        )

    edge = ServiceDependency(
        org_id=org.id,
        service_id=service.id,
        depends_on_service_id=target.id,
        relationship_type=body.relationship_type,
    )
    # Race-safe duplicate handling (#153, mirroring #150): the existence
    # probe above is check-then-act, and the unique constraint (migration
    # 0060) is the real gate. The INSERT runs inside a SAVEPOINT so a
    # collision rolls back only the losing insert; the loser re-reads the
    # pair and returns the documented 409. A collision the re-read cannot
    # attribute is re-raised to stay visible, never masked as a clean 409.
    #
    # The cycle re-check (#153 safety net, #78's re-read pattern) runs
    # INSIDE the same savepoint: the walk above read committed edges only,
    # and where ``FOR UPDATE`` is a no-op (SQLite — the test suite's
    # engine) this catches a competitor's opposite edge that committed
    # after the first walk and aborts instead of persisting the cycle.
    # The abort raises :class:`_CycleRaceDetected` through the savepoint
    # context manager so the staged edge is rolled back — a root-level
    # ``session.rollback()`` after a released savepoint is a silent no-op
    # on SQLite (see the sentinel's docstring). The staged edge S→D cannot
    # make D reach S through itself — the walk starts at D's outgoing edges
    # and self-edges are rejected above — so the re-check can only fire on
    # a competitor's commit, never on this request's own staged row. Under
    # real row locks no competitor can commit between the two walks, so
    # there the re-check is a cheap no-op.
    try:
        async with db.begin_nested():
            db.add(edge)
            await db.flush()  # assign the PK so the audit row can reference it
            if await _reaches_via_dependencies(
                db, org.id, target.id, service.id
            ):
                raise _CycleRaceDetected
    except _CycleRaceDetected:
        raise HTTPException(
            status_code=422, detail="This dependency would create a cycle"
        ) from None
    except IntegrityError:
        winner = await db.scalar(
            select(ServiceDependency.id).where(
                ServiceDependency.service_id == service.id,
                ServiceDependency.depends_on_service_id == target.id,
            )
        )
        if winner is not None:
            raise HTTPException(
                status_code=409, detail="Dependency already exists"
            ) from None
        raise
    await record_audit(
        db,
        org.id,
        "service.dependency.create",
        resource_type="service",
        resource_id=service.id,
        actor_user_id=actor_id,
        metadata={
            "dependency_id": edge.id,
            "service": service.name,
            "depends_on": target.name,
            "relationship_type": edge.relationship_type,
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(edge)
    return ServiceDependencyRead(
        id=edge.id,
        service_id=service.id,
        service_name=service.name,
        depends_on_service_id=target.id,
        depends_on_name=target.name,
        relationship_type=edge.relationship_type,
    )


@router.delete(
    "/{service_id}/dependencies/{dep_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_dependency(
    service_id: int,
    dep_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    service = await _get_org_service(db, org, service_id)
    edge = await db.get(ServiceDependency, dep_id)
    if edge is None or edge.service_id != service.id:
        raise HTTPException(status_code=404, detail="Dependency not found")
    metadata = {
        "dependency_id": edge.id,
        "service_id": edge.service_id,
        "depends_on_service_id": edge.depends_on_service_id,
    }
    await db.delete(edge)
    await record_audit(
        db,
        org.id,
        "service.dependency.delete",
        resource_type="service",
        resource_id=service.id,
        actor_user_id=actor_id,
        metadata=metadata,
        ip_address=ip_addr,
    )
    await db.commit()
