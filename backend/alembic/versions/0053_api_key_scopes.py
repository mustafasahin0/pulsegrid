"""Issue #64: API keys carry explicit scopes.

Additive ``scopes_json`` column (JSON array of scope strings) on
``api_keys``. Every pre-existing key becomes read-only
(``server_default='["read"]'``): before this migration a key silently
wielded the org's first member's full privileges, so failing closed
is the point — owners mint a fresh write-scoped key where an
integration genuinely needs mutations.

Like 0052, the column runs inside ``batch_alter_table`` — SQLite
cannot alter tables in place, while PostgreSQL renders the same ops
as plain ALTER TABLE statements.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0053"
down_revision: str | None = "0052"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("api_keys") as batch_op:
        batch_op.add_column(
            sa.Column(
                "scopes_json",
                sa.Text(),
                nullable=False,
                server_default='["read"]',
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("api_keys") as batch_op:
        batch_op.drop_column("scopes_json")
