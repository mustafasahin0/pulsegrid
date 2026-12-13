"""Issue #170: migration 0065 collapses duplicate (incident, runbook) run
pairs before adding the ``uq_incident_runbook_runs_pair`` constraint.

The attach endpoint's 409 promise was check-then-insert only, so a
pre-fix database can hold two (or more) runs for one (incident, runbook)
pair — and ``create_unique_constraint`` **fails** on such a table, taking
the whole ``alembic upgrade head`` down with it (rolling back earlier
migrations in the same transaction). The migration therefore collapses
each duplicate group first, exactly like 0057 (delete losers) and 0063/
0064 (a Python dedupe function executed verbatim by the tests), with one
addition unique to this table: the losers' checked-off steps are MERGED
into the keeper's ``completed_steps_json`` before deletion, so no
responder's incident-response work is lost with the duplicate row.

Properties pinned down here, each executed against the migration's own
code (the revision file's name starts with a digit, so it is imported
via ``importlib``):

* the chain shape — ``0065`` sits directly on ``0064`` and is the sole
  head (a second head would leave ``alembic upgrade head`` ambiguous);
* the model declares exactly the constraint the migration adds, with the
  same name and column order, on two non-nullable columns (the plain-
  not-partial verification: no NULL semantics, and any-status uniqueness
  is the application invariant);
* the keeper rule — the oldest **in_progress** row wins (the only live
  row is never deleted: under-delivery is a missed page), else the oldest
  row overall; the union of the group's completed steps (parsed with the
  model property's semantics — malformed JSON reads as empty) lands on
  the keeper, and the keeper's status is not normalized;
* the rule is deterministic and idempotent, a no-op on a clean database
  (the issue owner expected "nothing to collapse" on current data — the
  dedupe still runs and the empty case is asserted), and the constraint
  step replayed through Alembic's real batch-mode implementation is
  enforced afterwards while other pairs stay insertable.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import UniqueConstraint, text
from sqlalchemy.exc import IntegrityError

from app.core.database import engine
from app.models import Base, IncidentRunbookRun

BACKEND_DIR = Path(__file__).resolve().parents[1]
VERSIONS_DIR = BACKEND_DIR / "alembic" / "versions"
MIGRATION_PATH = VERSIONS_DIR / "0065_unique_incident_runbook_pairs.py"

#: The affected table, by SQLAlchemy table object.
TABLE = IncidentRunbookRun.__table__

#: The exact 0065 constraint the fixture strips.
CONSTRAINT_NAME = "uq_incident_runbook_runs_pair"


def _load_migration() -> Any:
    """Import the revision module (module-level statements only, no DB)."""
    spec = importlib.util.spec_from_file_location(
        "pulsegrid_migration_0065", MIGRATION_PATH
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


#: Loaded once: importing a revision module executes its constants and
#: ``from alembic import op`` (a proxy object), neither of which touches a DB.
MIGRATION = _load_migration()

_REVISION_RE = re.compile(
    r'^revision(?::\s*[^=]+)?\s*=\s*["\']([^"\']+)["\']', re.MULTILINE
)
DOWN_REVISION_RE = re.compile(
    r'^down_revision(?::\s*[^=]+)?\s*=\s*(?:["\']([^"\']+)["\']|None)',
    re.MULTILINE,
)


@pytest_asyncio.fixture
async def pre_0065():
    """Rebuild the schema without the 0065 constraint; duplicates includable.

    This is the state ``upgrade()`` actually receives on a populated
    database: the pre-0065 table, duplicate groups seedable underneath.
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
    assert len(stripped) == 1, "expected exactly the 0065 constraint to strip"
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
    migration's ``ORDER BY id`` reads as "seed order".
    """
    async with engine.begin() as conn:
        for row in rows:
            await conn.execute(TABLE.insert().values(**row))


def _run_row(
    row_id: int,
    incident_id: int,
    runbook_id: int,
    *,
    steps: str = "[]",
    status: str = "in_progress",
) -> dict[str, Any]:
    """One ``incident_runbook_runs`` seed row (the other columns default)."""
    return {
        "id": row_id,
        "incident_id": incident_id,
        "runbook_id": runbook_id,
        "completed_steps_json": steps,
        "status": status,
    }


async def _run_dedupe() -> list[tuple[int, int]]:
    """Execute the migration's own dedupe function exactly as ``upgrade()``
    does, returning its ``(loser_id, keeper_id)`` list."""

    def _dedupe(sync_conn: Any) -> list[tuple[int, int]]:
        return MIGRATION.dedupe_duplicate_run_rows(sync_conn)

    async with engine.begin() as conn:
        return await conn.run_sync(_dedupe)


async def _rows() -> list[tuple[Any, ...]]:
    """``(id, incident_id, runbook_id, completed_steps_json, status)`` for
    every row, ordered by id — raw values so assertions never touch ORM
    state and compare the stored JSON byte-for-byte."""
    async with engine.begin() as conn:
        result = await conn.execute(
            text(
                "SELECT id, incident_id, runbook_id, completed_steps_json, status "
                "FROM incident_runbook_runs ORDER BY id"
            )
        )
        return [tuple(row) for row in result.all()]


# ---------------------------------------------------------------------------
# the revision chain and the model it has to agree with
# ---------------------------------------------------------------------------


def test_0065_chains_off_0064_and_is_the_sole_head() -> None:
    """A second head would leave ``alembic upgrade head`` ambiguous.

    Stated against the chain's *shape* (same rationale as the 0059/0063
    tests): every migration added later legitimately moves the head, so
    what must stay true is a single linear list with exactly one head —
    and that ``0065`` sits directly on ``0064``.
    """
    assert MIGRATION.revision == "0065"
    assert MIGRATION.down_revision == "0064"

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
    assert "0064" in revision_ids, "0065's parent is missing from the chain"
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


def test_model_declares_exactly_the_constraint_the_migration_adds() -> None:
    """The model and the migration must not drift apart.

    ``create_all`` (dev/test) and the migration (production) build the
    same invariant; if the name or the column order diverges, a schema
    created one way and migrated the other silently loses the backstop
    the attach endpoint's 409 translation depends on. Both key columns
    are also asserted non-nullable — the verification that makes a PLAIN
    constraint (not a partial index like #169's) the exact match for the
    application invariant: no NULL semantics to reason about, and
    any-status uniqueness is what the endpoint's guard enforces.
    """
    assert MIGRATION.TABLE == "incident_runbook_runs"
    assert MIGRATION.CONSTRAINT_NAME == CONSTRAINT_NAME
    assert MIGRATION.CONSTRAINT_COLUMNS == ("incident_id", "runbook_id")

    uniques = [
        constraint
        for constraint in TABLE.constraints
        if isinstance(constraint, UniqueConstraint)
    ]
    assert [(c.name, [col.name for col in c.columns]) for c in uniques] == [
        (CONSTRAINT_NAME, ["incident_id", "runbook_id"])
    ], "incident_runbook_runs disagrees with the migration"

    assert TABLE.c.incident_id.nullable is False
    assert TABLE.c.runbook_id.nullable is False


# ---------------------------------------------------------------------------
# the keeper rule, executed as the migration executes it
# ---------------------------------------------------------------------------


async def test_dedupe_rule_pairs_progress_merge_and_idempotency(pre_0065) -> None:
    """The exact (loser, keeper) rule plus the completed-steps merge.

    * group (10, 20): two live runs — the OLDEST keeps the pair and takes
      the union ``[0, 1]`` (row 2's ``"[1, 0, 1]"`` normalizes to
      ``{0, 1}``, deduped and sorted like the model setter writes);
    * group (10, 21): the older row is ``completed`` but the younger is
      ``in_progress`` — the LIVE row keeps the pair (never delete the
      only live row) and absorbs the completed row's full checklist;
    * group (11, 20): no live row — oldest overall keeps it; the loser's
      malformed JSON reads as empty, the union equals the keeper's own
      steps, so the keeper's value is left byte-identical;
    * group (11, 21): no live row — oldest overall (malformed JSON)
      keeps it and is normalized to the union ``[3]``;
    * row 9 is a single-row group and every other pair is distinct: all
      untouched. A second run finds nothing (idempotent).
    """
    await _seed(
        [
            _run_row(1, 10, 20, steps="[]", status="in_progress"),
            _run_row(2, 10, 20, steps="[1, 0, 1]", status="in_progress"),
            _run_row(3, 10, 21, steps="[0, 1, 2]", status="completed"),
            _run_row(4, 10, 21, steps="[2]", status="in_progress"),
            _run_row(5, 11, 20, steps="[5]", status="completed"),
            _run_row(6, 11, 20, steps="{not json", status="abandoned"),
            _run_row(7, 11, 21, steps="{bad", status="abandoned"),
            _run_row(8, 11, 21, steps="[3, 3]", status="abandoned"),
            _run_row(9, 12, 22, steps="[4]", status="in_progress"),
        ]
    )

    removed = await _run_dedupe()

    assert removed == [(2, 1), (3, 4), (6, 5), (8, 7)]
    assert await _rows() == [
        (1, 10, 20, "[0, 1]", "in_progress"),
        (4, 10, 21, "[0, 1, 2]", "in_progress"),
        (5, 11, 20, "[5]", "completed"),
        (7, 11, 21, "[3]", "abandoned"),
        (9, 12, 22, "[4]", "in_progress"),
    ]

    # Idempotent: a second pass finds no duplicates and changes nothing.
    assert await _run_dedupe() == []
    assert await _rows() == [
        (1, 10, 20, "[0, 1]", "in_progress"),
        (4, 10, 21, "[0, 1, 2]", "in_progress"),
        (5, 11, 20, "[5]", "completed"),
        (7, 11, 21, "[3]", "abandoned"),
        (9, 12, 22, "[4]", "in_progress"),
    ]


async def test_dedupe_never_deletes_the_only_live_row(pre_0065) -> None:
    """The alerting-path rule from 0057, on this table: when a duplicate
    group holds exactly one ``in_progress`` row, it survives even if it
    is not the oldest — deleting the only live run would silently hide
    in-flight incident-response work (under-delivery is a missed page;
    over-delivery is merely noisy). Its status is kept as-is (the
    migration does not normalize status; the PATCH endpoint auto-completes
    on the next touch), and the dead rows' checked steps merge into it."""
    await _seed(
        [
            _run_row(11, 30, 40, steps="[0]", status="completed"),
            _run_row(12, 30, 40, steps="[1]", status="in_progress"),
            _run_row(13, 30, 40, steps="[2]", status="abandoned"),
        ]
    )

    removed = await _run_dedupe()

    assert removed == [(11, 12), (13, 12)]
    assert await _rows() == [(12, 30, 40, "[0, 1, 2]", "in_progress")]


async def test_dedupe_is_a_noop_on_a_clean_database(pre_0065) -> None:
    """The issue owner expected current data to hold "nothing to collapse"
    — the dedupe still runs on every upgrade and must change no row when
    every pair is already unique (distinct pairs per incident/runbook,
    any status, any stored JSON)."""
    await _seed(
        [
            _run_row(21, 50, 60, steps="[0]", status="completed"),
            _run_row(22, 50, 61, steps="[]", status="in_progress"),
            _run_row(23, 51, 60, steps="[1, 2]", status="abandoned"),
        ]
    )

    assert await _run_dedupe() == []
    assert await _rows() == [
        (21, 50, 60, "[0]", "completed"),
        (22, 50, 61, "[]", "in_progress"),
        (23, 51, 60, "[1, 2]", "abandoned"),
    ]


# ---------------------------------------------------------------------------
# the constraint step, replayed through Alembic after the dedupe
# ---------------------------------------------------------------------------


async def test_constraint_step_rejects_duplicates_after_dedupe(pre_0065) -> None:
    """Replay ``upgrade()``'s constraint step and prove it is enforced.

    ``batch_alter_table`` is a pass-through on PostgreSQL and a
    copy-and-rebuild on SQLite, so this exercises the real Alembic
    implementation rather than a hand-written ``CREATE UNIQUE INDEX`` —
    and it can only succeed because the dedupe ran first. After it, a
    second row for an existing ``(incident_id, runbook_id)`` pair fails
    at the database level (the backstop the attach endpoint translates
    into its 409) while a different runbook on the same incident — and
    the same runbook on another incident — still succeed.
    """
    await _seed(
        [
            _run_row(31, 70, 80, steps="[0]", status="in_progress"),
            _run_row(32, 70, 80, steps="[1]", status="completed"),
            _run_row(33, 70, 81, steps="[]", status="in_progress"),
        ]
    )
    assert await _run_dedupe() == [(32, 31)]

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
                    id=34, incident_id=70, runbook_id=80, completed_steps_json="[]"
                )
            )

    # A different runbook on the same incident, and the same runbook on
    # another incident, are both still allowed — the constraint covers
    # the pair, not either column alone.
    async with engine.begin() as conn:
        await conn.execute(
            TABLE.insert().values(
                id=34, incident_id=70, runbook_id=82, completed_steps_json="[]"
            )
        )
        await conn.execute(
            TABLE.insert().values(
                id=35, incident_id=71, runbook_id=80, completed_steps_json="[]"
            )
        )

    assert await _rows() == [
        (31, 70, 80, "[0, 1]", "in_progress"),
        (33, 70, 81, "[]", "in_progress"),
        (34, 70, 82, "[]", "in_progress"),
        (35, 71, 80, "[]", "in_progress"),
    ]
