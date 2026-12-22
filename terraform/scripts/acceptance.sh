#!/usr/bin/env bash
# Provider acceptance runbook (phase 1).
#
# Brings up an isolated PulseGrid stack with scripts/e2e-smoke.sh
# (E2E_KEEP_UP=1), registers a fresh user, mints a write-scoped API
# key, and runs `TF_ACC=1 go test -run TestAcc ./...` against it.
# The stack is torn down on exit. This script never touches the
# default pulsegrid Compose project or the developer's local stack.
#
# Usage:
#   bash terraform/scripts/acceptance.sh
#
# Requirements: docker, curl, python3, go, terraform CLI (the
# acceptance tests need a real Terraform binary on PATH).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TERRAFORM_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
REPO_ROOT="$(cd "$TERRAFORM_DIR/.." && pwd)"

command -v terraform >/dev/null 2>&1 || {
    echo "acceptance: terraform CLI not found on PATH" >&2
    exit 77
}
command -v go >/dev/null 2>&1 || {
    echo "acceptance: go not found on PATH" >&2
    exit 77
}

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# Start the isolated stack, leaving it up for the acceptance run.
E2E_KEEP_UP=1 bash "$REPO_ROOT/scripts/e2e-smoke.sh" terraform-sdks > "$TMP/e2e.log" 2>&1 || {
    echo "acceptance: isolated E2E stack failed to come up; last output:" >&2
    tail -40 "$TMP/e2e.log" >&2
    exit 1
}

PROJECT="$(grep '^E2E_PROJECT=' "$TMP/e2e.log" | tail -1 | cut -d= -f2)"
BASE_URL="$(grep '^E2E_BASE_URL=' "$TMP/e2e.log" | tail -1 | cut -d= -f2-)"
if [ -z "${PROJECT:-}" ] || [ -z "${BASE_URL:-}" ]; then
    echo "acceptance: could not parse E2E_PROJECT/E2E_BASE_URL from e2e-smoke output" >&2
    tail -20 "$TMP/e2e.log" >&2
    exit 1
fi

cleanup_stack() {
    (cd "$REPO_ROOT" && docker compose -p "$PROJECT" down -v --remove-orphans >/dev/null 2>&1) || true
}
trap 'cleanup_stack; rm -rf "$TMP"' EXIT

json_field() {
    python3 - "$1" "$2" <<'PY'
import json, sys
with open(sys.argv[1]) as fh:
    data = json.load(fh)
node = data
for part in sys.argv[2].split("."):
    node = node.get(part, {}) if isinstance(node, dict) else {}
print(node if isinstance(node, str) else "")
PY
}

# Register a fresh acceptance user and log in.
ACC_EMAIL="tfacc-$$-$(date +%s)@example.com"
ACC_PASSWORD='TfAcc-Test-Pass-42!'

printf '{"email":"%s","password":"%s","full_name":"TF Acceptance","org_name":"TF Acceptance Org"}' \
    "$ACC_EMAIL" "$ACC_PASSWORD" > "$TMP/register.json"
code=$(curl -sS -o "$TMP/register-resp.json" -w '%{http_code}' --max-time 15 \
    -H 'Content-Type: application/json' -X POST \
    --data-binary "@$TMP/register.json" \
    "$BASE_URL/api/v1/auth/register")
[ "$code" = "201" ] || { echo "acceptance: register failed (HTTP $code)"; cat "$TMP/register-resp.json"; exit 1; }

printf '{"email":"%s","password":"%s"}' "$ACC_EMAIL" "$ACC_PASSWORD" > "$TMP/login.json"
code=$(curl -sS -o "$TMP/login-resp.json" -w '%{http_code}' --max-time 15 \
    -H 'Content-Type: application/json' -X POST \
    --data-binary "@$TMP/login.json" \
    "$BASE_URL/api/v1/auth/login")
TOKEN="$(json_field "$TMP/login-resp.json" access_token)"
[ "$code" = "200" ] && [ -n "$TOKEN" ] || { echo "acceptance: login failed (HTTP $code)"; exit 1; }

# Mint a write-scoped API key (human-only endpoint, JWT auth).
printf '{"name":"tf-acceptance","scopes":["write"]}' > "$TMP/key.json"
code=$(curl -sS -o "$TMP/key-resp.json" -w '%{http_code}' --max-time 15 \
    -H 'Content-Type: application/json' -H "Authorization: Bearer $TOKEN" -X POST \
    --data-binary "@$TMP/key.json" \
    "$BASE_URL/api/v1/api-keys")
API_KEY="$(json_field "$TMP/key-resp.json" key)"
[ "$code" = "201" ] && [ -n "$API_KEY" ] || { echo "acceptance: api-key creation failed (HTTP $code)"; cat "$TMP/key-resp.json"; exit 1; }

export TF_ACC=1
export PULSEGRID_BASE_URL="$BASE_URL"
export PULSEGRID_API_KEY="$API_KEY"

echo "acceptance: running provider acceptance tests against $BASE_URL (project $PROJECT)"
cd "$TERRAFORM_DIR"
go test -run 'TestAcc' -v -timeout 20m ./...
echo "acceptance: PASS"
