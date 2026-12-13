"""Regression tests for #204: the frontend image must install dependencies
with the lockfile-faithful ``npm ci`` against the committed lockfile, the
same way CI does.

Issue text: ``frontend/Dockerfile``'s deps stage ran ``npm install`` and
copied the lockfile through an optional glob
(``COPY package.json package-lock.json* ./``). ``npm install`` resolves the
dependency tree from ``package.json`` semver ranges and may ignore or rewrite
the lockfile, so the shipped image's dependency tree could diverge from the
tree CI tests (CI runs ``npm ci``, which fails when the lockfile is missing
or out of sync with ``package.json``), and image rebuilds were not
reproducible against the committed lockfile. The builder stage then consumed
that deps-stage ``node_modules`` for ``npm run build``, so the divergence
reached the production artifact.

The fix copies ``package-lock.json`` unconditionally and runs ``npm ci``.
Both halves matter, and both directions are asserted here:

* ``npm install`` must not come back in any stage (under-constraint: the
  original defect, free to drift from the lockfile);
* the deps-stage COPY must name ``package-lock.json`` as an exact token —
  ``npm ci`` hard-requires it, so a globbed source (``package-lock.json*``)
  would silently permit the lockfile-less state that turns a loud,
  CI-parity build failure into an opaque ``npm ci`` error, and any globbed
  source can match an unintended or missing file.

The tests are hermetic — no Docker, no network; they parse the Dockerfile
text only. ``frontend/`` is not part of the backend image build context, so
when ``scripts/e2e-smoke.sh`` runs pytest inside the backend container these
tests skip; CI's backend job runs them on a full checkout, where they gate
regressions.
"""

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_DIR = REPO_ROOT / "frontend"
DOCKERFILE = FRONTEND_DIR / "Dockerfile"
LOCKFILE = FRONTEND_DIR / "package-lock.json"

pytestmark = pytest.mark.skipif(
    not DOCKERFILE.exists(),
    reason="frontend/ is outside the backend image context (in-container pytest skips)",
)

# Dockerfile glob metacharacters a COPY source could use to make the lockfile
# optional (or to match an unintended file).
GLOB_CHARS = "*?["


@pytest.fixture(scope="module")
def dockerfile_text() -> str:
    # Read inside a fixture: module-level code would run at collection time
    # even when the skipif above skips these tests (backend image has no
    # frontend/ directory).
    return DOCKERFILE.read_text(encoding="utf-8")


def _stages(text: str) -> dict[str, list[str]]:
    """Split a Dockerfile into ``{stage name: lines}`` (FROM .. AS <name>)."""
    stages: dict[str, list[str]] = {"__prelude__": []}
    current = "__prelude__"
    unnamed = 0
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.upper().startswith("FROM"):
            parts = stripped.split()
            upper = [p.upper() for p in parts]
            if "AS" in upper and len(upper) > upper.index("AS") + 1:
                current = parts[upper.index("AS") + 1]
            else:
                unnamed += 1
                current = f"__unnamed{unnamed}__"
            stages[current] = []
            continue
        stages[current].append(line)
    return stages


def _instruction_lines(stage_lines: list[str], keyword: str) -> list[str]:
    return [ln.strip() for ln in stage_lines if ln.strip().upper().startswith(keyword)]


def test_deps_stage_installs_with_npm_ci(dockerfile_text: str) -> None:
    stages = _stages(dockerfile_text)
    assert "deps" in stages, "frontend/Dockerfile lost its named `deps` stage"
    runs = _instruction_lines(stages["deps"], "RUN")
    assert any(
        re.match(r"RUN\s+npm\s+ci(\s|$)", r) for r in runs
    ), (
        "the deps stage must install with `npm ci` — the lockfile-faithful "
        f"command CI runs (#204). Found RUN lines: {runs}"
    )


def test_no_npm_install_in_any_stage(dockerfile_text: str) -> None:
    offenders = [
        f"stage {name!r}: {ln}"
        for name, lines in _stages(dockerfile_text).items()
        for ln in _instruction_lines(lines, "RUN")
        if re.match(r"RUN\s+npm\s+install(\s|$)", ln)
    ]
    assert not offenders, (
        "`npm install` resolves semver ranges and may rewrite the lockfile, so "
        "the image tree can diverge from the CI-tested tree (#204). Offending "
        "lines: " + "; ".join(offenders)
    )


def test_lockfile_copied_unconditionally_in_deps_stage(dockerfile_text: str) -> None:
    stages = _stages(dockerfile_text)
    assert "deps" in stages, "frontend/Dockerfile lost its named `deps` stage"
    copies = _instruction_lines(stages["deps"], "COPY")
    pkg_copies = [ln for ln in copies if "package.json" in ln]
    assert pkg_copies, f"deps stage no longer COPYs package.json: {copies}"
    for ln in pkg_copies:
        tokens = [t for t in ln.split()[1:] if not t.startswith("--")]
        assert len(tokens) >= 2, f"malformed COPY line: {ln}"
        sources = tokens[:-1]
        assert "package-lock.json" in sources, (
            "`npm ci` hard-requires package-lock.json, but the deps-stage COPY "
            f"makes it optional — the #204 `package-lock.json*` glob trap: {ln}"
        )
        globbed = [s for s in sources if any(ch in s for ch in GLOB_CHARS)]
        assert not globbed, (
            "deps-stage COPY sources must be exact filenames, not globs — a "
            f"globbed source can match a missing or unintended file: {ln}"
        )


def test_lockfile_is_committed() -> None:
    assert LOCKFILE.exists(), (
        "frontend/package-lock.json must be committed: `npm ci` fails without "
        "it (CI installs and caches from it, and the image must install the "
        "same tree)"
    )
