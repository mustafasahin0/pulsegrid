# PulseGrid Architecture & Repo Map

PulseGrid is a multi-tenant uptime monitoring SaaS monorepo. All agents must place new code in the established locations and reuse existing core utilities rather than duplicating logic.

## Stack

- **Backend (`backend/`)**: FastAPI, SQLAlchemy (async), Alembic migrations, PostgreSQL, Redis, background check worker (`backend/app/worker.py`).
- **Frontend (`frontend/`)**: Next.js (App Router), TypeScript, Tailwind CSS, Node test runner (`node --test tests/`).
- **Reverse Proxy (`nginx/`)**: Nginx (`nginx/nginx.conf`) fronting `frontend` and `backend`.
- **Orchestration**: `docker-compose.yml` (`db`, `redis`, `backend`, `worker`, `frontend`, `nginx`), `Makefile`, `scripts/e2e-smoke.sh`.
- **CI**: `.github/workflows/ci.yml` (`Backend (ruff + pytest)`, `Frontend (build)`, `Docker compose (config + build)`, `Deployability (nginx + migrations + startup)`).

## Directory Map

| Path | Responsibility |
| --- | --- |
| `backend/app/main.py` | FastAPI app entrypoint, middleware, router mounting, health/ready endpoints |
| `backend/app/models/models.py` | SQLAlchemy ORM models (all tables & relationships) |
| `backend/app/schemas.py` | Pydantic request/response schemas |
| `backend/app/api/v1/*.py` | Domain REST routers (monitors, incidents, orgs, auth, status, analytics, config_as_code, etc.) |
| `backend/app/worker.py` | Background check runner, incident transitions, escalations, scheduled reports, remediation |
| `backend/app/core/` | Shared infrastructure & security utilities (see below) |
| `backend/alembic/versions/` | Linear chain of Alembic database migrations |
| `backend/tests/` | Pytest suite (in-memory SQLite via `tests/conftest.py`, dead-port Redis) |
| `frontend/src/app/` | Next.js App Router pages (`dashboard/*`, `login`, `register`, `invite`, `status`, `d`) |
| `frontend/src/components/` | Reusable UI components (`modal.tsx`, `badges.tsx`, `monitor-detail.tsx`, etc.) |
| `frontend/src/lib/types.ts` | TypeScript API contract types — must stay in sync with `backend/app/schemas.py` |
| `frontend/src/lib/api.ts` | Typed HTTP client, auth refresh, error handling |
| `frontend/tests/` | Node regression tests (`*.test.mjs`) for auth, session sync, URL safety, and UI state |
| `nginx/nginx.conf` | Proxy routing, security headers, `/nginx/healthz` |
| `scripts/e2e-smoke.sh` | Isolated Compose build, migration, startup, API smoke, in-container pytest, and log scan |

## Core Backend Utilities (`backend/app/core/`)

Always reuse these modules instead of rolling custom equivalents:

- `security.py` — JWT/token handling, password hashing, auth & RBAC dependencies.
- `ssrf.py` — Outbound URL/host/DNS/redirect validation against private/loopback/metadata IPs.
- `redact.py` — Masking credentials, tokens, headers, and URLs in API responses, audit metadata, and logs.
- `accesslog.py` — Suppressing sensitive token paths from access logs.
- `ratelimit.py` — Redis-backed rate limiting (must fail open if Redis is unavailable).
- `csv_sanitize.py` — Formula-injection neutralization for CSV exports.
- `database.py` — Async SQLAlchemy engine/session factory.
- `config.py` — Settings loaded from environment (`.env.example` is the tracked key contract).
- `sql_time.py` — Dialect-safe SQL timestamp helpers (PostgreSQL + SQLite test compatibility).
- `request_body.py`, `events.py`, `delivery.py`, `maintenance.py`, `recurrence.py`, `remediation.py`, `reports.py`, `routing.py` — Domain services and helpers.
