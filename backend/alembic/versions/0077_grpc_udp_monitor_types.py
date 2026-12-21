"""Synthetics Phase 1: gRPC and UDP monitor types.

Additive only — four nullable columns on ``monitors``:
``grpc_method`` (``Service/Method`` for gRPC liveness probes),
``grpc_use_tls`` (TLS channel on/off), ``udp_payload`` (datagram text)
and ``udp_expected_response`` (required substring in the first reply).
Pre-existing rows get NULL, which the worker treats as "not a
gRPC/UDP monitor" (``grpc_use_tls`` NULL = plaintext, ``udp_payload``
NULL = empty datagram).

``monitor_type`` is ``String(8)`` already, so ``grpc`` / ``udp`` fit
without widening. ``Base.metadata.create_all`` creates the identical
columns, so a migration-built and a ``create_all``-built database
agree; the deploy order in ``scripts/e2e-smoke.sh`` (``alembic upgrade
head`` before ``up -d``) keeps ``create_all`` from colliding.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0077"
down_revision: str | None = "0076"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "monitors",
        sa.Column("grpc_method", sa.String(255), nullable=True),
    )
    op.add_column(
        "monitors",
        sa.Column("grpc_use_tls", sa.Boolean, nullable=True),
    )
    op.add_column(
        "monitors",
        sa.Column("udp_payload", sa.Text, nullable=True),
    )
    op.add_column(
        "monitors",
        sa.Column("udp_expected_response", sa.String(255), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("monitors", "udp_expected_response")
    op.drop_column("monitors", "udp_payload")
    op.drop_column("monitors", "grpc_use_tls")
    op.drop_column("monitors", "grpc_method")
