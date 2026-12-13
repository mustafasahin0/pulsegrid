"""Issue #170: one ``incident_runbook_runs`` row per (incident, runbook).

The attach endpoint (``runbooks.py::attach_incident_runbook``) promised
"409 if already attached" with a check-then-insert guard and no database
backstop: two concurrent attaches for the same (incident, runbook) could
each observe "no run" and both insert, stacking a second ``in_progress``
run beside the first — two live checklists for one runbook, with the
run-list endpoint showing both. The same race applies between a manual
attach and ``auto_attach_runbooks`` / the incident-template declare path
(running concurrently with a manual attach on a fresh incident).

``create_unique_constraint`` alone would **fail** on a populated database
that already holds duplicates, so this migration collapses each duplicate
group first — merging the losers' completed steps into the survivor so no
responder's checked-off work is lost — and only then adds the constraint.

The constraint is deliberately PLAIN, not partial like #169's invite
index: the 409 guard counts runs of ANY status and there is no detach or
delete-run flow, so a ``completed`` or ``abandoned`` run still blocks
re-attach and no legitimate second row exists for a pair. Both key columns
are non-nullable FKs, so there is also no NULL-semantics trap.

The keeper rule (expressed once in :func:`dedupe_duplicate_run_rows` and
executed verbatim by ``tests/test_issue170_migration_dedup.py``):

* rows are processed in ``id`` order; the oldest **in_progress** row of a
  duplicate group wins — it is the live checklist a responder may be
  working through, and deleting the only live row would silently hide
  in-flight incident-response work (the under-delivery-is-a-missed-page
  rule from 0057);
* when no row in the group is live, the oldest row overall wins (all
  groups are terminal: ``completed`` / ``abandoned``);
* the union of every row's completed-step indices (parsed with the model
  property's semantics — malformed JSON reads as empty, non-int entries
  dropped) is written to the keeper's ``completed_steps_json``, and only
  when it differs from what the keeper already holds;
* the keeper's ``status`` is intentionally NOT normalized: a keeper left
  ``in_progress`` with every step checked is auto-completed by the PATCH
  endpoint on its next touch, and recomputing that here would duplicate
  the router's logic against the runbook's *current* step list.

Unlike 0057 there is no child-table delete step: no foreign key in the
schema references ``incident_runbook_runs.id`` (verified across
``backend/app`` and ``backend/alembic``), so deleting losers cannot
orphan anything.

``downgrade()`` drops the constraint but does **not** restore the deleted
losers — their progress was merged into the keeper and the duplicates
could legitimately be re-created by attaching again after the downgrade
(same trade-off as 0057/0063/0064).
"""

import json
from typing import Any

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0065"
down_revision: str | None = "0064"
branch_labels = None
depends_on = None

#: Table and constraint, shared by the model's ``__table_args__`` and both
#: directions of this migration.
TABLE = "incident_runbook_runs"
CONSTRAINT_NAME = "uq_incident_runbook_runs_pair"
CONSTRAINT_COLUMNS: tuple[str, ...] = ("incident_id", "runbook_id")

#: Every row of the table in ``id`` order — the input to the keeper rule.
_SELECT_ROWS_SQL = f"""
SELECT id, incident_id, runbook_id, completed_steps_json, status
FROM {TABLE}
ORDER BY id
"""


def _parse_steps(raw: Any) -> list[int]:
    """Parse ``completed_steps_json`` exactly like the model property.

    ``IncidentRunbookRun.completed_steps`` (models.py) reads a JSON array
    of step indices, drops non-int entries, dedupes and sorts; malformed
    JSON (or a non-list document) reads as empty. The migration must apply
    the same semantics so the merged value it writes is byte-compatible
    with what the setter would produce (``json.dumps(sorted({...}))``).
    """
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return []
    if not isinstance(parsed, list):
        return []
    return sorted({i for i in parsed if isinstance(i, int)})


def dedupe_duplicate_run_rows(conn: sa.Connection) -> list[tuple[int, int]]:
    """Collapse duplicate ``(incident_id, runbook_id)`` groups for ``upgrade()``.

    Keeps one row per group (module docstring for the rule), merges the
    union of the group's completed steps into the keeper, and DELETEs each
    loser. Returns the deletions as ``(loser_id, keeper_id)`` tuples so
    callers and tests can assert on the exact rule instead of on prose.
    """
    rows = conn.execute(sa.text(_SELECT_ROWS_SQL)).all()
    groups: dict[tuple[int, int], list[Any]] = {}
    for row in rows:
        groups.setdefault((row.incident_id, row.runbook_id), []).append(row)

    removed: list[tuple[int, int]] = []
    for group in groups.values():
        if len(group) == 1:
            continue
        live = [row for row in group if row.status == "in_progress"]
        # ``rows`` came back ordered by id, so ``[0]`` is the oldest.
        keeper = live[0] if live else group[0]
        merged = sorted(
            {i for row in group for i in _parse_steps(row.completed_steps_json)}
        )
        if merged != _parse_steps(keeper.completed_steps_json):
            conn.execute(
                sa.text(f"UPDATE {TABLE} SET completed_steps_json = :steps "
                        "WHERE id = :row_id"),
                {"steps": json.dumps(merged), "row_id": keeper.id},
            )
        for row in group:
            if row is keeper:
                continue
            conn.execute(
                sa.text(f"DELETE FROM {TABLE} WHERE id = :row_id"),
                {"row_id": row.id},
            )
            removed.append((row.id, keeper.id))
    return removed


def upgrade() -> None:
    # ``op.get_bind()`` is a *sync* connection here: alembic's async env runs
    # migrations through ``connection.run_sync(do_run_migrations)``, so
    # ``dedupe_duplicate_run_rows`` executes plain SQLAlchemy text SQL
    # against it.
    bind = op.get_bind()
    # 1. Collapse any pre-fix duplicate groups first (merge progress into the
    #    keeper, delete the losers) so the constraint below can be created on
    #    a populated database. On a healthy database this finds nothing to
    #    collapse and changes no row — it still runs, and the tests assert
    #    both the empty case and the collapse rule.
    dedupe_duplicate_run_rows(bind)
    # 2. Only now can the constraint be added: every (incident, runbook) pair
    #    has exactly one row. ``batch_alter_table`` is a pass-through on
    #    PostgreSQL and a copy-and-rebuild on SQLite, which cannot ALTER a
    #    constraint in place.
    with op.batch_alter_table(TABLE) as batch_op:
        batch_op.create_unique_constraint(CONSTRAINT_NAME, list(CONSTRAINT_COLUMNS))


def downgrade() -> None:
    # Deleted duplicate rows are deliberately NOT restored (module docstring):
    # their progress was merged into the keeper's ``completed_steps_json``,
    # and after the downgrade a re-attach could legitimately create another
    # row for the pair.
    with op.batch_alter_table(TABLE) as batch_op:
        batch_op.drop_constraint(CONSTRAINT_NAME, type_="unique")
