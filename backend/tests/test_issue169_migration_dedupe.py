"""Issue #169 migration 0064: dedupe-then-constrain for the pending-invite
partial unique index.

The migration runs against *populated* pre-fix databases that may already
hold several unaccepted rows per ``(org, mailbox)`` — the index cannot be
created while such rows exist, so ``upgrade()`` first marks the losers
superseded (``dedupe_pending_invites``, the 0063/0059 pattern) and only then
executes the partial unique index DDL. These tests execute that function
verbatim over a standalone ``org_invites`` table in the exact state
``upgrade()`` receives it (column added, index not yet created), and pin the
migration's raw DDL against the model's compiled ``Index`` so
``create_all`` (tests/dev) and ``alembic upgrade head`` (production) cannot
drift apart on either dialect.
"""
from __future__ import annotations

import importlib.util
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import pytest_asyncio
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateIndex

from app.models import OrgInvite

BACKEND_DIR = Path(__file__).resolve().parents[1]
VERSIONS_DIR = BACKEND_DIR / "alembic" / "versions"
MIGRATION_PATH = VERSIONS_DIR / "0064_unique_pending_org_invites.py"


def _load_migration() -> Any:
    """Import the revision module (module-level statements only, no DB)."""
    spec = importlib.util.spec_from_file_location("pulsegrid_migration_0064", MIGRATION_PATH)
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


def _pre_migration_schema() -> sa.Table:
    """``org_invites`` as ``upgrade()`` receives it *after* its own
    ``add_column`` but *before* the index: duplicates still includable.

    A standalone table (not the model's) so these tests never mutate global
    model state or collide with the ``client`` fixture's schema; the dedupe
    function is raw SQL against the table *name*, so the shape is what
    matters. Column types mirror the model (typed ``DateTime`` so the
    datetime bindparams round-trip identically to production).
    """
    metadata = sa.MetaData()
    return sa.Table(
        "org_invites",
        metadata,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("org_id", sa.Integer, nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("token", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("superseded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )


@pytest_asyncio.fixture
async def standalone():
    """A fresh in-memory engine holding only the pre-migration table."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", poolclass=StaticPool)
    table = _pre_migration_schema()
    async with engine.begin() as conn:
        await conn.run_sync(table.create)
    yield SimpleNamespace(mig=MIGRATION, engine=engine, table=table)
    await engine.dispose()


def _row(
    id: int,
    org_id: int,
    email: str,
    token: str,
    *,
    expires_at: datetime,
    accepted_at: datetime | None = None,
    superseded_at: datetime | None = None,
) -> dict:
    return {
        "id": id,
        "org_id": org_id,
        "email": email,
        "role": "member",
        "token": token,
        "expires_at": expires_at,
        "accepted_at": accepted_at,
        "superseded_at": superseded_at,
    }


async def _seed(ns, rows: list[dict]) -> None:
    async with ns.engine.begin() as conn:
        for row in rows:
            await conn.execute(ns.table.insert().values(**row))


async def _run_dedupe(ns) -> list[tuple[int, int]]:
    """Execute the migration's dedupe verbatim (sync connection, as the
    alembic async env hands it via ``run_sync``)."""

    def _dedupe(sync_conn):
        return ns.mig.dedupe_pending_invites(sync_conn)

    async with ns.engine.begin() as conn:
        return await conn.run_sync(_dedupe)


async def _query(ns, sql: str) -> list[tuple]:
    async with ns.engine.begin() as conn:
        result = await conn.execute(sa.text(sql))
        return result.all()


# --- Chain shape: single head, correct parent --------------------------------


def test_0064_chains_off_0063_and_is_the_sole_head() -> None:
    """A second head would leave ``alembic upgrade head`` ambiguous. Stated
    against the chain's *shape* (same rationale as the 0059 test): what must
    stay true is a single linear list with exactly one head — and that
    ``0064`` sits directly on ``0063``.

    The head's *identity* is deliberately not asserted: hardcoding the tip
    (``heads == {"0064"}``) fails the moment the next revision chains on —
    the brittle-literal failure ``test_issue142``'s docstring documents —
    so 0065's landing relaxed this literal to the shape check below.
    """
    assert MIGRATION.revision == "0064"
    assert MIGRATION.down_revision == "0063"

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
    assert "0063" in revision_ids, "0064's parent is missing from the chain"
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


# --- Model / migration must not drift ----------------------------------------


def test_index_ddl_matches_the_model_definition() -> None:
    """The migration's hand-written DDL and the model's ``Index`` must create
    the *same* object on every dialect the app runs on. A drift would let
    ``create_all`` (tests/dev, SQLite) and ``alembic upgrade head``
    (production, PostgreSQL) enforce different invariants — and the index
    predicate must stay identical across both (no dialect-specific
    rewriting), which is what makes the SQLite-proven enforcement here
    meaningful for production."""
    index = next(
        idx
        for idx in OrgInvite.__table__.indexes
        if idx.name == "uq_org_invite_pending"
    )
    expected = " ".join(MIGRATION.PENDING_UNIQUE_INDEX_SQL.split())
    for dialect in (sqlite.dialect(), postgresql.dialect()):
        compiled = " ".join(str(CreateIndex(index).compile(dialect=dialect)).split())
        assert compiled == expected


# --- The dedupe rule: keeper semantics, nothing deleted, idempotent ----------


async def test_dedupe_marks_losers_and_keeps_one_row_per_group(standalone) -> None:
    """The keeper rule, asserted exactly: per ``(org_id, lower(email))`` the
    greatest ``(expires_at, id)`` row survives; every other index-relevant row
    is marked superseded (never deleted); accepted and already-superseded rows
    are outside the rule and untouched; a second pass is a no-op."""
    now = datetime.now(UTC)
    await _seed(
        standalone,
        [
            # Group A (org 1, dup@test.io): expired + live -> the live row wins.
            _row(1, 1, "dup@test.io", "t1", expires_at=now - timedelta(days=2)),
            _row(2, 1, "dup@test.io", "t2", expires_at=now + timedelta(days=1)),
            # Group B (org 1, same@mail.io case variants): two live rows ->
            # the later-expiring one wins (ties would break by id).
            _row(3, 1, "same@mail.io", "t3", expires_at=now + timedelta(days=1)),
            _row(4, 1, "Same@Mail.io", "t4", expires_at=now + timedelta(days=2)),
            # Group C (org 1, allgone@x.io): all expired -> newest still keeps
            # the slot until the next deliberate re-invite supersedes it.
            _row(5, 1, "allgone@x.io", "t5", expires_at=now - timedelta(days=3)),
            _row(6, 1, "allgone@x.io", "t6", expires_at=now - timedelta(days=1)),
            # Group D (org 2, dup@test.io): a lone row — the index key is
            # (org_id, mailbox), so no cross-org collision exists.
            _row(7, 2, "dup@test.io", "t7", expires_at=now + timedelta(days=1)),
            # Outside the predicate: accepted (history, id 8) and already
            # superseded (id 9) — the rule must not touch either.
            _row(
                8,
                1,
                "done@x.io",
                "t8",
                expires_at=now - timedelta(days=1),
                accepted_at=now - timedelta(hours=1),
            ),
            _row(
                9,
                1,
                "old@x.io",
                "t9",
                expires_at=now - timedelta(days=2),
                superseded_at=now - timedelta(days=1),
            ),
        ],
    )
    row9_before = (
        await _query(standalone, "SELECT superseded_at FROM org_invites WHERE id = 9")
    )[0][0]

    marked = await _run_dedupe(standalone)

    assert marked == [(1, 2), (3, 4), (5, 6)]
    # Nothing is ever deleted: all nine rows survive.
    ids = {row[0] for row in await _query(standalone, "SELECT id FROM org_invites")}
    assert ids == set(range(1, 10))
    superseded = {
        row[0]
        for row in await _query(
            standalone,
            "SELECT id FROM org_invites WHERE superseded_at IS NOT NULL",
        )
    }
    assert superseded == {1, 3, 5, 9}
    # The already-superseded row keeps its *original* timestamp: the rule
    # never re-marks a row it did not displace.
    row9_after = (
        await _query(standalone, "SELECT superseded_at FROM org_invites WHERE id = 9")
    )[0][0]
    assert row9_after == row9_before
    # One index-relevant row per group now holds the slot.
    pending_per_group = await _query(
        standalone,
        "SELECT org_id, lower(email), COUNT(*) FROM org_invites "
        "WHERE accepted_at IS NULL AND superseded_at IS NULL "
        "GROUP BY org_id, lower(email)",
    )
    assert sorted(pending_per_group) == [(1, "allgone@x.io", 1), (1, "dup@test.io", 1), (1, "same@mail.io", 1), (2, "dup@test.io", 1)]
    # Idempotent: a second pass finds nothing left to mark.
    assert await _run_dedupe(standalone) == []


async def test_dedupe_converges_so_the_index_can_be_created_and_enforces(
    standalone,
) -> None:
    """The full upgrade sequence on a populated pre-fix database: dedupe
    first, then the raw index DDL succeeds, and the index then enforces the
    invariant while the partial predicate keeps history/superseded/cross-org
    rows storable — the identical DDL the model's ``create_all`` builds."""
    now = datetime.now(UTC)
    await _seed(
        standalone,
        [
            _row(1, 1, "dup@test.io", "t1", expires_at=now - timedelta(days=2)),
            _row(2, 1, "dup@test.io", "t2", expires_at=now + timedelta(days=1)),
            _row(3, 2, "dup@test.io", "t3", expires_at=now + timedelta(days=1)),
        ],
    )
    await _run_dedupe(standalone)

    async with standalone.engine.begin() as conn:
        await conn.execute(sa.text(standalone.mig.PENDING_UNIQUE_INDEX_SQL))

    # A second live pending for one (org, mailbox) is now impossible — even
    # with a case-variant spelling, exactly like the model's index.
    with pytest.raises(IntegrityError):
        async with standalone.engine.begin() as conn:
            await conn.execute(
                standalone.table.insert().values(
                    id=100,
                    org_id=1,
                    email="DUP@TEST.IO",
                    role="member",
                    token="t100",
                    expires_at=now + timedelta(days=1),
                )
            )

    # Superseded (displaced), accepted (history), and cross-org rows all
    # coexist with the keeper — the predicate is partial.
    async with standalone.engine.begin() as conn:
        await conn.execute(
            standalone.table.insert().values(
                id=101,
                org_id=1,
                email="dup@test.io",
                role="member",
                token="t101",
                expires_at=now + timedelta(days=1),
                superseded_at=now,
            )
        )
        await conn.execute(
            standalone.table.insert().values(
                id=102,
                org_id=1,
                email="dup@test.io",
                role="member",
                token="t102",
                expires_at=now + timedelta(days=1),
                accepted_at=now,
            )
        )
        await conn.execute(
            standalone.table.insert().values(
                id=103,
                org_id=3,
                email="dup@test.io",
                role="member",
                token="t103",
                expires_at=now + timedelta(days=1),
            )
        )
