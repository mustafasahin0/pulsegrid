"""Monitor-to-monitor dependency edges & the org dependency graph (V12.2).

A directed edge ``monitor_id → depends_on_monitor_id`` means "the first
monitor depends on the second". The worker consults these edges when
opening incidents: a monitor that goes down while an upstream dependency
is already down gets a ``suppressed_by_dependency`` incident with alert,
webhook, subscriber and remediation dispatch skipped (cascade
suppression — see ``app/worker.py``).

RBAC mirrors the monitors endpoints: reads are open to every org member,
mutations are owner/admin-only (``WriterRole``). Everything is strictly
org-isolated — another org's monitor 404s on every endpoint.

Edge contract (same as service dependencies):
- self-dependency → 422
- duplicate edge → 409
- edge closing a cycle → 422
- monitor outside the org → 404

``DELETE`` targets a single edge via the ``depends_on_monitor_id`` query
parameter (the route shape stays ``/monitors/{id}/dependencies``).
"""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.models import Monitor, MonitorDependency, Organization
from app.schemas import (
    MonitorDependencyCreateRequest,
    MonitorDependencyEdge,
    MonitorDependencyGraph,
    MonitorDependencyGraphNode,
    MonitorDependencyList,
    MonitorDependencyRead,
)

# Two path shapes (/monitors/... and /monitor-dependencies/...), so the
# router carries no prefix — same tags group, explicit full paths.
router = APIRouter(tags=["monitor-dependencies"])


async def _get_org_monitor(
    db: AsyncSession, org: Organization, monitor_id: int
) -> Monitor:
    monitor = await db.get(Monitor, monitor_id)
    if monitor is None or monitor.org_id != org.id:
        raise HTTPException(status_code=404, detail="Monitor not found")
    return monitor


async def _reaches_via_monitor_dependencies(
    db: AsyncSession, org_id: int, start_id: int, goal_id: int
) -> bool:
    """True when ``start_id`` depends (transitively) on ``goal_id``.

    Walks the ``depends_on`` edges breadth-first. Adding an edge
    M → D would close a cycle exactly when D already reaches M.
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
                select(MonitorDependency.depends_on_monitor_id).where(
                    MonitorDependency.org_id == org_id,
                    MonitorDependency.monitor_id == current,
                )
            )
        ).all()
        frontier.extend(nexts)
    return False


async def _edge_reads(
    db: AsyncSession, org_id: int, edges: list[MonitorDependency]
) -> list[MonitorDependencyRead]:
    """Resolve both endpoints' names/statuses for a batch of edges.

    One query for every referenced monitor (no N+1). ``depends_on_
    monitor_status`` is the depended-on monitor's ``last_status`` — the
    cascade-suppression signal the worker uses.
    """
    if not edges:
        return []
    ids = {e.monitor_id for e in edges} | {e.depends_on_monitor_id for e in edges}
    rows = (
        await db.scalars(
            select(Monitor).where(Monitor.id.in_(ids), Monitor.org_id == org_id)
        )
    ).all()
    by_id = {m.id: m for m in rows}
    reads = []
    for edge in edges:
        dependent = by_id.get(edge.monitor_id)
        target = by_id.get(edge.depends_on_monitor_id)
        reads.append(
            MonitorDependencyRead(
                id=edge.id,
                monitor_id=edge.monitor_id,
                monitor_name=dependent.name if dependent else "?",
                depends_on_monitor_id=edge.depends_on_monitor_id,
                depends_on_monitor_name=target.name if target else "?",
                depends_on_monitor_status=target.last_status if target else None,
                created_at=edge.created_at,
            )
        )
    reads.sort(key=lambda r: r.id)
    return reads


@router.get(
    "/monitors/{monitor_id}/dependencies",
    response_model=MonitorDependencyList,
)
async def list_monitor_dependencies(
    monitor_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> MonitorDependencyList:
    """Both directions for one monitor: ``depends_on`` (upstream) and
    ``used_by`` (downstream), each edge enriched with names + the
    depended-on monitor's current status.
    """
    monitor = await _get_org_monitor(db, org, monitor_id)
    upstream = list(
        (
            await db.scalars(
                select(MonitorDependency)
                .where(
                    MonitorDependency.org_id == org.id,
                    MonitorDependency.monitor_id == monitor.id,
                )
                .order_by(MonitorDependency.id)
            )
        ).all()
    )
    downstream = list(
        (
            await db.scalars(
                select(MonitorDependency)
                .where(
                    MonitorDependency.org_id == org.id,
                    MonitorDependency.depends_on_monitor_id == monitor.id,
                )
                .order_by(MonitorDependency.id)
            )
        ).all()
    )
    return MonitorDependencyList(
        depends_on=await _edge_reads(db, org.id, upstream),
        used_by=await _edge_reads(db, org.id, downstream),
    )


@router.post(
    "/monitors/{monitor_id}/dependencies",
    response_model=MonitorDependencyRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_monitor_dependency(
    monitor_id: int,
    body: MonitorDependencyCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> MonitorDependencyRead:
    """Record that ``monitor_id`` depends on ``body.depends_on_monitor_id``.

    Self-dependencies and edges that would close a cycle are rejected
    with 422; duplicate edges with 409; a target monitor outside the org
    with 404.

    Concurrent duplicate creates are race-safe (#150): the INSERT runs
    inside a SAVEPOINT, so the loser of a check-then-insert race collides
    on ``uq_monitor_dependencies_pair``, rolls back only its own insert,
    and returns the same 409 a sequential second create gets — never an
    unhandled IntegrityError 500.
    """
    monitor = await _get_org_monitor(db, org, monitor_id)
    if body.depends_on_monitor_id == monitor.id:
        raise HTTPException(
            status_code=422, detail="A monitor cannot depend on itself"
        )
    target = await db.get(Monitor, body.depends_on_monitor_id)
    if target is None or target.org_id != org.id:
        raise HTTPException(status_code=404, detail="Monitor not found")
    existing = await db.scalar(
        select(MonitorDependency.id).where(
            MonitorDependency.monitor_id == monitor.id,
            MonitorDependency.depends_on_monitor_id == target.id,
        )
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="Dependency already exists")
    # Cycle check: the edge M → D is safe only when D cannot already
    # reach M through existing depends_on edges.
    #
    # Residual race (#150, accepted): the probe above and this check both
    # read committed edges only, so two concurrent creates of OPPOSITE
    # edges (A→B and B→A) — distinct pairs, so the unique constraint
    # cannot catch them — can each pass the check and both commit, leaving
    # a cycle the API promises to reject with 422. Closing it fully needs
    # a row lock the SQLite-forced test suite cannot exercise, and #150
    # scopes the must-fix to the duplicate-create 500→409 conversion below;
    # the window is tiny. Documented here per #150's suggested direction.
    if await _reaches_via_monitor_dependencies(db, org.id, target.id, monitor.id):
        raise HTTPException(
            status_code=422, detail="This dependency would create a cycle"
        )

    edge = MonitorDependency(
        org_id=org.id,
        monitor_id=monitor.id,
        depends_on_monitor_id=target.id,
    )
    # Race-safe duplicate handling (#150): the existence probe above is
    # check-then-act — two concurrent creates of the same pair both pass
    # it and both pass the cycle check, and the loser's INSERT then
    # violates uq_monitor_dependencies_pair, which used to escape as an
    # unhandled IntegrityError 500 where a sequential second create
    # returns the documented 409. The INSERT runs inside a SAVEPOINT
    # (mirroring #147's cluster upsert and #149's accept-invite fix), so
    # a collision rolls back only the losing insert; the loser then
    # re-reads the pair and returns the same 409 a sequential duplicate
    # gets. A collision the re-read cannot attribute to the race (the
    # pair row is absent — e.g. a genuine constraint failure from some
    # other flow) is re-raised to stay visible, never masked as a 409.
    try:
        async with db.begin_nested():
            db.add(edge)
            await db.flush()  # assign the PK so the audit row can reference it
    except IntegrityError:
        winner = await db.scalar(
            select(MonitorDependency.id).where(
                MonitorDependency.monitor_id == monitor.id,
                MonitorDependency.depends_on_monitor_id == target.id,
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
        "monitor.dependency.create",
        resource_type="monitor",
        resource_id=monitor.id,
        actor_user_id=actor_id,
        metadata={
            "dependency_id": edge.id,
            "monitor": monitor.name,
            "depends_on": target.name,
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(edge)
    (read,) = await _edge_reads(db, org.id, [edge])
    return read


@router.delete(
    "/monitors/{monitor_id}/dependencies", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_monitor_dependency(
    monitor_id: int,
    depends_on_monitor_id: int = Query(ge=1),
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Remove the edge ``monitor_id → depends_on_monitor_id`` (404 when
    the edge doesn't exist in this org).
    """
    monitor = await _get_org_monitor(db, org, monitor_id)
    edge = await db.scalar(
        select(MonitorDependency).where(
            MonitorDependency.org_id == org.id,
            MonitorDependency.monitor_id == monitor.id,
            MonitorDependency.depends_on_monitor_id == depends_on_monitor_id,
        )
    )
    if edge is None:
        raise HTTPException(status_code=404, detail="Dependency not found")
    await record_audit(
        db,
        org.id,
        "monitor.dependency.delete",
        resource_type="monitor",
        resource_id=monitor.id,
        actor_user_id=actor_id,
        metadata={
            "dependency_id": edge.id,
            "monitor": monitor.name,
            "depends_on_monitor_id": depends_on_monitor_id,
        },
        ip_address=ip_addr,
    )
    await db.delete(edge)
    await db.commit()


@router.get(
    "/monitor-dependencies/graph", response_model=MonitorDependencyGraph
)
async def monitor_dependency_graph(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> MonitorDependencyGraph:
    """Org-wide dependency graph: every monitor referenced by at least
    one edge (with name, current status and paused flag) plus the raw
    directed edges. Monitors with no dependencies are omitted.
    """
    edges = list(
        (
            await db.scalars(
                select(MonitorDependency)
                .where(MonitorDependency.org_id == org.id)
                .order_by(MonitorDependency.id)
            )
        ).all()
    )
    involved = {e.monitor_id for e in edges} | {e.depends_on_monitor_id for e in edges}
    nodes: list[MonitorDependencyGraphNode] = []
    if involved:
        rows = (
            await db.scalars(
                select(Monitor)
                .where(Monitor.id.in_(involved), Monitor.org_id == org.id)
                .order_by(Monitor.id)
            )
        ).all()
        nodes = [
            MonitorDependencyGraphNode(
                id=m.id, name=m.name, last_status=m.last_status, is_active=m.is_active
            )
            for m in rows
        ]
    return MonitorDependencyGraph(
        nodes=nodes,
        edges=[
            MonitorDependencyEdge(
                monitor_id=e.monitor_id,
                depends_on_monitor_id=e.depends_on_monitor_id,
            )
            for e in edges
        ],
    )
