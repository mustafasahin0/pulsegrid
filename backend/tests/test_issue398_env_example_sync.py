"""Regression test for issue #398: ``.env.example`` must document every
field of ``class Settings`` in ``backend/app/core/config.py``.

Two committed contract claims make this an invariant, not a preference:

- ``.claude/context/ops-and-environments.md`` ("Environment Variables"):
  "``.env.example`` is tracked and is the canonical list of supported
  configuration keys."
- ``.claude/rules/security-and-tenancy.md`` ("Authentication, Tokens &
  Secrets"): "Keep ``.env.example`` in sync with every key read in
  ``backend/app/core/config.py``."

The check is deliberately ONE-DIRECTIONAL (config.py -> .env.example):
every Settings field, uppercased, must have a matching ``^[A-Z][A-Z0-9_]*=``
key line. Extra keys must NOT fail it — the compose-level interpolation
keys (POSTGRES_*, REDIS_HOST/PORT/DB, NGINX_*, BACKEND_*, FRONTEND_PORT,
NEXT_PUBLIC_API_URL, COMPOSE_PROJECT_NAME) are consumed by
docker-compose.yml and are not Settings fields.

At the base of this fix the check fails with exactly 8 misses (SMTP_HOST,
SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM, REFRESH_TOKEN_EXPIRE_DAYS,
RATE_LIMIT_AUTH_PER_MINUTE, RATE_LIMIT_WINDOW_SECONDS); it passes once they
are documented.
"""
import ast
import re
from pathlib import Path

import pytest

from app.core.config import Settings

# backend/tests/<this file> -> parents[1] = backend/ -> parents[2] = repo
# root. Resolved from __file__, never from the cwd, so the check behaves
# identically from `cd backend && pytest` and from any CI working directory
# (same resolution as test_check_timeout_setting.py).
REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_PY = REPO_ROOT / "backend" / "app" / "core" / "config.py"
ENV_EXAMPLE = REPO_ROOT / ".env.example"


def _settings_field_names() -> list[str]:
    """Annotated field names declared directly in the Settings class body.

    Parsed from source so the check is a pure file-contract test;
    ``test_field_parse_matches_model_fields`` below pins the parse against
    pydantic's own field set so it cannot silently weaken.
    """
    tree = ast.parse(CONFIG_PY.read_text(encoding="utf-8"))
    cls = next(
        (
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.ClassDef) and node.name == "Settings"
        ),
        None,
    )
    assert cls is not None, f"no 'class Settings' found in {CONFIG_PY}"
    fields = [
        stmt.target.id
        for stmt in cls.body
        if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name)
    ]
    assert fields, f"no annotated fields found in class Settings in {CONFIG_PY}"
    return fields


def _documented_keys(text: str) -> set[str]:
    """Keys documented as ``^[A-Z][A-Z0-9_]*=`` assignment lines.

    Comment lines (``#SMTP_HOST=``) never match: the anchor requires the
    key at column 0, so a commented-out example does not count as
    documentation.
    """
    return set(re.findall(r"(?m)^([A-Z][A-Z0-9_]*)=", text))


def test_env_example_documents_every_settings_field():
    if not ENV_EXAMPLE.exists() or not CONFIG_PY.exists():
        # Skipped inside the backend image, whose build context is ./backend
        # and does not ship the repo-root doc file (same rationale as
        # test_check_timeout_setting.py). In any repo checkout both files
        # are tracked, so the check always runs in CI and local gates.
        pytest.skip(f"{ENV_EXAMPLE} / {CONFIG_PY} not present in this environment")
    fields = _settings_field_names()
    documented = _documented_keys(ENV_EXAMPLE.read_text(encoding="utf-8"))
    missing = sorted(name.upper() for name in fields if name.upper() not in documented)
    assert not missing, (
        f".env.example is missing {len(missing)} key(s) for Settings fields "
        f"the application reads: {', '.join(missing)}. Every key read in "
        "backend/app/core/config.py must be documented in .env.example with "
        "a safe placeholder value (.claude/rules/security-and-tenancy.md; "
        ".claude/context/ops-and-environments.md). Extra keys are NOT "
        "checked: compose-level interpolation keys are legitimate."
    )


def test_field_parse_matches_model_fields():
    """Anti-vacuity guard: the AST parse must see exactly pydantic's fields.

    If config.py ever declares a field in a way the AST parse misses (or a
    field is removed), this fails loudly instead of silently weakening the
    documentation check above.
    """
    if not CONFIG_PY.exists():
        pytest.skip(f"{CONFIG_PY} not present in this environment")
    assert sorted(_settings_field_names()) == sorted(Settings.model_fields)
