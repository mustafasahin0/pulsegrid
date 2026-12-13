"""Issue #153: one row per (service, monitor) link and per (service,
depends_on_service) dependency edge.

``link_monitor`` and ``create_dependency`` gate writes with the same
check-then-act probe — a SELECT for an existing pair row, and only then an
INSERT — with no unique constraint behind either check (unlike #150's
``uq_monitor_dependencies_pair``, whose missing catch turned the race loser
into a 500; here nothing rejected anything at all). Two concurrent creates
of the same pair (a double-clicked dialog, a retrying client, two tabs) can
each observe "no row" and both commit, silently persisting a duplicate row
the API's own 409 promises cannot exist. The handlers translate the
resulting :class:`~sqlalchemy.exc.IntegrityError` into a 409 (savepoint
pattern from #150), so the databases need the constraints for that
translation to ever fire.

``create_unique_constraint`` alone would **fail** on a populated database
that already holds duplicates (from the race above, or plain legacy data),
so this migration makes every pair unique first and only then adds the
constraint.

Why *delete* the losers (unlike migration 0059, which renames): no table
holds a foreign key to ``service_monitors.id`` or ``service_dependencies.id``
— the only references anywhere in the backend are read-side joins through
the pair columns themselves (``cost_profiles.py`` and ``deployments.py``
map monitors to their services via these link rows). A duplicate link/edge
carries no unique data of its own: the pair IS its identity, so the loser
holds nothing the survivor does not. (0059 renamed because slug losers
carried inbound FK data — run history, cost items — that deletion would
destroy; that argument does not apply here.)

The canonical-row rule (expressed once in :func:`dedupe_table_pairs` and
executed verbatim by ``tests/test_issue153_migration_dedup.py``):

* a row is a loser exactly when an OLDER row (smaller ``id``) holds the
  same pair, so the **oldest** row of each duplicate group survives —
  first come, first served, the same rule 0059 applies to slugs;
* for ``service_dependencies`` a duplicate group can disagree on
  ``relationship_type`` (``hard``/``soft`` are set at create time and never
  updated afterwards); the survivor keeps its own value, i.e. the oldest
  edge's relationship type wins.

Known residual, deliberately out of scope: dedupe does NOT repair
pre-existing CYCLES. Opposite edges (A→B and B→A) are distinct pairs, so
both survive dedupe and a cycle committed by the pre-fix race stays in the
data. Closing that window is the handlers' job (#153's row lock plus
post-flush cycle re-check in ``create_dependency``); the graph walks already
survive a persisted cycle via their visited sets, and deleting one edge of a
live cycle would be a guess about which direction the org meant.

``downgrade()`` drops the constraints but does **not** restore the deleted
rows (the survivor already holds the pair; re-inserting a loser would
recreate exactly the duplicates this migration removed).
"""


import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0060"
down_revision: str | None = "0059"
branch_labels = None
depends_on = None

#: Table -> unique-constraint name, shared by the models' ``__table_args__``
#: and both directions of this migration. Insertion order is deterministic
#: (Python 3.7+ dicts), so ``upgrade()``/``downgrade()`` always touch the
#: tables in this order.
CONSTRAINTS: dict[str, str] = {
    "service_monitors": "uq_service_monitors_pair",
    "service_dependencies": "uq_service_dependencies_pair",
}

#: Table -> the columns its constraint covers (the two tables differ here,
#: unlike 0059's single shared pair).
CONSTRAINT_COLUMNS: dict[str, tuple[str, ...]] = {
    "service_monitors": ("service_id", "monitor_id"),
    "service_dependencies": ("service_id", "depends_on_service_id"),
}


def dedupe_table_pairs(conn: sa.Connection, table: str) -> list[int]:
    """Delete duplicate-pair losers so ``upgrade()`` can add the constraint.

    A row is a loser exactly when an older row (smaller ``id``) holds the
    same value for both constraint columns, so the oldest row of every
    duplicate group survives untouched. Losers are DELETEd by explicit id
    (no cascade surprises — nothing references these tables' row ids, see
    the module docstring). Idempotent: a clean table selects no losers and
    deletes nothing. Returns the deleted ids in ``id`` order so callers and
    tests can assert on the exact rule.
    """
    col_a, col_b = CONSTRAINT_COLUMNS[table]
    loser_ids: list[int] = [
        row_id
        for (row_id,) in conn.execute(
            sa.text(
                f"SELECT t.id FROM {table} AS t WHERE EXISTS ("
                f"SELECT 1 FROM {table} AS k"
                f" WHERE k.{col_a} = t.{col_a}"
                f" AND k.{col_b} = t.{col_b}"
                f" AND k.id < t.id"
                f") ORDER BY t.id"
            )
        ).all()
    ]
    for row_id in loser_ids:
        conn.execute(
            sa.text(f"DELETE FROM {table} WHERE id = :row_id"),
            {"row_id": row_id},
        )
    return loser_ids


def upgrade() -> None:
    # ``op.get_bind()`` is a *sync* connection here: alembic's async env runs
    # migrations through ``connection.run_sync(do_run_migrations)``, so
    # ``dedupe_table_pairs`` executes plain SQLAlchemy text SQL against it.
    bind = op.get_bind()
    for table, constraint_name in CONSTRAINTS.items():
        # 1. Delete the duplicate losers first (oldest row per pair keeps
        #    the pair — module docstring), so the constraint below can be
        #    created on a populated database.
        dedupe_table_pairs(bind, table)
        # 2. Only now can the constraint be added: every pair is unique.
        #    ``batch_alter_table`` is a pass-through on PostgreSQL and a
        #    copy-and-rebuild on SQLite, which cannot ALTER a constraint in
        #    place.
        with op.batch_alter_table(table) as batch_op:
            batch_op.create_unique_constraint(
                constraint_name, list(CONSTRAINT_COLUMNS[table])
            )


def downgrade() -> None:
    # Deleted losers are deliberately NOT restored (module docstring): the
    # surviving oldest row already holds the pair, and re-inserting a loser
    # would recreate exactly the duplicates this migration removed.
    for table, constraint_name in CONSTRAINTS.items():
        with op.batch_alter_table(table) as batch_op:
            batch_op.drop_constraint(constraint_name, type_="unique")
