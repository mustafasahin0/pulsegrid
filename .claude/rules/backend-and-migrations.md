# Backend & SQLx Migration Rules

The backend is Rust (Axum + SQLx/Postgres + Redis) in `backend/src/`. The
Python/FastAPI implementation has been fully replaced; do not reference
`backend/app/`, Alembic, `pytest`, or `ruff` anywhere in new work.

## Axum & SQLx Patterns (`backend/src/`)

- **Handlers**: Axum handlers in `backend/src/api/*.rs` take
  `CurrentMembership` (the org-scoped auth extractor in `api/deps.rs`) plus
  `State<Arc<AppState>>`; register routes in `backend/src/app.rs` (both
  trailing-slash variants) and OpenAPI paths/schemas in
  `backend/src/openapi.rs` (the `openapi_covers_all_handlers` test pins
  path/schema counts — update them when adding handlers).
- **Transactions**: Use `api::auth_common::begin(pool)`; never leave a
  transaction in a failed state — commit or roll back before returning an
  error. `record_audit` stages on the transaction executor.
- **Push work to SQL**: Avoid loading unbounded tables into Rust memory for
  counts, aggregations, due-check scans, or pagination. Use SQL aggregates,
  `LIMIT`/`OFFSET`, and indexed filters (e.g. the `ai_runs` org index).
- **Idempotency & concurrency**: Guard check-worker transitions, quota
  updates, heartbeat pings, and incident state changes against race
  conditions (unique constraints, atomic SQL updates, transactional
  reservations). The worker lives in `backend/src/worker/`.
- **Redis fail-open**: Tests run against a dead-port Redis, and production
  must degrade gracefully if Redis is briefly unavailable. Rate limiters
  and caches must fail open rather than crashing requests.
- **Dialect**: All SQL is PostgreSQL. Integration tests use a real
  Postgres (`TEST_DATABASE_URL`; per-binary databases in
  `backend/tests/`). Never interpolate user input into SQL — use
  parameterized `sqlx::query` / `query_as` binds.
- **No DDL at startup**: The server never runs migrations or `create_all`
  equivalents. Schema changes ship as SQLx migrations applied before
  containers start (see below).

## SQLx Migrations (`backend/migrations/`)

Every schema change MUST follow these rules:

1. **Additive only**: Add new tables, nullable columns, or columns with
   safe server defaults. Do not drop/rename live columns or tables in
   place without a multi-step rollout.
2. **Single head**: Files are timestamped (`<YYYYMMDDHHMMSS>_<slug>.sql`)
   and apply in filename order. Chain after the current head on
   `origin/main`; if another PR merged a migration while your branch was
   open, add a newer timestamp so exactly one head remains. There is no
   `down_revision`/`downgrade()` — SQLx migrations are forward-only;
   revert by an explicit follow-up migration (e.g. dropping the new
   tables) only when the data is safe to lose.
3. **Adoption**: `core::migrations::apply_migrations` adopts databases at
   the frozen Alembic head (0081) by recording the baseline migration as
   applied without running its DDL, then applies newer migrations.
   Databases at any other Alembic revision are refused.
4. **Deploy order**: Migrations run via
   `docker compose run --rm rust /app/pulsegrid-rust migrate` **before**
   `up -d` (`make up` / `scripts/e2e-smoke.sh` enforce this).
5. **Validate on Postgres**: Verify new migrations with
   `scripts/e2e-smoke.sh` (which runs the migrate subcommand against
   PostgreSQL) and `backend/tests/migration_adoption.rs`.

## Linting & Testing

- Run before pushing (mirrored by CI):
  - `cd backend && cargo fmt --check`
  - `cd backend && cargo clippy --locked --all-targets -- -D warnings`
  - `cd backend && cargo test --locked` (set `TEST_DATABASE_URL` to a real
    Postgres so integration tests actually run; without it they no-op)
