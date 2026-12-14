# Backend & Alembic Migration Rules

## FastAPI & SQLAlchemy Async Patterns

- **Session lifecycle**: Never leave a session in a failed/dirty state after catching an `IntegrityError` or DB exception — always `await db.rollback()` before continuing or returning an error.
- **Push work to SQL**: Avoid loading unbounded tables into Python memory for counts, aggregations, due-check scans, or pagination. Use SQL aggregates, `LIMIT`/`OFFSET`, and indexed filters.
- **Idempotency & concurrency**: Guard check-worker transitions, quota updates, heartbeat pings, and incident state changes against race conditions (use unique constraints, atomic SQL updates, or transactional reservations).
- **Redis fail-open**: Tests run against a dead-port Redis, and production must degrade gracefully if Redis is briefly unavailable. Rate limiters and caches must fail open rather than crashing requests.
- **Dialect compatibility**: Tests run on in-memory SQLite (`backend/tests/conftest.py`), while production/E2E runs on PostgreSQL. Use `backend/app/core/sql_time.py` and portable SQLAlchemy constructs where possible.

## Alembic Migrations (`backend/alembic/versions/`)

Every schema change MUST follow these rules:

1. **Additive only**: Add new tables, nullable columns, or columns with safe server defaults. Do not drop/rename live columns or tables in place without a multi-step rollout.
2. **Single head**: Always chain `down_revision` off the current head on `origin/main`. If another PR merged a migration while your branch was open, rechain your migration so `alembic heads` reports exactly one head.
3. **Working `downgrade()`**: Every migration must implement a clean, reversible `downgrade()`.
4. **No `create_all` collision**: The backend calls `Base.metadata.create_all` at startup. Migrations must run via `alembic upgrade head` **before** containers start (`make up` / `scripts/e2e-smoke.sh` enforce this). Never use `alembic stamp head` over unapplied column migrations.
5. **Validate on Postgres**: Because pytest runs on SQLite and skips the Alembic chain, always verify new migrations via `scripts/e2e-smoke.sh` (which runs `alembic upgrade head` against PostgreSQL).

## Linting & Coverage

- Config: `backend/ruff.toml` (`line-length = 100`, `target-version = "py312"`, rules `E4, E7, E9, F, W, I, UP, B`, ignoring `B008`).
- Run before pushing:
  - `cd backend && ruff check .`
  - `cd backend && ruff check --config ruff.toml ../tools`
  - `cd backend && pytest --cov=app --cov-report=term-missing --cov-fail-under=70`
