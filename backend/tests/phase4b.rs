//! Integration tests for the Phase 4b routers: escalation policies,
//! routing rules, deployments (+ correlate), SLO targets with
//! error-budget metrics, weekly reliability scorecards (+ CSV export),
//! anomaly rules/evaluation/events, and on-call schedules, overrides,
//! current responder and the public ICS feed.
//!
//! Postgres-gated: tests no-op unless `TEST_DATABASE_URL` is set, using
//! a per-binary isolated database (see `per_binary_pool`).

use std::sync::Arc;
use tokio::sync::Mutex;

use std::net::SocketAddr;

use axum::body::Body;
use axum::extract::ConnectInfo;
use axum::http::{header, Method, Request, StatusCode};
use pulsegrid_rust::app::build_router;
use pulsegrid_rust::config::Config;
use pulsegrid_rust::core::security::create_token;
use pulsegrid_rust::state::AppState;
use sqlx::PgPool;
use tower::ServiceExt;

const SECRET: &str = "integration-test-secret-at-least-32-chars-long";

static LOCK: Mutex<()> = Mutex::const_new(());

const SCHEMA: &str = "
CREATE TABLE IF NOT EXISTS organizations (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    plan TEXT NOT NULL DEFAULT 'free',
    max_monitors INTEGER NOT NULL DEFAULT 25,
    brand_color TEXT,
    logo_url TEXT,
    announcement_banner TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    hashed_password TEXT NOT NULL,
    full_name TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS memberships (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    role TEXT NOT NULL DEFAULT 'member',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, org_id)
);
CREATE TABLE IF NOT EXISTS audit_logs (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
    actor_user_id INTEGER,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT,
    metadata_json TEXT,
    ip_address TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS monitors (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    interval_seconds INTEGER NOT NULL DEFAULT 60,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_status TEXT,
    last_latency_ms INTEGER,
    last_checked_at TIMESTAMPTZ,
    escalation_policy_id INTEGER,
    group_id INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS check_results (
    id SERIAL PRIMARY KEY,
    monitor_id INTEGER NOT NULL,
    status TEXT NOT NULL,
    region TEXT NOT NULL DEFAULT 'us-east',
    latency_ms INTEGER,
    status_code INTEGER,
    error_message TEXT,
    assertion_error TEXT,
    ssl_expiry_days INTEGER,
    checked_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS incidents (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    monitor_id INTEGER,
    heartbeat_id INTEGER,
    title TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'major',
    status TEXT NOT NULL DEFAULT 'investigating',
    fingerprint TEXT,
    suppressed_by_dependency BOOLEAN,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at TIMESTAMPTZ,
    acknowledged_at TIMESTAMPTZ,
    acknowledged_by INTEGER,
    current_escalation_step INTEGER NOT NULL DEFAULT 0,
    last_escalated_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS alert_channels (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    type TEXT NOT NULL,
    config_json TEXT NOT NULL DEFAULT '{}',
    secrets_json TEXT,
    active_hours_json TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS escalation_policies (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    description TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS escalation_steps (
    id SERIAL PRIMARY KEY,
    policy_id INTEGER NOT NULL REFERENCES escalation_policies(id) ON DELETE CASCADE,
    step_order INTEGER NOT NULL,
    delay_minutes INTEGER NOT NULL DEFAULT 0,
    alert_channel_id INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS routing_rules (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    priority INTEGER NOT NULL DEFAULT 100,
    match_severity TEXT,
    match_tag TEXT,
    target_channel TEXT NOT NULL DEFAULT 'email',
    target_config_json TEXT NOT NULL DEFAULT '{}',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS deployments (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    service_id INTEGER,
    environment TEXT NOT NULL DEFAULT 'production',
    version TEXT NOT NULL,
    commit_sha TEXT,
    summary TEXT,
    deployed_by TEXT,
    status TEXT NOT NULL DEFAULT 'succeeded',
    deployed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS services (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    slug TEXT NOT NULL,
    tier TEXT NOT NULL DEFAULT 'tier2',
    owner_email TEXT,
    repo_url TEXT,
    description TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (org_id, slug)
);
CREATE TABLE IF NOT EXISTS service_monitors (
    id SERIAL PRIMARY KEY,
    service_id INTEGER NOT NULL,
    monitor_id INTEGER NOT NULL,
    UNIQUE (service_id, monitor_id)
);
CREATE TABLE IF NOT EXISTS slo_targets (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    monitor_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    target_pct DOUBLE PRECISION NOT NULL,
    window_days INTEGER NOT NULL DEFAULT 30,
    burn_rate_threshold DOUBLE PRECISION NOT NULL DEFAULT 2.0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (monitor_id, name)
);
CREATE TABLE IF NOT EXISTS monitor_groups (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    slug TEXT NOT NULL,
    description TEXT,
    color TEXT NOT NULL DEFAULT '#3b82f6',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (org_id, slug)
);
CREATE TABLE IF NOT EXISTS anomaly_rules (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    monitor_id INTEGER NOT NULL,
    metric TEXT NOT NULL DEFAULT 'latency_ms',
    z_score_threshold DOUBLE PRECISION NOT NULL DEFAULT 3.0,
    baseline_window_hours INTEGER NOT NULL DEFAULT 24,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS anomaly_events (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    rule_id INTEGER NOT NULL,
    monitor_id INTEGER NOT NULL,
    observed_value DOUBLE PRECISION NOT NULL,
    baseline_mean DOUBLE PRECISION NOT NULL,
    baseline_stddev DOUBLE PRECISION NOT NULL,
    z_score DOUBLE PRECISION NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    detected_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    explanation TEXT,
    explanation_model VARCHAR(128),
    explanation_confidence INTEGER,
    explanation_source VARCHAR(16) NOT NULL DEFAULT 'deterministic',
    explanation_evidence_hash VARCHAR(64),
    explanation_fallback_reason VARCHAR(255),
    explained_at TIMESTAMPTZ
);
-- Idempotent backfill for databases created by older fixtures.
ALTER TABLE anomaly_events ADD COLUMN IF NOT EXISTS explanation TEXT;
ALTER TABLE anomaly_events ADD COLUMN IF NOT EXISTS explanation_model VARCHAR(128);
ALTER TABLE anomaly_events ADD COLUMN IF NOT EXISTS explanation_confidence INTEGER;
ALTER TABLE anomaly_events ADD COLUMN IF NOT EXISTS explanation_source VARCHAR(16) NOT NULL DEFAULT 'deterministic';
ALTER TABLE anomaly_events ADD COLUMN IF NOT EXISTS explanation_evidence_hash VARCHAR(64);
ALTER TABLE anomaly_events ADD COLUMN IF NOT EXISTS explanation_fallback_reason VARCHAR(255);
ALTER TABLE anomaly_events ADD COLUMN IF NOT EXISTS explained_at TIMESTAMPTZ;
CREATE TABLE IF NOT EXISTS oncall_schedules (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    timezone TEXT NOT NULL DEFAULT 'UTC',
    rotation_type TEXT NOT NULL DEFAULT 'weekly',
    handoff_hour_utc INTEGER NOT NULL DEFAULT 9,
    participants_json TEXT,
    calendar_token TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS oncall_overrides (
    id SERIAL PRIMARY KEY,
    schedule_id INTEGER NOT NULL REFERENCES oncall_schedules(id) ON DELETE CASCADE,
    responder_name TEXT NOT NULL,
    responder_email TEXT NOT NULL,
    starts_at TIMESTAMPTZ NOT NULL,
    ends_at TIMESTAMPTZ NOT NULL,
    reason TEXT,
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

async fn setup() -> Option<(PgPool, axum::Router)> {
    let pool = per_binary_pool().await?;
    sqlx::raw_sql(SCHEMA).execute(&pool).await.ok()?;
    sqlx::query(
        "TRUNCATE organizations, users, memberships, audit_logs, monitors, \
         check_results, incidents, alert_channels, escalation_policies, \
         escalation_steps, routing_rules, deployments, services, \
         service_monitors, slo_targets, monitor_groups, anomaly_rules, \
         anomaly_events, oncall_schedules, oncall_overrides \
         RESTART IDENTITY CASCADE",
    )
    .execute(&pool)
    .await
    .ok()?;
    let config = Config {
        secret_key: Some(SECRET.to_string()),
        redis_url: None,
        ..Config::default()
    };
    let app = build_router(Arc::new(AppState::new(config, Some(pool.clone()))));
    Some((pool, app))
}

fn token(user_id: i32) -> String {
    create_token(SECRET, user_id as i64, "access", 1800, None).unwrap()
}

fn bearer(user_id: i32) -> Vec<(&'static str, String)> {
    vec![(
        header::AUTHORIZATION.as_str(),
        format!("Bearer {}", token(user_id)),
    )]
}

async fn request(
    app: &axum::Router,
    method: Method,
    path: &str,
    headers: Vec<(&str, String)>,
    body: Option<String>,
) -> (StatusCode, String) {
    let mut builder = Request::builder().method(method).uri(path);
    for (name, value) in headers {
        builder = builder.header(name, value);
    }
    let mut req = builder.body(Body::from(body.unwrap_or_default())).unwrap();
    req.extensions_mut().insert(ConnectInfo(SocketAddr::from((
        std::net::IpAddr::V4(std::net::Ipv4Addr::new(127, 0, 0, 1)),
        54321,
    ))));
    let response = app.clone().oneshot(req).await.unwrap();
    let status = response.status();
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    (status, String::from_utf8_lossy(&bytes).into_owned())
}

async fn get(app: &axum::Router, path: &str, headers: Vec<(&str, String)>) -> (StatusCode, String) {
    request(app, Method::GET, path, headers, None).await
}

async fn post(
    app: &axum::Router,
    path: &str,
    headers: Vec<(&str, String)>,
    body: &str,
) -> (StatusCode, String) {
    request(app, Method::POST, path, headers, Some(body.to_string())).await
}

async fn patch(
    app: &axum::Router,
    path: &str,
    headers: Vec<(&str, String)>,
    body: &str,
) -> (StatusCode, String) {
    request(app, Method::PATCH, path, headers, Some(body.to_string())).await
}

async fn delete(
    app: &axum::Router,
    path: &str,
    headers: Vec<(&str, String)>,
) -> (StatusCode, String) {
    request(app, Method::DELETE, path, headers, None).await
}

async fn insert_org(pool: &PgPool, name: &str, slug: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO organizations (name, slug) VALUES ($1, $2) RETURNING id",
    )
    .bind(name)
    .bind(slug)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn insert_user(pool: &PgPool, email: &str, full_name: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO users (email, hashed_password, full_name) VALUES ($1, 'x', $2) RETURNING id",
    )
    .bind(email)
    .bind(full_name)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn insert_membership(pool: &PgPool, user_id: i32, org_id: i32, role: &str) {
    sqlx::query("INSERT INTO memberships (user_id, org_id, role) VALUES ($1, $2, $3)")
        .bind(user_id)
        .bind(org_id)
        .bind(role)
        .execute(pool)
        .await
        .unwrap();
}

async fn insert_monitor(pool: &PgPool, org_id: i32, name: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO monitors (org_id, name, url) VALUES ($1, $2, 'https://example.test') \
         RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn insert_channel(pool: &PgPool, org_id: i32, channel_type: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO alert_channels (org_id, type, config_json) VALUES ($1, $2, '{}') RETURNING id",
    )
    .bind(org_id)
    .bind(channel_type)
    .fetch_one(pool)
    .await
    .unwrap()
}

/// Seed an escalation policy directly (manual creation via the API is
/// now 410 — see `escalation_policies_deprecation.rs`), with two steps.
async fn insert_policy(pool: &PgPool, org_id: i32, ch1: i32, ch2: i32) -> i32 {
    let policy_id = sqlx::query_scalar::<_, i32>(
        "INSERT INTO escalation_policies (org_id, name, description) \
         VALUES ($1, 'Pager', 'd') RETURNING id",
    )
    .bind(org_id)
    .fetch_one(pool)
    .await
    .unwrap();
    for (order, channel, delay) in [(1, ch1, 0), (2, ch2, 15)] {
        sqlx::query(
            "INSERT INTO escalation_steps (policy_id, step_order, delay_minutes, alert_channel_id) \
             VALUES ($1, $2, $3, $4)",
        )
        .bind(policy_id)
        .bind(order)
        .bind(delay)
        .bind(channel)
        .execute(pool)
        .await
        .unwrap();
    }
    policy_id
}

async fn insert_check(
    pool: &PgPool,
    monitor_id: i32,
    status: &str,
    latency_ms: Option<i32>,
    checked_at: &str,
) {
    sqlx::query(
        "INSERT INTO check_results (monitor_id, status, latency_ms, checked_at) \
         VALUES ($1, $2, $3, $4::timestamptz)",
    )
    .bind(monitor_id)
    .bind(status)
    .bind(latency_ms)
    .bind(checked_at)
    .execute(pool)
    .await
    .unwrap();
}

async fn seed_org(pool: &PgPool, suffix: &str, owner_role: &str) -> (i32, i32, i32, i32, i32) {
    let owner = insert_user(pool, &format!("4b-{suffix}-owner@example.com"), "Owner").await;
    let member = insert_user(pool, &format!("4b-{suffix}-member@example.com"), "Member").await;
    let outsider = insert_user(pool, &format!("4b-{suffix}-out@example.com"), "Outsider").await;
    let org = insert_org(pool, &format!("4B {suffix} Org"), &format!("4b-{suffix}")).await;
    let other_org = insert_org(
        pool,
        &format!("Other {suffix} Org"),
        &format!("other-{suffix}"),
    )
    .await;
    insert_membership(pool, owner, org, owner_role).await;
    insert_membership(pool, member, org, "member").await;
    insert_membership(pool, outsider, other_org, "owner").await;
    (owner, member, outsider, org, other_org)
}

#[tokio::test]
async fn escalation_policies_reads_steps_and_isolation() {
    // R0/R1: manual policy writes are 410 (copilot intents are the
    // replacement — covered in copilot.rs); reads keep serving seeded
    // policies with their steps, org-scoped.
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (owner, member, outsider, org, other_org) = seed_org(&pool, "esc", "owner").await;
    let ch1 = insert_channel(&pool, org, "slack").await;
    let ch2 = insert_channel(&pool, org, "email").await;
    let foreign_ch = insert_channel(&pool, other_org, "slack").await;
    let id = insert_policy(&pool, org, ch1, ch2).await;

    // Member cannot create; writer creates are 410 before any body
    // validation (foreign channel and empty steps are 410, not 400/422).
    let (status, _) = post(
        &app,
        "/api/v1/escalation-policies",
        bearer(member),
        &format!(r#"{{"name": "P", "steps": [{{"alert_channel_id": {ch1}}}]}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, body) = post(
        &app,
        "/api/v1/escalation-policies",
        bearer(owner),
        &format!(r#"{{"name": "P", "steps": [{{"alert_channel_id": {foreign_ch}}}]}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    let (status, _) = post(
        &app,
        "/api/v1/escalation-policies",
        bearer(owner),
        r#"{"name": "Empty", "steps": []}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);

    // Reads serve the seeded policy with steps ordered from 1.
    let (status, body) = get(
        &app,
        &format!("/api/v1/escalation-policies/{id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let fetched: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(fetched["steps"].as_array().unwrap().len(), 2);
    assert_eq!(fetched["steps"][0]["step_order"], serde_json::json!(1));
    assert_eq!(fetched["steps"][1]["delay_minutes"], serde_json::json!(15));
    let (status, _) = get(&app, "/api/v1/escalation-policies", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK);

    // Cross-tenant read is 404.
    let (status, _) = get(
        &app,
        &format!("/api/v1/escalation-policies/{id}"),
        bearer(outsider),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Manual patch/delete are 410 and leave the policy untouched.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/escalation-policies/{id}"),
        bearer(owner),
        &format!(r#"{{"steps": [{{"alert_channel_id": {ch2}, "delay_minutes": 5}}]}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/escalation-policies/{id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    let (status, body) = get(
        &app,
        &format!("/api/v1/escalation-policies/{id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let after: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(after["steps"].as_array().unwrap().len(), 2);
    assert_eq!(
        after["steps"][1]["alert_channel_id"],
        serde_json::json!(ch2)
    );
}

#[tokio::test]
async fn routing_rules_reads_simulate_and_isolation() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (owner, member, outsider, org, _other) = seed_org(&pool, "route", "owner").await;

    // R0/R1 (A6): manual rule writes are 410 for writers (member
    // writes stay 403). Seed the rules directly; copilot intents
    // write through insert_routing_rule_in_tx / update_routing_rule_in_tx.
    // 410 behaviour is covered by backend/tests/routing_rules_deprecation.rs.
    let (status, _) = post(
        &app,
        "/api/v1/routing-rules",
        bearer(member),
        r#"{"name": "R", "target_channel": "email"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = post(
        &app,
        "/api/v1/routing-rules",
        bearer(owner),
        r#"{"name": "crit", "priority": 10, "match_severity": "critical", "target_channel": "pagerduty", "target_config": {"service_id": "svc-1"}}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);

    let crit_id = i64::from(
        sqlx::query_scalar::<_, i32>(
            "INSERT INTO routing_rules (org_id, name, priority, match_severity, \
             target_channel, target_config_json, is_active) \
             VALUES ($1, 'crit', 10, 'critical', 'pagerduty', \
             $2, TRUE) RETURNING id",
        )
        .bind(org)
        .bind(r#"{"service_id":"svc-1"}"#)
        .fetch_one(&pool)
        .await
        .unwrap(),
    );
    let _all_id: i32 = sqlx::query_scalar(
        "INSERT INTO routing_rules (org_id, name, priority, target_channel, \
         target_config_json, is_active) \
         VALUES ($1, 'all', 50, 'email', $2, TRUE) RETURNING id",
    )
    .bind(org)
    .bind(r#"{"emails":["ops@example.com"]}"#)
    .fetch_one(&pool)
    .await
    .unwrap();

    // List orders by priority, then id; the critical rule echoes its
    // stored target_config.
    let (status, body) = get(&app, "/api/v1/routing-rules", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK);
    let list: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(
        list.as_array().unwrap()[0]["id"],
        serde_json::json!(crit_id)
    );
    assert_eq!(
        list.as_array().unwrap()[0]["target_config"]["service_id"],
        serde_json::json!("svc-1")
    );

    // Simulate: critical hits both rules, major hits only the catch-all.
    let (status, body) = post(
        &app,
        "/api/v1/routing-rules/simulate",
        bearer(member),
        r#"{"severity": "critical", "tags": []}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let sim: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(sim.as_array().unwrap().len(), 2);
    let (status, body) = post(
        &app,
        "/api/v1/routing-rules/simulate",
        bearer(member),
        r#"{"severity": "major", "tags": []}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let sim: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(sim.as_array().unwrap().len(), 1);

    // Cross-tenant read/patch are 404; member patch is 403; a
    // writer patch is 410 (deprecation) and leaves the row untouched.
    let (status, _) = get(
        &app,
        &format!("/api/v1/routing-rules/{crit_id}"),
        bearer(outsider),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/routing-rules/{crit_id}"),
        bearer(member),
        r#"{"priority": 1}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/routing-rules/{crit_id}"),
        bearer(owner),
        r#"{"priority": 1}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/routing-rules/{crit_id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::GONE);

    // The gated writes had no side effects.
    let (status, body) = get(
        &app,
        &format!("/api/v1/routing-rules/{crit_id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let kept: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(kept["priority"], serde_json::json!(10));
    assert_eq!(kept["match_severity"], serde_json::json!("critical"));
}

#[tokio::test]
async fn deployments_crud_and_correlate() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (owner, member, outsider, org, other_org) = seed_org(&pool, "dep", "owner").await;
    let monitor = insert_monitor(&pool, org, "api").await;
    let service: i32 = sqlx::query_scalar(
        "INSERT INTO services (org_id, name, slug) VALUES ($1, 'API', 'api') RETURNING id",
    )
    .bind(org)
    .fetch_one(&pool)
    .await
    .unwrap();
    let foreign_service: i32 = sqlx::query_scalar(
        "INSERT INTO services (org_id, name, slug) VALUES ($1, 'Other', 'other') RETURNING id",
    )
    .bind(other_org)
    .fetch_one(&pool)
    .await
    .unwrap();
    sqlx::query("INSERT INTO service_monitors (service_id, monitor_id) VALUES ($1, $2)")
        .bind(service)
        .bind(monitor)
        .execute(&pool)
        .await
        .unwrap();

    let (status, _) = post(
        &app,
        "/api/v1/deployments",
        bearer(member),
        r#"{"version": "v1"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    // Foreign service_id is 404, not a 201 leak.
    let (status, _) = post(
        &app,
        "/api/v1/deployments",
        bearer(owner),
        &format!(r#"{{"version": "v1", "service_id": {foreign_service}}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Defaults: production / succeeded / now.
    let (status, body) = post(
        &app,
        "/api/v1/deployments",
        bearer(owner),
        &format!(
            r#"{{"version": "v1.2.3", "service_id": {service}, "deployed_at": "2026-12-20T10:00:00Z"}}"#
        ),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let created: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(created["environment"], serde_json::json!("production"));
    assert_eq!(created["status"], serde_json::json!("succeeded"));
    let dep_id = created["id"].as_i64().unwrap();

    let (status, _) = get(
        &app,
        &format!("/api/v1/deployments/{dep_id}"),
        bearer(outsider),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Correlate: incident 30 min after the deployment (window 60).
    let incident_id: i32 = sqlx::query_scalar(
        "INSERT INTO incidents (org_id, monitor_id, title, started_at) \
         VALUES ($1, $2, 'API down', '2026-12-20T10:30:00Z') RETURNING id",
    )
    .bind(org)
    .bind(monitor)
    .fetch_one(&pool)
    .await
    .unwrap();
    let (status, body) = get(
        &app,
        &format!("/api/v1/deployments/correlate/{incident_id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let corr: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(corr["deployments"].as_array().unwrap().len(), 1);
    assert_eq!(corr["deployments"][0]["id"], serde_json::json!(dep_id));
    // A too-narrow window excludes it.
    let (status, body) = get(
        &app,
        &format!("/api/v1/deployments/correlate/{incident_id}?window_minutes=10"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let corr: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(corr["deployments"].as_array().unwrap().len(), 0);

    let (status, body) = patch(
        &app,
        &format!("/api/v1/deployments/{dep_id}"),
        bearer(owner),
        r#"{"status": "rolled_back"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let (status, _) = delete(
        &app,
        &format!("/api/v1/deployments/{dep_id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::NO_CONTENT);
}

#[tokio::test]
async fn slos_error_budget_priced_per_cycle_and_isolation() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (owner, member, outsider, org, _other) = seed_org(&pool, "slo", "owner").await;
    let monitor = insert_monitor(&pool, org, "api").await;

    let (status, _) = post(
        &app,
        "/api/v1/slos",
        bearer(member),
        &format!(r#"{{"name": "Avail", "monitor_id": {monitor}, "target_pct": 99.9}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // 99.9% over 30 days = 43.2 budget minutes. Two region rows at one
    // down stamp count as ONE down cycle (issue #185).
    insert_check(&pool, monitor, "down", Some(50), "2026-12-20T10:00:00Z").await;
    insert_check(&pool, monitor, "down", Some(60), "2026-12-20T10:00:00Z").await;
    insert_check(&pool, monitor, "up", Some(40), "2026-12-20T10:01:00Z").await;
    insert_check(&pool, monitor, "up", Some(40), "2026-12-20T10:02:00Z").await;

    // Manual SLO creation is deprecated (R0/R1): seed the SLO directly
    // and read the error-budget metrics through the still-live list
    // read. Write-side 410/403/404 semantics are covered by
    // slo_sla_deprecation.rs.
    let slo_id: i32 = sqlx::query_scalar(
        "INSERT INTO slo_targets (org_id, monitor_id, name, target_pct, window_days, \
         burn_rate_threshold) VALUES ($1, $2, 'Avail', 99.9, 30, 2.0) RETURNING id",
    )
    .bind(org)
    .bind(monitor)
    .fetch_one(&pool)
    .await
    .unwrap();

    let (status, body) = get(&app, "/api/v1/slos", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let rows: Vec<serde_json::Value> = serde_json::from_str(&body).unwrap();
    assert_eq!(rows.len(), 1);
    let listed = &rows[0];
    assert_eq!(listed["id"], serde_json::json!(slo_id));
    // 2 up stamps + 1 down stamp => 66.67% uptime; 43.2 - 1 cycle (60s) = 42.2.
    assert_eq!(
        listed["error_budget_total_minutes"],
        serde_json::json!(43.2)
    );
    assert_eq!(
        listed["error_budget_remaining_minutes"],
        serde_json::json!(42.2)
    );
    assert_eq!(listed["status"], serde_json::json!("warning"));

    // Foreign PATCH is 404 (org-scoped resolution precedes the 410
    // deprecation gate).
    let (status, _) = patch(
        &app,
        &format!("/api/v1/slos/{slo_id}"),
        bearer(outsider),
        r#"{"name": "Hijack"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
}

#[tokio::test]
async fn scorecards_report_and_csv_export() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (owner, member, outsider, org, _other) = seed_org(&pool, "card", "owner").await;
    let group: i32 = sqlx::query_scalar(
        "INSERT INTO monitor_groups (org_id, name, slug, color) \
         VALUES ($1, 'Core', 'core', '#3b82f6') RETURNING id",
    )
    .bind(org)
    .fetch_one(&pool)
    .await
    .unwrap();
    let monitor: i32 = sqlx::query_scalar(
        "INSERT INTO monitors (org_id, name, url, interval_seconds, group_id) \
         VALUES ($1, 'api', 'https://example.test', 60, $2) RETURNING id",
    )
    .bind(org)
    .bind(group)
    .fetch_one(&pool)
    .await
    .unwrap();
    // Current week (rolling 7 days back from now): 10 up stamps, 1 down.
    for minute in 0..10 {
        sqlx::query(
            "INSERT INTO check_results (monitor_id, status, latency_ms, checked_at) \
             VALUES ($1, 'up', 40, now() - make_interval(days => 1, mins => $2))",
        )
        .bind(monitor)
        .bind(minute)
        .execute(&pool)
        .await
        .unwrap();
    }
    sqlx::query(
        "INSERT INTO check_results (monitor_id, status, latency_ms, checked_at) \
         VALUES ($1, 'down', 50, now() - interval '1 day' - interval '2 hours')",
    )
    .bind(monitor)
    .execute(&pool)
    .await
    .unwrap();
    sqlx::query(
        "INSERT INTO incidents (org_id, monitor_id, title, started_at, resolved_at, \
         suppressed_by_dependency) VALUES ($1, $2, 'Blip', now() - interval '1 day', \
         now() - interval '1 day' + interval '30 minutes', FALSE)",
    )
    .bind(org)
    .bind(monitor)
    .execute(&pool)
    .await
    .unwrap();

    let (status, _) = get(&app, "/api/v1/scorecards?weeks=0", bearer(owner)).await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);

    let (status, body) = get(&app, "/api/v1/scorecards?weeks=1", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let report: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(report["weeks"], serde_json::json!(1));
    assert_eq!(report["weights"]["uptime"], serde_json::json!(40));
    let cards = report["scorecards"].as_array().unwrap();
    assert_eq!(cards.len(), 1);
    assert_eq!(cards[0]["name"], serde_json::json!("Core"));
    assert_eq!(cards[0]["monitor_count"], serde_json::json!(1));
    assert!(cards[0]["current_score"].is_number());

    // Cross-tenant gets its own (empty) report, never this org's data.
    let (status, body) = get(&app, "/api/v1/scorecards?weeks=1", bearer(outsider)).await;
    assert_eq!(status, StatusCode::OK);
    let report: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(report["scorecards"].as_array().unwrap().len(), 0);

    let (status, body) = get(
        &app,
        "/api/v1/scorecards/export.csv?weeks=1",
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(body.contains("scorecards_report"));
    assert!(body.contains("Core"));
}

#[tokio::test]
async fn anomalies_evaluate_detect_ack_and_isolation() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (owner, member, outsider, org, _other) = seed_org(&pool, "anom", "owner").await;
    let monitor = insert_monitor(&pool, org, "api").await;
    // Baseline: latencies 90..110 over the last 24h (relative to now).
    for (i, latency) in [90, 100, 110, 95, 105].iter().enumerate() {
        sqlx::query(
            "INSERT INTO check_results (monitor_id, status, latency_ms, checked_at) \
             VALUES ($1, 'up', $2, now() - make_interval(hours => $3))",
        )
        .bind(monitor)
        .bind(*latency)
        .bind(i32::try_from(i).unwrap() + 1)
        .execute(&pool)
        .await
        .unwrap();
    }

    let (status, _) = post(
        &app,
        "/api/v1/anomalies/rules",
        bearer(member),
        &format!(r#"{{"monitor_id": {monitor}}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    let (status, body) = post(
        &app,
        "/api/v1/anomalies/rules",
        bearer(owner),
        &format!(
            r#"{{"monitor_id": {monitor}, "z_score_threshold": 2.0, "baseline_window_hours": 24}}"#
        ),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let rule: serde_json::Value = serde_json::from_str(&body).unwrap();
    let rule_id = rule["id"].as_i64().unwrap();
    assert_eq!(rule["metric"], serde_json::json!("latency_ms"));

    let (status, _) = get(
        &app,
        &format!("/api/v1/anomalies/rules/{rule_id}"),
        bearer(outsider),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Observed 200 vs baseline mean 100, pstdev ~7.07 => z ~14: event.
    let (status, body) = post(
        &app,
        &format!("/api/v1/anomalies/evaluate/{monitor}"),
        bearer(owner),
        r#"{"observed_value": 200.0}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let eval: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(eval["events"].as_array().unwrap().len(), 1);
    let event_id = eval["events"][0]["id"].as_i64().unwrap();
    assert_eq!(eval["events"][0]["status"], serde_json::json!("open"));

    let (status, body) = get(&app, "/api/v1/anomalies/events", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK);
    let list: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(list["total"], serde_json::json!(1));

    // Ack is idempotent for writers; foreign ack is 404.
    let (status, body) = post(
        &app,
        &format!("/api/v1/anomalies/events/{event_id}/ack"),
        bearer(owner),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let (status, body) = post(
        &app,
        &format!("/api/v1/anomalies/events/{event_id}/ack"),
        bearer(member),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN, "{body}");
    // Re-ack by a writer is idempotent.
    let (status, body) = post(
        &app,
        &format!("/api/v1/anomalies/events/{event_id}/ack"),
        bearer(owner),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let (status, _) = post(
        &app,
        &format!("/api/v1/anomalies/events/{event_id}/ack"),
        bearer(outsider),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Patch + delete round-trip.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/anomalies/rules/{rule_id}"),
        bearer(owner),
        r#"{"is_active": false}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/anomalies/rules/{rule_id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::NO_CONTENT);
}

#[tokio::test]
async fn oncall_rotation_override_and_ics_feed() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (owner, member, outsider, _org, _other) = seed_org(&pool, "call", "owner").await;

    let (status, _) = post(
        &app,
        "/api/v1/oncall-schedules",
        bearer(member),
        r#"{"name": "Nope", "participants": [{"name": "A", "email": "a@example.com"}]}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    let (status, body) = post(
        &app,
        "/api/v1/oncall-schedules",
        bearer(owner),
        r#"{"name": "Primary", "rotation_type": "daily", "handoff_hour_utc": 9,
            "participants": [{"name": "Alice", "email": "alice@example.com"},
                             {"name": "Bob", "email": "bob@example.com"}]}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let schedule: serde_json::Value = serde_json::from_str(&body).unwrap();
    let schedule_id = schedule["id"].as_i64().unwrap();
    assert_eq!(schedule["participants"].as_array().unwrap().len(), 2);
    assert_eq!(schedule["has_calendar_token"], serde_json::json!(false));

    // Cross-tenant PATCH is 404 (no single-schedule GET exists).
    let (status, _) = patch(
        &app,
        &format!("/api/v1/oncall-schedules/{schedule_id}"),
        bearer(outsider),
        r#"{"name": "Hijack"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Current responder comes from the rotation (some participant).
    let (status, body) = get(
        &app,
        &format!("/api/v1/oncall-schedules/{schedule_id}/current"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let current: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(current["source"], serde_json::json!("rotation"));
    assert!(["Alice", "Bob"].contains(&current["responder"]["name"].as_str().unwrap()));

    // An override covering now wins.
    let (status, body) = post(
        &app,
        &format!("/api/v1/oncall-schedules/{schedule_id}/overrides"),
        bearer(owner),
        r#"{"responder_name": "Carol", "responder_email": "carol@example.com",
            "starts_at": "2020-01-01T00:00:00Z", "ends_at": "2999-01-01T00:00:00Z"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let (status, body) = get(
        &app,
        &format!("/api/v1/oncall-schedules/{schedule_id}/current"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let current: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(current["source"], serde_json::json!("override"));
    assert_eq!(current["responder"]["name"], serde_json::json!("Carol"));

    // Ends-before-starts is 422.
    let (status, _) = post(
        &app,
        &format!("/api/v1/oncall-schedules/{schedule_id}/overrides"),
        bearer(owner),
        r#"{"responder_name": "X", "responder_email": "x@example.com",
            "starts_at": "2999-01-01T00:00:00Z", "ends_at": "2020-01-01T00:00:00Z"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);

    // Mint a calendar token; the read now exposes only the boolean.
    let (status, body) = post(
        &app,
        &format!("/api/v1/oncall/schedules/{schedule_id}/calendar-token"),
        bearer(owner),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let token_doc: serde_json::Value = serde_json::from_str(&body).unwrap();
    let feed_token = token_doc["token"].as_str().unwrap().to_string();
    assert!(token_doc["feed_path"]
        .as_str()
        .unwrap()
        .ends_with(&format!("{feed_token}.ics")));
    // The list view exposes only the boolean, never the token itself.
    let (status, body) = get(&app, "/api/v1/oncall-schedules", bearer(member)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let schedules: serde_json::Value = serde_json::from_str(&body).unwrap();
    let schedule = schedules
        .as_array()
        .unwrap()
        .iter()
        .find(|s| s["id"].as_i64() == Some(schedule_id))
        .unwrap();
    assert_eq!(schedule["has_calendar_token"], serde_json::json!(true));
    assert!(schedule.get("calendar_token").is_none());

    // Public ICS feed: unauthenticated, no token in the body.
    let (status, body) = get(
        &app,
        &format!("/api/v1/oncall/calendar/{feed_token}.ics"),
        vec![],
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(body.contains("BEGIN:VCALENDAR"));
    assert!(body.contains("SUMMARY:On call: Carol"));
    assert!(!body.contains(&feed_token));
    let (status, _) = get(&app, "/api/v1/oncall/calendar/bogus-token.ics", vec![]).await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Revoke: idempotent, feed dies.
    let (status, _) = delete(
        &app,
        &format!("/api/v1/oncall/schedules/{schedule_id}/calendar-token"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::NO_CONTENT);
    let (status, _) = get(
        &app,
        &format!("/api/v1/oncall/calendar/{feed_token}.ics"),
        vec![],
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
}
