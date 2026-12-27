//! Integration tests for `pulsegrid_rust::worker::claims` — dual-worker
//! safety: exactly one replica claims a monitor, expired leases can be
//! taken over, releases are token-guarded, and sweep single-flight
//! leases follow the same rules.
//!
//! Postgres-gated: tests no-op unless `TEST_DATABASE_URL` is set, using
//! a per-test isolated database (see `per_binary_pool`).

use chrono::{Duration, Utc};
use pulsegrid_rust::worker::claims::{
    claim_monitor, claim_sweep, release_monitor_claim, release_sweep,
};
use sqlx::PgPool;

const SCHEMA: &str = "
CREATE TABLE IF NOT EXISTS organizations (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    plan TEXT NOT NULL DEFAULT 'free',
    max_monitors INTEGER NOT NULL DEFAULT 25,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS monitors (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    method TEXT NOT NULL DEFAULT 'GET',
    interval_seconds INTEGER NOT NULL DEFAULT 60,
    timeout_ms INTEGER NOT NULL DEFAULT 10000,
    expected_status INTEGER NOT NULL DEFAULT 200,
    keyword TEXT,
    request_headers_json TEXT,
    request_body TEXT,
    json_path_assertion TEXT,
    degraded_threshold_ms INTEGER,
    monitor_type TEXT NOT NULL DEFAULT 'http',
    dns_record_type TEXT NOT NULL DEFAULT 'A',
    dns_expected_value TEXT,
    grpc_method TEXT,
    grpc_use_tls BOOLEAN,
    udp_payload TEXT,
    udp_expected_response TEXT,
    browser_steps_json TEXT,
    ssl_expiry_warn_days INTEGER NOT NULL DEFAULT 14,
    escalation_policy_id INTEGER,
    probe_agent_id INTEGER,
    regions_json TEXT NOT NULL DEFAULT '[\"us-east\"]',
    failure_threshold INTEGER NOT NULL DEFAULT 1,
    group_id INTEGER,
    tags TEXT NOT NULL DEFAULT '[]',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_status TEXT,
    last_latency_ms INTEGER,
    last_checked_at TIMESTAMPTZ,
    claim_token TEXT,
    claim_worker_id TEXT,
    claim_expires_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (org_id, name)
);
CREATE TABLE IF NOT EXISTS worker_leases (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    holder_token TEXT,
    worker_id TEXT,
    acquired_at TIMESTAMPTZ DEFAULT now(),
    expires_at TIMESTAMPTZ
);
";

// Per-test isolated database: the four tests in this binary all call
// `setup()`, which TRUNCATEs the shared tables, so sharing one
// per-binary database made parallel runs race (one test's setup wiped
// another's fixture mid-assertion). Each test gets its own database
// via `suffix` (its name), which is what makes `cargo test` parallel
// runs deterministic.
async fn per_binary_pool(suffix: &str) -> Option<PgPool> {
    let base = std::env::var("TEST_DATABASE_URL").ok()?;
    let (head, tail) = base.rsplit_once('/')?;
    let query = match tail.split_once('?') {
        Some((_, q)) => format!("?{q}"),
        None => String::new(),
    };
    let stem = std::env::current_exe()
        .ok()?
        .file_stem()?
        .to_string_lossy()
        .into_owned();
    let safe: String = stem
        .chars()
        .filter(|c| c.is_ascii_alphanumeric() || *c == '_')
        .collect();
    let db_name = format!("pulsegrid_test_{safe}_{suffix}");
    let admin = PgPool::connect(&format!("{head}/postgres{query}"))
        .await
        .ok()?;
    let exists: bool =
        sqlx::query_scalar("SELECT EXISTS(SELECT 1 FROM pg_database WHERE datname = $1)")
            .bind(&db_name)
            .fetch_one(&admin)
            .await
            .unwrap_or(false);
    if !exists {
        sqlx::query(sqlx::AssertSqlSafe(format!(
            "CREATE DATABASE \"{db_name}\""
        )))
        .execute(&admin)
        .await
        .ok()?;
    }
    drop(admin);
    PgPool::connect(&format!("{head}/{db_name}{query}"))
        .await
        .ok()
}

async fn setup(suffix: &str) -> Option<PgPool> {
    let pool = per_binary_pool(suffix).await?;
    sqlx::raw_sql(SCHEMA).execute(&pool).await.ok()?;
    sqlx::query("TRUNCATE monitors, worker_leases, organizations RESTART IDENTITY CASCADE")
        .execute(&pool)
        .await
        .ok()?;
    let org_id: i32 = sqlx::query_scalar(
        "INSERT INTO organizations (name, slug) VALUES ('Acme', 'acme') RETURNING id",
    )
    .fetch_one(&pool)
    .await
    .ok()?;
    sqlx::query(
        "INSERT INTO monitors (org_id, name, url) VALUES ($1, 'm1', 'https://93.184.216.34/')",
    )
    .bind(org_id)
    .execute(&pool)
    .await
    .ok()?;
    Some(pool)
}

async fn claim_state(pool: &PgPool) -> Option<(Option<String>, Option<String>)> {
    sqlx::query_as::<_, (Option<String>, Option<String>)>(
        "SELECT claim_token, claim_worker_id FROM monitors ORDER BY id LIMIT 1",
    )
    .fetch_one(pool)
    .await
    .ok()
}

#[tokio::test]
async fn two_workers_only_one_claims() {
    let Some(pool) = setup("two_workers_only_one_claims").await else {
        return;
    };
    let now = Utc::now();
    assert!(claim_monitor(&pool, 1, "worker-a", "token-a", 120, now)
        .await
        .unwrap());
    assert!(
        !claim_monitor(&pool, 1, "worker-b", "token-b", 120, now)
            .await
            .unwrap(),
        "second worker must lose while the lease is live"
    );
    assert_eq!(
        claim_state(&pool).await,
        Some((Some("token-a".into()), Some("worker-a".into())))
    );
}

#[tokio::test]
async fn expired_lease_can_be_taken_over() {
    let Some(pool) = setup("expired_lease_can_be_taken_over").await else {
        return;
    };
    let now = Utc::now();
    assert!(claim_monitor(&pool, 1, "worker-a", "token-a", 120, now)
        .await
        .unwrap());
    // A fresh `now` inside the lease: still blocked.
    assert!(!claim_monitor(&pool, 1, "worker-b", "token-b", 120, now)
        .await
        .unwrap());
    // Past the lease: takeover succeeds.
    let later = now + Duration::seconds(121);
    assert!(claim_monitor(&pool, 1, "worker-b", "token-b", 120, later)
        .await
        .unwrap());
    assert_eq!(
        claim_state(&pool).await,
        Some((Some("token-b".into()), Some("worker-b".into())))
    );
}

#[tokio::test]
async fn release_is_token_guarded() {
    let Some(pool) = setup("release_is_token_guarded").await else {
        return;
    };
    let now = Utc::now();
    assert!(claim_monitor(&pool, 1, "worker-a", "token-a", 120, now)
        .await
        .unwrap());
    // Wrong token: no-op.
    release_monitor_claim(&pool, 1, "wrong-token")
        .await
        .unwrap();
    assert_eq!(
        claim_state(&pool).await,
        Some((Some("token-a".into()), Some("worker-a".into())))
    );
    // Owning token: cleared, and the claim is free again.
    release_monitor_claim(&pool, 1, "token-a").await.unwrap();
    assert_eq!(claim_state(&pool).await, Some((None, None)));
    assert!(claim_monitor(&pool, 1, "worker-b", "token-b", 120, now)
        .await
        .unwrap());
}

#[tokio::test]
async fn sweep_single_flight_insert_update_and_release() {
    let Some(pool) = setup("sweep_single_flight_insert_update_and_release").await else {
        return;
    };
    let now = Utc::now();
    assert!(
        claim_sweep(&pool, "retention", "worker-a", "sweep-a", 300, now)
            .await
            .unwrap(),
        "first claim inserts the lease"
    );
    assert!(
        !claim_sweep(&pool, "retention", "worker-b", "sweep-b", 300, now)
            .await
            .unwrap(),
        "second worker blocked while lease is live"
    );
    // Wrong-token release is a no-op.
    release_sweep(&pool, "retention", "wrong").await.unwrap();
    assert!(
        !claim_sweep(&pool, "retention", "worker-b", "sweep-b", 300, now)
            .await
            .unwrap()
    );
    // Owning release expires the lease immediately. `release_sweep`
    // stamps `expires_at = Utc::now()` at release time (parity with
    // Python), so the reclaim must use a fresh `now` — the captured
    // one predates the release stamp and would correctly fail the
    // `expires_at <= now` predicate. Production callers
    // (`sweeps::acquire_single_flight`) pass a fresh `Utc::now()` on
    // every claim.
    release_sweep(&pool, "retention", "sweep-a").await.unwrap();
    assert!(
        claim_sweep(&pool, "retention", "worker-b", "sweep-b", 300, Utc::now())
            .await
            .unwrap(),
        "released lease is reclaimable via the UPDATE path"
    );
    // Expired lease takeover.
    let later = now + Duration::seconds(301);
    assert!(
        claim_sweep(&pool, "retention", "worker-a", "sweep-c", 300, later)
            .await
            .unwrap()
    );
}
