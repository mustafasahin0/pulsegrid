//! Integration tests for the AI Copilot command bar (agentic autonomy
//! core): execute-on-create intents (monitor, heartbeat, maintenance
//! window, silence) through the normal write paths, search/navigate
//! resolution, the `ai_settings.enabled` kill switch, SSRF rejection
//! before any write, org isolation, and RBAC. No confirm/discard
//! round-trip exists anymore.

use std::sync::Arc;
use tokio::sync::Mutex;

use std::net::SocketAddr;

use axum::body::Body;
use axum::extract::ConnectInfo;
use axum::http::{header, Method, Request, StatusCode};
use pulsegrid_rust::app::build_router;
use pulsegrid_rust::config::Config;
use pulsegrid_rust::core::security::{create_token, hash_token};
use pulsegrid_rust::state::AppState;
use serde_json::{json, Value};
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
CREATE TABLE IF NOT EXISTS monitors (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    method TEXT NOT NULL DEFAULT 'GET',
    interval_seconds INTEGER NOT NULL DEFAULT 60,
    timeout_ms INTEGER NOT NULL DEFAULT 5000,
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
    ssl_expiry_warn_days INTEGER,
    escalation_policy_id INTEGER,
    probe_agent_id INTEGER,
    regions_json TEXT,
    failure_threshold INTEGER NOT NULL DEFAULT 3,
    group_id INTEGER,
    tags TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_status TEXT,
    last_latency_ms INTEGER,
    last_checked_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (org_id, name)
);
CREATE TABLE IF NOT EXISTS monitor_revisions (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
    monitor_id INTEGER NOT NULL,
    version INTEGER NOT NULL,
    snapshot TEXT NOT NULL,
    changed_by_id INTEGER,
    change_summary TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (monitor_id, version)
);
CREATE TABLE IF NOT EXISTS monitor_groups (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    slug TEXT NOT NULL,
    description TEXT,
    color TEXT NOT NULL DEFAULT '#3b82f6',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (org_id, slug)
);
CREATE TABLE IF NOT EXISTS monitor_dependencies (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
    monitor_id INTEGER NOT NULL,
    depends_on_monitor_id INTEGER NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (monitor_id, depends_on_monitor_id)
);
CREATE TABLE IF NOT EXISTS check_results (
    id SERIAL PRIMARY KEY,
    monitor_id INTEGER NOT NULL REFERENCES monitors(id) ON DELETE CASCADE,
    status TEXT NOT NULL,
    region TEXT NOT NULL,
    latency_ms INTEGER,
    status_code INTEGER,
    error_message TEXT,
    assertion_error TEXT,
    ssl_expiry_days INTEGER,
    checked_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS probe_agents (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS copilot_commands (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    kind TEXT NOT NULL,
    prompt TEXT NOT NULL,
    draft JSONB NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    fallback BOOLEAN NOT NULL DEFAULT FALSE,
    fallback_reason TEXT,
    hint TEXT,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS ai_runs (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
    kind TEXT NOT NULL DEFAULT 'triage',
    model TEXT,
    prompt_tokens INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    total_tokens INTEGER NOT NULL DEFAULT 0,
    cost_estimate DOUBLE PRECISION,
    fallback_reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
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

CREATE TABLE IF NOT EXISTS ai_settings (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL UNIQUE,
    enabled BOOLEAN NOT NULL DEFAULT FALSE,
    ai_first_ui BOOLEAN NOT NULL DEFAULT FALSE,
    model VARCHAR(128) NOT NULL DEFAULT 'gpt-4o-mini',
    base_url VARCHAR(2048),
    api_key_hash VARCHAR(128),
    autonomy VARCHAR(32) NOT NULL DEFAULT 'full_auto',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS heartbeats (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
    name VARCHAR(120) NOT NULL,
    token VARCHAR(64) NOT NULL,
    expected_interval_seconds INTEGER NOT NULL DEFAULT 3600,
    grace_seconds INTEGER NOT NULL DEFAULT 60,
    status VARCHAR(10) NOT NULL DEFAULT 'pending',
    last_ping_at TIMESTAMPTZ,
    last_ping_ip VARCHAR(64),
    last_payload TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Minimal child tables, only the FK columns matter: the delete tests
-- prove production ON DELETE CASCADE semantics for monitors and
-- heartbeats (the baseline migration declares the same cascades).
CREATE TABLE IF NOT EXISTS browser_runs (
    id SERIAL PRIMARY KEY,
    monitor_id INTEGER NOT NULL REFERENCES monitors(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS incidents (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
    monitor_id INTEGER REFERENCES monitors(id) ON DELETE CASCADE,
    heartbeat_id INTEGER REFERENCES heartbeats(id) ON DELETE CASCADE,
    title TEXT NOT NULL DEFAULT '',
    severity TEXT NOT NULL DEFAULT 'major',
    status TEXT NOT NULL DEFAULT 'open',
    fingerprint TEXT,
    suppressed_by_dependency BOOLEAN NOT NULL DEFAULT FALSE,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at TIMESTAMPTZ,
    acknowledged_at TIMESTAMPTZ,
    acknowledged_by INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS runbooks (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
    name VARCHAR(120) NOT NULL,
    slug VARCHAR(120) NOT NULL,
    description TEXT,
    steps_json TEXT NOT NULL DEFAULT '[]',
    trigger_monitor_id INTEGER,
    auto_attach BOOLEAN NOT NULL DEFAULT FALSE,
    created_by_id INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (org_id, slug)
);
CREATE TABLE IF NOT EXISTS slo_targets (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
    monitor_id INTEGER NOT NULL,
    name VARCHAR(120) NOT NULL,
    target_pct DOUBLE PRECISION NOT NULL,
    window_days INTEGER NOT NULL DEFAULT 30,
    burn_rate_threshold DOUBLE PRECISION NOT NULL DEFAULT 2.0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (monitor_id, name)
);
CREATE TABLE IF NOT EXISTS sla_policies (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
    severity VARCHAR(20) NOT NULL,
    ack_target_minutes INTEGER NOT NULL DEFAULT 15,
    resolve_target_minutes INTEGER NOT NULL DEFAULT 120,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (org_id, severity)
);
CREATE TABLE IF NOT EXISTS incident_comments (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
    incident_id INTEGER NOT NULL,
    author_id INTEGER,
    body TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    edited_at TIMESTAMPTZ,
    deleted_at TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS incident_comment_mentions (
    id SERIAL PRIMARY KEY,
    comment_id INTEGER NOT NULL,
    org_id INTEGER NOT NULL,
    mentioned_user_id INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS maintenance_windows (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
    monitor_id INTEGER,
    title VARCHAR(255) NOT NULL,
    starts_at TIMESTAMPTZ NOT NULL,
    ends_at TIMESTAMPTZ NOT NULL,
    created_by INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    recurrence VARCHAR(16) NOT NULL DEFAULT 'none',
    recurrence_interval INTEGER NOT NULL DEFAULT 1,
    recurrence_days VARCHAR(64),
    recurrence_until TIMESTAMPTZ,
    parent_id INTEGER,
    is_public BOOLEAN NOT NULL DEFAULT TRUE,
    notify_subscribers BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_maintenance_occurrence_parent_start
    ON maintenance_windows (parent_id, starts_at);
CREATE TABLE IF NOT EXISTS maintenance_notices (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
    window_id INTEGER NOT NULL,
    kind VARCHAR(20) NOT NULL,
    scheduled_for TIMESTAMPTZ NOT NULL,
    status VARCHAR(16) NOT NULL DEFAULT 'pending',
    sent_at TIMESTAMPTZ,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (window_id, kind)
);
CREATE TABLE IF NOT EXISTS alert_silences (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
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
CREATE TABLE IF NOT EXISTS alert_channels (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
    type VARCHAR(10) NOT NULL,
    config_json TEXT NOT NULL DEFAULT '{}',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    active_hours_json TEXT,
    secrets_json TEXT
);
CREATE TABLE IF NOT EXISTS escalation_policies (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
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
CREATE TABLE IF NOT EXISTS routing_rules (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
    name VARCHAR(120) NOT NULL,
    priority INTEGER NOT NULL DEFAULT 100,
    match_severity VARCHAR(20),
    match_tag VARCHAR(120),
    target_channel VARCHAR(40) NOT NULL DEFAULT 'email',
    target_config_json TEXT NOT NULL DEFAULT '{}',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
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
    service_id INTEGER NOT NULL REFERENCES services(id) ON DELETE CASCADE,
    monitor_id INTEGER NOT NULL REFERENCES monitors(id) ON DELETE CASCADE,
    UNIQUE (service_id, monitor_id)
);
CREATE TABLE IF NOT EXISTS oncall_schedules (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name VARCHAR(120) NOT NULL,
    timezone VARCHAR(64) NOT NULL DEFAULT 'UTC',
    rotation_type VARCHAR(16) NOT NULL DEFAULT 'weekly',
    handoff_hour_utc INTEGER NOT NULL DEFAULT 9,
    participants_json TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    calendar_token VARCHAR(64)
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

async fn fresh_pool() -> Option<PgPool> {
    let pool = per_binary_pool().await?;
    sqlx::raw_sql(SCHEMA).execute(&pool).await.ok()?;
    sqlx::query(
        "TRUNCATE organizations, users, memberships, api_keys, monitors, monitor_revisions, \
         monitor_groups, monitor_dependencies, check_results, probe_agents, copilot_commands, ai_runs, audit_logs, \
         ai_settings, heartbeats, maintenance_windows, maintenance_notices, alert_silences, \
         browser_runs, incidents, runbooks, slo_targets, sla_policies, incident_comments, \
         incident_comment_mentions, alert_channels, escalation_policies, escalation_steps, routing_rules, \
         services, service_monitors, oncall_schedules \
         RESTART IDENTITY CASCADE",
    )
    .execute(&pool)
    .await
    .ok()?;
    Some(pool)
}

async fn setup() -> Option<(PgPool, axum::Router)> {
    setup_with_config(fresh_pool().await?, Config::default()).await
}

async fn setup_with_config(pool: PgPool, config: Config) -> Option<(PgPool, axum::Router)> {
    let config = Config {
        secret_key: Some(SECRET.to_string()),
        redis_url: None,
        ..config
    };
    let app = build_router(Arc::new(AppState::new(config, Some(pool.clone()))));
    Some((pool, app))
}

/// Start an OpenAI-compatible chat-completions stub on `127.0.0.1:0`
/// that always returns the given copilot draft as its assistant
/// content. Returns the full endpoint URL and the server handle (abort
/// it when the test ends).
async fn start_llm_stub(
    draft: serde_json::Value,
) -> (String, tokio::task::JoinHandle<std::io::Result<()>>) {
    use axum::{response::IntoResponse, routing::post};
    let content = serde_json::json!({
        "kind": draft["kind"].clone(),
        "draft": draft["draft"].clone(),
    })
    .to_string();
    let body = serde_json::json!({
        "id": "chatcmpl-stub",
        "object": "chat.completion",
        "model": "stub",
        "choices": [
            { "index": 0, "message": { "role": "assistant", "content": content }, "finish_reason": "stop" }
        ],
        "usage": { "prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2 },
    })
    .to_string();
    let handler = move |_: axum::extract::Json<serde_json::Value>| {
        let body = body.clone();
        async move { body.into_response() }
    };
    let app = axum::Router::new().route("/v1/chat/completions", post(handler));
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let port = listener.local_addr().unwrap().port();
    let handle = tokio::spawn(async move { axum::serve(listener, app).await });
    (
        format!("http://127.0.0.1:{port}/v1/chat/completions"),
        handle,
    )
}

/// Like [`setup`], but with a configured LLM stub so edit/delete kinds
/// resolve through the real LLM path instead of the fallback. The SSRF
/// config opts out only the stub host (`127.0.0.1`), so monitor URL
/// changes to other private addresses stay blocked. Builds on an
/// already-prepared pool so callers can seed rows (and read their ids)
/// before the draft is fixed.
async fn setup_llm_on_pool(
    pool: PgPool,
    draft: serde_json::Value,
) -> Option<(
    PgPool,
    axum::Router,
    tokio::task::JoinHandle<std::io::Result<()>>,
)> {
    let (url, handle) = start_llm_stub(draft).await;
    let mut ssrf = pulsegrid_rust::core::ssrf::SsrfConfig::default();
    ssrf.allowed_hosts.push("127.0.0.1".to_string());
    let config = Config {
        agent_llm_api_url: url,
        agent_llm_api_key: "test-stub-key".to_string(),
        agent_llm_model: "stub-model".to_string(),
        ssrf,
        ..Config::default()
    };
    let Some((pool, app)) = setup_with_config(pool, config).await else {
        handle.abort();
        return None;
    };
    Some((pool, app, handle))
}

async fn setup_llm(
    draft: serde_json::Value,
) -> Option<(
    PgPool,
    axum::Router,
    tokio::task::JoinHandle<std::io::Result<()>>,
)> {
    setup_llm_on_pool(fresh_pool().await?, draft).await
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

fn api_key_headers(raw_key: &str) -> Vec<(&'static str, String)> {
    vec![("X-API-Key", raw_key.to_string())]
}

async fn insert_api_key(pool: &PgPool, org_id: i32, raw_key: &str) {
    sqlx::query(
        "INSERT INTO api_keys (org_id, name, hashed_key, key_prefix, scopes_json) \
         VALUES ($1, 'fixture', $2, $3, $4)",
    )
    .bind(org_id)
    .bind(hash_token(raw_key))
    .bind(&raw_key[..16])
    .bind(r#"["read", "write"]"#)
    .execute(pool)
    .await
    .unwrap();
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

#[allow(dead_code)]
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

#[allow(dead_code)]
async fn patch(
    app: &axum::Router,
    path: &str,
    headers: Vec<(&str, String)>,
    body: &str,
) -> (StatusCode, String) {
    request(app, Method::PATCH, path, headers, Some(body.to_string())).await
}

#[allow(dead_code)]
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
        "INSERT INTO users (email, hashed_password) VALUES ($1, 'x') RETURNING id",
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

async fn seed(pool: &PgPool) -> (i32, i32, i32, i32, i32, i32) {
    let org_a = insert_org(pool, "Org A", "org-a").await;
    let org_b = insert_org(pool, "Org B", "org-b").await;
    let admin_a = insert_user(pool, "admin-a@example.com").await;
    let member_a = insert_user(pool, "member-a@example.com").await;
    let admin_b = insert_user(pool, "admin-b@example.com").await;
    insert_membership(pool, admin_a, org_a, "owner").await;
    insert_membership(pool, member_a, org_a, "member").await;
    insert_membership(pool, admin_b, org_b, "owner").await;
    (org_a, org_b, admin_a, member_a, admin_b, org_a)
}

fn prompt_body(prompt: &str) -> String {
    serde_json::json!({ "prompt": prompt }).to_string()
}

async fn monitor_count(pool: &PgPool, org_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM monitors WHERE org_id = $1")
        .bind(org_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn heartbeat_count(pool: &PgPool, org_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM heartbeats WHERE org_id = $1")
        .bind(org_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn maintenance_count(pool: &PgPool, org_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM maintenance_windows WHERE org_id = $1")
        .bind(org_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn silence_count(pool: &PgPool, org_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM alert_silences WHERE org_id = $1")
        .bind(org_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn command_count(pool: &PgPool, org_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM copilot_commands WHERE org_id = $1")
        .bind(org_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn executed_command_count(pool: &PgPool, org_id: i32) -> i64 {
    sqlx::query_scalar(
        "SELECT COUNT(*) FROM copilot_commands WHERE org_id = $1 AND status = 'executed'",
    )
    .bind(org_id)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn audit_count(pool: &PgPool, org_id: i32, action: &str) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM audit_logs WHERE org_id = $1 AND action = $2")
        .bind(org_id)
        .bind(action)
        .fetch_one(pool)
        .await
        .unwrap()
}

/// Insert (or upsert) the org's `ai_settings` row. Only `enabled`
/// matters to the copilot kill switch; the frozen `autonomy` column
/// keeps its `'full_auto'` default.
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

async fn insert_monitor(pool: &PgPool, org_id: i32, name: &str, url: &str) -> i32 {
    sqlx::query_scalar("INSERT INTO monitors (org_id, name, url) VALUES ($1, $2, $3) RETURNING id")
        .bind(org_id)
        .bind(name)
        .bind(url)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn insert_heartbeat(pool: &PgPool, org_id: i32, name: &str) -> i32 {
    sqlx::query_scalar(
        "INSERT INTO heartbeats (org_id, name, token, expected_interval_seconds, grace_seconds) \
         VALUES ($1, $2, $3, 3600, 60) RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .bind(format!("seed-token-{name}"))
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn insert_window(
    pool: &PgPool,
    org_id: i32,
    title: &str,
    recurrence: &str,
    recurrence_days: Option<&str>,
) -> i32 {
    sqlx::query_scalar(
        "INSERT INTO maintenance_windows \
         (org_id, title, starts_at, ends_at, recurrence, recurrence_days, recurrence_until) \
         VALUES ($1, $2, now() + interval '2 hours', now() + interval '3 hours', $3, $4, \
                 CASE WHEN $3 = 'none' THEN NULL ELSE now() + interval '30 days' END) \
         RETURNING id",
    )
    .bind(org_id)
    .bind(title)
    .bind(recurrence)
    .bind(recurrence_days)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn insert_window_child(pool: &PgPool, org_id: i32, parent_id: i32, title: &str) -> i32 {
    sqlx::query_scalar(
        "INSERT INTO maintenance_windows (org_id, title, starts_at, ends_at, parent_id) \
         VALUES ($1, $2, now() + interval '2 days', now() + interval '2 days 1 hour', $3) \
         RETURNING id",
    )
    .bind(org_id)
    .bind(title)
    .bind(parent_id)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn insert_notice(pool: &PgPool, org_id: i32, window_id: i32, kind: &str) {
    sqlx::query(
        "INSERT INTO maintenance_notices (org_id, window_id, kind, scheduled_for) \
         VALUES ($1, $2, $3, now() + interval '1 hour')",
    )
    .bind(org_id)
    .bind(window_id)
    .bind(kind)
    .execute(pool)
    .await
    .unwrap();
}

async fn revision_count(pool: &PgPool, monitor_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM monitor_revisions WHERE monitor_id = $1")
        .bind(monitor_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn child_count(pool: &PgPool, table: &str, column: &str, id: i32) -> i64 {
    sqlx::query_scalar(sqlx::AssertSqlSafe(format!(
        "SELECT COUNT(*) FROM {table} WHERE {column} = $1"
    )))
    .bind(id)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn runbook_count(pool: &PgPool, org_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM runbooks WHERE org_id = $1")
        .bind(org_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn slo_count(pool: &PgPool, org_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM slo_targets WHERE org_id = $1")
        .bind(org_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn sla_count(pool: &PgPool, org_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM sla_policies WHERE org_id = $1")
        .bind(org_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn comment_count(pool: &PgPool, org_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM incident_comments WHERE org_id = $1")
        .bind(org_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn insert_alert_channel(pool: &PgPool, org_id: i32, channel_type: &str) -> i32 {
    sqlx::query_scalar(
        "INSERT INTO alert_channels (org_id, type, config_json) VALUES ($1, $2, '{}') RETURNING id",
    )
    .bind(org_id)
    .bind(channel_type)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn insert_policy(pool: &PgPool, org_id: i32, name: &str, description: Option<&str>) -> i32 {
    sqlx::query_scalar(
        "INSERT INTO escalation_policies (org_id, name, description) \
         VALUES ($1, $2, $3) RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .bind(description)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn insert_policy_step(
    pool: &PgPool,
    policy_id: i32,
    step_order: i32,
    delay_minutes: i32,
    channel_id: i32,
) {
    sqlx::query(
        "INSERT INTO escalation_steps (policy_id, step_order, delay_minutes, alert_channel_id) \
         VALUES ($1, $2, $3, $4)",
    )
    .bind(policy_id)
    .bind(step_order)
    .bind(delay_minutes)
    .bind(channel_id)
    .execute(pool)
    .await
    .unwrap();
}

async fn policy_count(pool: &PgPool, org_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM escalation_policies WHERE org_id = $1")
        .bind(org_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn policy_step_count(pool: &PgPool, policy_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM escalation_steps WHERE policy_id = $1")
        .bind(policy_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn policy_row(pool: &PgPool, policy_id: i32) -> (String, Option<String>) {
    sqlx::query_as("SELECT name, description FROM escalation_policies WHERE id = $1")
        .bind(policy_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn policy_step_rows(pool: &PgPool, policy_id: i32) -> Vec<(i32, i32, i32)> {
    sqlx::query_as(
        "SELECT step_order, delay_minutes, alert_channel_id FROM escalation_steps \
         WHERE policy_id = $1 ORDER BY step_order",
    )
    .bind(policy_id)
    .fetch_all(pool)
    .await
    .unwrap()
}

async fn insert_routing_rule(
    pool: &PgPool,
    org_id: i32,
    name: &str,
    match_severity: Option<&str>,
    match_tag: Option<&str>,
) -> i32 {
    sqlx::query_scalar(
        "INSERT INTO routing_rules (org_id, name, priority, match_severity, match_tag, \
         target_channel, target_config_json) \
         VALUES ($1, $2, 100, $3, $4, 'email', $5) RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .bind(match_severity)
    .bind(match_tag)
    .bind(r#"{"emails": ["seed@example.com"]}"#)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn routing_rule_count(pool: &PgPool, org_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM routing_rules WHERE org_id = $1")
        .bind(org_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn routing_rule_row(
    pool: &PgPool,
    rule_id: i32,
) -> (
    String,
    i32,
    Option<String>,
    Option<String>,
    String,
    String,
    bool,
) {
    sqlx::query_as(
        "SELECT name, priority, match_severity, match_tag, target_channel, \
         target_config_json, is_active FROM routing_rules WHERE id = $1",
    )
    .bind(rule_id)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn insert_service(pool: &PgPool, org_id: i32, name: &str, slug: &str) -> i32 {
    sqlx::query_scalar("INSERT INTO services (org_id, name, slug) VALUES ($1, $2, $3) RETURNING id")
        .bind(org_id)
        .bind(name)
        .bind(slug)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn service_count(pool: &PgPool, org_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM services WHERE org_id = $1")
        .bind(org_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

fn oncall_participants_json() -> String {
    serde_json::json!([
        {"name": "Ada Lovelace", "email": "ada@example.com"},
        {"name": "Grace Hopper", "email": "grace@example.com"},
    ])
    .to_string()
}

async fn insert_oncall_schedule(pool: &PgPool, org_id: i32, name: &str) -> i32 {
    sqlx::query_scalar(
        "INSERT INTO oncall_schedules (org_id, name, timezone, rotation_type, handoff_hour_utc, participants_json) \
         VALUES ($1, $2, 'UTC', 'weekly', 9, $3) RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .bind(oncall_participants_json())
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn oncall_schedule_count(pool: &PgPool, org_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM oncall_schedules WHERE org_id = $1")
        .bind(org_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn oncall_schedule_row(
    pool: &PgPool,
    schedule_id: i32,
) -> (String, String, String, i32, String) {
    sqlx::query_as(
        "SELECT name, timezone, rotation_type, handoff_hour_utc, participants_json \
         FROM oncall_schedules WHERE id = $1",
    )
    .bind(schedule_id)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn service_link_count(pool: &PgPool, service_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM service_monitors WHERE service_id = $1")
        .bind(service_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn service_row(
    pool: &PgPool,
    service_id: i32,
) -> (
    String,
    String,
    String,
    Option<String>,
    Option<String>,
    Option<String>,
) {
    sqlx::query_as(
        "SELECT name, slug, tier, owner_email, repo_url, description FROM services WHERE id = $1",
    )
    .bind(service_id)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn insert_incident(pool: &PgPool, org_id: i32, title: &str) -> i32 {
    sqlx::query_scalar(
        "INSERT INTO incidents (org_id, title, severity, status) \
         VALUES ($1, $2, 'major', 'open') RETURNING id",
    )
    .bind(org_id)
    .bind(title)
    .fetch_one(pool)
    .await
    .unwrap()
}

fn llm_draft(kind: &str, draft: serde_json::Value) -> serde_json::Value {
    serde_json::json!({ "kind": kind, "draft": draft })
}

#[tokio::test]
async fn monitor_url_prompt_executes_to_monitor() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;

    // LLM unconfigured in tests -> deterministic fallback executes
    // immediately, through the same validation path as form creation.
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Watch https://example.com every 60 seconds"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "monitor");
    assert_eq!(executed["fallback"], true);
    assert_eq!(executed["fallback_reason"], "not_configured");
    assert_eq!(executed["monitor"]["url"], "https://example.com");
    assert_eq!(executed["monitor"]["method"], "GET");
    assert_eq!(monitor_count(&pool, org_a).await, 1);

    // The command row is recorded as executed, with audit evidence.
    assert_eq!(executed_command_count(&pool, org_a).await, 1);
    assert_eq!(audit_count(&pool, org_a, "copilot.executed").await, 1);

    // Metering recorded the fallback run.
    let runs: i64 = sqlx::query_scalar("SELECT COUNT(*) FROM ai_runs WHERE kind = 'copilot'")
        .fetch_one(&pool)
        .await
        .unwrap();
    assert!(runs >= 1);
}

#[tokio::test]
async fn heartbeat_prompt_executes_to_heartbeat() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body(r#"Create a heartbeat for "nightly-backup" every hour"#),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "heartbeat");
    assert_eq!(executed["heartbeat"]["name"], "nightly-backup");
    assert_eq!(executed["heartbeat"]["expected_interval_seconds"], 3600);
    assert_eq!(executed["heartbeat"]["grace_seconds"], 60);
    // Token is shown exactly once, in the create response.
    assert!(!executed["heartbeat"]["token"].as_str().unwrap().is_empty());
    assert_eq!(heartbeat_count(&pool, org_a).await, 1);
    assert_eq!(executed_command_count(&pool, org_a).await, 1);
    assert_eq!(audit_count(&pool, org_a, "copilot.executed").await, 1);
    assert_eq!(audit_count(&pool, org_a, "heartbeat.create").await, 1);
}

#[tokio::test]
async fn maintenance_prompt_executes_to_window() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Create a maintenance window for the deploy"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "maintenance");
    assert!(executed["maintenance_window"]["id"].is_number());
    assert_eq!(executed["maintenance_window"]["recurrence"], "none");
    assert_eq!(maintenance_count(&pool, org_a).await, 1);
    assert_eq!(executed_command_count(&pool, org_a).await, 1);
    assert_eq!(audit_count(&pool, org_a, "copilot.executed").await, 1);
}

#[tokio::test]
async fn silence_prompt_executes_to_silence() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Silence alerts for critical issues"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "silence");
    assert!(executed["silence"]["id"].is_number());
    assert_eq!(silence_count(&pool, org_a).await, 1);
    assert_eq!(executed_command_count(&pool, org_a).await, 1);
    assert_eq!(audit_count(&pool, org_a, "copilot.executed").await, 1);
}

#[tokio::test]
async fn ssrf_draft_rejected_422_before_any_write() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;

    // AI enabled, so the kill switch passes and `parse_create` runs:
    // a private-URL monitor draft is rejected before any write.
    let (status, _body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Watch http://127.0.0.1:8080/internal"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
    assert_eq!(monitor_count(&pool, org_a).await, 0);
    assert_eq!(command_count(&pool, org_a).await, 0);
    assert_eq!(audit_count(&pool, org_a, "copilot.executed").await, 0);
}

#[tokio::test]
async fn mutating_intents_503_when_ai_disabled() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;

    // No `ai_settings` row at all: kill switch fails open to disabled.
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Watch https://example.com"),
    )
    .await;
    assert_eq!(status, StatusCode::SERVICE_UNAVAILABLE, "{body}");
    assert!(body.contains("ai_disabled"), "{body}");

    // Explicitly disabled behaves the same, for every mutating kind.
    insert_ai_settings(&pool, org_a, false).await;
    for prompt in [
        "Watch https://example.com",
        "Create a heartbeat for nightly backup",
        "Create a maintenance window",
        "Silence alerts",
    ] {
        let (status, body) = post(
            &app,
            "/api/v1/copilot/commands",
            bearer(admin_a),
            &prompt_body(prompt),
        )
        .await;
        assert_eq!(status, StatusCode::SERVICE_UNAVAILABLE, "{prompt}: {body}");
    }
    assert_eq!(monitor_count(&pool, org_a).await, 0);
    assert_eq!(heartbeat_count(&pool, org_a).await, 0);
    assert_eq!(maintenance_count(&pool, org_a).await, 0);
    assert_eq!(silence_count(&pool, org_a).await, 0);
    assert_eq!(command_count(&pool, org_a).await, 0);
}

#[tokio::test]
async fn search_works_when_ai_disabled() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, false).await;

    // Read-only intents are exempt from the kill switch.
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("show me open incidents"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "search");
    assert_eq!(executed["query"], "show me open incidents");
    assert!(executed["monitor"].is_null());
    assert_eq!(executed_command_count(&pool, org_a).await, 1);
    assert_eq!(audit_count(&pool, org_a, "copilot.executed").await, 1);
}

#[tokio::test]
async fn members_forbidden_on_create() {
    let _guard = LOCK.lock().await;
    let Some((_pool, app)) = setup().await else {
        return;
    };
    let (_org_a, _org_b, _admin_a, member_a, _admin_b, _o) = seed(&_pool).await;

    let (status, _) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(member_a),
        &prompt_body("hello"),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
}

#[tokio::test]
async fn confirm_and_discard_routes_404() {
    let _guard = LOCK.lock().await;
    let Some((_pool, app)) = setup().await else {
        return;
    };
    let (_org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&_pool).await;

    // Execute-on-create removed the confirm/discard round-trip; the
    // routes no longer exist for any role.
    for action in ["confirm", "discard"] {
        let (status, _) = post(
            &app,
            &format!("/api/v1/copilot/commands/00000000-0000-0000-0000-000000000000/{action}"),
            bearer(admin_a),
            "{}",
        )
        .await;
        assert_eq!(status, StatusCode::NOT_FOUND, "{action}");
    }
}

// ---------------------------------------------------------------------------
// Edit/delete intents (LLM-resolved): target resolution, audit parity,
// cascade semantics, kill switch, and the fallback verb guard.
// ---------------------------------------------------------------------------

#[tokio::test]
async fn update_monitor_by_id_changes_fields_and_records_revision() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let monitor_id = insert_monitor(&pool, org_a, "api", "https://example.com").await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "update_monitor",
            json!({ "target_id": monitor_id, "interval_seconds": 120 }),
        ),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Change the api monitor interval to 120 seconds"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "update_monitor");
    assert_eq!(executed["monitor"]["id"], monitor_id);
    assert_eq!(executed["monitor"]["interval_seconds"], 120);
    assert_eq!(revision_count(&pool, monitor_id).await, 1);
    // Audit parity with the form handler: a revision, no resource event.
    assert_eq!(audit_count(&pool, org_a, "monitor.update").await, 0);
    assert_eq!(audit_count(&pool, org_a, "copilot.executed").await, 1);
    stub.abort();
}

#[tokio::test]
async fn update_monitor_by_name_and_url() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "update_monitor",
        json!({
            "target_name": "api",
            "target_url": "https://example.com",
            "timeout_ms": 9000,
        }),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let monitor_id = insert_monitor(&pool, org_a, "api", "https://example.com").await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Set the timeout for api to 9 seconds"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["monitor"]["id"], monitor_id);
    assert_eq!(executed["monitor"]["timeout_ms"], 9000);
    assert_eq!(revision_count(&pool, monitor_id).await, 1);
    stub.abort();
}

#[tokio::test]
async fn update_monitor_noop_returns_201_without_revision() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "update_monitor",
        json!({ "target_name": "api", "interval_seconds": 60 }),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let monitor_id = insert_monitor(&pool, org_a, "api", "https://example.com").await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Set the api monitor interval to 60 seconds"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "update_monitor");
    // Stored value already 60: no revision, but still a successful
    // execution (the command row and copilot audit are recorded).
    assert_eq!(revision_count(&pool, monitor_id).await, 0);
    assert_eq!(executed_command_count(&pool, org_a).await, 1);
    stub.abort();
}

#[tokio::test]
async fn update_monitor_ssrf_url_change_422() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "update_monitor",
        json!({
            "target_name": "api",
            "url": "http://169.254.169.254/latest/meta-data/",
        }),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let monitor_id = insert_monitor(&pool, org_a, "api", "https://example.com").await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Point api at the cloud metadata endpoint"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    let url: String = sqlx::query_scalar("SELECT url FROM monitors WHERE id = $1")
        .bind(monitor_id)
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(url, "https://example.com");
    assert_eq!(command_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn update_monitor_target_not_found_422() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "update_monitor",
        json!({ "target_id": 99999, "interval_seconds": 120 }),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Change the missing monitor interval"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert!(body.contains("target_not_found"), "{body}");
    assert_eq!(command_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn update_monitor_target_ambiguous_422() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "update_monitor",
        json!({
            "target_url": "https://shared.example.com",
            "interval_seconds": 120,
        }),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    // Two monitors in the same org share a URL but have distinct names.
    insert_monitor(&pool, org_a, "alpha", "https://shared.example.com").await;
    insert_monitor(&pool, org_a, "beta", "https://shared.example.com").await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Change the interval of https://shared.example.com"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert!(body.contains("target_ambiguous"), "{body}");
    // Only the match count leaks; neither candidate name is revealed.
    assert!(!body.contains("alpha"), "{body}");
    assert!(!body.contains("beta"), "{body}");
    assert_eq!(command_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn update_monitor_cross_tenant_422() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let victim = insert_monitor(&pool, org_b, "b-secret", "https://b.example.com").await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "update_monitor",
            json!({ "target_id": victim, "interval_seconds": 120 }),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Change that monitor interval"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert!(body.contains("target_not_found"), "{body}");
    // Cross-tenant target is indistinguishable from nonexistent, and
    // the victim row is untouched.
    let interval: i32 = sqlx::query_scalar("SELECT interval_seconds FROM monitors WHERE id = $1")
        .bind(victim)
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(interval, 60);
    stub.abort();
}

#[tokio::test]
async fn delete_monitor_cascades_children() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let monitor_id = insert_monitor(&pool, org_a, "api", "https://example.com").await;
    sqlx::query("INSERT INTO check_results (monitor_id, status, region) VALUES ($1, 'up', 'us')")
        .bind(monitor_id)
        .execute(&pool)
        .await
        .unwrap();
    sqlx::query("INSERT INTO browser_runs (monitor_id) VALUES ($1)")
        .bind(monitor_id)
        .execute(&pool)
        .await
        .unwrap();
    sqlx::query("INSERT INTO incidents (org_id, monitor_id) VALUES ($1, $2)")
        .bind(org_a)
        .bind(monitor_id)
        .execute(&pool)
        .await
        .unwrap();
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft("delete_monitor", json!({ "target_id": monitor_id })),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Delete the api monitor"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "delete_monitor");
    assert_eq!(executed["deleted_id"], monitor_id);
    assert_eq!(executed["deleted_name"], "api");
    assert_eq!(monitor_count(&pool, org_a).await, 0);
    assert_eq!(
        child_count(&pool, "check_results", "monitor_id", monitor_id).await,
        0
    );
    assert_eq!(
        child_count(&pool, "browser_runs", "monitor_id", monitor_id).await,
        0
    );
    assert_eq!(
        child_count(&pool, "incidents", "monitor_id", monitor_id).await,
        0
    );
    assert_eq!(audit_count(&pool, org_a, "monitor.delete").await, 1);
    stub.abort();
}

#[tokio::test]
async fn delete_monitor_target_not_found_422() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "delete_monitor",
        json!({ "target_name": "no-such-monitor" }),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Delete the no-such-monitor"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert!(body.contains("target_not_found"), "{body}");
    assert_eq!(command_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn update_heartbeat_by_name() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "update_heartbeat",
        json!({
            "target_name": "nightly-backup",
            "expected_interval_seconds": 7200,
        }),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    insert_heartbeat(&pool, org_a, "nightly-backup").await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Change nightly-backup to ping every two hours"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "update_heartbeat");
    assert_eq!(executed["heartbeat"]["expected_interval_seconds"], 7200);
    // The stored token is never echoed back by an update.
    assert_ne!(
        executed["heartbeat"]["token"].as_str().unwrap(),
        "seed-token-nightly-backup"
    );
    assert_eq!(heartbeat_count(&pool, org_a).await, 1);
    assert_eq!(audit_count(&pool, org_a, "heartbeat.update").await, 1);
    stub.abort();
}

#[tokio::test]
async fn delete_heartbeat_removes_and_audits() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "delete_heartbeat",
        json!({ "target_name": "nightly-backup" }),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let heartbeat_id = insert_heartbeat(&pool, org_a, "nightly-backup").await;
    sqlx::query("INSERT INTO incidents (org_id, heartbeat_id) VALUES ($1, $2)")
        .bind(org_a)
        .bind(heartbeat_id)
        .execute(&pool)
        .await
        .unwrap();

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Delete the nightly-backup heartbeat"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "delete_heartbeat");
    assert_eq!(executed["deleted_id"], heartbeat_id);
    assert_eq!(executed["deleted_name"], "nightly-backup");
    assert_eq!(heartbeat_count(&pool, org_a).await, 0);
    assert_eq!(
        child_count(&pool, "incidents", "heartbeat_id", heartbeat_id).await,
        0
    );
    assert_eq!(audit_count(&pool, org_a, "heartbeat.delete").await, 1);
    stub.abort();
}

#[tokio::test]
async fn patch_maintenance_by_title_normalizes_days() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "patch_maintenance",
        json!({
            "target_title": "Deploy window",
            "title": "Deploy window v2",
            "recurrence_days": [1, 3],
        }),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let window_id = insert_window(&pool, org_a, "Deploy window", "weekly", Some("mon")).await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Rename the Deploy window and run it on Mondays and Wednesdays"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "patch_maintenance");
    assert_eq!(executed["maintenance_window"]["id"], window_id);
    assert_eq!(executed["maintenance_window"]["title"], "Deploy window v2");
    assert_eq!(executed["maintenance_window"]["recurrence_days"], "mon,wed");
    // The schedule change materialized future occurrences over the
    // 90-day horizon, and the new title propagated to them.
    assert!(maintenance_count(&pool, org_a).await > 1);
    let (title, days): (String, String) =
        sqlx::query_as("SELECT title, recurrence_days FROM maintenance_windows WHERE id = $1")
            .bind(window_id)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(title, "Deploy window v2");
    assert_eq!(days, "mon,wed");
    stub.abort();
}

#[tokio::test]
async fn patch_maintenance_occurrence_returns_400() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let parent_id = insert_window(&pool, org_a, "Deploy window", "weekly", Some("mon")).await;
    let child_id = insert_window_child(&pool, org_a, parent_id, "Deploy window").await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "patch_maintenance",
            json!({ "target_id": child_id, "title": "Renamed occurrence" }),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Rename that occurrence"),
    )
    .await;
    assert_eq!(status, StatusCode::BAD_REQUEST, "{body}");
    assert!(body.contains("series"), "{body}");
    assert_eq!(maintenance_count(&pool, org_a).await, 2);
    stub.abort();
}

#[tokio::test]
async fn delete_maintenance_recurring_cleans_children_and_notices() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "delete_maintenance",
        json!({ "target_title": "Deploy window" }),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let parent_id = insert_window(&pool, org_a, "Deploy window", "weekly", Some("mon")).await;
    insert_window_child(&pool, org_a, parent_id, "Deploy window").await;
    insert_window_child(&pool, org_a, parent_id, "Deploy window").await;
    insert_notice(&pool, org_a, parent_id, "start").await;
    insert_notice(&pool, org_a, parent_id, "reminder").await;
    assert_eq!(maintenance_count(&pool, org_a).await, 3);

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Delete the Deploy window series"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "delete_maintenance");
    assert_eq!(executed["deleted_id"], parent_id);
    assert_eq!(executed["deleted_name"], "Deploy window");
    assert_eq!(maintenance_count(&pool, org_a).await, 0);
    let notices: i64 = sqlx::query_scalar("SELECT COUNT(*) FROM maintenance_notices")
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(notices, 0);
    assert_eq!(
        audit_count(&pool, org_a, "maintenance_window.delete").await,
        1
    );
    stub.abort();
}

#[tokio::test]
async fn edit_delete_kinds_503_when_ai_disabled() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "update_monitor",
        json!({ "target_name": "api", "interval_seconds": 120 }),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, false).await;
    insert_monitor(&pool, org_a, "api", "https://example.com").await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Change the api interval to 120"),
    )
    .await;
    assert_eq!(status, StatusCode::SERVICE_UNAVAILABLE, "{body}");
    assert!(body.contains("ai_disabled"), "{body}");
    assert_eq!(monitor_count(&pool, org_a).await, 1);
    assert_eq!(command_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn fallback_delete_prompt_degrades_to_search() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;

    // LLM unconfigured: a delete-sounding prompt must degrade to a
    // read-only search, never execute as a create or a delete.
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Delete https://example.com"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "search");
    assert_eq!(monitor_count(&pool, org_a).await, 0);
    assert_eq!(executed_command_count(&pool, org_a).await, 1);
}

// ---------------------------------------------------------------------------
// Authoring intents (LLM-resolved): create_runbook, create_slo,
// create_sla_policy, post_incident_comment. Each writes through the
// form handler's shared `*_in_tx` helper inside the command
// transaction; invalid drafts degrade to a read-only search, never
// to invented content.
// ---------------------------------------------------------------------------

#[tokio::test]
async fn create_runbook_with_steps_and_trigger_monitor() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let monitor_id = insert_monitor(&pool, org_a, "db", "https://db.example.com").await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "create_runbook",
            json!({
                "name": "Restart Postgres",
                "description": "Safe primary restart",
                "steps": [
                    {"title": "Announce the restart"},
                    {"title": "Stop the primary", "description": "Use the runbook tool"},
                ],
                "trigger_monitor_id": monitor_id,
                "auto_attach": true,
            }),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Write a runbook for restarting Postgres"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "create_runbook");
    assert_eq!(executed["runbook"]["name"], "Restart Postgres");
    assert_eq!(executed["runbook"]["slug"], "restart-postgres");
    assert_eq!(executed["runbook"]["steps"].as_array().unwrap().len(), 2);
    assert_eq!(executed["runbook"]["auto_attach"], true);
    assert_eq!(executed["runbook"]["trigger_monitor_id"], monitor_id);
    assert_eq!(executed["runbook"]["created_by_id"], admin_a);
    assert_eq!(runbook_count(&pool, org_a).await, 1);
    assert_eq!(audit_count(&pool, org_a, "runbook.create").await, 1);
    assert_eq!(audit_count(&pool, org_a, "copilot.executed").await, 1);
    stub.abort();
}

#[tokio::test]
async fn create_runbook_trigger_monitor_org_scoped() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let victim = insert_monitor(&pool, org_b, "b-db", "https://b.example.com").await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "create_runbook",
            json!({
                "name": "Restart DB",
                "steps": [{"title": "Stop it"}],
                "trigger_monitor_id": victim,
            }),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Write a runbook triggered by that monitor"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert!(body.contains("target_not_found"), "{body}");
    assert_eq!(runbook_count(&pool, org_a).await, 0);
    assert_eq!(command_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn create_runbook_duplicate_slug_409() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "create_runbook",
        json!({
            "name": "Restart Postgres",
            "steps": [{"title": "Stop it"}],
        }),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    sqlx::query(
        "INSERT INTO runbooks (org_id, name, slug, steps_json) VALUES ($1, 'Existing', 'restart-postgres', '[]')",
    )
    .bind(org_a)
    .execute(&pool)
    .await
    .unwrap();

    let (status, _body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Write the Postgres restart runbook"),
    )
    .await;
    assert_eq!(status, StatusCode::CONFLICT);
    assert_eq!(runbook_count(&pool, org_a).await, 1);
    stub.abort();
}

#[tokio::test]
async fn create_runbook_secret_like_step_falls_back_to_search() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "create_runbook",
        json!({
            "name": "Restart Postgres",
            "steps": [{"title": "Authenticate with password=hunter2"}],
        }),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Write a runbook for restarting Postgres"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "search");
    assert_eq!(runbook_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn create_runbook_empty_steps_falls_back_to_search() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "create_runbook",
        json!({"name": "Restart Postgres", "steps": []}),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Write a runbook for restarting Postgres"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "search");
    assert_eq!(runbook_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn create_slo_by_target_id_with_defaults() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let monitor_id = insert_monitor(&pool, org_a, "checkout", "https://checkout.example.com").await;
    sqlx::query(
        "INSERT INTO check_results (monitor_id, status, region, checked_at) VALUES ($1, 'up', 'us', now())",
    )
    .bind(monitor_id)
    .execute(&pool)
    .await
    .unwrap();
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "create_slo",
            json!({
                "name": "Checkout availability",
                "target_id": monitor_id,
                "target_pct": 99.9,
            }),
        ),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Set a 99.9% SLO for checkout"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "create_slo");
    assert_eq!(executed["slo"]["monitor_id"], monitor_id);
    assert_eq!(executed["slo"]["window_days"], 30);
    assert_eq!(executed["slo"]["burn_rate_threshold"], 2.0);
    assert!(executed["slo"]["current_uptime_pct"].is_number());
    assert_eq!(slo_count(&pool, org_a).await, 1);
    assert_eq!(audit_count(&pool, org_a, "slo.create").await, 1);
    stub.abort();
}

#[tokio::test]
async fn create_slo_out_of_range_falls_back_to_search() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "create_slo",
        json!({
            "name": "Checkout availability",
            "target_name": "checkout",
            "target_pct": 100.0,
        }),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    insert_monitor(&pool, org_a, "checkout", "https://checkout.example.com").await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Set a 100% SLO for checkout"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "search");
    assert_eq!(slo_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn create_slo_duplicate_name_409() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "create_slo",
        json!({
            "name": "Checkout availability",
            "target_name": "checkout",
            "target_pct": 99.9,
        }),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let monitor_id = insert_monitor(&pool, org_a, "checkout", "https://checkout.example.com").await;
    sqlx::query(
        "INSERT INTO slo_targets (org_id, monitor_id, name, target_pct) VALUES ($1, $2, 'Checkout availability', 99.5)",
    )
    .bind(org_a)
    .bind(monitor_id)
    .execute(&pool)
    .await
    .unwrap();

    let (status, _body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Set a 99.9% SLO for checkout"),
    )
    .await;
    assert_eq!(status, StatusCode::CONFLICT);
    assert_eq!(slo_count(&pool, org_a).await, 1);
    stub.abort();
}

#[tokio::test]
async fn create_sla_policy_with_defaults() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "create_sla_policy",
        json!({"severity": "critical"}),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Add an SLA policy for critical incidents"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "create_sla_policy");
    assert_eq!(executed["sla_policy"]["severity"], "critical");
    assert_eq!(executed["sla_policy"]["ack_target_minutes"], 15);
    assert_eq!(executed["sla_policy"]["resolve_target_minutes"], 120);
    assert_eq!(sla_count(&pool, org_a).await, 1);
    assert_eq!(audit_count(&pool, org_a, "sla_policy.create").await, 1);
    stub.abort();
}

#[tokio::test]
async fn create_sla_policy_duplicate_severity_409() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "create_sla_policy",
        json!({"severity": "major", "ack_target_minutes": 30, "resolve_target_minutes": 180}),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    sqlx::query("INSERT INTO sla_policies (org_id, severity) VALUES ($1, 'major')")
        .bind(org_a)
        .execute(&pool)
        .await
        .unwrap();

    let (status, _body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Tighten the major SLA policy"),
    )
    .await;
    assert_eq!(status, StatusCode::CONFLICT);
    assert_eq!(sla_count(&pool, org_a).await, 1);
    stub.abort();
}

#[tokio::test]
async fn create_sla_policy_bad_severity_falls_back_to_search() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "create_sla_policy",
        json!({"severity": "urgent"}),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Add an SLA policy for urgent incidents"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "search");
    assert_eq!(sla_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn authoring_kinds_503_when_ai_disabled() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "create_runbook",
        json!({"name": "Restart Postgres", "steps": [{"title": "Stop it"}]}),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, false).await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Write a runbook for restarting Postgres"),
    )
    .await;
    assert_eq!(status, StatusCode::SERVICE_UNAVAILABLE, "{body}");
    assert!(body.contains("ai_disabled"), "{body}");
    assert_eq!(runbook_count(&pool, org_a).await, 0);
    assert_eq!(command_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn post_incident_comment_by_id_attributes_to_caller() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let incident_id = insert_incident(&pool, org_a, "Checkout 500s").await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "post_incident_comment",
            json!({"target_id": incident_id, "body": "Investigating — holding the line."}),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Comment on the Checkout 500s incident"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "post_incident_comment");
    assert_eq!(executed["incident_comment"]["incident_id"], incident_id);
    assert_eq!(executed["incident_comment"]["author_id"], admin_a);
    assert_eq!(
        executed["incident_comment"]["body"],
        "Investigating — holding the line."
    );
    assert_eq!(comment_count(&pool, org_a).await, 1);
    assert_eq!(
        audit_count(&pool, org_a, "incident_comment.create").await,
        1
    );
    // The copilot marker distinguishes agent-authored comments in audit.
    let metadata: String = sqlx::query_scalar(
        "SELECT metadata_json FROM audit_logs WHERE org_id = $1 AND action = 'incident_comment.create'",
    )
    .bind(org_a)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert!(metadata.contains("\"copilot\":true"), "{metadata}");
    stub.abort();
}

#[tokio::test]
async fn post_incident_comment_via_api_key_has_null_author() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, _admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let incident_id = insert_incident(&pool, org_a, "Checkout 500s").await;
    let raw_key = "pg_live_copilot-authoring-test-key";
    insert_api_key(&pool, org_a, raw_key).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "post_incident_comment",
            json!({"target_id": incident_id, "body": "Posted via API key."}),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        api_key_headers(raw_key),
        &prompt_body("Comment on the Checkout 500s incident"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "post_incident_comment");
    assert_eq!(executed["incident_comment"]["incident_id"], incident_id);
    // API-key principals have no user id: attribution stays NULL.
    assert!(executed["incident_comment"]["author_id"].is_null());
    let author_id: Option<i32> =
        sqlx::query_scalar("SELECT author_id FROM incident_comments WHERE org_id = $1")
            .bind(org_a)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(author_id, None);
    stub.abort();
}

#[tokio::test]
async fn post_incident_comment_by_title_and_ambiguous_422() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "post_incident_comment",
        json!({"target_title": "Checkout 500s", "body": "On it."}),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let incident_id = insert_incident(&pool, org_a, "Checkout 500s").await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Comment on the Checkout 500s incident"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["incident_comment"]["incident_id"], incident_id);
    stub.abort();

    // Duplicate titles make title resolution ambiguous (count only).
    // The stub serves one response, so re-arm it on the same pool.
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "post_incident_comment",
            json!({"target_title": "Checkout 500s", "body": "Again."}),
        ),
    )
    .await
    else {
        return;
    };
    insert_incident(&pool, org_a, "Checkout 500s").await;
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Comment on the Checkout 500s incident"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert!(body.contains("target_ambiguous"), "{body}");
    assert_eq!(comment_count(&pool, org_a).await, 1);
    stub.abort();
}

#[tokio::test]
async fn post_incident_comment_cross_tenant_422() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let victim = insert_incident(&pool, org_b, "B-only outage").await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "post_incident_comment",
            json!({"target_id": victim, "body": "Poking from another org."}),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Comment on that incident"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert!(body.contains("target_not_found"), "{body}");
    assert_eq!(comment_count(&pool, org_b).await, 0);
    stub.abort();
}

#[tokio::test]
async fn post_incident_comment_mention_syntax_falls_back_to_search() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "post_incident_comment",
        json!({"target_id": 1, "body": "@[7] please look at this"}),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    insert_incident(&pool, org_a, "Checkout 500s").await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Comment on the Checkout 500s incident"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "search");
    assert_eq!(comment_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn post_incident_comment_503_when_ai_disabled() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "post_incident_comment",
        json!({"target_id": 1, "body": "Hello"}),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, false).await;
    insert_incident(&pool, org_a, "Checkout 500s").await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Comment on the Checkout 500s incident"),
    )
    .await;
    assert_eq!(status, StatusCode::SERVICE_UNAVAILABLE, "{body}");
    assert!(body.contains("ai_disabled"), "{body}");
    assert_eq!(comment_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn create_escalation_policy_by_channel_type() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let slack_id = insert_alert_channel(&pool, org_a, "slack").await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "create_escalation_policy",
            json!({
                "name": "Primary on-call",
                "description": "Pager rotation",
                "steps": [
                    {"channel_type": "slack", "delay_minutes": 0},
                    {"alert_channel_id": slack_id, "delay_minutes": 15},
                ],
            }),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Create an escalation policy that pages Slack, then again after 15 minutes"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "create_escalation_policy");
    assert_eq!(executed["escalation_policy"]["name"], "Primary on-call");
    assert_eq!(
        executed["escalation_policy"]["steps"]
            .as_array()
            .unwrap()
            .len(),
        2
    );
    assert_eq!(
        executed["escalation_policy"]["steps"][0]["alert_channel_id"],
        slack_id
    );
    assert_eq!(
        executed["escalation_policy"]["steps"][1]["delay_minutes"],
        15
    );
    assert_eq!(policy_count(&pool, org_a).await, 1);
    let policy_id = executed["escalation_policy"]["id"].as_i64().unwrap() as i32;
    assert_eq!(policy_step_count(&pool, policy_id).await, 2);
    assert_eq!(
        audit_count(&pool, org_a, "escalation_policy.create").await,
        1
    );
    stub.abort();
}

#[tokio::test]
async fn create_escalation_policy_ambiguous_channel_type_422() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    insert_alert_channel(&pool, org_a, "email").await;
    insert_alert_channel(&pool, org_a, "email").await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "create_escalation_policy",
            json!({"name": "Dup", "steps": [{"channel_type": "email"}]}),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Create an escalation policy paging email"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert!(body.contains("target_ambiguous"), "{body}");
    assert_eq!(policy_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn create_escalation_policy_unknown_channel_422() {
    let _guard = LOCK.lock().await;
    let Some(mut pool) = fresh_pool().await else {
        return;
    };
    let (org_a, org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let foreign_id = insert_alert_channel(&pool, org_b, "slack").await;
    // Unknown type and foreign id are both the opaque target_not_found.
    for draft in [
        json!({"name": "NoType", "steps": [{"channel_type": "teams"}]}),
        json!({"name": "Foreign", "steps": [{"alert_channel_id": foreign_id}]}),
        json!({"name": "Missing", "steps": [{"alert_channel_id": 999_999}]}),
    ] {
        let Some((pool2, app, stub)) =
            setup_llm_on_pool(pool.clone(), llm_draft("create_escalation_policy", draft)).await
        else {
            return;
        };
        let (status, body) = post(
            &app,
            "/api/v1/copilot/commands",
            bearer(admin_a),
            &prompt_body("Create an escalation policy"),
        )
        .await;
        assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
        assert!(body.contains("target_not_found"), "{body}");
        stub.abort();
        pool = pool2;
    }
    assert_eq!(policy_count(&pool, org_a).await, 0);
    assert_eq!(
        audit_count(&pool, org_a, "escalation_policy.create").await,
        0
    );
}

#[tokio::test]
async fn update_escalation_policy_by_id_replaces_steps_and_audits() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let slack_id = insert_alert_channel(&pool, org_a, "slack").await;
    let email_id = insert_alert_channel(&pool, org_a, "email").await;
    let policy_id = insert_policy(&pool, org_a, "Old name", Some("old")).await;
    insert_policy_step(&pool, policy_id, 0, 0, slack_id).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "update_escalation_policy",
            json!({
                "id": policy_id,
                "name": "New name",
                "description": "new",
                "steps": [
                    {"alert_channel_id": email_id, "delay_minutes": 10},
                    {"channel_type": "slack", "delay_minutes": 45},
                ],
            }),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Rename the policy and replace its steps"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "update_escalation_policy");
    assert_eq!(executed["escalation_policy"]["name"], "New name");
    assert_eq!(
        policy_row(&pool, policy_id).await,
        ("New name".into(), Some("new".into()))
    );
    assert_eq!(
        policy_step_rows(&pool, policy_id).await,
        // insert_steps is 1-based, matching the form handler.
        vec![(1, 10, email_id), (2, 45, slack_id)]
    );
    assert_eq!(
        audit_count(&pool, org_a, "escalation_policy.update").await,
        1
    );
    stub.abort();
}

#[tokio::test]
async fn update_escalation_policy_by_name_unique_and_duplicate() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let slack_id = insert_alert_channel(&pool, org_a, "slack").await;
    let unique_id = insert_policy(&pool, org_a, "Unique", None).await;
    insert_policy_step(&pool, unique_id, 0, 0, slack_id).await;
    insert_policy(&pool, org_a, "Dup", None).await;
    insert_policy(&pool, org_a, "Dup", None).await;

    // Unique name: description change only.
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "update_escalation_policy",
            json!({"name": "Unique", "description": "via name"}),
        ),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Set the description on the Unique policy"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    // The name was a locator, not a rename target.
    assert_eq!(
        policy_row(&pool, unique_id).await,
        ("Unique".into(), Some("via name".into()))
    );
    stub.abort();

    // Duplicate name: ambiguous, no write.
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "update_escalation_policy",
            json!({"name": "Dup", "description": "nope"}),
        ),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Set the description on the Dup policy"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert!(body.contains("target_ambiguous"), "{body}");
    stub.abort();

    // Unknown name: opaque not-found.
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "update_escalation_policy",
            json!({"name": "Ghost", "description": "nope"}),
        ),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Set the description on the Ghost policy"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert!(body.contains("target_not_found"), "{body}");
    assert_eq!(
        audit_count(&pool, org_a, "escalation_policy.update").await,
        1
    );
    stub.abort();
}

#[tokio::test]
async fn update_escalation_policy_cross_tenant_by_id_422() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, org_b, admin_a, _member_a, admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    insert_ai_settings(&pool, org_b, true).await;
    let slack_b = insert_alert_channel(&pool, org_b, "slack").await;
    let policy_b = insert_policy(&pool, org_b, "B policy", None).await;
    insert_policy_step(&pool, policy_b, 0, 0, slack_b).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "update_escalation_policy",
            json!({"id": policy_b, "name": "Stolen"}),
        ),
    )
    .await
    else {
        return;
    };
    // admin_a belongs to org_a; the policy belongs to org_b.
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Rename that policy"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert!(body.contains("target_not_found"), "{body}");
    assert_eq!(policy_row(&pool, policy_b).await.0, "B policy");
    assert_eq!(
        audit_count(&pool, org_a, "escalation_policy.update").await,
        0
    );
    // Sanity: the owner can still update it.
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_b),
        &prompt_body("Rename that policy"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    assert_eq!(policy_row(&pool, policy_b).await.0, "Stolen");
    stub.abort();
}

#[tokio::test]
async fn escalation_policy_intents_503_when_ai_disabled() {
    let _guard = LOCK.lock().await;
    let Some(mut pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, false).await;
    insert_alert_channel(&pool, org_a, "slack").await;
    for draft in [
        llm_draft(
            "create_escalation_policy",
            json!({"name": "P", "steps": [{"channel_type": "slack"}]}),
        ),
        llm_draft("update_escalation_policy", json!({"id": 1, "name": "X"})),
    ] {
        let Some((pool2, app, stub)) = setup_llm_on_pool(pool.clone(), draft).await else {
            return;
        };
        let (status, body) = post(
            &app,
            "/api/v1/copilot/commands",
            bearer(admin_a),
            &prompt_body("Do it"),
        )
        .await;
        assert_eq!(status, StatusCode::SERVICE_UNAVAILABLE, "{body}");
        assert!(body.contains("ai_disabled"), "{body}");
        stub.abort();
        pool = pool2;
    }
    assert_eq!(policy_count(&pool, org_a).await, 0);
}

#[tokio::test]
async fn escalation_policy_intents_member_forbidden() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, _admin_a, member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    insert_alert_channel(&pool, org_a, "slack").await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "create_escalation_policy",
            json!({"name": "P", "steps": [{"channel_type": "slack"}]}),
        ),
    )
    .await
    else {
        return;
    };
    let (status, _body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(member_a),
        &prompt_body("Create an escalation policy"),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    assert_eq!(policy_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn create_escalation_policy_via_api_key_has_null_audit_actor() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, _admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    insert_alert_channel(&pool, org_a, "slack").await;
    let raw_key = "pg_live_copilot-escalation-test-key";
    insert_api_key(&pool, org_a, raw_key).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "create_escalation_policy",
            json!({"name": "Key policy", "steps": [{"channel_type": "slack", "delay_minutes": 5}]}),
        ),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        api_key_headers(raw_key),
        &prompt_body("Create an escalation policy via API key"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["escalation_policy"]["name"], "Key policy");
    assert_eq!(policy_count(&pool, org_a).await, 1);
    let actor_id: Option<i32> = sqlx::query_scalar(
        "SELECT actor_user_id FROM audit_logs WHERE org_id = $1 AND action = 'escalation_policy.create'",
    )
    .bind(org_a)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(actor_id, None);
    stub.abort();
}

#[tokio::test]
async fn escalation_policy_fallback_never_mutates() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    insert_alert_channel(&pool, org_a, "slack").await;
    // No LLM configured: the deterministic fallback must not author
    // an escalation policy from a prompt alone.
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Create an escalation policy that pages Slack"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_ne!(executed["kind"], "create_escalation_policy");
    assert_ne!(executed["kind"], "update_escalation_policy");
    assert!(executed["escalation_policy"].is_null());
    assert_eq!(policy_count(&pool, org_a).await, 0);
    assert_eq!(
        audit_count(&pool, org_a, "escalation_policy.create").await,
        0
    );
}

#[tokio::test]
async fn create_routing_rule_by_email() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "create_routing_rule",
            json!({
                "name": "Critical email",
                "match_severity": "critical",
                "target_channel": "email",
                "target_config": {"emails": ["ops@example.com"]},
            }),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Route critical incidents to ops@example.com by email"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "create_routing_rule");
    assert_eq!(executed["routing_rule"]["name"], "Critical email");
    assert_eq!(executed["routing_rule"]["match_severity"], "critical");
    assert_eq!(executed["routing_rule"]["priority"], 100);
    assert_eq!(executed["routing_rule"]["is_active"], true);
    assert_eq!(routing_rule_count(&pool, org_a).await, 1);
    assert_eq!(audit_count(&pool, org_a, "routing_rule.create").await, 1);
    stub.abort();
}

#[tokio::test]
async fn create_routing_rule_webhook_masks_secret() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, _admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let raw_key = "pg_live_copilot-routing-hook-key";
    insert_api_key(&pool, org_a, raw_key).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "create_routing_rule",
            json!({
                "name": "Hooks",
                "match_tag": "billing",
                "target_channel": "webhook",
                "target_config": {"webhook_url": "https://hooks.example.com/pg"},
            }),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        api_key_headers(raw_key),
        &prompt_body("Send billing incidents to our webhook"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["routing_rule"]["name"], "Hooks");
    // API-key callers never reveal secrets: the webhook_url is
    // masked in the response, though stored verbatim.
    assert!(!body.contains("hooks.example.com"), "{body}");
    assert!(body.contains("********"), "{body}");
    let row = routing_rule_row(
        &pool,
        executed["routing_rule"]["id"].as_i64().unwrap() as i32,
    )
    .await;
    assert_eq!(row.4, "webhook");
    assert!(row.5.contains("hooks.example.com"), "{}", row.5);
    assert_eq!(routing_rule_count(&pool, org_a).await, 1);
    stub.abort();
}

#[tokio::test]
async fn create_routing_rule_webhook_ssrf_blocked_422() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "create_routing_rule",
            json!({
                "name": "Bad hook",
                "match_tag": "billing",
                "target_channel": "webhook",
                "target_config": {"webhook_url": "http://10.0.0.1:9/hook"},
            }),
        ),
    )
    .await
    else {
        return;
    };

    let (status, _body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Send billing incidents to a private hook"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
    assert_eq!(routing_rule_count(&pool, org_a).await, 0);
    assert_eq!(audit_count(&pool, org_a, "routing_rule.create").await, 0);
    stub.abort();
}

#[tokio::test]
async fn create_routing_rule_catch_all_422() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "create_routing_rule",
            json!({
                "name": "Catch all",
                "target_channel": "email",
                "target_config": {"emails": ["ops@example.com"]},
            }),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Route everything to ops@example.com"),
    )
    .await;
    // Draft-schema failures fall back to a plain search (never a
    // write); the strict rejection itself is covered by the unit
    // tests for `validate_create_routing_rule_draft`.
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "search");
    assert!(executed["fallback"].as_bool().unwrap());
    assert!(executed["routing_rule"].is_null());
    assert_eq!(routing_rule_count(&pool, org_a).await, 0);
    assert_eq!(audit_count(&pool, org_a, "routing_rule.create").await, 0);
    stub.abort();
}

#[tokio::test]
async fn create_routing_rule_unknown_config_key_422() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "create_routing_rule",
            json!({
                "name": "Slack hook",
                "match_tag": "billing",
                "target_channel": "email",
                "target_config": {"emails": ["ops@example.com"], "bot_token": "xoxb-secret"},
            }),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Route billing incidents with a bot token"),
    )
    .await;
    // Human-only config keys fail draft validation, which falls
    // back to a plain search with no write.
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "search");
    assert!(executed["fallback"].as_bool().unwrap());
    assert!(executed["routing_rule"].is_null());
    assert_eq!(routing_rule_count(&pool, org_a).await, 0);
    assert_eq!(audit_count(&pool, org_a, "routing_rule.create").await, 0);
    stub.abort();
}

#[tokio::test]
async fn update_routing_rule_by_id_replaces_config_and_audits() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let rule_id = insert_routing_rule(&pool, org_a, "Old name", Some("major"), None).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "update_routing_rule",
            json!({
                "id": rule_id,
                "priority": 10,
                "target_config": {"emails": ["new@example.com", "second@example.com"]},
            }),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Bump the priority and replace the emails"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "update_routing_rule");
    assert_eq!(executed["routing_rule"]["priority"], 10);
    assert_eq!(executed["routing_rule"]["match_severity"], "major");
    let row = routing_rule_row(&pool, rule_id).await;
    assert_eq!(row.1, 10);
    assert_eq!(
        row.5,
        r#"{"emails":["new@example.com","second@example.com"]}"#
    );
    assert_eq!(audit_count(&pool, org_a, "routing_rule.update").await, 1);
    stub.abort();
}

#[tokio::test]
async fn update_routing_rule_by_name_unique_and_duplicate() {
    let _guard = LOCK.lock().await;
    let Some(mut pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    insert_routing_rule(&pool, org_a, "Dup", Some("major"), None).await;
    insert_routing_rule(&pool, org_a, "Dup", Some("minor"), None).await;
    let unique_id = insert_routing_rule(&pool, org_a, "Unique", Some("critical"), None).await;

    let Some((pool2, app, stub)) = setup_llm_on_pool(
        pool.clone(),
        llm_draft(
            "update_routing_rule",
            json!({"name": "Unique", "priority": 42}),
        ),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Change Unique's priority"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let row = routing_rule_row(&pool2, unique_id).await;
    assert_eq!(row.1, 42);
    stub.abort();
    pool = pool2;

    let Some((_pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "update_routing_rule",
            json!({"name": "Dup", "priority": 42}),
        ),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Change Dup's priority"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert!(body.contains("target_ambiguous"), "{body}");
    stub.abort();
}

#[tokio::test]
async fn update_routing_rule_unknown_target_422() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let Some((_pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "update_routing_rule",
            json!({"name": "Missing", "priority": 42}),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Change Missing's priority"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert!(body.contains("target_not_found"), "{body}");
    stub.abort();
}

#[tokio::test]
async fn update_routing_rule_clear_filter_via_null() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let rule_id = insert_routing_rule(&pool, org_a, "Tagged", Some("major"), Some("billing")).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "update_routing_rule",
            json!({"id": rule_id, "match_severity": Value::Null}),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Stop filtering Tagged by severity"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let row = routing_rule_row(&pool, rule_id).await;
    assert_eq!(row.2, None);
    assert_eq!(row.3, Some("billing".to_string()));
    stub.abort();
}

#[tokio::test]
async fn update_routing_rule_to_catch_all_422() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let rule_id = insert_routing_rule(&pool, org_a, "Only severity", Some("major"), None).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "update_routing_rule",
            json!({"id": rule_id, "match_severity": Value::Null}),
        ),
    )
    .await
    else {
        return;
    };

    let (status, _body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Clear the severity filter"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
    // Row unchanged.
    let row = routing_rule_row(&pool, rule_id).await;
    assert_eq!(row.2, Some("major".to_string()));
    assert_eq!(audit_count(&pool, org_a, "routing_rule.update").await, 0);
    stub.abort();
}

#[tokio::test]
async fn update_routing_rule_cross_tenant_by_id_422() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let rule_id = insert_routing_rule(&pool, org_b, "B rule", Some("major"), None).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft("update_routing_rule", json!({"id": rule_id, "priority": 1})),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Change that rule's priority"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert!(body.contains("target_not_found"), "{body}");
    let row = routing_rule_row(&pool, rule_id).await;
    assert_eq!(row.1, 100);
    stub.abort();
}

#[tokio::test]
async fn routing_rule_intents_503_when_ai_disabled() {
    let _guard = LOCK.lock().await;
    let Some(mut pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, false).await;
    for draft in [
        llm_draft(
            "create_routing_rule",
            json!({
                "name": "R",
                "match_tag": "t",
                "target_channel": "email",
                "target_config": {"emails": ["a@b.c"]},
            }),
        ),
        llm_draft("update_routing_rule", json!({"id": 1, "priority": 1})),
    ] {
        let Some((pool2, app, stub)) = setup_llm_on_pool(pool.clone(), draft).await else {
            return;
        };
        let (status, body) = post(
            &app,
            "/api/v1/copilot/commands",
            bearer(admin_a),
            &prompt_body("Do it"),
        )
        .await;
        assert_eq!(status, StatusCode::SERVICE_UNAVAILABLE, "{body}");
        assert!(body.contains("ai_disabled"), "{body}");
        stub.abort();
        pool = pool2;
    }
    assert_eq!(routing_rule_count(&pool, org_a).await, 0);
}

#[tokio::test]
async fn routing_rule_intents_member_forbidden() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, _admin_a, member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "create_routing_rule",
            json!({
                "name": "R",
                "match_tag": "t",
                "target_channel": "email",
                "target_config": {"emails": ["a@b.c"]},
            }),
        ),
    )
    .await
    else {
        return;
    };
    let (status, _body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(member_a),
        &prompt_body("Create a routing rule"),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    assert_eq!(routing_rule_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn create_routing_rule_via_api_key_has_null_audit_actor() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, _admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let raw_key = "pg_live_copilot-routing-test-key";
    insert_api_key(&pool, org_a, raw_key).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "create_routing_rule",
            json!({
                "name": "Key rule",
                "match_severity": "critical",
                "target_channel": "email",
                "target_config": {"emails": ["ops@example.com"]},
            }),
        ),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        api_key_headers(raw_key),
        &prompt_body("Create a routing rule via API key"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["routing_rule"]["name"], "Key rule");
    assert_eq!(routing_rule_count(&pool, org_a).await, 1);
    let actor_id: Option<i32> = sqlx::query_scalar(
        "SELECT actor_user_id FROM audit_logs WHERE org_id = $1 AND action = 'routing_rule.create'",
    )
    .bind(org_a)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(actor_id, None);
    stub.abort();
}

#[tokio::test]
async fn routing_rule_fallback_never_mutates() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    // No LLM configured: the deterministic fallback must not author
    // a routing rule from a prompt alone.
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Create a routing rule for critical incidents"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_ne!(executed["kind"], "create_routing_rule");
    assert_ne!(executed["kind"], "update_routing_rule");
    assert!(executed["routing_rule"].is_null());
    assert_eq!(routing_rule_count(&pool, org_a).await, 0);
    assert_eq!(audit_count(&pool, org_a, "routing_rule.create").await, 0);
}

#[tokio::test]
async fn create_service_via_llm_links_monitors() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let monitor_a = insert_monitor(&pool, org_a, "api-health", "https://example.com/api").await;
    let monitor_b = insert_monitor(&pool, org_a, "api-auth", "https://example.com/auth").await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "create_service",
            json!({
                "name": "Payments API",
                "tier": "tier1",
                "owner_email": "owner@example.com",
                "repo_url": "https://github.com/acme/payments",
                "description": "Handles card payments",
                "monitor_ids": [monitor_a, monitor_b],
            }),
        ),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Register the Payments API service and link its two monitors"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "create_service");
    assert_eq!(executed["service"]["name"], "Payments API");
    assert_eq!(executed["service"]["slug"], "payments-api");
    assert_eq!(executed["service"]["tier"], "tier1");
    assert_eq!(service_count(&pool, org_a).await, 1);
    let service_id = executed["service"]["id"].as_i64().unwrap() as i32;
    assert_eq!(service_link_count(&pool, service_id).await, 2);
    assert_eq!(audit_count(&pool, org_a, "service.create").await, 1);
    stub.abort();
}

#[tokio::test]
async fn create_service_derives_slug_and_defaults() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft("create_service", json!({"name": "Billing Worker"})),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Create a service for the Billing Worker"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["service"]["slug"], "billing-worker");
    assert_eq!(executed["service"]["tier"], "tier2");
    assert!(executed["service"]["owner_email"].is_null());
    assert_eq!(service_count(&pool, org_a).await, 1);
    stub.abort();
}

#[tokio::test]
async fn create_service_slug_collision_409() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    insert_service(&pool, org_a, "Existing", "payments-api").await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft("create_service", json!({"name": "Payments API"})),
    )
    .await
    else {
        return;
    };
    let (status, _body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Create the Payments API service"),
    )
    .await;
    assert_eq!(status, StatusCode::CONFLICT);
    assert_eq!(service_count(&pool, org_a).await, 1);
    stub.abort();
}

#[tokio::test]
async fn create_service_unknown_monitor_422_all_or_nothing() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "create_service",
            json!({"name": "Payments API", "monitor_ids": [99999]}),
        ),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Create the Payments API service and link monitor 99999"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert!(body.contains("target_not_found"), "{body}");
    assert_eq!(service_count(&pool, org_a).await, 0);
    assert_eq!(audit_count(&pool, org_a, "service.create").await, 0);
    stub.abort();
}

#[tokio::test]
async fn create_service_cross_tenant_monitor_422() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let foreign_monitor =
        insert_monitor(&pool, org_b, "other-api", "https://example.com/other").await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "create_service",
            json!({"name": "Payments API", "monitor_ids": [foreign_monitor]}),
        ),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Create the Payments API service and link that monitor"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert_eq!(service_count(&pool, org_a).await, 0);
    assert_eq!(service_count(&pool, org_b).await, 0);
    stub.abort();
}

#[tokio::test]
async fn create_service_ssrf_repo_url_422() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "create_service",
            json!({"name": "Internal", "repo_url": "https://10.0.0.1/repo"}),
        ),
    )
    .await
    else {
        return;
    };
    let (status, _body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Create a service with repo https://10.0.0.1/repo"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
    assert_eq!(service_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn update_service_by_id_renames_and_clears() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let service_id = insert_service(&pool, org_a, "Payments API", "payments-api").await;
    sqlx::query("UPDATE services SET owner_email = $1 WHERE id = $2")
        .bind("owner@example.com")
        .bind(service_id)
        .execute(&pool)
        .await
        .unwrap();
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "update_service",
            json!({
                "id": service_id,
                "name": "Payments Platform",
                "tier": "tier1",
                "owner_email": Value::Null,
                "description": "Renamed",
            }),
        ),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Rename the Payments API service and clear its owner email"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "update_service");
    assert_eq!(executed["service"]["name"], "Payments Platform");
    let (name, slug, tier, owner_email, _repo_url, description) =
        service_row(&pool, service_id).await;
    assert_eq!(name, "Payments Platform");
    assert_eq!(slug, "payments-api");
    assert_eq!(tier, "tier1");
    assert_eq!(owner_email, None);
    assert_eq!(description.as_deref(), Some("Renamed"));
    assert_eq!(audit_count(&pool, org_a, "service.update").await, 1);
    stub.abort();
}

#[tokio::test]
async fn update_service_by_slug_and_by_name() {
    let _guard = LOCK.lock().await;
    let Some(mut pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let by_slug_id = insert_service(&pool, org_a, "Payments API", "payments-api").await;
    let by_name_id = insert_service(&pool, org_a, "Billing Worker", "billing-worker").await;
    for draft in [
        llm_draft(
            "update_service",
            json!({"slug": "payments-api", "name": "Payments Platform"}),
        ),
        llm_draft(
            "update_service",
            json!({"name": "Billing Worker", "tier": "tier1"}),
        ),
    ] {
        let Some((pool2, app, stub)) = setup_llm_on_pool(pool.clone(), draft).await else {
            return;
        };
        let (status, body) = post(
            &app,
            "/api/v1/copilot/commands",
            bearer(admin_a),
            &prompt_body("Update that service"),
        )
        .await;
        assert_eq!(status, StatusCode::CREATED, "{body}");
        stub.abort();
        pool = pool2;
    }
    assert_eq!(service_row(&pool, by_slug_id).await.0, "Payments Platform");
    assert_eq!(service_row(&pool, by_name_id).await.2, "tier1");
    assert_eq!(audit_count(&pool, org_a, "service.update").await, 2);
}

#[tokio::test]
async fn update_service_ambiguous_name_422() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    insert_service(&pool, org_a, "Payments API", "payments-api-1").await;
    insert_service(&pool, org_a, "Payments API", "payments-api-2").await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "update_service",
            json!({"name": "Payments API", "tier": "tier1"}),
        ),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Make the Payments API tier1"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert!(body.contains("target_ambiguous"), "{body}");
    assert_eq!(audit_count(&pool, org_a, "service.update").await, 0);
    stub.abort();
}

#[tokio::test]
async fn update_service_cross_tenant_id_422() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let foreign_id = insert_service(&pool, org_b, "Other API", "other-api").await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "update_service",
            json!({"id": foreign_id, "name": "Hijacked"}),
        ),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Rename that service"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert_eq!(service_row(&pool, foreign_id).await.0, "Other API");
    stub.abort();
}

#[tokio::test]
async fn update_service_slug_rename_collision_409() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    insert_service(&pool, org_a, "First", "first").await;
    let second_id = insert_service(&pool, org_a, "Second", "second").await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft("update_service", json!({"id": second_id, "slug": "first"})),
    )
    .await
    else {
        return;
    };
    let (status, _body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Change the second service's slug to first"),
    )
    .await;
    assert_eq!(status, StatusCode::CONFLICT);
    assert_eq!(service_row(&pool, second_id).await.1, "second");
    stub.abort();
}

#[tokio::test]
async fn service_intents_503_when_ai_disabled() {
    let _guard = LOCK.lock().await;
    let Some(mut pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, false).await;
    for draft in [
        llm_draft("create_service", json!({"name": "Payments API"})),
        llm_draft("update_service", json!({"id": 1, "tier": "tier1"})),
    ] {
        let Some((pool2, app, stub)) = setup_llm_on_pool(pool.clone(), draft).await else {
            return;
        };
        let (status, body) = post(
            &app,
            "/api/v1/copilot/commands",
            bearer(admin_a),
            &prompt_body("Do it"),
        )
        .await;
        assert_eq!(status, StatusCode::SERVICE_UNAVAILABLE, "{body}");
        assert!(body.contains("ai_disabled"), "{body}");
        stub.abort();
        pool = pool2;
    }
    assert_eq!(service_count(&pool, org_a).await, 0);
}

#[tokio::test]
async fn service_intents_503_without_ai_settings() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    // No ai_settings row at all: the kill switch fails closed.
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft("create_service", json!({"name": "Payments API"})),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Create the Payments API service"),
    )
    .await;
    assert_eq!(status, StatusCode::SERVICE_UNAVAILABLE, "{body}");
    assert_eq!(service_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn service_intents_member_forbidden() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, _admin_a, member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft("create_service", json!({"name": "Payments API"})),
    )
    .await
    else {
        return;
    };
    let (status, _body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(member_a),
        &prompt_body("Create the Payments API service"),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    assert_eq!(service_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn create_service_via_api_key_has_null_audit_actor() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, _admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let raw_key = "pg_live_copilot-service-test-key";
    insert_api_key(&pool, org_a, raw_key).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft("create_service", json!({"name": "Key service"})),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        api_key_headers(raw_key),
        &prompt_body("Create a service via API key"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["service"]["name"], "Key service");
    assert_eq!(service_count(&pool, org_a).await, 1);
    let actor_id: Option<i32> = sqlx::query_scalar(
        "SELECT actor_user_id FROM audit_logs WHERE org_id = $1 AND action = 'service.create'",
    )
    .bind(org_a)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(actor_id, None);
    stub.abort();
}

#[tokio::test]
async fn service_fallback_never_mutates() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    // No LLM configured: the deterministic fallback must not author
    // a service from a prompt alone.
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Create a service for the Payments API"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_ne!(executed["kind"], "create_service");
    assert_ne!(executed["kind"], "update_service");
    assert!(executed["service"].is_null());
    assert_eq!(service_count(&pool, org_a).await, 0);
    assert_eq!(audit_count(&pool, org_a, "service.create").await, 0);
    assert_eq!(audit_count(&pool, org_a, "service.update").await, 0);
}

const RESTORE_WRITE_KEY: &str = "pg_live_test_restore_write_0001";

const RESTORE_CREATE_HTTP: &str = r#"{
    "name": "api", "url": "https://example.com", "method": "GET",
    "interval_seconds": 60, "timeout_ms": 5000, "expected_status": 200,
    "failure_threshold": 3
}"#;

async fn create_http_monitor(app: &axum::Router, raw_key: &str) -> serde_json::Value {
    let (status, body) = post(
        app,
        "/api/v1/monitors",
        api_key_headers(raw_key),
        RESTORE_CREATE_HTTP,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    serde_json::from_str(&body).unwrap()
}

async fn patch_http_monitor(app: &axum::Router, raw_key: &str, id: i64, body: &str) {
    let (status, body) = patch(
        app,
        &format!("/api/v1/monitors/{id}"),
        api_key_headers(raw_key),
        body,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
}

async fn latest_change_summary(pool: &PgPool, monitor_id: i32) -> Option<String> {
    sqlx::query_scalar(
        "SELECT change_summary FROM monitor_revisions WHERE monitor_id = $1 \
         ORDER BY version DESC LIMIT 1",
    )
    .bind(monitor_id)
    .fetch_one(pool)
    .await
    .unwrap()
}

/// Seed an org-A monitor at v1 (example.com / 60s) then PATCH it to v2
/// (other.example.com / 300s), returning the monitor id.
async fn seed_two_version_monitor(pool: &PgPool, app: &axum::Router, org_id: i32) -> i32 {
    insert_api_key(pool, org_id, RESTORE_WRITE_KEY).await;
    let created = create_http_monitor(app, RESTORE_WRITE_KEY).await;
    let id = created["id"].as_i64().unwrap() as i32;
    patch_http_monitor(
        app,
        RESTORE_WRITE_KEY,
        id as i64,
        r#"{"url": "https://other.example.com", "interval_seconds": 300}"#,
    )
    .await;
    id
}

#[tokio::test]
async fn restore_monitor_revision_by_id_and_version() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let monitor_id = seed_two_version_monitor(&pool, &app, org_a).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "restore_monitor_revision",
            json!({"target_id": monitor_id, "version": 1}),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Restore monitor api to version 1"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "restore_monitor_revision");
    assert_eq!(executed["monitor"]["url"], "https://example.com");
    assert_eq!(executed["monitor"]["interval_seconds"], 60);
    assert_eq!(revision_count(&pool, monitor_id).await, 3);
    assert_eq!(
        latest_change_summary(&pool, monitor_id).await.as_deref(),
        Some("Restored from v1")
    );
    assert_eq!(audit_count(&pool, org_a, "monitor.restore").await, 1);
    assert_eq!(audit_count(&pool, org_a, "copilot.executed").await, 1);
    // `copilot.executed` rows carry the command UUID in `resource_id`;
    // the executed monitor id lives in `metadata_json` (`resource_id`).
    let executed_metadata_raw: String = sqlx::query_scalar(
        "SELECT metadata_json FROM audit_logs WHERE org_id = $1 AND action = 'copilot.executed' \
         ORDER BY id DESC LIMIT 1",
    )
    .bind(org_a)
    .fetch_one(&pool)
    .await
    .unwrap();
    let executed_metadata: serde_json::Value =
        serde_json::from_str(&executed_metadata_raw).unwrap();
    assert_eq!(
        executed_metadata["resource_id"],
        json!(monitor_id.to_string())
    );
    stub.abort();
}

#[tokio::test]
async fn restore_monitor_revision_by_name_and_revision_id() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let monitor_id = seed_two_version_monitor(&pool, &app, org_a).await;
    let (status, body) = get(
        &app,
        &format!("/api/v1/monitors/{monitor_id}/revisions"),
        bearer(admin_a),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let revisions: Vec<serde_json::Value> = serde_json::from_str(&body).unwrap();
    let v1_id = revisions
        .iter()
        .find(|r| r["version"] == serde_json::json!(1))
        .and_then(|r| r["id"].as_i64())
        .unwrap() as i32;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "restore_monitor_revision",
            json!({"target_name": "api", "revision_id": v1_id}),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Restore the api monitor to its first revision"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "restore_monitor_revision");
    assert_eq!(executed["monitor"]["url"], "https://example.com");
    assert_eq!(
        latest_change_summary(&pool, monitor_id).await.as_deref(),
        Some("Restored from v1")
    );
    stub.abort();
}

#[tokio::test]
async fn restore_monitor_revision_by_url() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let monitor_id = seed_two_version_monitor(&pool, &app, org_a).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "restore_monitor_revision",
            json!({"target_url": "https://other.example.com", "version": 1}),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Restore https://other.example.com to version 1"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["monitor"]["url"], "https://example.com");
    assert_eq!(revision_count(&pool, monitor_id).await, 3);
    stub.abort();
}

#[tokio::test]
async fn restore_monitor_revision_current_version_appends() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let monitor_id = seed_two_version_monitor(&pool, &app, org_a).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "restore_monitor_revision",
            json!({"target_id": monitor_id, "version": 2}),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Restore monitor api to version 2"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["monitor"]["url"], "https://other.example.com");
    // Restoring the current version still appends a new revision.
    assert_eq!(revision_count(&pool, monitor_id).await, 3);
    assert_eq!(
        latest_change_summary(&pool, monitor_id).await.as_deref(),
        Some("Restored from v2")
    );
    stub.abort();
}

#[tokio::test]
async fn restore_monitor_revision_foreign_monitor_422() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let foreign_id = insert_monitor(&pool, org_b, "foreign", "https://foreign.example.com").await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "restore_monitor_revision",
            json!({"target_id": foreign_id, "version": 1}),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Restore that foreign monitor to version 1"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert!(body.contains("target_not_found"), "{body}");
    assert_eq!(revision_count(&pool, foreign_id).await, 0);
    assert_eq!(audit_count(&pool, org_a, "monitor.restore").await, 0);
    assert_eq!(executed_command_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn restore_monitor_revision_foreign_revision_422() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let own_id = insert_monitor(&pool, org_a, "api", "https://example.com").await;
    let foreign_id = insert_monitor(&pool, org_b, "foreign", "https://foreign.example.com").await;
    let foreign_revision_id: i32 = sqlx::query_scalar(
        "INSERT INTO monitor_revisions (org_id, monitor_id, version, snapshot) \
         VALUES ($1, $2, 1, '{\"url\": \"https://foreign.example.com\"}') RETURNING id",
    )
    .bind(org_b)
    .bind(foreign_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "restore_monitor_revision",
            json!({"target_id": own_id, "revision_id": foreign_revision_id}),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Restore api to that revision"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert!(body.contains("target_not_found"), "{body}");
    assert_eq!(revision_count(&pool, own_id).await, 0);
    stub.abort();
}

#[tokio::test]
async fn restore_monitor_revision_ambiguous_url_422() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    insert_monitor(&pool, org_a, "dup-one", "https://dup.example.com").await;
    insert_monitor(&pool, org_a, "dup-two", "https://dup.example.com").await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "restore_monitor_revision",
            json!({"target_url": "https://dup.example.com", "version": 1}),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Restore https://dup.example.com to version 1"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert!(body.contains("target_ambiguous"), "{body}");
    assert_eq!(audit_count(&pool, org_a, "monitor.restore").await, 0);
    stub.abort();
}

#[tokio::test]
async fn restore_monitor_revision_503_without_ai_settings_row() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (_org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "restore_monitor_revision",
            json!({"target_id": 1, "version": 1}),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Restore monitor 1 to version 1"),
    )
    .await;
    assert_eq!(status, StatusCode::SERVICE_UNAVAILABLE, "{body}");
    assert!(body.contains("ai_disabled"), "{body}");
    assert_eq!(command_count(&pool, _org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn restore_monitor_revision_503_when_ai_disabled() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "restore_monitor_revision",
        json!({"target_id": 1, "version": 1}),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, false).await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Restore monitor 1 to version 1"),
    )
    .await;
    assert_eq!(status, StatusCode::SERVICE_UNAVAILABLE, "{body}");
    assert!(body.contains("ai_disabled"), "{body}");
    assert_eq!(command_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn restore_monitor_revision_member_403() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_a, _org_b, _admin_a, member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let monitor_id = seed_two_version_monitor(&pool, &app, org_a).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "restore_monitor_revision",
            json!({"target_id": monitor_id, "version": 1}),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(member_a),
        &prompt_body("Restore monitor api to version 1"),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN, "{body}");
    assert_eq!(revision_count(&pool, monitor_id).await, 2);
    stub.abort();
}

#[tokio::test]
async fn restore_monitor_revision_via_api_key_has_null_actor() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_a, _org_b, _admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let monitor_id = seed_two_version_monitor(&pool, &app, org_a).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "restore_monitor_revision",
            json!({"target_id": monitor_id, "version": 1}),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        api_key_headers(RESTORE_WRITE_KEY),
        &prompt_body("Restore monitor api to version 1"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["monitor"]["url"], "https://example.com");
    let actor_id: Option<i32> = sqlx::query_scalar(
        "SELECT actor_user_id FROM audit_logs WHERE org_id = $1 AND action = 'monitor.restore' \
         ORDER BY id DESC LIMIT 1",
    )
    .bind(org_a)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(actor_id, None);
    stub.abort();
}

#[tokio::test]
async fn restore_monitor_revision_corrupt_snapshot_400() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let monitor_id = insert_monitor(&pool, org_a, "api", "https://example.com").await;
    sqlx::query(
        "INSERT INTO monitor_revisions (org_id, monitor_id, version, snapshot, change_summary) \
         VALUES ($1, $2, 1, 'not json', 'fixture')",
    )
    .bind(org_a)
    .bind(monitor_id)
    .execute(&pool)
    .await
    .unwrap();
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "restore_monitor_revision",
            json!({"target_id": monitor_id, "version": 1}),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Restore monitor api to version 1"),
    )
    .await;
    assert_eq!(status, StatusCode::BAD_REQUEST, "{body}");
    assert_eq!(revision_count(&pool, monitor_id).await, 1);
    assert_eq!(audit_count(&pool, org_a, "monitor.restore").await, 0);
    stub.abort();
}

#[tokio::test]
async fn restore_monitor_revision_stale_fk_400() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let monitor_id = seed_two_version_monitor(&pool, &app, org_a).await;
    // Point the v1 snapshot at an escalation policy that does not
    // exist; the shared restore helper must re-validate FKs.
    let snapshot: String = sqlx::query_scalar(
        "SELECT snapshot FROM monitor_revisions WHERE monitor_id = $1 AND version = 1",
    )
    .bind(monitor_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    let mut snapshot: serde_json::Value = serde_json::from_str(&snapshot).unwrap();
    snapshot["escalation_policy_id"] = serde_json::json!(999_999);
    sqlx::query("UPDATE monitor_revisions SET snapshot = $2 WHERE monitor_id = $1 AND version = 1")
        .bind(monitor_id)
        .bind(snapshot.to_string())
        .execute(&pool)
        .await
        .unwrap();
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "restore_monitor_revision",
            json!({"target_id": monitor_id, "version": 1}),
        ),
    )
    .await
    else {
        return;
    };

    let (status, _body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Restore monitor api to version 1"),
    )
    .await;
    assert_eq!(status, StatusCode::BAD_REQUEST);
    assert_eq!(revision_count(&pool, monitor_id).await, 2);
    assert_eq!(audit_count(&pool, org_a, "monitor.restore").await, 0);
    stub.abort();
}

fn oncall_create_draft() -> serde_json::Value {
    json!({
        "name": "Primary",
        "timezone": "America/New_York",
        "rotation_type": "daily",
        "handoff_hour_utc": 8,
        "participants": [
            {"name": "Ada Lovelace", "email": "ada@example.com"},
            {"name": "Grace Hopper", "email": "grace@example.com"},
        ],
    })
}

#[tokio::test]
async fn create_oncall_schedule_via_llm() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft("create_oncall_schedule", oncall_create_draft()),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Create a daily on-call schedule for Ada and Grace at 8am"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "create_oncall_schedule");
    assert_eq!(executed["oncall_schedule"]["name"], "Primary");
    assert_eq!(executed["oncall_schedule"]["timezone"], "America/New_York");
    assert_eq!(executed["oncall_schedule"]["rotation_type"], "daily");
    assert_eq!(executed["oncall_schedule"]["handoff_hour_utc"], 8);
    assert_eq!(
        executed["oncall_schedule"]["participants"]
            .as_array()
            .unwrap()
            .len(),
        2
    );
    assert_eq!(oncall_schedule_count(&pool, org_a).await, 1);
    assert_eq!(audit_count(&pool, org_a, "oncall.create").await, 1);
    // Audit metadata carries the participant count only, never emails.
    let metadata: String = sqlx::query_scalar(
        "SELECT metadata_json FROM audit_logs WHERE org_id = $1 AND action = 'oncall.create'",
    )
    .bind(org_a)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert!(!metadata.contains("ada@example.com"), "{metadata}");
    assert!(metadata.contains("\"participants\":2"), "{metadata}");
    stub.abort();
}

#[tokio::test]
async fn create_oncall_schedule_bad_timezone_falls_back_to_search() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let mut draft = oncall_create_draft();
    draft["timezone"] = json!("Mars/Olympus");
    let Some((pool, app, stub)) =
        setup_llm_on_pool(pool, llm_draft("create_oncall_schedule", draft)).await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Create a schedule in the Mars timezone"),
    )
    .await;
    // A rejected draft falls back to deterministic search, never a write.
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "search");
    assert!(executed["oncall_schedule"].is_null());
    assert_eq!(oncall_schedule_count(&pool, org_a).await, 0);
    assert_eq!(audit_count(&pool, org_a, "oncall.create").await, 0);
    stub.abort();
}

#[tokio::test]
async fn create_oncall_schedule_bad_email_falls_back_to_search() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let mut draft = oncall_create_draft();
    draft["participants"] = json!([
        {"name": "Ada Lovelace", "email": "not-an-email"},
    ]);
    let Some((pool, app, stub)) =
        setup_llm_on_pool(pool, llm_draft("create_oncall_schedule", draft)).await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Create a schedule with a bad participant email"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "search");
    assert!(executed["oncall_schedule"].is_null());
    assert_eq!(oncall_schedule_count(&pool, org_a).await, 0);
    assert_eq!(audit_count(&pool, org_a, "oncall.create").await, 0);
    stub.abort();
}

#[tokio::test]
async fn update_oncall_schedule_by_id_replaces_participants() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let schedule_id = insert_oncall_schedule(&pool, org_a, "Primary").await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "update_oncall_schedule",
            json!({
                "id": schedule_id,
                "participants": [
                    {"name": "Lin Torvald", "email": "lin@example.com"},
                ],
            }),
        ),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Replace the Primary roster with only Lin"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "update_oncall_schedule");
    assert_eq!(executed["oncall_schedule"]["id"], json!(schedule_id));
    assert_eq!(
        executed["oncall_schedule"]["participants"]
            .as_array()
            .unwrap()
            .len(),
        1
    );
    let (_name, _tz, _rotation, _hour, participants_json) =
        oncall_schedule_row(&pool, schedule_id).await;
    assert!(
        participants_json.contains("lin@example.com"),
        "{participants_json}"
    );
    assert!(
        !participants_json.contains("ada@example.com"),
        "{participants_json}"
    );
    assert_eq!(audit_count(&pool, org_a, "oncall.update").await, 1);
    stub.abort();
}

#[tokio::test]
async fn update_oncall_schedule_by_unique_name() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let schedule_id = insert_oncall_schedule(&pool, org_a, "Primary").await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "update_oncall_schedule",
            json!({
                "name": "Primary",
                "timezone": "Europe/Berlin",
            }),
        ),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Move the Primary schedule to Berlin time"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["oncall_schedule"]["id"], json!(schedule_id));
    // `name` was the locator, not a rename.
    assert_eq!(executed["oncall_schedule"]["name"], "Primary");
    assert_eq!(executed["oncall_schedule"]["timezone"], "Europe/Berlin");
    assert_eq!(audit_count(&pool, org_a, "oncall.update").await, 1);
    stub.abort();
}

#[tokio::test]
async fn update_oncall_schedule_ambiguous_name_422() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    insert_oncall_schedule(&pool, org_a, "Primary").await;
    insert_oncall_schedule(&pool, org_a, "Primary").await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "update_oncall_schedule",
            json!({"name": "Primary", "timezone": "UTC"}),
        ),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Update the Primary schedule timezone"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert!(body.contains("target_ambiguous"), "{body}");
    assert_eq!(audit_count(&pool, org_a, "oncall.update").await, 0);
    stub.abort();
}

#[tokio::test]
async fn update_oncall_schedule_cross_tenant_422() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    insert_ai_settings(&pool, org_b, true).await;
    let foreign_id = insert_oncall_schedule(&pool, org_b, "Secret").await;
    // By id: a foreign schedule id is the opaque target_not_found.
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "update_oncall_schedule",
            json!({"id": foreign_id, "timezone": "UTC"}),
        ),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Update that other org's schedule"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert!(body.contains("target_not_found"), "{body}");
    stub.abort();
    // By name: a foreign schedule name is likewise not found.
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "update_oncall_schedule",
            json!({"name": "Secret", "timezone": "UTC"}),
        ),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Update the Secret schedule timezone"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert!(body.contains("target_not_found"), "{body}");
    assert_eq!(audit_count(&pool, org_a, "oncall.update").await, 0);
    stub.abort();
}

#[tokio::test]
async fn oncall_schedule_ai_disabled_503() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, false).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft("create_oncall_schedule", oncall_create_draft()),
    )
    .await
    else {
        return;
    };
    let (status, _body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Create a schedule while AI is disabled"),
    )
    .await;
    assert_eq!(status, StatusCode::SERVICE_UNAVAILABLE);
    assert_eq!(oncall_schedule_count(&pool, org_a).await, 0);
    assert_eq!(command_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn create_oncall_schedule_via_api_key_has_null_audit_actor() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, _admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let raw_key = "pg_live_copilot-oncall-test-key";
    insert_api_key(&pool, org_a, raw_key).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft("create_oncall_schedule", oncall_create_draft()),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        api_key_headers(raw_key),
        &prompt_body("Create a schedule via API key"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["oncall_schedule"]["name"], "Primary");
    assert_eq!(oncall_schedule_count(&pool, org_a).await, 1);
    let actor_id: Option<i32> = sqlx::query_scalar(
        "SELECT actor_user_id FROM audit_logs WHERE org_id = $1 AND action = 'oncall.create'",
    )
    .bind(org_a)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(actor_id, None);
    stub.abort();
}

#[tokio::test]
async fn oncall_schedule_member_forbidden_403() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, _admin_a, member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft("create_oncall_schedule", oncall_create_draft()),
    )
    .await
    else {
        return;
    };
    let (status, _body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(member_a),
        &prompt_body("Create a schedule as a member"),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    assert_eq!(oncall_schedule_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn oncall_schedule_fallback_never_creates_schedule() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    // No LLM configured: the deterministic fallback must not author
    // an on-call schedule from a prompt alone.
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Create an on-call schedule for the platform team"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_ne!(executed["kind"], "create_oncall_schedule");
    assert_ne!(executed["kind"], "update_oncall_schedule");
    assert!(executed["oncall_schedule"].is_null());
    assert_eq!(oncall_schedule_count(&pool, org_a).await, 0);
    assert_eq!(audit_count(&pool, org_a, "oncall.create").await, 0);
    assert_eq!(audit_count(&pool, org_a, "oncall.update").await, 0);
}

async fn dependency_count(pool: &PgPool, org_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM monitor_dependencies WHERE org_id = $1")
        .bind(org_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn insert_dependency(pool: &PgPool, org_id: i32, monitor_id: i32, depends_on_id: i32) {
    sqlx::query(
        "INSERT INTO monitor_dependencies (org_id, monitor_id, depends_on_monitor_id) \
         VALUES ($1, $2, $3)",
    )
    .bind(org_id)
    .bind(monitor_id)
    .bind(depends_on_id)
    .execute(pool)
    .await
    .unwrap();
}

#[tokio::test]
async fn create_monitor_dependency_by_ids() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let api = insert_monitor(&pool, org_a, "api", "https://api.example.com").await;
    let db = insert_monitor(&pool, org_a, "db", "https://db.example.com").await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "create_monitor_dependency",
            json!({ "monitor_id": api, "depends_on_monitor_id": db }),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Make api depend on db"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "create_monitor_dependency");
    assert_eq!(executed["monitor_dependency"]["monitor_id"], api);
    assert_eq!(executed["monitor_dependency"]["monitor_name"], "api");
    assert_eq!(executed["monitor_dependency"]["depends_on_monitor_id"], db);
    assert_eq!(
        executed["monitor_dependency"]["depends_on_monitor_name"],
        "db"
    );
    assert_eq!(dependency_count(&pool, org_a).await, 1);
    assert_eq!(
        audit_count(&pool, org_a, "monitor.dependency.create").await,
        1
    );
    stub.abort();
}

#[tokio::test]
async fn create_monitor_dependency_by_name_and_name_url() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "create_monitor_dependency",
        json!({
            "monitor_name": "api",
            "depends_on_monitor_name": "db",
            "depends_on_monitor_url": "https://db.example.com",
        }),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    insert_monitor(&pool, org_a, "api", "https://api.example.com").await;
    insert_monitor(&pool, org_a, "db", "https://db.example.com").await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Make api depend on db"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["monitor_dependency"]["monitor_name"], "api");
    assert_eq!(
        executed["monitor_dependency"]["depends_on_monitor_name"],
        "db"
    );
    assert_eq!(dependency_count(&pool, org_a).await, 1);
    stub.abort();
}

#[tokio::test]
async fn create_monitor_dependency_by_url_only() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "create_monitor_dependency",
        json!({
            "monitor_url": "https://api.example.com",
            "depends_on_monitor_url": "https://db.example.com",
        }),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    insert_monitor(&pool, org_a, "api", "https://api.example.com").await;
    insert_monitor(&pool, org_a, "db", "https://db.example.com").await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Make the api site depend on the db site"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    assert_eq!(dependency_count(&pool, org_a).await, 1);
    stub.abort();
}

#[tokio::test]
async fn create_monitor_dependency_ambiguous_url_422() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "create_monitor_dependency",
        json!({
            "monitor_url": "https://shared.example.com",
            "depends_on_monitor_name": "db",
        }),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    insert_monitor(&pool, org_a, "api-one", "https://shared.example.com").await;
    insert_monitor(&pool, org_a, "api-two", "https://shared.example.com").await;
    insert_monitor(&pool, org_a, "db", "https://db.example.com").await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Make the shared site depend on db"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert!(body.contains("target_ambiguous"), "{body}");
    assert_eq!(dependency_count(&pool, org_a).await, 0);
    assert_eq!(command_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn create_monitor_dependency_cross_tenant_and_missing_422() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let api = insert_monitor(&pool, org_a, "api", "https://api.example.com").await;
    let foreign_db = insert_monitor(&pool, org_b, "db", "https://db.example.com").await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "create_monitor_dependency",
            json!({ "monitor_id": api, "depends_on_monitor_id": foreign_db }),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Make api depend on db"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert!(body.contains("target_not_found"), "{body}");
    assert_eq!(dependency_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn create_monitor_dependency_self_and_duplicate_and_cycle() {
    // Self-edge: 422.
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let api = insert_monitor(&pool, org_a, "api", "https://api.example.com").await;
    let _db = insert_monitor(&pool, org_a, "db", "https://db.example.com").await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "create_monitor_dependency",
            json!({ "monitor_id": api, "depends_on_monitor_id": api }),
        ),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Make api depend on itself"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert_eq!(dependency_count(&pool, org_a).await, 0);
    stub.abort();

    // Duplicate: 409 (seeded edge, then repeat the draft).
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let api = insert_monitor(&pool, org_a, "api", "https://api.example.com").await;
    let db = insert_monitor(&pool, org_a, "db", "https://db.example.com").await;
    insert_dependency(&pool, org_a, api, db).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "create_monitor_dependency",
            json!({ "monitor_id": api, "depends_on_monitor_id": db }),
        ),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Make api depend on db again"),
    )
    .await;
    assert_eq!(status, StatusCode::CONFLICT, "{body}");
    assert_eq!(dependency_count(&pool, org_a).await, 1);
    stub.abort();

    // Cycle: existing db -> api, new api -> db closes the loop: 422.
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let api = insert_monitor(&pool, org_a, "api", "https://api.example.com").await;
    let db = insert_monitor(&pool, org_a, "db", "https://db.example.com").await;
    insert_dependency(&pool, org_a, db, api).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "create_monitor_dependency",
            json!({ "monitor_id": api, "depends_on_monitor_id": db }),
        ),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Make api depend on db"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert_eq!(dependency_count(&pool, org_a).await, 1);
    stub.abort();
}

#[tokio::test]
async fn create_monitor_dependency_member_403_and_ai_disabled_503() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "create_monitor_dependency",
        json!({ "monitor_name": "api", "depends_on_monitor_name": "db" }),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, _admin_a, member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    insert_monitor(&pool, org_a, "api", "https://api.example.com").await;
    insert_monitor(&pool, org_a, "db", "https://db.example.com").await;

    let (status, _body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(member_a),
        &prompt_body("Make api depend on db"),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    assert_eq!(dependency_count(&pool, org_a).await, 0);
    stub.abort();

    // AI disabled: 503 ai_disabled, no write.
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "create_monitor_dependency",
        json!({ "monitor_name": "api", "depends_on_monitor_name": "db" }),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, false).await;
    insert_monitor(&pool, org_a, "api", "https://api.example.com").await;
    insert_monitor(&pool, org_a, "db", "https://db.example.com").await;
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Make api depend on db"),
    )
    .await;
    assert_eq!(status, StatusCode::SERVICE_UNAVAILABLE, "{body}");
    assert!(body.contains("ai_disabled"), "{body}");
    assert_eq!(dependency_count(&pool, org_a).await, 0);
    stub.abort();

    // Missing ai_settings row: fail closed, also 503.
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "create_monitor_dependency",
        json!({ "monitor_name": "api", "depends_on_monitor_name": "db" }),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_monitor(&pool, org_a, "api", "https://api.example.com").await;
    insert_monitor(&pool, org_a, "db", "https://db.example.com").await;
    let (status, _body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Make api depend on db"),
    )
    .await;
    assert_eq!(status, StatusCode::SERVICE_UNAVAILABLE);
    stub.abort();
}

#[tokio::test]
async fn create_monitor_dependency_via_api_key_audits_null_actor() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, _admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let api = insert_monitor(&pool, org_a, "api", "https://api.example.com").await;
    let db = insert_monitor(&pool, org_a, "db", "https://db.example.com").await;
    let raw_key = "pgk_mdi_test_key_0123456789abcdef";
    insert_api_key(&pool, org_a, raw_key).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "create_monitor_dependency",
            json!({ "monitor_id": api, "depends_on_monitor_id": db }),
        ),
    )
    .await
    else {
        return;
    };

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        api_key_headers(raw_key),
        &prompt_body("Make api depend on db"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    assert_eq!(dependency_count(&pool, org_a).await, 1);
    let actor: Option<Option<i32>> = sqlx::query_scalar(
        "SELECT actor_user_id FROM audit_logs \
         WHERE org_id = $1 AND action = 'monitor.dependency.create' ORDER BY id DESC LIMIT 1",
    )
    .bind(org_a)
    .fetch_optional(&pool)
    .await
    .unwrap();
    assert_eq!(actor, Some(None), "API-key writes must audit actor_id NULL");
    stub.abort();
}

#[tokio::test]
async fn delete_monitor_dependency_by_ids_and_names() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let api = insert_monitor(&pool, org_a, "api", "https://api.example.com").await;
    let db = insert_monitor(&pool, org_a, "db", "https://db.example.com").await;
    insert_dependency(&pool, org_a, api, db).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "delete_monitor_dependency",
            json!({ "monitor_id": api, "depends_on_monitor_id": db }),
        ),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Remove the api dependency on db"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "delete_monitor_dependency");
    assert!(executed["deleted_id"].is_number());
    assert_eq!(executed["deleted_name"], "api → db");
    assert_eq!(dependency_count(&pool, org_a).await, 0);
    assert_eq!(
        audit_count(&pool, org_a, "monitor.dependency.delete").await,
        1
    );
    stub.abort();

    // By names.
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "delete_monitor_dependency",
        json!({
            "monitor_name": "api",
            "depends_on_monitor_name": "db",
        }),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let api = insert_monitor(&pool, org_a, "api", "https://api.example.com").await;
    let db = insert_monitor(&pool, org_a, "db", "https://db.example.com").await;
    insert_dependency(&pool, org_a, api, db).await;
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Remove the api dependency on db"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    assert_eq!(dependency_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn delete_monitor_dependency_missing_edge_and_cross_tenant_422() {
    let _guard = LOCK.lock().await;
    let Some((pool, app, stub)) = setup_llm(llm_draft(
        "delete_monitor_dependency",
        json!({ "monitor_name": "api", "depends_on_monitor_name": "db" }),
    ))
    .await
    else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    insert_monitor(&pool, org_a, "api", "https://api.example.com").await;
    insert_monitor(&pool, org_a, "db", "https://db.example.com").await;
    // Monitors exist but no edge between them.
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Remove the api dependency on db"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert!(body.contains("target_not_found"), "{body}");
    stub.abort();

    // Cross-tenant: both ids belong to org B.
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let foreign_api = insert_monitor(&pool, org_b, "api", "https://api.example.com").await;
    let foreign_db = insert_monitor(&pool, org_b, "db", "https://db.example.com").await;
    insert_dependency(&pool, org_b, foreign_api, foreign_db).await;
    let Some((pool, app, stub)) = setup_llm_on_pool(
        pool,
        llm_draft(
            "delete_monitor_dependency",
            json!({
                "monitor_id": foreign_api,
                "depends_on_monitor_id": foreign_db,
            }),
        ),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Remove the api dependency on db"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert!(body.contains("target_not_found"), "{body}");
    assert_eq!(dependency_count(&pool, org_b).await, 1);
    stub.abort();
}

#[tokio::test]
async fn dependency_fallback_never_authors() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    insert_monitor(&pool, org_a, "api", "https://api.example.com").await;
    insert_monitor(&pool, org_a, "db", "https://db.example.com").await;
    // No LLM configured: the deterministic fallback must not author
    // dependency edges from a prompt alone.
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Make api depend on db"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_ne!(executed["kind"], "create_monitor_dependency");
    assert_ne!(executed["kind"], "delete_monitor_dependency");
    assert!(executed["monitor_dependency"].is_null());
    assert_eq!(dependency_count(&pool, org_a).await, 0);
}
