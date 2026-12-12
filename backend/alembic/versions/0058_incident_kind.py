"""Issue #142: stable identity marker for the worker's SSL expiry warning.

``ssl_incident_title`` built the warning incident's title from the MUTABLE
monitor name (``"<name>: SSL certificate expiring soon"``) and every lifecycle
query for that incident then matched on the exact title. Renaming a monitor
through ``PATCH /monitors/{id}`` — a normal edit, and the only place the name
changes — therefore stranded the open warning: the next check's dedupe looked
for the new name's title, found nothing, and stacked a SECOND warning, while
the old-name row matched no later query at all and never auto-resolved. The
stale row also still satisfied the down-incident bookkeeping's "an incident is
already open" test, so a subsequent genuine down cycle opened no down incident.

``incidents.kind`` replaces the title as the identity. The worker stamps
``"ssl_warning"`` on the incidents it opens from the TLS path and every
lifecycle query matches on that marker, so a rename can no longer affect it.
The column is nullable and carries no constraint, default or index, so it is
safe on a populated table exactly as it stands — nothing has to be deduped or
deleted before it is added (contrast 0057, which had to choose a survivor per
duplicate group before its unique constraint would apply).

The backfill is what repairs the rows this bug already stranded. It marks only
incidents whose title ends with the worker's exact SSL signature; a row the
signature does not recognise stays NULL, and NULL reads as "not the SSL
warning" in every query — the fail-open direction, because misclassifying a
row as the warning can only ever let one MORE incident open, never suppress
one. Note the dialect difference this leaves: PostgreSQL's ``LIKE`` folds
case, SQLite's folds case for ASCII as well, so the two evaluate the same
pattern identically here (the signature is lowercase-fixed text either way);
only a title that differs purely by case would be marked on one dialect and
not the other, and both outcomes are safe.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0058"
down_revision: str | None = "0057"
branch_labels = None
depends_on = None

#: The marker value the worker stamps and every lifecycle query matches.
#: Mirrors ``app.worker.SSL_INCIDENT_KIND``.
SSL_INCIDENT_KIND = "ssl_warning"

#: The display-title shape of that incident. Used ONLY by the backfill below,
#: to recognise rows created before ``kind`` existed; it is never a query key.
#: Mirrors ``app.worker.SSL_INCIDENT_TITLE_SUFFIX``.
SSL_INCIDENT_TITLE_SUFFIX = ": SSL certificate expiring soon"

#: The backfill, kept as a module constant so
#: ``tests/test_issue142_incident_kind_migration.py`` can execute this exact
#: SQL against a populated table instead of trusting the rule in prose. The
#: values are inlined rather than bound because the signature is fixed text
#: with no quote or wildcard of its own, and a literal keeps the statement
#: byte-identical across both dialects.
_BACKFILL_SSL_WARNING_SQL = (
    f"UPDATE incidents SET kind = '{SSL_INCIDENT_KIND}' "
    f"WHERE title LIKE '%{SSL_INCIDENT_TITLE_SUFFIX}'"
)


def upgrade() -> None:
    op.add_column(
        "incidents",
        sa.Column("kind", sa.String(length=32), nullable=True),
    )
    # Repair the rows #142 already stranded: without this, every warning that
    # was open at deploy time would keep a NULL marker and stay invisible to
    # the dedupe, so the next check would stack a duplicate beside it.
    op.execute(_BACKFILL_SSL_WARNING_SQL)


def downgrade() -> None:
    op.drop_column("incidents", "kind")
