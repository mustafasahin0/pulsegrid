"""Issue #151: one row per (org, slug) for monitor groups, runbooks, services
and incident templates.

All four routers gate slug writes with the same check-then-act probe —
``_slug_taken`` SELECTs for an existing ``(org_id, slug)`` row and only then
INSERTs/UPDATEs — with no unique constraint behind the check. Two concurrent
creates (a double-clicked dialog, a retrying client, two tabs) can each
observe "no row" and both commit, leaving the org with two rows sharing one
handle; a later PATCH can then rename a row onto a slug another row already
holds. The handlers translate the resulting :class:`~sqlalchemy.exc.IntegrityError`
into a 409, so the databases need the constraint for that translation to ever
fire (see ``monitor_groups.py`` / ``runbooks.py`` / ``services.py`` /
``incident_templates.py``).

``create_unique_constraint`` alone would **fail** on a populated database that
already holds duplicates (from the race above, or plain legacy data), so this
migration makes every ``(org_id, slug)`` pair unique first and only then adds
the constraint.

Why *rename* instead of delete (unlike migration 0057, which deletes):
none of these four tables has an ``is_active`` column — they are catalog and
config entities where every row is live — and the losers carry inbound FK
data that deletion would destroy: ``incident_runbook_runs`` CASCADEs off
``runbooks.id`` (deleting a runbook erases incident-response history),
``service_monitors`` / ``service_dependencies`` / cost items CASCADE off
``services.id``, and ``monitors.group_id`` is SET NULL off
``monitor_groups.id`` (deleting a group silently ungroups its monitors).
Renaming preserves every row and every link; it only frees the contended
handle. Nothing is deleted in either direction of this migration.

The canonical-row rule (expressed once in :func:`dedupe_table_slugs` and
executed verbatim by ``tests/test_issue151_migration_dedup.py``):

* rows are processed in ``id`` order, so the **oldest** row of a duplicate
  group keeps the original slug — first come, first served: that row is the
  handle anyone who bookmarked or linked it already resolves to, and taking
  the handle away from it would break live links (the under-delivery analog
  from #137: a silently broken handle is worse than a noisy one);
* each loser is renamed to ``<slug>-dup-<id>`` (its own primary key), which
  keeps the ``^[a-z0-9]+(?:-[a-z0-9]+)*$`` charset, is deterministic, and is
  trivially traceable back to the row it came from;
* if even that candidate is occupied (another row legitimately holds e.g.
  ``web-dup-42``), a counter tail ``-dup-<id>-<n>`` (n = 2, 3, ...) is tried
  until the pair is free — every candidate is checked against *all* original
  pairs plus every rename assigned so far, so a rename can never steal
  another row's slug, including one that was itself a duplicate before this
  migration ran. Termination is guaranteed: the occupied set is finite and
  the tails are pairwise distinct (they differ in length or in their
  digit-run, and a ``-dup-`` tail never matches the suffix of another);
* candidates are truncated to the column's 120-character width with trailing
  hyphens stripped, so the result always stays within the API's slug pattern.

``downgrade()`` drops the constraints but does **not** restore the renamed
slugs (the originals may have been legitimately re-taken in the meantime).
"""

from typing import Any

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0059"
down_revision: str | None = "0058"
branch_labels = None
depends_on = None

#: Table -> unique-constraint name, shared by the models' ``__table_args__``
#: and both directions of this migration. Insertion order is deterministic
#: (Python 3.7+ dicts), so ``upgrade()``/``downgrade()`` always touch the
#: tables in this order.
CONSTRAINTS: dict[str, str] = {
    "monitor_groups": "uq_monitor_groups_org_slug",
    "runbooks": "uq_runbooks_org_slug",
    "services": "uq_services_org_slug",
    "incident_templates": "uq_incident_templates_org_slug",
}

#: The columns the constraint covers (same for all four tables).
CONSTRAINT_COLUMNS: tuple[str, ...] = ("org_id", "slug")

#: Width of the ``slug`` column (``String(120)``) — renames never exceed it.
MAX_SLUG_LEN = 120


def _candidate_slug(stem: str, tail: str) -> str:
    """``stem`` truncated to fit ``tail`` within :data:`MAX_SLUG_LEN`.

    Trailing hyphens are stripped from the truncated part so the join with
    ``tail`` can never produce a ``--`` (the API's slug pattern forbids
    empty segments), and the result always fits the column width.
    """
    truncated = stem[: MAX_SLUG_LEN - len(tail)].rstrip("-")
    return truncated + tail


def dedupe_table_slugs(
    conn: sa.Connection, table: str
) -> list[tuple[int, str, str]]:
    """Rename duplicate-slug losers so ``upgrade()`` can add the constraint.

    Reads ``(id, org_id, slug)`` for every row of ``table`` ordered by ``id``,
    keeps the oldest row of each ``(org_id, slug)`` group untouched, and
    UPDATEs each loser to a collision-safe ``<slug>-dup-<id>`` variant
    (counter tail on collision). Nothing is ever deleted. Returns the renames
    as ``(row_id, old_slug, new_slug)`` tuples so callers and tests can
    assert on the exact rule.
    """
    rows = conn.execute(
        sa.text(f"SELECT id, org_id, slug FROM {table} ORDER BY id")
    ).all()
    # Every pair any original row holds: a rename may never take one of
    # these, even when the holder is itself a duplicate loser.
    occupied: set[tuple[Any, Any]] = {(row.org_id, row.slug) for row in rows}
    seen: set[tuple[Any, Any]] = set()
    renames: list[tuple[int, str, str]] = []
    for row in rows:
        key = (row.org_id, row.slug)
        if key in seen:
            # Loser: this pair was already claimed by a lower-id (older) row.
            stem = row.slug
            tail = f"-dup-{row.id}"
            candidate = _candidate_slug(stem, tail)
            counter = 2
            while (row.org_id, candidate) in occupied:
                tail = f"-dup-{row.id}-{counter}"
                candidate = _candidate_slug(stem, tail)
                counter += 1
            conn.execute(
                sa.text(f"UPDATE {table} SET slug = :slug WHERE id = :row_id"),
                {"slug": candidate, "row_id": row.id},
            )
            occupied.add((row.org_id, candidate))
            renames.append((row.id, stem, candidate))
        else:
            seen.add(key)
    return renames


def upgrade() -> None:
    # ``op.get_bind()`` is a *sync* connection here: alembic's async env runs
    # migrations through ``connection.run_sync(do_run_migrations)``, so
    # ``dedupe_table_slugs`` executes plain SQLAlchemy text SQL against it.
    bind = op.get_bind()
    for table, constraint_name in CONSTRAINTS.items():
        # 1. Free the contended handles first (rename losers; delete nothing),
        #    so the constraint below can be created on a populated database.
        dedupe_table_slugs(bind, table)
        # 2. Only now can the constraint be added: every (org_id, slug) pair
        #    is unique. ``batch_alter_table`` is a pass-through on PostgreSQL
        #    and a copy-and-rebuild on SQLite, which cannot ALTER a constraint
        #    in place.
        with op.batch_alter_table(table) as batch_op:
            batch_op.create_unique_constraint(
                constraint_name, list(CONSTRAINT_COLUMNS)
            )


def downgrade() -> None:
    # Renamed slugs are deliberately NOT restored (module docstring): the
    # originals may have been legitimately re-taken after this migration ran,
    # and undoing renames could collide with rows created in the meantime.
    for table, constraint_name in CONSTRAINTS.items():
        with op.batch_alter_table(table) as batch_op:
            batch_op.drop_constraint(constraint_name, type_="unique")
