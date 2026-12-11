"""Regression tests for issue #127: CHECK_TIMEOUT_SECONDS was advertised as
the global worker check timeout — defined in Settings and documented in
.env.example — but no application code ever read it. Every check path bounds
itself with the monitor's own ``timeout_ms`` (non-nullable, default 10000),
and workflow steps use a hardcoded per-step constant.

The fix removes the dead knob instead of wiring it as a global cap:
``Monitor.timeout_ms`` is non-nullable, so a ``min(monitor.timeout_ms, cap)``
"cap" could only ever shorten checks and risk turning slow-but-healthy
targets into false DOWNs. These tests pin the removal in both halves of the
defect: the Settings field and the .env.example documentation line.
"""
import re
from pathlib import Path

import pytest

from app.core.config import Settings

# backend/tests/<this file> -> parents[1] = backend/ -> parents[2] = repo root.
ENV_EXAMPLE = Path(__file__).resolve().parents[2] / ".env.example"


def _fresh_settings(monkeypatch, **kwargs):
    # Isolate from suite-wide env (conftest) and any local .env file, then
    # build a Settings instance the way the CORS regression tests do.
    for var in ("SECRET_KEY", "SEED_DEMO_DATA", "DATABASE_URL", "ENVIRONMENT"):
        monkeypatch.delenv(var, raising=False)
    kwargs.setdefault("_env_file", None)
    return Settings(**kwargs)


def test_check_timeout_seconds_absent_from_settings(monkeypatch):
    # The dead field must not exist on the model or on any instance.
    assert "check_timeout_seconds" not in Settings.model_fields
    parsed = _fresh_settings(monkeypatch)
    assert not hasattr(parsed, "check_timeout_seconds")


def test_stale_check_timeout_env_var_is_ignored(monkeypatch, tmp_path):
    # Operators who followed the old .env.example copied it to .env, so the
    # stale CHECK_TIMEOUT_SECONDS key sits in their .env file (or shell
    # env). Settings must construct without crashing and without
    # resurrecting the field: extra="ignore" drops the stale .env-file key,
    # and pydantic-settings only binds environment variables that match
    # declared fields, so the shell-env case never becomes an extra field
    # either (verified: even extra="forbid" does not trip on it).
    stale_env_file = tmp_path / ".env"
    stale_env_file.write_text("CHECK_TIMEOUT_SECONDS=2\n", encoding="utf-8")
    monkeypatch.setenv("CHECK_TIMEOUT_SECONDS", "2")
    for var in ("SECRET_KEY", "SEED_DEMO_DATA", "DATABASE_URL", "ENVIRONMENT"):
        monkeypatch.delenv(var, raising=False)
    parsed = Settings(_env_file=stale_env_file)
    assert "check_timeout_seconds" not in Settings.model_fields
    assert not hasattr(parsed, "check_timeout_seconds")


def test_env_example_does_not_advertise_check_timeout():
    # The issue cites the .env.example assignment line as the misleading
    # half of the defect; it must stay removed. (Anchored to an assignment
    # line so the explanatory "removed in #127" comment still passes; a
    # re-added CHECK_TIMEOUT_SECONDS=<value> line fails.) Skipped inside the
    # backend image, whose build context is ./backend and does not ship the
    # repo-root doc file.
    if not ENV_EXAMPLE.exists():
        pytest.skip(f"{ENV_EXAMPLE} not present in this environment")
    text = ENV_EXAMPLE.read_text(encoding="utf-8")
    assert not re.search(r"^CHECK_TIMEOUT_SECONDS\s*=", text, re.MULTILINE)
