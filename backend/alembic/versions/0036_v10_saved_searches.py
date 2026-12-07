"""V10.4: unified global search & saved queries.

Adds one table:

* ``saved_searches`` — named queries a user saves from the global
  search UI. ``query`` holds the search text and
  ``entity_types_json`` the selected entity types (a JSON array of
  strings). Rows are scoped to both an org and the user who saved
  them (``user_id`` NOT NULL): saved queries are personal, so nobody
  else — not even another user in the same org — sees or touches
  them. They die with either parent (CASCADE, mirroring
  ``memberships.user_id``).

The ``entity_types_json`` server default is a plain SQL string
literal (a JSON array), valid on both PostgreSQL and SQLite (the
in-memory pytest DB), and ``created_at`` uses ``CURRENT_TIMESTAMP``
— the same dialect-safe convention as the earlier migrations.
Strictly additive.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0036"
down_revision: str | None = "0035"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "saved_searches",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("query", sa.String(length=500), nullable=False),
        # JSON array of entity-type strings; deployments excluded from
        # the default (the search endpoint accepts all five).
        sa.Column(
            "entity_types_json",
            sa.Text(),
            nullable=False,
            server_default='["monitors","incidents","services","runbooks"]',
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index("ix_saved_searches_org_id", "saved_searches", ["org_id"])
    op.create_index("ix_saved_searches_user_id", "saved_searches", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_saved_searches_user_id", table_name="saved_searches")
    op.drop_index("ix_saved_searches_org_id", table_name="saved_searches")
    op.drop_table("saved_searches")
