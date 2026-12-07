"""V9.1: deployment & release tracking (change events).

Adds one table:

* ``deployments`` — a logged change event per org: the version/commit
  shipped, the environment it landed in, an optional catalog service it
  belongs to, who shipped it, and the outcome. ``service_id`` is SET NULL
  — deleting a service keeps the deployment history, it just detaches the
  service link. ``deployed_at`` doubles as the timeline ordering key and
  the anchor for incident correlation (V9.1): deployments shortly before
  an incident started are its prime suspects.

Defaults are dialect-aware where it matters: ``CURRENT_TIMESTAMP`` is
valid on both PostgreSQL and SQLite (in-memory pytest DB), and the
string column defaults (``production`` / ``succeeded``) are plain
literals, so the migration runs cleanly on either. Strictly additive.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0029"
down_revision: str | None = "0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "deployments",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # SET NULL — deleting a service keeps the deployment history,
        # it just clears the service link.
        sa.Column(
            "service_id",
            sa.Integer(),
            sa.ForeignKey("services.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "environment",
            sa.String(length=50),
            nullable=False,
            server_default="production",
        ),
        sa.Column("version", sa.String(length=120), nullable=False),
        sa.Column("commit_sha", sa.String(length=64), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("deployed_by", sa.String(length=255), nullable=True),
        # succeeded | failed | in_progress | rolled_back
        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
            server_default="succeeded",
        ),
        sa.Column(
            "deployed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index("ix_deployments_org_id", "deployments", ["org_id"])


def downgrade() -> None:
    op.drop_index("ix_deployments_org_id", table_name="deployments")
    op.drop_table("deployments")
