# PulseGrid API documentation

## `openapi.json`

The checked-in OpenAPI 3.0 specification for the PulseGrid backend. It is
generated from the running FastAPI application — never hand-edit it.

Regenerate after changing API routes, request/response schemas, or auth
behavior:

```bash
backend/.venv/bin/python3.15 tools/export_openapi.py
```

The export tool pins `PYTHONHASHSEED=0` internally (some `operationId`s are
derived from set iteration, so the output is otherwise not reproducible) and
deduplicates `operationId`s deterministically, so two consecutive runs are
byte-identical. The TypeScript and Python SDKs under `sdk/` are generated
from this file by `scripts/generate-sdks.sh`; CI runs
`bash scripts/generate-sdks.sh --check` to fail if `docs/openapi.json` or
either SDK has drifted from the backend.

## Operations runbooks

- [Postgres backup and restore](ops/postgres-backup-restore.md) — `pg_dump`
  backups, checksum-verified restores, the isolated restore drill, and
  PITR follow-up notes.
