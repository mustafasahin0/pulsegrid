"""Issue #263: Alembic must not push DATABASE_URL through ConfigParser.

``alembic/env.py`` used to call
``config.set_main_option("sqlalchemy.url", settings.database_url)``. That value
is handed to ``configparser.ConfigParser.set``, whose
``BasicInterpolation.before_set`` raises on any raw ``%`` that is not part of a
``%(name)s`` reference — alembic's own docstring for ``set_main_option``
documents the escaping requirement. A ``DATABASE_URL`` whose credentials are
percent-encoded (``%40`` for ``@``, ``%23`` for ``#``, ``%3A`` for ``:``) is
standard practice when the password contains one of those characters, so every
alembic command — including the ``docker compose run --rm backend alembic
upgrade head`` that CLAUDE.md's deploy order requires *first* — died with::

    ValueError: invalid interpolation syntax in
    'postgresql+asyncpg://pulsegrid:p%40ssw0rd@db:5432/pulsegrid' at position 32

raised from ``env.py`` at import time, before a connection was even attempted.
The app itself was unaffected (``settings.database_url`` is a plain pydantic
field with no ConfigParser in its path), so only the migration path broke.

The fix overlays the URL key in the dict handed to ``async_engine_from_config``
instead of storing it in the ``ConfigParser``. That keeps the URL byte-for-byte
intact and leaves the offline path — which passes the URL straight to
``context.configure(url=...)`` — untouched, so no escaping can leak a literal
``%%`` into emitted SQL.

Two measured constraints shape what these tests can assert:

* The URL handling ran at **import** time, before the ``is_offline_mode()``
  branch, so even ``--sql`` hit the bug: no database is needed to reproduce it.
* The full chain cannot be rendered offline. ``0044`` reflects through
  ``op.get_bind().execute(...).scalars()`` and alembic's mock offline connection
  returns ``None``, so ``upgrade head --sql`` raises ``AttributeError`` at 0044
  *even for a perfectly valid URL*. The offline assertions are therefore bounded
  at ``0043``, the last revision that renders offline.

The harness is deliberately self-contained rather than imported from
``test_issue161_alembic_sqlite_upgrade.py`` (which established the real-CLI
subprocess shape for #161), so the two files stay independent.
"""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

from sqlalchemy.engine import make_url

BACKEND_DIR = Path(__file__).resolve().parents[1]

#: Each alembic invocation is a fresh interpreter running seconds of
#: migrations; the bound only catches a genuine hang.
ALEMBIC_TIMEOUT_S = 300

#: Highest revision whose SQL renders in offline (``--sql``) mode.
OFFLINE_SAFE_REVISION = "0043"

#: Revision bound for the online runs: 0009/0010 carry unnamed-FK blockers
#: tracked in #312, so the SQLite chain cannot reach head yet.
ONLINE_REVISION = "0008"

#: ``%40`` is an encoded ``@`` — the shape #263 reports. Offline mode never
#: connects, so the host is never resolved.
PCT_ENCODED_POSTGRES_URL = "postgresql+asyncpg://pulsegrid:p%40ssw0rd@db:5432/pulsegrid"
PLAIN_POSTGRES_URL = (
    "postgresql+asyncpg://pulsegrid:change-me-strong-password@db:5432/pulsegrid"
)

#: Output fragments meaning the subprocess never actually reached alembic. A
#: load error also exits non-zero, so without this guard a broken harness could
#: be mistaken for a verdict about ``env.py``.
_HARNESS_BREAKAGE = (
    "No such file or directory",
    "Executable does not exist",
    "Cannot find module",
    "No module named",
    "ModuleNotFoundError",
    "command not found",
)


def _run_alembic(
    args: list[str], database_url: str
) -> subprocess.CompletedProcess[str]:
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


def _assert_reached_alembic(
    proc: subprocess.CompletedProcess[str], label: str
) -> None:
    """Fail loudly if the subprocess never ran alembic at all."""
    output = f"{proc.stdout}\n{proc.stderr}"
    for fragment in _HARNESS_BREAKAGE:
        assert fragment not in output, (
            f"{label}: the alembic subprocess never ran ({fragment!r} in "
            f"output), so this says nothing about env.py.\n"
            f"--- stdout ---\n{proc.stdout}\n--- stderr ---\n{proc.stderr}"
        )


def _offline_sql(args: list[str], database_url: str, label: str) -> str:
    """Run an offline ``--sql`` upgrade and return its emitted SQL."""
    proc = _run_alembic([*args, "--sql"], database_url)
    _assert_reached_alembic(proc, label)
    assert proc.returncode == 0, (
        f"{label}: alembic {' '.join(args)} --sql failed "
        f"(exit {proc.returncode}):\n"
        f"--- stdout ---\n{proc.stdout}\n--- stderr ---\n{proc.stderr}"
    )
    return proc.stdout


def _applied_revisions(db: Path) -> set[str]:
    """Revision ids recorded in ``alembic_version`` for a migrated SQLite DB."""
    con = sqlite3.connect(db)
    try:
        return {row[0] for row in con.execute("SELECT version_num FROM alembic_version")}
    finally:
        con.close()


def test_percent_encoded_url_renders_offline_sql() -> None:
    """A percent-encoded DATABASE_URL no longer aborts env.py at import.

    RED at the parent commit (``9f850a3``): this exact command exited **1** with
    ``ValueError: invalid interpolation syntax in
    'postgresql+asyncpg://pulsegrid:p%40ssw0rd@db:5432/pulsegrid' at position
    32`` raised from ``env.py`` via ``configparser.BasicInterpolation.before_set``,
    and emitted **zero** SQL.
    """
    sql = _offline_sql(
        ["upgrade", OFFLINE_SAFE_REVISION],
        PCT_ENCODED_POSTGRES_URL,
        "percent-encoded offline",
    )

    assert "invalid interpolation syntax" not in sql
    # The run really rendered the chain rather than succeeding vacuously.
    assert "CREATE TABLE" in sql
    # Guard against "fixing" the crash by escaping: a literal ``%%`` here would
    # mean the URL was mangled on its way out.
    assert "%%" not in sql


def test_percent_encoded_offline_sql_matches_plain_url_control() -> None:
    """The percent-encoded URL must not perturb the emitted SQL at all.

    Byte-identical output is the strongest available guard against the other
    half of the bug class: measured at the fix's head, the ``%40`` run and the
    plain run produce the same 47793 bytes (same md5).
    """
    pct_sql = _offline_sql(
        ["upgrade", OFFLINE_SAFE_REVISION],
        PCT_ENCODED_POSTGRES_URL,
        "percent-encoded offline",
    )
    plain_sql = _offline_sql(
        ["upgrade", OFFLINE_SAFE_REVISION],
        PLAIN_POSTGRES_URL,
        "plain-url offline control",
    )

    assert pct_sql == plain_sql


def test_online_migration_opens_the_percent_decoded_database(tmp_path: Path) -> None:
    """The changed online path hands SQLAlchemy the URL, decoded exactly once.

    This is the assertion that exercises the fix: the offline path never reaches
    ``engine_options()``, so an offline-only test could not tell "no longer
    raises" from "the engine was silently built from the ``alembic.ini``
    placeholder". SQLAlchemy percent-decodes a SQLite database path, so a URL
    carrying ``%40`` must create ``p@ss.db`` — and an escaping "fix" would create
    ``p%@ss.db`` instead, which this catches.
    """
    db_dir = tmp_path / "db"
    db_dir.mkdir()
    db = db_dir / "p%40ss.db"
    url = f"sqlite+aiosqlite:///{db}"

    proc = _run_alembic(["upgrade", ONLINE_REVISION], url)
    _assert_reached_alembic(proc, "percent-encoded online")
    assert proc.returncode == 0, (
        f"alembic upgrade {ONLINE_REVISION} failed (exit {proc.returncode}):\n"
        f"--- stdout ---\n{proc.stdout}\n--- stderr ---\n{proc.stderr}"
    )

    # Derived from SQLAlchemy's own parsing so the expectation tracks its
    # decoding semantics rather than a hardcoded guess.
    expected_name = Path(make_url(url).database).name
    assert expected_name == "p@ss.db"

    created = sorted(path.name for path in db_dir.iterdir())
    assert created == [expected_name], (
        f"expected the engine to open {expected_name!r} and nothing else, "
        f"got {created!r}"
    )
    # The migrations really applied to that database.
    assert _applied_revisions(db_dir / expected_name) == {ONLINE_REVISION}


def test_online_migration_control_url_still_migrates(tmp_path: Path) -> None:
    """A URL with no ``%`` still migrates — no regression for the common case."""
    db_dir = tmp_path / "db"
    db_dir.mkdir()
    db = db_dir / "plain.db"
    url = f"sqlite+aiosqlite:///{db}"

    proc = _run_alembic(["upgrade", ONLINE_REVISION], url)
    _assert_reached_alembic(proc, "plain-url online control")
    assert proc.returncode == 0, (
        f"alembic upgrade {ONLINE_REVISION} failed (exit {proc.returncode}):\n"
        f"--- stdout ---\n{proc.stdout}\n--- stderr ---\n{proc.stderr}"
    )

    assert sorted(path.name for path in db_dir.iterdir()) == ["plain.db"]
    assert _applied_revisions(db) == {ONLINE_REVISION}
