"""Regression tests for #95: the backend image build must not bake local
secrets or local-only artifacts into an image layer.

Issue text: ``backend/Dockerfile`` copies the whole build context with
``COPY . .`` (context ``./backend``, docker-compose.yml ``x-backend-common``)
and the repository had no ``backend/.dockerignore``. ``backend/app/core/config.py``
loads settings with ``env_file=".env"`` — the file a developer has after
running the backend locally without Docker — so a local ``backend/.env`` was
baked into ``/app/.env`` in the built image and survived there (and in any
registry the image was pushed to) even after it was deleted from the working
tree. ``frontend/.dockerignore`` already excluded ``.env*``; the backend
context had no equivalent control.

The fix adds ``backend/.dockerignore``. Both failure directions matter, so
both are asserted here:

* under-exclusion — a secret or local artifact still reaching the context
  (``.env`` at any depth, ``__pycache__``, ``.venv``, caches, logs, keys);
* over-exclusion — a pattern swallowing something the image needs to work:
  ``app/`` (uvicorn + ``python -m app.worker``), ``alembic/`` + ``alembic.ini``
  (``alembic upgrade head`` runs inside this image, CLAUDE.md deploy order)
  and ``tests/`` + ``pytest.ini`` (``make test`` and ``scripts/e2e-smoke.sh``
  run pytest in the backend container).

The tests are hermetic — no Docker, no network. They evaluate the ignore
patterns against backend-relative paths with a small matcher implementing the
Docker pattern rules this file relies on (``*`` and ``?`` do not cross path
separators, ``**`` does, ``[abc]`` is a character class, ``!`` re-includes,
and a directory pattern covers its contents). The image-layer proof — a planted canary
``backend/.env`` present in the image before the fix and absent after — is
recorded on the PR and in the E2E evidence comment.
"""

import re
import subprocess
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
DOCKERIGNORE = BACKEND_DIR / ".dockerignore"

# Tracked backend files that are build inputs rather than runtime content and
# are therefore expected to be absent from the image. `.dockerignore` is
# deliberately not listed: it is kept in the image so the in-container pytest
# (`make test`, scripts/e2e-smoke.sh) can verify this control.
BUILD_INPUTS = {"Dockerfile"}

# Paths the built image must keep working with (see the module docstring for
# which workflow each one serves).
RUNTIME_PATHS = [
    "app/main.py",
    "app/worker.py",
    "app/core/config.py",
    "app/models/__init__.py",
    "alembic/env.py",
    "alembic/script.py.mako",
    "alembic/versions/0001_initial.py",
    "alembic.ini",
    "requirements.txt",
    "pytest.ini",
    "ruff.toml",
    "tests/conftest.py",
    "tests/test_api.py",
]

# Secret-bearing and local-only paths that must never reach the image. The
# nested variants matter: a pattern without a `**/` prefix only matches at the
# context root, which is exactly how the original leak could reappear.
EXCLUDED_PATHS = [
    # the #95 exposure itself, at the context root and at every depth
    ".env",
    ".env.local",
    ".env.production",
    "app/.env",
    "app/core/.env",
    "alembic/.env.local",
    "tests/.env",
    # private keys / certs that .gitignore also treats as secret-bearing
    "tls.pem",
    "app/tls.key",
    "app/core/service-account.pem",
    # Python caches, local virtualenvs and build artifacts
    "__pycache__/x.pyc",
    "app/__pycache__/main.cpython-312.pyc",
    "app/core/__pycache__/config.cpython-312.pyc",
    "alembic/__pycache__/env.cpython-312.pyc",
    "top.pyc",
    "app/top.pyo",
    ".venv/bin/python",
    "app/.venv/bin/python",
    "venv/bin/python",
    ".python-version",
    ".pytest_cache/v/cache/lastfailed",
    ".ruff_cache/x",
    ".mypy_cache/x",
    ".coverage",
    "coverage.xml",
    "htmlcov/index.html",
    "app.egg-info/PKG-INFO",
    "build/lib/x.py",
    "dist/x.whl",
    # logs, editors, OS droppings
    "logs/app.log",
    "app/logs/worker.log",
    ".DS_Store",
    "app/.DS_Store",
    ".idea/workspace.xml",
    ".vscode/settings.json",
    "app/core/main.py.swp",
    # local compose override (inert in a ./backend context; defensive)
    "docker-compose.override.yml",
]


def _pattern_to_regex(pattern: str) -> re.Pattern[str]:
    """Compile one ``.dockerignore`` pattern into an anchored regex.

    Docker matches patterns with Go ``filepath.Match`` rules relative to the
    context root: ``*`` and ``?`` do not cross ``/``, ``**`` does, ``[abc]``
    / ``[a-z]`` / ``[^abc]`` are character classes, and a trailing ``/`` marks
    a directory. A pattern is matched against the whole context-relative path,
    which is why the ``**/`` prefixes are load-bearing.
    """
    if pattern.endswith("/"):
        pattern = pattern[:-1]
    out: list[str] = []
    i, n = 0, len(pattern)
    while i < n:
        char = pattern[i]
        if char == "[":
            # Character class, passed through to the regex unchanged (Go and
            # Python spell `[abc]` / `[a-z]` / `[^abc]` the same way). An
            # unterminated `[` is a literal bracket, as in Go.
            end = i + 1
            if end < n and pattern[end] == "^":
                end += 1
            closed = False
            while end < n:
                if pattern[end] == "\\":
                    end += 2
                    continue
                if pattern[end] == "]":
                    end += 1
                    closed = True
                    break
                end += 1
            if closed:
                out.append(pattern[i:end])
                i = end
            else:
                out.append(r"\[")
                i += 1
            continue
        if char == "*":
            end = i
            while end < n and pattern[end] == "*":
                end += 1
            if end - i >= 2:
                # `**/` matches zero or more leading path segments; a bare
                # `**` matches anything, separators included.
                if end < n and pattern[end] == "/":
                    out.append("(?:[^/]+/)*")
                    i = end + 1
                else:
                    out.append(".*")
                    i = end
            else:
                out.append("[^/]*")
                i = end
            continue
        if char == "?":
            out.append("[^/]")
            i += 1
            continue
        out.append(re.escape(char))
        i += 1
    return re.compile("^" + "".join(out) + "$")


def _compile_patterns(lines: list[str]) -> list[tuple[bool, re.Pattern[str]]]:
    """Parse ``.dockerignore`` lines into ``(negated, regex)`` pairs."""
    patterns = []
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        negated = line.startswith("!")
        if negated:
            line = line[1:]
        patterns.append((negated, _pattern_to_regex(line)))
    return patterns


def _read_patterns() -> list[tuple[bool, re.Pattern[str]]]:
    assert DOCKERIGNORE.is_file(), (
        f"{DOCKERIGNORE} is missing: without a build-context ignore file the "
        f"`COPY . .` in backend/Dockerfile bakes a local backend/.env into "
        f"the image (issue #95)"
    )
    return _compile_patterns(DOCKERIGNORE.read_text(encoding="utf-8").splitlines())


def _is_excluded(relpath: str, patterns: list[tuple[bool, re.Pattern[str]]]) -> bool:
    """Whether Docker would keep ``relpath`` out of the build context.

    A pattern matching a directory excludes everything under it, so every
    ancestor path is tested too. The last matching pattern wins, which is how
    a ``!`` negation re-includes a file an earlier pattern excluded.
    """
    parts = relpath.split("/")
    candidates = ["/".join(parts[:k]) for k in range(1, len(parts) + 1)]
    excluded = False
    for negated, regex in patterns:
        if any(regex.match(candidate) for candidate in candidates):
            excluded = not negated
    return excluded


def _find_compose_file() -> Path | None:
    """Locate ``docker-compose.yml``, if this environment has the repo root.

    Inside the backend container (where the e2e smoke runs pytest) only the
    backend tree is baked in, so the compose assertion skips itself there
    instead of failing on a path that cannot exist.
    """
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "docker-compose.yml"
        if candidate.is_file():
            return candidate
    return None


def test_matcher_implements_docker_pattern_semantics():
    """Guard the matcher itself, so a broken one cannot pass the tests below.

    Encodes the rules the fix depends on, verified empirically against the
    local BuildKit: a bare pattern matches only at the context root, ``**/``
    matches at every depth including the root, ``*`` does not cross ``, and a
    later ``!`` pattern re-includes.
    """
    bare = _compile_patterns([".env", "*.py[cod]", "__pycache__/"])
    assert _is_excluded(".env", bare)
    assert not _is_excluded("app/.env", bare)
    assert _is_excluded("top.pyc", bare)
    assert not _is_excluded("app/top.pyc", bare)
    assert not _is_excluded("app/main.py", bare)
    assert _is_excluded("__pycache__/x.pyc", bare)

    starred = _compile_patterns(["**/.env", "**/*.py[cod]", "**/__pycache__"])
    assert _is_excluded(".env", starred)
    assert _is_excluded("app/.env", starred)
    assert _is_excluded("a/b/c/.env", starred)
    assert _is_excluded("app/__pycache__/main.cpython-312.pyc", starred)
    assert not _is_excluded("app/main.py", starred)
    # `*.py[cod]` must not swallow ordinary sources.
    assert not _is_excluded("app/core/config.py", starred)
    # A directory pattern must not swallow a same-prefixed sibling.
    assert not _is_excluded("app/build_tools.py", _compile_patterns(["**/build"]))

    negated = _compile_patterns(["**/.env*", "!**/.env.example"])
    assert _is_excluded(".env", negated)
    assert _is_excluded("app/.env.local", negated)
    assert not _is_excluded(".env.example", negated)

    classes = _compile_patterns(["**/*.py[cod]", "**/tmp[0-9]"])
    assert _is_excluded("a.pyc", classes)
    assert _is_excluded("deep/a.pyo", classes)
    assert not _is_excluded("deep/a.py", classes)
    assert _is_excluded("tmp7", classes)
    assert not _is_excluded("tmpx", classes)


def test_dockerignore_exists_at_the_build_context_root():
    """The ignore file must live at the context root, next to the Dockerfile.

    ``backend/Dockerfile`` itself is excluded from the image by design (it is
    build input, not runtime content), so this asserts only on the ignore
    file: inside the built container ``BACKEND_DIR`` is ``/app``, the context
    root, and the file must be there for the in-container pytest to verify it.
    """
    assert DOCKERIGNORE.is_file(), (
        "backend/.dockerignore is missing — `COPY . .` in backend/Dockerfile "
        "would bake a local backend/.env into the image (issue #95)"
    )


def test_dockerignores_sit_at_the_compose_build_contexts():
    """Each active Compose build context needs its own ``.dockerignore``.

    Phase 9a retired the ``./backend`` image (the frozen backend tree is no
    longer built by Compose) and introduced the ``./rust`` and
    ``./browser-service`` contexts. A context without an ignore file at its
    root silently drops the #95 exclusion — most dangerously
    ``browser-service``, whose Dockerfile runs ``COPY . .`` and whose copied
    ``app/core/config.py`` loads settings from a ``.env`` file.
    """
    compose = _find_compose_file()
    if compose is None:
        pytest.skip("docker-compose.yml not present (e.g. service container)")
    repo_root = compose.parent
    text = compose.read_text(encoding="utf-8")
    assert "context: ./backend" not in text, (
        "the Python backend image was retired in Phase 9a; a `context: "
        "./backend` build would resurrect the retired image"
    )
    for context in ("rust", "browser-service"):
        assert f"context: ./{context}" in text, (
            f"expected compose build context ./{context} (Phase 9a)"
        )
        ignore = repo_root / context / ".dockerignore"
        assert ignore.is_file(), (
            f"{ignore} is missing — `COPY . .`-style builds from "
            f"./{context} would bake a local .env into an image (issue #95)"
        )
        patterns = _compile_patterns(ignore.read_text(encoding="utf-8").splitlines())
        for secret in (".env", "app/.env"):
            assert _is_excluded(secret, patterns), (
                f"{ignore} does not exclude {secret!r} at the context root "
                "or nested — the #95 exposure reappears in this image"
            )


def test_secret_and_local_only_paths_are_excluded():
    """Under-exclusion guard: nothing secret-bearing or local may be copied."""
    patterns = _read_patterns()
    leaked = [path for path in EXCLUDED_PATHS if not _is_excluded(path, patterns)]
    assert not leaked, (
        f"backend/.dockerignore does not exclude {leaked}; these files would be "
        f"baked into an image layer by `COPY . .` (issue #95)"
    )


def test_runtime_paths_are_not_excluded():
    """Over-exclusion guard: the image must keep the paths it runs with."""
    patterns = _read_patterns()
    dropped = [path for path in RUNTIME_PATHS if _is_excluded(path, patterns)]
    assert not dropped, (
        f"backend/.dockerignore excludes {dropped}, which the backend image "
        f"needs: app/ (uvicorn + `python -m app.worker`), alembic/ + "
        f"alembic.ini (`alembic upgrade head` in this image) and tests/ + "
        f"pytest.ini (`make test`, scripts/e2e-smoke.sh run pytest in-container)"
    )


def test_no_tracked_backend_file_is_excluded():
    """Over-exclusion guard over the real tree, not just a fixed list.

    Every file the repository ships under ``backend/`` must still reach the
    image except the declared build inputs, so a pattern added later cannot
    silently drop a source file.
    """
    try:
        proc = subprocess.run(
            ["git", "ls-files", "--", "."],
            cwd=BACKEND_DIR,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:  # pragma: no cover
        pytest.skip(f"git unavailable to list tracked backend files: {exc}")
    if proc.returncode != 0:
        pytest.skip(f"git ls-files failed ({proc.returncode}); not a git checkout")
    tracked = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    if not tracked:
        pytest.skip("git reported no tracked backend files")

    patterns = _read_patterns()
    dropped = sorted(
        path
        for path in tracked
        if path not in BUILD_INPUTS and _is_excluded(path, patterns)
    )
    assert not dropped, (
        f"backend/.dockerignore excludes tracked backend files {dropped}; the "
        f"built image would ship an incomplete app tree"
    )


def test_image_runtime_surface_is_present():
    """The same over-exclusion guard, asserted against the real tree.

    Runs from a repo checkout and from inside the built backend container
    (where the e2e smoke executes pytest), so an over-broad pattern fails on
    the artifact rather than only on the pattern list.
    """
    missing_dirs = [
        str(BACKEND_DIR / name)
        for name in ("app", "app/core", "app/api", "alembic", "alembic/versions", "tests")
        if not (BACKEND_DIR / name).is_dir()
    ]
    missing_files = [
        str(BACKEND_DIR / name)
        for name in ("alembic.ini", "requirements.txt", "pytest.ini")
        if not (BACKEND_DIR / name).is_file()
    ]
    assert not missing_dirs + missing_files, (
        f"backend image/checkout is missing required paths "
        f"{missing_dirs + missing_files}"
    )
