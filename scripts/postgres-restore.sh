#!/usr/bin/env bash
# PulseGrid Postgres restore. Two modes:
#
#   Non-destructive rehearsal (no confirmation needed):
#     bash scripts/postgres-restore.sh --dump ./backups/<file>.dump \
#         --scratch-db pulsegrid_restore_drill
#     Restores into a throwaway database on the same server; no container
#     is stopped. Use this first, always.
#
#   Live restore (destructive, overwrites the production database):
#     CONFIRM_RESTORE=1 bash scripts/postgres-restore.sh \
#         --dump ./backups/<file>.dump
#     Stops rust/worker/browser, pg_restore --clean --if-exists,
#     pulsegrid-rust migrate (sqlx), up -d, restart nginx, polls /api/ready.
#
# All pg_restore/psql invocations run inside the db container over the local
# Unix socket (no password in argv, no .env read). A .sha256 sidecar, when
# present, is verified before anything is stopped or dropped. Encrypted
# (.dump.enc) dumps are decrypted to a temp file only when
# BACKUP_ENCRYPTION_PASSPHRASE is set, and the temp file is removed on exit.
#
# Exit codes: 0 ok, 1 restore failure, 2 usage / gate (missing dump,
# confirmation required, checksum mismatch, undecryptable dump).

set -euo pipefail

DUMP=""
POSTGRES_USER="${POSTGRES_USER:-pulsegrid}"
POSTGRES_DB="${POSTGRES_DB:-pulsegrid}"
SCRATCH_DB=""

usage() {
    echo "usage: bash scripts/postgres-restore.sh --dump <file> [--postgres-user <u>] [--postgres-db <db>] [--scratch-db <name>]" >&2
    echo "  live restore requires CONFIRM_RESTORE=1 in the environment" >&2
    exit 2
}

while [ $# -gt 0 ]; do
    case "$1" in
        --dump) [ $# -ge 2 ] || usage; DUMP="$2"; shift 2 ;;
        --postgres-user) [ $# -ge 2 ] || usage; POSTGRES_USER="$2"; shift 2 ;;
        --postgres-db) [ $# -ge 2 ] || usage; POSTGRES_DB="$2"; shift 2 ;;
        --scratch-db) [ $# -ge 2 ] || usage; SCRATCH_DB="$2"; shift 2 ;;
        *) usage ;;
    esac
done

fail() { echo "postgres-restore: $*" >&2; exit 1; }
gate() { echo "postgres-restore: $*" >&2; exit 2; }

[ -n "$DUMP" ] || usage
[ -f "$DUMP" ] || gate "dump file not found: $DUMP"

# Scratch database names are interpolated as quoted SQL identifiers; accept
# only plain identifiers so no quoting escape is ever needed.
if [ -n "$SCRATCH_DB" ]; then
    case "$SCRATCH_DB" in
        [A-Za-z_]*)
            case "$SCRATCH_DB" in
                *[!A-Za-z0-9_$]*) gate "invalid --scratch-db name: $SCRATCH_DB" ;;
            esac
            ;;
        *) gate "invalid --scratch-db name: $SCRATCH_DB" ;;
    esac
fi

# --- Checksum verification (before stopping or dropping anything) -----------

sha256_file() {
    if command -v sha256sum >/dev/null 2>&1; then
        sha256sum "$1" | awk '{print $1}'
    elif command -v shasum >/dev/null 2>&1; then
        shasum -a 256 "$1" | awk '{print $1}'
    else
        fail "neither sha256sum nor shasum found on PATH"
    fi
}

if [ -f "${DUMP}.sha256" ]; then
    EXPECTED="$(awk '{print $1}' "${DUMP}.sha256")"
    ACTUAL="$(sha256_file "$DUMP")"
    [ "$EXPECTED" = "$ACTUAL" ] || gate "checksum mismatch for $DUMP — refusing to restore"
else
    echo "postgres-restore: warning: no ${DUMP}.sha256 sidecar; proceeding without checksum verification" >&2
fi

# --- Decrypt if needed (temp file only, cleaned up on exit) ------------------

RESTORE_FILE="$DUMP"
DECRYPTED=""
case "$DUMP" in
    *.enc)
        [ -n "${BACKUP_ENCRYPTION_PASSPHRASE:-}" ] || gate "encrypted dump requires BACKUP_ENCRYPTION_PASSPHRASE in the environment"
        command -v openssl >/dev/null 2>&1 || fail "openssl required for encrypted dumps"
        DECRYPTED="$(mktemp)"
        trap 'rm -f "$DECRYPTED"' EXIT INT TERM
        openssl enc -d -aes-256-cbc -salt -pbkdf2 \
            -pass env:BACKUP_ENCRYPTION_PASSPHRASE \
            -in "$DUMP" -out "$DECRYPTED"
        RESTORE_FILE="$DECRYPTED"
        ;;
esac

# --- Live restore requires explicit confirmation (before any side effects) ---

if [ -z "$SCRATCH_DB" ] && [ "${CONFIRM_RESTORE:-}" != "1" ]; then
    echo "postgres-restore: refusing live restore without CONFIRM_RESTORE=1" >&2
    echo "  target database: $POSTGRES_DB (user: $POSTGRES_USER)" >&2
    echo "  dump: $DUMP" >&2
    echo "  This will stop rust/worker/browser and overwrite $POSTGRES_DB." >&2
    echo "  Rehearse first with --scratch-db, then re-run with CONFIRM_RESTORE=1." >&2
    exit 2
fi

# --- Preflight: db container running and the dump is a readable archive -----

command -v docker >/dev/null 2>&1 || fail "docker not found on PATH"
docker compose version >/dev/null 2>&1 || fail "docker compose v2 is required"

DB_CONTAINER="$(docker compose ps -q db 2>/dev/null || true)"
[ -n "$DB_CONTAINER" ] || fail "db container not running (start the stack with 'make up' first)"
RUNNING="$(docker inspect -f '{{.State.Running}}' "$DB_CONTAINER" 2>/dev/null || echo false)"
[ "$RUNNING" = "true" ] || fail "db container $DB_CONTAINER is not running"

wait_for_db() {
    local attempt=0
    # Poll a real query, not pg_isready: pg_isready can report success while
    # Postgres is still in startup/recovery, and the first psql then hits
    # "the database system is shutting down".
    while [ $attempt -lt 30 ]; do
        if docker compose exec -T db psql -tA -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c 'SELECT 1;' >/dev/null 2>&1; then
            return 0
        fi
        attempt=$((attempt + 1))
        sleep 1
    done
    fail "db did not become ready within 30s"
}

LISTING="$(docker compose exec -T db pg_restore --list < "$RESTORE_FILE")" \
    || fail "pg_restore --list failed for $DUMP (corrupt or unsupported dump)"
[ -n "$(printf '%s' "$LISTING" | grep -v '^[[:space:]]*$' || true)" ] \
    || fail "pg_restore --list returned no entries for $DUMP"

# --- Scratch (non-destructive) restore ---------------------------------------

if [ -n "$SCRATCH_DB" ]; then
    wait_for_db
    docker compose exec -T db psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres \
        -c "DROP DATABASE IF EXISTS \"${SCRATCH_DB}\" WITH (FORCE);" \
        -c "CREATE DATABASE \"${SCRATCH_DB}\";" \
        >/dev/null
    docker compose exec -T db pg_restore \
        -U "$POSTGRES_USER" -d "$SCRATCH_DB" \
        --no-owner --role="$POSTGRES_USER" --exit-on-error \
        < "$RESTORE_FILE" || fail "pg_restore into scratch database $SCRATCH_DB failed"
    echo "RESTORE_SCRATCH_OK db=$SCRATCH_DB"
    exit 0
fi

# --- Live restore -------------------------------------------------------------

step() { echo "postgres-restore: $*"; }

step "stopping writers (rust, worker, browser)"
docker compose stop rust worker browser || fail "failed to stop rust/worker/browser"

step "restoring $DUMP into $POSTGRES_DB (--clean --if-exists)"
if ! docker compose exec -T db pg_restore \
        -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
        --clean --if-exists --no-owner --role="$POSTGRES_USER" \
        < "$RESTORE_FILE"; then
    echo "postgres-restore: pg_restore failed; writers are stopped. Recover with 'make up' and re-run after fixing the dump." >&2
    exit 1
fi

step "applying pending migrations (pulsegrid-rust migrate)"
docker compose run --rm rust /app/pulsegrid-rust migrate \
    || fail "pulsegrid-rust migrate failed after restore; recover with 'make up'"

step "starting stack and restarting nginx"
docker compose up -d || fail "docker compose up -d failed after restore"
docker compose restart nginx || fail "docker compose restart nginx failed after restore"

step "waiting for /api/ready"
command -v curl >/dev/null 2>&1 || fail "curl required to poll /api/ready"
READY_OK=0
attempt=0
while [ $attempt -lt 60 ]; do
    BODY="$(curl -s --max-time 5 "http://127.0.0.1:${NGINX_PORT:-80}/api/ready" 2>/dev/null || true)"
    if printf '%s' "$BODY" | python3 -c 'import json,sys; d=json.load(sys.stdin); sys.exit(0 if d.get("components",{}).get("database")=="up" else 1)' 2>/dev/null; then
        READY_OK=1
        break
    fi
    attempt=$((attempt + 1))
    sleep 2
done
[ "$READY_OK" = "1" ] || fail "/api/ready did not report database=up within ~120s"

echo "RESTORE_OK db=$POSTGRES_DB"
