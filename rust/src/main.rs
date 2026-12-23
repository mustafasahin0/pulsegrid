//! PulseGrid Rust backend (Phase 1).
//!
//! Migrated routes: `/api/health`, `/api/ready`, `/api/metrics`,
//! `/api/v1/auth/me`, `/api/v1/auth/orgs`. Everything else stays on the
//! Python service until its phase lands. The router and middleware
//! stack live in `app.rs`; this binary only wires configuration,
//! logging, and the Postgres pool, then serves. The Rust service
//! never runs DDL and never seeds data.

use std::net::SocketAddr;
use std::sync::Arc;

use pulsegrid_rust::app::build_router;
use pulsegrid_rust::config::Config;
use pulsegrid_rust::core::database::connect_pool;
use pulsegrid_rust::core::logging::init_logging;
use pulsegrid_rust::state::AppState;

#[tokio::main]
async fn main() {
    let config = match Config::from_env() {
        Ok(config) => config,
        Err(message) => {
            eprintln!("invalid configuration: {message}");
            std::process::exit(1);
        }
    };
    init_logging(&config);
    let bind = config.bind;
    let pool = connect_pool(config.database_url.as_deref()).await;
    let state = Arc::new(AppState::new(config, pool));

    tracing::info!(%bind, "rust backend listening");

    let app = build_router(state);
    let listener = tokio::net::TcpListener::bind(bind)
        .await
        .unwrap_or_else(|e| panic!("failed to bind {bind}: {e}"));
    // `into_make_service_with_connect_info` supplies the peer address
    // the rate-limit middleware extracts; without it every
    // `/api/v1/auth*` request fails extraction.
    axum::serve(
        listener,
        app.into_make_service_with_connect_info::<SocketAddr>(),
    )
    .await
    .unwrap_or_else(|e| panic!("server error: {e}"));
}
