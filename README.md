# PulseGrid

Production-ready, multi-tenant SaaS **Uptime Monitoring, Synthetic Monitoring & Incident Management** platform.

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

## Roadmap

- **Milestone 1** — Scaffold & infrastructure (this repo) ✅
- **Milestone 2** — Backend core: auth, tenants, models, Alembic baseline
- **Milestone 3** — Synthetic monitor worker & check pipeline
- **Milestone 4** — Incident management, notifications, frontend dashboard