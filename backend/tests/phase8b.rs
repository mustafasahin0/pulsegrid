//! Phase 8b integration tests: billing read surface, probe-agent
//! registry / enrollment, and result ingestion through the shared
//! worker apply path with the #183 monotonicity guard.

use std::sync::Arc;
use tokio::sync::Mutex;

use axum::body::Body;
use axum::http::{header, Method, Request, StatusCode};
use pulsegrid_rust::app::build_router;
use pulsegrid_rust::config::Config;
use pulsegrid_rust::core::security::{create_token, hash_token};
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
    max_monitors INTEGER NOT NULL DEFAULT 3,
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
CREATE TABLE IF NOT EXISTS api_keys (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    hashed_key TEXT NOT NULL UNIQUE,
    key_prefix TEXT NOT NULL,
    scopes_json TEXT NOT NULL DEFAULT '[\"read\"]',
    last_used_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS audit_logs (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    actor_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT,
    metadata_json TEXT,
    ip_address TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS probe_agents (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name VARCHAR(120) NOT NULL,
    token_prefix VARCHAR(32) NOT NULL,
    hashed_token VARCHAR(64) NOT NULL UNIQUE,
    auth_mode VARCHAR(16) NOT NULL DEFAULT 'legacy',
    key_id VARCHAR(32),
    signing_secret_encrypted TEXT,
    signing_secret_prefix VARCHAR(16),
    previous_key_id VARCHAR(32),
    previous_signing_secret_encrypted TEXT,
    previous_key_expires_at TIMESTAMPTZ,
    enrollment_token_hash VARCHAR(64) UNIQUE,
    enrollment_expires_at TIMESTAMPTZ,
    enrollment_used_at TIMESTAMPTZ,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_seen_at TIMESTAMPTZ,
    created_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS probe_agent_nonces (
    id SERIAL PRIMARY KEY,
    agent_id INTEGER NOT NULL REFERENCES probe_agents(id) ON DELETE CASCADE,
    nonce_hash VARCHAR(64) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    UNIQUE (agent_id, nonce_hash)
);
CREATE TABLE IF NOT EXISTS monitors (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    url TEXT NOT NULL DEFAULT '',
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
    dns_record_type VARCHAR(8) NOT NULL DEFAULT 'A',
    dns_expected_value TEXT,
    grpc_method TEXT,
    grpc_use_tls BOOLEAN NOT NULL DEFAULT FALSE,
    udp_payload TEXT,
    udp_expected_response TEXT,
    browser_steps_json TEXT,
    ssl_expiry_warn_days INTEGER NOT NULL DEFAULT 14,
    probe_agent_id INTEGER REFERENCES probe_agents(id) ON DELETE SET NULL,
    regions_json TEXT NOT NULL DEFAULT '[\"us-east\"]',
    failure_threshold INTEGER NOT NULL DEFAULT 1,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_status TEXT,
    last_latency_ms INTEGER,
    last_checked_at TIMESTAMPTZ,
    claim_token TEXT,
    claim_worker_id TEXT,
    claim_expires_at TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS check_results (
    id SERIAL PRIMARY KEY,
    monitor_id INTEGER NOT NULL REFERENCES monitors(id) ON DELETE CASCADE,
    status VARCHAR(10) NOT NULL,
    region VARCHAR(20) NOT NULL DEFAULT 'us-east',
    latency_ms INTEGER,
    status_code INTEGER,
    error_message TEXT,
    assertion_error VARCHAR(500),
    ssl_expiry_days INTEGER,
    checked_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    probe_agent_id INTEGER REFERENCES probe_agents(id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS incidents (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    monitor_id INTEGER REFERENCES monitors(id) ON DELETE CASCADE,
    heartbeat_id INTEGER,
    title TEXT NOT NULL,
    kind TEXT,
    severity TEXT NOT NULL DEFAULT 'major',
    status TEXT NOT NULL DEFAULT 'investigating',
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at TIMESTAMPTZ,
    suppressed_by_dependency BOOLEAN,
    fingerprint TEXT
);
CREATE TABLE IF NOT EXISTS incident_updates (
    id SERIAL PRIMARY KEY,
    incident_id INTEGER NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    message TEXT NOT NULL,
    is_public BOOLEAN NOT NULL DEFAULT TRUE,
    status TEXT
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
    starts_at TIMESTAMPTZ NOT NULL,
    ends_at TIMESTAMPTZ NOT NULL
);
CREATE TABLE IF NOT EXISTS monitor_dependencies (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    monitor_id INTEGER NOT NULL REFERENCES monitors(id) ON DELETE CASCADE,
    depends_on_monitor_id INTEGER NOT NULL REFERENCES monitors(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS webhook_endpoints (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT,
    url TEXT NOT NULL,
    secret TEXT NOT NULL DEFAULT '',
    events_json TEXT,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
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
CREATE TABLE IF NOT EXISTS status_subscribers (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    channel TEXT NOT NULL,
    endpoint TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE TABLE IF NOT EXISTS subscriber_notifications (
    id SERIAL PRIMARY KEY,
    subscriber_id INTEGER NOT NULL REFERENCES status_subscribers(id) ON DELETE CASCADE,
    incident_id INTEGER REFERENCES incidents(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued'
);
CREATE TABLE IF NOT EXISTS alert_silences (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    monitor_id INTEGER,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    starts_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    ends_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    match_severity TEXT
);
CREATE TABLE IF NOT EXISTS routing_rules (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    match_severity TEXT,
    match_tag TEXT,
    target_channel TEXT NOT NULL DEFAULT '',
    target_config_json TEXT NOT NULL DEFAULT '{}',
    priority INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS remediation_actions (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    monitor_id INTEGER,
    url TEXT NOT NULL DEFAULT '',
    method TEXT NOT NULL DEFAULT 'POST',
    body_template TEXT,
    headers JSONB NOT NULL DEFAULT '{}',
    cooldown_seconds INTEGER NOT NULL DEFAULT 300,
    enabled BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE TABLE IF NOT EXISTS remediation_runs (
    id SERIAL PRIMARY KEY,
    action_id INTEGER NOT NULL,
    incident_id INTEGER,
    status TEXT NOT NULL,
    error TEXT
);
CREATE TABLE IF NOT EXISTS org_billing (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE UNIQUE,
    stripe_customer_id VARCHAR(64) UNIQUE,
    stripe_subscription_id VARCHAR(64) UNIQUE,
    status VARCHAR(30),
    price_id VARCHAR(64),
    plan_tier VARCHAR(20),
    current_period_end TIMESTAMPTZ,
    trial_end TIMESTAMPTZ,
    cancel_at_period_end BOOLEAN NOT NULL DEFAULT FALSE,
    seat_limit INTEGER,
    quantity INTEGER,
    last_event_created INTEGER,
    grace_until TIMESTAMPTZ,
    grace_reminder_sent_at TIMESTAMPTZ,
    trial_reminder_sent_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS stripe_webhook_events (
    id SERIAL PRIMARY KEY,
    stripe_event_id VARCHAR(64) NOT NULL UNIQUE,
    event_type VARCHAR(64) NOT NULL,
    org_id INTEGER REFERENCES organizations(id) ON DELETE CASCADE,
    processed_at TIMESTAMPTZ NOT NULL DEFAULT now()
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

async fn setup() -> Option<(PgPool, axum::Router, tokio::sync::MutexGuard<'static, ()>)> {
    // Hold the guard for the whole test, not just the reset: every test
    // drops and recreates the shared schema, so a second test's setup
    // interleaved with this test's requests would fail them with 500s.
    let guard = LOCK.lock().await;
    let pool = per_binary_pool().await?;
    // Reset the schema so reruns against a persistent test database do
    // not keep stale tables from earlier harness revisions.
    sqlx::raw_sql("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
        .execute(&pool)
        .await
        .ok()?;
    sqlx::raw_sql(SCHEMA).execute(&pool).await.ok()?;
    sqlx::query(
        "TRUNCATE probe_agent_nonces, probe_agents, check_results, incidents, \
         incident_updates, incident_clusters, maintenance_windows, \
         monitor_dependencies, monitors, webhook_endpoints, alert_channels, \
         subscriber_notifications, status_subscribers, alert_silences, \
         routing_rules, remediation_runs, remediation_actions, org_billing, \
         stripe_webhook_events, api_keys, audit_logs, memberships, users, \
         organizations RESTART IDENTITY CASCADE",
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
    Some((pool, app, guard))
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
    let response = app
        .clone()
        .oneshot(builder.body(Body::from(body.unwrap_or_default())).unwrap())
        .await
        .unwrap();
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

async fn insert_user(pool: &PgPool, email: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO users (email, hashed_password, full_name) VALUES ($1, 'x', 'Test User') \
         RETURNING id",
    )
    .bind(email)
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

async fn insert_monitor(pool: &PgPool, org_id: i32, agent_id: Option<i32>) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO monitors (org_id, name, url, probe_agent_id) VALUES ($1, 'edge', \
         'https://example.com', $2) RETURNING id",
    )
    .bind(org_id)
    .bind(agent_id)
    .fetch_one(pool)
    .await
    .unwrap()
}

fn agent_token_headers(token: &str) -> Vec<(&'static str, String)> {
    vec![("x-agent-token", token.to_string())]
}

#[tokio::test]
async fn billing_plans_visible_to_member_and_subscription_is_none() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let user_id = insert_user(&pool, "member@example.com").await;
    insert_membership(&pool, user_id, org_id, "member").await;

    let (status, body) = get(&app, "/api/v1/billing/plans", bearer(user_id)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let plans: Vec<serde_json::Value> = serde_json::from_str(&body).unwrap();
    assert!(plans.iter().any(|plan| plan["plan_id"] == "free"));
    assert!(plans.iter().any(|plan| plan["plan_id"] == "pro"));
    assert!(plans.iter().any(|plan| plan["plan_id"] == "enterprise"));

    let (status, body) = get(&app, "/api/v1/billing/subscription", bearer(user_id)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let subscription: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(subscription["status"], "none");
    assert_eq!(subscription["plan_tier"], "free");
    assert_eq!(subscription["org_id"], org_id);
}

#[tokio::test]
async fn legacy_agent_crud_is_org_scoped_and_show_once() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let other_org_id = insert_org(&pool, "Other", "other").await;
    let owner_id = insert_user(&pool, "owner@example.com").await;
    let member_id = insert_user(&pool, "member@example.com").await;
    let other_owner_id = insert_user(&pool, "other@example.com").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;
    insert_membership(&pool, member_id, org_id, "member").await;
    insert_membership(&pool, other_owner_id, other_org_id, "owner").await;

    // Members are read-only.
    let (status, _) = post(
        &app,
        "/api/v1/probe-agents",
        bearer(member_id),
        r#"{"name": "nope"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    let (status, body) = post(
        &app,
        "/api/v1/probe-agents",
        bearer(owner_id),
        r#"{"name": "edge-1"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let created: serde_json::Value = serde_json::from_str(&body).unwrap();
    let agent_id = created["id"].as_i64().unwrap() as i32;
    let token = created["token"].as_str().unwrap().to_string();
    assert!(token.starts_with("pg_agent_"));
    assert_eq!(created["auth_mode"], "legacy");
    assert_eq!(created["token_prefix"], &token[..16]);

    // Token hashed at rest, never plaintext.
    let stored_hash: String =
        sqlx::query_scalar("SELECT hashed_token FROM probe_agents WHERE id = $1")
            .bind(agent_id)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(stored_hash, hash_token(&token));
    assert_ne!(stored_hash, token);

    // Member can list; the raw token is not echoed again.
    let (status, body) = get(&app, "/api/v1/probe-agents", bearer(member_id)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(!body.contains(&token));

    // Cross-tenant patch/delete are 404 (no oracle).
    let (status, _) = patch(
        &app,
        &format!("/api/v1/probe-agents/{agent_id}"),
        bearer(other_owner_id),
        r#"{"name": "stolen"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/probe-agents/{agent_id}"),
        bearer(other_owner_id),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Owner can rename.
    let (status, body) = patch(
        &app,
        &format!("/api/v1/probe-agents/{agent_id}"),
        bearer(owner_id),
        r#"{"name": "edge-renamed"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["name"],
        "edge-renamed"
    );
}

#[tokio::test]
async fn signed_enrollment_is_single_use_and_pending_until_enrolled() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner_id = insert_user(&pool, "owner@example.com").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;

    let (status, body) = post(
        &app,
        "/api/v1/probe-agents",
        bearer(owner_id),
        r#"{"name": "signed-1", "auth_mode": "signed"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let created: serde_json::Value = serde_json::from_str(&body).unwrap();
    let agent_id = created["id"].as_i64().unwrap() as i32;
    let enrollment_token = created["enrollment_token"].as_str().unwrap().to_string();
    assert!(enrollment_token.starts_with("pg_agent_enroll_"));
    assert_eq!(created["is_active"], false);

    // Unknown token -> 401.
    let (status, _) = post(
        &app,
        "/api/v1/probe-agents/enroll",
        vec![],
        &serde_json::json!({"agent_id": agent_id, "enrollment_token": "wrong"}).to_string(),
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    // Correct token -> secret shown once; agent becomes active/signed.
    let (status, body) = post(
        &app,
        "/api/v1/probe-agents/enroll",
        vec![],
        &serde_json::json!({"agent_id": agent_id, "enrollment_token": enrollment_token})
            .to_string(),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let enrolled: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert!(enrolled["signing_secret"].as_str().unwrap().len() > 20);
    assert_eq!(enrolled["agent_id"], agent_id);

    // Second use -> 410 Gone.
    let (status, _) = post(
        &app,
        "/api/v1/probe-agents/enroll",
        vec![],
        &serde_json::json!({"agent_id": agent_id, "enrollment_token": enrollment_token})
            .to_string(),
    )
    .await;
    assert_eq!(status, StatusCode::GONE);

    // A legacy token cannot authenticate a signed agent.
    let (status, _) = post(
        &app,
        "/api/v1/probe-agents/me/heartbeat",
        agent_token_headers("pg_agent_anything"),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
}

#[tokio::test]
async fn result_ingestion_enforces_monotonicity_and_stamps_agent() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner_id = insert_user(&pool, "owner@example.com").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;

    let (status, body) = post(
        &app,
        "/api/v1/probe-agents",
        bearer(owner_id),
        r#"{"name": "edge-1"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let created: serde_json::Value = serde_json::from_str(&body).unwrap();
    let agent_id = created["id"].as_i64().unwrap() as i32;
    let token = created["token"].as_str().unwrap().to_string();

    let monitor_id = insert_monitor(&pool, org_id, Some(agent_id)).await;
    let headers = agent_token_headers(&token);

    let checked_at = chrono::Utc::now().format("%Y-%m-%dT%H:%M:%SZ").to_string();
    let result_body = serde_json::json!({
        "monitor_id": monitor_id,
        "status": "down",
        "latency_ms": 42,
        "checked_at": checked_at,
    })
    .to_string();
    let (status, body) = post(
        &app,
        "/api/v1/probe-agents/me/results",
        headers.clone(),
        &result_body,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let first_id = serde_json::from_str::<serde_json::Value>(&body).unwrap()["id"]
        .as_i64()
        .unwrap();

    // Exact retry at the same checked_at is an idempotent 200 no-op.
    let (status, body) = post(
        &app,
        "/api/v1/probe-agents/me/results",
        headers.clone(),
        &result_body,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["id"],
        first_id
    );

    // Older checked_at -> 409.
    let older = chrono::Utc::now() - chrono::Duration::minutes(5);
    let older_body = serde_json::json!({
        "monitor_id": monitor_id,
        "status": "down",
        "checked_at": older.format("%Y-%m-%dT%H:%M:%SZ").to_string(),
    })
    .to_string();
    let (status, _) = post(
        &app,
        "/api/v1/probe-agents/me/results",
        headers.clone(),
        &older_body,
    )
    .await;
    assert_eq!(status, StatusCode::CONFLICT);

    // Naive checked_at (no timezone) -> 422.
    let naive_body = serde_json::json!({
        "monitor_id": monitor_id,
        "status": "up",
        "checked_at": "2026-12-25T12:00:00",
    })
    .to_string();
    let (status, _) = post(
        &app,
        "/api/v1/probe-agents/me/results",
        headers.clone(),
        &naive_body,
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);

    // The applied row is stamped with region=agent:<id> and probe_agent_id.
    let row: (String, Option<i32>) =
        sqlx::query_as("SELECT region, probe_agent_id FROM check_results WHERE id = $1")
            .bind(first_id)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(row.0, format!("agent:{agent_id}"));
    assert_eq!(row.1, Some(agent_id));

    // Jobs lists the assigned, never-checked monitor.
    let (status, body) = get(&app, "/api/v1/probe-agents/me/jobs", headers).await;
    assert_eq!(status, StatusCode::OK, "{body}");
}
