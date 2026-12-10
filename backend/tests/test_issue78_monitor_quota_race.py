"""Regression tests for #78: the plan-quota check is racy.

The quota check used to be a bare count-then-insert with no row lock and no
DB-side constraint: on PostgreSQL (READ COMMITTED) two concurrent creates or
imports could each read the same below-limit count and then both insert,
pushing the org past ``max_monitors``.

The fix serialises quota enforcement per org:

1. ``SELECT ... FOR UPDATE`` on the Organization row for the lifetime of the
   request transaction — a real row lock on PostgreSQL (the production
   engine); SQLAlchemy's SQLite dialect compiles it to a plain SELECT.
2. A post-flush re-count safety net that rolls back and 400s when the staged
   count exceeds the plan limit — this is what catches a competitor that
   committed between the first read and the flush on engines without row
   locks.

The suite runs on in-memory SQLite (tests/conftest.py), where ``FOR UPDATE``
is a no-op, so the race is reproduced deterministically with the
seam-injection pattern from test_register_concurrency.py: a patched function
commits a competitor monitor through the request's own session in the window
between the quota count and the staging — exactly how a committed competitor
appears to a lock-less re-count. The ``FOR UPDATE`` lock itself (the
PostgreSQL-only mechanism) is guarded by statement-recording tests that assert
the lock is issued on the write paths and skipped on dry runs.
"""
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1 import monitors as monitors_module
from app.core.database import AsyncSessionLocal
from app.models import Monitor


def _is_org_row_lock(stmt) -> bool:
    """True for the ``SELECT organizations.id ... FOR UPDATE`` quota lock."""
    return getattr(stmt, "_for_update_arg", None) is not None


def _record_execute_statements(monkeypatch):
    """Record every statement passed to ``AsyncSession.execute``.

    ``db.scalar`` / ``db.scalars`` bypass ``AsyncSession.execute`` (they run
    through ``sync_session``), so this captures the quota lock — which is
    issued via ``db.execute`` — without touching any other query, and the
    original behaviour is preserved. Returns the list to inspect.
    """
    recorded: list = []
    real_execute = AsyncSession.execute

    async def recording_execute(self, statement, *args, **kwargs):
        recorded.append(statement)
        return await real_execute(self, statement, *args, **kwargs)

    monkeypatch.setattr(AsyncSession, "execute", recording_execute)
    return recorded


async def _monitor_count() -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(func.count()).select_from(Monitor))


async def _pre_create(auth_client, n: int) -> None:
    for i in range(n):
        resp = await auth_client.post(
            "/api/v1/monitors",
            json={"name": f"pre-{i}", "url": "https://example.com"},
        )
        assert resp.status_code == 201, resp.text


# --------------------------------------------------------------------------
# Create path — behavioural race (re-count safety net) + the row lock
# --------------------------------------------------------------------------


async def test_create_quota_race_competitor_rolls_back(auth_client, monkeypatch):
    """A competitor committing a monitor between the quota count and the
    request's own flush must not push the org past max_monitors: the
    post-flush re-count rolls the request back with a 400, leaving exactly
    ``max_monitors`` rows.

    Reproduces the race deterministically on SQLite by committing the
    competitor through the request's own session inside
    ``_check_monitor_group`` — the seam that runs after the count and before
    the monitor is staged. On the buggy code (no re-count) this request would
    insert a 4th monitor and return 201.
    """
    group = await auth_client.post("/api/v1/monitor-groups", json={"name": "Race"})
    assert group.status_code == 201, group.text
    group_id = group.json()["id"]

    # Free plan allows 3 monitors; pre-fill 2 so exactly one slot is left.
    await _pre_create(auth_client, 2)

    real_check = monitors_module._check_monitor_group
    injected = False

    async def racing_check(db, org, gid):
        nonlocal injected
        if not injected:
            injected = True
            # Competitor commits a monitor in the race window — after our count
            # read, before our own monitor is staged. Nothing of ours is staged
            # yet, so committing on the request's own session is safe, and the
            # row becomes visible to the re-count exactly as a committed
            # competitor would be on a lock-less engine.
            db.add(
                Monitor(
                    org_id=org.id,
                    name="competitor",
                    url="https://competitor.example.com",
                )
            )
            await db.flush()
            await db.commit()
        return await real_check(db, org, gid)

    monkeypatch.setattr(monitors_module, "_check_monitor_group", racing_check)

    resp = await auth_client.post(
        "/api/v1/monitors",
        json={"name": "race", "url": "https://example.com", "group_id": group_id},
    )
    assert resp.status_code == 400, resp.text
    assert "limit" in resp.json()["detail"].lower()

    # The org sits exactly at the limit: 2 pre-existing + 1 committed
    # competitor; the racy request's own monitor was rolled back.
    assert await _monitor_count() == 3


async def test_create_takes_org_row_lock(auth_client, monkeypatch):
    """Monitor create issues the ``FOR UPDATE`` Organization-row lock that
    serialises the quota check on PostgreSQL — the mechanism is a no-op on the
    SQLite test engine, so it is asserted here at the statement level.
    """
    recorded = _record_execute_statements(monkeypatch)
    resp = await auth_client.post(
        "/api/v1/monitors",
        json={"name": "locked", "url": "https://example.com"},
    )
    assert resp.status_code == 201, resp.text
    assert any(_is_org_row_lock(s) for s in recorded), (
        "create_monitor did not take the FOR UPDATE org-row lock"
    )


async def test_create_limit_boundary_fills_last_slot(auth_client):
    """The re-count guard is ``staged > max`` (not ``>=``): filling the last
    slot succeeds and only overflowing it is rejected — the sequential limit
    behaviour is unchanged by the race fix.
    """
    await _pre_create(auth_client, 2)
    last = await auth_client.post(
        "/api/v1/monitors",
        json={"name": "last-slot", "url": "https://example.com"},
    )
    assert last.status_code == 201, last.text
    assert await _monitor_count() == 3

    over = await auth_client.post(
        "/api/v1/monitors",
        json={"name": "overflow", "url": "https://example.com"},
    )
    assert over.status_code == 400, over.text
    assert "limit" in over.json()["detail"].lower()
    assert await _monitor_count() == 3


# --------------------------------------------------------------------------
# Import path — the row lock (statement level) + the re-count guard
# --------------------------------------------------------------------------


def _import_body(monitors: list[dict], *, dry_run: bool) -> dict:
    return {
        "name": "race-snapshot",
        "dry_run": dry_run,
        "monitors": monitors,
        "slos": [],
    }


async def test_import_lock_only_on_real_apply(auth_client, monkeypatch):
    """A real apply takes the ``FOR UPDATE`` org-row lock; a dry run (which
    writes nothing) skips it. The lock is what serialises the import's quota
    check against a concurrent create/import on PostgreSQL.
    """
    recorded = _record_execute_statements(monkeypatch)
    spec = [{"name": "imp-locked", "url": "https://imp-locked.test.io/health"}]

    dry_len = len(recorded)
    dry = await auth_client.post(
        "/api/v1/config/import", json=_import_body(spec, dry_run=True)
    )
    assert dry.status_code == 200, dry.text
    assert not any(_is_org_row_lock(s) for s in recorded[dry_len:]), (
        "dry-run import must not take the org-row lock"
    )

    real_len = len(recorded)
    real = await auth_client.post(
        "/api/v1/config/import", json=_import_body(spec, dry_run=False)
    )
    assert real.status_code == 200, real.text
    assert any(_is_org_row_lock(s) for s in recorded[real_len:]), (
        "real-apply import did not take the FOR UPDATE org-row lock"
    )


async def test_import_sequential_limit_marks_errors_not_overflow(auth_client):
    """An import that would exceed the plan limit skips the excess items as
    ``error`` (import is never a quota bypass) and lands exactly at
    ``max_monitors`` — the re-count safety net must not false-fire on this
    normal path.
    """
    await _pre_create(auth_client, 2)
    resp = await auth_client.post(
        "/api/v1/config/import",
        json=_import_body(
            [
                {"name": "imp-1", "url": "https://imp-1.test.io/health"},
                {"name": "imp-2", "url": "https://imp-2.test.io/health"},
            ],
            dry_run=False,
        ),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["monitors_created"] == 1
    actions = {(item["name"], item["action"]) for item in body["items"]}
    assert ("imp-1", "create") in actions
    assert ("imp-2", "error") in actions
    # 2 pre-existing + 1 imported; imp-2 was skipped at the limit.
    assert await _monitor_count() == 3
