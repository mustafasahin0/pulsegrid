# PulseGrid

Production-ready, multi-tenant SaaS **Uptime Monitoring, Synthetic Monitoring & Incident Management** platform.

[![CI](https://github.com/mustafasahin0/pulsegrid/actions/workflows/ci.yml/badge.svg)](https://github.com/mustafasahin0/pulsegrid/actions/workflows/ci.yml)

## Features

**Monitoring**

- HTTP(S) checks with method, expected status and keyword assertions
- TCP port-connect checks and **TLS certificate expiry monitoring** with
  configurable warning thresholds (automatic warning incidents)
- Per-plan check intervals (60s free / 30s pro / 10s enterprise), latency
  tracking, uptime statistics and check history

**Realtime & incidents**

- Live dashboard updates over **WebSockets** (`/api/ws`, JWT-authenticated,
  Redis pub/sub fan-out)
- Automatic incident open/resolve on status changes, plus manual incidents
- Incident timelines with public/private updates and a public
  **status page** per organization (`/status/{slug}`)

**Team & access**

- Organization **invites** with 7-day tokens and owner/admin/member RBAC
- **API keys** (`pg_live_…`, SHA-256 hashed, shown once) accepted via the
  `X-API-Key` header alongside JWT auth
- Outbound **webhooks** with HMAC-SHA256 signatures and test delivery

**Alerting**

- **Alert channels**: Slack incoming webhooks and email (SMTP, with a
  log-only dev fallback) — dispatched on incident open/resolve from the
  worker, check-now and manual incident transitions

**Security & ops**

- **Rate limiting** on `/api/v1/auth/*` — Redis fixed-window counters,
  20 req/min per client IP (X-Forwarded-For aware), `429` + `Retry-After`,
  fails open when Redis is down
- Prometheus metrics (`/api/metrics`), health/readiness probes
- CI on every push/PR to `main`: ruff + pytest, frontend build, and
  `docker compose` validation/build — see [`.github/workflows/ci.yml`](.github/workflows/ci.yml)
- Security model & vulnerability reporting: [SECURITY.md](SECURITY.md)

## Architecture

```
                          ┌─────────────────────────────────────────────┐
                          │              Docker Compose                 │
                          │                                             │
 Internet :80 ──────────► │  ┌─────────┐   /api/*   ┌────────────────┐  │
                          │  │  nginx  ├──────────► │  backend       │  │
                          │  │ (proxy) │   /*       │  FastAPI :8000 │  │
                          │  └─────────┘──────────► ├────────────────┤  │
                          │        ▲                │  worker        │  │
                          │        │                │  (python -m    │  │
                          │        │                │   app.worker)  │  │
                          │  ┌─────┴───────┐        └───┬────────┬───┘  │
                          │  │  frontend   │            │        │      │
                          │  │  Next.js    │            ▼        ▼      │
                          │  │  :3000      │      ┌─────────┐ ┌───────┐ │
                          │  └─────────────┘      │ db      │ │ redis │ │
                          │                       │ Postgres│ │  7    │ │
                          │                       │ 16      │ │       │ │
                          │                       └─────────┘ └───────┘ │
                          └─────────────────────────────────────────────┘
```

| Component | Tech | Role |
|---|---|---|
| **db** | PostgreSQL 16 (alpine) | Multi-tenant relational store; healthchecked |
| **redis** | Redis 7 (alpine, AOF) | Queue/cache for check scheduling & incident events |
| **backend** | FastAPI, Python 3.12, async SQLAlchemy 2.0, Alembic | REST + WebSocket API on `:8000` |
| **worker** | Async synthetic monitor (`python -m app.worker`) | Executes HTTP/TCP/certificate checks on schedule |
| **frontend** | Next.js 15 (App Router, TypeScript, Tailwind, Recharts) | Dashboard UI on `:3000` |
| **nginx** | nginx 1.27 (alpine) | Single entrypoint on `:80` — `/api/*` → backend, `/*` → frontend; gzip + WebSocket upgrade |

### Monorepo layout

```
.
├── .github/workflows/
│   └── ci.yml          # CI: ruff + pytest, frontend build, compose build
├── backend/            # FastAPI app (app.main), worker (app.worker), Alembic
│   ├── Dockerfile
│   └── app/
├── frontend/           # Next.js 15 App Router app
│   ├── Dockerfile
│   └── ...
├── nginx/
│   └── nginx.conf      # Reverse proxy: routing, gzip, WebSocket support
├── docker-compose.yml
├── .env.example        # Copy to .env
├── Makefile
├── SECURITY.md         # Security model & vulnerability reporting
└── README.md
```

## Quickstart

Prerequisites: Docker ≥ 24 with Compose v2, GNU Make.

```bash
# 1. Configure environment
cp .env.example .env
#    Edit .env: set POSTGRES_PASSWORD and SECRET_KEY (openssl rand -hex 32)

# 2. Build & start everything
make up

# 3. Apply database migrations (once backend code exists — Milestone 2)
make migrate

# 4. Open the app
open http://localhost        # via nginx (all traffic)
open http://localhost:8000/docs   # FastAPI Swagger directly
```

## Make targets

| Target | Description |
|---|---|
| `make up` | Build (if needed) and start the full stack |
| `make down` | Stop and remove containers (volumes preserved) |
| `make build` | Rebuild all service images |
| `make logs` | Tail logs from all services |
| `make test` | Run backend tests inside the stack |
| `make migrate` | Apply pending Alembic migrations |
| `make ps` | Show service status |
| `make shell-backend` / `shell-db` / `shell-redis` | Open shells in containers |
| `make clean` | Stop the stack **and remove volumes** (destroys data) |

## Routing (nginx)

- `/api/*` → FastAPI backend (incl. WebSocket endpoints under `/api/ws/*` with extended timeouts)
- `/_next/webpack-hmr` → frontend dev-mode HMR websocket
- `/*` → Next.js frontend
- `/nginx/healthz` → nginx self-health endpoint used by the container healthcheck

## Security

See [SECURITY.md](SECURITY.md) for the full security model (auth/RBAC, API
keys, rate limiting, webhook signatures) and vulnerability reporting
instructions.

## CI/CD

Every push and pull request to `main` runs three jobs
([`.github/workflows/ci.yml`](.github/workflows/ci.yml)):

| Job | What it does |
|---|---|
| **backend** | Python 3.12 — `pip install -r backend/requirements.txt`, `ruff check`, `pytest` (in-memory SQLite, no services needed) |
| **frontend** | Node 20 — `npm ci`, `npm run build` |
| **docker** | `docker compose config` validation + full `docker compose build` |

## Roadmap

- **Milestone 1** — Scaffold & infrastructure ✅
- **Milestone 2** — Backend core: auth, tenants, models, Alembic baseline ✅
- **Milestone 3** — Synthetic monitor worker & check pipeline ✅
- **Milestone 4** — Incident management, notifications, frontend dashboard ✅
- **v2** — Outbound webhooks & realtime WebSocket dashboard ✅
- **v2.2** — SSL certificate expiry & TCP port checks ✅
- **v2.3** — Team invites, API keys & alerting channels ✅
- **v2.4** — CI/CD & production hardening: rate limiting, security docs ✅