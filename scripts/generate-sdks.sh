#!/usr/bin/env bash
# Regenerate docs/openapi.json and the checked-in SDKs from the Rust
# backend (utoipa; `pulsegrid-rust openapi` — Phase 9b retired the
# FastAPI backend and its Python export).
#
#   bash scripts/generate-sdks.sh            # regenerate in place
#   bash scripts/generate-sdks.sh --check    # drift check: fail if any
#                                            # checked-in artifact is stale
#
# The OpenAPI Generator jar (v7.28.0) is pinned by version and SHA-256
# and downloaded on first use into a cache directory outside the repo
# (OPENAPI_GENERATOR_CACHE overrides the location; OPENAPI_GENERATOR_JAR
# points at a pre-downloaded jar instead). The jar is never committed.
# Requires Java 17+ on PATH (or JAVA_HOME), a Rust toolchain for the
# export build, and python3 for the small package.json tweak below.
# The Rust export itself is deterministic (sorted keys, stable
# indentation, de-duplicated operationIds — see
# backend/src/openapi.rs), so two consecutive runs are byte-identical
# and --check diffs are meaningful.
set -euo pipefail

GENERATOR_VERSION="7.28.0"
GENERATOR_SHA256="f7c002c8f0c5a6d445e796bf483faf84db32520ab6bec48fac87b93f8e56b3ca"
JAR_NAME="openapi-generator-cli-${GENERATOR_VERSION}.jar"
JAR_URL="https://github.com/OpenAPITools/openapi-generator/releases/download/v${GENERATOR_VERSION}/${JAR_NAME}"

MODE="generate"
if [ "${1:-}" = "--check" ]; then
    MODE="check"
elif [ -n "${1:-}" ]; then
    echo "usage: bash scripts/generate-sdks.sh [--check]" >&2
    exit 2
fi

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

# --- Java -----------------------------------------------------------------
if ! command -v java >/dev/null 2>&1 && [ -z "${JAVA_HOME:-}" ]; then
    echo "generate-sdks: java not found (need Java 17+ on PATH or JAVA_HOME)" >&2
    exit 77
fi
JAVA_BIN="${JAVA_HOME:+$JAVA_HOME/bin/}java"

# --- Python 3 for the package.json tweak ----------------------------------
if command -v python3 >/dev/null 2>&1; then
    PY="python3"
else
    echo "generate-sdks: no python3 found" >&2
    exit 77
fi

# --- Generator jar ---------------------------------------------------------
if [ -n "${OPENAPI_GENERATOR_JAR:-}" ]; then
    JAR="$OPENAPI_GENERATOR_JAR"
else
    CACHE_DIR="${OPENAPI_GENERATOR_CACHE:-${XDG_CACHE_HOME:-$HOME/.cache}/pulsegrid/openapi-generator}"
    JAR="$CACHE_DIR/$JAR_NAME"
    if [ ! -f "$JAR" ]; then
        mkdir -p "$CACHE_DIR"
        echo "generate-sdks: downloading $JAR_NAME"
        curl -sSL -o "$JAR" "$JAR_URL"
    fi
fi
if command -v sha256sum >/dev/null 2>&1; then
    ACTUAL="$(sha256sum "$JAR" | awk '{print $1}')"
elif command -v shasum >/dev/null 2>&1; then
    ACTUAL="$(shasum -a 256 "$JAR" | awk '{print $1}')"
else
    echo "generate-sdks: no sha256sum/shasum available to verify the jar" >&2
    exit 77
fi
if [ "$ACTUAL" != "$GENERATOR_SHA256" ]; then
    echo "generate-sdks: SHA-256 mismatch for $JAR (expected $GENERATOR_SHA256, got $ACTUAL)" >&2
    exit 1
fi

WORK="$(mktemp -d "${TMPDIR:-/tmp}/pulsegrid-generate-sdks.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT

# --- Export the OpenAPI schema (Rust / utoipa) -----------------------------
# In --check mode the export overwrites docs/openapi.json, so snapshot
# the checked-in copy first and restore it if regeneration differs.
if [ "$MODE" = "check" ] && [ -f docs/openapi.json ]; then
    cp docs/openapi.json "$WORK/checked-in-openapi.json"
fi
cargo build --locked --manifest-path backend/Cargo.toml
"$ROOT/backend/target/debug/pulsegrid-rust" openapi > docs/openapi.json
cp docs/openapi.json "$WORK/openapi.json"

generate_ts() {
    local out="$1"
    "$JAVA_BIN" -jar "$JAR" generate \
        --global-property disallowAdditionalPropertiesIfNotPresent=false \
        -g typescript-fetch \
        -i docs/openapi.json \
        -o "$out" \
        --additional-properties="npmName=@pulsegrid/sdk,packageVersion=0.1.0,supportsES6=true,modelPropertyNaming=original"
    # Drop publish helpers the generator emits; the SDK is consumed
    # from this repo, not published from its own git remote.
    rm -f "$out/git_push.sh" "$out/.travis.yml"
    # The generator emits no test script; add the smoke-test entry so
    # `npm test` gates the generated client (tests/ itself is
    # hand-written and lives outside the generated tree).
    "$PY" - "$out/package.json" <<'PYEOF'
import json, sys

path = sys.argv[1]
with open(path) as fh:
    pkg = json.load(fh)
pkg.setdefault("scripts", {})["test"] = "node --test tests/"
with open(path, "w") as fh:
    json.dump(pkg, fh, indent=2)
    fh.write("\n")
PYEOF
}

generate_py() {
    local out="$1"
    "$JAVA_BIN" -jar "$JAR" generate \
        -g python \
        -i docs/openapi.json \
        -o "$out" \
        --additional-properties="packageName=pulsegrid_sdk,packageVersion=0.1.0,projectName=pulsegrid-sdk"
    rm -f "$out/git_push.sh" "$out/.travis.yml"
    # The generator's own CI templates; this repo's CI gates the
    # SDK instead, so drop them.
    rm -rf "$out/.github" "$out/.gitlab-ci.yml"
    # The generator's own test/ tree is a stub; our smoke tests live in
    # tests/ and are the real gate.
    rm -rf "$out/test"
}

if [ "$MODE" = "generate" ]; then
    generate_ts "$WORK/typescript"
    generate_py "$WORK/python"
    # Preserve hand-written, non-generated files across regeneration:
    # smoke tests (tests/) and the npm lockfile.
    mkdir -p "$WORK/preserved"
    for f in sdk/typescript/tests sdk/typescript/package-lock.json sdk/python/tests; do
        if [ -e "$f" ]; then
            mkdir -p "$WORK/preserved/$(dirname "$f")"
            cp -R "$f" "$WORK/preserved/$f"
        fi
    done
    # Sync generated output into sdk/ (replace, never merge stale files).
    rm -rf sdk/typescript sdk/python
    mkdir -p sdk
    cp -R "$WORK/typescript" sdk/typescript
    cp -R "$WORK/python" sdk/python
    if [ -d "$WORK/preserved/sdk" ]; then
        cp -R "$WORK/preserved/sdk/." sdk/
    fi
    echo "generate-sdks: regenerated docs/openapi.json, sdk/typescript, sdk/python"
    exit 0
fi

# --- Drift check ------------------------------------------------------------
generate_ts "$WORK/typescript-check"
generate_py "$WORK/python-check"
fail=0

if [ ! -f "$WORK/checked-in-openapi.json" ]; then
    echo "generate-sdks: docs/openapi.json is missing (re-run without --check)" >&2
    fail=1
elif ! diff -q "$WORK/checked-in-openapi.json" "$WORK/openapi.json" >/dev/null; then
    echo "generate-sdks: docs/openapi.json is stale (re-run without --check)" >&2
    # --check must not mutate the tree.
    cp "$WORK/checked-in-openapi.json" docs/openapi.json
    fail=1
fi
# sdk/ contains hand-written smoke tests under tests/ that the generator
# does not produce; compare only the generated tree (excluding tests/).
for pair in "typescript:sdk/typescript" "python:sdk/python"; do
    gen="${pair%%:*}"; dest="${pair##*:}"
    if [ ! -d "$dest" ]; then
        echo "generate-sdks: $dest is missing" >&2
        fail=1
        continue
    fi
    # Exclude hand-written tests/, the npm lockfile, and build/install
    # artifacts (dist/, node_modules/) that the generator does not own.
    # __pycache__, .pytest_cache, and *.egg-info are local test/editable-
    # install artifacts (from running the Python smoke test) — also not
    # generator output.
    if ! diff -r --exclude=tests --exclude=package-lock.json \
        --exclude=dist --exclude=node_modules \
        --exclude=__pycache__ --exclude=.pytest_cache --exclude='*.egg-info' \
        "$WORK/$gen-check" "$dest" >/dev/null; then
        echo "generate-sdks: $dest is stale (re-run without --check)" >&2
        fail=1
    fi
done

if [ "$fail" != "0" ]; then
    exit 1
fi
echo "generate-sdks: SDK drift check passed"
