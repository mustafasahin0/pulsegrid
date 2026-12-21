"""Issue #418 migration 0069: pre-existing plaintext unsubscribe tokens
become digests.

The code half of #418 hashes on write, which does nothing for rows already
in the database: they keep holding plaintext secrets, and because
redemption now compares ``hash(presented)`` to the column their outstanding
links stop working. ``hash_unsubscribe_tokens`` is the rule that closes
that gap, and these tests execute it **verbatim** over a standalone table
in the state ``upgrade()`` receives it — the same pattern
``tests/test_issue403_migration_hash_stored.py`` uses for 0067 — so the
migration is covered by the repository's own SQLite suite rather than only
by the E2E ``alembic upgrade head`` (which runs against PostgreSQL).

Pinned here, and why each one matters:

* the rewritten value is exactly what the *application* writes for a new
  row (``hash_unsubscribe_token``), so legacy and new rows are
  indistinguishable at rest;
* **idempotence**: a second pass rewrites nothing, so re-applying the
  revision (or running it against a database the fixed code has been
  writing to) cannot double-hash a live token and invalidate it;
* an already-digested value is recognised and left byte-identical — the
  ``^[0-9a-f]{64}$`` discriminator is what makes that possible, and a
  plaintext ``token_urlsafe(32)`` is 43 characters so it can never be
  mistaken for one;
* **keyset paging** visits every row exactly once across batch
  boundaries;
* nothing outside ``unsubscribe_token`` is touched — in particular a
  ``confirm_token`` digest, which 0067 already owns.

Token values used below are synthetic strings that no system ever issued.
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

from app.core.security import hash_confirmation_token, hash_unsubscribe_token

BACKEND_DIR = Path(__file__).resolve().parents[1]
VERSIONS_DIR = BACKEND_DIR / "alembic" / "versions"
MIGRATION_PATH = VERSIONS_DIR / "0069_hash_unsubscribe_tokens.py"

#: Synthetic plaintext stand-ins for ``secrets.token_urlsafe(32)`` output.
_PLAIN = {
    "unsub_a": "PLAINTEXT-UNSUB-418-A-not-a-real-token",
    "unsub_b": "PLAINTEXT-UNSUB-418-B-not-a-real-token",
    "unsub_c": "PLAINTEXT-UNSUB-418-C-not-a-real-token",
}


def _load_migration() -> Any:
    """Import the revision module (module-level statements only, no DB)."""
    spec = importlib.util.spec_from_file_location(
        "pulsegrid_migration_0069", MIGRATION_PATH
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


#: Loaded once: importing a revision module executes its constants and
#: ``from alembic import op`` (a proxy object), neither of which touches a DB.
MIGRATION = _load_migration()

_REVISION_RE = re.compile(r'^revision(?::\s*[^=]+)?\s*=\s*["\']([^"\']+)["\']', re.MULTILINE)
_DOWN_REVISION_RE = re.compile(
    r'^down_revision(?::\s*[^=]+)?\s*=\s*(?:["\']([^"\']+)["\']|None)', re.MULTILINE
)


def _pre_migration_schema() -> tuple[sa.MetaData, sa.Table]:
    """``status_subscribers`` as ``upgrade()`` receives it.

    Only the columns the rewrite can touch, plus ``id`` and the neighbours
    a scope assertion needs: :func:`hash_unsubscribe_tokens` is raw SQL
    against the table and column *names*, so the shape that matters is
    those. The width pin lives in
    ``test_issue418_unsubscribe_token_hash_at_rest.py``.
    """
    metadata = sa.MetaData()
    return metadata, sa.Table(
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


@pytest_asyncio.fixture
async def standalone():
    """A fresh in-memory engine holding only the pre-migration table."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", poolclass=StaticPool)
    metadata, subscribers = _pre_migration_schema()
    async with engine.begin() as conn:
        await conn.run_sync(metadata.create_all)
    yield SimpleNamespace(mig=MIGRATION, engine=engine, subscribers=subscribers)
    await engine.dispose()


# --- Runners ---------------------------------------------------------------------
async def _seed(ns, table: sa.Table, rows: list[dict]) -> None:
    async with ns.engine.begin() as conn:
        for row in rows:
            await conn.execute(table.insert().values(**row))


async def _rewrite(ns) -> int:
    """Execute the migration's rewrite verbatim (sync connection, as the
    alembic async env hands it via ``run_sync``)."""

    def _run(sync_conn):
        return ns.mig.hash_unsubscribe_tokens(sync_conn)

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
        result = await conn.execute(table.select().where(table.c.id == row_id))
        return dict(result.one()._mapping)


# --- Chain shape: single head, correct parent --------------------------------


def test_0069_chains_off_0068_and_the_chain_has_one_head() -> None:
    """A second head would leave ``alembic upgrade head`` ambiguous.

    Stated against the chain's *shape* (same rationale as the 0067 test):
    what must stay true is a single linear list with exactly one head,
    with ``0069`` sitting directly on ``0068``. The head's *identity* is
    deliberately not asserted — hardcoding the tip fails the moment the
    next revision chains on.
    """
    assert MIGRATION.revision == "0069"
    assert MIGRATION.down_revision == "0068"

    revision_ids: list[str] = []
    parents: set[str] = set()
    parent_of: dict[str, str | None] = {}
    for path in sorted(VERSIONS_DIR.glob("*.py")):
        source = path.read_text(encoding="utf-8")
        revision_match = _REVISION_RE.search(source)
        down_match = _DOWN_REVISION_RE.search(source)
        assert revision_match is not None, f"{path.name} declares no revision"
        assert down_match is not None, f"{path.name} declares no down_revision"
        revision_ids.append(revision_match.group(1))
        parent_of[revision_match.group(1)] = down_match.group(1)
        if down_match.group(1) is not None:
            parents.add(down_match.group(1))

    assert len(revision_ids) == len(set(revision_ids)), "duplicate revision id"
    assert "0068" in revision_ids, "0069's parent is missing from the chain"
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
    fixed API would have written for it — active and inactive rows alike."""
    ns = standalone
    await _seed(
        ns,
        ns.subscribers,
        [
            {"id": 1, "org_id": 1, "channel": "email", "endpoint": "a@test.io",
             "unsubscribe_token": _PLAIN["unsub_a"], "confirm_token": None,
             "is_active": True},
            {"id": 2, "org_id": 1, "channel": "webhook",
             "endpoint": "https://hooks.test.io/x",
             "unsubscribe_token": _PLAIN["unsub_b"], "confirm_token": None,
             "is_active": True},
            {"id": 3, "org_id": 1, "channel": "email", "endpoint": "c@test.io",
             "unsubscribe_token": _PLAIN["unsub_c"],
             "confirm_token": hash_confirmation_token("confirm-418-c"),
             "is_active": False},
        ],
    )

    rewritten = await _rewrite(ns)
    assert rewritten == 3

    stored = await _stored(ns, ns.subscribers, "unsubscribe_token")
    assert stored == {
        1: hash_unsubscribe_token(_PLAIN["unsub_a"]),
        2: hash_unsubscribe_token(_PLAIN["unsub_b"]),
        3: hash_unsubscribe_token(_PLAIN["unsub_c"]),
    }
    for value in stored.values():
        assert re.fullmatch(r"[0-9a-f]{64}", value)


async def test_rewriting_is_idempotent(standalone):
    """A second pass rewrites nothing: re-applying the revision can never
    double-hash a live token and invalidate the link it was printed for."""
    ns = standalone
    await _seed(
        ns,
        ns.subscribers,
        [{"id": 1, "org_id": 1, "channel": "email", "endpoint": "a@test.io",
          "unsubscribe_token": _PLAIN["unsub_a"], "confirm_token": None,
          "is_active": True}],
    )

    assert await _rewrite(ns) == 1
    after_first = await _stored(ns, ns.subscribers, "unsubscribe_token")

    assert await _rewrite(ns) == 0
    assert await _stored(ns, ns.subscribers, "unsubscribe_token") == after_first
    # Single digest, not sha256(sha256(x)).
    assert after_first[1] == hash_unsubscribe_token(_PLAIN["unsub_a"])


async def test_an_already_digested_value_is_left_byte_identical(standalone):
    """Rows the fixed code has already written are recognised, not re-hashed.

    The discriminator's whole job: a digest is 64 lowercase hex characters,
    a plaintext ``token_urlsafe(32)`` is 43 characters over a wider
    alphabet, so the two can never be confused.
    """
    ns = standalone
    digest = hash_unsubscribe_token("a-value-the-fixed-code-issued")
    await _seed(
        ns,
        ns.subscribers,
        [{"id": 1, "org_id": 1, "channel": "webhook",
          "endpoint": "https://hooks.test.io/x", "unsubscribe_token": digest,
          "confirm_token": None, "is_active": True}],
    )
    assert re.fullmatch(r"[0-9a-f]{64}", digest)

    assert await _rewrite(ns) == 0
    assert (await _stored(ns, ns.subscribers, "unsubscribe_token"))[1] == digest


async def test_keyset_paging_visits_every_row_exactly_once(standalone, monkeypatch):
    """The scan is batched, so paging has to be proven across boundaries.

    ``_BATCH`` is shrunk to 3 over 10 rows: no row skipped and none visited
    twice (an UPDATE never moves a row across an ``id > :last_id``
    boundary, which is what makes keyset paging safe here).
    """
    ns = standalone
    monkeypatch.setattr(ns.mig, "_BATCH", 3)
    await _seed(
        ns,
        ns.subscribers,
        [
            {"id": row_id, "org_id": 1, "channel": "webhook",
             "endpoint": f"https://hooks.test.io/{row_id}",
             "unsubscribe_token": f"PLAINTEXT-UNSUB-418-{row_id}-not-a-real-token",
             "confirm_token": None, "is_active": True}
            for row_id in range(1, 11)
        ],
    )

    assert await _rewrite(ns) == 10

    stored = await _stored(ns, ns.subscribers, "unsubscribe_token")
    assert sorted(stored) == list(range(1, 11)), "a row was lost or duplicated"
    for row_id in range(1, 11):
        plain = f"PLAINTEXT-UNSUB-418-{row_id}-not-a-real-token"
        assert stored[row_id] == hash_unsubscribe_token(plain), (
            f"row {row_id} not rewritten"
        )


async def test_nothing_outside_unsubscribe_token_is_touched(standalone):
    """Scope guard: 0069 owns one column. A ``confirm_token`` digest from
    0067 (and every other field) must survive byte-identical."""
    ns = standalone
    confirm_digest = hash_confirmation_token("confirm-418-scope")
    await _seed(
        ns,
        ns.subscribers,
        [{"id": 1, "org_id": 1, "channel": "email", "endpoint": "a@test.io",
          "unsubscribe_token": _PLAIN["unsub_a"],
          "confirm_token": confirm_digest, "is_active": False}],
    )
    before = await _row(ns, ns.subscribers, 1)

    assert await _rewrite(ns) == 1
    after = await _row(ns, ns.subscribers, 1)

    changed = {key for key in before if before[key] != after[key]}
    assert changed == {"unsubscribe_token"}, f"the rewrite touched {sorted(changed)}"
    assert after["confirm_token"] == confirm_digest
    assert after["endpoint"] == before["endpoint"]
    assert after["is_active"] == before["is_active"]
