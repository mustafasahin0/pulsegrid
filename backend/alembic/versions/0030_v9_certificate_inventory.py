"""V9.2: SSL/TLS certificate expiry inventory.

Adds one table:

* ``tracked_certificates`` — one row per hostname an org wants to watch
  for TLS expiry: the port (default 443), the last observed issuer /
  subject / ``expires_at`` snapshot, how many days ahead to warn
  (``warn_days_before``, default 30), and the computed ``status``
  (``valid`` | ``expiring_soon`` | ``expired``). ``status`` is derived by
  ``POST /certificates/{id}/record-check`` from ``expires_at`` vs now —
  it is never trusted from client input.

Defaults are dialect-aware where it matters: ``CURRENT_TIMESTAMP`` is
valid on both PostgreSQL and SQLite (in-memory pytest DB), and the
numeric/string column defaults (``443`` / ``30`` / ``valid``) are plain
literals, so the migration runs cleanly on either. Strictly additive.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0030"
down_revision: str | None = "0029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tracked_certificates",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("hostname", sa.String(length=255), nullable=False),
        sa.Column(
            "port",
            sa.Integer(),
            nullable=False,
            server_default="443",
        ),
        sa.Column("issuer", sa.String(length=255), nullable=True),
        sa.Column("subject", sa.String(length=255), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "warn_days_before",
            sa.Integer(),
            nullable=False,
            server_default="30",
        ),
        # valid | expiring_soon | expired — computed on record-check.
        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
            server_default="valid",
        ),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_tracked_certificates_org_id", "tracked_certificates", ["org_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_tracked_certificates_org_id", table_name="tracked_certificates")
    op.drop_table("tracked_certificates")
