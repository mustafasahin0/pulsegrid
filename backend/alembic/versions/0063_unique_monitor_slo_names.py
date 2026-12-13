"""Issue #180: one row per (org, monitor name) and per (monitor, SLO name).

The config-as-code importer resolves monitors by name: it builds a
``{name: Monitor}`` dict from the org's rows and updates whichever row the
dict keeps for a given spec name. With duplicate names in one org the dict
collapses them and the importer silently updates an *arbitrary* row — the
unordered query result decides which monitor gets rewritten. The same class
of bug applies to SLO names within one monitor (``{(monitor_id, name): Slo}``).

The API routers gate name writes with the same check-then-act probe pattern
as the #151 slug guards (``_monitor_name_taken`` / ``_slo_name_taken``),
translating the resulting :class:`~sqlalchemy.exc.IntegrityError` into a 409,
so the databases need the unique constraint for that translation to ever
fire (see ``monitors.py`` / ``slos.py``).

``create_unique_constraint`` alone would **fail** on a populated database
that already holds duplicates (legacy data from before the guards existed),
so this migration makes every name unique first and only then adds the
constraint.

Why *rename* instead of delete (same reasoning as 0059): monitors carry
inbound FK data that deletion would destroy (``check_results`` /
``incidents`` / ``slo_targets`` CASCADE off ``monitors.id`` — deleting a
monitor erases its whole history), and the loser may be the only row an
alerting path still references. Renaming preserves every row and every
link; it only frees the contended name. Nothing is deleted in either
direction of this migration.

The keeper rule (expressed once in :func:`dedupe_table_names` and executed
verbatim by ``tests/test_issue180_migration_dedup.py``):

* rows are processed in ``id`` order;
* **monitors** keep the name on the row that should keep paging: the
  lowest-id **active** row when the duplicate group has at least one active
  row, otherwise the lowest-id row overall. A silently deactivated monitor
  that kept the name would leave the config importer updating a row that is
  not being checked, while the live monitor loses its identity — the
  under-delivery analog from #137 (a missed page is worse than a noisy
  one). This is a deliberate, documented deviation from 0059's
  oldest-first rule, which was safe only because those tables have no
  ``is_active`` column;
* **slo_targets** have no ``is_active`` column, so the oldest row of each
  ``(monitor_id, name)`` group keeps the name (oldest-first, like 0059);
* each loser is renamed to ``<name>-dup-<id>`` (its own primary key), which
  is deterministic and trivially traceable back to the row it came from;
* if even that candidate is occupied (another row legitimately holds e.g.
  ``web-dup-42``), a counter tail ``-dup-<id>-<n>`` (n = 2, 3, ...) is tried
  until the pair is free — every candidate is checked against *all* original
  pairs plus every rename assigned so far, so a rename can never steal
  another row's name, including one that was itself a duplicate before this
  migration ran. Termination is guaranteed: the occupied set is finite and
  the tails are pairwise distinct;
* candidates are truncated to the column's 120-character width with trailing
  hyphens stripped, so the result always fits the column width.

``downgrade()`` drops the constraints but does **not** restore the renamed
names (the originals may have been legitimately re-taken in the meantime —
same trade-off as 0059).
"""

from typing import Any

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0063"
down_revision: str | None = "0062"
branch_labels = None
depends_on = None

#: Table -> (unique-constraint name, key columns), shared by the models'
#: ``__table_args__`` and both directions of this migration. Insertion order
#: is deterministic (Python 3.7+ dicts), so ``upgrade()``/``downgrade()``
#: always touch the tables in this order.
CONSTRAINTS: dict[str, tuple[str, tuple[str, ...]]] = {
    "monitors": ("uq_monitors_org_name", ("org_id", "name")),
    "slo_targets": ("uq_slo_targets_monitor_name", ("monitor_id", "name")),
}

#: Tables whose keeper rule prefers an ``is_active`` row (monitors only —
#: ``slo_targets`` has no such column, so it falls back to oldest-first).
ACTIVE_AWARE_TABLES: frozenset[str] = frozenset({"monitors"})

#: Width of the ``name`` column (``String(120)``) — renames never exceed it.
MAX_NAME_LEN = 120


def _candidate_name(stem: str, tail: str) -> str:
    """``stem`` truncated to fit ``tail`` within :data:`MAX_NAME_LEN`.

    Trailing hyphens are stripped from the truncated part so the join with
    ``tail`` can never produce a ``--``, and the result always fits the
    column width.
    """
    truncated = stem[: MAX_NAME_LEN - len(tail)].rstrip("-")
    return truncated + tail


def dedupe_table_names(
    conn: sa.Connection,
    table: str,
    *,
    key_columns: tuple[str, ...],
    active_column: str | None = None,
) -> list[tuple[int, str, str]]:
    """Rename duplicate-name losers so ``upgrade()`` can add the constraint.

    Reads ``(id, *key_columns[, active_column])`` for every row of ``table``
    ordered by ``id``, keeps one row of each duplicate group untouched (the
    lowest-id active row when ``active_column`` is given and the group has an
    active row, otherwise the lowest-id row), and UPDATEs each loser to a
    collision-safe ``<name>-dup-<id>`` variant (counter tail on collision).
    Nothing is ever deleted. Returns the renames as ``(row_id, old_name,
    new_name)`` tuples so callers and tests can assert on the exact rule.
    """
    name_column = key_columns[-1]
    scope_columns = key_columns[:-1]
    selected = ["id", *key_columns]
    if active_column:
        selected.append(active_column)
    cols = ", ".join(selected)
    rows = conn.execute(sa.text(f"SELECT {cols} FROM {table} ORDER BY id")).all()

    def _scope(row: Any) -> tuple[Any, ...]:
        """The group part of a row's key (org_id, or monitor_id)."""
        return tuple(getattr(row, col) for col in scope_columns)

    # Every (scope, name) pair any original row holds: a rename may never
    # take one of these, even when the holder is itself a duplicate loser.
    occupied: set[tuple[Any, ...]] = {
        (*_scope(row), getattr(row, name_column)) for row in rows
    }
    groups: dict[tuple[Any, ...], list[Any]] = {}
    for row in rows:
        groups.setdefault(
            (*_scope(row), getattr(row, name_column)), []
        ).append(row)

    renames: list[tuple[int, str, str]] = []
    for group in groups.values():
        if len(group) == 1:
            continue
        if active_column and any(bool(getattr(row, active_column)) for row in group):
            # Keep the name on the row that should keep paging: the lowest-id
            # active row (rows are ordered by id).
            keeper = next(row for row in group if bool(getattr(row, active_column)))
        else:
            keeper = group[0]
        stem = getattr(keeper, name_column)
        for row in group:
            if row is keeper:
                continue
            tail = f"-dup-{row.id}"
            candidate = _candidate_name(stem, tail)
            counter = 2
            while (*_scope(row), candidate) in occupied:
                tail = f"-dup-{row.id}-{counter}"
                candidate = _candidate_name(stem, tail)
                counter += 1
            conn.execute(
                sa.text(f"UPDATE {table} SET {name_column} = :name WHERE id = :row_id"),
                {"name": candidate, "row_id": row.id},
            )
            occupied.add((*_scope(row), candidate))
            renames.append((row.id, stem, candidate))
    return renames


def upgrade() -> None:
    # ``op.get_bind()`` is a *sync* connection here: alembic's async env runs
    # migrations through ``connection.run_sync(do_run_migrations)``, so
    # ``dedupe_table_names`` executes plain SQLAlchemy text SQL against it.
    bind = op.get_bind()
    for table, (constraint_name, key_columns) in CONSTRAINTS.items():
        # 1. Free the contended names first (rename losers; delete nothing),
        #    so the constraint below can be created on a populated database.
        dedupe_table_names(
            bind,
            table,
            key_columns=key_columns,
            active_column="is_active" if table in ACTIVE_AWARE_TABLES else None,
        )
        # 2. Only now can the constraint be added: every name is unique within
        #    its scope. ``batch_alter_table`` is a pass-through on PostgreSQL
        #    and a copy-and-rebuild on SQLite, which cannot ALTER a constraint
        #    in place.
        with op.batch_alter_table(table) as batch_op:
            batch_op.create_unique_constraint(constraint_name, list(key_columns))


def downgrade() -> None:
    # Renamed names are deliberately NOT restored (module docstring): the
    # originals may have been legitimately re-taken after this migration ran,
    # and undoing renames could collide with rows created in the meantime.
    for table, (constraint_name, _key_columns) in CONSTRAINTS.items():
        with op.batch_alter_table(table) as batch_op:
            batch_op.drop_constraint(constraint_name, type_="unique")
