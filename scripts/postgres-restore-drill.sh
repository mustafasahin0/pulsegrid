#!/usr/bin/env bash
# PulseGrid Postgres backup -> restore drill.
#
# Spins up its OWN isolated Compose project (db only), seeds a sentinel
# row, runs the real scripts/postgres-backup.sh, restores the dump into a
# scratch database via scripts/postgres-restore.sh --scratch-db, asserts
# the sentinel round-tripped, then tears the project down (volumes
# included). It never touches the default `pulsegrid` stack: the generated
# override rewrites container_name for every service that has one (and for
# worker, which has none), and the project name is PID-unique.
#
# Usage (from the repository root):
#   bash scripts/postgres-restore-drill.sh <slug>
#   make restore-drill          # slug = drill
#
# DRILL_KEEP_UP=1 leaves the project running (supervised debugging only).
#
# Output contract: DRILL_SENTINEL_OK count=<n> then DRILL_RESULT=PASS on
# success; DRILL_RESULT=FAIL (exit 1) on any failed step or assertion.
# This drill proves DB-level round-trip integrity only — the live restore
# path's up/restart-nginx//api/ready tail is covered by the runbook
# checklist (docs/ops/postgres-backup-restore.md) and by the E2E smoke.

set -euo pipefail

SLUG_RAW="${1:-}"
if [ -z "$SLUG_RAW" ]; then
    echo "usage: bash scripts/postgres-restore-drill.sh <slug>" >&2
    exit 2
fi

SLUG=$(printf '%s' "$SLUG_RAW" | tr '[:upper:]' '[:lower:]' \
    | tr -c 'a-z0-9-' '-' | sed -e 's/--*/-/g' -e 's/^-//' -e 's/-$//')
if [ -z "$SLUG" ]; then
    SLUG="drill"
fi
PROJECT="pulsegrid-drill-${SLUG}-$$"
DRILL_KEEP_UP="${DRILL_KEEP_UP:-0}"
CREATED_ENV=0
TMP=""

fail() {
    echo "DRILL_RESULT=FAIL"
    echo "postgres-restore-drill: $*" >&2
    exit 1
}

cleanup() {
    rc=$?
    trap - EXIT INT TERM
    if [ "$DRILL_KEEP_UP" = "1" ]; then
        echo "DRILL_KEEP_UP=1 project=$PROJECT left running" >&2
        exit "$rc"
    fi
    if [ -n "$PROJECT" ] && [ -n "$TMP" ] && [ -f "$TMP/override.yml" ]; then
        docker compose -p "$PROJECT" -f docker-compose.yml \
            -f "$TMP/override.yml" down -v --remove-orphans \
            >/dev/null 2>&1 || true
    fi
    if [ "$CREATED_ENV" = "1" ]; then
        rm -f ./.env
    fi
    rm -rf "$TMP"
}

# --- Preflight ---------------------------------------------------------------

command -v docker >/dev/null 2>&1 || fail "docker not found on PATH"
docker compose version >/dev/null 2>&1 || fail "docker compose v2 is required"
[ -f docker-compose.yml ] || fail "run from the repository root (docker-compose.yml not found)"

# --- Workspace + isolation override -------------------------------------------

TMP="$(mktemp -d "${TMPDIR:-/tmp}/pulsegrid-drill.XXXXXX")" \
    || fail "mktemp failed"
trap cleanup EXIT INT TERM

cat > "$TMP/override.yml" <<EOF
services:
  db:
    container_name: ${PROJECT}-db
  redis:
    container_name: ${PROJECT}-redis
  backend:
    container_name: ${PROJECT}-backend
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
if [ ! -f .env ]; then
    cp .env.example .env
    CREATED_ENV=1
    echo "DRILL_ENV_CREATED_FROM_EXAMPLE=1"
fi

# Test-only interpolation overrides (never printed). Only db is started,
# so no host ports are needed.
export COMPOSE_PROJECT_NAME="$PROJECT"
export POSTGRES_USER=pulsegrid POSTGRES_DB=pulsegrid
export POSTGRES_PASSWORD='drill-test-password'
export DATABASE_URL='postgresql+asyncpg://pulsegrid:drill-test-password@db:5432/pulsegrid'
export REDIS_URL='redis://redis:6379/0'
export NEXT_PUBLIC_API_URL='/api/v1'

compose() {
    docker compose -p "$PROJECT" -f docker-compose.yml -f "$TMP/override.yml" "$@"
}

echo "DRILL_PROJECT=$PROJECT"

# Refuse to touch any pre-existing containers for this identity.
existing="$(docker ps -a --format '{{.Names}}' 2>/dev/null \
    | grep "^${PROJECT}-" || true)"
[ -z "$existing" ] || fail "project-collision: containers already exist for $PROJECT"

compose config --quiet || fail "compose config"
compose up -d db || fail "compose up -d db"

# Poll a real query, not pg_isready: pg_isready can report success while
# Postgres is still in startup/recovery, and the first psql then hits
# "the database system is shutting down".
attempt=0
while [ $attempt -lt 30 ]; do
    if compose exec -T db psql -tA -U pulsegrid -d pulsegrid -c 'SELECT 1;' >/dev/null 2>&1; then
        break
    fi
    attempt=$((attempt + 1))
    sleep 1
done
[ $attempt -lt 30 ] || fail "db did not become ready within 30s"

# --- Seed a sentinel ----------------------------------------------------------

MARKER="drill-sentinel-${PROJECT}-$$"
compose exec -T db psql -v ON_ERROR_STOP=1 -U pulsegrid -d pulsegrid \
    -c "DROP TABLE IF EXISTS drill_sentinel;" \
    -c "CREATE TABLE drill_sentinel (id int primary key, marker text not null);" \
    -c "INSERT INTO drill_sentinel (id, marker) VALUES (1, '${MARKER}');" \
    -c "CREATE TABLE drill_plain (id int primary key, note text not null);" \
    -c "INSERT INTO drill_plain (id, note) VALUES (1, 'ordinary');" \
    >/dev/null || fail "sentinel seed failed"

SOURCE_COUNT="$(compose exec -T db psql -tA -U pulsegrid -d pulsegrid \
    -c "SELECT count(*) FROM drill_sentinel;" | tr -d '[:space:]')"
[ "$SOURCE_COUNT" = "1" ] || fail "unexpected source sentinel count: $SOURCE_COUNT"

# --- Backup with the real script ----------------------------------------------

mkdir -p "$TMP/backups"
BACKUP_OUT="$(BACKUP_DIR="$TMP/backups" BACKUP_RETENTION_DAYS=0 \
    COMPOSE_PROJECT_NAME="$PROJECT" \
    POSTGRES_USER=pulsegrid POSTGRES_DB=pulsegrid \
    bash scripts/postgres-backup.sh)" || fail "postgres-backup.sh failed"
printf '%s\n' "$BACKUP_OUT"
DUMP_PATH="$(printf '%s' "$BACKUP_OUT" | sed -n 's/^BACKUP_OK path=\([^ ]*\).*/\1/p')"
[ -n "$DUMP_PATH" ] && [ -f "$DUMP_PATH" ] || fail "backup did not report a dump path"

# Dumps are secrets: assert 0600. (Do not chain `stat -f` || `stat -c`:
# on GNU, -f means filesystem status and exits 0 with junk on stdout.)
if [ "$(uname -s)" = "Darwin" ]; then
    MODE="$(stat -f '%Lp' "$DUMP_PATH")"
else
    MODE="$(stat -c '%a' "$DUMP_PATH")"
fi
[ "$MODE" = "600" ] || fail "dump mode is $MODE, expected 600"

# --- Restore into a scratch database ------------------------------------------

RESTORE_OUT="$(COMPOSE_PROJECT_NAME="$PROJECT" \
    bash scripts/postgres-restore.sh --dump "$DUMP_PATH" \
    --scratch-db pulsegrid_restore_drill)" \
    || fail "postgres-restore.sh --scratch-db failed"
printf '%s\n' "$RESTORE_OUT"
printf '%s' "$RESTORE_OUT" | grep -q '^RESTORE_SCRATCH_OK db=pulsegrid_restore_drill$' \
    || fail "unexpected restore output"

# --- Assert the round-trip ----------------------------------------------------

RESTORED_COUNT="$(compose exec -T db psql -tA -U pulsegrid -d pulsegrid_restore_drill \
    -c "SELECT count(*) FROM drill_sentinel;" | tr -d '[:space:]')"
[ "$RESTORED_COUNT" = "$SOURCE_COUNT" ] \
    || fail "sentinel count mismatch: source=$SOURCE_COUNT restored=$RESTORED_COUNT"

RESTORED_MARKER="$(compose exec -T db psql -tA -U pulsegrid -d pulsegrid_restore_drill \
    -c "SELECT marker FROM drill_sentinel WHERE id = 1;" | tr -d '[:space:]')"
[ "$RESTORED_MARKER" = "$MARKER" ] \
    || fail "sentinel marker mismatch: expected $MARKER, got $RESTORED_MARKER"

# pg_restore --list must name the sentinel table.
if ! compose exec -T db pg_restore --list < "$DUMP_PATH" | grep -q 'drill_sentinel'; then
    fail "pg_restore --list does not contain drill_sentinel"
fi

echo "DRILL_SENTINEL_OK count=$RESTORED_COUNT"

# --- Cleanup scratch, report ---------------------------------------------------

compose exec -T db psql -v ON_ERROR_STOP=1 -U pulsegrid -d postgres \
    -c "DROP DATABASE IF EXISTS \"pulsegrid_restore_drill\" WITH (FORCE);" \
    >/dev/null || fail "failed to drop scratch database"

echo "DRILL_RESULT=PASS"
