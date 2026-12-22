#!/usr/bin/env python3.15
"""Export the FastAPI OpenAPI schema to ``docs/openapi.json``.

Generates the schema programmatically from the application object
(``app.openapi()``) — never by scraping a running server or the
interactive docs — so the checked-in artifact always matches the code.

Usage::

    cd backend && python3.15 ../tools/export_openapi.py

The script must be run with ``ENVIRONMENT`` unset or set to a
non-production value (the default, ``development``): production docs
configuration removes the HTTP routes but does not affect the
programmatic ``app.openapi()`` call, and the export deliberately
avoids tripping production guards. It never starts a server.

Output is written deterministically (sorted keys, stable indentation)
so ``scripts/generate-sdks.sh --check`` can detect drift with a plain
diff.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

# ``app.openapi()`` derives some operationIds from set iteration, which
# flips with Python's hash randomization (PYTHONHASHSEED). Re-exec
# once with a fixed seed so the checked-in artifact is deterministic
# and ``scripts/generate-sdks.sh --check`` diffs are meaningful.
if os.environ.get("PYTHONHASHSEED") != "0":
    os.environ["PYTHONHASHSEED"] = "0"
    os.execvpe(sys.executable, [sys.executable, *sys.argv], os.environ)

# Run as a module-style script from the repo root or from backend/:
# resolve the backend package from the script's own location so the
# import works regardless of the caller's working directory.
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "backend"))

# Force a non-production environment before importing the app so the
# docs-disabled production configuration cannot interfere. Respect an
# explicit non-production value; never export production.
if os.environ.get("ENVIRONMENT", "").strip().lower() in {"production", "prod"}:
    os.environ["ENVIRONMENT"] = "development"


def _dedupe_operation_ids(schema: dict) -> None:
    """Make operationIds unique, deterministically.

    The app registers ``heartbeat_ping`` for both GET and POST
    ``/ping/{token}``; OpenAPI Generators reject duplicate operationIds.
    Suffix repeats (``-2``, ``-3``, ...) in sorted path/method order so
    the exported artifact is stable across runs. No route or response
    changes — only the generated client method names differ.
    """
    seen: dict[str, int] = {}
    for path in sorted(schema.get("paths", {})):
        operations = schema["paths"][path]
        for method in sorted(m for m in operations if m in _HTTP_METHODS):
            operation = operations[method]
            operation_id = operation.get("operationId")
            if not operation_id:
                continue
            count = seen.get(operation_id, 0) + 1
            seen[operation_id] = count
            if count > 1:
                operation["operationId"] = f"{operation_id}-{count}"


_HTTP_METHODS = frozenset({"get", "put", "post", "delete", "options", "head", "patch", "trace"})


def main() -> int:
    from app.main import app

    schema = app.openapi()
    _dedupe_operation_ids(schema)
    out_path = REPO_ROOT / "docs" / "openapi.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {out_path} ({len(schema.get('paths', {}))} paths)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
