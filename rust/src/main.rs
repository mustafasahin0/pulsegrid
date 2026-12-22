//! Phase 0 health/ready stub for the Rust backend.
//!
//! No routes have migrated yet: the service answers only `/api/health`
//! and `/api/ready` with the same shapes as `backend/app/main.py` so
//! the parity harness can diff the two stacks. It is deliberately not
//! routed from nginx (see `docker-compose.yml`).

use axum::{routing::get, Json, Router};
use pulsegrid_rust::config::Config;
use serde_json::json;
use std::net::SocketAddr;
use tracing_subscriber::EnvFilter;

#[tokio::main]
async fn main() {
    tracing_subscriber::fmt()
        .with_env_filter(
            EnvFilter::try_from_default_env().unwrap_or_else(|_| EnvFilter::new("info")),
        )
        .init();

    let config = Config::from_env();
    let bind: SocketAddr = config.bind;
    tracing::info!(%bind, api_prefixes = ?config.api_prefixes, "rust backend stub listening");

    let app = Router::new()
        .route("/api/health", get(health))
        .route("/api/ready", get(ready));

    let listener = tokio::net::TcpListener::bind(bind)
        .await
        .unwrap_or_else(|e| panic!("failed to bind {bind}: {e}"));
    axum::serve(listener, app)
        .await
        .unwrap_or_else(|e| panic!("server error: {e}"));
}

async fn health() -> Json<serde_json::Value> {
    Json(json!({
        "status": "ok",
        "service": "pulsegrid-rust",
        "version": "0.0.0-phase0",
    }))
}

async fn ready() -> (axum::http::StatusCode, Json<serde_json::Value>) {
    // Phase 0 has no database/redis wiring; report the same shape as
    // the Python service but not-ready. The parity harness treats this
    // as an expected difference until the first migrated route lands.
    (
        axum::http::StatusCode::SERVICE_UNAVAILABLE,
        Json(json!({
            "status": "not-ready",
            "components": { "database": "down", "redis": "down" },
        })),
    )
}
