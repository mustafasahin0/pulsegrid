"""Issue #418: rewrite pre-existing plaintext unsubscribe tokens as digests.

The code half of #418 hashes on write and matches on the hash. That leaves
every row written *before* the deploy holding a plaintext secret — the exact
state ``.claude/rules/security-and-tenancy.md:15`` forbids — and, because
redemption now compares ``hash(presented)`` against the column, every
outstanding unsubscribe link built from one of those values would silently
404. This migration converts those rows so the invariant holds for the whole
table and not only for rows the fixed code happens to write.

**Data-only: no column changes.** ``StatusSubscriber.unsubscribe_token`` is
already ``String(64)`` and a SHA-256 hexdigest is exactly 64 characters, so
the digests fit the existing width. That is also why there is no
``create_all`` collision risk here and why the model definition needed no
edit — ``tests/test_issue418_unsubscribe_token_hash_at_rest.py`` pins the
width.

**The digest is computed by the application's own function.** Rather than
re-spelling SHA-256 in SQL, :func:`hash_unsubscribe_tokens` calls
:func:`~app.core.security.hash_unsubscribe_token` — the same call site the
API uses to write new rows. Legacy rows therefore become byte-identical to
new ones by construction, with no dialect-equivalence question to reason
about. Importing ``app.core.security`` from a revision is safe here: the
function is pure — no settings, no I/O — exactly as in 0067.

**Idempotent, and the discriminator is sound.** A value that is already a
64-character lowercase hexdigest is left untouched, so re-applying the
migration — or running it against a database the fixed code has been
writing to for a while — rewrites nothing. The two forms are disjoint:
``secrets.token_urlsafe(32)`` renders to 43 characters over
``[A-Za-z0-9_-]`` and can never match ``^[0-9a-f]{64}$``, so a plaintext
value is never mistaken for a digest and skipped.

**All rows are rewritten too.** Unsubscribed (inactive) rows keep their
token — the #98 flow re-subscribes against the same row and relies on the
token staying valid — so "dead" is not a property of any stored value.
Every row, active or not, is converted.

**Work is bounded.** Rows are read in ``id``-ordered keyset batches of
:func:`_BATCH` and updated one at a time, so memory is O(batch) rather
than O(table), and the rewrite is a set of small UPDATEs instead of one
lock-holding statement over the whole table.

``downgrade()`` is a documented **no-op**: a SHA-256 digest is not
invertible, so the pre-migration plaintext cannot be restored. This
follows the explicit precedent of 0067/0059/0063/0064. Rolling back does
not resurrect plaintext secrets; it leaves the rows holding digests the
*old* code cannot match, so unsubscribe links issued before the rollback
stop working exactly as they do after a forward deploy. Nothing is
deleted in either direction.
"""

import re
from collections.abc import Callable
from typing import Any

import sqlalchemy as sa

from alembic import op
from app.core.security import hash_unsubscribe_token

# revision identifiers, used by Alembic.
revision: str = "0069"
down_revision: str | None = "0068"
branch_labels = None
depends_on = None

#: A value the application has already digested: 64 lowercase hex characters
#: and nothing else. ``secrets.token_urlsafe(32)`` is 43 characters over a
#: wider alphabet, so it can never match — which is what makes the rewrite
#: idempotent instead of double-hashing live rows.
_DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")

#: Keyset batch size: bounds memory and each statement's lock footprint.
_BATCH = 500


def _rewrite_column(
    conn: sa.Connection,
    *,
    table: str,
    column: str,
    digest: Callable[[str], str],
) -> int:
    """Rewrite every plaintext ``column`` value in ``table`` to its digest.

    Returns the number of rows rewritten. Idempotent (see ``_DIGEST_RE``),
    and safe to call on an empty or fully-converted table.

    ``table`` and ``column`` are interpolated into the SQL because SQL
    cannot bind identifiers; the only call site passes module-level
    literals, never request- or user-derived strings.
    """
    select_stmt = sa.text(
        f"SELECT id, {column} AS stored FROM {table} "
        f"WHERE id > :last_id AND {column} IS NOT NULL "
        "ORDER BY id LIMIT :batch"
    ).columns(sa.Column("id", sa.Integer), sa.Column("stored", sa.String))
    update_stmt = sa.text(f"UPDATE {table} SET {column} = :digest WHERE id = :row_id")

    rewritten = 0
    last_id = 0
    while True:
        rows = conn.execute(
            select_stmt, {"last_id": last_id, "batch": _BATCH}
        ).all()
        if not rows:
            break
        for row in rows:
            # Keyset paging on ``id``: UPDATE never moves a row across the
            # boundary, so no row is visited twice and none is skipped.
            last_id = max(last_id, row.id)
            if _DIGEST_RE.match(row.stored):
                continue  # already a digest — leave it exactly as it is
            conn.execute(
                update_stmt, {"digest": digest(row.stored), "row_id": row.id}
            )
            rewritten += 1
    return rewritten


def hash_unsubscribe_tokens(conn: sa.Connection) -> int:
    """Rewrite every plaintext ``status_subscribers.unsubscribe_token``.

    Returns the number of rows rewritten; idempotent (see module
    docstring). This is the single entry point :func:`upgrade` uses, so
    the tests execute the migration's rewrite verbatim rather than a
    re-implementation of it.
    """
    return _rewrite_column(
        conn,
        table="status_subscribers",
        column="unsubscribe_token",
        digest=hash_unsubscribe_token,
    )


def upgrade() -> None:
    bind: Any = op.get_bind()
    hash_unsubscribe_tokens(bind)


def downgrade() -> None:
    """No-op — a digest is not invertible (module docstring, 0067 precedent)."""
