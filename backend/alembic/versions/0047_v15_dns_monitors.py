"""V15.1: DNS record monitors.

Additive columns on ``monitors`` for the new ``dns`` monitor type
(beside the existing ``http`` | ``tcp``):

* ``dns_record_type`` str(8), default ``A`` — one of
  A | AAAA | CNAME | MX | TXT | NS. Pre-existing rows backfill to
  ``A`` via the server default.
* ``dns_expected_value`` str(255) nullable — optional case-insensitive
  substring every answer must contain (any answer may match);
  null/empty means any non-empty answer is up.

Non-DNS monitors store the defaults; the API schemas clear these
fields whenever the effective monitor type is not ``dns``.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0047"
down_revision: str | None = "0046"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "monitors",
        sa.Column(
            "dns_record_type",
            sa.String(length=8),
            nullable=False,
            server_default="A",
        ),
    )
    op.add_column(
        "monitors",
        sa.Column("dns_expected_value", sa.String(length=255), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("monitors", "dns_expected_value")
    op.drop_column("monitors", "dns_record_type")
