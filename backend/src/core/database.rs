//! Postgres pool for the Rust service.
//!
//! The server never runs DDL: schema is applied beforehand by the
//! `pulsegrid-rust migrate` subcommand (sqlx over
//! `backend/migrations/`, frozen from the Alembic 0081 head in Phase 9a).
//! This module only opens a connection pool and probes liveness.
//!
//! A missing, non-Postgres, or unreachable `DATABASE_URL` yields `None`
//! (degraded mode): `/api/ready` reports `database: down` instead of
//! crashing, and authenticated routes answer 500 via the extractors
//! (`AppState::require_pool`), mirroring Python's DB-failure behaviour.

use std::str::FromStr;
use std::time::Duration;

use sqlx::postgres::{PgConnectOptions, PgPoolOptions};
use sqlx::PgPool;
use tokio::time::{sleep, timeout};

const CONNECT_TIMEOUT: Duration = Duration::from_secs(5);
const CONNECT_RETRY_DEADLINE: Duration = Duration::from_secs(30);
const CONNECT_RETRY_DELAY: Duration = Duration::from_secs(2);
const PROBE_TIMEOUT: Duration = Duration::from_secs(2);

/// Open a PgPool for a `postgres://`/`postgresql://` URL. Returns `None`
/// for any other scheme (including the SQLite URL the parity harness
/// sets for the Python stack). Connects are retried for up to 30s so a
/// database that is still starting (compose `service_healthy` ordering
/// is not guaranteed against a slow db) does not strand the service in
/// degraded mode forever; after the deadline it degrades instead of
/// refusing to boot.
pub async fn connect_pool(database_url: Option<&str>) -> Option<PgPool> {
    let url = database_url?;
    if !url.starts_with("postgres://") && !url.starts_with("postgresql://") {
        return None;
    }
    let options = PgConnectOptions::from_str(url).ok()?;
    let mut waited = Duration::ZERO;
    loop {
        match timeout(
            CONNECT_TIMEOUT,
            PgPoolOptions::new()
                .max_connections(10)
                .acquire_timeout(Duration::from_secs(2))
                .connect_with(options.clone()),
        )
        .await
        {
            Ok(Ok(pool)) => return Some(pool),
            Ok(Err(e)) => {
                tracing::warn!(error = %e, "postgres pool connect failed; retrying");
            }
            Err(_) => {
                tracing::warn!("postgres pool connect timed out; retrying");
            }
        }
        if waited >= CONNECT_RETRY_DEADLINE {
            tracing::warn!(
                "postgres pool unreachable after 30s; running degraded (ready reports database down)"
            );
            return None;
        }
        sleep(CONNECT_RETRY_DELAY).await;
        waited += CONNECT_RETRY_DELAY;
    }
}

/// Liveness probe mirroring Python's `SELECT 1` in `/api/ready`.
pub async fn database_up(pool: Option<&PgPool>) -> bool {
    let Some(pool) = pool else {
        return false;
    };
    matches!(
        timeout(
            PROBE_TIMEOUT,
            sqlx::query_scalar::<_, i32>("SELECT 1").fetch_one(pool),
        )
        .await,
        Ok(Ok(_))
    )
}
