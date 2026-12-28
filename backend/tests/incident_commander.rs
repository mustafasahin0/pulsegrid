//! M3 AI incident commander integration tests: auto-trigger on incident
//! open, the four new proposal executors, `low_risk_auto` auto-execution
//! bounds, and D4 metering — all on the deterministic (no-LLM) path.
//! Hand-written per-test DDL (never the sqlx migration chain), mirroring
//! `phase8c.rs`, extended with the commander tables.

use std::net::SocketAddr;
use std::sync::Arc;
use tokio::sync::Mutex;

use axum::body::Body;
use axum::extract::ConnectInfo;
use axum::http::{header, Method, Request, StatusCode};
use pulsegrid_rust::app::build_router;
use pulsegrid_rust::config::Config;
use pulsegrid_rust::core::agent_triage::maybe_auto_trigger_incident_investigation;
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
        "TRUNCATE incident_roles, escalation_steps, escalation_policies, \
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

async fn insert_ai_settings(pool: &PgPool, org_id: i32, enabled: bool, autonomy: &str) {
    sqlx::query(
        "INSERT INTO ai_settings (org_id, enabled, autonomy) VALUES ($1, $2, $3) \
         ON CONFLICT (org_id) DO UPDATE SET enabled = EXCLUDED.enabled, autonomy = EXCLUDED.autonomy",
    )
    .bind(org_id)
    .bind(enabled)
    .bind(autonomy)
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

async fn insert_check(pool: &PgPool, monitor_id: i32, status: &str) {
    sqlx::query(
        "INSERT INTO check_results (monitor_id, status, checked_at) \
         VALUES ($1, $2, now() - interval '2 hours')",
    )
    .bind(monitor_id)
    .bind(status)
    .execute(pool)
    .await
    .unwrap();
}

async fn insert_escalation_policy(pool: &PgPool, org_id: i32, steps: &[i32]) -> i32 {
    let policy_id: i32 = sqlx::query_scalar(
        "INSERT INTO escalation_policies (org_id, name) VALUES ($1, 'page') RETURNING id",
    )
    .bind(org_id)
    .fetch_one(pool)
    .await
    .unwrap();
    for &step_order in steps {
        sqlx::query(
            "INSERT INTO escalation_steps (policy_id, step_order, delay_minutes, alert_channel_id) \
             VALUES ($1, $2, 15, 1)",
        )
        .bind(policy_id)
        .bind(step_order)
        .execute(pool)
        .await
        .unwrap();
    }
    policy_id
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

async fn create_incident_via_api(
    app: &axum::Router,
    user_id: i32,
    monitor_id: i32,
) -> (StatusCode, serde_json::Value) {
    let body = format!(
        r#"{{"monitor_id": {monitor_id}, "title": "Monitor down", "severity": "critical"}}"#
    );
    let (status, raw) = post(app, "/api/v1/incidents", bearer(user_id), &body).await;
    let parsed: serde_json::Value =
        serde_json::from_str(&raw).unwrap_or_else(|_| serde_json::Value::Null);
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

async fn investigation_count(pool: &PgPool, incident_id: i32) -> i64 {
    sqlx::query_scalar::<_, i64>("SELECT COUNT(*) FROM agent_investigations WHERE incident_id = $1")
        .bind(incident_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn approve(app: &axum::Router, user_id: i32, action_id: i32) -> (StatusCode, String) {
    post(
        app,
        &format!("/api/v1/agent-proposed-actions/{action_id}/approve"),
        bearer(user_id),
        "",
    )
    .await
}

/// Seed a critical, unacknowledged incident on a policy-backed monitor
/// with two prior same-fingerprint incidents and a latest `up` check, so
/// a trigger proposes all four commander actions plus ack/post-update.
async fn seed_commander_scenario(pool: &PgPool, org_id: i32) -> (i32, i32, i32) {
    let policy_id = insert_escalation_policy(pool, org_id, &[1, 2]).await;
    let monitor_id = insert_monitor(pool, org_id, "edge", Some("down"), Some(policy_id)).await;
    let fingerprint = format!("m{monitor_id}:flapping");
    let incident_id = insert_incident(
        pool,
        org_id,
        Some(monitor_id),
        "critical",
        Some(&fingerprint),
        1,
    )
    .await;
    for _ in 0..2 {
        insert_incident(
            pool,
            org_id,
            Some(monitor_id),
            "critical",
            Some(&fingerprint),
            24,
        )
        .await;
    }
    insert_check(pool, monitor_id, "up").await;
    (incident_id, monitor_id, policy_id)
}

#[tokio::test]
async fn auto_trigger_on_incident_create_when_ai_enabled() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner_id = insert_user(&pool, "owner@example.com").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;
    insert_ai_settings(&pool, org_id, true, "low_risk_auto").await;
    let monitor_id = insert_monitor(&pool, org_id, "edge", Some("down"), None).await;

    let (status, body) = create_incident_via_api(&app, owner_id, monitor_id).await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let incident_id = body["id"].as_i64().unwrap() as i32;

    // No manual trigger: the investigation exists and is deterministic.
    assert_eq!(investigation_count(&pool, incident_id).await, 1);
    let (status, list_body) = get(
        &app,
        &format!("/api/v1/incidents/{incident_id}/investigations?limit=5"),
        bearer(owner_id),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{list_body}");
    let list: serde_json::Value = serde_json::from_str(&list_body).unwrap();
    assert_eq!(list["items"][0]["provider"], "deterministic");
    assert_eq!(
        list["items"][0]["triggered_by_user_id"],
        serde_json::Value::Null
    );

    // Low-risk proposals auto-executed; commander proposals stay pending.
    let investigation_id = list["items"][0]["id"].as_i64().unwrap() as i32;
    assert_eq!(
        action_status(
            &pool,
            first_action_id(&pool, investigation_id, "acknowledge_incident")
                .await
                .unwrap()
        )
        .await,
        "approved"
    );
    assert_eq!(
        action_status(
            &pool,
            first_action_id(&pool, investigation_id, "post_incident_update")
                .await
                .unwrap()
        )
        .await,
        "approved"
    );
    assert_eq!(
        action_status(
            &pool,
            first_action_id(&pool, investigation_id, "propose_assignment")
                .await
                .unwrap()
        )
        .await,
        "pending"
    );

    // D4: the no-LLM run is metered with the fixed fallback reason.
    let fallback: Option<String> = sqlx::query_scalar(
        "SELECT fallback_reason FROM ai_runs WHERE org_id = $1 ORDER BY id DESC LIMIT 1",
    )
    .bind(org_id)
    .fetch_optional(&pool)
    .await
    .unwrap();
    assert_eq!(fallback.as_deref(), Some("llm_not_configured"));

    // Auto-trigger is audited.
    let audits: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM audit_logs WHERE action = 'agent_investigation.auto_triggered'",
    )
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(audits, 1);
}

#[tokio::test]
async fn auto_trigger_skipped_when_ai_disabled() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner_id = insert_user(&pool, "owner@example.com").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;
    insert_ai_settings(&pool, org_id, false, "low_risk_auto").await;
    let monitor_id = insert_monitor(&pool, org_id, "edge", Some("down"), None).await;

    let (status, body) = create_incident_via_api(&app, owner_id, monitor_id).await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let incident_id = body["id"].as_i64().unwrap() as i32;
    assert_eq!(investigation_count(&pool, incident_id).await, 0);
}

#[tokio::test]
async fn auto_trigger_is_idempotent_per_incident() {
    let Some((pool, _app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    insert_ai_settings(&pool, org_id, true, "low_risk_auto").await;
    let monitor_id = insert_monitor(&pool, org_id, "edge", Some("down"), None).await;
    let incident_id = insert_incident(&pool, org_id, Some(monitor_id), "major", None, 1).await;
    let config = Config::default();

    maybe_auto_trigger_incident_investigation(&pool, &config, org_id, incident_id).await;
    maybe_auto_trigger_incident_investigation(&pool, &config, org_id, incident_id).await;
    assert_eq!(investigation_count(&pool, incident_id).await, 1);
}

#[tokio::test]
async fn commander_executors_silence_escalation_assignment_resolution() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner_id = insert_user(&pool, "owner@example.com").await;
    let member_id = insert_user(&pool, "member@example.com").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;
    insert_membership(&pool, member_id, org_id, "member").await;
    let (incident_id, monitor_id, _policy_id) = seed_commander_scenario(&pool, org_id).await;

    let (status, detail) = trigger(&app, owner_id, incident_id).await;
    assert_eq!(status, StatusCode::CREATED, "{detail}");
    let investigation_id = detail["id"].as_i64().unwrap() as i32;

    let silence_id = first_action_id(&pool, investigation_id, "propose_silence").await;
    let escalation_id = first_action_id(&pool, investigation_id, "propose_escalation").await;
    let assignment_id = first_action_id(&pool, investigation_id, "propose_assignment").await;
    let resolution_id = first_action_id(&pool, investigation_id, "propose_resolution").await;
    assert!(
        silence_id.is_some(),
        "flapping incident should propose silence"
    );
    assert!(
        escalation_id.is_some(),
        "critical + policy should propose escalation"
    );
    assert!(
        assignment_id.is_some(),
        "membership should propose assignment"
    );
    assert!(
        resolution_id.is_some(),
        "latest check up should propose resolution"
    );

    let (status, _) = approve(&app, owner_id, silence_id.unwrap()).await;
    assert_eq!(status, StatusCode::OK);
    let silence: (i32, i32, String) = sqlx::query_as(
        "SELECT monitor_id, is_active::int, match_severity FROM alert_silences \
         WHERE org_id = $1 AND monitor_id = $2",
    )
    .bind(org_id)
    .bind(monitor_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(silence.0, monitor_id);
    assert_eq!(silence.1, 1);
    assert_eq!(silence.2, "critical");

    let (status, _) = approve(&app, owner_id, escalation_id.unwrap()).await;
    assert_eq!(status, StatusCode::OK);
    let step: i32 =
        sqlx::query_scalar("SELECT current_escalation_step FROM incidents WHERE id = $1")
            .bind(incident_id)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(step, 1);

    let (status, _) = approve(&app, owner_id, assignment_id.unwrap()).await;
    assert_eq!(status, StatusCode::OK);
    let role_row: (i32, String) =
        sqlx::query_as("SELECT user_id, role FROM incident_roles WHERE incident_id = $1")
            .bind(incident_id)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(
        role_row.0, owner_id,
        "assignment candidate prefers the owner"
    );
    assert_eq!(role_row.1, "commander");

    let (status, _) = approve(&app, owner_id, resolution_id.unwrap()).await;
    assert_eq!(status, StatusCode::OK);
    let incident_status: String = sqlx::query_scalar("SELECT status FROM incidents WHERE id = $1")
        .bind(incident_id)
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(incident_status, "resolved");
}

#[tokio::test]
async fn concurrent_approves_execute_exactly_once() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner_id = insert_user(&pool, "owner@example.com").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;
    let monitor_id = insert_monitor(&pool, org_id, "edge", Some("down"), None).await;
    let incident_id = insert_incident(&pool, org_id, Some(monitor_id), "major", None, 1).await;
    let (status, detail) = trigger(&app, owner_id, incident_id).await;
    assert_eq!(status, StatusCode::CREATED, "{detail}");
    let investigation_id = detail["id"].as_i64().unwrap() as i32;
    let action_id = first_action_id(&pool, investigation_id, "acknowledge_incident")
        .await
        .unwrap();

    let path = format!("/api/v1/agent-proposed-actions/{action_id}/approve");
    let (first, second) = tokio::join!(
        post(&app, &path, bearer(owner_id), ""),
        post(&app, &path, bearer(owner_id), "")
    );
    let statuses = [first.0, second.0];
    assert!(
        statuses.contains(&StatusCode::OK) && statuses.contains(&StatusCode::CONFLICT),
        "expected exactly one 200 and one 409, got {statuses:?}"
    );
    assert_eq!(action_status(&pool, action_id).await, "approved");
    let approvals: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM audit_logs WHERE action = 'agent_action.approved'",
    )
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(approvals, 1);
}

#[tokio::test]
async fn member_cannot_approve_resolution_under_low_risk_auto() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner_id = insert_user(&pool, "owner@example.com").await;
    let admin_id = insert_user(&pool, "admin@example.com").await;
    let member_id = insert_user(&pool, "member@example.com").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;
    insert_membership(&pool, admin_id, org_id, "admin").await;
    insert_membership(&pool, member_id, org_id, "member").await;
    insert_ai_settings(&pool, org_id, true, "low_risk_auto").await;
    let (incident_id, _monitor_id, _policy_id) = seed_commander_scenario(&pool, org_id).await;

    let (status, detail) = trigger(&app, owner_id, incident_id).await;
    assert_eq!(status, StatusCode::CREATED, "{detail}");
    let investigation_id = detail["id"].as_i64().unwrap() as i32;
    let resolution_id = first_action_id(&pool, investigation_id, "propose_resolution")
        .await
        .unwrap();
    // Resolution is never auto-executed even under low_risk_auto.
    assert_eq!(action_status(&pool, resolution_id).await, "pending");

    let (status, _) = approve(&app, member_id, resolution_id).await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    assert_eq!(action_status(&pool, resolution_id).await, "pending");
    let incident_status: String = sqlx::query_scalar("SELECT status FROM incidents WHERE id = $1")
        .bind(incident_id)
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(incident_status, "investigating");

    // An admin may approve it (owner/admin gate, D2).
    let (status, _) = approve(&app, admin_id, resolution_id).await;
    assert_eq!(status, StatusCode::OK);
    let incident_status: String = sqlx::query_scalar("SELECT status FROM incidents WHERE id = $1")
        .bind(incident_id)
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(incident_status, "resolved");
}

#[tokio::test]
async fn cross_tenant_approve_is_404() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_a = insert_org(&pool, "Acme", "acme").await;
    let org_b = insert_org(&pool, "Other", "other").await;
    let owner_a = insert_user(&pool, "owner-a@example.com").await;
    let owner_b = insert_user(&pool, "owner-b@example.com").await;
    insert_membership(&pool, owner_a, org_a, "owner").await;
    insert_membership(&pool, owner_b, org_b, "owner").await;
    let monitor_id = insert_monitor(&pool, org_a, "edge", Some("down"), None).await;
    let incident_id = insert_incident(&pool, org_a, Some(monitor_id), "major", None, 1).await;
    let (status, detail) = trigger(&app, owner_a, incident_id).await;
    assert_eq!(status, StatusCode::CREATED, "{detail}");
    let investigation_id = detail["id"].as_i64().unwrap() as i32;
    let action_id = first_action_id(&pool, investigation_id, "acknowledge_incident")
        .await
        .unwrap();

    let (status, _) = approve(&app, owner_b, action_id).await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    assert_eq!(action_status(&pool, action_id).await, "pending");
}

#[tokio::test]
async fn low_risk_auto_auto_executes_only_low_risk_actions() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner_id = insert_user(&pool, "owner@example.com").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;
    insert_ai_settings(&pool, org_id, true, "low_risk_auto").await;
    let (incident_id, _monitor_id, _policy_id) = seed_commander_scenario(&pool, org_id).await;

    let (status, detail) = trigger(&app, owner_id, incident_id).await;
    assert_eq!(status, StatusCode::CREATED, "{detail}");
    let investigation_id = detail["id"].as_i64().unwrap() as i32;

    for action_type in ["acknowledge_incident", "post_incident_update"] {
        let action_id = first_action_id(&pool, investigation_id, action_type)
            .await
            .unwrap_or_else(|| panic!("expected {action_type} proposal"));
        assert_eq!(
            action_status(&pool, action_id).await,
            "approved",
            "{action_type}"
        );
    }
    for action_type in [
        "propose_silence",
        "propose_escalation",
        "propose_assignment",
        "propose_resolution",
        "create_action_item",
    ] {
        let action_id = first_action_id(&pool, investigation_id, action_type)
            .await
            .unwrap_or_else(|| panic!("expected {action_type} proposal"));
        assert_eq!(
            action_status(&pool, action_id).await,
            "pending",
            "{action_type}"
        );
    }
    let auto_audits: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM audit_logs WHERE action = 'agent_action.auto_approved'",
    )
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(
        auto_audits, 2,
        "exactly the two low-risk actions auto-executed"
    );
}
