//! PulseGrid Rust backend.
//!
//! The router and middleware stack live in `app.rs`; this binary only
//! wires configuration, logging, and the Postgres pool, then serves.
//! The server never runs DDL: schema changes are applied beforehand by
//! the `migrate` subcommand (`sqlx::migrate!` over the embedded
//! `backend/migrations/` baseline), run by Compose and `make up`
//! before the stack starts — the same safe order Alembic used until
//! Phase 9a froze it at head 0081. The only startup write is the
//! optional demo seed (`SEED_DEMO_DATA`), which is flag-gated,
//! production-guarded, idempotent, and non-blocking.

use std::net::SocketAddr;
use std::sync::Arc;

use pulsegrid_rust::app::build_router;
use pulsegrid_rust::config::{normalize_database_url, Config};
use pulsegrid_rust::core::database::connect_pool;
use pulsegrid_rust::core::logging::init_logging;
use pulsegrid_rust::state::AppState;

#[tokio::main]
async fn main() {
    // `pulsegrid-rust migrate` applies the embedded sqlx migrations and
    // exits; anything else serves HTTP. Compose runs this as a one-off
    // container before `up -d` so startup can never collide with DDL.
    if std::env::args().nth(1).as_deref() == Some("migrate") {
        std::process::exit(run_migrations().await);
    }
    // `pulsegrid-rust openapi` prints the deterministic utoipa
    // document (`docs/openapi.json` source of truth since Phase 9b)
    // and exits; scripts/generate-sdks.sh captures it on stdout.
    // No database, config, or network access needed.
    if std::env::args().nth(1).as_deref() == Some("openapi") {
        print!("{}", pulsegrid_rust::openapi::export_openapi_json());
        return;
    }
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
    // Demo tenant seed (port of the Python lifespan seed): only when
    // SEED_DEMO_DATA is set and a pool exists. Seeding errors are
    // logged and never block startup, mirroring the Python try/except.
    if config.seed_demo_data {
        if let Some(pool) = &pool {
            if let Err(error) = pulsegrid_rust::core::seed::seed_demo_data(pool, &config).await {
                tracing::warn!(error = %error, "demo seeding failed; continuing startup");
            }
        }
    }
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

/// Apply the embedded sqlx migrations (`backend/migrations/`) to
/// `DATABASE_URL`, adopting an Alembic-built database at head 0081
/// instead of re-running the baseline's DDL. Unlike the server's
/// degraded boot, this fails loudly on a missing or non-Postgres URL
/// or any migration error: the deploy order depends on it having
/// actually applied the schema.
async fn run_migrations() -> i32 {
    let raw = match std::env::var("DATABASE_URL") {
        Ok(value) if !value.trim().is_empty() => value,
        _ => {
            eprintln!("migrate: DATABASE_URL is not set");
            return 1;
        }
    };
    let url = normalize_database_url(&raw);
    if !url.starts_with("postgres://") && !url.starts_with("postgresql://") {
        eprintln!("migrate: DATABASE_URL is not a Postgres URL");
        return 1;
    }
    let pool = match sqlx::PgPool::connect(&url).await {
        Ok(pool) => pool,
        Err(error) => {
            eprintln!("migrate: cannot connect to Postgres: {error}");
            return 1;
        }
    };
    match pulsegrid_rust::core::migrations::apply_migrations(&pool).await {
        Ok(_) => {
            println!("migrate: sqlx migrations applied");
            0
        }
        Err(error) => {
            eprintln!("migrate: {error}");
            1
        }
    }
}
