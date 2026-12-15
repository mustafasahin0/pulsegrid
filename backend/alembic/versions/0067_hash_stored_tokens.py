"""Issue #403: rewrite pre-existing plaintext tokens as digests, in place.

The code half of #403 hashes on write and matches on the hash. That leaves
every row written *before* the deploy holding a plaintext secret — the exact
state ``.claude/rules/security-and-tenancy.md:15`` forbids — and, because
redemption now compares ``hash(presented)`` against the column, every
outstanding link built from one of those values would silently 404. This
migration converts those rows so the invariant holds for the whole table and
not only for rows the fixed code happens to write.

**Data-only: no column changes.** Both columns are already ``String(64)``
(``OrgInvite.token``, ``StatusSubscriber.confirm_token``) and a SHA-256
hexdigest is exactly 64 characters, so the digests fit the existing widths.
That is also why there is no ``create_all`` collision risk here (unlike a
new-table or new-column migration) and why the model definitions need no
edit — ``tests/test_issue403_token_hash_at_rest.py`` pins both widths.

**The digest is computed by the application's own function.** Rather than
re-spelling SHA-256 in SQL, :func:`hash_stored_tokens` calls
:func:`~app.core.security.hash_invite_token` /
:func:`~app.core.security.hash_confirmation_token` — the same call sites the
API uses to write new rows. Legacy rows therefore become byte-identical to
new ones by construction, with no dialect-equivalence question to reason
about (a raw ``encode(sha256(convert_to(x, 'UTF8')), 'hex')`` would be
equivalent, but only as an argument rather than as a fact). Importing
``app.core.security`` from a revision is safe here: ``alembic/env.py``
already imports ``app.core.config`` and ``app.models``, and the function is
pure — no settings, no I/O, nothing that can drift with the app's wiring.

**Idempotent, and the discriminator is sound.** A value that is already a
64-character lowercase hexdigest is left untouched, so re-applying the
migration — or running it against a database the fixed code has been writing
to for a while — rewrites nothing. The two forms are disjoint:
``secrets.token_urlsafe(32)`` renders to 43 characters over ``[A-Za-z0-9_-]``
and can never match ``^[0-9a-f]{64}$``, so a plaintext value is never mistaken
for a digest and skipped.

**Accepted invites are rewritten too.** Their tokens are no longer redeemable
(``accept_invite`` answers 410 once ``accepted_at`` is set), but those rows
are history that is never deleted (0064's rule), so leaving the plaintext in
place would keep a readable secret in the database forever. "Dead" is a
property of application state, not of the stored value.

**Work is bounded.** Rows are read in ``id``-ordered keyset batches of
:func:`_BATCH` and updated one at a time, so memory is O(batch) rather than
O(table), and the rewrite is a set of small UPDATEs instead of one lock-holding
statement over the whole table.

``downgrade()`` is a documented **no-op**: a SHA-256 digest is not invertible,
so the pre-migration plaintext cannot be restored. This follows the explicit
precedent of 0059/0063/0064, which likewise do not restore renamed, deduped,
or superseded rows. Rolling back does not resurrect plaintext secrets; it
leaves the rows holding digests the *old* code cannot match, so invites and
confirmations issued before the rollback stop working exactly as they do after
a forward deploy. Nothing is deleted in either direction.
"""

import re
from collections.abc import Callable
from typing import Any

import sqlalchemy as sa

from alembic import op
from app.core.security import hash_confirmation_token, hash_invite_token

# revision identifiers, used by Alembic.
revision: str = "0067"
down_revision: str | None = "0066"
branch_labels = None
depends_on = None

#: A value the application has already digested: 64 lowercase hex characters
#: and nothing else. ``secrets.token_urlsafe(32)`` is 43 characters over a
#: wider alphabet, so it can never match — which is what makes the rewrite
#: idempotent instead of double-hashing live rows.
_DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")

#: Keyset batch size: bounds memory and each statement's lock footprint.
_BATCH = 500


def hash_stored_tokens(
    conn: sa.Connection,
    *,
    table: str,
    column: str,
    digest: Callable[[str], str],
) -> int:
    """Rewrite every plaintext ``column`` value in ``table`` to its digest.

    Returns the number of rows rewritten. Idempotent (see ``_DIGEST_RE``), and
    safe to call on an empty or fully-converted table.

    ``table`` and ``column`` are interpolated into the SQL because SQL cannot
    bind identifiers; both call sites below pass module-level literals, never
    request- or user-derived strings.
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


def upgrade() -> None:
    bind: Any = op.get_bind()
    hash_stored_tokens(
        bind, table="org_invites", column="token", digest=hash_invite_token
    )
    hash_stored_tokens(
        bind,
        table="status_subscribers",
        column="confirm_token",
        digest=hash_confirmation_token,
    )


def downgrade() -> None:
    """No-op — a digest is not invertible (module docstring, 0059/0063/0064)."""
