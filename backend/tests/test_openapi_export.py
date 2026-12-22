"""OpenAPI export surface: the checked-in ``docs/openapi.json`` and the
generated SDKs are built from ``app.openapi()``, so the phase-1
Terraform/SDK path families must be present in the generated schema,
and generation must survive the production docs-disabled configuration
(``docs_url``/``redoc_url``/``openapi_url`` all ``None``).
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.main import _docs_config, app

REPO_ROOT = Path(__file__).resolve().parents[2]

# The six phase-1 resource families plus the org/config surfaces the
# provider data sources and SDK consumers rely on.
EXPECTED_PATH_PREFIXES = (
    "/api/v1/monitors",
    "/api/v1/alert-channels",
    "/api/v1/maintenance-windows",
    "/api/v1/oncall-schedules",
    "/api/v1/webhooks",
    "/api/v1/heartbeats",
    "/api/v1/orgs/current",
    "/api/v1/config",
)


def test_openapi_contains_phase1_path_families():
    schema = app.openapi()
    paths = schema.get("paths", {})
    assert paths, "app.openapi() returned no paths"
    for prefix in EXPECTED_PATH_PREFIXES:
        assert any(p == prefix or p.startswith(prefix + "/") for p in paths), (
            f"OpenAPI schema is missing path family {prefix!r}"
        )


def test_openapi_contains_crud_verbs_for_phase1_resources():
    paths = app.openapi()["paths"]
    expectations = {
        "/api/v1/monitors": {"get", "post"},
        "/api/v1/alert-channels": {"get", "post"},
        "/api/v1/maintenance-windows": {"get", "post"},
        "/api/v1/oncall-schedules": {"get", "post"},
        "/api/v1/webhooks": {"get", "post"},
        "/api/v1/heartbeats": {"get", "post"},
    }
    for path, verbs in expectations.items():
        assert set(paths[path]) >= verbs, f"{path} missing verbs {verbs - set(paths[path])}"
    # Only monitors expose a GET-by-id; the other five resources read
    # back via their collection GET (list-and-filter client-side).
    assert {"get", "patch", "delete"} <= set(paths["/api/v1/monitors/{monitor_id}"])
    for item_path in (
        "/api/v1/alert-channels/{channel_id}",
        "/api/v1/maintenance-windows/{window_id}",
        "/api/v1/oncall-schedules/{schedule_id}",
        "/api/v1/webhooks/{webhook_id}",
        "/api/v1/heartbeats/{heartbeat_id}",
    ):
        assert {"patch", "delete"} <= set(paths[item_path]), (
            f"{item_path} missing patch/delete"
        )


def test_docs_config_disables_routes_in_production_but_not_generation():
    # The production docs configuration removes the HTTP routes; the
    # programmatic generation path (tools/export_openapi.py) must be
    # unaffected. _docs_config is the single source of that behavior.
    assert _docs_config("production") == {
        "docs_url": None,
        "redoc_url": None,
        "openapi_url": None,
    }
    assert _docs_config("prod") == _docs_config("production")
    assert _docs_config("development") == {}
    # The app object still generates a schema regardless.
    assert app.openapi()["openapi"].startswith("3.")


def test_export_openapi_script_writes_deterministic_schema(tmp_path):
    """Run the export tool in a subprocess and diff two runs."""
    script = REPO_ROOT / "tools" / "export_openapi.py"
    env = {**os.environ, "ENVIRONMENT": "development"}
    first = tmp_path / "first.json"
    second = tmp_path / "second.json"
    for dest in (first, second):
        # Point the tool at a scratch copy by running it and then
        # snapshotting the repo output — the tool writes to the repo's
        # docs/ by design; determinism is what matters here.
        result = subprocess.run(
            [sys.executable, str(script)],
            cwd=REPO_ROOT / "backend",
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
        assert result.returncode == 0, result.stderr[-2000:]
        dest.write_bytes((REPO_ROOT / "docs" / "openapi.json").read_bytes())
    assert first.read_bytes() == second.read_bytes()
    schema = json.loads(first.read_text())
    assert schema["info"]["title"] == "PulseGrid API"
    assert any(p.startswith("/api/v1/monitors") for p in schema["paths"])


@pytest.mark.parametrize("env_value", ["production", "prod"])
def test_export_openapi_script_survives_production_environment(env_value):
    """The tool forces a non-production environment before importing
    the app, so a production ENVIRONMENT in the caller cannot break
    generation (the docs-disabled config only removes HTTP routes)."""
    script = REPO_ROOT / "tools" / "export_openapi.py"
    result = subprocess.run(
        [sys.executable, str(script)],
        cwd=REPO_ROOT / "backend",
        env={**os.environ, "ENVIRONMENT": env_value},
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr[-2000:]
    assert "wrote" in result.stdout
