"""V8.4: incident templates & quick-declare workflows.

Adds one table:

* ``incident_templates`` — a reusable incident declaration blueprint per
  org: the default title/severity/message a quick-declare opens an
  incident with, whether the initial update is public, and an optional
  default runbook that gets attached automatically when an incident is
  declared from the template. ``slug`` is unique within the org
  (enforced at the API layer, same convention as runbooks in V7.1).

Strictly additive; safe on both PostgreSQL and SQLite.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0028"
down_revision: str | None = "0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # SQLite stores booleans as integers; PostgreSQL accepts the literal.
    bool_default = (
        sa.text("true")
        if op.get_bind().dialect.name == "postgresql"
        else sa.text("1")
    )

    op.create_table(
        "incident_templates",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        # URL-safe handle, unique within the org (enforced at the API layer).
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("default_title", sa.String(length=255), nullable=False),
        # critical | major | minor — fallback when declare omits one.
        sa.Column(
            "default_severity",
            sa.String(length=20),
            nullable=False,
            server_default="major",
        ),
        # Optional opening message for the initial incident update.
        sa.Column("default_message", sa.Text(), nullable=True),
        sa.Column(
            "is_public",
            sa.Boolean(),
            nullable=False,
            server_default=bool_default,
        ),
        # Attached automatically on declare. SET NULL — deleting a runbook
        # keeps the template, it just clears the default.
        sa.Column(
            "default_runbook_id",
            sa.Integer(),
            sa.ForeignKey("runbooks.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_by_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index("ix_incident_templates_org_id", "incident_templates", ["org_id"])


def downgrade() -> None:
    op.drop_index("ix_incident_templates_org_id", table_name="incident_templates")
    op.drop_table("incident_templates")
