//! Ops endpoints: `GET /api/health`, `GET /api/ready`, `GET /api/metrics`.
//!
//! Ports `backend/app/main.py`. `/api/ready` is 200 iff the database
//! probe passes; Redis is fail-open and only reported in `components`.
//! `/api/metrics` is 403 when `METRICS_TOKEN` is unconfigured and 401
//! when the bearer token fails (with `WWW-Authenticate: Bearer`),
//! exactly as in Python.

use std::sync::Arc;

use axum::{
    extract::{Request, State},
    http::{header, StatusCode},
    response::{IntoResponse, Response},
    Json,
};
use serde::Serialize;
use utoipa::ToSchema;

use crate::core::database::database_up;
use crate::core::ratelimit::redis_up;
use crate::core::security::{metrics_token_configured, verify_metrics_token};
use crate::state::AppState;

#[derive(Debug, Serialize, ToSchema)]
pub struct HealthResponse {
    pub status: &'static str,
    pub service: &'static str,
    pub version: &'static str,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct Components {
    pub database: &'static str,
    pub redis: &'static str,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct ReadyResponse {
    pub status: &'static str,
    pub components: Components,
}

/// Prometheus exposition content type (`CONTENT_TYPE_LATEST`).
const CONTENT_TYPE_LATEST: &str = "text/plain; version=0.0.4; charset=utf-8";

#[utoipa::path(
    get,
    path = "/api/health",
    tag = "ops",
    responses((status = 200, description = "Service health", body = HealthResponse))
)]
pub async fn health() -> Json<HealthResponse> {
    Json(HealthResponse {
        status: "ok",
        service: "pulsegrid-rust",
        version: env!("CARGO_PKG_VERSION"),
    })
}

#[utoipa::path(
    get,
    path = "/api/ready",
    tag = "ops",
    responses(
        (status = 200, description = "Ready", body = ReadyResponse),
        (status = 503, description = "Database down", body = ReadyResponse)
    )
)]
pub async fn ready(State(state): State<Arc<AppState>>) -> (StatusCode, Json<ReadyResponse>) {
    let database = database_up(state.pool.as_ref()).await;
    let redis = redis_up(state.config.redis_url.as_deref()).await;
    state.ready.record(database, redis);
    let body = ReadyResponse {
        status: if database { "ready" } else { "not-ready" },
        components: Components {
            database: if database { "up" } else { "down" },
            redis: if redis { "up" } else { "down" },
        },
    };
    (
        if database {
            StatusCode::OK
        } else {
            StatusCode::SERVICE_UNAVAILABLE
        },
        Json(body),
    )
}

#[utoipa::path(
    get,
    path = "/api/metrics",
    tag = "ops",
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
    responses(
        (status = 200, description = "Prometheus exposition"),
        (status = 401, description = "Missing or invalid token"),
        (status = 403, description = "Metrics token not configured")
    )
)]
pub async fn metrics(State(state): State<Arc<AppState>>, request: Request) -> Response {
    let configured = state.config.metrics_token.as_deref();
    if !metrics_token_configured(configured) {
        return (
            StatusCode::FORBIDDEN,
            Json(serde_json::json!({
                "detail": "Metrics endpoint is disabled: METRICS_TOKEN is not configured"
            })),
        )
            .into_response();
    }
    let authorization = request
        .headers()
        .get(header::AUTHORIZATION)
        .and_then(|v| v.to_str().ok());
    if !verify_metrics_token(configured, authorization) {
        let mut resp = (
            StatusCode::UNAUTHORIZED,
            Json(serde_json::json!({ "detail": "Could not validate credentials" })),
        )
            .into_response();
        resp.headers_mut().insert(
            header::WWW_AUTHENTICATE,
            header::HeaderValue::from_static("Bearer"),
        );
        return resp;
    }
    let (database, redis) = state.ready.snapshot();
    let body = format!(
        "# HELP pulsegrid_up Whether the backend process is running.\n\
         # TYPE pulsegrid_up gauge\n\
         pulsegrid_up 1.0\n\
         # HELP pulsegrid_ready_component_up Last /api/ready probe outcome per component.\n\
         # TYPE pulsegrid_ready_component_up gauge\n\
         pulsegrid_ready_component_up{{component=\"database\"}} {}\n\
         pulsegrid_ready_component_up{{component=\"redis\"}} {}\n",
        if database { "1.0" } else { "0.0" },
        if redis { "1.0" } else { "0.0" },
    );
    let mut resp = Response::new(axum::body::Body::from(body));
    resp.headers_mut().insert(
        header::CONTENT_TYPE,
        header::HeaderValue::from_static(CONTENT_TYPE_LATEST),
    );
    resp
}
