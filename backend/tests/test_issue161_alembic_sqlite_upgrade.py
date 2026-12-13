"""Issue #161: the Alembic chain must upgrade on SQLite (batch-mode FK adds).

0006 and 0042 added FK columns through plain ``op.add_column``. SQLite
cannot ALTER a constraint in place, so the upgrade raised
``NotImplementedError: No support for ALTER of constraints in SQLite
dialect`` and ``alembic upgrade head`` aborted at 0006 against any
SQLite database — the remaining revisions never ran. The fix follows the
0018/0051 pattern: ``batch_alter_table`` plus an explicitly *named*
``create_foreign_key``. Both halves are required: batch mode alone
rejects an unnamed constraint with ``ValueError: Constraint must have a
name``, and ``render_as_batch`` in env.py does not reroute an inline-FK
``add_column`` through the batch path (issue cycle-4 evidence).

The app suite normally builds schema with ``Base.metadata.create_all``
and never executes migrations, so these tests are the first to run the
real chain: the actual ``alembic`` CLI in a subprocess, driven by
``DATABASE_URL`` at a fresh temp SQLite file — the same settings
override conftest.py turns for the in-memory test engine (environment
variables win over any .env file in pydantic-settings).

Scope is deliberately what #161 claims: the chain passes 0006 (upgrade
and downgrade round-trip) and 0042's batch-wrapped self-FK add works. A
full ``upgrade head`` on SQLite is NOT asserted end-to-end: revisions
0009/0010 carry separate unnamed-FK blockers tracked in #312, so the
chain cannot reach head until that issue lands. The 0042 test therefore
builds the real pre-0042 table via 0006's own ``create_table`` and
stamps the version over the #312-blocked intervening revisions before
running 0042 itself — the only revision between 0041 and 0042 in the
linear chain.
"""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]

#: Each alembic invocation is a fresh interpreter running seconds of
#: migrations; the bound only catches a genuine hang.
ALEMBIC_TIMEOUT_S = 300


def _run_alembic(args: list[str], database_url: str) -> subprocess.CompletedProcess[str]:
    """Run the real alembic CLI (cwd=backend/) against ``database_url``."""
    env = {**os.environ, "DATABASE_URL": database_url}
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=ALEMBIC_TIMEOUT_S,
        check=False,
    )


def _alembic(args: list[str], database_url: str) -> str:
    """Run alembic and assert success; return combined output."""
    proc = _run_alembic(args, database_url)
    assert proc.returncode == 0, (
        f"alembic {' '.join(args)} failed (exit {proc.returncode}):\n"
        f"--- stdout ---\n{proc.stdout}\n--- stderr ---\n{proc.stderr}"
    )
    return proc.stdout + proc.stderr


def _fresh_sqlite(tmp_path: Path, name: str) -> tuple[Path, str]:
    """A never-used temp file DB path plus its sqlite+aiosqlite URL."""
    db = tmp_path / name
    assert not db.exists()
    return db, f"sqlite+aiosqlite:///{db}"


def _fks(db: Path, table: str) -> set[tuple[str, str, str, str]]:
    """``(referred table, local column, remote column, on_delete)`` per FK.

    PRAGMA ``foreign_key_list`` columns: id, seq, table, from, to,
    on_update, on_delete, match. Table names and the on_delete action
    are normalized case so the assertions compare semantics, not DDL
    spelling.
    """
    con = sqlite3.connect(db)
    try:
        return {
            (row[2].lower(), row[3], row[4], (row[6] or "").upper())
            for row in con.execute(f"PRAGMA foreign_key_list({table})")
        }
    finally:
        con.close()


def test_upgrade_to_0006_succeeds_on_sqlite(tmp_path: Path) -> None:
    """The chain runs through 0006 — the revision that aborted the upgrade."""
    db, url = _fresh_sqlite(tmp_path, "issue161_up.db")

    _alembic(["upgrade", "0006"], url)
    assert "0006" in _alembic(["current"], url)

    con = sqlite3.connect(db)
    try:
        incidents_cols = {
            row[1] for row in con.execute("PRAGMA table_info(incidents)")
        }
        assert {"acknowledged_at", "acknowledged_by"} <= incidents_cols
        mw_cols = {
            row[1]
            for row in con.execute("PRAGMA table_info(maintenance_windows)")
        }
        assert {
            "org_id",
            "monitor_id",
            "title",
            "starts_at",
            "ends_at",
            "created_by",
        } <= mw_cols
    finally:
        con.close()

    # The FK survived the batch rewrite with the original semantics:
    # users.id, ON DELETE SET NULL (was an inline sa.ForeignKey).
    assert ("users", "acknowledged_by", "id", "SET NULL") in _fks(db, "incidents")


def test_0006_downgrade_roundtrip_on_sqlite(tmp_path: Path) -> None:
    """The batch-wrapped downgrade drops the FK column on SQLite too."""
    db, url = _fresh_sqlite(tmp_path, "issue161_down.db")
    _alembic(["upgrade", "0006"], url)

    _alembic(["downgrade", "0005"], url)
    assert "0005" in _alembic(["current"], url)

    con = sqlite3.connect(db)
    try:
        incidents_cols = {
            row[1] for row in con.execute("PRAGMA table_info(incidents)")
        }
        assert "acknowledged_by" not in incidents_cols
        assert "acknowledged_at" not in incidents_cols
        leftover = con.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type='table' AND name='maintenance_windows'"
        ).fetchall()
        assert leftover == []
    finally:
        con.close()


def test_0042_parent_id_self_fk_succeeds_on_sqlite(tmp_path: Path) -> None:
    """0042's self-FK add runs on SQLite — the second non-batch blocker.

    0007..0041 cannot run on SQLite yet (#312 blocks 0009/0010), so the
    test builds the real pre-0042 table via 0006's own ``create_table``,
    stamps the version over the blocked span (stamp records the version
    without running the skipped revisions), then runs 0042 itself.
    """
    db, url = _fresh_sqlite(tmp_path, "issue161_0042.db")
    _alembic(["upgrade", "0006"], url)
    _alembic(["stamp", "0041"], url)
    _alembic(["upgrade", "0042"], url)

    con = sqlite3.connect(db)
    try:
        cols = {
            row[1]
            for row in con.execute("PRAGMA table_info(maintenance_windows)")
        }
        indexes = {
            row[1]
            for row in con.execute("PRAGMA index_list(maintenance_windows)")
        }
    finally:
        con.close()

    assert {
        "recurrence",
        "recurrence_interval",
        "recurrence_days",
        "recurrence_until",
        "parent_id",
    } <= cols
    # Self-FK with the original semantics: maintenance_windows.id,
    # ON DELETE CASCADE (was an inline sa.ForeignKey).
    assert (
        "maintenance_windows",
        "parent_id",
        "id",
        "CASCADE",
    ) in _fks(db, "maintenance_windows")
    assert {
        "ix_maintenance_windows_parent_id",
        "uq_maintenance_occurrence_parent_start",
    } <= indexes
