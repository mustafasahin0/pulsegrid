"""PulseGrid FastAPI application entrypoint.

Exposes the /api/v1 REST API, the /api/ws realtime WebSocket stream and
/api/health, /api/ready /api/metrics ops endpoints.
"""
import logging
from contextlib import asynccontextmanager

import redis.asyncio as aioredis
from fastapi import FastAPI, Header, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text

from app.api.v1 import api_router
from app.api.ws import router as ws_router
from app.core.accesslog import install_credential_log_filters
from app.core.config import PRODUCTION_ENVIRONMENTS, settings
from app.core.database import engine
from app.core.logging_config import RequestIdMiddleware, configure_logging
from app.core.ratelimit import RateLimitMiddleware
from app.core.security import metrics_token_configured, verify_metrics_token
from app.core.self_metrics import set_ready_component
from app.seed import seed_demo_data

logger = logging.getLogger("pulsegrid.api")

# Issue #79: keep URL-borne credentials (WS handshakes, ping/ingest tokens)
# out of uvicorn's access/error logs. Installed at import time — uvicorn
# configures logging before importing the app, and dictConfig does not
# clear logger filters.
install_credential_log_filters()
# Structured logging (LOG_FORMAT text|json). Idempotent: called again in
# lifespan so a uvicorn dictConfig reset cannot leave the process
# unconfigured; replaces the root handler set but leaves uvicorn.* handlers.
configure_logging("backend")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure tables exist and seed the demo tenant when the DB is empty.
    from app.core.database import init_db

    configure_logging("backend")
    await init_db()
    if settings.seed_demo_data:
        try:
            await seed_demo_data()
        except Exception:  # noqa: BLE001 — seeding must not block startup
            logger.exception("demo seeding failed")
    yield
    await engine.dispose()


def _docs_config(environment: str) -> dict[str, str | None]:
    """FastAPI docs kwargs for ``environment`` (issue #419).

    Interactive docs and the OpenAPI schema publish the full API surface
    unauthenticated, so they are disabled (404) in production/prod and
    served in development/test. Passing ``None`` removes the routes.
    """
    if environment.strip().lower() in PRODUCTION_ENVIRONMENTS:
        return {"docs_url": None, "redoc_url": None, "openapi_url": None}
    return {}


app = FastAPI(
    title="PulseGrid API",
    version="0.2.0",
    description="Multi-tenant uptime, synthetic monitoring & incident management",
    lifespan=lifespan,
    **_docs_config(settings.environment),
)

# Rate limiting for /api/v1/auth/* (V2.4). Registered BEFORE CORS so CORS
# stays the outermost middleware and 429 responses still carry CORS headers.
# Redis-backed fixed-window counters; fails open when Redis is unavailable.
app.add_middleware(RateLimitMiddleware)

# CORS origins come from settings (CORS_ORIGINS env var, comma-separated);
# the default is a restrictive local-dev origin. Credentials are only
# enabled when origins are explicit — a wildcard origin must never be
# combined with credentials (Settings also rejects "*" outside dev).
_cors_origin_is_wildcard = "*" in settings.cors_origin_list
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=not _cors_origin_is_wildcard,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Registered AFTER CORS so it is innermost: CORS stays outermost and 429
# responses still carry CORS headers, while every request (including
# rate-limited ones) gets a request id for log correlation.
app.add_middleware(RequestIdMiddleware)

app.include_router(api_router, prefix="/api/v1")
# Realtime WebSocket stream — absolute path /api/ws, no versioned prefix.
app.include_router(ws_router)


@app.get("/api/health", tags=["ops"])
async def health() -> dict:
    """Liveness probe — process is up."""
    return {"status": "ok", "service": "pulsegrid-backend", "version": "0.2.0"}


@app.get("/api/ready", tags=["ops"])
async def ready() -> Response:
    """Readiness probe — database and Redis reachable."""
    import json

    components = {"database": "down", "redis": "down"}

    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        components["database"] = "up"
    except Exception:  # noqa: BLE001
        logger.exception("readiness: database check failed")

    try:
        client = aioredis.from_url(
            settings.redis_url, socket_connect_timeout=2, socket_timeout=2
        )
        try:
            await client.ping()
            components["redis"] = "up"
        finally:
            await client.aclose()
    except Exception:  # noqa: BLE001
        logger.warning("readiness: redis check failed")

    # Self-metrics: the alertable signal for an external scraper (the HTTP
    # status stays 200 whenever the database is up, by contract).
    set_ready_component("database", components["database"] == "up")
    set_ready_component("redis", components["redis"] == "up")

    status_code = 200 if components["database"] == "up" else 503
    payload = {
        "status": "ready" if status_code == 200 else "not-ready",
        "components": components,
    }
    return Response(
        content=json.dumps(payload),
        status_code=status_code,
        media_type="application/json",
    )


@app.get("/api/metrics", tags=["ops"])
async def metrics(authorization: str | None = Header(default=None)) -> Response:
    """Prometheus scrape endpoint — requires ``METRICS_TOKEN`` (issue #94).

    nginx proxies every ``/api/`` path and the backend port is published on
    loopback, so an unguarded handler here was reachable anonymously from
    both entry points and leaked the default collector series (GC counters
    and ``python_info``'s implementation/version — fingerprinting and
    capacity-probing material).

    The guard lives in the handler rather than in the proxy so a request is
    checked no matter how it arrived. Unconfigured fails closed (403): an
    empty ``METRICS_TOKEN`` disables the endpoint instead of opening it.
    """
    if not metrics_token_configured():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Metrics endpoint is disabled: METRICS_TOKEN is not configured",
        )
    if not verify_metrics_token(authorization):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
