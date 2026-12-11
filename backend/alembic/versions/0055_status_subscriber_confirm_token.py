"""Issue #98: double opt-in for public status-page email subscriptions.

``POST /status/{slug}/subscribe`` (and the channel-aware public twin) used
to activate brand-new addresses immediately and to silently reactivate rows
the owner had unsubscribed — defeating opt-out for any address an attacker
could type into the form. Email subscriptions now start pending with a
single-use ``confirm_token``; the row is activated only by the confirmation
link emailed to the address, and unsubscribing clears a pending token so a
stale link can never undo an opt-out.

The column is nullable (webhook rows and already-confirmed actives hold no
token) and the unique index mirrors ``unsubscribe_token``'s. Both SQLite
and PostgreSQL allow multiple NULLs in a unique index, so pre-existing rows
migrate cleanly.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0055"
down_revision: str | None = "0054"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "status_subscribers",
        sa.Column("confirm_token", sa.String(length=64), nullable=True),
    )
    op.create_index(
        "ix_status_subscribers_confirm_token",
        "status_subscribers",
        ["confirm_token"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_status_subscribers_confirm_token", table_name="status_subscribers"
    )
    op.drop_column("status_subscribers", "confirm_token")
