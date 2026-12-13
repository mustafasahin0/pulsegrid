"""Issue #164: the remediation cooldown must survive concurrent monitors.

``run_cycle`` gathers ``_process_monitor`` for every due monitor, and each
task fires the org's remediation actions in its own fresh session — while
``_apply_action`` checked the cooldown against the last committed run and
persisted its own run row only AFTER the outbound HTTP call completed
(``execute_remediation_action`` adds + commits after the response). Two
monitors of one org going down in the same cycle therefore interleaved at
the pinning/HTTP awaits: both read the same pre-existing last attempt,
both passed the cooldown check, and both POSTed the action. The cooldown
that throttles repeat automated side effects during flapping was bypassed,
and the second fire was not even recorded as skipped.

The fix reserves the attempt before sending: ``_apply_action`` commits a
``pending`` run row first, guarded by the partial unique index
``uq_remediation_runs_one_pending_per_action`` (migration 0062), so the
second concurrent reserve loses on IntegrityError and is recorded as a
skip instead of firing twice.

Determinism note: the gated fake client parks every outbound request on a
test-controlled ``asyncio.Event``, so the second task is guaranteed to run
its cooldown check while the first fire is still in flight — the
interleaving is orchestrated, not raced. A naive "two concurrent tasks"
test proves nothing here: SQLite serializes writes, and without the
parking gate the second task would usually run entirely after the first
committed; the seeded-reservation test is the timing-independent proof
of the guard itself. Four of the five tests fail at the unfixed head
(two fires / no reservation mid-flight / guard not enforced / stale row
never expired); the fifth pins unchanged cooldown-zero semantics.
"""
import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.remediation import maybe_run_remediation
from app.models import (
    Incident,
    Organization,
    RemediationRun,
)

BASE = "/api/v1/remediation-actions"


# --- Faked HTTP clients -----------------------------------------------------------


class _GatedResponse:
    def __init__(self, status_code: int = 200):
        self.status_code = status_code


@pytest_asyncio.fixture
async def gated_http(monkeypatch):
    """Fake client that parks every request on a test-controlled event.

    ``calls`` records each outbound request; ``started`` flips when the
    first request begins; ``release`` lets the parked fire(s) complete.
    """
    gate = SimpleNamespace(
        calls=[], started=asyncio.Event(), release=asyncio.Event()
    )

    class _Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def request(self, method, url, content=None, headers=None):
            gate.calls.append({"method": method, "url": url})
            gate.started.set()
            await gate.release.wait()
            return _GatedResponse()

    monkeypatch.setattr("app.core.remediation._make_client", _Client)
    return gate


class _ImmediateClient:
    """Stand-in that answers 200 without parking (no concurrency)."""

    calls: list[dict] = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def request(self, method, url, content=None, headers=None):
        type(self).calls.append({"method": method, "url": url})
        return _GatedResponse()


@pytest.fixture()
def immediate_http(monkeypatch):
    _ImmediateClient.calls = []
    monkeypatch.setattr("app.core.remediation._make_client", _ImmediateClient)
    return _ImmediateClient


# --- Helpers (local copies of the v12 test-suite helpers) --------------------------


async def _create_action(auth_client, **overrides) -> dict:
    payload = {"name": "Restart web tier", "url": "https://remediate.test.io/hook"}
    payload.update(overrides)
    resp = await auth_client.post(BASE, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_monitor(auth_client, name: str) -> dict:
    payload = {"name": name, "url": f"https://{name.lower()}.test.io/health"}
    resp = await auth_client.post("/api/v1/monitors", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _org_id(name: str = "Test Org") -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(
            select(Organization.id).where(Organization.name == name)
        )


async def _seed_incident(monitor_id: int | None = None) -> int:
    """Insert an incident row directly (no monitor required for scoping
    tests; ``monitor_id=None`` behaves like a heartbeat incident)."""
    async with AsyncSessionLocal() as db:
        oid = await db.scalar(
            select(Organization.id).where(Organization.name == "Test Org")
        )
        incident = Incident(
            org_id=oid,
            monitor_id=monitor_id,
            title="Seeded outage",
            severity="major",
            status="investigating",
        )
        db.add(incident)
        await db.commit()
        await db.refresh(incident)
        return incident.id


async def _seed_run(
    action_id: int,
    status: str,
    *,
    created_at: datetime | None = None,
    incident_id: int | None = None,
) -> int:
    async with AsyncSessionLocal() as db:
        run = RemediationRun(
            action_id=action_id,
            incident_id=incident_id,
            status=status,
            created_at=created_at or datetime.now(UTC),
            response_code=200 if status == "success" else None,
        )
        db.add(run)
        await db.commit()
        await db.refresh(run)
        return run.id


async def _runs_for(action_id: int) -> list[RemediationRun]:
    async with AsyncSessionLocal() as db:
        return list(
            (
                await db.scalars(
                    select(RemediationRun)
                    .where(RemediationRun.action_id == action_id)
                    .order_by(RemediationRun.id)
                )
            ).all()
        )


# --- Regression tests --------------------------------------------------------------


async def test_concurrent_monitors_one_fires_one_skips(auth_client, gated_http):
    """Two monitors down in one cycle: exactly one real fire, one skip.

    The first fire is parked mid-request (gate held) while the second
    monitor's remediation runs its cooldown check — the exact
    interleaving ``run_cycle``'s ``asyncio.gather`` produces in the
    worker. At the unfixed head both tasks read the same (absent) last
    attempt and both fire.
    """
    m1 = await _create_monitor(auth_client, "One")
    m2 = await _create_monitor(auth_client, "Two")
    action = await _create_action(auth_client, cooldown_seconds=3600)
    oid = await _org_id()
    inc1 = await _seed_incident(monitor_id=m1["id"])
    inc2 = await _seed_incident(monitor_id=m2["id"])

    async with AsyncSessionLocal() as db_a, AsyncSessionLocal() as db_b:
        # Monitor one's remediation task: reserves (fixed) then parks
        # inside the outbound call.
        task_a = asyncio.create_task(maybe_run_remediation(db_a, oid, inc1))
        await asyncio.wait_for(gated_http.started.wait(), timeout=5)
        # Monitor two's task starts while the first fire is in flight.
        task_b = asyncio.create_task(maybe_run_remediation(db_b, oid, inc2))
        # Let the second task run as far as it gets: at the fixed head it
        # settles (skip) without any HTTP call; at the unfixed head it
        # parks in the outbound call too, so release the gate and let
        # both fires finish.
        await asyncio.wait({task_b}, timeout=1.0)
        gated_http.release.set()
        results = await asyncio.gather(task_a, task_b, return_exceptions=True)

    runs_a, runs_b = results
    # The regression: exactly one outbound fire, never two.
    assert len(gated_http.calls) == 1, (
        f"cooldown bypassed: {len(gated_http.calls)} outbound fires from "
        "concurrent monitors in one cycle"
    )
    assert not isinstance(runs_a, BaseException), runs_a
    assert not isinstance(runs_b, BaseException), runs_b
    # The winner's reserved row became the single recorded fire...
    assert len(runs_a) == 1
    assert runs_a[0].status == "success"
    assert runs_a[0].incident_id == inc1
    # ...and the loser is recorded as skipped (in flight), not fired.
    assert len(runs_b) == 1
    assert runs_b[0].status == "skipped"
    assert runs_b[0].incident_id == inc2
    assert "in flight" in (runs_b[0].error or "")
    # No reservation is left behind and no duplicate row exists.
    rows = await _runs_for(action["id"])
    assert [r.status for r in rows] == ["success", "skipped"]


async def test_reservation_visible_mid_flight(auth_client, gated_http):
    """The reservation must be committed BEFORE the outbound call.

    That is what makes the mutex work across sessions and processes:
    while the first fire is parked, a separate session already sees a
    ``pending`` row for the action. At the unfixed head nothing is
    written until after the response, so no reservation exists mid-fire.
    """
    action = await _create_action(auth_client, cooldown_seconds=3600)
    oid = await _org_id()
    incident_id = await _seed_incident()

    async with AsyncSessionLocal() as db:
        task = asyncio.create_task(maybe_run_remediation(db, oid, incident_id))
        await asyncio.wait_for(gated_http.started.wait(), timeout=5)

        mid = await _runs_for(action["id"])
        assert [r.status for r in mid] == ["pending"], (
            "no committed reservation visible while the fire is in flight"
        )
        assert mid[0].incident_id == incident_id

        gated_http.release.set()
        runs = await asyncio.wait_for(task, timeout=5)

    assert len(gated_http.calls) == 1
    assert len(runs) == 1
    assert runs[0].status == "success"
    # The pending row was updated in place — no duplicate row remains.
    rows = await _runs_for(action["id"])
    assert [r.status for r in rows] == ["success"]


async def test_stale_reservation_does_not_block_future_fires(
    auth_client, immediate_http
):
    """A crashed fire's leftover ``pending`` row must not wedge the action.

    The unique index that makes the reservation atomic also means a row
    left behind by a crash (process killed between the reserve commit and
    the outcome update) would block every later fire forever — silent,
    permanent suppression. Reservations older than the TTL are expired
    first, so the next fire proceeds and the stale row is gone.
    """
    action = await _create_action(auth_client, cooldown_seconds=3600)
    oid = await _org_id()
    incident_id = await _seed_incident()
    # A pending row older than the TTL, as a fire that died mid-flight
    # would leave behind. (Its id is not asserted afterwards: SQLite
    # reuses the freed rowid for the replacement run.)
    await _seed_run(
        action["id"],
        "pending",
        created_at=datetime.now(UTC) - timedelta(seconds=600),
    )

    async with AsyncSessionLocal() as db:
        runs = await maybe_run_remediation(db, oid, incident_id)

    assert len(immediate_http.calls) == 1
    assert len(runs) == 1
    assert runs[0].status == "success"
    # The stale reservation is gone (otherwise this would read
    # ["pending", "success"]) and the fire is the only row left.
    rows = await _runs_for(action["id"])
    assert [r.status for r in rows] == ["success"]


async def test_cooldown_zero_skips_reservation(auth_client, immediate_http):
    """cooldown_seconds=0 keeps firing every time — no reservation.

    The reservation exists to enforce the cooldown; an action with no
    cooldown window is deliberately "fire on every incident", so the
    reserve path must not change its semantics (and must not serialize
    it into skips).
    """
    action = await _create_action(auth_client, cooldown_seconds=0)
    oid = await _org_id()
    inc1 = await _seed_incident()
    inc2 = await _seed_incident()

    async with AsyncSessionLocal() as db:
        runs_a = await maybe_run_remediation(db, oid, inc1)
        runs_b = await maybe_run_remediation(db, oid, inc2)

    assert len(immediate_http.calls) == 2
    assert [r.status for r in runs_a] == ["success"]
    assert [r.status for r in runs_b] == ["success"]
    rows = await _runs_for(action["id"])
    assert [r.status for r in rows] == ["success", "success"]


async def test_young_reservation_blocks_second_fire(auth_client, immediate_http):
    """Direct state manipulation: a committed pending row blocks the
    next fire, independent of any timing.

    This is the guard's deterministic proof — SQLite serializes writes,
    so the orchestrated race alone cannot show the unique index doing
    the work. Seed a fresh (unexpired) ``pending`` row as another
    process would have, then fire: the attempt must be recorded as
    skipped without any outbound call. At the unfixed head the pending
    row is invisible to the cooldown check and the action fires anyway.
    """
    action = await _create_action(auth_client, cooldown_seconds=3600)
    oid = await _org_id()
    incident_id = await _seed_incident()
    await _seed_run(action["id"], "pending", created_at=datetime.now(UTC))

    async with AsyncSessionLocal() as db:
        runs = await maybe_run_remediation(db, oid, incident_id)

    assert len(immediate_http.calls) == 0, (
        "a committed pending reservation did not block the second fire"
    )
    assert len(runs) == 1
    assert runs[0].status == "skipped"
    assert runs[0].incident_id == incident_id
    assert "in flight" in (runs[0].error or "")
