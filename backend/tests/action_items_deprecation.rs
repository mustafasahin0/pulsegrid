//! M7 R1 deprecation tests for `action_items` (deprecation wave 2,
//! A17): manual creation (POST) returns `410 Gone` pointing at the AI
//! `create_action_item` triage executor, while reads (list, summary,
//! get, incident scope) and the operator lifecycle (PATCH status
//! advance/complete, DELETE) keep working so existing and
//! agent-created items stay manageable until M8 removes the API.
//! The gate runs after `require_writer`, so members still get `403`
//! and unauthenticated writes get `401`; a `410` must not create a
//! row or record an audit entry. The `action_items` table is kept:
//! the agent executor inserts into it directly, bypassing this
//! handler.
//!
//! Postgres-gated: tests no-op unless `TEST_DATABASE_URL` is set,
//! using a per-binary isolated database (see `per_binary_pool`).

use std::net::SocketAddr;
use std::sync::Arc;
use tokio::sync::Mutex;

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
    action VARCHAR(64) NOT NULL,
    resource_type VARCHAR(32) NOT NULL,
    resource_id VARCHAR(64),
    metadata_json TEXT,
    ip_address VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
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
    regions_json TEXT NOT NULL DEFAULT '[\"us-east\"]',
    failure_threshold INTEGER NOT NULL DEFAULT 1,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_status TEXT,
    last_latency_ms INTEGER,
    last_checked_at TIMESTAMPTZ,
    claim_token TEXT,
    claim_worker_id TEXT,
    claim_expires_at TIMESTAMPTZ,
    escalation_policy_id INTEGER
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
    checked_at TIMESTAMPTZ NOT NULL DEFAULT now()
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
    acknowledged_at TIMESTAMPTZ,
    acknowledged_by INTEGER,
    suppressed_by_dependency BOOLEAN,
    fingerprint TEXT,
    current_escalation_step INTEGER NOT NULL DEFAULT 0,
    last_escalated_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS incident_updates (
    id SERIAL PRIMARY KEY,
    incident_id INTEGER NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    message TEXT NOT NULL,
    is_public BOOLEAN NOT NULL DEFAULT TRUE,
    status TEXT
);
CREATE TABLE IF NOT EXISTS monitor_dependencies (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    monitor_id INTEGER NOT NULL REFERENCES monitors(id) ON DELETE CASCADE,
    depends_on_monitor_id INTEGER NOT NULL REFERENCES monitors(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS deployments (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    service_id INTEGER,
    environment TEXT NOT NULL DEFAULT 'production',
    version TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'deployed',
    deployed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS service_monitors (
    id SERIAL PRIMARY KEY,
    service_id INTEGER NOT NULL,
    monitor_id INTEGER NOT NULL REFERENCES monitors(id) ON DELETE CASCADE,
    UNIQUE (service_id, monitor_id)
);
CREATE TABLE IF NOT EXISTS anomaly_events (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    monitor_id INTEGER NOT NULL REFERENCES monitors(id) ON DELETE CASCADE,
    observed_value DOUBLE PRECISION,
    baseline_mean DOUBLE PRECISION,
    baseline_stddev DOUBLE PRECISION,
    z_score DOUBLE PRECISION,
    status TEXT NOT NULL DEFAULT 'detected',
    detected_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS anomaly_rules (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
    name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runbooks (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    slug TEXT NOT NULL,
    trigger_monitor_id INTEGER REFERENCES monitors(id) ON DELETE SET NULL,
    auto_attach BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE TABLE IF NOT EXISTS incident_runbook_runs (
    id SERIAL PRIMARY KEY,
    incident_id INTEGER NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    runbook_id INTEGER NOT NULL REFERENCES runbooks(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'in_progress',
    UNIQUE (incident_id, runbook_id)
);
CREATE TABLE IF NOT EXISTS action_items (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    incident_id INTEGER REFERENCES incidents(id) ON DELETE SET NULL,
    postmortem_id INTEGER,
    owner_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    description TEXT,
    priority TEXT NOT NULL DEFAULT 'medium',
    status TEXT NOT NULL DEFAULT 'open',
    due_date DATE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS agent_investigations (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    incident_id INTEGER NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    triggered_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'completed',
    provider TEXT NOT NULL DEFAULT 'deterministic',
    model_name VARCHAR(128),
    fallback_reason VARCHAR(255),
    summary TEXT NOT NULL DEFAULT '',
    root_cause_hypothesis TEXT NOT NULL DEFAULT '',
    confidence_score INTEGER NOT NULL DEFAULT 0,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS agent_investigation_steps (
    id SERIAL PRIMARY KEY,
    investigation_id INTEGER NOT NULL REFERENCES agent_investigations(id) ON DELETE CASCADE,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    step_order INTEGER NOT NULL,
    tool_name VARCHAR(64) NOT NULL,
    status TEXT NOT NULL,
    summary TEXT NOT NULL,
    evidence_json TEXT NOT NULL DEFAULT '{}',
    duration_ms INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS agent_proposed_actions (
    id SERIAL PRIMARY KEY,
    investigation_id INTEGER NOT NULL REFERENCES agent_investigations(id) ON DELETE CASCADE,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    action_type VARCHAR(64) NOT NULL,
    title VARCHAR(255) NOT NULL,
    rationale TEXT NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'pending',
    decided_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    decided_at TIMESTAMPTZ,
    execution_result TEXT,
    executed_resource_id INTEGER,
    execution_source VARCHAR(16) NOT NULL DEFAULT 'human',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS ai_settings (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL UNIQUE REFERENCES organizations(id) ON DELETE CASCADE,
    enabled BOOLEAN NOT NULL DEFAULT FALSE,
    ai_first_ui BOOLEAN NOT NULL DEFAULT FALSE,
    model VARCHAR(128) NOT NULL DEFAULT 'gpt-4o-mini',
    base_url VARCHAR(2048),
    api_key_hash VARCHAR(128),
    autonomy VARCHAR(32) NOT NULL DEFAULT 'low_risk_auto',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS ai_runs (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    kind VARCHAR(32) NOT NULL DEFAULT 'triage',
    model VARCHAR(128),
    prompt_tokens INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    total_tokens INTEGER NOT NULL DEFAULT 0,
    cost_estimate DOUBLE PRECISION,
    fallback_reason VARCHAR(255),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS alert_silences (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name VARCHAR(120) NOT NULL,
    monitor_id INTEGER,
    match_severity VARCHAR(20),
    reason TEXT,
    starts_at TIMESTAMPTZ NOT NULL,
    ends_at TIMESTAMPTZ NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    suppressed_count INTEGER NOT NULL DEFAULT 0,
    created_by_id INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS escalation_policies (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name VARCHAR(120) NOT NULL,
    description TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS escalation_steps (
    id SERIAL PRIMARY KEY,
    policy_id INTEGER NOT NULL,
    step_order INTEGER NOT NULL,
    delay_minutes INTEGER NOT NULL DEFAULT 0,
    alert_channel_id INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS incident_roles (
    id SERIAL PRIMARY KEY,
    incident_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    role VARCHAR(20) NOT NULL,
    assigned_at TIMESTAMPTZ NOT NULL DEFAULT now()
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
    // The guard is returned and must be held for the test's whole
    // lifetime: dropping it on return let concurrent tests DROP SCHEMA
    // / TRUNCATE mid-request in another test, producing intermittent
    // 500s and missing rows.
    let guard = LOCK.lock().await;
    let pool = per_binary_pool().await?;
    sqlx::raw_sql("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
        .execute(&pool)
        .await
        .ok()?;
    sqlx::raw_sql(SCHEMA).execute(&pool).await.ok()?;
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
        "INSERT INTO users (email, hashed_password, full_name) VALUES ($1, 'x', $2) \
         RETURNING id",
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

async fn insert_monitor(pool: &PgPool, org_id: i32, name: &str, last_status: Option<&str>) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO monitors (org_id, name, url, last_status) VALUES ($1, $2, \
         'https://example.com', $3) RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .bind(last_status)
    .fetch_one(pool)
    .await
    .unwrap()
}

/// Incident that started one hour ago, still open and unacknowledged.
async fn insert_incident(
    pool: &PgPool,
    org_id: i32,
    monitor_id: Option<i32>,
    severity: &str,
) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO incidents (org_id, monitor_id, title, severity, status, started_at) \
         VALUES ($1, $2, 'Monitor down', $3, 'investigating', now() - interval '1 hour') \
         RETURNING id",
    )
    .bind(org_id)
    .bind(monitor_id)
    .bind(severity)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn insert_ai_settings(pool: &PgPool, org_id: i32, enabled: bool) {
    sqlx::query(
        "INSERT INTO ai_settings (org_id, enabled) VALUES ($1, $2) \
         ON CONFLICT (org_id) DO UPDATE SET enabled = EXCLUDED.enabled",
    )
    .bind(org_id)
    .bind(enabled)
    .execute(pool)
    .await
    .unwrap();
}

/// Seed an overdue open action item directly (manual creation via
/// the API is now 410), optionally linked to an incident.
async fn insert_action_item(
    pool: &PgPool,
    org_id: i32,
    incident_id: Option<i32>,
    title: &str,
) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO action_items \
         (org_id, incident_id, title, status, due_date) \
         VALUES ($1, $2, $3, 'open', DATE '2000-01-01') RETURNING id",
    )
    .bind(org_id)
    .bind(incident_id)
    .bind(title)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn action_item_count(pool: &PgPool, org_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM action_items WHERE org_id = $1")
        .bind(org_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn audit_count(pool: &PgPool) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM audit_logs")
        .fetch_one(pool)
        .await
        .unwrap()
}

fn assert_gone(body: &str) {
    assert!(
        body.contains("AI") && body.contains("/dashboard/agent-triage"),
        "410 must point at the AI create_action_item replacement: {body}"
    );
}

async fn trigger(
    app: &axum::Router,
    user_id: i32,
    incident_id: i32,
) -> (StatusCode, serde_json::Value) {
    let (status, body) = post(
        app,
        &format!("/api/v1/incidents/{incident_id}/investigations"),
        bearer(user_id),
        "",
    )
    .await;
    let parsed: serde_json::Value =
        serde_json::from_str(&body).unwrap_or_else(|_| serde_json::Value::Null);
    (status, parsed)
}

async fn first_action_id(pool: &PgPool, investigation_id: i32, action_type: &str) -> Option<i32> {
    sqlx::query_scalar::<_, i32>(
        "SELECT id FROM agent_proposed_actions \
         WHERE investigation_id = $1 AND action_type = $2 ORDER BY id ASC LIMIT 1",
    )
    .bind(investigation_id)
    .bind(action_type)
    .fetch_optional(pool)
    .await
    .unwrap()
}

async fn action_row(pool: &PgPool, action_id: i32) -> (String, Option<i32>) {
    sqlx::query_as::<_, (String, Option<i32>)>(
        "SELECT status, executed_resource_id FROM agent_proposed_actions WHERE id = $1",
    )
    .bind(action_id)
    .fetch_one(pool)
    .await
    .unwrap()
}

#[tokio::test]
async fn manual_create_is_gone_but_operator_lifecycle_still_works() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "owner@example.com", "Owner").await;
    let member = insert_user(&pool, "member@example.com", "Member").await;
    let org = insert_org(&pool, "Items Org", "items-org").await;
    insert_membership(&pool, owner, org, "owner").await;
    insert_membership(&pool, member, org, "member").await;
    let incident_id = insert_incident(&pool, org, None, "major").await;
    let item_id = insert_action_item(&pool, org, Some(incident_id), "Postmortem follow-up").await;

    // Manual create is 410 for a valid body and for an invalid one
    // alike: the deprecation gate runs before any body parsing or
    // side effects.
    let (status, body) = post(
        &app,
        "/api/v1/action-items",
        bearer(owner),
        r#"{"title": "Manual follow-up", "status": "open"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_gone(&body);
    let (status, _) = post(&app, "/api/v1/action-items", bearer(owner), "{}").await;
    assert_eq!(status, StatusCode::GONE);

    // Members stay RBAC-gated (403), unauthenticated writes get 401.
    let (status, _) = post(
        &app,
        "/api/v1/action-items",
        bearer(member),
        r#"{"title": "Member follow-up"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = post(&app, "/api/v1/action-items", vec![], r#"{"title": "Anon"}"#).await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    // No side effects from the gated writes.
    assert_eq!(action_item_count(&pool, org).await, 1);
    assert_eq!(audit_count(&pool).await, 0);

    // Reads still work: list, summary, get, incident scope.
    let (status, body) = get(&app, "/api/v1/action-items", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let rows: Vec<serde_json::Value> = serde_json::from_str(&body).unwrap();
    assert_eq!(rows.len(), 1);
    assert_eq!(rows[0]["title"], serde_json::json!("Postmortem follow-up"));
    let (status, body) = get(&app, "/api/v1/action-items/summary", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let summary: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(summary["overdue"], serde_json::json!(1));
    assert_eq!(summary["open"], serde_json::json!(1));
    let (status, body) = get(
        &app,
        &format!("/api/v1/action-items/{item_id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let (status, body) = get(
        &app,
        &format!("/api/v1/incidents/{incident_id}/action-items"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<Vec<serde_json::Value>>(&body)
            .unwrap()
            .len(),
        1
    );
    let (status, _) = get(&app, "/api/v1/action-items/999999", bearer(owner)).await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Completing via PATCH still works and stamps completed_at.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/action-items/{item_id}"),
        bearer(member),
        r#"{"status": "done"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, body) = patch(
        &app,
        &format!("/api/v1/action-items/{item_id}"),
        bearer(owner),
        r#"{"status": "done"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let done: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert!(done["completed_at"].is_string());
    let (status, body) = get(&app, "/api/v1/action-items/summary", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK);
    let summary: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(summary["overdue"], serde_json::json!(0));
    assert_eq!(summary["done"], serde_json::json!(1));

    // Unknown ids are 404 on writes, and DELETE still removes items.
    let (status, _) = patch(
        &app,
        "/api/v1/action-items/999999",
        bearer(owner),
        r#"{"status": "done"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/action-items/{item_id}"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/action-items/{item_id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::NO_CONTENT);
    assert_eq!(action_item_count(&pool, org).await, 0);
}

#[tokio::test]
async fn cross_tenant_reads_and_writes_are_not_found() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let writer_a = insert_user(&pool, "writer-a@example.com", "Writer A").await;
    let writer_b = insert_user(&pool, "writer-b@example.com", "Writer B").await;
    let org_a = insert_org(&pool, "Org A", "org-a").await;
    let org_b = insert_org(&pool, "Org B", "org-b").await;
    insert_membership(&pool, writer_a, org_a, "owner").await;
    insert_membership(&pool, writer_b, org_b, "owner").await;
    let incident_a = insert_incident(&pool, org_a, None, "major").await;
    let item_id = insert_action_item(&pool, org_a, Some(incident_a), "Org A follow-up").await;

    // Id-scoped reads and writes by Org B are 404, never a leak.
    let (status, _) = get(
        &app,
        &format!("/api/v1/action-items/{item_id}"),
        bearer(writer_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/action-items/{item_id}"),
        bearer(writer_b),
        r#"{"status": "done"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/action-items/{item_id}"),
        bearer(writer_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = get(
        &app,
        &format!("/api/v1/incidents/{incident_a}/action-items"),
        bearer(writer_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Create has no id to resolve, so a writer in another org gets
    // the same 410 (still no row created for either org).
    let (status, _) = post(
        &app,
        "/api/v1/action-items",
        bearer(writer_b),
        r#"{"title": "Org B follow-up"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);

    // Reads are isolated: Org B sees its own empty list and summary.
    let (status, body) = get(&app, "/api/v1/action-items", bearer(writer_b)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<Vec<serde_json::Value>>(&body)
            .unwrap()
            .len(),
        0
    );
    let (status, body) = get(&app, "/api/v1/action-items/summary", bearer(writer_b)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let summary: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(summary["open"], serde_json::json!(0));
    assert_eq!(summary["overdue"], serde_json::json!(0));

    // Nothing changed for Org A.
    assert_eq!(action_item_count(&pool, org_a).await, 1);
    assert_eq!(action_item_count(&pool, org_b).await, 0);
    assert_eq!(audit_count(&pool).await, 0);
}

#[tokio::test]
async fn agent_executor_still_creates_action_items() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner_id = insert_user(&pool, "owner@example.com", "Owner").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;
    insert_ai_settings(&pool, org_id, true).await;
    let monitor_id = insert_monitor(&pool, org_id, "edge", Some("down")).await;
    let incident_id = insert_incident(&pool, org_id, Some(monitor_id), "major").await;

    // Full-automatic triage: the create_action_item proposal executes
    // directly against the action_items table, bypassing the gated
    // HTTP handler.
    let (status, detail) = trigger(&app, owner_id, incident_id).await;
    assert_eq!(status, StatusCode::CREATED, "{detail}");
    let investigation_id = detail["id"].as_i64().unwrap() as i32;
    assert_eq!(detail["pending_action_count"], 0);

    let action_id = first_action_id(&pool, investigation_id, "create_action_item")
        .await
        .expect("create_action_item proposal");
    let (action_status, executed_resource_id) = action_row(&pool, action_id).await;
    assert_eq!(action_status, "approved");
    let resource_id = executed_resource_id.expect("action item id");
    let (row_org, row_incident, row_status): (i32, i32, String) =
        sqlx::query_as("SELECT org_id, incident_id, status FROM action_items WHERE id = $1")
            .bind(resource_id)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(row_org, org_id);
    assert_eq!(row_incident, incident_id);
    assert_eq!(row_status, "open");

    // The executor-created item is visible through the read API, and
    // manual creation is still 410 afterwards.
    let (status, body) = get(&app, "/api/v1/action-items", bearer(owner_id)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<Vec<serde_json::Value>>(&body)
            .unwrap()
            .len(),
        1
    );
    let (status, _) = post(
        &app,
        "/api/v1/action-items",
        bearer(owner_id),
        r#"{"title": "Manual follow-up"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    assert_eq!(action_item_count(&pool, org_id).await, 1);
}
