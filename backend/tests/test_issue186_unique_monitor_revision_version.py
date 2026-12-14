"""Issue #186: one ``monitor_revisions`` row per ``(monitor_id, version)``.

``record_revision`` (``app/api/v1/monitor_revisions.py``) computes a
monitor's next version with an unlocked read-then-write — ``SELECT
max(version)`` for that monitor, then stage ``max + 1`` — and leaves the
commit to its caller (that is what lets a config import defer several
revisions and commit them together, issue #144). Two concurrent
PATCH/restore calls therefore both read the same maximum, both stage the
same version and both commit: the audit trail carries one version twice,
and the ``(monitor_id, version)`` single-row lookup ``/revisions/diff``
uses resolves to whichever row the planner returns first.

The fix is the two-layer shape #180 used for invites: keep the API-level
guard, add a storage backstop. Layer two is
``uq_monitor_revisions_monitor_version`` — a PLAIN
``UniqueConstraint("monitor_id", "version")``, unique **per monitor** and
never globally on ``version`` (every monitor's history starts at 1, so a
global unique would reject the second monitor ever created) — plus
migration ``0066``, which collapses pre-existing duplicate groups before
adding it (``create_unique_constraint`` **fails** on a populated
duplicated table, taking the whole ``alembic upgrade head`` down with it).

Why the race test below does **not** use the suite's own session factory
(``app/core/database.py``):

* for SQLite it forces ``poolclass=StaticPool``, so every session shares
  ONE DBAPI connection — measured directly: two sessions built from
  ``AsyncSessionLocal`` hand back the *same* ``dbapi_connection`` object.
  Two "concurrent writers" are then not two connections at all; they are
  two transactions on one connection, and SQLite's own write locking —
  the mechanism that makes this race real on the production Postgres —
  is never exercised;
* a file-based SQLite with two independent ``NullPool`` engines gives
  each writer its own connection and its own transaction, which is what
  production looks like. That is the harness used here.

It also cannot be arranged through two real concurrent HTTP requests on
that shared engine: the PATCH handler's ``record_revision`` autoflushes
the monitor's own dirty columns, so on a *file* database the first writer
holds SQLite's RESERVED lock and the second cannot write at all — the
interleaving needs a window in which neither writer has written yet,
which only the staging-only ``record_revision`` provides. The API-level
409 test therefore pins the *mapping* (the part that decides what a
client sees) with the collision seeded, rather than pretending to
reproduce the timing.

Properties pinned down here:

* the chain shape — ``0066`` sits directly on ``0065`` and the directory
  holds a single linear head;
* the model declares exactly the constraint the migration adds, on two
  non-nullable columns (the plain-not-partial verification), and no
  longer declares the non-unique index the migration drops;
* the keeper rule — the **highest id** of a duplicate group survives and
  the rest are DELETEd; the rule is per monitor, deterministic and
  idempotent, and a no-op on a clean database;
* the constraint step replayed through Alembic's real batch-mode
  implementation is enforced afterwards, while a different version on the
  same monitor and the same version on another monitor stay insertable;
* the race itself, against the real ``record_revision``: both writers
  compute the same version, the loser's commit is rejected, and no
  duplicate version is committed;
* ``record_revision`` still only *stages* — a caller that rolls back
  leaves no row behind (the #144 contract, and the hazard that rules out
  flushing inside the function);
* a lost race reaches the client as a **409**, never as an unmapped
  ``IntegrityError`` (there is no global handler for one), and a
  collision that is *not* this race still bare-raises;
* the deterministic ``id`` tiebreak issue #186 asks for alongside the
  constraint — the by-version lookup resolves to the row the dedupe keeps
  (the highest id), the paginated history listing orders by
  ``(version DESC, id DESC)``, and a rejected writer can retry into the
  next distinct sequential version.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import pytest_asyncio
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import UniqueConstraint, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.api.v1 import config_as_code
from app.api.v1 import monitors as monitors_api
from app.api.v1.monitor_revisions import (
    REVISION_CONFLICT_DETAIL,
    _get_revision_by_version,
    record_revision,
    revision_race_conflict,
)
from app.core.database import AsyncSessionLocal, engine
from app.models import Base, Monitor, MonitorRevision, Organization

BACKEND_DIR = Path(__file__).resolve().parents[1]
VERSIONS_DIR = BACKEND_DIR / "alembic" / "versions"
MIGRATION_PATH = VERSIONS_DIR / "0066_unique_monitor_revision_versions.py"
#: The revision that creates the table and the non-unique index 0066 drops.
ORIGIN_MIGRATION_PATH = VERSIONS_DIR / "0037_v11_monitor_revisions.py"

#: The affected table, by SQLAlchemy table object.
TABLE = MonitorRevision.__table__

#: The exact 0066 constraint the fixture strips.
CONSTRAINT_NAME = "uq_monitor_revisions_monitor_version"

MONITORS = "/api/v1/monitors"

#: The third write path that stages a revision (issue #186 covers all three:
#: monitor PATCH, restore, and config import).
CONFIG_IMPORT = "/api/v1/config/import"


def _load_migration(path: Path, name: str) -> Any:
    """Import a revision module (module-level statements only, no DB)."""
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


#: Loaded once: importing a revision module executes its constants and
#: ``from alembic import op`` (a proxy object), neither of which touches a DB.
MIGRATION = _load_migration(MIGRATION_PATH, "pulsegrid_migration_0066")

_REVISION_RE = re.compile(
    r'^revision(?::\s*[^=]+)?\s*=\s*["\']([^"\']+)["\']', re.MULTILINE
)
DOWN_REVISION_RE = re.compile(
    r'^down_revision(?::\s*[^=]+)?\s*=\s*(?:["\']([^"\']+)["\']|None)',
    re.MULTILINE,
)


@pytest_asyncio.fixture
async def pre_0066():
    """Rebuild the schema without the 0066 constraint; duplicates includable.

    This is the state ``upgrade()`` actually receives on a populated
    database: the pre-0066 table, duplicate groups seedable underneath.
    The constraint is restored in ``finally`` so a failure here cannot
    leak into the rest of the suite (the ``client`` fixture recreates the
    schema from the models for every other test).
    """
    stripped: list[Any] = []
    for constraint in list(TABLE.constraints):
        if (
            isinstance(constraint, UniqueConstraint)
            and constraint.name == CONSTRAINT_NAME
        ):
            TABLE.constraints.discard(constraint)
            stripped.append(constraint)
    assert len(stripped) == 1, "expected exactly the 0066 constraint to strip"
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        yield
    finally:
        for constraint in stripped:
            TABLE.constraints.add(constraint)


async def _seed(rows: list[dict[str, Any]]) -> None:
    """Insert raw rows with explicit ids.

    Explicit ids keep the keeper assertions deterministic — the
    migration's ``ORDER BY id`` reads as "seed order". Foreign keys are
    not enforced by SQLite here (the same convention the 0057/0063/0064/
    0065 migration tests rely on), so ``monitor_id``/``org_id`` may be
    arbitrary.
    """
    async with engine.begin() as conn:
        for row in rows:
            await conn.execute(TABLE.insert().values(**row))


def _revision_row(
    row_id: int,
    monitor_id: int,
    version: int,
    *,
    org_id: int = 100,
    summary: str = "seed",
) -> dict[str, Any]:
    """One ``monitor_revisions`` seed row.

    ``snapshot`` is the *column* name (the mapper attribute is
    ``snapshot_json``); raw inserts use columns, not attributes.
    """
    return {
        "id": row_id,
        "org_id": org_id,
        "monitor_id": monitor_id,
        "version": version,
        "snapshot": "{}",
        "change_summary": summary,
    }


async def _run_dedupe() -> list[tuple[int, int]]:
    """Execute the migration's own dedupe function exactly as ``upgrade()``
    does, returning its ``(loser_id, keeper_id)`` list."""

    def _dedupe(sync_conn: Any) -> list[tuple[int, int]]:
        return MIGRATION.dedupe_duplicate_versions(sync_conn)

    async with engine.begin() as conn:
        return await conn.run_sync(_dedupe)


async def _duplicate_groups() -> list[tuple[int, int, int]]:
    """The migration's own post-dedupe verification query."""

    def _groups(sync_conn: Any) -> list[tuple[int, int, int]]:
        return MIGRATION.duplicate_groups(sync_conn)

    async with engine.begin() as conn:
        return await conn.run_sync(_groups)


async def _rows() -> list[tuple[Any, ...]]:
    """``(id, monitor_id, version, change_summary)`` for every row, ordered
    by id — raw values so assertions never touch ORM state."""
    async with engine.begin() as conn:
        result = await conn.execute(
            text(
                "SELECT id, monitor_id, version, change_summary "
                "FROM monitor_revisions ORDER BY id"
            )
        )
        return [tuple(row) for row in result.all()]


# ---------------------------------------------------------------------------
# the revision chain and the model it has to agree with
# ---------------------------------------------------------------------------


def test_0066_chains_off_0065_and_is_the_sole_head() -> None:
    """A second head would leave ``alembic upgrade head`` ambiguous.

    Stated against the chain's *shape* (same rationale as the 0059/0063/
    0065 tests): every migration added later legitimately moves the head,
    so what must stay true is a single linear list with exactly one head —
    and that ``0066`` sits directly on ``0065``.
    """
    assert MIGRATION.revision == "0066"
    assert MIGRATION.down_revision == "0065"

    revision_ids: list[str] = []
    parents: set[str] = set()
    parent_of: dict[str, str | None] = {}
    for path in sorted(VERSIONS_DIR.glob("*.py")):
        source = path.read_text(encoding="utf-8")
        revision_match = _REVISION_RE.search(source)
        down_match = DOWN_REVISION_RE.search(source)
        assert revision_match is not None, f"{path.name} declares no revision"
        assert down_match is not None, f"{path.name} declares no down_revision"
        revision_ids.append(revision_match.group(1))
        parent_of[revision_match.group(1)] = down_match.group(1)
        parent = down_match.group(1)
        if parent is not None:
            parents.add(parent)

    assert len(revision_ids) == len(set(revision_ids)), "duplicate revision id"
    assert "0065" in revision_ids, "0066's parent is missing from the chain"
    heads = set(revision_ids) - parents
    assert len(heads) == 1, f"expected exactly one head, got {sorted(heads)}"

    head = heads.pop()
    seen: set[str] = set()
    current: str | None = head
    while current is not None:
        assert current not in seen, f"cycle in the revision chain at {current}"
        seen.add(current)
        parent = parent_of.get(current)
        if parent is not None:
            assert parent in revision_ids, (
                f"{current} declares parent {parent!r}, which is not in the "
                "versions directory — 'alembic upgrade head' cannot reach it"
            )
        current = parent
    assert len(seen) == len(revision_ids), (
        f"chain from {head} covers {len(seen)} of {len(revision_ids)} revisions; "
        f"orphans: {sorted(set(revision_ids) - seen)}"
    )


def test_the_index_0066_drops_is_the_one_0037_created() -> None:
    """``upgrade()`` drops ``ix_monitor_revisions_monitor_version`` — pin
    that this is the index the table-creating revision actually made, so
    the drop cannot silently target a name that never existed (which on
    SQLite is an error, not a no-op) while a redundant duplicate index
    survived."""
    source = ORIGIN_MIGRATION_PATH.read_text(encoding="utf-8")
    assert MIGRATION.REPLACED_INDEX_NAME in source, (
        "0037 does not create the index 0066 drops"
    )
    assert "create_index" in source


def test_model_declares_exactly_the_constraint_the_migration_adds() -> None:
    """The model and the migration must not drift apart.

    ``create_all`` (dev/test) and the migration (production) build the
    same invariant; if the name or the column order diverges, a schema
    created one way and migrated the other silently loses the backstop
    the callers' 409 translation depends on. Both key columns are also
    asserted non-nullable — the verification that makes a PLAIN
    constraint (not a partial index like #169's) the exact match for the
    application invariant: no NULL semantics to reason about. And the
    former non-unique index must be gone from the model, or ``create_all``
    and the migration disagree about which index serves the lookup.
    """
    assert MIGRATION.TABLE == "monitor_revisions"
    assert MIGRATION.CONSTRAINT_NAME == CONSTRAINT_NAME
    assert MIGRATION.CONSTRAINT_COLUMNS == ("monitor_id", "version")

    uniques = [
        constraint
        for constraint in TABLE.constraints
        if isinstance(constraint, UniqueConstraint)
    ]
    assert [(c.name, [col.name for col in c.columns]) for c in uniques] == [
        (CONSTRAINT_NAME, ["monitor_id", "version"])
    ], "monitor_revisions disagrees with the migration"

    assert TABLE.c.monitor_id.nullable is False
    assert TABLE.c.version.nullable is False

    assert MIGRATION.REPLACED_INDEX_NAME not in [
        index.name for index in TABLE.indexes
    ], "the model still declares the non-unique index 0066 drops"


# ---------------------------------------------------------------------------
# the keeper rule, executed as the migration executes it
# ---------------------------------------------------------------------------


async def test_dedupe_keeps_the_highest_id_per_pair(pre_0066) -> None:
    """The exact ``(loser, keeper)`` rule, including the per-monitor scope.

    * monitor 10 holds a two-row group at version 2 (ids 2 and 3): the
      HIGHEST id survives, the lower one is DELETEd;
    * monitor 11 holds a three-row group at version 1 (ids 7, 8, 9): one
      keeper, two deletions — the rule is n-way, not pairwise;
    * monitor 12 holds a single row and every other pair is distinct:
      untouched.

    Versions 1 and 2 each survive on TWO different monitors in the same
    table, which is the assertion that the constraint is unique per
    monitor and never globally on ``version``. A second pass finds
    nothing (idempotent).
    """
    await _seed(
        [
            _revision_row(1, 10, 1, summary="v1"),
            _revision_row(2, 10, 2, summary="loser"),
            _revision_row(3, 10, 2, summary="keeper"),
            _revision_row(4, 10, 3, summary="v3"),
            _revision_row(5, 11, 2, summary="other monitor"),
            _revision_row(6, 11, 2, summary="other monitor keeper"),
            _revision_row(7, 12, 1, summary="triple loser a"),
            _revision_row(8, 12, 1, summary="triple loser b"),
            _revision_row(9, 12, 1, summary="triple keeper"),
        ]
    )

    removed = await _run_dedupe()

    assert removed == [(2, 3), (5, 6), (7, 9), (8, 9)]
    assert await _rows() == [
        (1, 10, 1, "v1"),
        (3, 10, 2, "keeper"),
        (4, 10, 3, "v3"),
        (6, 11, 2, "other monitor keeper"),
        (9, 12, 1, "triple keeper"),
    ]
    # The same version number is present on two monitors at once.
    versions_by_monitor = {
        (row[1], row[2]) for row in await _rows()
    }
    assert (11, 2) in versions_by_monitor and (10, 2) in versions_by_monitor

    # Idempotent: a second pass finds no duplicates and changes nothing.
    assert await _run_dedupe() == []
    assert await _rows() == [
        (1, 10, 1, "v1"),
        (3, 10, 2, "keeper"),
        (4, 10, 3, "v3"),
        (6, 11, 2, "other monitor keeper"),
        (9, 12, 1, "triple keeper"),
    ]


async def test_dedupe_empties_every_group_before_the_constraint_runs(pre_0066) -> None:
    """``upgrade()``'s safety net: the verification query must report
    nothing left once the dedupe has run, and must report the real groups
    before it — otherwise ``create_unique_constraint`` would fail with an
    opaque ``IntegrityError`` that rolls back earlier migrations too."""
    await _seed(
        [
            _revision_row(41, 20, 1),
            _revision_row(42, 20, 1),
            _revision_row(43, 21, 5),
            _revision_row(44, 21, 5),
        ]
    )

    assert await _duplicate_groups() == [(20, 1, 2), (21, 5, 2)]
    assert await _run_dedupe() == [(41, 42), (43, 44)]
    assert await _duplicate_groups() == []


async def test_dedupe_is_a_noop_on_a_clean_database(pre_0066) -> None:
    """On a database the race never reached, the dedupe still runs on
    every upgrade and must change no row when every ``(monitor, version)``
    pair is already unique — the empty case is asserted, not assumed."""
    await _seed(
        [
            _revision_row(51, 30, 1),
            _revision_row(52, 30, 2),
            _revision_row(53, 30, 3),
            _revision_row(54, 31, 1),
        ]
    )

    assert await _run_dedupe() == []
    assert await _duplicate_groups() == []
    assert await _rows() == [
        (51, 30, 1, "seed"),
        (52, 30, 2, "seed"),
        (53, 30, 3, "seed"),
        (54, 31, 1, "seed"),
    ]


# ---------------------------------------------------------------------------
# the constraint step, replayed through Alembic after the dedupe
# ---------------------------------------------------------------------------


async def test_constraint_step_rejects_duplicates_after_dedupe(pre_0066) -> None:
    """Replay ``upgrade()``'s constraint step and prove it is enforced.

    ``batch_alter_table`` is a pass-through on PostgreSQL and a
    copy-and-rebuild on SQLite, so this exercises the real Alembic
    implementation rather than a hand-written ``CREATE UNIQUE INDEX`` —
    and it can only succeed because the dedupe ran first. Afterwards a
    second row for an existing ``(monitor_id, version)`` fails at the
    database level (the backstop the callers translate into a 409), while
    the next version on the same monitor — and the very same version on
    another monitor — still succeed.
    """
    await _seed(
        [
            _revision_row(61, 40, 1),
            _revision_row(62, 40, 2),
            _revision_row(63, 40, 2),
        ]
    )
    # ids 62 and 63 are the duplicate group at (40, 2): the HIGHEST id
    # (63) keeps the version, 62 is deleted.
    assert await _run_dedupe() == [(62, 63)]

    def _add_constraint(sync_conn: Any) -> None:
        context = MigrationContext.configure(sync_conn)
        operations = Operations(context)
        with operations.batch_alter_table(MIGRATION.TABLE) as batch_op:
            batch_op.create_unique_constraint(
                MIGRATION.CONSTRAINT_NAME, list(MIGRATION.CONSTRAINT_COLUMNS)
            )

    async with engine.begin() as conn:
        await conn.run_sync(_add_constraint)

    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(
                TABLE.insert().values(
                    id=64, org_id=100, monitor_id=40, version=2, snapshot="{}",
                    change_summary="duplicate",
                )
            )

    # The next version on the same monitor, and the same version on
    # another monitor, are both still allowed — the constraint covers the
    # pair, not either column alone.
    async with engine.begin() as conn:
        await conn.execute(
            TABLE.insert().values(
                id=64, org_id=100, monitor_id=40, version=3, snapshot="{}",
                change_summary="next version",
            )
        )
        await conn.execute(
            TABLE.insert().values(
                id=65, org_id=100, monitor_id=41, version=2, snapshot="{}",
                change_summary="other monitor",
            )
        )

    assert await _rows() == [
        (61, 40, 1, "seed"),
        (63, 40, 2, "seed"),
        (64, 40, 3, "next version"),
        (65, 41, 2, "other monitor"),
    ]


# ---------------------------------------------------------------------------
# the race itself — file-based SQLite, two INDEPENDENT connections
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def race_harness(tmp_path: Any):
    """A file-based SQLite database and TWO independent ``NullPool`` engines.

    Each engine opens its own connection per session, so the two writers
    below are two genuine transactions — the closest SQLite comes to the
    production Postgres interleaving. See the module docstring for why the
    suite's ``StaticPool`` engine cannot stand in for this.
    """
    db_path = tmp_path / "race.sqlite3"
    url = f"sqlite+aiosqlite:///{db_path}"
    engine_a = create_async_engine(url, poolclass=NullPool)
    engine_b = create_async_engine(url, poolclass=NullPool)
    try:
        async with engine_a.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        factory_a = async_sessionmaker(
            engine_a, class_=AsyncSession, expire_on_commit=False
        )
        factory_b = async_sessionmaker(
            engine_b, class_=AsyncSession, expire_on_commit=False
        )
        async with factory_a() as db:
            org = Organization(name="Race Org", slug="race-org")
            db.add(org)
            await db.flush()
            monitor = Monitor(
                org_id=org.id,
                name="race-target",
                url="https://example.com",
                monitor_type="http",
                interval_seconds=60,
                timeout_ms=5000,
            )
            db.add(monitor)
            await db.flush()
            org_id, monitor_id = org.id, monitor.id
            # Version 1 — the create snapshot, already committed.
            await record_revision(
                db,
                org_id,
                monitor,
                changed_by_id=None,
                change_summary="Initial configuration",
            )
            await db.commit()
        yield SimpleNamespace(
            factory_a=factory_a,
            factory_b=factory_b,
            org_id=org_id,
            monitor_id=monitor_id,
        )
    finally:
        await engine_a.dispose()
        await engine_b.dispose()


async def _committed_versions(harness: Any) -> list[int]:
    async with harness.factory_a() as chk:
        rows = (
            await chk.execute(
                select(MonitorRevision.version)
                .where(MonitorRevision.monitor_id == harness.monitor_id)
                .order_by(MonitorRevision.id)
            )
        ).all()
    return [row[0] for row in rows]


async def test_concurrent_writers_cannot_commit_the_same_version(
    race_harness: Any,
) -> None:
    """The bug, reproduced against the real ``record_revision``.

    Both writers read ``max(version)`` before either commits — the exact
    interleaving two concurrent PATCH/restore calls produce — so both
    stage version 2. Before migration 0066 nothing rejected the second
    insert and the audit trail carried ``[1, 2, 2]``; now the loser's
    commit raises and the committed history is ``[1, 2]``.

    The assertion that makes this a regression test rather than a
    description is ``pytest.raises(IntegrityError)``: at the unfixed head
    the loser's commit succeeds and this line fails.
    """
    async with (
        race_harness.factory_a() as db_a,
        race_harness.factory_b() as db_b,
    ):
        monitor_a = await db_a.get(Monitor, race_harness.monitor_id)
        monitor_b = await db_b.get(Monitor, race_harness.monitor_id)

        revision_a = await record_revision(
            db_a,
            race_harness.org_id,
            monitor_a,
            changed_by_id=None,
            change_summary="Changed: url",
        )
        revision_b = await record_revision(
            db_b,
            race_harness.org_id,
            monitor_b,
            changed_by_id=None,
            change_summary="Changed: timeout_ms",
        )

        # The race is real: both unlocked reads returned the same maximum.
        assert revision_a.version == revision_b.version == 2, (
            "expected both writers to compute version 2 from the same "
            f"max(version), got {revision_a.version} and {revision_b.version}"
        )

        await db_a.commit()
        with pytest.raises(IntegrityError):
            await db_b.commit()

    versions = await _committed_versions(race_harness)
    assert versions == [1, 2]
    assert len(versions) == len(set(versions)), f"duplicate version committed: {versions}"


async def test_record_revision_still_only_stages(race_harness: Any) -> None:
    """The #144 contract must survive the #186 fix.

    ``record_revision`` adds the row and returns; the caller commits. A
    config import stages several revisions in one transaction precisely
    because of this, so the row must NOT be visible to another connection
    before the caller commits — and a caller that rolls back must leave
    nothing behind. (Flushing inside the function was considered and
    rejected: on SQLite a ``RELEASE SAVEPOINT`` of the outermost savepoint
    COMMITS, which would leak a phantom "monitor changed" entry into the
    audit trail for every caller that later rolls back.)
    """
    async with (
        race_harness.factory_a() as db_a,
        race_harness.factory_b() as db_b,
    ):
        monitor = await db_a.get(Monitor, race_harness.monitor_id)
        await record_revision(
            db_a,
            race_harness.org_id,
            monitor,
            changed_by_id=None,
            change_summary="staged, not committed",
        )

        staged_visible = await db_b.scalar(
            select(func.count())
            .select_from(MonitorRevision)
            .where(MonitorRevision.monitor_id == race_harness.monitor_id)
        )
        assert staged_visible == 1, (
            "record_revision wrote the row before the caller committed "
            f"(saw {staged_visible} rows on an independent connection)"
        )

        await db_a.rollback()

    assert await _committed_versions(race_harness) == [
        1
    ], "a rollback after staging must leave no revision behind"


# ---------------------------------------------------------------------------
# what the client sees when the backstop rejects a concurrent writer
# ---------------------------------------------------------------------------


async def _create_monitor(auth_client: Any, **overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {"name": "Race", "url": "https://example.com"}
    payload.update(overrides)
    resp = await auth_client.post(MONITORS, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _seed_winning_revision(monitor_id: int, version: int) -> int:
    """Commit the row a *concurrent* writer would have won with.

    Returns the org id, so the caller can assert against it.
    """
    async with AsyncSessionLocal() as db:
        org_id = await db.scalar(
            select(Monitor.org_id).where(Monitor.id == monitor_id)
        )
        assert org_id is not None
        db.add(
            MonitorRevision(
                org_id=org_id,
                monitor_id=monitor_id,
                version=version,
                snapshot_json="{}",
                changed_by_id=None,
                change_summary="Changed: url (concurrent writer)",
            )
        )
        await db.commit()
    return org_id


async def test_revision_race_conflict_attributes_only_the_taken_version(
    client: Any,
) -> None:
    """The mapping helper's contract, in all three shapes the callers use.

    * a taken ``(monitor_id, version)`` → the shared 409;
    * an untaken pair → ``None``, which is what tells the caller to
      bare-raise instead of relabelling a genuine integrity failure a
      conflict;
    * several pairs (a config import stages them all in one commit) → the
      first taken one wins, so the import's single 409 names the collision
      even when it is not the first pair it wrote.

    ``client`` is requested only for its schema: this test drives the
    helper directly rather than over HTTP.
    """
    resp = await _create_monitor_for_mapping()
    monitor_id = resp.monitor_id
    await _seed_winning_revision(monitor_id, 2)

    async with AsyncSessionLocal() as db:
        conflict = await revision_race_conflict(db, (monitor_id, 2))
        assert conflict is not None
        assert conflict.status_code == 409
        assert conflict.detail == REVISION_CONFLICT_DETAIL

        # Untaken -> None, so the caller bare-raises.
        assert await revision_race_conflict(db, (monitor_id, 3)) is None
        assert await revision_race_conflict(db, (monitor_id + 1, 2)) is None

        # Several attempts: the taken one is found even when it is last.
        conflict = await revision_race_conflict(
            db, (monitor_id, 7), (monitor_id, 2)
        )
        assert conflict is not None and conflict.status_code == 409


async def _create_monitor_for_mapping() -> SimpleNamespace:
    """A committed monitor + its version-1 revision, for the helper tests."""
    async with AsyncSessionLocal() as db:
        org = Organization(name="Map Org", slug="map-org")
        db.add(org)
        await db.flush()
        monitor = Monitor(
            org_id=org.id,
            name="map-target",
            url="https://example.com",
            monitor_type="http",
            interval_seconds=60,
            timeout_ms=5000,
        )
        db.add(monitor)
        await db.flush()
        await record_revision(
            db,
            org.id,
            monitor,
            changed_by_id=None,
            change_summary="Initial configuration",
        )
        await db.commit()
        return SimpleNamespace(monitor_id=monitor.id)


async def test_patch_maps_a_lost_version_race_to_409(auth_client: Any, monkeypatch) -> None:
    """The client-visible contract for trap #2: a PATCH that lost the
    version race gets a 409, never an unmapped ``IntegrityError``.

    ``app/main.py`` installs no global ``IntegrityError`` handler, so
    before this fix the loser's rejected insert escaped as a 500 with a
    traceback on an ordinary concurrent request. The interleaving itself
    cannot be arranged on the suite's single-connection engine (module
    docstring), so the collision is seeded and ``record_revision`` is
    wrapped only to return the version a *stale* ``max(version)`` read
    would have computed — the staging, the commit, the rollback, the
    re-probe and the translation are all the real code.

    Also asserted: the rejected request leaves no partial write (the
    monitor's own columns are rolled back with it) and the concurrent
    writer's row survives.
    """
    monitor = await _create_monitor(auth_client, name="Loser")
    monitor_id = monitor["id"]
    await _seed_winning_revision(monitor_id, 2)

    real_record_revision = monitors_api.record_revision

    async def _stale_version_writer(db, org_id, target, **kwargs):
        revision = await real_record_revision(db, org_id, target, **kwargs)
        # What this request computed before the concurrent writer
        # committed — the version that is now taken.
        revision.version = 2
        return revision

    monkeypatch.setattr(monitors_api, "record_revision", _stale_version_writer)

    resp = await auth_client.patch(f"{MONITORS}/{monitor_id}", json={"timeout_ms": 1234})

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == REVISION_CONFLICT_DETAIL

    async with AsyncSessionLocal() as db:
        stored = await db.get(Monitor, monitor_id)
        assert stored is not None
        assert stored.timeout_ms == monitor["timeout_ms"], (
            "the rejected PATCH left a partial write behind"
        )
        versions = (
            await db.execute(
                select(MonitorRevision.version)
                .where(MonitorRevision.monitor_id == monitor_id)
                .order_by(MonitorRevision.version)
            )
        ).scalars().all()
    assert list(versions) == [1, 2], (
        f"the loser's revision must not be committed, and the winner's must "
        f"survive; got {list(versions)}"
    )


async def test_an_unattributable_integrity_error_still_raises(
    auth_client: Any, monkeypatch
) -> None:
    """The mapping must not become a blanket 409.

    ``revision_race_conflict`` returns ``None`` for a pair nobody holds,
    and the callers then bare-raise — a genuine integrity failure stays
    visible instead of being relabelled a conflict. Forced here with a
    ``NOT NULL`` violation on ``version`` (the same commit path, a
    different cause): the ``IntegrityError`` must escape, not turn into a
    409 that would hide it.
    """
    monitor = await _create_monitor(auth_client, name="Unattributable")
    monitor_id = monitor["id"]

    real_record_revision = monitors_api.record_revision

    async def _null_version_writer(db, org_id, target, **kwargs):
        revision = await real_record_revision(db, org_id, target, **kwargs)
        revision.version = None
        return revision

    monkeypatch.setattr(monitors_api, "record_revision", _null_version_writer)

    with pytest.raises(IntegrityError):
        await auth_client.patch(f"{MONITORS}/{monitor_id}", json={"timeout_ms": 1234})


# ---------------------------------------------------------------------------
# issue #186's third ask: a deterministic ``id`` tiebreak
# ---------------------------------------------------------------------------


async def test_the_by_version_lookup_resolves_to_the_row_the_dedupe_keeps(
    pre_0066: Any,
) -> None:
    """The by-version lookup returns the HIGHEST id, not the planner's pick.

    ``pre_0066`` strips the constraint, which makes a duplicate
    ``(monitor_id, version)`` pair insertable again — the exact state the
    un-ordered ``db.scalar`` used to resolve ambiguously. The lookup now
    orders by ``id DESC``, so it returns id 502: the same row migration
    0066 keeps, so a row that predates the constraint (or one written
    after a downgrade) still resolves to the row the dedupe would have
    survived. Without the explicit tiebreak this assertion has no
    guaranteed answer at all.

    ``org`` is read for its ``id`` only — the query joins nothing — so a
    transient namespace stands in, and SQLite does not enforce the foreign
    keys here (the convention the 0057/0063/0064/0065 migration tests use).
    """
    async with engine.begin() as conn:
        for row in (
            _revision_row(501, 55, 4, summary="first writer"),
            _revision_row(502, 55, 4, summary="second writer"),
        ):
            await conn.execute(TABLE.insert().values(**row))

    async with AsyncSessionLocal() as db:
        revision = await _get_revision_by_version(
            db, SimpleNamespace(id=100), 55, 4
        )

    assert revision.id == 502, (
        "the by-version lookup must resolve to the highest id — the row "
        "migration 0066 keeps — rather than to whichever duplicate the "
        "planner returned first"
    )


async def test_history_listing_orders_by_version_then_id(auth_client: Any) -> None:
    """The listing's new ``(version DESC, id DESC)`` order, end to end.

    Issue #186 asks for ``id`` as a deterministic tiebreak here too, and
    this query is the one that needs it most: it is paginated, so a tied
    version could otherwise move a row across a page boundary between two
    identical requests. Ties cannot exist once 0066 is applied, so what
    is observable on a healthy table is pinned here — strictly newest
    version first, no version twice — while the tiebreak direction itself
    is pinned by the lookup test above, which uses the same ``id DESC``.
    """
    monitor = await _create_monitor(auth_client, name="Listing")
    monitor_id = monitor["id"]
    for timeout in (1500, 2500):
        resp = await auth_client.patch(
            f"{MONITORS}/{monitor_id}", json={"timeout_ms": timeout}
        )
        assert resp.status_code == 200, resp.text

    resp = await auth_client.get(f"{MONITORS}/{monitor_id}/revisions")
    assert resp.status_code == 200, resp.text
    rows = resp.json()
    versions = [row["version"] for row in rows]
    ids = [row["id"] for row in rows]

    assert versions == sorted(versions, reverse=True), versions
    assert ids == sorted(ids, reverse=True), f"ids must descend with versions: {ids}"
    assert len(set(versions)) == len(versions), (
        f"the listing must not carry a duplicate version: {versions}"
    )


async def test_a_rejected_writer_retries_into_a_distinct_sequential_version(
    auth_client: Any, monkeypatch
) -> None:
    """Issue #186's regression ask, delivered the way this fix delivers it.

    "Two concurrent revisions for one monitor yield distinct sequential
    versions" is satisfied by *rejection plus retry*, not by silently
    renumbering: writer A commits version 2, writer B's commit is rejected
    at the storage layer and surfaces as a 409, and B's retry then reads
    the new maximum and commits version 3. Renumbering the loser in place
    was rejected — it would rewrite a version number callers already cite,
    and could itself collide.

    The stale read is forced for the first PATCH only; the retry runs the
    real ``record_revision`` against the real ``max(version)``.
    """
    monitor = await _create_monitor(auth_client, name="Retry")
    monitor_id = monitor["id"]
    await _seed_winning_revision(monitor_id, 2)

    real_record_revision = monitors_api.record_revision
    state = {"stale": True}

    async def _stale_once(db, org_id, target, **kwargs):
        revision = await real_record_revision(db, org_id, target, **kwargs)
        if state["stale"]:
            # What this request computed before the concurrent writer
            # committed — the version that is now taken.
            revision.version = 2
        return revision

    monkeypatch.setattr(monitors_api, "record_revision", _stale_once)

    first = await auth_client.patch(
        f"{MONITORS}/{monitor_id}", json={"timeout_ms": 1234}
    )
    assert first.status_code == 409, first.text
    assert first.json()["detail"] == REVISION_CONFLICT_DETAIL

    state["stale"] = False
    second = await auth_client.patch(
        f"{MONITORS}/{monitor_id}", json={"timeout_ms": 1234}
    )
    assert second.status_code == 200, second.text

    async with AsyncSessionLocal() as db:
        versions = (
            await db.execute(
                select(MonitorRevision.version)
                .where(MonitorRevision.monitor_id == monitor_id)
                .order_by(MonitorRevision.version)
            )
        ).scalars().all()
    assert list(versions) == [1, 2, 3], (
        "a rejected writer must be able to retry into the next distinct "
        f"sequential version; got {list(versions)}"
    )


async def test_config_import_maps_a_lost_version_race_to_409(
    auth_client: Any, monkeypatch
) -> None:
    """The import path must honour the same 409 contract as PATCH and restore.

    ``import_config`` stages the revision for a *stored* monitor inside the
    spec loop, but the only ``except IntegrityError`` in the function wraps
    ``await db.commit()`` at the very end. ``record_revision`` only stages and
    autoflush is not disabled on ``AsyncSessionLocal``, so the rejected INSERT
    is executed by whichever comes first — the next query or the next explicit
    flush, of which the snapshot's own ``await db.flush()`` is enough — and
    every one of those points sits above the handler. A lost version race on
    ``POST /config/import`` therefore escaped as a bare 500 on an ordinary
    import, which is exactly the silent-500 outcome trap #2 forbids.

    Seeded and wrapped exactly as in ``test_patch_maps_a_lost_version_race_to_409``
    above, because the interleaving cannot be arranged on the suite's
    single-connection engine (module docstring): the concurrent writer's row
    is committed and ``record_revision`` is wrapped only to return the version
    a *stale* ``max(version)`` read would have computed. The staging, the
    flush, the rollback, the re-probe and the translation are all real code.

    Also asserted: the rejected import leaves no partial write and the
    concurrent writer's row survives.
    """
    monitor = await _create_monitor(
        auth_client,
        name="ImportLoser",
        url="https://import-race.test.io/health",
    )
    monitor_id = monitor["id"]
    original_timeout = monitor["timeout_ms"]
    await _seed_winning_revision(monitor_id, 2)

    real_record_revision = config_as_code.record_revision

    async def _stale_version_writer(db, org_id, target, **kwargs):
        revision = await real_record_revision(db, org_id, target, **kwargs)
        # What this request computed before the concurrent writer
        # committed — the version that is now taken.
        revision.version = 2
        return revision

    monkeypatch.setattr(config_as_code, "record_revision", _stale_version_writer)

    resp = await auth_client.post(
        CONFIG_IMPORT,
        json={
            "name": "import",
            "dry_run": False,
            "monitors": [
                {
                    "name": "ImportLoser",
                    "url": "https://import-race.test.io/health",
                    "timeout_ms": original_timeout + 1,
                }
            ],
            "slos": [],
        },
    )

    assert resp.status_code == 409, (
        "a config import that lost the version race must map to 409, not "
        f"escape as an unmapped IntegrityError; got {resp.status_code}"
    )
    assert resp.json()["detail"] == REVISION_CONFLICT_DETAIL

    async with AsyncSessionLocal() as db:
        stored = await db.get(Monitor, monitor_id)
        assert stored is not None
        assert stored.timeout_ms == original_timeout, (
            "the rejected import left a partial write behind"
        )
        versions = (
            await db.execute(
                select(MonitorRevision.version)
                .where(MonitorRevision.monitor_id == monitor_id)
                .order_by(MonitorRevision.version)
            )
        ).scalars().all()
    assert list(versions) == [1, 2], (
        "the loser's revision must not be committed, and the concurrent "
        f"writer's must survive; got {list(versions)}"
    )
