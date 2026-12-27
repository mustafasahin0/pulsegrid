# Postgres backup and restore runbook

This runbook covers backing up and restoring the PulseGrid PostgreSQL
database with `scripts/postgres-backup.sh`, `scripts/postgres-restore.sh`,
and `scripts/postgres-restore-drill.sh`. Backups are taken with
`pg_dump` **inside** the `db` container over the local Unix socket — no
host Postgres client, no published `db` port, and no password in any
command line. The scripts never read or print `.env`; Compose
interpolation handles credentials.

> **Dumps are secrets.** A dump contains every tenant's data, including
> hashed passwords and tokens. Treat dump files exactly like `.env`:
> mode `0600`, gitignored, stored in a restricted directory, encrypted
> and copied offsite for any non-local deployment.

## 1. What is backed up (and what is not)

| Data | Backed up? | Notes |
| --- | --- | --- |
| PostgreSQL database (all tenants, monitors, incidents, settings) | **Yes** | `pg_dump --format=custom --compress=6` of `POSTGRES_DB` |
| Redis | No | Cache / rate limiter / pub-sub with `appendonly yes`; the Rust service fails open without it. Redis is ephemeral by design. |
| Configuration (`.env`) | No — back it up separately | Never commit `.env`. Store a copy in your secret manager / offline. A restored database is useless without the matching `SECRET_KEY` and `DATABASE_URL`. |
| `nginx`, `frontend`, `rust`, `worker` images | No | Stateless images, rebuilt from source. |

## 2. Prerequisites

- Docker Compose v2 and a running stack (`make up` once).
- `openssl` on the host, only if you enable encryption.
- If you use encryption: a passphrase stored in your operator secret
  manager (not in `.env`, not in git). See §7.

Environment knobs (documented in `.env.example`, read by the scripts only):

```bash
BACKUP_DIR=./backups            # dump destination (created by the script)
BACKUP_RETENTION_DAYS=7         # rotation threshold; 0 disables rotation
BACKUP_ENCRYPTION_PASSPHRASE=   # empty = unencrypted dumps
```

## 3. Scheduling backups

Run `make backup` on a schedule. Example daily cron (adjust the
passphrase source to your secret manager):

```cron
0 2 * * * cd /path/to/pulsegrid && BACKUP_ENCRYPTION_PASSPHRASE="$(vault kv get -field=backup_passphrase secret/pulsegrid)" make backup >> ./backups/backup.log 2>&1
```

- Keep `BACKUP_RETENTION_DAYS` at **at least 7**; 14 is recommended for
  production. Rotation runs only after a successful, verified backup and
  only deletes files matching the backup naming pattern.
- Copy offsite **after** seeing a `BACKUP_OK` line, and verify the remote
  copy's checksum:

  ```bash
  rsync -a --partial backups/ user@backup-host:/var/backups/pulsegrid/
  ssh user@backup-host 'cd /var/backups/pulsegrid && sha256sum -c *.sha256'
  ```

  (Use `shasum -a 256 -c` on macOS hosts.)

## 4. Pre-deploy backup

Run `make backup` **immediately before every `make up` / `make deploy`**
and keep the printed dump path in the deploy note:

```bash
make backup        # note the BACKUP_OK path=... line
make up
```

`make up` is deliberately **not** wired to back up automatically: a
pre-deploy backup must be taken against the currently running stack, and
operators need a deliberate, named artifact they can restore from.

## 5. Manual restore

Always rehearse first into a scratch database (non-destructive, no
confirmation needed):

```bash
bash scripts/postgres-restore.sh --dump ./backups/pulsegrid-pulsegrid-<timestamp>.dump \
    --scratch-db pulsegrid_restore_drill
# expect: RESTORE_SCRATCH_OK db=pulsegrid_restore_drill
```

Then confirm the live restore explicitly. `CONFIRM_RESTORE=1` is an
environment variable, not a flag, so it cannot be pasted into a runbook
accidentally:

```bash
CONFIRM_RESTORE=1 make restore DUMP=./backups/pulsegrid-pulsegrid-<timestamp>.dump
# expect: RESTORE_OK db=pulsegrid
```

The live restore, in order:

1. Verifies the `.sha256` sidecar **before** touching anything (mismatch
   exits non-zero; a missing sidecar warns but proceeds).
2. Verifies the dump with `pg_restore --list`.
3. Stops `rust`, `worker`, and `browser` (the writers holding DB
   connections). `frontend`/`nginx` may 502 on `/api/*` during the window.
4. Runs `pg_restore --clean --if-exists` into the live database.
5. Runs `pulsegrid-rust migrate` (sqlx) — a dump may predate the current schema.
6. Runs `docker compose up -d` and `docker compose restart nginx`
   (nginx caches container IPs).
7. Polls `GET /api/ready` until `components.database == "up"`.

Expected downtime: a few minutes for typical database sizes. Do restores
off-peak. The restore never runs `down -v` and never auto-deletes
anything else.

## 6. Restore drill

Run `make restore-drill` monthly and after any compose or `db` image
change:

```bash
make restore-drill
# expect: DRILL_SENTINEL_OK count=1 then DRILL_RESULT=PASS
```

The drill starts its **own** isolated Compose project (`db` only, unique
container names), seeds a sentinel row, backs up with the real backup
script, restores into a scratch database, asserts the sentinel
round-tripped (count + exact marker), and tears everything down with
`down -v`.

**Limitation, stated plainly:** the drill proves DB-level round-trip
integrity only. The live restore path's `up -d` / `restart nginx` /
`/api/ready` tail is exercised by the checklist in §5 and by the stack
still booting cleanly in `bash scripts/e2e-smoke.sh`. The drill is not a
full-stack restore test.

## 7. Encryption and passphrase loss

Unencrypted dumps are still secrets — `0600`, gitignored, offsite only in
a restricted location. With `BACKUP_ENCRYPTION_PASSPHRASE` set, dumps are
AES-256-CBC (`openssl enc`, PBKDF2) and named `*.dump.enc`; the plaintext
is removed immediately after encryption.

If the passphrase is lost, an encrypted dump is **unrecoverable**. Keep
an escrow copy of the passphrase offline and test it periodically. Never
store the passphrase next to the dumps.

## 8. PITR (point-in-time recovery) — follow-up, not enabled

This milestone does not enable WAL archiving: the `db` service runs
stock `postgres:16-alpine` defaults. A future PITR PR needs, at minimum:

```yaml
# docker-compose.yml db service
command: postgres -c wal_level=replica -c archive_mode=on \
  -c archive_command='... ship WAL segment to archive destination ...'
```

plus `pg_basebackup` base backups, WAL retention, and a restore-to-time
drill. That is a compose change with its own PR and its own tested
drill; do not enable it ad hoc.

## 9. Failure recovery

- **Checksum / `pg_restore --list` failure:** the dump is corrupt or was
  tampered with. Do not restore it. Re-take the backup or use an older
  dump (verify its `.sha256` first).
- **Restore failed mid-way:** the writers are stopped and the database
  may be partially restored. Bring the stack back with `make up`, then
  rehearse with `--scratch-db` and re-run the live restore once the dump
  is fixed.
- **Never stamp the schema as migrated over unapplied migrations.**
  Restore first, then `pulsegrid-rust migrate` (the restore script does
  this). The Rust server never runs DDL at startup, so a restored dump
  behind the current `backend/migrations/` baseline is caught by the
  migrate step, not by a startup collision.
