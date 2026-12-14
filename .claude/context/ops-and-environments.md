# Ops, Compose Topology & Environments

## Docker Compose Stack (`docker-compose.yml`)

Six services run on the Compose network:
1. `db` — PostgreSQL (persistent volume; target of `alembic upgrade head`).
2. `redis` — Redis (rate limiting, pub/sub, caching; backend fails open if unreachable).
3. `backend` — FastAPI API server (`backend/Dockerfile`).
4. `worker` — Background check & alerting worker (same image as `backend`).
5. `frontend` — Next.js production server (`frontend/Dockerfile`).
6. `nginx` — Reverse proxy (`nginx/Dockerfile`, `nginx/nginx.conf`) exposing HTTP to the host, routing `/api/*` to `backend`, `/` to `frontend`, and `/nginx/healthz` for health checks.

## Environment Comparison

| Environment | Database | Redis | Alembic | How It Runs |
| --- | --- | --- | --- | --- |
| **Backend unit tests** | In-memory SQLite (`tests/conftest.py`) | Dead port (must fail open) | Not run | `cd backend && pytest` |
| **Frontend tests/build** | N/A | N/A | N/A | `cd frontend && npm test && npm run build` |
| **Isolated live E2E** | Ephemeral Postgres container | Ephemeral Redis container | `alembic upgrade head` before `up -d` | `bash scripts/e2e-smoke.sh <slug> [pytest-args...]` |
| **Local dev / prod stack** | Persistent Postgres (`pulsegrid` project) | Persistent Redis | `make up` / `make migrate` | `make up` (never touched by agents) |

## Environment Variables

- `.env` is gitignored and holds local/secret values — **never read, print, or commit `.env`**.
- `.env.example` is tracked and is the canonical list of supported configuration keys. Any new setting added to `backend/app/core/config.py` must be documented in `.env.example` with a safe placeholder value.

## Makefile Targets (`Makefile`)

- `make up` / `make deploy` — Safe deploy order: `build` -> `run --rm backend alembic upgrade head` -> `up -d` -> `restart nginx`.
- `make migrate` — Applies pending Alembic migrations in a one-off container.
- `make test` / `make test-cov` — Runs pytest inside the running backend container.
- `make down` / `make clean` — Stops stack (`clean` also removes volumes — destructive).
