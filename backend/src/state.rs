//! Shared application state for handlers and extractors.

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;

use sqlx::PgPool;

use crate::config::Config;
use crate::core::ratelimit::RedisRateLimiter;

/// Last `/api/ready` probe outcomes, feeding the Prometheus gauge in
/// `GET /api/metrics` (Python's `self_metrics` gauge, updated by every
/// ready call). Starts down; a successful probe flips the flags.
#[derive(Debug, Default)]
pub struct ReadyState {
    pub database: AtomicBool,
    pub redis: AtomicBool,
}

impl ReadyState {
    pub fn record(&self, database: bool, redis: bool) {
        self.database.store(database, Ordering::Relaxed);
        self.redis.store(redis, Ordering::Relaxed);
    }

    pub fn snapshot(&self) -> (bool, bool) {
        (
            self.database.load(Ordering::Relaxed),
            self.redis.load(Ordering::Relaxed),
        )
    }
}

/// Shared by `Arc` (the rate limiter holds interior mutability, so
/// `AppState` itself is not `Clone`).
pub struct AppState {
    pub config: Arc<Config>,
    /// `None` when the database is unreachable or not a Postgres URL;
    /// handlers degrade instead of panicking.
    pub pool: Option<PgPool>,
    pub rate_limiter: Arc<RedisRateLimiter>,
    pub ready: Arc<ReadyState>,
}

impl AppState {
    pub fn new(config: Config, pool: Option<PgPool>) -> Self {
        let rate_limiter = Arc::new(RedisRateLimiter::new(&config));
        Self {
            config: Arc::new(config),
            pool,
            rate_limiter,
            ready: Arc::new(ReadyState::default()),
        }
    }

    /// Database pool, or a 500 `Internal` error when degraded (the
    /// Python stack likewise 500s on a DB failure mid-request).
    pub fn require_pool(&self) -> Result<&PgPool, crate::error::ApiError> {
        self.pool.as_ref().ok_or(crate::error::ApiError::Internal)
    }
}
