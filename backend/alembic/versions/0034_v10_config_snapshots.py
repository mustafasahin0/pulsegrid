"""V10.2: config-as-code — JSON export, import & snapshots.

Adds one table:

* ``config_snapshots`` — the applied-import history per org: a snapshot
  name, the document ``format`` (``json`` today), the full
  ``payload_json`` that was applied (version + monitors + slos, so a
  snapshot can be re-imported), the ``monitors_count`` / ``slos_count``
  sizes of that payload, and the ``created_by_id`` user who applied it.
  ``created_by_id`` is SET NULL — deleting a user keeps the snapshot
  history, it just clears the attribution. Only real applies write rows;
  ``dry_run`` previews write nothing.

Defaults are dialect-aware where it matters: ``CURRENT_TIMESTAMP`` is
valid on both PostgreSQL and SQLite (the in-memory pytest DB), and the
string/int defaults (``json`` / ``0``) are plain literals, so the
migration runs cleanly on either. Strictly additive.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0034"
down_revision: str | None = "0033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "config_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        # json | (future formats — yaml, terraform, ... — get a new value)
        sa.Column(
            "format",
            sa.String(length=20),
            nullable=False,
            server_default="json",
        ),
        # The applied document (version + monitors + slos) as JSON text.
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column(
            "monitors_count",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "slos_count",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        # SET NULL — deleting a user keeps the snapshot, clears attribution.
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
    op.create_index("ix_config_snapshots_org_id", "config_snapshots", ["org_id"])


def downgrade() -> None:
    op.drop_index("ix_config_snapshots_org_id", table_name="config_snapshots")
    op.drop_table("config_snapshots")
