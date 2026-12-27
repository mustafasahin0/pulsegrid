//! Atomic worker claims: monitor check leases and sweep single-flight
//! leases.
//!
//! Port of `backend/app/worker.py` `claim_monitor` /
//! `release_monitor_claim` / `claim_sweep` / `release_sweep`, backed by
//! the `0081_worker_claims` schema (`monitors.claim_token` /
//! `claim_worker_id` / `claim_expires_at`, `worker_leases`). Parity
//! invariants:
//!
//! - Claim is a single conditional `UPDATE` (no row lock held across
//!   I/O): exactly one replica wins (`rows_affected == 1`); the loser
//!   skips without probing. `is_active` / `probe_agent_id IS NULL` are
//!   re-checked inside the `UPDATE`, closing the race between the due
//!   scan and the claim.
//! - An expired lease (`claim_expires_at <= now`) may be taken over by
//!   any replica — the crash-recovery path.
//! - Statements run on the pool (autocommit), so the claim commits
//!   immediately, before any network I/O, exactly like the Python
//!   `await db.commit()` after the `UPDATE`.
//! - Releases are token-guarded, so releasing after a successful apply
//!   already cleared the claim, or after a peer took over, is a no-op.
//! - `claim_sweep` is UPDATE-first (reclaim an expired/absent lease in
//!   place), then `INSERT`; a unique-name violation means a peer won
//!   the insert race, so report `false` instead of raising.
//!
//! Runtime-checked `sqlx::query` only (no `.sqlx` cache), per the
//! Rust migration conventions.

use chrono::{DateTime, Duration, Utc};
use sqlx::PgPool;

/// Claim `monitor_id` for one check execution, mirroring
/// `worker.claim_monitor`. Returns `true` iff this caller won.
pub async fn claim_monitor(
    pool: &PgPool,
    monitor_id: i32,
    worker_id: &str,
    token: &str,
    lease_seconds: i64,
    now: DateTime<Utc>,
) -> Result<bool, sqlx::Error> {
    let expires_at = now + Duration::seconds(lease_seconds);
    let result = sqlx::query(
        "UPDATE monitors SET claim_token = $2, claim_worker_id = $3, \
         claim_expires_at = $4 \
         WHERE id = $1 AND is_active = TRUE AND probe_agent_id IS NULL \
           AND (claim_token IS NULL OR claim_expires_at <= $5)",
    )
    .bind(monitor_id)
    .bind(token)
    .bind(worker_id)
    .bind(expires_at)
    .bind(now)
    .execute(pool)
    .await?;
    Ok(result.rows_affected() == 1)
}

/// Release a monitor claim only if `token` still owns it, mirroring
/// `worker.release_monitor_claim`. Idempotent by construction.
pub async fn release_monitor_claim(
    pool: &PgPool,
    monitor_id: i32,
    token: &str,
) -> Result<(), sqlx::Error> {
    sqlx::query(
        "UPDATE monitors SET claim_token = NULL, claim_worker_id = NULL, \
         claim_expires_at = NULL WHERE id = $1 AND claim_token = $2",
    )
    .bind(monitor_id)
    .bind(token)
    .execute(pool)
    .await?;
    Ok(())
}

/// Claim the single-flight lease for sweep `name`, mirroring
/// `worker.claim_sweep`. Returns `true` iff this caller holds it.
pub async fn claim_sweep(
    pool: &PgPool,
    name: &str,
    worker_id: &str,
    token: &str,
    lease_seconds: i64,
    now: DateTime<Utc>,
) -> Result<bool, sqlx::Error> {
    let expires_at = now + Duration::seconds(lease_seconds);
    let result = sqlx::query(
        "UPDATE worker_leases SET holder_token = $2, worker_id = $3, \
         acquired_at = $4, expires_at = $5 \
         WHERE name = $1 AND (expires_at IS NULL OR expires_at <= $6)",
    )
    .bind(name)
    .bind(token)
    .bind(worker_id)
    .bind(now)
    .bind(expires_at)
    .bind(now)
    .execute(pool)
    .await?;
    if result.rows_affected() == 1 {
        return Ok(true);
    }
    // No existing row matched (never held, or held by a live peer).
    // Try the INSERT; a unique-name violation means a peer created the
    // row first — roll back and report false, never raise.
    match sqlx::query(
        "INSERT INTO worker_leases (name, holder_token, worker_id, acquired_at, expires_at) \
         VALUES ($1, $2, $3, $4, $5)",
    )
    .bind(name)
    .bind(token)
    .bind(worker_id)
    .bind(now)
    .bind(expires_at)
    .execute(pool)
    .await
    {
        Ok(_) => Ok(true),
        Err(sqlx::Error::Database(ref db_err)) if db_err.is_unique_violation() => Ok(false),
        Err(err) => Err(err),
    }
}

/// Expire sweep `name`'s lease immediately, only if `token` holds it,
/// mirroring `worker.release_sweep`. Expiring rather than deleting
/// keeps the next claimant on the uniform UPDATE path.
pub async fn release_sweep(pool: &PgPool, name: &str, token: &str) -> Result<(), sqlx::Error> {
    sqlx::query("UPDATE worker_leases SET expires_at = $2 WHERE name = $1 AND holder_token = $3")
        .bind(name)
        .bind(Utc::now())
        .bind(token)
        .execute(pool)
        .await?;
    Ok(())
}
