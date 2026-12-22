"""Worker scaling: atomic monitor claims + sweep single-flight leases.

Additive only — three nullable claim columns on ``monitors`` and a new
``worker_leases`` table. ``Base.metadata.create_all`` creates the
identical columns/table, so a migration-built and a ``create_all``-built
database agree; the deploy order in ``scripts/e2e-smoke.sh`` (``alembic
upgrade head`` before ``up -d``) keeps ``create_all`` from colliding.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0081"
down_revision: str | None = "0080"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "monitors", sa.Column("claim_token", sa.String(64), nullable=True)
    )
    op.add_column(
        "monitors", sa.Column("claim_worker_id", sa.String(64), nullable=True)
    )
    op.add_column(
        "monitors",
        sa.Column("claim_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_monitors_claim_expires_at", "monitors", ["claim_expires_at"]
    )
    op.create_table(
        "worker_leases",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("holder_token", sa.String(64), nullable=True),
        sa.Column("worker_id", sa.String(64), nullable=True),
        sa.Column(
            "acquired_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("name", name="uq_worker_leases_name"),
    )
    op.create_index(
        "ix_worker_leases_expires_at", "worker_leases", ["expires_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_worker_leases_expires_at", table_name="worker_leases")
    op.drop_table("worker_leases")
    op.drop_index("ix_monitors_claim_expires_at", table_name="monitors")
    op.drop_column("monitors", "claim_expires_at")
    op.drop_column("monitors", "claim_worker_id")
    op.drop_column("monitors", "claim_token")
