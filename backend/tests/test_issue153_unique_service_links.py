"""Regression tests for #153: check-then-insert races in the service catalog.

``link_monitor`` and ``create_dependency`` both probe for an existing row
(``ServiceMonitor`` pair / ``ServiceDependency`` pair) and only then INSERT —
with **no unique constraint behind either probe** (unlike #150's
``uq_monitor_dependencies_pair``, whose missing catch produced a 500; here
nothing rejects anything). Two concurrent creates of the same pair both pass
the probe and both commit, silently persisting a duplicate row the API's own
409 promises cannot exist. Opposite-edge creates (A→B and B→A) are a second
race: distinct pairs the constraint cannot catch, and both racers can pass
the cycle probe before either commits — persisting the cycle the API
documents as a 422.

The fix (mirroring #150's savepoint pattern and #78's lock/re-check pattern):

* ``uq_service_monitors_pair`` / ``uq_service_dependencies_pair`` unique
  constraints (migration 0060) are the real gate;
* both INSERTs run inside a SAVEPOINT (``db.begin_nested()``), so a
  collision rolls back only the losing insert; the loser re-reads the pair
  and returns the documented 409 — an unattributable collision is re-raised
  to stay visible, never masked as a clean 409;
* ``create_dependency`` locks both endpoint service rows (ordered by id)
  for the transaction's lifetime and re-runs the cycle walk after the
  flush, so the second racer of an opposite-edge pair rejects with the
  documented 422 instead of committing the cycle.

SQLite serializes writes (tests/conftest.py forces in-memory SQLite), so a
"two concurrent creates race" test would pass at the unfixed head and prove
nothing. These tests instead FORCE each window the way #150's and #151's
tests do: the winner's row is committed up front and the endpoint's probe is
blinded to miss it (wrapping ``session.scalar`` on the request's own DB
session via a ``get_db`` override, keyed to the target entity so the
auth/membership lookups run for real), and for the cycle race the pre-insert
walk is blinded via ``_reaches_via_dependencies`` while the post-flush
re-check walks the real graph. Every assertion below fails at the unfixed
head (no constraint → duplicates commit as 201s; no re-check → the cycle
persists).
"""
import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.schema import UniqueConstraint

from app.api.v1 import services as services_module
from app.core.database import AsyncSessionLocal, get_db
from app.main import app
from app.models import AuditLog, Service, ServiceDependency, ServiceMonitor

# Sentinel: this blinding position runs for real (no canned result).
_REAL = object()


def _blind_entity_scalar(session, entity, rules, monkeypatch) -> None:
    """Wrap ``session.scalar`` so selects of ``entity`` return canned values.

    ``rules`` is a list of canned results indexed by the 1-based call count
    for statements selecting the ``entity`` (``_REAL`` entries and positions
    past the end run for real). This simulates the race window: the
    endpoint's existence probe misses the row a concurrent winner has
    already committed, while the fix's post-collision re-read (a later
    call) sees the committed truth. Every other lookup — including the auth
    membership read — runs for real. Mirrors #150's
    ``_blind_monitor_dependency_scalar``.
    """
    real_scalar = session.scalar
    counts = {"n": 0}

    async def blinded(statement, *args, **kwargs):
        entities = {
            d.get("entity")
            for d in getattr(statement, "column_descriptions", None) or []
        }
        if entity in entities:
            idx = counts["n"]
            counts["n"] = idx + 1
            if idx < len(rules):
                rule = rules[idx]
                if rule is not _REAL:
                    return rule
        return await real_scalar(statement, *args, **kwargs)

    monkeypatch.setattr(session, "scalar", blinded)


@pytest_asyncio.fixture
async def race_db(client, monkeypatch):
    """Install a ``get_db`` override whose session's ``scalar`` is blinded
    for ``entity`` selects.

    Call ``install(entity, rules)`` immediately before the raced request so
    only that request (and any later one) sees the blinded session; the
    override is removed on teardown.
    """

    def install(entity, rules):
        async def overridden_get_db():
            async with AsyncSessionLocal() as session:
                _blind_entity_scalar(session, entity, rules, monkeypatch)
                yield session

        app.dependency_overrides[get_db] = overridden_get_db

    yield install
    app.dependency_overrides.pop(get_db, None)


# --- Helpers ---------------------------------------------------------------------
async def _create_services(auth_client, names: list[str]) -> list[int]:
    """Create services via the API and return their ids."""
    ids = []
    for name in names:
        resp = await auth_client.post("/api/v1/services", json={"name": name})
        assert resp.status_code == 201, resp.text
        ids.append(resp.json()["id"])
    return ids


async def _create_monitor(auth_client, name: str) -> int:
    resp = await auth_client.post(
        "/api/v1/monitors",
        json={"name": name, "url": f"https://{name.lower()}.test.io/health"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def _org_id_of_service(service_id: int) -> int:
    async with AsyncSessionLocal() as s:
        org_id = await s.scalar(
            select(Service.org_id).where(Service.id == service_id)
        )
    assert org_id is not None
    return org_id


async def _commit_winner_link(service_id: int, monitor_id: int) -> None:
    """The concurrent winner's committed link — exactly what a competitor
    would have committed by the time our INSERT lands."""
    async with AsyncSessionLocal() as s:
        s.add(ServiceMonitor(service_id=service_id, monitor_id=monitor_id))
        await s.commit()


async def _commit_winner_edge(org_id: int, service_id: int, depends_on: int) -> None:
    """The concurrent winner's committed dependency edge."""
    async with AsyncSessionLocal() as s:
        s.add(
            ServiceDependency(
                org_id=org_id,
                service_id=service_id,
                depends_on_service_id=depends_on,
            )
        )
        await s.commit()


async def _link_count(service_id: int, monitor_id: int) -> int:
    async with AsyncSessionLocal() as s:
        return await s.scalar(
            select(func.count(ServiceMonitor.id)).where(
                ServiceMonitor.service_id == service_id,
                ServiceMonitor.monitor_id == monitor_id,
            )
        )


async def _edge_count(service_id: int, depends_on: int) -> int:
    async with AsyncSessionLocal() as s:
        return await s.scalar(
            select(func.count(ServiceDependency.id)).where(
                ServiceDependency.service_id == service_id,
                ServiceDependency.depends_on_service_id == depends_on,
            )
        )


async def _audit_count(action: str, service_id: int) -> int:
    async with AsyncSessionLocal() as s:
        return await s.scalar(
            select(func.count(AuditLog.id)).where(
                AuditLog.action == action,
                AuditLog.resource_id == str(service_id),
            )
        )


# ---------------------------------------------------------------------------
# the constraints themselves (fail at the unfixed head: no __table_args__)
# ---------------------------------------------------------------------------


def test_service_monitor_declares_pair_constraint() -> None:
    """The link table carries the unique pair the handler's 409 translation
    depends on (#153)."""
    uniques = [
        c for c in ServiceMonitor.__table__.constraints
        if isinstance(c, UniqueConstraint)
    ]
    assert [(c.name, sorted(col.name for col in c.columns)) for c in uniques] == [
        ("uq_service_monitors_pair", ["monitor_id", "service_id"])
    ]


def test_service_dependency_declares_pair_constraint() -> None:
    """The edge table carries the unique pair the handler's 409 translation
    depends on (#153)."""
    uniques = [
        c for c in ServiceDependency.__table__.constraints
        if isinstance(c, UniqueConstraint)
    ]
    assert [
        (c.name, sorted(col.name for col in c.columns)) for c in uniques
    ] == [("uq_service_dependencies_pair", ["depends_on_service_id", "service_id"])]


async def test_direct_duplicate_link_insert_raises(auth_client) -> None:
    """The constraint is enforced at the database level, not only in the
    handler: a raw duplicate INSERT fails (the backstop every race path
    relies on)."""
    service_id = (await _create_services(auth_client, ["Direct Link 153"]))[0]
    monitor_id = await _create_monitor(auth_client, "direct-link-153")
    await _commit_winner_link(service_id, monitor_id)

    async with AsyncSessionLocal() as s:
        s.add(ServiceMonitor(service_id=service_id, monitor_id=monitor_id))
        with pytest.raises(IntegrityError):
            await s.commit()


async def test_direct_duplicate_dependency_insert_raises(auth_client) -> None:
    service_id, target_id = await _create_services(
        auth_client, ["Direct Edge 153", "Direct Edge 153 Target"]
    )
    org_id = await _org_id_of_service(service_id)
    await _commit_winner_edge(org_id, service_id, target_id)

    async with AsyncSessionLocal() as s:
        s.add(
            ServiceDependency(
                org_id=org_id,
                service_id=service_id,
                depends_on_service_id=target_id,
            )
        )
        with pytest.raises(IntegrityError):
            await s.commit()


# ---------------------------------------------------------------------------
# the duplicate-create race: probe blinded, constraint is the real gate
# ---------------------------------------------------------------------------


async def test_raced_duplicate_link_returns_409(auth_client, race_db) -> None:
    """The loser of a concurrent duplicate-link create returns the documented
    409 — not a second committed row.

    Simulated winner: the ``(service, monitor)`` link row is committed before
    the request; the endpoint's existence probe is blinded to miss it, so the
    INSERT genuinely collides on ``uq_service_monitors_pair``. The fix's
    post-collision re-read runs for real and finds the winner. At the
    unfixed head there is no constraint: the twin row commits as a 201.
    """
    service_id = (await _create_services(auth_client, ["Race Link 153"]))[0]
    monitor_id = await _create_monitor(auth_client, "race-link-153")
    await _commit_winner_link(service_id, monitor_id)

    # Blind the endpoint's existence probe; the fix's re-read (2nd
    # ServiceMonitor lookup) runs for real and finds the winner.
    race_db(ServiceMonitor, [None])

    resp = await auth_client.post(
        f"/api/v1/services/{service_id}/monitors/{monitor_id}"
    )

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == "Monitor already linked to this service"

    # The loser committed nothing of its own: exactly one link row (the
    # winner's — no twin), and no audit row for the losing link.
    assert await _link_count(service_id, monitor_id) == 1
    assert await _audit_count("service.monitor.link", service_id) == 0


async def test_raced_duplicate_dependency_returns_409(auth_client, race_db) -> None:
    """The loser of a concurrent duplicate-edge create returns the documented
    409. Same simulation as the link race, on ``ServiceDependency``.

    Note the call order the rules index assumes: the row lock and the
    auth/membership lookups select other entities and run for real; the
    cycle walk goes through ``db.scalars`` (never blinded); the 1st
    ``ServiceDependency`` scalar select is the handler's probe (blinded to
    miss the winner), the 2nd is the fix's re-read (real, finds the winner).
    At the unfixed head there is no constraint: the twin edge commits 201.
    """
    service_id, target_id = await _create_services(
        auth_client, ["Race Edge 153", "Race Edge 153 Target"]
    )
    org_id = await _org_id_of_service(service_id)
    await _commit_winner_edge(org_id, service_id, target_id)

    race_db(ServiceDependency, [None])

    resp = await auth_client.post(
        f"/api/v1/services/{service_id}/dependencies",
        json={"depends_on_service_id": target_id},
    )

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == "Dependency already exists"

    assert await _edge_count(service_id, target_id) == 1
    assert await _audit_count("service.dependency.create", service_id) == 0


async def test_unattributable_link_collision_propagates(
    auth_client, race_db
) -> None:
    """A collision the post-collision re-read cannot attribute (the re-read
    is blinded too) is a genuine integrity failure and must stay visible —
    not be swallowed as a clean 409. Pins the re-raise branch so a
    blanket-409 "fix" fails it (mirrors #150's non-race test).

    At the unfixed head this test also fails — but in the other direction:
    with no constraint there is no collision at all and the twin commits as
    a 201, so ``pytest.raises`` never fires.
    """
    service_id = (await _create_services(auth_client, ["Unattr Link 153"]))[0]
    monitor_id = await _create_monitor(auth_client, "unattr-link-153")
    await _commit_winner_link(service_id, monitor_id)

    # Blind the probe AND the fix's re-read: the collision cannot be
    # attributed, so it must propagate.
    race_db(ServiceMonitor, [None, None])

    with pytest.raises(IntegrityError):
        await auth_client.post(
            f"/api/v1/services/{service_id}/monitors/{monitor_id}"
        )

    assert await _link_count(service_id, monitor_id) == 1
    assert await _audit_count("service.monitor.link", service_id) == 0


async def test_unattributable_dependency_collision_propagates(
    auth_client, race_db
) -> None:
    service_id, target_id = await _create_services(
        auth_client, ["Unattr Edge 153", "Unattr Edge 153 Target"]
    )
    org_id = await _org_id_of_service(service_id)
    await _commit_winner_edge(org_id, service_id, target_id)

    race_db(ServiceDependency, [None, None])

    with pytest.raises(IntegrityError):
        await auth_client.post(
            f"/api/v1/services/{service_id}/dependencies",
            json={"depends_on_service_id": target_id},
        )

    assert await _edge_count(service_id, target_id) == 1
    assert await _audit_count("service.dependency.create", service_id) == 0


# ---------------------------------------------------------------------------
# the opposite-edge cycle race: lock + post-flush re-check
# ---------------------------------------------------------------------------


async def test_raced_opposite_edge_rejected_by_cycle_recheck(
    auth_client, monkeypatch
) -> None:
    """Two concurrent creates of OPPOSITE edges (A→B and B→A) are distinct
    pairs — the unique constraint cannot catch them — and both racers can
    pass the cycle probe before either commits, persisting the cycle the
    API documents as a 422 (#153).

    Simulated race: the competitor's A→B edge is committed before our
    request, but our first (pre-insert) cycle walk is blinded to miss it —
    exactly the window a concurrent creator exploits. The fix's post-flush
    re-check walks the real graph (A does reach B through the committed
    competitor edge) and rejects the B→A insert with the documented 422,
    rolling the staged edge back. At the unfixed head the cycle persists:
    the insert commits as a 201 with both edges stored.
    """
    a_id, b_id = await _create_services(auth_client, ["Cycle 153 A", "Cycle 153 B"])
    org_id = await _org_id_of_service(a_id)
    await _commit_winner_edge(org_id, a_id, b_id)

    real_walk = services_module._reaches_via_dependencies
    calls: list[tuple[int, int]] = []

    async def blind_first_walk(db, org_id_, start_id, goal_id):
        calls.append((start_id, goal_id))
        if len(calls) == 1:
            # Pre-insert walk: the competitor's edge is not (yet) visible —
            # the isolation window both racers exploited.
            return False
        # The fix's post-flush re-check walks the real graph.
        return await real_walk(db, org_id_, start_id, goal_id)

    monkeypatch.setattr(
        services_module, "_reaches_via_dependencies", blind_first_walk
    )

    resp = await auth_client.post(
        f"/api/v1/services/{b_id}/dependencies",
        json={"depends_on_service_id": a_id},
    )

    assert resp.status_code == 422, resp.text
    assert resp.json()["detail"] == "This dependency would create a cycle"
    # The pre-insert probe AND the post-flush re-check both ran.
    assert len(calls) == 2, calls
    # Only the competitor's committed edge remains; the racer's rolled back.
    assert await _edge_count(a_id, b_id) == 1
    assert await _edge_count(b_id, a_id) == 0
    assert await _audit_count("service.dependency.create", b_id) == 0
