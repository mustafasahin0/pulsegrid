#!/usr/bin/env bash
# PulseGrid isolated live E2E smoke verification.
#
# Adapted from the cloud/hc PR-milestone skills' rollout + live-smoke step,
# hardened for pre-merge use on a developer machine that may already be
# running the default `pulsegrid` stack:
#
#   build -> alembic upgrade head (BEFORE `up`, so startup create_all
#   cannot collide with migrations) -> up -d -> restart nginx ->
#   compose ps -> /api/health + /api/ready (+redis component) +
#   /nginx/healthz + frontend-via-proxy checks -> live auth/monitor API
#   smoke (register/login/me/create-monitor) -> optional in-container
#   pytest args -> backend/worker log traceback scan -> teardown.
#
# Isolation guarantees (enforced, not just documented):
#   - Unique Compose project `pulsegrid-e2e-<slug>-<pid>` (never the
#     default `pulsegrid`) with unique container_names via a generated
#     override file, unique host ports (never 80/8000), and therefore
#     unique volumes/networks. Teardown only ever targets this project.
#   - Test-only credentials are exported for Compose interpolation and
#     never printed. A repo-root `.env` is created from `.env.example`
#     only when missing (and removed again only if this script created
#     it); an existing `.env` is never read or printed.
#   - Teardown (`down -v --remove-orphans` for this project only) runs
#     via trap on EXIT/INT/TERM unless E2E_KEEP_UP=1 (supervised local
#     debugging only; normal agent runs must not use it).
#
# Usage (run from the repository/worktree root):
#   bash scripts/e2e-smoke.sh <slug> [--] [pytest-args...]
#     <slug>        short label, e.g. an issue number or `pr-91`
#     [pytest-args] optional args passed to `pytest` inside the backend
#                   container, e.g. `tests/test_ssrf_protection.py -q`;
#                   omit to skip the in-container pytest phase.
# Env overrides:
#   E2E_BACKEND_PORT / E2E_NGINX_PORT  explicit host ports (must be free
#                                      and not 8000/80)
#   E2E_KEEP_UP=1                      leave the stack running (debug)
#
# Exit codes:
#   0   E2E_RESULT=PASS
#   1   E2E_RESULT=FAIL (a check, build, migration, or smoke step failed;
#       diagnostics are printed by the failing stage)
#   2   usage error
#   77  E2E_RESULT=ENV_UNAVAILABLE (docker/daemon/curl/python3 missing or
#       ports unavailable — an environment limitation, not a code failure;
#       callers must not report this as a pass)
#
# Output contract: prints E2E_* status lines (never tokens, passwords, or
# env values) and a final E2E_RESULT= line. On failure it prints
# `docker compose ps` and backend/worker/nginx log tails first.

set -u

# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

KEEP_UP="${E2E_KEEP_UP:-0}"
CREATED_ENV=0
TMP=""
PROJECT=""

cleanup() {
    rc=$?
    trap - EXIT INT TERM
    if [ "$KEEP_UP" = "1" ]; then
        echo "E2E_KEEP_UP=1 project=$PROJECT left running" >&2
        echo "E2E_OVERRIDE_FILE=$TMP/docker-compose.e2e.yml" >&2
        echo "E2E_CREATED_ENV=$CREATED_ENV (repo-root .env left in place)" >&2
        exit "$rc"
    fi
    if [ -n "$PROJECT" ] && [ -n "$TMP" ] && [ -f "$TMP/docker-compose.e2e.yml" ]; then
        docker compose -p "$PROJECT" -f docker-compose.yml \
            -f "$TMP/docker-compose.e2e.yml" down -v --remove-orphans \
            >/dev/null 2>&1 || true
    fi
    if [ "$CREATED_ENV" = "1" ]; then
        rm -f ./.env
    fi
    if [ -n "$TMP" ]; then
        rm -rf "$TMP"
    fi
    exit "$rc"
}

env_unavailable() {
    echo "E2E_RESULT=ENV_UNAVAILABLE reason=$1"
    exit 77
}

fail() {
    stage="$1"
    echo "E2E_RESULT=FAIL stage=$stage"
    echo "--- compose ps (project=$PROJECT) ---"
    compose ps 2>&1 | head -30
    echo "--- backend logs (tail) ---"
    compose logs --tail=50 backend 2>&1
    echo "--- worker logs (tail) ---"
    compose logs --tail=50 worker 2>&1
    echo "--- nginx logs (tail) ---"
    compose logs --tail=30 nginx 2>&1
    exit 1
}

compose() {
    docker compose -p "$PROJECT" -f docker-compose.yml \
        -f "$TMP/docker-compose.e2e.yml" "$@"
}

# http_get <path> <outfile> ; prints HTTP status code (000 on curl error)
http_get() {
    out_file="$2"
    code=$(curl -sS -o "$out_file" -w '%{http_code}' --max-time 10 \
        "http://127.0.0.1:${NGINX_PORT}$1" 2>/dev/null || true)
    if [ -z "$code" ]; then
        code=000
    fi
    printf '%s' "$code"
}

# http_get_auth <path> <outfile> <authorization-header> ; prints status code.
# Same as http_get but for checks that must present a credential (issue #94's
# sanctioned metrics scrape). The value is never echoed or logged.
http_get_auth() {
    out_file="$2"
    code=$(curl -sS -o "$out_file" -w '%{http_code}' --max-time 10 \
        -H "Authorization: $3" \
        "http://127.0.0.1:${NGINX_PORT}$1" 2>/dev/null || true)
    if [ -z "$code" ]; then
        code=000
    fi
    printf '%s' "$code"
}

# http_get_backend <path> <outfile> ; prints HTTP status code (000 on curl
# error) from the loopback-published *backend* port, i.e. straight to uvicorn
# without nginx — issue #94's second anonymous entry point.
http_get_backend() {
    out_file="$2"
    code=$(curl -sS -o "$out_file" -w '%{http_code}' --max-time 10 \
        "http://127.0.0.1:${BACKEND_PORT}$1" 2>/dev/null || true)
    if [ -z "$code" ]; then
        code=000
    fi
    printf '%s' "$code"
}

# json_field <file> <dotted.path> ; prints the value or empty string
json_field() {
    python3 -c '
import json, sys
try:
    data = json.load(open(sys.argv[1]))
    for part in sys.argv[2].split("."):
        data = data[part]
    print(data if not isinstance(data, bool) else str(data).lower())
except Exception:
    print("")
' "$1" "$2" 2>/dev/null || printf ''
}

port_free() {
    python3 -c '
import socket, sys
s = socket.socket()
try:
    s.bind(("127.0.0.1", int(sys.argv[1])))
    print("free")
except OSError:
    print("busy")
finally:
    s.close()
' "$1" 2>/dev/null || printf 'busy'
}

# --------------------------------------------------------------------------
# Args / project identity
# --------------------------------------------------------------------------

slug_raw="${1:-}"
if [ -z "$slug_raw" ]; then
    echo "usage: bash scripts/e2e-smoke.sh <slug> [--] [pytest-args...]" >&2
    exit 2
fi
shift
if [ "${1:-}" = "--" ]; then
    shift
fi
PYTEST_ARGS=("$@")

slug=$(printf '%s' "$slug_raw" | tr '[:upper:]' '[:lower:]' \
    | tr -c 'a-z0-9-' '-' | sed -e 's/--*/-/g' -e 's/^-//' -e 's/-$//')
if [ -z "$slug" ]; then
    slug="e2e"
fi
PROJECT="pulsegrid-e2e-${slug}-$$"

# --------------------------------------------------------------------------
# Preflight (environment availability only; no side effects yet)
# --------------------------------------------------------------------------

for cmd in docker curl python3; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
        env_unavailable "missing-command-$cmd"
    fi
done
docker compose version >/dev/null 2>&1 || env_unavailable "docker-compose-unavailable"
docker info >/dev/null 2>&1 || env_unavailable "docker-daemon-unavailable"
if [ ! -f docker-compose.yml ] || [ ! -f .env.example ]; then
    env_unavailable "not-repo-root"
fi

# Unique, non-default, free host ports.
if [ -n "${E2E_BACKEND_PORT:-}" ] || [ -n "${E2E_NGINX_PORT:-}" ]; then
    BACKEND_PORT="${E2E_BACKEND_PORT:-}"
    NGINX_PORT="${E2E_NGINX_PORT:-}"
    if [ -z "$BACKEND_PORT" ] || [ -z "$NGINX_PORT" ] \
        || [ "$BACKEND_PORT" = "8000" ] || [ "$NGINX_PORT" = "80" ] \
        || [ "$BACKEND_PORT" = "$NGINX_PORT" ] \
        || [ "$(port_free "$BACKEND_PORT")" != "free" ] \
        || [ "$(port_free "$NGINX_PORT")" != "free" ]; then
        env_unavailable "explicit-ports-invalid-or-busy"
    fi
else
    BACKEND_PORT=""
    # Randomized start so concurrent runs do not deterministically collide on
    # the same port pair (the port_free scan below still avoids busy ports).
    candidate=$((18200 + (RANDOM % 400) * 2))
    tries=0
    while [ $tries -lt 100 ]; do
        cand_nginx=$((candidate + 1))
        if [ "$(port_free "$candidate")" = "free" ] \
            && [ "$(port_free "$cand_nginx")" = "free" ]; then
            BACKEND_PORT="$candidate"
            NGINX_PORT="$cand_nginx"
            break
        fi
        candidate=$((candidate + 2))
        tries=$((tries + 1))
    done
    if [ -z "$BACKEND_PORT" ]; then
        env_unavailable "no-free-port-pair"
    fi
fi
BASE_URL="http://127.0.0.1:${NGINX_PORT}"

# Test-only scrape secret for the metrics gate (issue #94): generated per run
# and injected into the backend container through the override file, so the
# run can prove both halves of the contract (anonymous rejected, sanctioned
# token served). Never printed.
E2E_METRICS_TOKEN="e2e-metrics-$(openssl rand -hex 16 2>/dev/null || printf '%s%s' "$$" "$RANDOM")"
export E2E_METRICS_TOKEN

# Temp workspace + isolation override (unique container names only; the
# published ports come from the exported BACKEND_PORT/NGINX_PORT vars).
TMP=$(mktemp -d "${TMPDIR:-/tmp}/pulsegrid-e2e.XXXXXX") \
    || env_unavailable "mktemp-failed"
trap cleanup EXIT INT TERM

cat > "$TMP/docker-compose.e2e.yml" <<EOF
services:
  db:
    container_name: ${PROJECT}-db
  redis:
    container_name: ${PROJECT}-redis
  backend:
    container_name: ${PROJECT}-backend
    environment:
      # Test-only METRICS_TOKEN (issue #94). Compose gives a service's
      # environment block precedence over the repo-root .env used via
      # env_file, so this override applies even when a developer's real
      # .env leaves METRICS_TOKEN empty.
      # NOTE: this heredoc delimiter is unquoted, so a backtick or a
      # command-substitution sequence written in here would be executed by
      # bash on every run — keep this block free of both.
      METRICS_TOKEN: ${E2E_METRICS_TOKEN}
  worker:
    container_name: ${PROJECT}-worker
  frontend:
    container_name: ${PROJECT}-frontend
  nginx:
    container_name: ${PROJECT}-nginx
EOF

# A repo-root .env is required by the base compose file (env_file). Create
# it from the tracked example only when missing; never read/print it.
if [ ! -f .env ]; then
    cp .env.example .env
    CREATED_ENV=1
    echo "E2E_ENV_CREATED_FROM_EXAMPLE=1"
fi

# Test-only interpolation overrides (never printed).
export COMPOSE_PROJECT_NAME="$PROJECT"
export BACKEND_PORT NGINX_PORT
export POSTGRES_USER=pulsegrid POSTGRES_DB=pulsegrid
export POSTGRES_PASSWORD='e2e-test-password'
export DATABASE_URL='postgresql+asyncpg://pulsegrid:e2e-test-password@db:5432/pulsegrid'
export REDIS_URL='redis://redis:6379/0'
export NEXT_PUBLIC_API_URL='/api/v1'

echo "E2E_PROJECT=$PROJECT"
echo "E2E_BACKEND_PORT=$BACKEND_PORT"
echo "E2E_NGINX_PORT=$NGINX_PORT"
echo "E2E_BASE_URL=$BASE_URL"

# Refuse to touch any pre-existing containers for this identity.
existing=$(docker ps -a --format '{{.Names}}' 2>/dev/null \
    | grep "^${PROJECT}-" || true)
if [ -n "$existing" ]; then
    fail "project-collision"
fi

# --------------------------------------------------------------------------
# Build, migrate (before up), start, restart nginx, health
# --------------------------------------------------------------------------

compose config --quiet || fail "compose-config"
compose build || fail "build"
compose run --rm backend alembic upgrade head || fail "migrate"
compose up -d || fail "up"
compose restart nginx || fail "nginx-restart"
compose ps || fail "ps"

echo "--- waiting for /api/ready ---"
ready_ok=0
attempt=0
while [ $attempt -lt 60 ]; do
    code=$(http_get "/api/ready" "$TMP/ready.json")
    db_state=$(json_field "$TMP/ready.json" "components.database")
    redis_state=$(json_field "$TMP/ready.json" "components.redis")
    if [ "$code" = "200" ] && [ "$db_state" = "up" ] && [ "$redis_state" = "up" ]; then
        ready_ok=1
        break
    fi
    attempt=$((attempt + 1))
    sleep 2
done
if [ "$ready_ok" != "1" ]; then
    echo "--- last /api/ready body ---"
    head -c 500 "$TMP/ready.json" 2>/dev/null || true
    echo
    fail "ready-check"
fi
echo "E2E_READY=pass"

code=$(http_get "/api/health" "$TMP/health.json")
health_status=$(json_field "$TMP/health.json" "status")
if [ "$code" != "200" ] || [ "$health_status" != "ok" ]; then
    fail "health-check"
fi
echo "E2E_HEALTH=pass"

# Issue #94: the Prometheus scrape endpoint is gated, so the public nginx
# path must NOT serve it to an anonymous client — and the sanctioned scraper
# that presents METRICS_TOKEN must still get the full exposition. (This check
# used to assert an unauthenticated 200, i.e. the vulnerability itself.)
code=$(http_get "/api/metrics" "$TMP/metrics-anon.txt")
case "$code" in
    401|403) echo "E2E_METRICS_ANON=pass code=$code" ;;
    *) fail "metrics-anon-check" ;;
esac
if grep -qE '^# (HELP|TYPE)' "$TMP/metrics-anon.txt" 2>/dev/null; then
    fail "metrics-anon-leak"
fi
echo "E2E_METRICS_NO_LEAK=pass"

code=$(http_get_auth "/api/metrics" "$TMP/metrics-auth.txt" \
    "Bearer ${E2E_METRICS_TOKEN}")
if [ "$code" != "200" ] \
    || ! grep -qE '^# (HELP|TYPE)' "$TMP/metrics-auth.txt" 2>/dev/null; then
    fail "metrics-auth-check"
fi
echo "E2E_METRICS_AUTH=pass"

# Issue #94 names a second anonymous entry point: docker-compose publishes the
# backend port on 127.0.0.1, which reaches uvicorn without nginx. The guard
# lives in the handler, so that path must reject an anonymous scrape too —
# this pins it against a future refactor that moves the check back into the
# proxy (where a direct :8000 request would bypass it).
code=$(http_get_backend "/api/metrics" "$TMP/metrics-anon-direct.txt")
case "$code" in
    401|403) echo "E2E_METRICS_ANON_DIRECT=pass code=$code" ;;
    *) fail "metrics-anon-direct-check" ;;
esac
if grep -qE '^# (HELP|TYPE)' "$TMP/metrics-anon-direct.txt" 2>/dev/null; then
    fail "metrics-anon-direct-leak"
fi
echo "E2E_METRICS_NO_LEAK_DIRECT=pass"

code=$(http_get "/nginx/healthz" "$TMP/nginx-healthz.txt")
if [ "$code" != "200" ]; then
    fail "nginx-healthz-check"
fi
echo "E2E_NGINX_HEALTHZ=pass"

code=$(http_get "/" "$TMP/frontend.html")
if [ "$code" != "200" ] || ! grep -qi '<html' "$TMP/frontend.html" 2>/dev/null; then
    fail "frontend-check"
fi
echo "E2E_FRONTEND=pass"

# --------------------------------------------------------------------------
# Live authenticated API smoke: register -> login -> me -> create monitor
# --------------------------------------------------------------------------

E2E_EMAIL="e2e-${slug}-$$@example.com"
E2E_PASSWORD='E2e-Smoke-Pass-42!'

printf '{"email":"%s","password":"%s","full_name":"E2E Smoke","org_name":"E2E Smoke Org"}' \
    "$E2E_EMAIL" "$E2E_PASSWORD" > "$TMP/register-body.json"
code=$(curl -sS -o "$TMP/register.json" -w '%{http_code}' --max-time 15 \
    -H 'Content-Type: application/json' -X POST \
    --data-binary "@$TMP/register-body.json" \
    "$BASE_URL/api/v1/auth/register" 2>/dev/null || true)
if [ "$code" != "201" ]; then
    echo "--- register response body ---"
    head -c 500 "$TMP/register.json" 2>/dev/null || true
    echo
    fail "auth-register"
fi

printf '{"email":"%s","password":"%s"}' "$E2E_EMAIL" "$E2E_PASSWORD" \
    > "$TMP/login-body.json"
code=$(curl -sS -o "$TMP/login.json" -w '%{http_code}' --max-time 15 \
    -H 'Content-Type: application/json' -X POST \
    --data-binary "@$TMP/login-body.json" \
    "$BASE_URL/api/v1/auth/login" 2>/dev/null || true)
TOKEN=$(json_field "$TMP/login.json" "access_token")
if [ "$code" != "200" ] || [ -z "$TOKEN" ]; then
    echo "--- login response body ---"
    head -c 500 "$TMP/login.json" 2>/dev/null || true
    echo
    fail "auth-login"
fi

code=$(curl -sS -o "$TMP/me.json" -w '%{http_code}' --max-time 15 \
    -H "Authorization: Bearer $TOKEN" \
    "$BASE_URL/api/v1/auth/me" 2>/dev/null || true)
me_email=$(json_field "$TMP/me.json" "user.email")
if [ "$code" != "200" ] || [ "$me_email" != "$E2E_EMAIL" ]; then
    echo "--- me response body ---"
    head -c 500 "$TMP/me.json" 2>/dev/null || true
    echo
    fail "auth-me"
fi

printf '{"name":"e2e-smoke-http","url":"https://example.com","monitor_type":"http","interval_seconds":60}' \
    > "$TMP/monitor-body.json"
code=$(curl -sS -o "$TMP/monitor.json" -w '%{http_code}' --max-time 15 \
    -H 'Content-Type: application/json' -H "Authorization: Bearer $TOKEN" \
    -X POST --data-binary "@$TMP/monitor-body.json" \
    "$BASE_URL/api/v1/monitors" 2>/dev/null || true)
monitor_name=$(json_field "$TMP/monitor.json" "name")
if [ "$code" != "201" ] || [ "$monitor_name" != "e2e-smoke-http" ]; then
    echo "--- create-monitor response body ---"
    head -c 500 "$TMP/monitor.json" 2>/dev/null || true
    echo
    fail "monitor-create"
fi
echo "E2E_AUTH_API_SMOKE=pass"

# --------------------------------------------------------------------------
# Optional in-container pytest (targeted regression args from the caller)
# --------------------------------------------------------------------------

if [ "${#PYTEST_ARGS[@]}" -gt 0 ]; then
    echo "E2E_PYTEST_ARGS=${PYTEST_ARGS[*]}"
    compose exec -T backend pytest "${PYTEST_ARGS[@]}" || fail "pytest-container"
    echo "E2E_PYTEST=pass"
else
    echo "E2E_PYTEST=skip-no-args"
fi

# --------------------------------------------------------------------------
# Worker/backend log scan (tracebacks indicate unhandled failures)
# --------------------------------------------------------------------------

compose logs --tail=100 backend worker > "$TMP/app-logs.txt" 2>&1 || true
if grep -q "Traceback" "$TMP/app-logs.txt" 2>/dev/null; then
    echo "--- traceback context ---"
    grep -B 2 -A 8 "Traceback" "$TMP/app-logs.txt" | head -60
    fail "log-traceback-scan"
fi
echo "E2E_LOG_SCAN=pass-no-traceback"
echo "--- worker logs (tail) ---"
compose logs --tail=20 worker 2>&1 || true

echo "E2E_RESULT=PASS"
exit 0
