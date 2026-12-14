# Runtime Lifecycle, Middleware & Worker Context

## FastAPI Application (`backend/app/main.py`)

- **Log filters at import time**: `install_credential_log_filters()` runs at module import so uvicorn access/error logs never leak URL-borne tokens (WebSocket handshakes, ping/ingest tokens).
- **Lifespan startup**:
  1. Calls `await init_db()` (runs `Base.metadata.create_all` — this is why Alembic migrations MUST run before container startup).
  2. If `settings.seed_demo_data` is enabled, runs `await seed_demo_data()` (errors are logged and do not block startup).
  3. On shutdown, disposes the SQLAlchemy async `engine`.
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
