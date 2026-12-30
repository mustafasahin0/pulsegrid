//! Remediation executor integration tests: `run_remediation_action`
//! proposals queue a `remediation_fire_intents` row in-transaction and
//! the worker drain fires the pre-configured webhook through
//! `apply_action` post-commit. Postgres-gated (`TEST_DATABASE_URL`);
//! hand-written per-test DDL (never the sqlx migration chain), mirroring
//! `incident_commander.rs`, extended with the remediation tables.
//! Loopback HTTP stubs need `SsrfConfig.allowed_hosts = ["127.0.0.1"]`
//! so `pin_http_url` does not block the test target.

use std::net::SocketAddr;
use std::sync::Arc;
use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::net::{TcpListener, TcpStream};
use tokio::sync::Mutex;

use axum::body::Body;
use axum::extract::ConnectInfo;
use axum::http::{header, Method, Request, StatusCode};
use pulsegrid_rust::app::build_router;
use pulsegrid_rust::config::Config;
use pulsegrid_rust::core::security::create_token;
use pulsegrid_rust::core::ssrf::SsrfConfig;
use pulsegrid_rust::state::AppState;
use pulsegrid_rust::worker::remediation_intents::drain_remediation_fire_intents;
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
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at TIMESTAMPTZ,
    acknowledged_at TIMESTAMPTZ,
    acknowledged_by INTEGER,
    suppressed_by_dependency BOOLEAN,
    fingerprint TEXT,
    current_escalation_step INTEGER NOT NULL DEFAULT 0,
    last_escalated_at TIMESTAMPTZ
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
    fingerprint VARCHAR(64) NOT NULL,
    title VARCHAR(255) NOT NULL,
    occurrence_count INTEGER NOT NULL DEFAULT 1,
    first_seen TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (org_id, fingerprint)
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
    title TEXT NOT NULL,
    description TEXT,
    owner_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    priority TEXT NOT NULL DEFAULT 'medium',
    status TEXT NOT NULL DEFAULT 'open',
    due_date TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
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
    id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    org_id INTEGER NOT NULL UNIQUE REFERENCES organizations(id) ON DELETE CASCADE,
    enabled BOOLEAN NOT NULL DEFAULT FALSE,
    ai_first_ui BOOLEAN NOT NULL DEFAULT FALSE,
    model VARCHAR(128) NOT NULL DEFAULT 'gpt-4o-mini',
    base_url TEXT,
    api_key_hash VARCHAR(128),
    autonomy VARCHAR(32) NOT NULL DEFAULT 'low_risk_auto',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS ai_runs (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    kind VARCHAR(32) NOT NULL DEFAULT 'triage',
    model VARCHAR(128) NOT NULL,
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
    monitor_id INTEGER REFERENCES monitors(id) ON DELETE CASCADE,
    match_severity VARCHAR(20),
    reason TEXT,
    starts_at TIMESTAMPTZ NOT NULL,
    ends_at TIMESTAMPTZ NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    suppressed_count INTEGER NOT NULL DEFAULT 0,
    created_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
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
    policy_id INTEGER NOT NULL REFERENCES escalation_policies(id) ON DELETE CASCADE,
    step_order INTEGER NOT NULL,
    delay_minutes INTEGER NOT NULL DEFAULT 0,
    alert_channel_id INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS incident_roles (
    id SERIAL PRIMARY KEY,
    incident_id INTEGER NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role VARCHAR(20) NOT NULL,
    assigned_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (incident_id, role)
);

CREATE TABLE IF NOT EXISTS remediation_actions (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    monitor_id INTEGER,
    trigger TEXT NOT NULL DEFAULT 'incident_opened',
    action_type TEXT NOT NULL DEFAULT 'webhook',
    url TEXT NOT NULL,
    method TEXT NOT NULL DEFAULT 'POST',
    headers TEXT,
    body_template TEXT,
    cooldown_seconds INTEGER NOT NULL DEFAULT 0,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS remediation_runs (
    id SERIAL PRIMARY KEY,
    action_id INTEGER NOT NULL REFERENCES remediation_actions(id) ON DELETE CASCADE,
    incident_id INTEGER,
    status TEXT NOT NULL,
    response_code INTEGER,
    duration_ms INTEGER,
    error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_remediation_runs_one_pending_per_action
    ON remediation_runs (action_id) WHERE status = 'pending';
CREATE TABLE IF NOT EXISTS remediation_fire_intents (
    id integer GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    org_id integer NOT NULL,
    action_id integer NOT NULL,
    incident_id integer NOT NULL,
    proposed_action_id integer NOT NULL UNIQUE,
    status varchar(20) NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'claimed', 'fired', 'skipped', 'failed')),
    run_id integer,
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    claimed_at timestamptz,
    completed_at timestamptz
);
CREATE INDEX IF NOT EXISTS ix_remediation_fire_intents_status_created
    ON remediation_fire_intents (status, created_at, id);
CREATE INDEX IF NOT EXISTS ix_remediation_fire_intents_org_id
    ON remediation_fire_intents (org_id);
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
    let guard = LOCK.lock().await;
    let pool = per_binary_pool().await?;
    sqlx::raw_sql("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
        .execute(&pool)
        .await
        .ok()?;
    sqlx::raw_sql(SCHEMA).execute(&pool).await.ok()?;
    sqlx::query(
        "TRUNCATE remediation_fire_intents, remediation_runs, remediation_actions, incident_roles, escalation_steps, escalation_policies, \
         alert_silences, ai_runs, ai_settings, agent_proposed_actions, \
         agent_investigation_steps, agent_investigations, action_items, \
         incident_runbook_runs, runbooks, anomaly_events, service_monitors, \
         deployments, monitor_dependencies, incident_updates, \
         incident_clusters, check_results, incidents, monitors, \
         audit_logs, memberships, users, organizations RESTART IDENTITY CASCADE",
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

async fn post(
    app: &axum::Router,
    path: &str,
    headers: Vec<(&str, String)>,
    body: &str,
) -> (StatusCode, String) {
    request(app, Method::POST, path, headers, Some(body.to_string())).await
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

async fn insert_monitor(
    pool: &PgPool,
    org_id: i32,
    name: &str,
    last_status: Option<&str>,
    escalation_policy_id: Option<i32>,
) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO monitors (org_id, name, url, last_status, escalation_policy_id) \
         VALUES ($1, $2, 'https://example.com', $3, $4) RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .bind(last_status)
    .bind(escalation_policy_id)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn insert_incident(
    pool: &PgPool,
    org_id: i32,
    monitor_id: Option<i32>,
    severity: &str,
    fingerprint: Option<&str>,
    started_offset_hours: i64,
) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO incidents (org_id, monitor_id, title, severity, status, started_at, fingerprint) \
         VALUES ($1, $2, 'Monitor down', $3, 'investigating', now() - ($4 || ' hours')::interval, $5) \
         RETURNING id",
    )
    .bind(org_id)
    .bind(monitor_id)
    .bind(severity)
    .bind(started_offset_hours.to_string())
    .bind(fingerprint)
    .fetch_one(pool)
    .await
    .unwrap()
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

async fn action_status(pool: &PgPool, action_id: i32) -> String {
    sqlx::query_scalar::<_, String>("SELECT status FROM agent_proposed_actions WHERE id = $1")
        .bind(action_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

// ---------------------------------------------------------------------------
// Remediation-executor helpers
// ---------------------------------------------------------------------------

fn drain_config() -> Config {
    Config {
        ssrf: SsrfConfig {
            allow_private_targets: false,
            allowed_hosts: vec!["127.0.0.1".to_string()],
        },
        ..Config::default()
    }
}

async fn drain(pool: &PgPool) {
    drain_remediation_fire_intents(pool, &drain_config()).await;
}

#[allow(clippy::too_many_arguments)]
async fn insert_remediation_action(
    pool: &PgPool,
    org_id: i32,
    monitor_id: Option<i32>,
    name: &str,
    url: &str,
    method: &str,
    headers: Option<&str>,
    body_template: Option<&str>,
    cooldown_seconds: i32,
    enabled: bool,
    trigger: &str,
    action_type: &str,
) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO remediation_actions \
         (org_id, name, monitor_id, trigger, action_type, url, method, headers, \
          body_template, cooldown_seconds, enabled) \
         VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11) RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .bind(monitor_id)
    .bind(trigger)
    .bind(action_type)
    .bind(url)
    .bind(method)
    .bind(headers)
    .bind(body_template)
    .bind(cooldown_seconds)
    .bind(enabled)
    .fetch_one(pool)
    .await
    .unwrap()
}

/// Hand-insert a pending `run_remediation_action` proposal on a fresh
/// investigation for `incident_id`. A later investigation trigger
/// self-heals pending rows, which is how the executor is exercised
/// with payloads the builder would never produce.
async fn insert_pending_remediation_proposal(
    pool: &PgPool,
    org_id: i32,
    incident_id: i32,
    payload_json: &str,
) -> i32 {
    let investigation_id: i32 = sqlx::query_scalar(
        "INSERT INTO agent_investigations (org_id, incident_id, status, provider) \
         VALUES ($1, $2, 'completed', 'deterministic') RETURNING id",
    )
    .bind(org_id)
    .bind(incident_id)
    .fetch_one(pool)
    .await
    .unwrap();
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO agent_proposed_actions \
         (investigation_id, org_id, action_type, title, rationale, payload_json, status) \
         VALUES ($1, $2, 'run_remediation_action', 'Run remediation action', 'seeded', $3, 'pending') \
         RETURNING id",
    )
    .bind(investigation_id)
    .bind(org_id)
    .bind(payload_json)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn insert_intent(
    pool: &PgPool,
    org_id: i32,
    action_id: i32,
    incident_id: i32,
    proposed_action_id: i32,
) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO remediation_fire_intents \
         (org_id, action_id, incident_id, proposed_action_id, status) \
         VALUES ($1, $2, $3, $4, 'pending') RETURNING id",
    )
    .bind(org_id)
    .bind(action_id)
    .bind(incident_id)
    .bind(proposed_action_id)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn intent_rows(pool: &PgPool) -> Vec<(i32, i32, i32, i32, String, Option<i32>)> {
    sqlx::query_as(
        "SELECT id, action_id, incident_id, proposed_action_id, status, run_id \
         FROM remediation_fire_intents ORDER BY id",
    )
    .fetch_all(pool)
    .await
    .unwrap()
}

async fn intent_count(pool: &PgPool) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM remediation_fire_intents")
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn run_rows(
    pool: &PgPool,
    action_id: i32,
) -> Vec<(i32, String, Option<i32>, Option<String>)> {
    sqlx::query_as(
        "SELECT id, status, response_code, error FROM remediation_runs \
         WHERE action_id = $1 ORDER BY id",
    )
    .bind(action_id)
    .fetch_all(pool)
    .await
    .unwrap()
}

async fn execution_result(pool: &PgPool, action_id: i32) -> Option<String> {
    sqlx::query_scalar::<_, Option<String>>(
        "SELECT execution_result FROM agent_proposed_actions WHERE id = $1",
    )
    .bind(action_id)
    .fetch_one(pool)
    .await
    .unwrap()
}

// ---------------------------------------------------------------------------
// Loopback HTTP stub: records every request, replies via a closure.
// ---------------------------------------------------------------------------

#[derive(Clone, Debug)]
struct RecordedRequest {
    method: String,
    path: String,
    headers: Vec<(String, String)>,
    body: String,
}

impl RecordedRequest {
    fn header(&self, name: &str) -> Option<&str> {
        self.headers
            .iter()
            .find(|(n, _)| n.eq_ignore_ascii_case(name))
            .map(|(_, v)| v.as_str())
    }
}

struct StubReply {
    status: u16,
    location: Option<String>,
}

fn ok_reply() -> StubReply {
    StubReply {
        status: 200,
        location: None,
    }
}

fn redirect_reply(url: String) -> StubReply {
    StubReply {
        status: 302,
        location: Some(url),
    }
}

async fn spawn_stub(
    reply: Arc<dyn Fn(&RecordedRequest) -> StubReply + Send + Sync>,
) -> (String, Arc<Mutex<Vec<RecordedRequest>>>) {
    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let addr = listener.local_addr().unwrap();
    let hits: Arc<Mutex<Vec<RecordedRequest>>> = Arc::new(Mutex::new(Vec::new()));
    let hits_task = Arc::clone(&hits);
    tokio::spawn(async move {
        while let Ok((stream, _)) = listener.accept().await {
            let hits = Arc::clone(&hits_task);
            let reply = Arc::clone(&reply);
            tokio::spawn(async move {
                handle_stub_connection(stream, hits, reply).await;
            });
        }
    });
    (format!("http://{addr}"), hits)
}

async fn handle_stub_connection(
    mut stream: TcpStream,
    hits: Arc<Mutex<Vec<RecordedRequest>>>,
    reply: Arc<dyn Fn(&RecordedRequest) -> StubReply + Send + Sync>,
) {
    let mut buffer: Vec<u8> = Vec::new();
    let mut chunk = [0u8; 4096];
    loop {
        match stream.read(&mut chunk).await {
            Ok(0) | Err(_) => return,
            Ok(n) => {
                buffer.extend_from_slice(&chunk[..n]);
                if let Some(parsed) = try_parse_request(&buffer) {
                    hits.lock().await.push(parsed.clone());
                    let response = build_stub_response(&reply(&parsed));
                    let _ = stream.write_all(response.as_bytes()).await;
                    return;
                }
            }
        }
    }
}

fn try_parse_request(buffer: &[u8]) -> Option<RecordedRequest> {
    let header_end = buffer.windows(4).position(|w| w == b"\r\n\r\n")? + 4;
    let head = std::str::from_utf8(&buffer[..header_end]).ok()?;
    let mut lines = head.lines();
    let request_line = lines.next()?;
    let mut parts = request_line.split_whitespace();
    let method = parts.next()?.to_string();
    let path = parts.next()?.to_string();
    let mut headers: Vec<(String, String)> = Vec::new();
    let mut content_length: usize = 0;
    for line in lines {
        if let Some((name, value)) = line.split_once(':') {
            let name = name.trim().to_lowercase();
            if name == "content-length" {
                content_length = value.trim().parse().unwrap_or(0);
            }
            headers.push((name, value.trim().to_string()));
        }
    }
    if buffer.len() < header_end + content_length {
        return None;
    }
    let body =
        String::from_utf8_lossy(&buffer[header_end..header_end + content_length]).into_owned();
    Some(RecordedRequest {
        method,
        path,
        headers,
        body,
    })
}

fn build_stub_response(reply: &StubReply) -> String {
    let reason = match reply.status {
        200 => "OK",
        302 => "Found",
        other => {
            return format!("HTTP/1.1 {other} X\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        }
    };
    let mut out = format!(
        "HTTP/1.1 {} {reason}\r\nContent-Length: 0\r\n",
        reply.status
    );
    if let Some(location) = &reply.location {
        out.push_str(&format!("Location: {location}\r\n"));
    }
    out.push_str("Connection: close\r\n\r\n");
    out
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

#[tokio::test]
async fn happy_path_triage_to_drain_fire() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let (base, hits) = spawn_stub(Arc::new(|_| ok_reply())).await;
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner_id = insert_user(&pool, "owner@example.com").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;
    insert_ai_settings(&pool, org_id, true).await;
    let monitor_id = insert_monitor(&pool, org_id, "edge", Some("down"), None).await;
    let incident_id = insert_incident(&pool, org_id, Some(monitor_id), "major", None, 1).await;
    let action_id = insert_remediation_action(
        &pool,
        org_id,
        Some(monitor_id),
        "restart hook",
        &format!("{base}/hook"),
        "POST",
        Some(r#"{"X-Hook": "yes"}"#),
        Some(r#"{"monitor": "{{monitor.name}}", "incident": "{{incident.id}}"}"#),
        0,
        true,
        "incident_opened",
        "webhook",
    )
    .await;

    let (status, detail) = trigger(&app, owner_id, incident_id).await;
    assert_eq!(status, StatusCode::CREATED, "{detail}");
    let investigation_id = detail["id"].as_i64().unwrap() as i32;
    let proposal_id = first_action_id(&pool, investigation_id, "run_remediation_action")
        .await
        .expect("remediation proposal built");
    assert_eq!(action_status(&pool, proposal_id).await, "approved");

    // Executor only queued: no run, no stub hit yet.
    let intents = intent_rows(&pool).await;
    assert_eq!(intents.len(), 1);
    assert_eq!(intents[0].3, proposal_id);
    assert_eq!(intents[0].4, "pending");
    assert_eq!(run_rows(&pool, action_id).await.len(), 0);
    assert_eq!(hits.lock().await.len(), 0);

    drain(&pool).await;

    let hits = hits.lock().await;
    assert_eq!(hits.len(), 1);
    assert_eq!(hits[0].method, "POST");
    assert_eq!(hits[0].header("x-hook"), Some("yes"));
    assert!(hits[0].body.contains("edge"), "body: {}", hits[0].body);
    drop(hits);

    let runs = run_rows(&pool, action_id).await;
    assert_eq!(runs.len(), 1);
    assert_eq!(runs[0].1, "success");
    assert_eq!(runs[0].2, Some(200));

    let intents = intent_rows(&pool).await;
    assert_eq!(intents[0].4, "fired");
    assert_eq!(intents[0].5, Some(runs[0].0));

    // Auto-execution audit carries ids only — no URL/loopback leak.
    let metadata: Option<String> = sqlx::query_scalar(
        "SELECT metadata_json FROM audit_logs \
         WHERE action = 'agent_action.auto_executed' AND resource_id = $1",
    )
    .bind(proposal_id.to_string())
    .fetch_optional(&pool)
    .await
    .unwrap();
    let metadata = metadata.expect("auto-execution audit row");
    let parsed: serde_json::Value = serde_json::from_str(&metadata).unwrap();
    assert_eq!(parsed["action_type"], "run_remediation_action");
    assert_eq!(parsed["executed_resource_id"], action_id);
    assert!(!metadata.contains("127.0.0.1"), "{metadata}");
    assert!(!metadata.contains("/hook"), "{metadata}");
}

#[tokio::test]
async fn kill_switch_at_drain_skips_without_fire() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let (base, hits) = spawn_stub(Arc::new(|_| ok_reply())).await;
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner_id = insert_user(&pool, "owner@example.com").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;
    insert_ai_settings(&pool, org_id, true).await;
    let monitor_id = insert_monitor(&pool, org_id, "edge", Some("down"), None).await;
    let incident_id = insert_incident(&pool, org_id, Some(monitor_id), "major", None, 1).await;
    insert_remediation_action(
        &pool,
        org_id,
        Some(monitor_id),
        "restart hook",
        &format!("{base}/hook"),
        "POST",
        None,
        None,
        0,
        true,
        "incident_opened",
        "webhook",
    )
    .await;

    let (status, _) = trigger(&app, owner_id, incident_id).await;
    assert_eq!(status, StatusCode::CREATED);
    assert_eq!(intent_count(&pool).await, 1);

    // Flip the kill switch before the sweep runs.
    insert_ai_settings(&pool, org_id, false).await;
    drain(&pool).await;

    let intents = intent_rows(&pool).await;
    assert_eq!(intents[0].4, "skipped");
    assert_eq!(intents[0].5, None);
    assert_eq!(hits.lock().await.len(), 0);
    let runs: i64 = sqlx::query_scalar("SELECT COUNT(*) FROM remediation_runs")
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(runs, 0);
    let audits: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM audit_logs WHERE action = 'remediation.agent_fire_skipped'",
    )
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(audits, 1);
}

#[tokio::test]
async fn kill_switch_at_proposal_leaves_pending_no_intent() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner_id = insert_user(&pool, "owner@example.com").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;
    insert_ai_settings(&pool, org_id, false).await;
    let monitor_id = insert_monitor(&pool, org_id, "edge", Some("down"), None).await;
    let incident_id = insert_incident(&pool, org_id, Some(monitor_id), "major", None, 1).await;
    insert_remediation_action(
        &pool,
        org_id,
        Some(monitor_id),
        "restart hook",
        "http://127.0.0.1:9/hook",
        "POST",
        None,
        None,
        0,
        true,
        "incident_opened",
        "webhook",
    )
    .await;

    let (status, detail) = trigger(&app, owner_id, incident_id).await;
    assert_eq!(status, StatusCode::CREATED, "{detail}");
    let investigation_id = detail["id"].as_i64().unwrap() as i32;
    let proposal_id = first_action_id(&pool, investigation_id, "run_remediation_action")
        .await
        .expect("remediation proposal still built");
    assert_eq!(action_status(&pool, proposal_id).await, "pending");
    assert_eq!(intent_count(&pool).await, 0);
}

#[tokio::test]
async fn cooldown_second_fire_skipped_but_intent_fired() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let (base, hits) = spawn_stub(Arc::new(|_| ok_reply())).await;
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner_id = insert_user(&pool, "owner@example.com").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;
    insert_ai_settings(&pool, org_id, true).await;
    let monitor_id = insert_monitor(&pool, org_id, "edge", Some("down"), None).await;
    let action_id = insert_remediation_action(
        &pool,
        org_id,
        Some(monitor_id),
        "restart hook",
        &format!("{base}/hook"),
        "POST",
        None,
        None,
        3600,
        true,
        "incident_opened",
        "webhook",
    )
    .await;
    for _ in 0..2 {
        let incident_id = insert_incident(&pool, org_id, Some(monitor_id), "major", None, 1).await;
        let (status, _) = trigger(&app, owner_id, incident_id).await;
        assert_eq!(status, StatusCode::CREATED);
    }
    assert_eq!(intent_count(&pool).await, 2);

    drain(&pool).await;

    let runs = run_rows(&pool, action_id).await;
    assert_eq!(runs.len(), 2, "runs: {runs:?}");
    assert_eq!(runs[0].1, "success");
    assert_eq!(runs[1].1, "skipped");
    assert!(runs[1]
        .3
        .as_deref()
        .unwrap_or_default()
        .contains("cooldown"));
    assert_eq!(hits.lock().await.len(), 1);
    let intents = intent_rows(&pool).await;
    assert!(intents.iter().all(|intent| intent.4 == "fired"));
}

#[tokio::test]
async fn ssrf_redirect_to_metadata_and_private_ip_blocked() {
    let Some((pool, _app, _guard)) = setup().await else {
        return;
    };
    let (base, hits) = spawn_stub(Arc::new(|req| {
        if req.path.starts_with("/meta") {
            redirect_reply("http://169.254.169.254/latest/meta-data/".to_string())
        } else {
            redirect_reply("http://10.0.0.1/hook".to_string())
        }
    }))
    .await;
    let org_id = insert_org(&pool, "Acme", "acme").await;
    insert_ai_settings(&pool, org_id, true).await;
    let incident_id = insert_incident(&pool, org_id, None, "major", None, 1).await;
    let meta_action = insert_remediation_action(
        &pool,
        org_id,
        None,
        "meta hook",
        &format!("{base}/meta"),
        "POST",
        None,
        None,
        0,
        true,
        "incident_opened",
        "webhook",
    )
    .await;
    let private_action = insert_remediation_action(
        &pool,
        org_id,
        None,
        "private hook",
        &format!("{base}/private"),
        "POST",
        None,
        None,
        0,
        true,
        "incident_opened",
        "webhook",
    )
    .await;
    insert_intent(&pool, org_id, meta_action, incident_id, 9001).await;
    insert_intent(&pool, org_id, private_action, incident_id, 9002).await;

    drain(&pool).await;

    for action_id in [meta_action, private_action] {
        let runs = run_rows(&pool, action_id).await;
        assert_eq!(runs.len(), 1, "action {action_id}");
        assert_eq!(runs[0].1, "failed");
        let error = runs[0].3.clone().unwrap();
        assert!(error.starts_with("SSRFBlocked"), "{error}");
        // The blocked URL itself must be stripped from the error (a bare
        // host mention in the guard message is not a URL leak).
        assert!(!error.contains("http://169.254"), "{error}");
        assert!(!error.contains("http://10.0.0.1"), "{error}");
        assert!(!error.contains("http://"), "{error}");
    }
    assert_eq!(hits.lock().await.len(), 2, "only the initial stub hits");
}

#[tokio::test]
async fn cross_origin_redirect_strips_credential_headers() {
    let Some((pool, _app, _guard)) = setup().await else {
        return;
    };
    let (target_base, target_hits) = spawn_stub(Arc::new(|_| ok_reply())).await;
    let (base, first_hits) = spawn_stub(Arc::new(move |req| {
        if req.path.starts_with("/start") {
            redirect_reply(format!("{target_base}/land"))
        } else {
            ok_reply()
        }
    }))
    .await;
    let org_id = insert_org(&pool, "Acme", "acme").await;
    insert_ai_settings(&pool, org_id, true).await;
    let incident_id = insert_incident(&pool, org_id, None, "major", None, 1).await;
    let action_id = insert_remediation_action(
        &pool,
        org_id,
        None,
        "cred hook",
        &format!("{base}/start"),
        "POST",
        Some(
            r#"{"Authorization": "Bearer secret", "X-Api-Key": "key", "Cookie": "session=abc", "X-Custom": "keep"}"#,
        ),
        None,
        0,
        true,
        "incident_opened",
        "webhook",
    )
    .await;
    insert_intent(&pool, org_id, action_id, incident_id, 7001).await;

    drain(&pool).await;

    let first = first_hits.lock().await;
    assert_eq!(first.len(), 1);
    assert_eq!(first[0].header("authorization"), Some("Bearer secret"));
    drop(first);
    let second = target_hits.lock().await;
    assert_eq!(second.len(), 1);
    assert_eq!(second[0].path, "/land");
    assert_eq!(second[0].header("authorization"), None);
    assert_eq!(second[0].header("x-api-key"), None);
    assert_eq!(second[0].header("cookie"), None);
    assert_eq!(second[0].header("x-custom"), Some("keep"));
    drop(second);
    let runs = run_rows(&pool, action_id).await;
    assert_eq!(runs.len(), 1);
    assert_eq!(runs[0].1, "success");
}

#[tokio::test]
async fn executor_parks_cross_tenant_and_invalid_actions_failed() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let (base, hits) = spawn_stub(Arc::new(|_| ok_reply())).await;
    let org_a = insert_org(&pool, "Acme", "acme").await;
    let org_b = insert_org(&pool, "Other", "other").await;
    let owner_a = insert_user(&pool, "owner-a@example.com").await;
    insert_membership(&pool, owner_a, org_a, "owner").await;
    insert_ai_settings(&pool, org_a, true).await;
    let monitor_id = insert_monitor(&pool, org_a, "edge", Some("down"), None).await;
    let other_monitor = insert_monitor(&pool, org_a, "other", Some("down"), None).await;
    let incident_id = insert_incident(&pool, org_a, Some(monitor_id), "major", None, 1).await;

    let mk = |url: &str| url.to_string();
    let cross_tenant = insert_remediation_action(
        &pool,
        org_b,
        None,
        "b hook",
        &mk(&format!("{base}/b")),
        "POST",
        None,
        None,
        0,
        true,
        "incident_opened",
        "webhook",
    )
    .await;
    let disabled = insert_remediation_action(
        &pool,
        org_a,
        Some(monitor_id),
        "disabled hook",
        &mk(&format!("{base}/disabled")),
        "POST",
        None,
        None,
        0,
        false,
        "incident_opened",
        "webhook",
    )
    .await;
    let wrong_monitor = insert_remediation_action(
        &pool,
        org_a,
        Some(other_monitor),
        "other hook",
        &mk(&format!("{base}/other")),
        "POST",
        None,
        None,
        0,
        true,
        "incident_opened",
        "webhook",
    )
    .await;
    let wrong_type = insert_remediation_action(
        &pool,
        org_a,
        Some(monitor_id),
        "script hook",
        &mk(&format!("{base}/script")),
        "POST",
        None,
        None,
        0,
        true,
        "incident_opened",
        "script",
    )
    .await;
    let wrong_trigger = insert_remediation_action(
        &pool,
        org_a,
        Some(monitor_id),
        "manual hook",
        &mk(&format!("{base}/manual")),
        "POST",
        None,
        None,
        0,
        true,
        "manual",
        "webhook",
    )
    .await;

    let mut proposal_ids = Vec::new();
    for action_id in [
        cross_tenant,
        disabled,
        wrong_monitor,
        wrong_type,
        wrong_trigger,
    ] {
        proposal_ids.push(
            insert_pending_remediation_proposal(
                &pool,
                org_a,
                incident_id,
                &format!(r#"{{"action_id": {action_id}}}"#),
            )
            .await,
        );
    }

    let (status, _) = trigger(&app, owner_a, incident_id).await;
    assert_eq!(status, StatusCode::CREATED);

    for proposal_id in proposal_ids {
        assert_eq!(
            action_status(&pool, proposal_id).await,
            "failed",
            "proposal {proposal_id}"
        );
    }
    assert_eq!(intent_count(&pool).await, 0);
    assert_eq!(hits.lock().await.len(), 0);
}

#[tokio::test]
async fn malformed_payloads_park_failed_no_intent() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner_id = insert_user(&pool, "owner@example.com").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;
    insert_ai_settings(&pool, org_id, true).await;
    let monitor_id = insert_monitor(&pool, org_id, "edge", Some("down"), None).await;
    let incident_id = insert_incident(&pool, org_id, Some(monitor_id), "major", None, 1).await;

    let mut proposal_ids = Vec::new();
    for payload in [
        r#"{"action_id": 1.5}"#,
        r#"{"action_id": "1"}"#,
        r#"{"action_id": 0}"#,
        r#"{"action_id": -1}"#,
        "{}",
    ] {
        proposal_ids
            .push(insert_pending_remediation_proposal(&pool, org_id, incident_id, payload).await);
    }

    let (status, _) = trigger(&app, owner_id, incident_id).await;
    assert_eq!(status, StatusCode::CREATED);

    for proposal_id in proposal_ids {
        assert_eq!(
            action_status(&pool, proposal_id).await,
            "failed",
            "proposal {proposal_id}"
        );
    }
    assert_eq!(intent_count(&pool).await, 0);
}

#[tokio::test]
async fn drain_revalidates_disabled_action_and_monitor_match() {
    let Some((pool, _app, _guard)) = setup().await else {
        return;
    };
    let (base, hits) = spawn_stub(Arc::new(|_| ok_reply())).await;
    let org_id = insert_org(&pool, "Acme", "acme").await;
    insert_ai_settings(&pool, org_id, true).await;
    let monitor_id = insert_monitor(&pool, org_id, "edge", Some("down"), None).await;
    let other_monitor = insert_monitor(&pool, org_id, "other", Some("down"), None).await;
    let incident_id = insert_incident(&pool, org_id, Some(monitor_id), "major", None, 1).await;

    let disabled = insert_remediation_action(
        &pool,
        org_id,
        Some(monitor_id),
        "soon-disabled hook",
        &format!("{base}/disabled"),
        "POST",
        None,
        None,
        0,
        true,
        "incident_opened",
        "webhook",
    )
    .await;
    let wrong_monitor = insert_remediation_action(
        &pool,
        org_id,
        Some(other_monitor),
        "other hook",
        &format!("{base}/other"),
        "POST",
        None,
        None,
        0,
        true,
        "incident_opened",
        "webhook",
    )
    .await;
    // Disable between proposal and drain: the drain must re-validate.
    sqlx::query("UPDATE remediation_actions SET enabled = FALSE WHERE id = $1")
        .bind(disabled)
        .execute(&pool)
        .await
        .unwrap();
    insert_intent(&pool, org_id, disabled, incident_id, 8001).await;
    insert_intent(&pool, org_id, wrong_monitor, incident_id, 8002).await;

    drain(&pool).await;

    let intents = intent_rows(&pool).await;
    assert_eq!(intents.len(), 2);
    assert_eq!(intents[0].4, "failed", "disabled action: {intents:?}");
    assert_eq!(intents[1].4, "skipped", "wrong monitor: {intents:?}");
    let runs: i64 = sqlx::query_scalar("SELECT COUNT(*) FROM remediation_runs")
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(runs, 0);
    assert_eq!(hits.lock().await.len(), 0);
}

#[tokio::test]
async fn prequeued_intent_is_not_duplicated_and_double_drain_fires_once() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let (base, hits) = spawn_stub(Arc::new(|_| ok_reply())).await;
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner_id = insert_user(&pool, "owner@example.com").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;
    insert_ai_settings(&pool, org_id, true).await;
    let monitor_id = insert_monitor(&pool, org_id, "edge", Some("down"), None).await;
    let incident_id = insert_incident(&pool, org_id, Some(monitor_id), "major", None, 1).await;
    // Resolved incidents get no fresh remediation proposal, so the
    // hand-seeded pending proposal is the only executor input.
    sqlx::query("UPDATE incidents SET status = 'resolved' WHERE id = $1")
        .bind(incident_id)
        .execute(&pool)
        .await
        .unwrap();
    let action_id = insert_remediation_action(
        &pool,
        org_id,
        Some(monitor_id),
        "restart hook",
        &format!("{base}/hook"),
        "POST",
        None,
        None,
        0,
        true,
        "incident_opened",
        "webhook",
    )
    .await;
    let proposal_id = insert_pending_remediation_proposal(
        &pool,
        org_id,
        incident_id,
        &format!(r#"{{"action_id": {action_id}}}"#),
    )
    .await;
    insert_intent(&pool, org_id, action_id, incident_id, proposal_id).await;
    assert_eq!(intent_count(&pool).await, 1);

    let (status, _) = trigger(&app, owner_id, incident_id).await;
    assert_eq!(status, StatusCode::CREATED);
    assert_eq!(action_status(&pool, proposal_id).await, "approved");
    assert!(
        execution_result(&pool, proposal_id)
            .await
            .unwrap()
            .contains("already queued"),
        "executor must report the pre-queued intent"
    );
    assert_eq!(intent_count(&pool).await, 1, "conflict must not duplicate");

    drain(&pool).await;
    assert_eq!(run_rows(&pool, action_id).await.len(), 1);
    assert_eq!(hits.lock().await.len(), 1);

    drain(&pool).await;
    assert_eq!(
        run_rows(&pool, action_id).await.len(),
        1,
        "second drain is a no-op"
    );
    assert_eq!(hits.lock().await.len(), 1);
    let intents = intent_rows(&pool).await;
    assert_eq!(intents[0].4, "fired");
}
