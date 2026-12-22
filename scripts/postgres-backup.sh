#!/usr/bin/env bash
# PulseGrid Postgres backup: pg_dump (custom format) taken INSIDE the db
# container over the local Unix socket, copied to a host directory, verified
# with pg_restore --list, checksummed, optionally encrypted, and rotated.
#
# Usage (from the repository root, with the stack's db container running):
#   bash scripts/postgres-backup.sh
#
# Environment (no secrets are taken on the command line; the script never
# reads or prints .env — Compose interpolation handles credentials, and
# pg_dump runs inside the container as the superuser over the local socket):
#   BACKUP_DIR                 host directory for dumps (default: ./backups)
#   BACKUP_NAME_PREFIX         filename prefix (default: pulsegrid)
#   BACKUP_RETENTION_DAYS      rotate dumps older than N days; 0 disables
#                              (default: 7)
#   BACKUP_ENCRYPTION_PASSPHRASE  non-empty enables openssl AES-256-CBC
#                              encryption of the dump (default: empty)
#   POSTGRES_USER / POSTGRES_DB  dump owner/database (default: pulsegrid)
#   COMPOSE_PROJECT_NAME       honored via `docker compose` as usual.
#
# Output contract: one summary line
#   BACKUP_OK path=<path> bytes=<n> entries=<n> sha256=<first16>...
# on success. Dumps contain every tenant's data (including hashed tokens) —
# treat them as secrets: files are mode 0600 and gitignored.

set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-./backups}"
BACKUP_NAME_PREFIX="${BACKUP_NAME_PREFIX:-pulsegrid}"
BACKUP_RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-7}"
POSTGRES_USER="${POSTGRES_USER:-pulsegrid}"
POSTGRES_DB="${POSTGRES_DB:-pulsegrid}"

fail() {
    echo "postgres-backup: $*" >&2
    exit 1
}

# --- Preflight ---------------------------------------------------------------

command -v docker >/dev/null 2>&1 || fail "docker not found on PATH"
docker compose version >/dev/null 2>&1 || fail "docker compose v2 is required"

DB_CONTAINER="$(docker compose ps -q db 2>/dev/null || true)"
[ -n "$DB_CONTAINER" ] || fail "db container not running (start the stack with 'make up' first)"
RUNNING="$(docker inspect -f '{{.State.Running}}' "$DB_CONTAINER" 2>/dev/null || echo false)"
[ "$RUNNING" = "true" ] || fail "db container $DB_CONTAINER is not running"

case "$BACKUP_RETENTION_DAYS" in
    ''|*[!0-9]*) fail "BACKUP_RETENTION_DAYS must be a non-negative integer (got '$BACKUP_RETENTION_DAYS')" ;;
esac

mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR" 2>/dev/null || true

# --- Dump inside the container, then copy out --------------------------------

TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
NAME="${BACKUP_NAME_PREFIX}-${POSTGRES_DB}-${TIMESTAMP}.dump"
TARGET="${BACKUP_DIR}/${NAME}"
CONTAINER_TMP="/tmp/${NAME}"

# pg_dump writes inside the db container; compose cp moves it to the host
# without piping the dump through the shell and without mounting a host
# directory into the db service.
docker compose exec -T db pg_dump \
    -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
    --format=custom --compress=6 \
    --file="$CONTAINER_TMP"
docker compose cp "db:${CONTAINER_TMP}" "$TARGET"
docker compose exec -T db rm -f "$CONTAINER_TMP"

# --- Verify the dump is a readable custom-format archive ---------------------

# Pipe the host file into pg_restore --list inside the container (the host
# may have no pg_restore installed). Print only the entry count.
LISTING="$(docker compose exec -T db pg_restore --list < "$TARGET")"
ENTRIES="$(printf '%s' "$LISTING" | grep -cve '^[[:space:]]*$' || true)"
[ "$ENTRIES" -gt 0 ] || fail "pg_restore --list returned no entries for $TARGET"

# --- Optional encryption (passphrase from environment only) -------------------

FINAL="$TARGET"
if [ -n "${BACKUP_ENCRYPTION_PASSPHRASE:-}" ]; then
    command -v openssl >/dev/null 2>&1 || fail "openssl required for encrypted backups"
    ENC="${TARGET}.enc"
    openssl enc -aes-256-cbc -salt -pbkdf2 \
        -pass env:BACKUP_ENCRYPTION_PASSPHRASE \
        -in "$TARGET" -out "$ENC"
    chmod 600 "$ENC"
    # Remove the plaintext dump; shred when available, plain rm otherwise.
    if command -v shred >/dev/null 2>&1; then
        shred -u "$TARGET" 2>/dev/null || rm -f "$TARGET"
    else
        rm -f "$TARGET"
    fi
    FINAL="$ENC"
fi

chmod 600 "$FINAL"

# --- Checksum sidecar --------------------------------------------------------

sha256_file() {
    if command -v sha256sum >/dev/null 2>&1; then
        sha256sum "$1" | awk '{print $1}'
    elif command -v shasum >/dev/null 2>&1; then
        shasum -a 256 "$1" | awk '{print $1}'
    else
        fail "neither sha256sum nor shasum found on PATH"
    fi
}

HASH="$(sha256_file "$FINAL")"
printf '%s  %s\n' "$HASH" "$(basename "$FINAL")" > "${FINAL}.sha256"
chmod 600 "${FINAL}.sha256"

# --- Rotation (only after a successful, verified backup) ---------------------

if [ "$BACKUP_RETENTION_DAYS" -gt 0 ]; then
    find "$BACKUP_DIR" -maxdepth 1 -type f \
        \( -name "${BACKUP_NAME_PREFIX}-${POSTGRES_DB}-*.dump" \
           -o -name "${BACKUP_NAME_PREFIX}-${POSTGRES_DB}-*.dump.enc" \
           -o -name "${BACKUP_NAME_PREFIX}-${POSTGRES_DB}-*.dump.sha256" \
           -o -name "${BACKUP_NAME_PREFIX}-${POSTGRES_DB}-*.dump.enc.sha256" \) \
        -mtime +"$BACKUP_RETENTION_DAYS" -print -delete \
        || true
fi

BYTES="$(wc -c < "$FINAL" | tr -d '[:space:]')"
echo "BACKUP_OK path=$FINAL bytes=$BYTES entries=$ENTRIES sha256=${HASH:0:16}..."
