"""Issue #169: at most one live pending invite per (org, mailbox).

``POST /orgs/invites`` guards duplicate pending invites in application code
only, and the guard is conditional: it rejects a pending invite for the
mailbox solely while that invite is *unexpired* (re-inviting after expiry is
deliberate). Between the guard SELECT and the committing INSERT there is a
check-then-act window with no database-layer backstop — ``org_invites`` had
no unique index — so two concurrent creators could both pass the guard and
both pending invites would commit silently, leaving the invitee with two
live tokens for one mailbox.

This migration adds the backstop as a **partial** unique index on
``(org_id, lower(email))`` restricted to rows that are neither accepted nor
superseded:

* a plain unique constraint would be a **regression**: the guard deliberately
  allows a fresh invite once the previous one expires, and the second INSERT
  would then collide with the expired row and 500 (there is no global
  ``IntegrityError`` handler);
* the predicate references columns only — no ``now()`` — because PostgreSQL
  index predicates must be immutable; expiry is handled by the application
  (``create_invite`` marks the mailbox's expired pendings superseded inside
  the same SAVEPOINT as its INSERT), not by the index;
* ``lower(email)`` matches the create guard's mailbox semantics (#88
  canonicalization; legacy rows may carry mixed case).

A new nullable ``superseded_at`` column marks displaced rows. Pre-fix
databases can already hold several unaccepted rows for one
(org, mailbox) — the index cannot be created while such rows exist — so,
like 0063 and 0059 before it, this migration **dedupes first and constrains
second**, and the losers are *marked superseded, never deleted*: an accepted
row is history, a superseded row records that a newer invite displaced it,
and deleting either would destroy data an auditor (or the invitee, in the
expired-but-never-re-invited case) could still need. Nothing is deleted in
either direction of this migration.

The keeper rule (expressed once in :func:`dedupe_pending_invites` and
executed verbatim by ``tests/test_issue169_migration_dedupe.py``):

* only rows that are unaccepted **and** not already superseded are considered
  (accepted rows are history; superseded rows already hold no index slot);
* rows are grouped by ``(org_id, lower(email))`` — the index's exact key;
* within a group the keeper is the row with the greatest
  ``(expires_at, id)``: the one that lives longest wins (a live row always
  out-expires an expired one under the fixed 7-day TTL), ties break by
  recency. An all-expired group keeps its newest row — its token is already
  dead (accept returns 410), but it still holds the mailbox's index slot,
  exactly as it would between expiry and the next deliberate re-invite,
  which supersedes it and inserts a fresh row.

``downgrade()`` drops the index and the column but does **not** un-mark the
superseded rows: newer invites may have legitimately superseded different
rows in the meantime, and the pre-migration state had no invariant to
restore (same trade-off as 0059/0063 not restoring renamed rows).
"""

from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0064"
down_revision: str | None = "0063"
branch_labels = None
depends_on = None

#: The partial unique index DDL, shared by ``upgrade()`` and asserted
#: (modulo whitespace) against the compiled ``Index("uq_org_invite_pending")``
#: in ``OrgInvite.__table_args__`` by ``tests/test_issue169_migration_dedupe.py``.
#: The two must not drift: the model's ``create_all`` (tests) and this raw DDL
#: (migrated databases) have to enforce the identical invariant.
PENDING_UNIQUE_INDEX_SQL = (
    "CREATE UNIQUE INDEX uq_org_invite_pending "
    "ON org_invites (org_id, lower(email)) "
    "WHERE accepted_at IS NULL AND superseded_at IS NULL"
)

#: Marks one displaced row superseded. ``marked_at`` carries an explicit
#: ``DateTime`` type so both dialects bind a properly formatted timestamp
#: (raw drivers do not all adapt Python datetimes).
_MARK_SUPERSEDED_SQL = sa.text(
    "UPDATE org_invites SET superseded_at = :marked_at WHERE id = :row_id"
).bindparams(
    sa.bindparam("marked_at", type_=sa.DateTime(timezone=True)),
    sa.bindparam("row_id", type_=sa.Integer),
)


def dedupe_pending_invites(conn: sa.Connection) -> list[tuple[int, int]]:
    """Mark all but the newest live pending invite superseded, per mailbox.

    Reads the index-relevant rows (unaccepted **and** not already superseded)
    in ``id`` order, groups them by the index's exact key
    ``(org_id, lower(email))``, keeps the group's greatest
    ``(expires_at, id)`` row untouched, and UPDATEs every loser's
    ``superseded_at`` to the same timestamp. Nothing is ever deleted. Returns
    the marks as ``(loser_id, keeper_id)`` tuples so callers and tests can
    assert on the exact rule.
    """
    stmt = (
        sa.text(
            "SELECT id, org_id, email, expires_at FROM org_invites "
            "WHERE accepted_at IS NULL AND superseded_at IS NULL "
            "ORDER BY id"
        ).columns(
            sa.Column("id", sa.Integer),
            sa.Column("org_id", sa.Integer),
            sa.Column("email", sa.String),
            sa.Column("expires_at", sa.DateTime(timezone=True)),
        )
    )
    rows = conn.execute(stmt).all()

    groups: dict[tuple[int, str], list[Any]] = {}
    for row in rows:
        groups.setdefault((row.org_id, row.email.lower()), []).append(row)

    marked_at = datetime.now(UTC)
    marked: list[tuple[int, int]] = []
    for group in groups.values():
        if len(group) == 1:
            continue
        # The row that lives longest wins; ties break by recency (id order).
        keeper = max(group, key=lambda row: (row.expires_at, row.id))
        for row in group:
            if row is keeper:
                continue
            conn.execute(
                _MARK_SUPERSEDED_SQL, {"marked_at": marked_at, "row_id": row.id}
            )
            marked.append((row.id, keeper.id))
    return marked


def upgrade() -> None:
    # 1. The marker column must exist before the dedupe can write it.
    op.add_column(
        "org_invites",
        sa.Column("superseded_at", sa.DateTime(timezone=True), nullable=True),
    )
    # 2. ``op.get_bind()`` is a *sync* connection here: alembic's async env
    #    runs migrations through ``connection.run_sync(do_run_migrations)``,
    #    so :func:`dedupe_pending_invites` executes plain SQLAlchemy text SQL
    #    against it. Free the mailbox slots first (mark losers superseded;
    #    delete nothing) so the index below can be created on a populated
    #    database that already holds pre-fix duplicates.
    bind = op.get_bind()
    dedupe_pending_invites(bind)
    # 3. Only now can the partial unique index be created: every
    #    (org, mailbox) group holds at most one row inside its predicate.
    op.execute(PENDING_UNIQUE_INDEX_SQL)


def downgrade() -> None:
    op.drop_index("uq_org_invite_pending")
    # Superseded rows are deliberately NOT un-marked (module docstring):
    # newer invites may have legitimately displaced different rows since.
    # ``batch_alter_table`` is a pass-through on PostgreSQL and a
    # copy-and-rebuild on SQLite, which cannot DROP COLUMN in place on old
    # versions.
    with op.batch_alter_table("org_invites") as batch_op:
        batch_op.drop_column("superseded_at")
