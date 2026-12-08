"""V12.4: structured action items.

``action_items`` — follow-up tasks tracked per organization, optionally
linked to an incident and/or a postmortem and assignable to an org member.
``incident_id`` / ``postmortem_id`` / ``owner_user_id`` are SET NULL on
delete so an item outlives its source rows; ``org_id`` CASCADEs. The API
stamps ``completed_at`` when ``status`` flips to ``done`` and clears it
when an item is reopened; ``due_date`` is a calendar date (no time).
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0041"
down_revision: str | None = "0040"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "action_items",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "incident_id",
            sa.Integer(),
            sa.ForeignKey("incidents.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "postmortem_id",
            sa.Integer(),
            sa.ForeignKey("postmortems.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "owner_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "priority",
            sa.String(length=20),
            nullable=False,
            server_default="medium",
        ),
        sa.Column(
            "status", sa.String(length=20), nullable=False, server_default="open"
        ),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_action_items_org_id", "action_items", ["org_id"])
    op.create_index(
        "ix_action_items_incident_id", "action_items", ["incident_id"]
    )
    op.create_index(
        "ix_action_items_postmortem_id", "action_items", ["postmortem_id"]
    )
    op.create_index(
        "ix_action_items_owner_user_id", "action_items", ["owner_user_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_action_items_owner_user_id", table_name="action_items")
    op.drop_index("ix_action_items_postmortem_id", table_name="action_items")
    op.drop_index("ix_action_items_incident_id", table_name="action_items")
    op.drop_index("ix_action_items_org_id", table_name="action_items")
    op.drop_table("action_items")
