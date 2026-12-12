"""Regression tests for #150: concurrent duplicate monitor-dependency creates.

``create_monitor_dependency`` is check-then-insert: it probes for an
existing ``(monitor, depends_on)`` edge, runs a cycle check, then INSERTs
and commits. Two concurrent creates of the same pair both pass the probe
and the cycle check; the loser's INSERT violates
``uq_monitor_dependencies_pair`` and the ``IntegrityError`` escapes
unhandled — a 500 instead of the 409 a sequential second create returns
(the module documents "duplicate edges with 409" but had no
``IntegrityError`` catch anywhere).

The fix runs the INSERT inside a SAVEPOINT (mirroring #147's cluster
upsert and #149's accept-invite fix), so a collision rolls back only the
losing insert; the loser then re-reads the pair and returns the documented
409. A collision the re-read cannot attribute is re-raised to stay
visible, never masked as a clean 409.

SQLite serializes writes (tests/conftest.py forces in-memory SQLite), so a
"two concurrent creates race" test would pass at the unfixed head and prove
nothing. These tests instead FORCE the conflict the way #147's and #149's
tests do: the winner's edge row is committed up front, and the endpoint's
existence probe is blinded to miss it — exactly the window a concurrent
creator exploits — so the INSERT genuinely collides on the unique constraint
and the handling branches execute. The blinding wraps ``session.scalar`` on
the request's own DB session (via a ``get_db`` dependency override), keyed
to ``MonitorDependency`` selects so the auth/membership lookups run for
real; the collision, the savepoint, and the re-read are all real.
"""
import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core.database import AsyncSessionLocal, get_db
from app.main import app
from app.models import AuditLog, Monitor, MonitorDependency

# Sentinel: this blinding position runs for real (no canned result).
_REAL = object()


def _blind_monitor_dependency_scalar(session, rules, monkeypatch) -> None:
    """Wrap ``session.scalar`` so ``MonitorDependency`` selects return canned
    values.

    ``rules`` is a list of canned results indexed by the 1-based call count
    for statements selecting the ``MonitorDependency`` entity (``_REAL``
    entries and positions past the end run for real). This simulates the
    race window: the endpoint's existence probe misses the edge a concurrent
    winner has already committed, while the fix's post-collision re-read (a
    later call) sees the committed truth. Every other lookup — including
    the auth membership read — runs for real.
    """
    real_scalar = session.scalar
    counts = {"n": 0}

    async def blinded(statement, *args, **kwargs):
        entities = {
            d.get("entity")
            for d in getattr(statement, "column_descriptions", None) or []
        }
        if MonitorDependency in entities:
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
    for ``MonitorDependency`` selects.

    Call ``install(rules)`` immediately before the raced request so only
    that request (and any later one) sees the blinded session; the override
    is removed on teardown.
    """

    def install(rules):
        async def overridden_get_db():
            async with AsyncSessionLocal() as session:
                _blind_monitor_dependency_scalar(session, rules, monkeypatch)
                yield session

        app.dependency_overrides[get_db] = overridden_get_db

    yield install
    app.dependency_overrides.pop(get_db, None)


async def _create_monitors(auth_client, names: list[str]) -> list[int]:
    """Create monitors via the API and return their ids."""
    ids = []
    for name in names:
        resp = await auth_client.post(
            "/api/v1/monitors",
            json={"name": name, "url": f"https://{name.lower()}.test.io/health"},
        )
        assert resp.status_code == 201, resp.text
        ids.append(resp.json()["id"])
    return ids


async def _org_of_monitor(monitor_id: int) -> int:
    async with AsyncSessionLocal() as s:
        org_id = await s.scalar(
            select(Monitor.org_id).where(Monitor.id == monitor_id)
        )
    assert org_id is not None
    return org_id


async def _commit_winner_edge(org_id: int, monitor_id: int, depends_on: int) -> None:
    """The concurrent winner's committed edge — exactly what a competitor
    would have committed by the time our INSERT lands."""
    async with AsyncSessionLocal() as s:
        s.add(
            MonitorDependency(
                org_id=org_id,
                monitor_id=monitor_id,
                depends_on_monitor_id=depends_on,
            )
        )
        await s.commit()


async def _edge_count(monitor_id: int, depends_on: int) -> int:
    async with AsyncSessionLocal() as s:
        return await s.scalar(
            select(func.count(MonitorDependency.id)).where(
                MonitorDependency.monitor_id == monitor_id,
                MonitorDependency.depends_on_monitor_id == depends_on,
            )
        )


async def _create_audit_count(monitor_id: int) -> int:
    async with AsyncSessionLocal() as s:
        return await s.scalar(
            select(func.count(AuditLog.id)).where(
                AuditLog.action == "monitor.dependency.create",
                AuditLog.resource_id == str(monitor_id),
            )
        )


async def test_raced_duplicate_create_returns_409(auth_client, race_db):
    """The loser of a concurrent duplicate-edge create returns the documented
    409 — not an unhandled IntegrityError 500.

    Simulated winner: the ``(A→B)`` edge row is committed before the
    request; the endpoint's existence probe is blinded to miss it, so the
    INSERT genuinely collides on ``uq_monitor_dependencies_pair``. The
    fix's post-collision re-read runs for real and finds the winner. At the
    unfixed head the collision escapes as an unhandled IntegrityError.
    """
    a_id, b_id = await _create_monitors(auth_client, ["Race150A", "Race150B"])
    org_id = await _org_of_monitor(a_id)
    await _commit_winner_edge(org_id, a_id, b_id)

    # Blind the endpoint's existence probe; the fix's re-read (2nd
    # MonitorDependency lookup) runs for real and finds the winner.
    race_db([None])

    resp = await auth_client.post(
        f"/api/v1/monitors/{a_id}/dependencies",
        json={"depends_on_monitor_id": b_id},
    )

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == "Dependency already exists"

    # The loser committed nothing of its own: exactly one edge row (the
    # winner's — no twin), and no audit row for the losing create.
    assert await _edge_count(a_id, b_id) == 1
    assert await _create_audit_count(a_id) == 0


async def test_unattributable_collision_is_not_masked(auth_client, race_db):
    """A collision the post-collision re-read cannot attribute (the re-read
    is blinded too) is a genuine integrity failure and must stay visible —
    not be swallowed as a clean 409. Mirrors #149's non-race test.

    (At the unfixed head the raw escape is also an IntegrityError, so this
    test passes there too; its job is to pin the re-raise branch so a
    blanket-409 "fix" fails it.)
    """
    a_id, b_id = await _create_monitors(auth_client, ["Race150C", "Race150D"])
    org_id = await _org_of_monitor(a_id)
    await _commit_winner_edge(org_id, a_id, b_id)

    # Blind the probe AND the fix's re-read: the collision cannot be
    # attributed, so it must propagate.
    race_db([None, None])

    with pytest.raises(IntegrityError):
        await auth_client.post(
            f"/api/v1/monitors/{a_id}/dependencies",
            json={"depends_on_monitor_id": b_id},
        )

    # The failed request committed nothing; the winner's row is untouched.
    assert await _edge_count(a_id, b_id) == 1
    assert await _create_audit_count(a_id) == 0
