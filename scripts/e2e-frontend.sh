#!/usr/bin/env bash
# PulseGrid isolated browser E2E (Playwright) verification.
#
# Mirrors scripts/e2e-smoke.sh's isolation pattern for the frontend
# browser suite in frontend/e2e/:
#
#   build -> alembic upgrade head (BEFORE `up`, so startup create_all
#   cannot collide with migrations) -> up -d -> restart nginx ->
#   /api/health + /api/ready (+redis component) + /nginx/healthz +
#   frontend-via-proxy checks -> `npm run test:e2e` against this
#   stack's nginx port -> teardown.
#
# Isolation guarantees (enforced, not just documented):
#   - Unique Compose project `pulsegrid-e2e-fe-<slug>-<pid>` (never the
#     default `pulsegrid`) with unique container_names via a generated
#     override file for all seven services, unique host ports (never
#     80/8000), and therefore unique volumes/networks. Teardown only
#     ever targets this project.
#   - Test-only credentials are generated per run inside the specs and
#     never printed. A repo-root `.env` is created from `.env.example`
#     only when missing (and removed again only if this script created
#     it); an existing `.env` is never read or printed.
#   - Teardown (`down -v --remove-orphans` for this project only) runs
#     via trap on EXIT/INT/TERM unless E2E_KEEP_UP=1 (supervised local
#     debugging only; normal agent runs must not use it).
#
# Browsers are a host-side test dependency, not a runtime image
# dependency: install once with `cd frontend && npx playwright install
# chromium` (macOS) or `npx playwright install --with-deps chromium`
# (Linux). This script only installs when PLAYWRIGHT_INSTALL=1.
#
# Usage (run from the repository/worktree root):
#   bash scripts/e2e-frontend.sh <slug> [--] [playwright-args...]
#     <slug>            short label, e.g. `playwright-frontend-tests`
#     [playwright-args] optional args passed to `playwright test`
# Env overrides:
#   E2E_BACKEND_PORT / E2E_NGINX_PORT  explicit host ports (must be free
#                                      and not 8000/80)
#   E2E_KEEP_UP=1                      leave the stack running (debug)
#   SKIP_NPM_CI=1                      skip the `npm ci` step (deps
#                                      already installed in frontend/)
#   PLAYWRIGHT_INSTALL=1               run `npx playwright install
#                                      --with-deps chromium` first
#
# Exit codes:
#   0   E2E_FRONTEND_RESULT=PASS
#   1   E2E_FRONTEND_RESULT=FAIL (a check, build, migration, or spec
#       failed; diagnostics are printed by the failing stage)
#   2   usage error
#   77  E2E_RESULT=ENV_UNAVAILABLE (docker/daemon/curl/python3/node/npm
#       missing, ports unavailable, or browsers not installed — an
#       environment limitation, not a code failure; callers must not
#       report this as a pass)
#
# Output contract: prints E2E_* status lines (never tokens, passwords,
# or env values) and a final E2E_FRONTEND_RESULT= line. On failure it
# prints `docker compose ps` and backend/worker/nginx log tails first.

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
        echo "E2E_OVERRIDE_FILE=$TMP/docker-compose.e2e-fe.yml" >&2
        echo "E2E_CREATED_ENV=$CREATED_ENV (repo-root .env left in place)" >&2
        exit "$rc"
    fi
    if [ -n "$PROJECT" ] && [ -n "$TMP" ] && [ -f "$TMP/docker-compose.e2e-fe.yml" ]; then
        docker compose -p "$PROJECT" -f "$ROOT/docker-compose.yml" \
            -f "$TMP/docker-compose.e2e-fe.yml" down -v --remove-orphans \
            >/dev/null 2>&1 || true
    fi
    if [ "$CREATED_ENV" = "1" ]; then
        rm -f "$ROOT/.env"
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
    echo "E2E_FRONTEND_RESULT=FAIL stage=$stage"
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
    docker compose -p "$PROJECT" -f "$ROOT/docker-compose.yml" \
        -f "$TMP/docker-compose.e2e-fe.yml" "$@"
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
    echo "usage: bash scripts/e2e-frontend.sh <slug> [--] [playwright-args...]" >&2
    exit 2
fi
shift
if [ "${1:-}" = "--" ]; then
    shift
fi
PW_ARGS=("$@")

slug=$(printf '%s' "$slug_raw" | tr '[:upper:]' '[:lower:]' \
    | tr -c 'a-z0-9-' '-' | sed -e 's/--*/-/g' -e 's/^-//' -e 's/-$//')
if [ -z "$slug" ]; then
    slug="e2e"
fi
PROJECT="pulsegrid-e2e-fe-${slug}-$$"

# --------------------------------------------------------------------------
# Preflight (environment availability only; no side effects yet)
# --------------------------------------------------------------------------

for cmd in docker curl python3 node npm npx; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
        env_unavailable "missing-command-$cmd"
    fi
done
# Bound the probe: a hung Docker engine must not hang the run forever.
if ! /usr/bin/timeout -k 5 10 docker info >/dev/null 2>&1; then
    env_unavailable "docker-daemon-unavailable"
fi
docker compose version >/dev/null 2>&1 || env_unavailable "docker-compose-unavailable"
if [ ! -f docker-compose.yml ] || [ ! -f .env.example ]; then
    env_unavailable "not-repo-root"
fi

# Absolute repo root: the script `cd frontend` before the Playwright run,
# but the EXIT-trap teardown (and `fail()` diagnostics) must keep resolving
# docker-compose.yml / .env from here, not from frontend/.
ROOT="$(pwd)"

# Unique, non-default, free host ports.
if [ -n "${E2E_BACKEND_PORT:-}" ] || [ -n "${E2E_NGINX_PORT:-}" ]; then
    BACKEND_PORT="${E2E_BACKEND_PORT:-}"
    NGINX_PORT="${E2E_NGINX_PORT:-}"
    # Normalize explicitly: only plain decimal digits are valid, then
    # canonicalize via 10# so "00", "080", "+0" cannot slip past the
    # numeric range/banned checks below (port_free parses with int(), so
    # "00" would otherwise bind port 0 and report "free").
    numeric=1
    case "$BACKEND_PORT" in ''|*[!0-9]*) numeric=0 ;; esac
    case "$NGINX_PORT" in ''|*[!0-9]*) numeric=0 ;; esac
    if [ "$numeric" = "1" ]; then
        BACKEND_PORT=$((10#$BACKEND_PORT))
        NGINX_PORT=$((10#$NGINX_PORT))
    fi
    if [ "$numeric" != "1" ] \
        || [ "$BACKEND_PORT" -lt 1 ] || [ "$NGINX_PORT" -lt 1 ] \
        || [ "$BACKEND_PORT" -gt 65535 ] || [ "$NGINX_PORT" -gt 65535 ] \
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
    candidate=$((18400 + (RANDOM % 400) * 2))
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

# Temp workspace + isolation override (unique container names only; the
# published ports come from the exported BACKEND_PORT/NGINX_PORT vars).
TMP=$(mktemp -d "${TMPDIR:-/tmp}/pulsegrid-e2e-fe.XXXXXX") \
    || env_unavailable "mktemp-failed"
trap cleanup EXIT INT TERM

cat > "$TMP/docker-compose.e2e-fe.yml" <<EOF
services:
  db:
    container_name: ${PROJECT}-db
  redis:
    container_name: ${PROJECT}-redis
  backend:
    container_name: ${PROJECT}-backend
    environment:
      # Test-only auth rate-limit budget: every browser and API request
      # in this suite comes from the same host IP, so the production
      # default (20/minute, shared bucket) throttles the suite itself.
      # Scoped to this isolated project only; the developer's stack and
      # production keep the configured limit.
      RATE_LIMIT_AUTH_PER_MINUTE: 1000
  worker:
    container_name: ${PROJECT}-worker
  browser:
    container_name: ${PROJECT}-browser
  frontend:
    container_name: ${PROJECT}-frontend
  nginx:
    container_name: ${PROJECT}-nginx
EOF

# A repo-root .env is required by the base compose file (env_file). Create
# it from the tracked example only when missing; never read/print it.
if [ ! -f "$ROOT/.env" ]; then
    cp "$ROOT/.env.example" "$ROOT/.env"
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
# Playwright suite against this stack's nginx entrypoint
# --------------------------------------------------------------------------

cd frontend || fail "frontend-dir"
if [ "${SKIP_NPM_CI:-0}" != "1" ]; then
    npm ci || fail "npm-ci"
fi
if [ "${PLAYWRIGHT_INSTALL:-0}" = "1" ]; then
    npx playwright install --with-deps chromium || fail "playwright-install"
fi

# Surface a clear ENV_UNAVAILABLE when browsers were never installed
# instead of a stack trace from deep inside a spec. --dry-run exits 0
# whether or not the browser is present, so check the install location
# it reports actually exists.
pw_install_loc=$(npx playwright install chromium --dry-run 2>/dev/null \
    | sed -n 's/^[[:space:]]*Install location:[[:space:]]*//p' | head -1)
if [ -z "$pw_install_loc" ] || [ ! -d "$pw_install_loc" ]; then
    env_unavailable "playwright-browsers-not-installed"
fi

echo "--- running Playwright specs against $BASE_URL ---"
if [ "${#PW_ARGS[@]}" -gt 0 ]; then
    PLAYWRIGHT_BASE_URL="$BASE_URL" npm run test:e2e -- "${PW_ARGS[@]}" \
        || fail "playwright-specs"
else
    PLAYWRIGHT_BASE_URL="$BASE_URL" npm run test:e2e \
        || fail "playwright-specs"
fi

echo "E2E_FRONTEND_RESULT=PASS"
