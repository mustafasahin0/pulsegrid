"""The Alembic chain must upgrade on SQLite: #161 and #312 (batch FK adds).

#161 — 0006 and 0042 added FK columns through plain ``op.add_column``.
SQLite cannot ALTER a constraint in place, so the upgrade raised
``NotImplementedError: No support for ALTER of constraints in SQLite
dialect`` and ``alembic upgrade head`` aborted at 0006 against any
SQLite database — the remaining revisions never ran.

#312 — 0009 and 0010 kept ``batch_alter_table`` but declared the FK
*inline* on the added column, leaving the constraint unnamed, so the
upgrade aborted at 0009 with ``ValueError: Constraint must have a
name``. Those were the last two blockers on the chain.

The fix in each case is the 0018/0051 pattern: ``batch_alter_table``
plus an explicitly *named* ``create_foreign_key``. Both halves are
required — batch mode alone rejects an unnamed constraint with that same
``ValueError``, and a named constraint outside batch mode hits the
``NotImplementedError`` above. (Routing this through ``render_as_batch``
in env.py was investigated instead and does not reroute an inline-FK
``add_column`` through the batch path — #161 cycle-4 evidence. It is
configured nowhere in this repo today; batch mode here comes from the
explicit ``batch_alter_table`` blocks in the migrations themselves.)

The app suite normally builds schema with ``Base.metadata.create_all``
and never executes migrations, so these tests are the first to run the
real chain: the actual ``alembic`` CLI in a subprocess, driven by
``DATABASE_URL`` at a fresh temp SQLite file — the same settings
override conftest.py turns for the in-memory test engine (environment
variables win over any .env file in pydantic-settings).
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


def _cols(db: Path, table: str) -> set[str]:
    """Column names of ``table`` (``PRAGMA table_info``, field 1)."""
    con = sqlite3.connect(db)
    try:
        return {row[1] for row in con.execute(f"PRAGMA table_info({table})")}
    finally:
        con.close()


def _indexes(db: Path, table: str) -> set[str]:
    """Index names on ``table`` (``PRAGMA index_list``, field 1)."""
    con = sqlite3.connect(db)
    try:
        return {row[1] for row in con.execute(f"PRAGMA index_list({table})")}
    finally:
        con.close()


def _notnull(db: Path, table: str, column: str) -> bool:
    """Whether ``column`` is declared NOT NULL (``table_info``, field 3)."""
    con = sqlite3.connect(db)
    try:
        for row in con.execute(f"PRAGMA table_info({table})"):
            if row[1] == column:
                return bool(row[3])
        raise AssertionError(f"{table}.{column} does not exist")
    finally:
        con.close()


def _table_exists(db: Path, table: str) -> bool:
    con = sqlite3.connect(db)
    try:
        return (
            con.execute(
                "SELECT count(*) FROM sqlite_master "
                "WHERE type='table' AND name=?",
                (table,),
            ).fetchone()[0]
            == 1
        )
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

    Runs 0007..0042 for real, against the schema those revisions build.
    While #312 blocked 0009/0010 this test had to ``stamp 0041`` over the
    span, which recorded the version without running the skipped
    revisions and so exercised 0042 against a schema missing everything
    0007..0041 creates. The stamp is gone now that the chain is
    SQLite-clean; the test keeps its own pin on 0042's semantics
    independently of the full-chain test below.
    """
    db, url = _fresh_sqlite(tmp_path, "issue161_0042.db")
    _alembic(["upgrade", "0006"], url)
    _alembic(["upgrade", "0042"], url)

    cols = _cols(db, "maintenance_windows")
    indexes = _indexes(db, "maintenance_windows")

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


def test_full_chain_upgrade_head_on_sqlite(tmp_path: Path) -> None:
    """The whole chain upgrades on SQLite — #312 was its last blocker.

    Asserts every migration ran (one ``Running upgrade`` transition per
    migration file on disk, so the expectation tracks the chain as it
    grows instead of hardcoding a revision count), that alembic itself
    reports the version table at head, and that the two FKs #312
    unblocked survived the batch rewrite carrying the semantics their
    inline ``sa.ForeignKey`` declared *and* ``app/models/models.py``
    still declares: ``incidents.heartbeat_id`` ON DELETE CASCADE (0009)
    and ``monitors.escalation_policy_id`` ON DELETE SET NULL (0010).
    Naming a constraint must not change ``ondelete``.
    """
    db, url = _fresh_sqlite(tmp_path, "issue312_head.db")

    versions_dir = BACKEND_DIR / "alembic" / "versions"
    revision_count = len(
        [p for p in versions_dir.glob("*.py") if p.name != "__init__.py"]
    )

    out = _alembic(["upgrade", "head"], url)
    applied = out.count("Running upgrade")
    assert applied == revision_count, (
        f"expected one transition per migration file "
        f"({revision_count}), alembic applied {applied}"
    )

    current = _alembic(["current"], url)
    assert "(head)" in current, f"version table is not at head: {current!r}"

    # The two FKs #312 unblocked, with their original ondelete actions.
    assert ("heartbeats", "heartbeat_id", "id", "CASCADE") in _fks(db, "incidents")
    assert (
        "escalation_policies",
        "escalation_policy_id",
        "id",
        "SET NULL",
    ) in _fks(db, "monitors")

    assert {"heartbeat_id", "monitor_id"} <= _cols(db, "incidents")
    assert "escalation_policy_id" in _cols(db, "monitors")
    assert "ix_incidents_heartbeat_id" in _indexes(db, "incidents")
    assert "ix_monitors_escalation_policy_id" in _indexes(db, "monitors")


def test_0009_0010_named_fk_roundtrip_on_sqlite(tmp_path: Path) -> None:
    """0009/0010's named FKs survive a downgrade and a re-upgrade.

    Batch mode rebuilds each table from the reflected schema, so dropping
    the column drops its constraint with it — neither ``downgrade()``
    needs an explicit ``drop_constraint``. That is verified here by
    running it rather than assumed: the constraints must be gone (and
    0009's ``incidents.monitor_id`` NOT NULL restored, and the
    ``heartbeats`` table dropped) before the re-upgrade puts them back.
    """
    db, url = _fresh_sqlite(tmp_path, "issue312_roundtrip.db")
    _alembic(["upgrade", "0010"], url)

    _alembic(["downgrade", "0008"], url)
    assert "0008" in _alembic(["current"], url)

    assert "heartbeat_id" not in _cols(db, "incidents")
    assert "escalation_policy_id" not in _cols(db, "monitors")
    assert ("heartbeats", "heartbeat_id", "id", "CASCADE") not in _fks(db, "incidents")
    assert (
        "escalation_policies",
        "escalation_policy_id",
        "id",
        "SET NULL",
    ) not in _fks(db, "monitors")
    assert _notnull(db, "incidents", "monitor_id")
    assert not _table_exists(db, "heartbeats")

    # Re-upgrade: the named constraints are recreated cleanly, so the
    # round trip is stable in both directions.
    _alembic(["upgrade", "0010"], url)
    assert ("heartbeats", "heartbeat_id", "id", "CASCADE") in _fks(db, "incidents")
    assert (
        "escalation_policies",
        "escalation_policy_id",
        "id",
        "SET NULL",
    ) in _fks(db, "monitors")
    assert "ix_incidents_heartbeat_id" in _indexes(db, "incidents")
    assert "ix_monitors_escalation_policy_id" in _indexes(db, "monitors")
