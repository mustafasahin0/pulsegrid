# Runtime Lifecycle, Middleware & Worker Context

## Backend startup (`backend/src/main.rs`)

- **Credential log filters**: the Rust backend redacts URL-borne tokens via `backend/app/core/accesslog.py`-equivalent handling in `core::logging` (see `logging_config`-era Python parity notes); never log raw token paths.
- **Startup**:
  1. `pulsegrid-rust migrate` applies the embedded sqlx migrations separately (Compose / `make up` runs it before `up -d`); the server itself never runs DDL.
  2. `connect_pool` opens the Postgres pool (degraded boot with `None` if unavailable, reported by `/api/ready`).
  3. If `config.seed_demo_data` (`SEED_DEMO_DATA=true`) and a pool exists, runs `core::seed::seed_demo_data` — the Rust port of the former Python lifespan seed. It refuses production-like environments (`Config::is_production_like`), skips when any organization already exists, seeds in one transaction, and errors are logged and do not block startup.
  4. Serves via `axum::serve` with the `app.rs` router/middleware stack.
- **Middleware order (critical)**:
  - `RateLimitMiddleware` is registered **before** `CORSMiddleware` so `CORSMiddleware` wraps it as the outermost middleware and `429` responses still carry CORS headers.
  - Wildcard CORS (`*`) is never combined with `allow_credentials=True`.
- **Mounted prefixes**:
  - `/api/v1` — All REST routers from `backend/app/api/v1/__init__.py`.
  - `/api/ws` — Realtime WebSocket stream (`backend/app/api/ws.py`, no `/v1` prefix).
  - `/api/health` — Liveness probe (`200 ok`).
  - `/api/ready` — Readiness probe checking PostgreSQL (`503` if DB down) and Redis (reported in `components.redis`; app fails open if Redis is down).
  - `/api/metrics` — Prometheus metrics (protected by `verify_metrics_token` when configured).

## Background Worker (`backend/app/worker.py`)

- Runs as a separate `worker` container sharing the same backend image, database, and Redis.
- Responsible for:
  - Polling due monitors (pushed down to SQL — never load all monitors into memory).
  - Executing HTTP/TCP/DNS/synthetic checks through `app/core/ssrf.py`.
  - Opening/resolving incidents, enforcing maintenance windows and dependency escalation holds.
  - Dispatching alert channels, webhooks, escalations, scheduled reports, and remediation actions.
  - Redacting URLs and credentials in worker logs via `app/core/redact.py`.

## Frontend Runtime (`frontend/`)

- Next.js App Router served behind Nginx.
- Authenticated dashboard lives under `frontend/src/app/dashboard/*`; public pages live under `login/`, `register/`, `invite/`, `status/`, and `d/`.
- Auth state and token refresh are coordinated via `frontend/src/lib/session-bootstrap.ts` and `frontend/src/lib/session-sync.ts` (including cross-tab synchronization).
