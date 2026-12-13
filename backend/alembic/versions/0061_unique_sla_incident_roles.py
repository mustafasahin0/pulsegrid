"""Issue #154: one row per (org, severity) SLA policy and per
(incident, role) assignment.

``create_sla_policy`` and ``assign_incident_role`` gate writes with the same
check-then-act probe — a SELECT for an existing row, and only then an INSERT
— with no unique constraint behind either check. Two concurrent creates of
the same pair (a double-clicked dialog, a retrying client, two tabs) can
each observe "no row" and both commit. Unlike a link table, the damage here
is silent *misrouting*, not just a twin row: ``incidents.py``'s metrics build
``{severity: policy}`` and the last row read wins, so ack/resolve targets
become whichever duplicate happened to be read last, and PATCH/DELETE on one
leaves the other governing. The role board duplicates the same way — two
``commander`` rows, and a later DELETE of one leaves the other assignment
standing. Both writers get 201 and the documented 409 invariant is broken
with no error anywhere. The handlers translate the resulting
:class:`~sqlalchemy.exc.IntegrityError` into a 409 (savepoint pattern from
#150/#153), so the databases need the constraints for that translation to
ever fire.

``create_unique_constraint`` alone would **fail** on a populated database
that already holds duplicates (from the race above, or plain legacy data),
so this migration makes every pair unique first and only then adds the
constraint.

Why *delete* the losers (0059 renamed slugs; 0060 deleted link rows):

* no table holds a foreign key to ``sla_policies.id`` or
  ``incident_roles.id`` — the only references anywhere in the backend are
  read-side joins through the pair columns themselves (``incidents.py``
  selects policies by ``org_id``/``severity``; the role board lists by
  ``incident_id``). Nothing orphaned, nothing cascaded;
* renaming is not available: 0059 could rename because a slug loser had an
  alternative unique value to move to. The constraint here is on the pair
  itself — a duplicate ``critical`` policy or a duplicate ``commander``
  assignment has no distinct second value to become, so its only possible
  fate under the constraint is deletion;
* the loser's own columns are *not* always redundant with the survivor's,
  and this migration does not pretend otherwise. A duplicate SLA-policy row
  can carry different ``ack_target_minutes``/``resolve_target_minutes``, and
  a duplicate role row can name a different ``user_id``. Both residuals are
  deliberate and documented below.

The canonical-row rule (expressed once in :func:`dedupe_table_pairs` and
executed verbatim by ``tests/test_issue154_migration_dedup.py``):

* a row is a loser exactly when an OLDER row (smaller ``id``) holds the same
  pair, so the **oldest** row of each duplicate group survives — first come,
  first served, the same rule 0059 applies to slugs and 0060 to link pairs;
* the survivor keeps its own remaining column values: the oldest policy's
  targets win, the oldest assignment's ``user_id``/``assigned_at`` win.

**Under-delivery guarantee.** Neither table has an ``is_active`` flag, and
the rule above cannot delete an org's or an incident's *only* row for a pair:
a row is deleted only when a strictly older row already holds that same
pair, so every duplicate group keeps at least one survivor. An org that had
two ``critical`` policies still has one afterwards — the metrics sweep keeps
finding a target and keeps paging. (Contrast the subscriber-notification
case, where dropping the only ACTIVE row would silence a delivery: this
dedupe structurally cannot do that.)

Documented residuals, deliberately out of scope:

* a duplicate SLA-policy group that disagreed on its targets loses the
  loser's targets. The survivor's (oldest) targets govern until someone
  PATCHes them — the policy row is editable, so the org can recover its
  intended numbers without a migration;
* a duplicate role-assignment group that named different users loses the
  loser's assignee. The oldest assignment's user keeps the role. This is
  recoverable through the documented flow (reassign = delete-then-assign,
  per ``incident_roles.py``'s module docstring) and is strictly better than
  the alternative, which is two live ``commander`` rows and a role board
  whose DELETE leaves the other standing;
* audit-log rows for the deleted rows are left in place. The audit trail is
  append-only history; rewriting it to match the dedupe would destroy the
  evidence of the race that caused the duplicates.

``downgrade()`` drops the constraints but does **not** restore the deleted
rows (the survivor already holds the pair; re-inserting a loser would
recreate exactly the duplicates this migration removed).
"""


import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0061"
down_revision: str | None = "0060"
branch_labels = None
depends_on = None

#: Table -> unique-constraint name, shared by the models' ``__table_args__``
#: and both directions of this migration. Insertion order is deterministic
#: (Python 3.7+ dicts), so ``upgrade()``/``downgrade()`` always touch the
#: tables in this order.
CONSTRAINTS: dict[str, str] = {
    "sla_policies": "uq_sla_policies_pair",
    "incident_roles": "uq_incident_roles_pair",
}

#: Table -> the columns its constraint covers. Both are two-column pairs,
#: but the pairs differ (an org-scoped severity vs. an incident-scoped role).
CONSTRAINT_COLUMNS: dict[str, tuple[str, ...]] = {
    "sla_policies": ("org_id", "severity"),
    "incident_roles": ("incident_id", "role"),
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
