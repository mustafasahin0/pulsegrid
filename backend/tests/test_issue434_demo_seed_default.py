"""Regression tests for issue #434: demo login and live demo status page
dead out of the box because ``.env.example`` pinned
``SEED_DEMO_DATA=false``.

The shipped example must defer to the code default (``None`` ->
``is_development``) instead of pinning seeding off in every environment,
while production safety and the explicit ``SEED_DEMO_DATA=false``
opt-out are preserved. The empty value the example ships must parse as
"unset" rather than raising a pydantic bool-parsing error.
"""
import re
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from app.core.config import Settings

STRONG_SECRET = "a-different-strong-secret-generated-for-production-0123456789"
STRONG_DB_URL = (
    "postgresql+asyncpg://pulsegrid:a-different-strong-db-password"
    "@db:5432/pulsegrid"
)
KNOWN_SECRET = "change-me-generate-with-openssl-rand-hex-32"
KNOWN_DB_URL = (
    "postgresql+asyncpg://pulsegrid:change-me-strong-password@db:5432/pulsegrid"
)

# backend/tests/<this file> -> parents[1] = backend/ -> parents[2] = repo
# root (same resolution as test_issue398_env_example_sync.py).
REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_EXAMPLE = REPO_ROOT / ".env.example"


def _settings(monkeypatch, *, env=None, **kwargs):
    # Isolate from the suite-wide env (conftest sets SECRET_KEY /
    # SEED_DEMO_DATA) and from any local .env file, then apply the
    # test's explicit env-var overrides (after the delenv pass, so they
    # survive until Settings is constructed).
    for var in ("SECRET_KEY", "SEED_DEMO_DATA", "DATABASE_URL", "ENVIRONMENT"):
        monkeypatch.delenv(var, raising=False)
    for key, value in (env or {}).items():
        monkeypatch.setenv(key, value)
    kwargs.setdefault("_env_file", None)
    # Non-development Settings require an MFA Fernet key; supply a
    # throwaway one so these tests exercise only the seed rule.
    kwargs.setdefault("mfa_encryption_key", Fernet.generate_key().decode())
    return Settings(**kwargs)


def _example_value(key: str) -> str | None:
    """Value of the first ``^[KEY]=`` line in .env.example, or None.

    Comment lines never match: the anchor requires the key at column 0.
    """
    if not ENV_EXAMPLE.exists():
        pytest.skip(f"{ENV_EXAMPLE} not present in this environment")
    for line in ENV_EXAMPLE.read_text(encoding="utf-8").splitlines():
        if line.startswith(f"{key}="):
            # Drop any trailing inline comment (e.g. the
            # `ENVIRONMENT=development  # development | staging | ...`
            # annotation) the way a dotenv parser would.
            return line.split("=", 1)[1].split("#", 1)[0].strip()
    return None


def test_empty_seed_demo_data_means_unset_in_development(monkeypatch):
    # `SEED_DEMO_DATA=` (the shipped example form) must not raise and
    # must fall through to the development default.
    settings = _settings(
        monkeypatch,
        environment="development",
        secret_key=KNOWN_SECRET,
        database_url=KNOWN_DB_URL,
        seed_demo_data="",
    )
    assert settings.seed_demo_data is True


def test_empty_seed_demo_data_via_environment_in_development(monkeypatch):
    # Same, but through the env-var path pydantic-settings takes when
    # reading a real .env file.
    settings = _settings(
        monkeypatch,
        env={"SEED_DEMO_DATA": ""},
        environment="development",
        secret_key=KNOWN_SECRET,
        database_url=KNOWN_DB_URL,
    )
    assert settings.seed_demo_data is True


def test_whitespace_seed_demo_data_means_unset_outside_development(monkeypatch):
    settings = _settings(
        monkeypatch,
        environment="staging",
        secret_key=STRONG_SECRET,
        database_url=STRONG_DB_URL,
        seed_demo_data="   ",
    )
    assert settings.seed_demo_data is False


def test_explicit_false_still_opts_out_in_development(monkeypatch):
    settings = _settings(
        monkeypatch,
        environment="development",
        secret_key=KNOWN_SECRET,
        database_url=KNOWN_DB_URL,
        seed_demo_data=False,
    )
    assert settings.seed_demo_data is False


def test_explicit_false_string_still_opts_out_in_development(monkeypatch):
    settings = _settings(
        monkeypatch,
        env={"SEED_DEMO_DATA": "false"},
        environment="development",
        secret_key=KNOWN_SECRET,
        database_url=KNOWN_DB_URL,
    )
    assert settings.seed_demo_data is False


def test_empty_seed_demo_data_in_production_stays_off(monkeypatch):
    # Empty defers to the environment default, which is off outside
    # development — no startup error, no seeding.
    settings = _settings(
        monkeypatch,
        environment="production",
        secret_key=STRONG_SECRET,
        database_url=STRONG_DB_URL,
        seed_demo_data="",
    )
    assert settings.seed_demo_data is False


def test_production_still_rejects_explicit_demo_seeding(monkeypatch):
    with pytest.raises(ValidationError):
        _settings(
            monkeypatch,
            environment="production",
            secret_key=STRONG_SECRET,
            database_url=STRONG_DB_URL,
            seed_demo_data=True,
        )


def test_env_example_does_not_pin_seed_demo_data_off():
    # The key must stay documented (test_issue398_env_example_sync.py
    # requires a column-0 assignment line), but its value must not pin
    # seeding off (or on): empty defers to the environment default.
    value = _example_value("SEED_DEMO_DATA")
    assert value is not None, ".env.example is missing a SEED_DEMO_DATA= line"
    assert value == "", (
        f".env.example sets SEED_DEMO_DATA={value!r}; an explicit value "
        "overrides the environment default and breaks the documented "
        "fresh-setup demo tenant (issue #434)"
    )


def test_env_example_flow_seeds_demo_in_development(monkeypatch):
    # End-to-end pin of the documented flow: take ENVIRONMENT and
    # SEED_DEMO_DATA exactly as shipped in .env.example and feed them
    # through pydantic-settings; the result must seed the demo tenant.
    environment = _example_value("ENVIRONMENT")
    seed_value = _example_value("SEED_DEMO_DATA")
    assert environment == "development", (
        f".env.example ENVIRONMENT={environment!r}, expected 'development'"
    )
    settings = _settings(
        monkeypatch,
        env={"ENVIRONMENT": environment, "SEED_DEMO_DATA": seed_value},
        secret_key=KNOWN_SECRET,
        database_url=KNOWN_DB_URL,
    )
    assert settings.seed_demo_data is True


def test_env_example_contains_no_false_pin_for_seed_demo_data():
    if not ENV_EXAMPLE.exists():
        # Skipped inside the backend image, whose build context is
        # ./backend and does not ship the repo-root doc file (same
        # rationale as test_issue398_env_example_sync.py).
        pytest.skip(f"{ENV_EXAMPLE} not present in this environment")
    text = ENV_EXAMPLE.read_text(encoding="utf-8")
    assert not re.search(r"(?m)^SEED_DEMO_DATA=false\s*$", text), (
        ".env.example must not pin SEED_DEMO_DATA=false (issue #434)"
    )
