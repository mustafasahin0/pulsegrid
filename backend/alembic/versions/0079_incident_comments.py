"""Incident comments and mentions.

Additive only — two new tables: ``incident_comments`` (internal,
authored comment thread per incident, soft-deleted) and
``incident_comment_mentions`` (resolved ``@[Name]:<user_id>`` mentions).
No existing table is altered. ``Base.metadata.create_all`` creates the
identical tables, so a migration-built and a ``create_all``-built
database agree; the deploy order in ``scripts/e2e-smoke.sh``
(``alembic upgrade head`` before ``up -d``) keeps ``create_all`` from
colliding.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0079"
down_revision: str | None = "0078"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "incident_comments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("org_id", sa.Integer(), nullable=False),
        sa.Column("incident_id", sa.Integer(), nullable=False),
        sa.Column("author_id", sa.Integer(), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["author_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["incident_id"], ["incidents.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["org_id"], ["organizations.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_incident_comments_org_id", "incident_comments", ["org_id"], unique=False
    )
    op.create_index(
        "ix_incident_comments_incident_id",
        "incident_comments",
        ["incident_id"],
        unique=False,
    )
    op.create_index(
        "ix_incident_comments_incident_created",
        "incident_comments",
        ["incident_id", "created_at", "id"],
        unique=False,
    )
    op.create_table(
        "incident_comment_mentions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("comment_id", sa.Integer(), nullable=False),
        sa.Column("org_id", sa.Integer(), nullable=False),
        sa.Column("mentioned_user_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["comment_id"], ["incident_comments.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["mentioned_user_id"], ["users.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["org_id"], ["organizations.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "comment_id", "mentioned_user_id", name="uq_incident_comment_mention"
        ),
    )
    op.create_index(
        "ix_incident_comment_mentions_comment_id",
        "incident_comment_mentions",
        ["comment_id"],
        unique=False,
    )
    op.create_index(
        "ix_incident_comment_mentions_mentioned_user_id",
        "incident_comment_mentions",
        ["mentioned_user_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_incident_comment_mentions_mentioned_user_id",
        table_name="incident_comment_mentions",
    )
    op.drop_index(
        "ix_incident_comment_mentions_comment_id",
        table_name="incident_comment_mentions",
    )
    op.drop_table("incident_comment_mentions")
    op.drop_index(
        "ix_incident_comments_incident_created",
        table_name="incident_comments",
    )
    op.drop_index(
        "ix_incident_comments_incident_id", table_name="incident_comments"
    )
    op.drop_index("ix_incident_comments_org_id", table_name="incident_comments")
    op.drop_table("incident_comments")
