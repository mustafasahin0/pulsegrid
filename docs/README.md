# PulseGrid API documentation

## `openapi.json`

The checked-in OpenAPI 3.0 specification for the PulseGrid Rust backend.
It is generated from the utoipa annotations in `backend/src/api/` via the
`pulsegrid-rust openapi` subcommand — never hand-edit it.

Regenerate after changing API routes, request/response schemas, or auth
behavior:

```bash
bash scripts/generate-sdks.sh
```

The Rust export sorts object keys, uses stable indentation, and
de-duplicates `operationId`s deterministically (see
`backend/src/openapi.rs`), so two consecutive runs are byte-identical. The
TypeScript and Python SDKs under `sdk/` are generated from this file by
`scripts/generate-sdks.sh`; CI runs
`bash scripts/generate-sdks.sh --check` to fail if `docs/openapi.json` or
either SDK has drifted from the Rust backend.

## Operations runbooks

- [Postgres backup and restore](ops/postgres-backup-restore.md) — `pg_dump`
  backups, checksum-verified restores, the isolated restore drill, and
  PITR follow-up notes.
