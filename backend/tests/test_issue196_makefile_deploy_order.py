"""Issue #196 regression: the Makefile deploy flow must apply pending
schema migrations BEFORE the stack starts, and restart nginx after the
containers are (re)created.

Historically the FastAPI backend ran ``Base.metadata.create_all`` at
startup (``init_db`` via the lifespan in ``app.main``), so a flow that
started the new image first and migrated afterwards — the old ``make up``
(``up -d --build``) plus ``make migrate`` (``exec`` into the already-running
backend) — let container startup create the tables that a pending
table-adding migration would create, and ``alembic upgrade head`` then
failed with ``DuplicateTableError``.

Phase 9a (Rust migration cutover) replaced Alembic with a squashed sqlx
baseline and the ``pulsegrid-rust migrate`` one-off container, and the
Rust server never runs DDL at startup. The safe order is unchanged —
migrate before anything starts, so the schema and the running code stay
in lockstep — and nginx still keeps proxying to the old container IPs
after a recreate (502s) unless it is restarted.

These tests dry-run the targets (``make -n`` — nothing is executed) and
pin the safe order documented in CLAUDE.md/README: build -> ``run --rm
rust /app/pulsegrid-rust migrate`` -> ``up -d`` -> ``restart nginx``, with
``migrate`` itself running in a one-off container instead of exec-ing into
a running service. They fail against the pre-fix Makefile, whose ``up``
was a bare ``up -d --build`` with no migration step.

Skipped inside a service image: its build context does not include the
repo-root Makefile.
"""

import shutil
import subprocess
from pathlib import Path

import pytest


def _find_repo_root() -> Path | None:
    """Return the checkout root (the dir holding Makefile + compose file)."""
    for parent in Path(__file__).resolve().parents:
        if (parent / "Makefile").is_file() and (parent / "docker-compose.yml").is_file():
            return parent
    return None


REPO_ROOT = _find_repo_root()
MAKE = shutil.which("make")

pytestmark = pytest.mark.skipif(
    REPO_ROOT is None or MAKE is None,
    reason="needs a repo checkout with make (absent inside the backend image)",
)

# COMPOSE is pinned on the make command line so the dry-run output is
# deterministic regardless of the caller's environment.
_DRY_RUN_ENV_ASSIGNMENT = "COMPOSE=docker compose"

# The safe deploy order, in sequence (issue #196 / CLAUDE.md): images
# built, migrations applied via a one-off container BEFORE anything
# starts, stack started, nginx restarted so it drops cached upstream IPs.
# Phase 9a: the migration step is the sqlx baseline via the Rust binary.
SAFE_ORDER_NEEDLES = (
    "docker compose build",
    "docker compose run --rm rust /app/pulsegrid-rust migrate",
    "docker compose up -d",
    "docker compose restart nginx",
)


def _dry_run(target: str) -> str:
    proc = subprocess.run(
        [MAKE, "-n", target, _DRY_RUN_ENV_ASSIGNMENT],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, f"`make -n {target}` failed: {proc.stderr}"
    return proc.stdout


def _position(output: str, needle: str) -> int:
    idx = output.find(needle)
    assert idx >= 0, f"expected {needle!r} in `make -n` output:\n{output}"
    return idx


@pytest.mark.parametrize("target", ["up", "deploy"])
def test_start_targets_run_safe_deploy_order(target: str) -> None:
    output = _dry_run(target)
    positions = [_position(output, needle) for needle in SAFE_ORDER_NEEDLES]
    assert positions == sorted(positions), (
        f"`make -n {target}` does not run build -> migrate -> up -> "
        f"restart nginx in that order:\n{output}"
    )
    # `up -d` must not rebuild images itself: a post-migration --build
    # would start the stack on an image whose migrations were never
    # applied by the one-off container (the collision, deferred).
    assert "up -d --build" not in output


def test_migrate_uses_one_off_container_not_exec() -> None:
    output = _dry_run("migrate")
    assert "docker compose run --rm rust /app/pulsegrid-rust migrate" in output
    assert "exec" not in output, (
        "`make migrate` must run in a one-off container; exec-ing into the "
        "running rust service is only possible after `up`, i.e. in the "
        f"colliding order:\n{output}"
    )
