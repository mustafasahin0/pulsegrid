"""Worker scaling: atomic monitor claims + sweep single-flight leases.

The claim path is DB-only (no Redis), so these tests run against the
suite's in-memory SQLite + dead-port Redis and prove the dialect-portable
conditional-UPDATE design: exactly one replica wins a claim, expired
leases can be taken over, completion clears the claim atomically with the
results, a stale token's apply is dropped, an exception releases the
claim, and the three non-idempotent sweeps are single-flighted.
"""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select, update

from app import worker
from app.core.database import AsyncSessionLocal
from app.models import CheckResult, Incident, Monitor, WorkerLease


async def _create_monitor(auth_client, name: str) -> int:
    resp = await auth_client.post(
        "/api/v1/monitors",
        json={"name": name, "url": f"https://{name}.test.io/health"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def _stored_results(monitor_id: int) -> list[CheckResult]:
    async with AsyncSessionLocal() as db:
        return list(
            (
                await db.scalars(
                    select(CheckResult).where(CheckResult.monitor_id == monitor_id)
                )
            ).all()
        )


async def _get_monitor(monitor_id: int) -> Monitor:
    async with AsyncSessionLocal() as db:
        monitor = await db.get(Monitor, monitor_id)
        assert monitor is not None
        # Detach a snapshot so assertions don't depend on session state.
        db.expunge(monitor)
        return monitor


async def _open_incidents(monitor_id: int) -> list[Incident]:
    async with AsyncSessionLocal() as db:
        return list(
            (
                await db.scalars(
                    select(Incident).where(
                        Incident.monitor_id == monitor_id,
                        Incident.status != "resolved",
                    )
                )
            ).all()
        )


def _up_result(monitor_id: int) -> CheckResult:
    return CheckResult(
        monitor_id=monitor_id,
        status="up",
        region="us-east",
        latency_ms=5,
        checked_at=datetime.now(UTC),
    )


def _down_result(monitor_id: int) -> CheckResult:
    return CheckResult(
        monitor_id=monitor_id,
        status="down",
        region="us-east",
        latency_ms=None,
        checked_at=datetime.now(UTC),
    )


async def test_claim_exclusivity_and_independence(auth_client):
    """One monitor, two claimants: first wins, second loses. A different
    monitor can be claimed independently."""
    first_id = await _create_monitor(auth_client, "claim-a")
    second_id = await _create_monitor(auth_client, "claim-b")
    now = datetime.now(UTC)

    async with AsyncSessionLocal() as db:
        assert (
            await worker.claim_monitor(
                db,
                first_id,
                worker_id="worker-1",
                token="token-a",
                lease_seconds=120,
                now=now,
            )
            is True
        )
    async with AsyncSessionLocal() as db:
        assert (
            await worker.claim_monitor(
                db,
                first_id,
                worker_id="worker-2",
                token="token-b",
                lease_seconds=120,
                now=now,
            )
            is False
        )
    async with AsyncSessionLocal() as db:
        assert (
            await worker.claim_monitor(
                db,
                second_id,
                worker_id="worker-2",
                token="token-b",
                lease_seconds=120,
                now=now,
            )
            is True
        )

    monitor = await _get_monitor(first_id)
    assert monitor.claim_token == "token-a"
    assert monitor.claim_worker_id == "worker-1"
    assert monitor.claim_expires_at is not None


async def test_concurrent_claims_have_exactly_one_winner():
    """Two simultaneous claim attempts for the same monitor: exactly one
    returns True — the atomic UPDATE, not a check-then-write, arbitrates.

    Uses a dedicated engine on purpose: concurrent checkouts of the
    suite's shared StaticPool connection corrupt it for later tests on
    new event loops (see test_issue148's docstring), so the concurrency
    proof is isolated here. claim_monitor only needs the passed session.
    """
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import StaticPool

    from app.models import Base, Organization

    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Session = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with Session() as db:
            org = Organization(name="Race Org", slug="race-org")
            db.add(org)
            await db.flush()
            monitor = Monitor(
                org_id=org.id,
                name="claim-race",
                url="https://claim-race.test.io/health",
                is_active=True,
            )
            db.add(monitor)
            await db.commit()
            monitor_id = monitor.id
        now = datetime.now(UTC)

        async def attempt(worker_id: str, token: str) -> bool:
            async with Session() as db:
                return await worker.claim_monitor(
                    db,
                    monitor_id,
                    worker_id=worker_id,
                    token=token,
                    lease_seconds=120,
                    now=now,
                )

        results = await asyncio.gather(
            attempt("worker-1", "token-a"), attempt("worker-2", "token-b")
        )
        assert sorted(results) == [False, True]
    finally:
        await engine.dispose()


async def test_expired_lease_can_be_taken_over(auth_client):
    """An unexpired claim blocks peers; once the lease lapses, a peer
    takes over (the crash-recovery path)."""
    monitor_id = await _create_monitor(auth_client, "claim-takeover")
    now = datetime.now(UTC)

    async with AsyncSessionLocal() as db:
        assert (
            await worker.claim_monitor(
                db,
                monitor_id,
                worker_id="worker-1",
                token="token-a",
                lease_seconds=120,
                now=now,
            )
            is True
        )
    async with AsyncSessionLocal() as db:
        # Still inside the lease: no takeover.
        assert (
            await worker.claim_monitor(
                db,
                monitor_id,
                worker_id="worker-2",
                token="token-b",
                lease_seconds=120,
                now=now + timedelta(seconds=60),
            )
            is False
        )
    async with AsyncSessionLocal() as db:
        # Lease lapsed (now is past claim_expires_at): takeover succeeds.
        assert (
            await worker.claim_monitor(
                db,
                monitor_id,
                worker_id="worker-2",
                token="token-b",
                lease_seconds=120,
                now=now + timedelta(seconds=121),
            )
            is True
        )
    monitor = await _get_monitor(monitor_id)
    assert monitor.claim_token == "token-b"


async def test_completion_clears_claim_and_records_result(auth_client, monkeypatch):
    """A successful _process_monitor run clears the claim in the same
    transaction as the results and stamps last_checked_at."""
    monitor_id = await _create_monitor(auth_client, "claim-complete")

    async def fake_checks(client, monitor):
        return [_up_result(monitor.id)]

    monkeypatch.setattr(worker, "run_monitor_checks", fake_checks)
    async with AsyncClient() as client:
        await worker._process_monitor(
            client, monitor_id, asyncio.Semaphore(4), worker_id="worker-1"
        )

    monitor = await _get_monitor(monitor_id)
    assert monitor.claim_token is None
    assert monitor.claim_worker_id is None
    assert monitor.claim_expires_at is None
    assert monitor.last_checked_at is not None
    assert len(await _stored_results(monitor_id)) == 1


async def test_exception_releases_claim(auth_client, monkeypatch):
    """If probing raises, the claim is released (conditional on the
    token) so the monitor is retried next cycle instead of waiting out
    the lease; the exception propagates to the gather-logging path."""
    monitor_id = await _create_monitor(auth_client, "claim-boom")
    boom = RuntimeError("simulated probe failure")

    async def fake_checks(client, monitor):
        raise boom

    monkeypatch.setattr(worker, "run_monitor_checks", fake_checks)
    async with AsyncClient() as client:
        with pytest.raises(RuntimeError) as excinfo:
            await worker._process_monitor(
                client, monitor_id, asyncio.Semaphore(4), worker_id="worker-1"
            )
    assert excinfo.value is boom

    monitor = await _get_monitor(monitor_id)
    assert monitor.claim_token is None
    assert monitor.last_checked_at is None
    assert await _stored_results(monitor_id) == []


async def test_stale_token_apply_is_dropped(auth_client):
    """Replica A claims, the lease expires, replica B claims. A's late
    apply with its stale token writes nothing (no CheckResult, no
    incident); B's apply with the live token succeeds."""
    monitor_id = await _create_monitor(auth_client, "claim-stale")
    now = datetime.now(UTC)

    async with AsyncSessionLocal() as db:
        assert (
            await worker.claim_monitor(
                db,
                monitor_id,
                worker_id="worker-a",
                token="token-a",
                lease_seconds=120,
                now=now,
            )
            is True
        )
    # Force expiry, then B takes over.
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(Monitor)
            .where(Monitor.id == monitor_id)
            .values(claim_expires_at=now - timedelta(seconds=1))
        )
        await db.commit()
    async with AsyncSessionLocal() as db:
        assert (
            await worker.claim_monitor(
                db,
                monitor_id,
                worker_id="worker-b",
                token="token-b",
                lease_seconds=120,
                now=now,
            )
            is True
        )

    # A's stale apply: dropped, nothing persisted.
    async with AsyncSessionLocal() as db:
        monitor = await db.get(Monitor, monitor_id)
        events = await worker.apply_check_results(
            db, monitor, [_down_result(monitor_id)], claim_token="token-a"
        )
        await db.commit()
    assert events.webhook_events == []
    assert events.live_events == []
    assert await _stored_results(monitor_id) == []
    assert await _open_incidents(monitor_id) == []

    # B's apply: succeeds, records the result, opens the incident, and
    # clears the claim.
    async with AsyncSessionLocal() as db:
        monitor = await db.get(Monitor, monitor_id)
        events = await worker.apply_check_results(
            db, monitor, [_down_result(monitor_id)], claim_token="token-b"
        )
        await db.commit()
    assert "incident.opened" in [name for name, _ in events.webhook_events]
    assert len(await _stored_results(monitor_id)) == 1
    assert len(await _open_incidents(monitor_id)) == 1
    monitor = await _get_monitor(monitor_id)
    assert monitor.claim_token is None


async def test_claim_disabled_runs_without_touching_claim_columns(
    auth_client, monkeypatch
):
    """worker_claim_enabled=False preserves single-worker behaviour:
    the check runs and records, claim columns stay untouched."""
    monitor_id = await _create_monitor(auth_client, "claim-disabled")
    monkeypatch.setattr(worker.settings, "worker_claim_enabled", False)

    async def fake_checks(client, monitor):
        return [_up_result(monitor.id)]

    monkeypatch.setattr(worker, "run_monitor_checks", fake_checks)
    async with AsyncClient() as client:
        await worker._process_monitor(
            client, monitor_id, asyncio.Semaphore(4), worker_id="worker-1"
        )

    monitor = await _get_monitor(monitor_id)
    assert monitor.claim_token is None
    assert monitor.claim_expires_at is None
    assert monitor.last_checked_at is not None
    assert len(await _stored_results(monitor_id)) == 1


async def test_sweep_single_flight_exclusivity_and_release():
    """claim_sweep is exclusive until released; after release (or lease
    expiry) a peer can claim. A peer-insert race returns False instead
    of raising IntegrityError."""
    now = datetime.now(UTC)

    async with AsyncSessionLocal() as db:
        assert (
            await worker.claim_sweep(
                db,
                "escalate_incidents",
                worker_id="worker-1",
                token="sweep-a",
                lease_seconds=300,
                now=now,
            )
            is True
        )
    async with AsyncSessionLocal() as db:
        assert (
            await worker.claim_sweep(
                db,
                "escalate_incidents",
                worker_id="worker-2",
                token="sweep-b",
                lease_seconds=300,
                now=now,
            )
            is False
        )
    async with AsyncSessionLocal() as db:
        await worker.release_sweep(db, "escalate_incidents", "sweep-a")
    # release_sweep expires the lease at wall-clock now, which is after the
    # test's captured ``now`` — claim with a later instant.
    async with AsyncSessionLocal() as db:
        assert (
            await worker.claim_sweep(
                db,
                "escalate_incidents",
                worker_id="worker-2",
                token="sweep-b",
                lease_seconds=300,
                now=now + timedelta(seconds=1),
            )
            is True
        )
    # A stale release from the previous holder is a no-op.
    async with AsyncSessionLocal() as db:
        await worker.release_sweep(db, "escalate_incidents", "sweep-a")
    async with AsyncSessionLocal() as db:
        row = await db.scalar(
            select(WorkerLease).where(WorkerLease.name == "escalate_incidents")
        )
        assert row is not None
        assert row.holder_token == "sweep-b"
        # SQLite drops tzinfo on read; treat stored values as UTC.
        assert row.expires_at is not None
        assert row.expires_at.replace(tzinfo=UTC) > now

    # Expired lease: takeover via the UPDATE path.
    async with AsyncSessionLocal() as db:
        assert (
            await worker.claim_sweep(
                db,
                "escalate_incidents",
                worker_id="worker-3",
                token="sweep-c",
                lease_seconds=300,
                now=now + timedelta(seconds=301),
            )
            is True
        )

    # Peer-insert race: a held row exists; the INSERT fallback must
    # return False cleanly (no unhandled IntegrityError).
    async with AsyncSessionLocal() as db:
        db.add(
            WorkerLease(
                name="run_due_reports",
                holder_token="peer",
                worker_id="peer",
                acquired_at=now,
                expires_at=now + timedelta(seconds=300),
            )
        )
        await db.commit()
    async with AsyncSessionLocal() as db:
        assert (
            await worker.claim_sweep(
                db,
                "run_due_reports",
                worker_id="worker-1",
                token="sweep-x",
                lease_seconds=300,
                now=now,
            )
            is False
        )
