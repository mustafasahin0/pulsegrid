"""Issue #164: migration 0062 creates the pending-reservation mutex.

Three claims worth pinning down beyond "the SQL runs":

* the revision chains onto ``0061`` and nothing else branches off it — a
  second revision claiming the same parent would fork ``alembic upgrade
  head`` (the global single-head/linearity guarantee lives in
  ``test_issue137_migration_dedup.py`` and is head-agnostic);
* the model and the migration declare the SAME index — ``create_all``
  (dev/test) and the migration (production) must build the same
  invariant, or a schema created one way and migrated the other silently
  loses the backstop (the drift the #137/#154 migrations' agreement
  tests exist to prevent);
* the index actually enforces the reservation: a second ``pending`` row
  for one action is rejected while history rows for that action and
  reservations for other actions stay unbounded.

The execution test runs the migration's own ``upgrade()`` — through
``Operations.context``, the pattern ``test_issue137_migration_dedup.py``
established for replaying its constraint step — against a schema whose
model-created index was dropped first, so the DDL under test is the
migration's, not ``create_all``'s. No dedupe replay is needed here:
``pending`` cannot predate the fix (see the migration docstring), so
there are no legacy duplicates to survive.
"""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.database import AsyncSessionLocal, engine
from app.models import Base, Organization, RemediationAction, RemediationRun

BACKEND_DIR = Path(__file__).resolve().parents[1]
VERSIONS_DIR = BACKEND_DIR / "alembic" / "versions"
MIGRATION_PATH = VERSIONS_DIR / "0062_remediation_pending_reservation.py"

_REVISION_RE = re.compile(
    r'^revision(?::\s*[^=]+)?\s*=\s*["\']([^"\']+)["\']', re.MULTILINE
)
_DOWN_REVISION_RE = re.compile(
    r'^down_revision(?::\s*[^=]+)?\s*=\s*(?:["\']([^"\']+)["\']|None)',
    re.MULTILINE,
)


def _load_migration() -> Any:
    """Import the revision module (module-level statements only, no DB)."""
    spec = importlib.util.spec_from_file_location(
        "pulsegrid_migration_0062", MIGRATION_PATH
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


#: Loaded once: importing a revision module executes its constants and
#: ``from alembic import op`` (a proxy object), neither of which touches a DB.
MIGRATION = _load_migration()


def _revisions() -> dict[str, str | None]:
    """``{revision: down_revision}`` for every file in the versions directory."""
    found: dict[str, str | None] = {}
    for path in sorted(VERSIONS_DIR.glob("*.py")):
        source = path.read_text(encoding="utf-8")
        revision = _REVISION_RE.search(source)
        assert revision is not None, f"{path.name} declares no revision"
        down = _DOWN_REVISION_RE.search(source)
        assert down is not None, f"{path.name} declares no down_revision"
        found[revision.group(1)] = down.group(1)
    return found


@pytest_asyncio.fixture
async def migrated_schema() -> dict[str, int]:
    """Fresh schema whose reservation index comes from the migration.

    ``create_all`` builds the index from the model; this drops it and runs
    the migration's own ``upgrade()`` so the DDL under test is the
    migration's. Two actions are seeded: the guard test needs a second
    action to prove the index is per-action, not table-wide.
    """
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
        await conn.execute(text(f"DROP INDEX IF EXISTS {MIGRATION.INDEX_NAME}"))

        def _upgrade(sync_conn: Any) -> None:
            context = MigrationContext.configure(sync_conn)
            with Operations.context(context):
                MIGRATION.upgrade()

        await conn.run_sync(_upgrade)

    async with AsyncSessionLocal() as db:
        org = Organization(
            name="Migration Org", slug="migration-org", plan="free", max_monitors=3
        )
        db.add(org)
        await db.commit()
        await db.refresh(org)
        ids: dict[str, int] = {}
        for name in ("Restart web tier", "Restart api tier"):
            action = RemediationAction(
                org_id=org.id, name=name, url="https://remediate.test.io/hook"
            )
            db.add(action)
            await db.commit()
            await db.refresh(action)
            ids[name] = action.id
        ids["org_id"] = org.id
        return ids


# --- The revision chain -----------------------------------------------------------


def test_0062_chains_onto_0061_without_forking_it():
    """0062's own chain facts, stated so the next migration cannot break them.

    It sits directly on 0061 (the head #154 landed) and nothing else may
    claim that parent. The global guarantees — exactly one head, a linear
    chain with no orphan or cycle — live in
    ``test_issue137_migration_dedup.py``; duplicating them here with a
    hardcoded tip would just recreate the brittle failure #142 hit.
    """
    revisions = _revisions()
    assert revisions.get("0062") == "0061", (
        "0062 must chain directly onto the head #154 landed, or "
        "'alembic upgrade head' forks"
    )
    assert [r for r, d in revisions.items() if d == "0061"] == ["0062"]


# --- The model and the migration must not drift -----------------------------------


def test_model_declares_exactly_the_index_the_migration_adds():
    """``create_all`` (dev/test) and the migration (production) build the same
    invariant — same name, columns, uniqueness and WHERE predicate on both
    dialects — or a schema created one way and migrated the other silently
    loses the reservation backstop.
    """
    matches = [
        index
        for index in RemediationRun.__table__.indexes
        if index.name == MIGRATION.INDEX_NAME
    ]
    assert len(matches) == 1, "the model declares no (or a duplicate) reservation index"
    index = matches[0]
    assert index.unique is True
    assert [column.name for column in index.columns] == list(MIGRATION.INDEX_COLUMNS)
    for dialect in ("sqlite", "postgresql"):
        where = index.dialect_options[dialect]["where"]
        assert getattr(where, "text", where) == MIGRATION.INDEX_WHERE, (
            f"the model's {dialect} WHERE clause drifted from the migration's"
        )


# --- The migration's own DDL, executed --------------------------------------------


async def test_upgrade_creates_the_partial_unique_index(migrated_schema):
    """The index the migration creates is unique and partial on ``pending``."""
    async with engine.begin() as conn:
        row = (
            await conn.execute(
                text(
                    "SELECT sql FROM sqlite_master "
                    "WHERE type = 'index' AND name = :n"
                ),
                {"n": MIGRATION.INDEX_NAME},
            )
        ).first()
    assert row is not None, "the migration did not create the reservation index"
    assert "UNIQUE" in row[0].upper()
    assert MIGRATION.INDEX_WHERE in row[0]


async def test_index_rejects_a_second_pending_reservation(migrated_schema):
    """The reservation mutex, enforced by the migration's index.

    One ``pending`` row per action; the action's history rows and other
    actions' reservations stay unbounded (a plain unique on ``action_id``
    would wrongly reject the history rows).
    """
    insert_sql = text(
        "INSERT INTO remediation_runs (action_id, status) VALUES (:a, :s)"
    )
    async with engine.begin() as conn:
        # The winner's reservation, then its full history — all allowed.
        await conn.execute(insert_sql, {"a": migrated_schema["Restart web tier"], "s": "pending"})
        await conn.execute(insert_sql, {"a": migrated_schema["Restart web tier"], "s": "success"})
        await conn.execute(insert_sql, {"a": migrated_schema["Restart web tier"], "s": "skipped"})
        # A reservation for a DIFFERENT action is allowed too.
        await conn.execute(insert_sql, {"a": migrated_schema["Restart api tier"], "s": "pending"})

    # The loser of the reserve race: a second pending row for the same
    # action. This is the IntegrityError ``_reserve_attempt`` catches.
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(
                insert_sql, {"a": migrated_schema["Restart web tier"], "s": "pending"}
            )


async def test_downgrade_drops_the_index_and_keeps_the_rows(migrated_schema):
    """``downgrade()`` removes the mutex but destroys no run history.

    A ``pending`` row written while the fix was deployed survives the
    downgrade (it simply stops being mutually exclusive — documented in
    the migration docstring as the degraded state).
    """
    async with engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO remediation_runs (action_id, status) VALUES (:a, 'pending')"),
            {"a": migrated_schema["Restart web tier"]},
        )

        def _downgrade(sync_conn: Any) -> None:
            context = MigrationContext.configure(sync_conn)
            with Operations.context(context):
                MIGRATION.downgrade()

        await conn.run_sync(_downgrade)
        row = (
            await conn.execute(
                text("SELECT name FROM sqlite_master WHERE type = 'index' AND name = :n"),
                {"n": MIGRATION.INDEX_NAME},
            )
        ).first()
        assert row is None, "downgrade() left the reservation index in place"

    # The row survived, and with the index gone a second pending row is
    # no longer rejected — the mutex is provably absent, not just renamed.
    async with engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO remediation_runs (action_id, status) VALUES (:a, 'pending')"),
            {"a": migrated_schema["Restart web tier"]},
        )
    async with AsyncSessionLocal() as db:
        count = await db.scalar(text("SELECT count(*) FROM remediation_runs"))
    assert count == 2
