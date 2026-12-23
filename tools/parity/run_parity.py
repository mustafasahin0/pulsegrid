#!/usr/bin/env python3
"""Parity harness for the Rust backend migration (Phase 0).

Compares the Python FastAPI app (in-process, via httpx ASGITransport)
against the Rust binary (subprocess) over a small scenario set, and
fails only on *unexpected* differences. Routes that have not migrated
yet are declared ``expected_diff`` so the harness goes green at Phase 0
and tightens as routes land; every scenario not marked expected-diff
must match after volatile-field normalisation.

Run from the repository root:

    python3 tools/parity/run_parity.py [--rust-binary PATH] [--json]

The Python side mirrors ``backend/tests/conftest.py``: environment is
set before importing the app so the engine is built for in-memory
SQLite. The Rust side is built with ``cargo build --locked`` if no
binary is supplied and none exists at ``rust/target/debug``.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]

# Environment must be set BEFORE importing the app (see conftest.py).
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "parity-secret-key-0123456789abcdef0123456789")
os.environ.setdefault("SEED_DEMO_DATA", "false")
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:1/0")
os.environ.setdefault("SSRF_ALLOW_PRIVATE_TARGETS", "true")

sys.path.insert(0, str(REPO_ROOT / "backend"))

# Fields whose values legitimately differ between implementations or
# runs (ids, timestamps, secrets). Normalised to a placeholder before
# comparison. ``service``/``version`` on /api/health are masked because
# the Phase 0 Rust stub reports its own identity; the shape and
# ``status`` value are what must match.
VOLATILE_KEYS = {
    "id",
    "user_id",
    "org_id",
    "monitor_id",
    "incident_id",
    "created_at",
    "updated_at",
    "last_checked_at",
    "access_token",
    "refresh_token",
    "token",
    "service",
    "version",
    "components",
}


def normalize(value: Any) -> Any:
    """Recursively mask volatile fields and sort mapping keys."""
    if isinstance(value, dict):
        return {
            key: ("<volatile>" if key in VOLATILE_KEYS else normalize(val))
            for key, val in sorted(value.items())
        }
    if isinstance(value, list):
        return [normalize(item) for item in value]
    return value


def canonical(value: Any) -> str:
    return json.dumps(normalize(value), sort_keys=True)


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def ensure_rust_binary(requested: str | None) -> Path:
    """Return a Rust binary path, building the debug binary if needed."""
    if requested:
        path = Path(requested)
        if not path.is_file():
            raise SystemExit(f"rust binary not found: {path}")
        return path
    default = REPO_ROOT / "rust" / "target" / "debug" / "pulsegrid-rust"
    if default.is_file():
        return default
    print(f"building rust binary: {default}", file=sys.stderr)
    subprocess.run(
        ["cargo", "build", "--locked", "--bin", "pulsegrid-rust"],
        cwd=REPO_ROOT / "rust",
        check=True,
    )
    return default


class RustServer:
    """Subprocess wrapper for the Rust binary on a free loopback port."""

    def __init__(self, binary: Path, extra_env: dict[str, str] | None = None) -> None:
        self.port = free_port()
        self.base_url = f"http://127.0.0.1:{self.port}"
        # Never inherit an ambient METRICS_TOKEN: each pass controls it
        # explicitly (unconfigured vs configured) for both stacks.
        env = {**os.environ, "RUST_BIND": f"127.0.0.1:{self.port}", "RUST_API_PREFIXES": ""}
        env.pop("METRICS_TOKEN", None)
        if extra_env:
            env.update(extra_env)
        self.process = subprocess.Popen(
            [str(binary)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )

    def wait_ready(self, timeout: float = 30.0) -> None:
        import urllib.request

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise RuntimeError(f"rust binary exited early (rc={self.process.returncode})")
            try:
                with urllib.request.urlopen(self.base_url + "/api/health", timeout=2) as resp:
                    if resp.status == 200:
                        return
            except Exception:
                pass
            time.sleep(0.2)
        raise RuntimeError("rust binary did not become ready in time")

    def stop(self) -> None:
        self.process.terminate()
        try:
            self.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=10)


class Scenario:
    def __init__(
        self,
        name: str,
        method: str,
        path: str,
        expected_diff: bool = False,
        status_only: bool = False,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.name = name
        self.method = method
        self.path = path
        self.expected_diff = expected_diff
        self.status_only = status_only
        self.headers = headers or {}


# Pass A: no METRICS_TOKEN anywhere, so both stacks take the
# unconfigured / unauthenticated paths. The Python side runs
# in-process (imported here, env already set above).
PASS_A_SCENARIOS: list[Scenario] = [
    # Migrated-shape canary: same status and body shape; identity
    # fields (service/version) are volatile-normalised.
    Scenario("health", "GET", "/api/health"),
    # Python's in-memory SQLite reports the database up; the Rust
    # harness env has no Postgres URL (connect_pool returns None for
    # the SQLite URL), so Rust reports not-ready. Shape matches,
    # values differ until the harness is given a real Postgres.
    Scenario("ready", "GET", "/api/ready", expected_diff=True),
    # No METRICS_TOKEN: both fail closed with 403.
    Scenario("metrics-unconfigured", "GET", "/api/metrics"),
    # First migrated read slice: unauthenticated requests must 401
    # with the same detail body on both stacks.
    Scenario("me-unauthenticated", "GET", "/api/v1/auth/me"),
    Scenario("orgs-unauthenticated", "GET", "/api/v1/auth/orgs"),
    # An unknown X-API-Key is an unauthenticated principal on both
    # stacks — but only when a database is reachable. The harness
    # env gives Python in-memory SQLite (tables created above) while
    # Rust sees the SQLite URL and degrades with no pool, answering
    # 500 exactly as Python would on a DB failure. The 401-for-unknown
    # -key behaviour itself is covered by the Rust integration tests
    # against a real Postgres (rust/tests/auth_me.rs).
    Scenario(
        "me-unknown-api-key",
        "GET",
        "/api/v1/auth/me",
        expected_diff=True,
        headers={"X-API-Key": "pg_live_unknown_key"},
    ),
    Scenario(
        "orgs-unknown-api-key",
        "GET",
        "/api/v1/auth/orgs",
        expected_diff=True,
        headers={"X-API-Key": "pg_live_unknown_key"},
    ),
    # Unmigrated route: Python requires auth (401); Rust has no route.
    Scenario("monitors-unauthenticated", "GET", "/api/v1/monitors", expected_diff=True),
]

PARITY_METRICS_TOKEN = "parity-metrics-token-0123456789"

# Pass B: METRICS_TOKEN configured on both stacks (fresh Python
# subprocess — `settings` is an import-time singleton). The 200
# bodies differ by design (Python scrapes generate_latest(); Rust
# emits its minimal exposition), so the valid-token case compares
# status only.
PASS_B_SCENARIOS: list[Scenario] = [
    Scenario("metrics-unauthenticated", "GET", "/api/metrics"),
    Scenario(
        "metrics-wrong-token",
        "GET",
        "/api/metrics",
        headers={"Authorization": "Bearer not-the-token"},
    ),
    Scenario(
        "metrics-valid-token",
        "GET",
        "/api/metrics",
        status_only=True,
        headers={"Authorization": f"Bearer {PARITY_METRICS_TOKEN}"},
    ),
]


async def run_python_scenarios(scenarios: list[Scenario]) -> dict[str, tuple[int, Any]]:
    from httpx import ASGITransport, AsyncClient

    from app.core.database import init_db
    from app.main import app

    # ASGITransport does not run the lifespan, so create the schema
    # explicitly (idempotent `create_all`, as in conftest.py).
    await init_db()
    results: dict[str, tuple[int, Any]] = {}
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        for scenario in scenarios:
            resp = await client.request(
                scenario.method, scenario.path, headers=scenario.headers
            )
            try:
                body: Any = resp.json()
            except ValueError:
                body = resp.text
            results[scenario.name] = (resp.status_code, body)
    return results


# Child script for the token-configured pass: `settings` is read at
# import time, so the Python side must be a fresh process with
# METRICS_TOKEN set before `app.main` is imported. Scenarios arrive
# via PARITY_SCENARIOS_JSON; results are printed as one JSON object.
_PYTHON_CHILD = """
import asyncio, json, os, sys
sys.path.insert(0, os.environ["PARITY_BACKEND_DIR"])
from httpx import ASGITransport, AsyncClient
from app.core.database import init_db
from app.main import app

async def main():
    await init_db()
    out = {}
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        for sc in json.loads(os.environ["PARITY_SCENARIOS_JSON"]):
            resp = await client.request(sc["method"], sc["path"], headers=sc.get("headers") or {})
            try:
                body = resp.json()
            except ValueError:
                body = resp.text
            out[sc["name"]] = [resp.status_code, body]
    print(json.dumps(out))

asyncio.run(main())
"""


def run_python_scenarios_subprocess(
    scenarios: list[Scenario], extra_env: dict[str, str]
) -> dict[str, tuple[int, Any]]:
    env = {**os.environ}
    env.pop("METRICS_TOKEN", None)
    env.update(extra_env)
    env["PARITY_BACKEND_DIR"] = str(REPO_ROOT / "backend")
    env["PARITY_SCENARIOS_JSON"] = json.dumps(
        [
            {
                "name": sc.name,
                "method": sc.method,
                "path": sc.path,
                "headers": sc.headers,
            }
            for sc in scenarios
        ]
    )
    proc = subprocess.run(
        [sys.executable, "-I", "-c", _PYTHON_CHILD],
        env=env,
        capture_output=True,
        text=True,
        check=True,
        cwd=REPO_ROOT,
    )
    raw = json.loads(proc.stdout.strip().splitlines()[-1])
    return {name: (status, body) for name, (status, body) in raw.items()}


async def run_rust_scenarios(
    server: RustServer, scenarios: list[Scenario]
) -> dict[str, tuple[int, Any]]:
    import httpx

    results: dict[str, tuple[int, Any]] = {}
    async with httpx.AsyncClient(base_url=server.base_url, timeout=10) as client:
        for scenario in scenarios:
            resp = await client.request(
                scenario.method, scenario.path, headers=scenario.headers
            )
            try:
                body: Any = resp.json()
            except ValueError:
                body = resp.text
            results[scenario.name] = (resp.status_code, body)
    return results


def compare(
    scenario: Scenario,
    py_result: tuple[int, Any],
    rs_result: tuple[int, Any],
) -> tuple[str, str]:
    """Return (outcome, detail); outcome is match | expected-diff | mismatch."""
    py_status, py_body = py_result
    rs_status, rs_body = rs_result
    if scenario.status_only:
        same = py_status == rs_status
    else:
        same = py_status == rs_status and canonical(py_body) == canonical(rs_body)
    if same:
        return "match", ""
    if scenario.expected_diff:
        return (
            "expected-diff",
            f"python={py_status} rust={rs_status} "
            f"(python body: {canonical(py_body)}; rust body: {canonical(rs_body)})",
        )
    return (
        "mismatch",
        f"python={py_status} rust={rs_status}\n"
        f"  python body: {canonical(py_body)}\n"
        f"  rust body:   {canonical(rs_body)}",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rust-binary", default=None, help="path to pulsegrid-rust binary")
    parser.add_argument("--json", action="store_true", help="emit results as JSON")
    args = parser.parse_args(argv)

    binary = ensure_rust_binary(args.rust_binary)

    # Pass A (no METRICS_TOKEN): in-process Python, fresh Rust server.
    os.environ.pop("METRICS_TOKEN", None)
    server = RustServer(binary)
    try:
        server.wait_ready()
        python_results = asyncio.run(run_python_scenarios(PASS_A_SCENARIOS))
        rust_results = asyncio.run(run_rust_scenarios(server, PASS_A_SCENARIOS))
    finally:
        server.stop()

    # Pass B (METRICS_TOKEN configured): fresh Python subprocess
    # (settings is import-time) and a fresh Rust server with the
    # token in its environment.
    server = RustServer(binary, extra_env={"METRICS_TOKEN": PARITY_METRICS_TOKEN})
    try:
        server.wait_ready()
        python_results.update(
            run_python_scenarios_subprocess(
                PASS_B_SCENARIOS, {"METRICS_TOKEN": PARITY_METRICS_TOKEN}
            )
        )
        rust_results.update(asyncio.run(run_rust_scenarios(server, PASS_B_SCENARIOS)))
    finally:
        server.stop()

    failures = 0
    report: list[dict[str, Any]] = []
    for scenario in PASS_A_SCENARIOS + PASS_B_SCENARIOS:
        outcome, detail = compare(
            scenario, python_results[scenario.name], rust_results[scenario.name]
        )
        if outcome == "mismatch":
            failures += 1
        report.append(
            {"scenario": scenario.name, "outcome": outcome, "detail": detail}
        )

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for entry in report:
            print(f"[{entry['outcome']}] {entry['scenario']}")
            if entry["detail"]:
                print(f"    {entry['detail']}")
    print(f"PARITY_RESULT={'PASS' if failures == 0 else 'FAIL'}")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
