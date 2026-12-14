"""Issue #186: one ``monitor_revisions`` row per (monitor, version).

``record_revision`` (``app/api/v1/monitor_revisions.py``) computes a
monitor's next revision number with an unlocked read-then-write —
``SELECT max(version)`` for that monitor, then stage ``max + 1`` — and
its own docstring leaves the commit to the caller, so it never flushes.
Two concurrent PATCH/restore calls therefore both read the same maximum,
both stage the same version and both commit: the audit trail carries one
version twice, and the ``(monitor_id, version)`` single-row lookup that
``/revisions/diff`` uses resolves to whichever row the planner returns
first, so a diff can compare against a snapshot the operator did not
ask for. Nothing at the storage layer rejected the duplicate —
``MonitorRevision`` declared only a **non-unique**
``ix_monitor_revisions_monitor_version`` index and ``version`` was a
plain unconstrained ``Integer``.

``create_unique_constraint`` alone would **fail** on a populated database
that already holds duplicates, so this migration collapses each duplicate
group first and only then adds the constraint. An ``IntegrityError``
there would fail the whole ``alembic upgrade head`` and roll back earlier
migrations in the same transaction (the same ordering rule as 0057,
0063/0064 and 0065).

The constraint is ``UniqueConstraint("monitor_id", "version")`` — unique
**per monitor**, never globally on ``version``: every monitor's history
starts at version 1, so a global unique would reject the second monitor
ever created. It is deliberately PLAIN rather than partial like #169's
invite index: ``version`` is a non-nullable ``Integer`` and no legitimate
path writes two rows for one (monitor, version) — ``record_revision`` is
the only writer of this table (no other module constructs
``MonitorRevision``, verified across ``backend/app`` and
``backend/alembic``) and within one transaction its ``max(version)``
SELECT autoflushes the previously staged row, so sequential calls in a
payload see each other. Both key columns are non-nullable, so there is
also no NULL-semantics trap.

The keeper rule (expressed once in :func:`dedupe_duplicate_versions` and
executed verbatim by ``tests/test_issue186_unique_monitor_revision_version.py``):

* rows are read in ``id`` order; the **highest id** of a duplicate group
  survives and every other row in the group is DELETEd;
* nothing else in the schema references ``monitor_revisions.id`` (no
  foreign key does — verified across ``backend/app`` and
  ``backend/alembic``), so deleting a loser can never orphan a row, and
  ``monitor.restore`` audit metadata stores ``restored_from_version`` as
  a version *number*, not an id;
* the highest id is also the row both readers surface first once this fix
  lands: the history list orders by ``version DESC, id DESC`` and the
  single-row version lookup orders by ``id DESC`` — the deterministic
  tiebreak issue #186 asks for, chosen so that it agrees with the row this
  migration keeps. Before the fix neither query had a tiebreak: measured on
  a duplicate group, the list surfaced ids ``[3, 2, 1]`` for versions
  ``[1, 2, 2]`` while the un-ordered ``db.scalar`` lookup resolved to the
  LOWEST id (``2``), i.e. the two readers disagreed about which row *was*
  version 2. That is planner-defined ambiguity, and the constraint removes
  it; the explicit ``id DESC`` keeps the surviving row identifiable for any
  row that predates the constraint or is written after a downgrade;
* losing a snapshot is unavoidable: two rows claim one version number and
  the constraint admits only one. Renumbering the loser to a free version
  was rejected — it would rewrite history that callers already cite by
  version, and could itself collide.

``upgrade()`` additionally re-queries for duplicate groups after the
dedupe and raises rather than letting ``create_unique_constraint`` fail
with an opaque ``IntegrityError``; on a healthy database the dedupe finds
nothing, changes no row, and the verification passes trivially (the empty
case is asserted by the tests, not assumed).

The former ``ix_monitor_revisions_monitor_version`` index is dropped: the
unique constraint creates an index over exactly the same columns, so
keeping both would double the write cost of every revision insert for a
lookup the unique index already serves. ``downgrade()`` restores it.

``downgrade()`` drops the constraint, recreates that index, and does
**not** restore the deleted losers (same trade-off as 0057/0063/0064/
0065 — after the downgrade a concurrent writer could legitimately
re-create a duplicate).
"""

from typing import Any

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0066"
down_revision: str | None = "0065"
branch_labels = None
depends_on = None

#: Table, constraint and the index this migration replaces — shared by the
#: model's ``__table_args__`` and both directions of this migration.
TABLE = "monitor_revisions"
CONSTRAINT_NAME = "uq_monitor_revisions_monitor_version"
CONSTRAINT_COLUMNS: tuple[str, ...] = ("monitor_id", "version")
REPLACED_INDEX_NAME = "ix_monitor_revisions_monitor_version"

#: Every row of the table in ``id`` order — the input to the keeper rule.
_SELECT_ROWS_SQL = f"""
SELECT id, monitor_id, version
FROM {TABLE}
ORDER BY id
"""

#: Post-dedupe verification: any group still holding more than one row.
_DUPLICATE_GROUPS_SQL = f"""
SELECT monitor_id, version, COUNT(*) AS row_count
FROM {TABLE}
GROUP BY monitor_id, version
HAVING COUNT(*) > 1
"""


def dedupe_duplicate_versions(conn: sa.Connection) -> list[tuple[int, int]]:
    """Collapse duplicate ``(monitor_id, version)`` groups for ``upgrade()``.

    Keeps the highest-``id`` row of each duplicate group (module docstring
    for the rule) and DELETEs the rest. Nothing is updated or renumbered.
    Returns the deletions as ``(loser_id, keeper_id)`` tuples so callers
    and tests can assert on the exact rule instead of on prose. Idempotent:
    a second call over an already-collapsed table finds no group of size
    greater than one and changes nothing.
    """
    rows = conn.execute(sa.text(_SELECT_ROWS_SQL)).all()
    groups: dict[int, dict[int, list[Any]]] = {}
    for row in rows:
        groups.setdefault(row.monitor_id, {}).setdefault(row.version, []).append(row)

    removed: list[tuple[int, int]] = []
    for by_version in groups.values():
        for group in by_version.values():
            if len(group) == 1:
                continue
            # ``rows`` came back ordered by id, so the last element of a
            # group carries its highest id.
            keeper = group[-1]
            for row in group:
                if row is keeper:
                    continue
                conn.execute(
                    sa.text(f"DELETE FROM {TABLE} WHERE id = :row_id"),
                    {"row_id": row.id},
                )
                removed.append((row.id, keeper.id))
    return removed


def duplicate_groups(conn: sa.Connection) -> list[tuple[int, int, int]]:
    """``(monitor_id, version, row_count)`` for every group still duplicated.

    Read by ``upgrade()`` as its post-dedupe safety net and by the tests to
    prove the constraint step is only ever reached on a clean table.
    """
    return [
        (row.monitor_id, row.version, row.row_count)
        for row in conn.execute(sa.text(_DUPLICATE_GROUPS_SQL)).all()
    ]


def upgrade() -> None:
    # ``op.get_bind()`` is a *sync* connection here: alembic's async env runs
    # migrations through ``connection.run_sync(do_run_migrations)``, so both
    # helpers above execute plain SQLAlchemy text SQL against it.
    bind = op.get_bind()
    # 1. Collapse any pre-fix duplicate groups first (delete the losers, keep
    #    the highest id) so the constraint below can be created on a populated
    #    database. On a healthy database this finds nothing and changes no row.
    dedupe_duplicate_versions(bind)
    # 2. Verify the collapse actually emptied every duplicate group. Without
    #    this the constraint step would fail with an opaque IntegrityError
    #    that takes the whole `alembic upgrade head` down with it; the explicit
    #    error names the groups instead.
    remaining = duplicate_groups(bind)
    if remaining:
        raise RuntimeError(
            "monitor_revisions still holds duplicate (monitor_id, version) "
            f"groups after dedupe; refusing to add {CONSTRAINT_NAME}: "
            f"{remaining[:20]}"
        )
    # 3. Only now can the constraint be added: every (monitor, version) pair
    #    has exactly one row. ``batch_alter_table`` is a pass-through on
    #    PostgreSQL and a copy-and-rebuild on SQLite, which cannot ALTER a
    #    constraint in place.
    with op.batch_alter_table(TABLE) as batch_op:
        batch_op.create_unique_constraint(CONSTRAINT_NAME, list(CONSTRAINT_COLUMNS))
    # 4. Drop the non-unique index the unique constraint now covers exactly.
    #    Ordered last so the table is never left without an index over
    #    (monitor_id, version).
    op.drop_index(REPLACED_INDEX_NAME, table_name=TABLE)


def downgrade() -> None:
    # Deleted duplicate rows are deliberately NOT restored (module
    # docstring): after the downgrade a concurrent writer could legitimately
    # create another row for the same (monitor, version).
    with op.batch_alter_table(TABLE) as batch_op:
        batch_op.drop_constraint(CONSTRAINT_NAME, type_="unique")
    op.create_index(
        REPLACED_INDEX_NAME, TABLE, list(CONSTRAINT_COLUMNS)
    )
