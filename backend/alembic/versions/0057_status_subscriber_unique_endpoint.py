"""Issue #137: one row per (org, channel, endpoint) status subscriber.

Both public subscribe routers deduplicated by check-then-insert — SELECT the
``(org_id, channel, endpoint)`` row, INSERT only when none exists — with no
constraint behind the check. Two concurrent subscribes for the same address
(double-click, a retrying client, or deliberate parallel posts: both endpoints
are unauthenticated and only per-IP rate limited) could each observe "no row"
and both insert, stacking duplicates that duplicate every incident broadcast
and defeat opt-out, because unsubscribing through one copy's token leaves the
other active.

``op.create_unique_constraint`` alone would **fail** on a populated database
that already holds duplicates, so this migration collapses each duplicate
group first and only then adds the constraint. Which row survives is a
deliberate choice, not "the first one" (:data:`_LOSER_IDS_SQL` is the rule,
expressed once and executed verbatim by
``tests/test_issue137_migration_dedup.py``):

1. an **active** row always wins, and the *oldest* of them — its
   ``unsubscribe_token`` is the one already printed in past incident emails,
   and dropping it would silently stop delivery to a real subscriber (this is
   an alerting path: over-delivery is noisy, under-delivery is a missed page);
2. failing that, a row still **pending double opt-in** (#98) wins over an
   opted-out one, and the *newest* of those — re-subscribing rotates
   ``confirm_token``, so the newest row's token is the link in the most recent
   confirmation email, and keeping it preserves an opt-in that is still in
   flight rather than orphaning it;
3. failing that — every row in the group opted out — the *oldest* record is
   kept, preserving ``created_at`` and the original ``unsubscribe_token``.

The survivor's own ``confirm_token`` is left exactly as it is: rotating it
here would invalidate the very link rule 2 exists to preserve. A loser's
``subscriber_notifications`` rows are deleted explicitly rather than relying
on the FK's ``ON DELETE CASCADE`` — SQLite does not enforce foreign keys
unless a connection opts in, so the cascade cannot be assumed.
"""


from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0057"
down_revision: str | None = "0056"
branch_labels = None
depends_on = None

#: The constraint name, shared by the model's ``__table_args__`` and both
#: directions of this migration.
CONSTRAINT_NAME = "uq_status_subscribers_org_channel_endpoint"

#: Every ``status_subscribers.id`` that is NOT the survivor of its
#: ``(org_id, channel, endpoint)`` group — the rows this migration deletes.
#:
#: The ``ORDER BY`` *is* the survivor rule documented above (rank 1 active,
#: rank 2 pending, rank 3 opted out; oldest active / oldest opted-out, newest
#: pending), and ``rn > 1`` keeps exactly one row per group. Window functions
#: need SQLite >= 3.25 (2018) and PostgreSQL 8.4+, so both dialects this repo
#: runs (Postgres 16 in production, SQLite for local tests) evaluate it.
_LOSER_IDS_SQL = """
SELECT id FROM (
    SELECT
        id,
        ROW_NUMBER() OVER (
            PARTITION BY org_id, channel, endpoint
            ORDER BY
                CASE
                    WHEN is_active THEN 0
                    WHEN confirm_token IS NOT NULL AND confirm_token <> ''
                        THEN 1
                    ELSE 2
                END,
                CASE
                    WHEN is_active THEN id
                    WHEN confirm_token IS NOT NULL AND confirm_token <> ''
                        THEN -id
                    ELSE id
                END
        ) AS rn
    FROM status_subscribers
) AS duplicate_ranking
WHERE rn > 1
"""

#: The two deletes, in the order ``upgrade()`` issues them. Kept as module
#: constants so the test suite executes this exact SQL against a populated
#: table instead of asserting on the rule in prose.
_DELETE_LOSER_NOTIFICATIONS_SQL = (
    "DELETE FROM subscriber_notifications "
    f"WHERE subscriber_id IN ({_LOSER_IDS_SQL})"
)
_DELETE_DUPLICATE_SUBSCRIBERS_SQL = (
    f"DELETE FROM status_subscribers WHERE id IN ({_LOSER_IDS_SQL})"
)


def upgrade() -> None:
    # 1. Drop the losers' broadcast rows first: ``subscriber_notifications``
    #    references ``status_subscribers.id`` with ``ON DELETE CASCADE``, but
    #    SQLite only enforces foreign keys when a connection opts in (this
    #    repo's engine does not), so the cascade cannot be relied on here and
    #    deleting the parents first would orphan their delivery rows.
    op.execute(_DELETE_LOSER_NOTIFICATIONS_SQL)
    # 2. Collapse the duplicate groups themselves.
    op.execute(_DELETE_DUPLICATE_SUBSCRIBERS_SQL)
    # 3. Only now can the constraint be added: every group has one row.
    #    ``batch_alter_table`` is a pass-through on PostgreSQL and a
    #    copy-and-rebuild on SQLite, which cannot ALTER a constraint in place.
    with op.batch_alter_table("status_subscribers") as batch_op:
        batch_op.create_unique_constraint(
            CONSTRAINT_NAME, ["org_id", "channel", "endpoint"]
        )


def downgrade() -> None:
    with op.batch_alter_table("status_subscribers") as batch_op:
        batch_op.drop_constraint(CONSTRAINT_NAME, type_="unique")
