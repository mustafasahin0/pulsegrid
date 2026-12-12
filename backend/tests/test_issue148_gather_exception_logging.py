"""Issue #148: per-monitor check exceptions must be logged, not discarded.

``run_cycle`` launches one ``_process_monitor`` task per due monitor with
``asyncio.gather(..., return_exceptions=True)`` and threw the result list
away, so any exception raised while processing a monitor — a DB error, a
dispatch bug, a programming error — vanished with zero diagnostics. The
monitor stayed due (its transaction rolled back) and failed identically
every cycle while the operator saw a silently-unchecked monitor;
cycle-level failures were already logged by ``worker_loop``. This test pins
the per-monitor path: every failed monitor is logged at ERROR with its
monitor id and exception, healthy monitors in the same cycle are unaffected,
and the cycle stays alive.

The assertions deliberately live in ONE test function: the cycle under test
opens two concurrent DB sessions, and the suite's shared in-memory SQLite
engine (StaticPool — a single connection reused across every test) does not
survive a concurrent checkout of a connection created under a different
pytest-asyncio event loop; splitting this into two tests made the second
test's gather see a replaced, empty database (``no such table``). One loop,
one cycle.
"""

import asyncio
import logging
from datetime import UTC, datetime

from httpx import AsyncClient
from sqlalchemy import select

from app import worker
from app.core.database import AsyncSessionLocal
from app.models import CheckResult, Monitor

BOOM_MESSAGE = "simulated per-monitor processing failure (#148)"


async def _create_monitor(auth_client, name: str, url: str) -> int:
    resp = await auth_client.post("/api/v1/monitors", json={"name": name, "url": url})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def test_run_cycle_logs_failed_monitor_and_isolates_failure(
    auth_client, monkeypatch, caplog
):
    """One real ``run_cycle`` with two due monitors, one of which fails.

    ``run_monitor_checks`` is faked because production never raises (probe
    errors are swallowed into down results by ``execute_check``) — the path
    under test is ``run_cycle``'s handling of the gather results, which does
    not care where inside ``_process_monitor`` the exception came from. The
    failing monitor gets a clean RuntimeError; the healthy one gets a
    committed "up" result.
    """
    boom_id = await _create_monitor(
        auth_client, "boom-148", "https://boom-148.test.io/health"
    )
    ok_id = await _create_monitor(
        auth_client, "ok-148", "https://ok-148.test.io/health"
    )
    boom = RuntimeError(BOOM_MESSAGE)

    async def fake_checks(client, monitor):
        if monitor.id == boom_id:
            raise boom
        return [
            CheckResult(
                monitor_id=monitor.id,
                status="up",
                region="us-east",
                latency_ms=5,
                checked_at=datetime.now(UTC),
            )
        ]

    monkeypatch.setattr(worker, "run_monitor_checks", fake_checks)

    with caplog.at_level(logging.ERROR, logger="pulsegrid.worker"):
        async with AsyncClient() as client:
            checked = await worker.run_cycle(client, asyncio.Semaphore(4))

    # The cycle stayed alive: it completed and counted both due monitors.
    assert checked == 2

    # The failing monitor left diagnostics: one ERROR on the worker logger,
    # attributed to the right monitor id, with the exception attached (with
    # traceback) rather than dropped.
    errors = [
        record
        for record in caplog.records
        if record.name == "pulsegrid.worker" and record.levelno >= logging.ERROR
    ]
    assert len(errors) == 1, [record.getMessage() for record in caplog.records]
    record = errors[0]
    assert str(boom_id) in record.getMessage()
    assert record.exc_info is not None
    assert record.exc_info[1] is boom

    # The healthy monitor in the same gather was applied and committed...
    async with AsyncSessionLocal() as db:
        ok_results = list(
            (
                await db.scalars(
                    select(CheckResult).where(CheckResult.monitor_id == ok_id)
                )
            ).all()
        )
        boom_results = list(
            (
                await db.scalars(
                    select(CheckResult).where(CheckResult.monitor_id == boom_id)
                )
            ).all()
        )
        ok_monitor = await db.get(Monitor, ok_id)
        boom_monitor = await db.get(Monitor, boom_id)

    assert [result.status for result in ok_results] == ["up"]
    assert ok_monitor.last_checked_at is not None
    # ...and the failing monitor's transaction rolled back — it stays due and
    # will be retried next cycle (the fix logs the failure; it does not paper
    # over it by stamping a check that never happened).
    assert boom_results == []
    assert boom_monitor.last_checked_at is None
