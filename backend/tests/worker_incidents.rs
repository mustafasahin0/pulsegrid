//! Integration tests for `pulsegrid_rust::worker::incidents::apply_check_results`.
//!
//! Covers the in-transaction claim re-check (a stale claim drops the
//! apply entirely), incident open on down with the failure threshold,
//! no duplicate open incidents, auto-resolve on recovery, and the
//! SSL-warning incident lifecycle.
//!
//! Postgres-gated: tests no-op unless `TEST_DATABASE_URL` is set, using
//! a per-binary isolated database (see `per_binary_pool`).

use chrono::{Duration, Utc};
use pulsegrid_rust::worker::incidents::apply_check_results;
use pulsegrid_rust::worker::{CheckOutcome, WorkerMonitor};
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
CREATE TABLE IF NOT EXISTS check_results (
    id SERIAL PRIMARY KEY,
    monitor_id INTEGER NOT NULL REFERENCES monitors(id) ON DELETE CASCADE,
    status TEXT NOT NULL,
    region TEXT NOT NULL DEFAULT 'us-east',
    latency_ms INTEGER,
    status_code INTEGER,
    error_message TEXT,
    assertion_error TEXT,
    ssl_expiry_days INTEGER,
    checked_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    probe_agent_id INTEGER
);
CREATE TABLE IF NOT EXISTS incidents (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    monitor_id INTEGER REFERENCES monitors(id) ON DELETE SET NULL,
    heartbeat_id INTEGER,
    title VARCHAR(255) NOT NULL,
    severity TEXT NOT NULL DEFAULT 'major',
    status TEXT NOT NULL DEFAULT 'investigating',
    fingerprint VARCHAR(64),
    suppressed_by_dependency BOOLEAN,
    kind VARCHAR(32),
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS incident_updates (
    id SERIAL PRIMARY KEY,
    incident_id INTEGER NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    message TEXT NOT NULL,
    is_public BOOLEAN NOT NULL DEFAULT TRUE,
    status VARCHAR(20) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS incident_clusters (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    fingerprint TEXT NOT NULL,
    title TEXT NOT NULL,
    occurrence_count INTEGER NOT NULL DEFAULT 1,
    first_seen TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (org_id, fingerprint)
);
CREATE TABLE IF NOT EXISTS maintenance_windows (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    monitor_id INTEGER REFERENCES monitors(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    starts_at TIMESTAMPTZ NOT NULL,
    ends_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS monitor_dependencies (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    monitor_id INTEGER NOT NULL REFERENCES monitors(id) ON DELETE CASCADE,
    depends_on_monitor_id INTEGER NOT NULL REFERENCES monitors(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
";

async fn per_binary_pool() -> Option<PgPool> {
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
    let db_name = format!("pulsegrid_test_{safe}");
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

async fn setup() -> Option<PgPool> {
    let pool = per_binary_pool().await?;
    sqlx::raw_sql(SCHEMA).execute(&pool).await.ok()?;
    sqlx::query(
        "TRUNCATE check_results, incident_updates, incidents, incident_clusters, \
         maintenance_windows, monitor_dependencies, monitors, organizations \
         RESTART IDENTITY CASCADE",
    )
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
        "INSERT INTO monitors (org_id, name, url, failure_threshold, ssl_expiry_warn_days) \
         VALUES ($1, 'Example', 'https://example.com', 1, 14)",
    )
    .bind(org_id)
    .execute(&pool)
    .await
    .ok()?;
    Some(pool)
}

fn monitor(id: i32, org_id: i32, failure_threshold: Option<i32>) -> WorkerMonitor {
    WorkerMonitor {
        id,
        org_id,
        name: "Example".to_string(),
        url: "https://example.com".to_string(),
        method: "GET".to_string(),
        interval_seconds: 60,
        timeout_ms: 10_000,
        expected_status: 200,
        keyword: None,
        request_headers_json: None,
        request_body: None,
        json_path_assertion: None,
        degraded_threshold_ms: None,
        monitor_type: "http".to_string(),
        dns_record_type: "A".to_string(),
        dns_expected_value: None,
        grpc_method: None,
        grpc_use_tls: Some(false),
        udp_payload: None,
        udp_expected_response: None,
        browser_steps_json: None,
        ssl_expiry_warn_days: Some(14),
        probe_agent_id: None,
        regions_json: Some("[\"us-east\"]".to_string()),
        failure_threshold,
        is_active: true,
        last_status: None,
        last_latency_ms: None,
        last_checked_at: None,
        claim_token: None,
        claim_worker_id: None,
        claim_expires_at: None,
    }
}

fn outcome(status: &'static str, ssl_days: Option<i32>) -> CheckOutcome {
    CheckOutcome {
        status,
        latency_ms: Some(42),
        status_code: Some(200),
        error_message: if status == "down" {
            Some("connection refused".to_string())
        } else {
            None
        },
        assertion_error: None,
        ssl_expiry_days: ssl_days,
    }
}

async fn open_incidents(pool: &PgPool, monitor_id: i32) -> i64 {
    sqlx::query_scalar(
        "SELECT COUNT(*) FROM incidents WHERE monitor_id = $1 AND status != 'resolved'",
    )
    .bind(monitor_id)
    .fetch_one(pool)
    .await
    .expect("count incidents")
}

async fn check_results_count(pool: &PgPool, monitor_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM check_results WHERE monitor_id = $1")
        .bind(monitor_id)
        .fetch_one(pool)
        .await
        .expect("count check_results")
}

#[tokio::test]
async fn stale_claim_recheck_drops_apply() {
    let Some(pool) = setup().await else { return };
    let monitor_id: i32 = sqlx::query_scalar("SELECT id FROM monitors ORDER BY id LIMIT 1")
        .fetch_one(&pool)
        .await
        .unwrap();
    let org_id: i32 = sqlx::query_scalar("SELECT org_id FROM monitors WHERE id = $1")
        .bind(monitor_id)
        .fetch_one(&pool)
        .await
        .unwrap();
    // Another worker holds the claim; our token does not match.
    sqlx::query(
        "UPDATE monitors SET claim_token = 'other-worker', claim_worker_id = 'w2', \
         claim_expires_at = $2 WHERE id = $1",
    )
    .bind(monitor_id)
    .bind(Utc::now() + Duration::seconds(120))
    .execute(&pool)
    .await
    .unwrap();
    let now = Utc::now();
    let events = apply_check_results(
        &pool,
        &monitor(monitor_id, org_id, Some(1)),
        vec![("us-east".to_string(), outcome("down", None), now)],
        Some("our-token"),
    )
    .await
    .unwrap();
    assert!(events.webhook_events.is_empty());
    assert!(events.live_events.is_empty());
    assert_eq!(check_results_count(&pool, monitor_id).await, 0);
    assert_eq!(open_incidents(&pool, monitor_id).await, 0);
    // The other worker's claim is untouched.
    let token: Option<String> =
        sqlx::query_scalar("SELECT claim_token FROM monitors WHERE id = $1")
            .bind(monitor_id)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(token.as_deref(), Some("other-worker"));
}

#[tokio::test]
async fn down_opens_incident_and_up_resolves_it() {
    let Some(pool) = setup().await else { return };
    let monitor_id: i32 = sqlx::query_scalar("SELECT id FROM monitors ORDER BY id LIMIT 1")
        .fetch_one(&pool)
        .await
        .unwrap();
    let org_id: i32 = sqlx::query_scalar("SELECT org_id FROM monitors WHERE id = $1")
        .bind(monitor_id)
        .fetch_one(&pool)
        .await
        .unwrap();

    let events = apply_check_results(
        &pool,
        &monitor(monitor_id, org_id, Some(1)),
        vec![("us-east".to_string(), outcome("down", None), Utc::now())],
        None,
    )
    .await
    .unwrap();
    assert_eq!(open_incidents(&pool, monitor_id).await, 1);
    assert!(
        events
            .webhook_events
            .iter()
            .any(|e| e.name == "incident.opened"),
        "down should emit webhook incident.opened"
    );
    assert!(
        events
            .live_events
            .iter()
            .any(|e| e.name == "incident.opened"),
        "down should emit live incident.opened"
    );

    // A second down cycle must not duplicate the open incident.
    let events = apply_check_results(
        &pool,
        &monitor(monitor_id, org_id, Some(1)),
        vec![(
            "us-east".to_string(),
            outcome("down", None),
            Utc::now() + Duration::seconds(60),
        )],
        None,
    )
    .await
    .unwrap();
    assert_eq!(open_incidents(&pool, monitor_id).await, 1);
    assert!(
        !events
            .webhook_events
            .iter()
            .any(|e| e.name == "incident.opened"),
        "second down must not re-open"
    );

    // Recovery resolves it.
    let events = apply_check_results(
        &pool,
        &monitor(monitor_id, org_id, Some(1)),
        vec![(
            "us-east".to_string(),
            outcome("up", None),
            Utc::now() + Duration::seconds(120),
        )],
        None,
    )
    .await
    .unwrap();
    assert_eq!(open_incidents(&pool, monitor_id).await, 0);
    assert!(
        events
            .webhook_events
            .iter()
            .any(|e| e.name == "incident.resolved"),
        "recovery should emit webhook incident.resolved"
    );
}

#[tokio::test]
async fn failure_threshold_requires_consecutive_down_cycles() {
    let Some(pool) = setup().await else { return };
    sqlx::query("UPDATE monitors SET failure_threshold = 2")
        .execute(&pool)
        .await
        .unwrap();
    let monitor_id: i32 = sqlx::query_scalar("SELECT id FROM monitors ORDER BY id LIMIT 1")
        .fetch_one(&pool)
        .await
        .unwrap();
    let org_id: i32 = sqlx::query_scalar("SELECT org_id FROM monitors WHERE id = $1")
        .bind(monitor_id)
        .fetch_one(&pool)
        .await
        .unwrap();

    apply_check_results(
        &pool,
        &monitor(monitor_id, org_id, Some(2)),
        vec![("us-east".to_string(), outcome("down", None), Utc::now())],
        None,
    )
    .await
    .unwrap();
    assert_eq!(open_incidents(&pool, monitor_id).await, 0);

    apply_check_results(
        &pool,
        &monitor(monitor_id, org_id, Some(2)),
        vec![(
            "us-east".to_string(),
            outcome("down", None),
            Utc::now() + Duration::seconds(60),
        )],
        None,
    )
    .await
    .unwrap();
    assert_eq!(open_incidents(&pool, monitor_id).await, 1);
}

#[tokio::test]
async fn ssl_warning_opens_and_renews_resolve() {
    let Some(pool) = setup().await else { return };
    let monitor_id: i32 = sqlx::query_scalar("SELECT id FROM monitors ORDER BY id LIMIT 1")
        .fetch_one(&pool)
        .await
        .unwrap();
    let org_id: i32 = sqlx::query_scalar("SELECT org_id FROM monitors WHERE id = $1")
        .bind(monitor_id)
        .fetch_one(&pool)
        .await
        .unwrap();

    let events = apply_check_results(
        &pool,
        &monitor(monitor_id, org_id, Some(1)),
        vec![("us-east".to_string(), outcome("up", Some(3)), Utc::now())],
        None,
    )
    .await
    .unwrap();
    let ssl_open: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM incidents WHERE monitor_id = $1 AND kind = 'ssl_warning' AND status != 'resolved'",
    )
    .bind(monitor_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(ssl_open, 1);
    assert!(events
        .live_events
        .iter()
        .any(|e| e.name == "incident.opened"));

    // Renewed: warning auto-resolves.
    apply_check_results(
        &pool,
        &monitor(monitor_id, org_id, Some(1)),
        vec![(
            "us-east".to_string(),
            outcome("up", Some(90)),
            Utc::now() + Duration::seconds(60),
        )],
        None,
    )
    .await
    .unwrap();
    let ssl_open: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM incidents WHERE monitor_id = $1 AND kind = 'ssl_warning' AND status != 'resolved'",
    )
    .bind(monitor_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(ssl_open, 0);
}
