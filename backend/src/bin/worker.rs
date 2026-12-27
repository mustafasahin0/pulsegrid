//! Rust check worker entrypoint (Phase 7a). Loads config, connects to
//! Postgres, and runs the check-engine loop as a separate Compose
//! service (`rust-worker`) alongside the Python worker.

use pulsegrid_rust::config::Config;
use pulsegrid_rust::core::database::connect_pool;
use pulsegrid_rust::core::logging::init_logging;
use pulsegrid_rust::worker::loop_::worker_loop;

#[tokio::main]
async fn main() {
    let config = match Config::from_env() {
        Ok(config) => config,
        Err(err) => {
            eprintln!("invalid configuration: {err}");
            std::process::exit(1);
        }
    };
    init_logging(&config);
    let Some(pool) = connect_pool(config.database_url.as_deref()).await else {
        tracing::error!("rust worker cannot start without a database connection");
        std::process::exit(1);
    };
    worker_loop(pool, config).await;
}
