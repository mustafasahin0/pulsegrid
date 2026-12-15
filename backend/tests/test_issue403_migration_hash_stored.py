"""Issue #403 migration 0067: pre-existing plaintext tokens become digests.

The code half of #403 hashes on write, which does nothing for rows already in
the database: they keep holding plaintext secrets, and because redemption now
compares ``hash(presented)`` to the column their outstanding links stop
working. ``hash_stored_tokens`` is the rule that closes that gap, and these
tests execute it **verbatim** over standalone tables in the state ``upgrade()``
receives it — the same pattern ``tests/test_issue169_migration_dedupe.py``
uses for 0064's ``dedupe_pending_invites`` — so the migration is covered by
the repository's own SQLite suite rather than only by the E2E
``alembic upgrade head``.

What is pinned here, and why each one matters:

* the rewritten value is exactly what the *application* writes for a new row
  (``hash_invite_token`` / ``hash_confirmation_token``), so legacy and new
  rows are indistinguishable at rest — the reason the migration calls the app's
  own helpers instead of re-spelling SHA-256 in SQL;
* **idempotence**: a second pass rewrites nothing, so re-applying the revision
  (or running it against a database the fixed code has been writing to) cannot
  double-hash a live token and invalidate it;
* an already-digested value is recognised and left byte-identical — the
  ``^[0-9a-f]{64}$`` discriminator is what makes that possible, and a plaintext
  ``token_urlsafe(32)`` is 43 characters so it can never be mistaken for one;
* **keyset paging** visits every row exactly once across batch boundaries;
* nothing outside the two token columns is touched — in particular
  ``unsubscribe_token``, which #403 explicitly does not claim.

Token values used below are synthetic strings that no system ever issued; the
only values worth keeping out of a repository would be real credentials, and
none of these is one.
"""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest_asyncio
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.security import hash_confirmation_token, hash_invite_token

BACKEND_DIR = Path(__file__).resolve().parents[1]
VERSIONS_DIR = BACKEND_DIR / "alembic" / "versions"
MIGRATION_PATH = VERSIONS_DIR / "0067_hash_stored_tokens.py"

#: Synthetic plaintext stand-ins for ``secrets.token_urlsafe(32)`` output.
_PLAIN = {
    "invite_a": "PLAINTEXT-INVITE-A-not-a-real-token",
    "invite_b": "PLAINTEXT-INVITE-B-not-a-real-token",
    "confirm_a": "PLAINTEXT-CONFIRM-A-not-a-real-token",
    "confirm_b": "PLAINTEXT-CONFIRM-B-not-a-real-token",
    "confirm_c": "PLAINTEXT-CONFIRM-C-not-a-real-token",
}


def _load_migration() -> Any:
    """Import the revision module (module-level statements only, no DB)."""
    spec = importlib.util.spec_from_file_location("pulsegrid_migration_0067", MIGRATION_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


#: Loaded once: importing a revision module executes its constants and
#: ``from alembic import op`` (a proxy object), neither of which touches a DB.
MIGRATION = _load_migration()

_REVISION_RE = re.compile(r'^revision(?::\s*[^=]+)?\s*=\s*["\']([^"\']+)["\']', re.MULTILINE)
DOWN_REVISION_RE = re.compile(
    r'^down_revision(?::\s*[^=]+)?\s*=\s*(?:["\']([^"\']+)["\']|None)', re.MULTILINE
)


def _pre_migration_schema() -> tuple[sa.MetaData, sa.Table, sa.Table]:
    """``org_invites`` / ``status_subscribers`` as ``upgrade()`` receives them.

    Only the columns the rewrite can touch, plus ``id`` and the neighbours a
    scope assertion needs: :func:`hash_stored_tokens` is raw SQL against the
    table and column *names*, so the shape that matters is those. The token
    columns are declared ``String(64)`` to mirror the models, but SQLite does
    not enforce a VARCHAR width — the width pin lives in
    ``test_issue403_token_hash_at_rest.py::test_digest_columns_are_sized_for_a_hexdigest``.
    """
    metadata = sa.MetaData()
    invites = sa.Table(
        "org_invites",
        metadata,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("org_id", sa.Integer, nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("token", sa.String(64), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
    )
    subscribers = sa.Table(
        "status_subscribers",
        metadata,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("org_id", sa.Integer, nullable=False),
        sa.Column("channel", sa.String(16), nullable=False),
        sa.Column("endpoint", sa.String(255), nullable=False),
        sa.Column("unsubscribe_token", sa.String(64), nullable=False),
        sa.Column("confirm_token", sa.String(64), nullable=True),
        sa.Column("is_active", sa.Boolean, nullable=False),
    )
    return metadata, invites, subscribers


@pytest_asyncio.fixture
async def standalone():
    """A fresh in-memory engine holding only the two pre-migration tables."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", poolclass=StaticPool)
    metadata, invites, subscribers = _pre_migration_schema()
    async with engine.begin() as conn:
        await conn.run_sync(metadata.create_all)
    yield SimpleNamespace(
        mig=MIGRATION,
        engine=engine,
        invites=invites,
        subscribers=subscribers,
    )
    await engine.dispose()


# --- Runners ---------------------------------------------------------------------
async def _seed(ns, table: sa.Table, rows: list[dict]) -> None:
    async with ns.engine.begin() as conn:
        for row in rows:
            await conn.execute(table.insert().values(**row))


async def _rewrite(ns, table: str, column: str, digest) -> int:
    """Execute the migration's rewrite verbatim (sync connection, as the
    alembic async env hands it via ``run_sync``)."""

    def _run(sync_conn):
        return ns.mig.hash_stored_tokens(
            sync_conn, table=table, column=column, digest=digest
        )

    async with ns.engine.begin() as conn:
        return await conn.run_sync(_run)


async def _stored(ns, table: sa.Table, column: str) -> dict[int, Any]:
    async with ns.engine.begin() as conn:
        result = await conn.execute(
            sa.text(f"SELECT id, {column} AS v FROM {table.name} ORDER BY id")
        )
        return {row.id: row.v for row in result.all()}


async def _row(ns, table: sa.Table, row_id: int) -> dict:
    async with ns.engine.begin() as conn:
        result = await conn.execute(
            table.select().where(table.c.id == row_id)
        )
        return dict(result.one()._mapping)


# --- Chain shape: single head, correct parent --------------------------------


def test_0067_chains_off_0066_and_the_chain_has_one_head() -> None:
    """A second head would leave ``alembic upgrade head`` ambiguous.

    Stated against the chain's *shape* (same rationale as the 0059/0064
    tests): what must stay true is a single linear list with exactly one head,
    with ``0067`` sitting directly on ``0066``. The head's *identity* is
    deliberately not asserted — hardcoding the tip fails the moment the next
    revision chains on.
    """
    assert MIGRATION.revision == "0067"
    assert MIGRATION.down_revision == "0066"

    revision_ids: list[str] = []
    parents: set[str] = set()
    parent_of: dict[str, str | None] = {}
    for path in sorted(VERSIONS_DIR.glob("*.py")):
        source = path.read_text(encoding="utf-8")
        revision_match = _REVISION_RE.search(source)
        down_match = DOWN_REVISION_RE.search(source)
        assert revision_match is not None, f"{path.name} declares no revision"
        assert down_match is not None, f"{path.name} declares no down_revision"
        revision_ids.append(revision_match.group(1))
        parent_of[revision_match.group(1)] = down_match.group(1)
        parent = down_match.group(1)
        if parent is not None:
            parents.add(parent)

    assert len(revision_ids) == len(set(revision_ids)), "duplicate revision id"
    assert "0066" in revision_ids, "0067's parent is missing from the chain"
    heads = set(revision_ids) - parents
    assert len(heads) == 1, f"expected exactly one head, got {sorted(heads)}"

    head = heads.pop()
    seen: set[str] = set()
    current: str | None = head
    while current is not None:
        assert current not in seen, f"cycle in the revision chain at {current}"
        seen.add(current)
        parent = parent_of.get(current)
        if parent is not None:
            assert parent in revision_ids, (
                f"{current} declares parent {parent!r}, which is not in the "
                "versions directory — 'alembic upgrade head' cannot reach it"
            )
        current = parent
    assert len(seen) == len(revision_ids), (
        f"chain from {head} covers {len(seen)} of {len(revision_ids)} revisions; "
        f"orphans: {sorted(set(revision_ids) - seen)}"
    )


# --- The rewrite itself -------------------------------------------------------
async def test_plaintext_rows_become_the_application_digest(standalone):
    """Every pre-existing plaintext value is replaced by the digest the
    fixed API would have written for it — and only those values."""
    ns = standalone
    await _seed(
        ns,
        ns.invites,
        [
            {"id": 1, "org_id": 1, "email": "a@test.io", "role": "admin",
             "token": _PLAIN["invite_a"]},
            {"id": 2, "org_id": 1, "email": "b@test.io", "role": "member",
             "token": _PLAIN["invite_b"]},
        ],
    )
    await _seed(
        ns,
        ns.subscribers,
        [
            {"id": 1, "org_id": 1, "channel": "email", "endpoint": "a@test.io",
             "unsubscribe_token": "PLAINTEXT-UNSUB-A", "confirm_token": _PLAIN["confirm_a"],
             "is_active": False},
            {"id": 2, "org_id": 1, "channel": "email", "endpoint": "b@test.io",
             "unsubscribe_token": "PLAINTEXT-UNSUB-B", "confirm_token": _PLAIN["confirm_b"],
             "is_active": False},
            # A webhook row, and an already-confirmed email row: both carry
            # NULL and must survive untouched rather than crashing the scan.
            {"id": 3, "org_id": 1, "channel": "webhook", "endpoint": "https://hooks.test.io/x",
             "unsubscribe_token": "PLAINTEXT-UNSUB-C", "confirm_token": None,
             "is_active": True},
            {"id": 4, "org_id": 1, "channel": "email", "endpoint": "c@test.io",
             "unsubscribe_token": "PLAINTEXT-UNSUB-D", "confirm_token": None,
             "is_active": True},
        ],
    )

    invites_rewritten = await _rewrite(
        ns, "org_invites", "token", hash_invite_token
    )
    confirms_rewritten = await _rewrite(
        ns, "status_subscribers", "confirm_token", hash_confirmation_token
    )

    assert invites_rewritten == 2
    assert confirms_rewritten == 2  # the two NULL rows are not "rewritten"

    stored_invites = await _stored(ns, ns.invites, "token")
    assert stored_invites == {
        1: hash_invite_token(_PLAIN["invite_a"]),
        2: hash_invite_token(_PLAIN["invite_b"]),
    }
    stored_confirms = await _stored(ns, ns.subscribers, "confirm_token")
    assert stored_confirms == {
        1: hash_confirmation_token(_PLAIN["confirm_a"]),
        2: hash_confirmation_token(_PLAIN["confirm_b"]),
        3: None,
        4: None,
    }
    # The digests are the same shape the API writes, so a legacy row and a
    # new row are indistinguishable at rest.
    for value in stored_invites.values():
        assert re.fullmatch(r"[0-9a-f]{64}", value)


async def test_rewriting_is_idempotent(standalone):
    """A second pass rewrites nothing: re-applying the revision can never
    double-hash a live token and invalidate the link it was emailed for."""
    ns = standalone
    await _seed(
        ns,
        ns.invites,
        [{"id": 1, "org_id": 1, "email": "a@test.io", "role": "admin",
          "token": _PLAIN["invite_a"]}],
    )
    await _seed(
        ns,
        ns.subscribers,
        [{"id": 1, "org_id": 1, "channel": "email", "endpoint": "a@test.io",
          "unsubscribe_token": "PLAINTEXT-UNSUB-A",
          "confirm_token": _PLAIN["confirm_a"], "is_active": False}],
    )

    first_invites = await _rewrite(ns, "org_invites", "token", hash_invite_token)
    first_confirms = await _rewrite(
        ns, "status_subscribers", "confirm_token", hash_confirmation_token
    )
    assert (first_invites, first_confirms) == (1, 1)

    after_first = await _stored(ns, ns.invites, "token")
    after_first_confirm = await _stored(ns, ns.subscribers, "confirm_token")

    second_invites = await _rewrite(ns, "org_invites", "token", hash_invite_token)
    second_confirms = await _rewrite(
        ns, "status_subscribers", "confirm_token", hash_confirmation_token
    )

    assert (second_invites, second_confirms) == (0, 0)
    assert await _stored(ns, ns.invites, "token") == after_first
    assert await _stored(ns, ns.subscribers, "confirm_token") == after_first_confirm
    # And the values are single digests, not sha256(sha256(x)).
    assert after_first[1] == hash_invite_token(_PLAIN["invite_a"])
    assert after_first_confirm[1] == hash_confirmation_token(_PLAIN["confirm_a"])


async def test_an_already_digested_value_is_left_byte_identical(standalone):
    """Rows the fixed code has already written are recognised, not re-hashed.

    This is the discriminator's whole job: a digest is 64 lowercase hex
    characters, a plaintext ``token_urlsafe(32)`` is 43 characters over a
    wider alphabet, so the two can never be confused.
    """
    ns = standalone
    digest = hash_invite_token("a-value-the-fixed-code-issued")
    await _seed(
        ns,
        ns.invites,
        [{"id": 1, "org_id": 1, "email": "a@test.io", "role": "admin", "token": digest}],
    )
    assert re.fullmatch(r"[0-9a-f]{64}", digest)

    rewritten = await _rewrite(ns, "org_invites", "token", hash_invite_token)
    assert rewritten == 0
    assert (await _stored(ns, ns.invites, "token"))[1] == digest


async def test_keyset_paging_visits_every_row_exactly_once(standalone, monkeypatch):
    """The scan is batched, so the paging has to be proven across boundaries.

    ``_BATCH`` is shrunk to 3 over 10 rows: seven batch transitions, no row
    skipped and none visited twice (an UPDATE never moves a row across an
    ``id > :last_id`` boundary, which is what makes keyset paging safe here).
    """
    ns = standalone
    monkeypatch.setattr(ns.mig, "_BATCH", 3)
    await _seed(
        ns,
        ns.invites,
        [
            {"id": row_id, "org_id": 1, "email": f"user{row_id}@test.io",
             "role": "member", "token": f"PLAINTEXT-INVITE-{row_id}-not-a-real-token"}
            for row_id in range(1, 11)
        ],
    )

    rewritten = await _rewrite(ns, "org_invites", "token", hash_invite_token)
    assert rewritten == 10

    stored = await _stored(ns, ns.invites, "token")
    assert sorted(stored) == list(range(1, 11)), "a row was lost or duplicated"
    for row_id in range(1, 11):
        plain = f"PLAINTEXT-INVITE-{row_id}-not-a-real-token"
        assert stored[row_id] == hash_invite_token(plain), f"row {row_id} not rewritten"


async def test_nothing_outside_the_token_columns_is_touched(standalone):
    """Scope guard at the migration level: #403 claims two columns.

    ``unsubscribe_token`` is listed by the issue under "Adjacent, explicitly
    NOT claimed", and a rewrite that widened to it would break every emailed
    unsubscribe link for no gain this issue asked for.
    """
    ns = standalone
    await _seed(
        ns,
        ns.subscribers,
        [{"id": 1, "org_id": 1, "channel": "email", "endpoint": "a@test.io",
          "unsubscribe_token": "PLAINTEXT-UNSUB-A",
          "confirm_token": _PLAIN["confirm_a"], "is_active": False}],
    )
    before = await _row(ns, ns.subscribers, 1)

    await _rewrite(ns, "status_subscribers", "confirm_token", hash_confirmation_token)
    after = await _row(ns, ns.subscribers, 1)

    changed = {key for key in before if before[key] != after[key]}
    assert changed == {"confirm_token"}, f"the rewrite touched {sorted(changed)}"
    assert after["unsubscribe_token"] == before["unsubscribe_token"]
    assert after["endpoint"] == before["endpoint"]
    assert after["is_active"] == before["is_active"]
