"""incident_updates.is_public

Adds the is_public flag so incident timeline updates can be shown on the
public status page (default) or kept as internal notes. Existing rows are
backfilled to public, which is correct: every historical update was
customer-visible by definition.

Note: downgrade() drops the column, so the private/public distinction is
lost if this migration is ever reverted.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-06

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # "true" is the literal PostgreSQL prefers; "1" also works there and is
    # what SQLite accepts (matching the server_default="1" used elsewhere in
    # the models, e.g. webhook_endpoints.is_active).
    server_default = (
        sa.text("true")
        if op.get_bind().dialect.name == "postgresql"
        else sa.text("1")
    )
    op.add_column(
        "incident_updates",
        sa.Column(
            "is_public",
            sa.Boolean(),
            nullable=False,
            server_default=server_default,
        ),
    )


def downgrade() -> None:
    op.drop_column("incident_updates", "is_public")