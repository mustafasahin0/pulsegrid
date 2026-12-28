//! M4 anomaly explanation + suppression integration tests: the
//! deterministic fallback path (no LLM configured), deployment
//! correlation in evidence, repeated-noise suppression auto-execution
//! when AI is enabled (approved + a real silence, no approval route),
//! the kill switch skipping suppression entirely when AI is disabled,
//! and cross-tenant isolation. Hand-written per-test DDL (never the
//! sqlx migration chain), mirroring `incident_commander.rs`.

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
CREATE TABLE IF NOT EXISTS anomaly_rules (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    monitor_id INTEGER NOT NULL REFERENCES monitors(id) ON DELETE CASCADE,
    metric VARCHAR(30) NOT NULL DEFAULT 'latency_ms',
    z_score_threshold DOUBLE PRECISION NOT NULL DEFAULT 3,
    baseline_window_hours INTEGER NOT NULL DEFAULT 24,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS anomaly_events (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    rule_id INTEGER NOT NULL REFERENCES anomaly_rules(id) ON DELETE CASCADE,
    monitor_id INTEGER NOT NULL REFERENCES monitors(id) ON DELETE CASCADE,
    observed_value DOUBLE PRECISION NOT NULL,
    baseline_mean DOUBLE PRECISION NOT NULL,
    baseline_stddev DOUBLE PRECISION NOT NULL,
    z_score DOUBLE PRECISION NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'open',
    detected_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    explanation TEXT,
    explanation_model VARCHAR(128),
    explanation_confidence INTEGER,
    explanation_source VARCHAR(16) NOT NULL DEFAULT 'deterministic'
        CHECK (explanation_source IN ('deterministic', 'llm')),
    explanation_evidence_hash VARCHAR(64),
    explanation_fallback_reason VARCHAR(255),
    explained_at TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS deployments (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    service_id INTEGER,
    environment VARCHAR(50) NOT NULL DEFAULT 'production',
    version VARCHAR(120) NOT NULL,
    commit_sha VARCHAR(64),
    summary TEXT,
    deployed_by VARCHAR(255),
    status VARCHAR(20) NOT NULL DEFAULT 'succeeded',
    deployed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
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
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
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
CREATE TABLE IF NOT EXISTS agent_investigations (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    incident_id INTEGER,
    source_type VARCHAR(32) NOT NULL DEFAULT 'incident'
        CHECK (source_type IN ('incident', 'anomaly')),
    source_id INTEGER,
    triggered_by_user_id INTEGER,
    status VARCHAR(32) NOT NULL DEFAULT 'completed',
    provider VARCHAR(32) NOT NULL DEFAULT 'deterministic',
    model_name VARCHAR(128),
    fallback_reason VARCHAR(255),
    summary TEXT NOT NULL DEFAULT '',
    root_cause_hypothesis TEXT NOT NULL DEFAULT '',
    confidence_score INTEGER NOT NULL DEFAULT 0,
    started_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS agent_proposed_actions (
    id SERIAL PRIMARY KEY,
    investigation_id INTEGER NOT NULL REFERENCES agent_investigations(id) ON DELETE CASCADE,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    action_type VARCHAR(64) NOT NULL,
    title VARCHAR(255) NOT NULL,
    rationale TEXT NOT NULL DEFAULT '',
    payload_json TEXT NOT NULL DEFAULT '{}',
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    decided_by_user_id INTEGER,
    decided_at TIMESTAMPTZ,
    execution_result TEXT,
    executed_resource_id INTEGER,
    execution_source VARCHAR(16) NOT NULL DEFAULT 'human',
    monitor_id INTEGER,
    rule_id INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS agent_investigation_steps (
    id SERIAL PRIMARY KEY,
    investigation_id INTEGER NOT NULL REFERENCES agent_investigations(id) ON DELETE CASCADE,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    step_order INTEGER NOT NULL,
    tool_name VARCHAR(64) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'completed',
    summary TEXT NOT NULL DEFAULT '',
    evidence_json TEXT NOT NULL DEFAULT '{}',
    duration_ms INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
-- Mirror the production partial unique index: the proposer's
-- ON CONFLICT arbiter must exist or inserts fail in tests too.
CREATE UNIQUE INDEX IF NOT EXISTS agent_proposed_actions_pending_suppression_idx
    ON agent_proposed_actions (org_id, monitor_id, rule_id)
    WHERE action_type = 'propose_anomaly_suppression' AND status = 'pending';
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
    // Config::default() leaves AGENT_LLM_* empty, so the platform LLM
    // is unconfigured and every explanation takes the deterministic
    // fallback.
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

fn auth(user_id: i32) -> Vec<(&'static str, String)> {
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

async fn insert_monitor(pool: &PgPool, org_id: i32, name: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO monitors (org_id, name, url) VALUES ($1, $2, 'https://example.com') RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn insert_rule(pool: &PgPool, org_id: i32, monitor_id: i32, threshold: f64) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO anomaly_rules (org_id, monitor_id, metric, z_score_threshold, \
         baseline_window_hours) VALUES ($1, $2, 'latency_ms', $3, 24) RETURNING id",
    )
    .bind(org_id)
    .bind(monitor_id)
    .bind(threshold)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn insert_check_latency(pool: &PgPool, monitor_id: i32, latency_ms: i32, minutes_ago: i64) {
    sqlx::query(
        "INSERT INTO check_results (monitor_id, status, latency_ms, checked_at) \
         VALUES ($1, 'up', $2, now() - ($3 || ' minutes')::interval)",
    )
    .bind(monitor_id)
    .bind(latency_ms)
    .bind(minutes_ago.to_string())
    .execute(pool)
    .await
    .unwrap();
}

async fn seed_baseline(pool: &PgPool, monitor_id: i32) {
    for (latency, minutes) in [(100, 60), (110, 50), (90, 40), (105, 30), (95, 20)] {
        insert_check_latency(pool, monitor_id, latency, minutes).await;
    }
}

async fn insert_deployment(pool: &PgPool, org_id: i32, version: &str, hours_ago: i64) {
    sqlx::query(
        "INSERT INTO deployments (org_id, version, deployed_at) \
         VALUES ($1, $2, now() - ($3 || ' hours')::interval)",
    )
    .bind(org_id)
    .bind(version)
    .bind(hours_ago.to_string())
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

async fn evaluate(
    app: &axum::Router,
    admin: i32,
    monitor_id: i32,
    observed: f64,
) -> serde_json::Value {
    let (status, body) = post(
        app,
        &format!("/api/v1/anomalies/evaluate/{monitor_id}"),
        auth(admin),
        &format!(r#"{{"observed_value": {observed}}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "evaluate body: {body}");
    serde_json::from_str(&body).unwrap()
}

#[tokio::test]
async fn deterministic_fallback_event_still_raised_without_llm() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Org A", "org-a").await;
    let admin = insert_user(&pool, "admin@a.test").await;
    insert_membership(&pool, admin, org_id, "admin").await;
    let monitor_id = insert_monitor(&pool, org_id, "api").await;
    insert_rule(&pool, org_id, monitor_id, 2.0).await;
    seed_baseline(&pool, monitor_id).await;

    // Baseline mean 100, stddev ~8.94; observed 140 -> z ~4.47.
    let body = evaluate(&app, admin, monitor_id, 140.0).await;
    let events = body["events"].as_array().expect("events array");
    assert_eq!(events.len(), 1);
    let event = &events[0];
    assert_eq!(event["status"], "open");
    assert_eq!(event["explanation_source"], "deterministic");
    assert_eq!(event["explanation_fallback_reason"], "not_configured");
    let explanation = event["explanation"].as_str().expect("explanation");
    assert!(explanation.contains("140.0"), "explanation: {explanation}");
    assert!(explanation.contains("100.0"), "explanation: {explanation}");
    assert!(explanation.contains("7.1"), "explanation: {explanation}");
    assert!(explanation.contains("5.66"), "explanation: {explanation}");
    assert!(event["explanation_model"].is_null());
    assert_eq!(
        event["explanation_evidence_hash"].as_str().unwrap().len(),
        64
    );

    // The event list surfaces the same explanation fields.
    let (status, body) = get(&app, "/api/v1/anomalies/events", auth(admin)).await;
    assert_eq!(status, StatusCode::OK);
    let listed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(listed["total"], 1);
    assert_eq!(listed["items"][0]["explanation_source"], "deterministic");

    // Metering recorded a fallback ai_run for this kind.
    let runs: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM ai_runs WHERE org_id = $1 AND kind = 'anomaly_explanation' \
         AND fallback_reason = 'not_configured'",
    )
    .bind(org_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(runs, 1);
}

#[tokio::test]
async fn explanation_cites_correlated_deployment() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Org A", "org-a").await;
    let admin = insert_user(&pool, "admin@a.test").await;
    insert_membership(&pool, admin, org_id, "admin").await;
    let monitor_id = insert_monitor(&pool, org_id, "api").await;
    insert_rule(&pool, org_id, monitor_id, 2.0).await;
    seed_baseline(&pool, monitor_id).await;
    insert_deployment(&pool, org_id, "v9.9.9", 2).await;

    let body = evaluate(&app, admin, monitor_id, 140.0).await;
    let explanation = body["events"][0]["explanation"]
        .as_str()
        .expect("explanation");
    assert!(explanation.contains("v9.9.9"), "explanation: {explanation}");
    assert!(explanation.contains("2.0 h"), "explanation: {explanation}");
}

#[tokio::test]
async fn suppression_auto_executes_when_enabled() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Org A", "org-a").await;
    let admin = insert_user(&pool, "admin@a.test").await;
    insert_membership(&pool, admin, org_id, "admin").await;
    let monitor_id = insert_monitor(&pool, org_id, "api").await;
    let rule_id = insert_rule(&pool, org_id, monitor_id, 2.0).await;
    seed_baseline(&pool, monitor_id).await;
    insert_ai_settings(&pool, org_id, true).await;

    // Below threshold (4 events / 60 min): no proposal yet.
    for _ in 0..3 {
        evaluate(&app, admin, monitor_id, 140.0).await;
    }
    let (status, body) = get(&app, "/api/v1/anomalies/suppression-proposals", auth(admin)).await;
    assert_eq!(status, StatusCode::OK);
    let listed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(listed["total"], 0);

    // Fourth event crosses the threshold: the proposal is claimed and
    // executed immediately (approved + execution_source='agent', no
    // pending pile-up, no approval route).
    evaluate(&app, admin, monitor_id, 140.0).await;
    let (status, body) = get(&app, "/api/v1/anomalies/suppression-proposals", auth(admin)).await;
    assert_eq!(status, StatusCode::OK);
    let listed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(listed["total"], 1);
    let proposal = &listed["items"][0];
    assert_eq!(proposal["status"], "approved");
    assert_eq!(proposal["action_type"], "propose_anomaly_suppression");
    assert_eq!(proposal["monitor_id"], monitor_id);
    assert_eq!(proposal["rule_id"], rule_id);
    let proposal_id = proposal["id"].as_i64().unwrap() as i32;

    // The claim stamps execution_source='agent' and records an
    // append-only auto-execution audit.
    let (status, execution_source): (String, String) =
        sqlx::query_as("SELECT status, execution_source FROM agent_proposed_actions WHERE id = $1")
            .bind(proposal_id)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(status, "approved");
    assert_eq!(execution_source, "agent");
    let audit_count: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM audit_logs WHERE org_id = $1 AND action = 'agent_action.auto_executed'",
    )
    .bind(org_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(audit_count, 1);

    // The executor created a real silence for the monitor, all
    // severities, 240 minutes.
    let silence_count: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM alert_silences WHERE org_id = $1 AND monitor_id = $2 \
         AND match_severity IS NULL AND is_active = true",
    )
    .bind(org_id)
    .bind(monitor_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(silence_count, 1);

    // A fifth event must not duplicate the proposal or the silence.
    evaluate(&app, admin, monitor_id, 140.0).await;
    let (_status, body) = get(&app, "/api/v1/anomalies/suppression-proposals", auth(admin)).await;
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["total"],
        1
    );
    let silence_count: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM alert_silences WHERE org_id = $1 AND monitor_id = $2",
    )
    .bind(org_id)
    .bind(monitor_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(silence_count, 1);
}

#[tokio::test]
async fn suppression_skipped_when_ai_disabled() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Org A", "org-a").await;
    let admin = insert_user(&pool, "admin@a.test").await;
    insert_membership(&pool, admin, org_id, "admin").await;
    let monitor_id = insert_monitor(&pool, org_id, "api").await;
    insert_rule(&pool, org_id, monitor_id, 2.0).await;
    seed_baseline(&pool, monitor_id).await;
    // Explicit kill switch: AI disabled.
    insert_ai_settings(&pool, org_id, false).await;

    // Events past the threshold must create no proposal and no silence:
    // this path has no incident to re-trigger from, so the kill switch
    // skips it entirely instead of piling up pending rows.
    for _ in 0..5 {
        evaluate(&app, admin, monitor_id, 140.0).await;
    }
    let (status, body) = get(&app, "/api/v1/anomalies/suppression-proposals", auth(admin)).await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["total"],
        0
    );
    let action_count: i64 =
        sqlx::query_scalar("SELECT COUNT(*) FROM agent_proposed_actions WHERE org_id = $1")
            .bind(org_id)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(action_count, 0);
    let silence_count: i64 =
        sqlx::query_scalar("SELECT COUNT(*) FROM alert_silences WHERE org_id = $1")
            .bind(org_id)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(silence_count, 0);
}

#[tokio::test]
async fn suppression_proposals_and_events_are_org_scoped() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_a = insert_org(&pool, "Org A", "org-a").await;
    let org_b = insert_org(&pool, "Org B", "org-b").await;
    let admin_a = insert_user(&pool, "admin@a.test").await;
    let admin_b = insert_user(&pool, "admin@b.test").await;
    insert_membership(&pool, admin_a, org_a, "admin").await;
    insert_membership(&pool, admin_b, org_b, "admin").await;
    let monitor_a = insert_monitor(&pool, org_a, "api-a").await;
    insert_rule(&pool, org_a, monitor_a, 2.0).await;
    seed_baseline(&pool, monitor_a).await;
    insert_ai_settings(&pool, org_a, true).await;
    for _ in 0..4 {
        evaluate(&app, admin_a, monitor_a, 140.0).await;
    }
    let (_status, body) = get(
        &app,
        "/api/v1/anomalies/suppression-proposals",
        auth(admin_a),
    )
    .await;
    let proposal_id = serde_json::from_str::<serde_json::Value>(&body).unwrap()["items"][0]["id"]
        .as_i64()
        .unwrap();

    // Org B sees none of org A's proposals or events.
    let (status, body) = get(
        &app,
        "/api/v1/anomalies/suppression-proposals",
        auth(admin_b),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["total"],
        0
    );
    let (_status, body) = get(&app, "/api/v1/anomalies/events", auth(admin_b)).await;
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["total"],
        0
    );

    // The decision routes are gone: org B's approve/reject attempts are
    // 404 (the proposal was already auto-executed for org A).
    for action in ["approve", "reject"] {
        let (status, _body) = post(
            &app,
            &format!("/api/v1/agent-proposed-actions/{proposal_id}/{action}"),
            auth(admin_b),
            "{}",
        )
        .await;
        assert_eq!(status, StatusCode::NOT_FOUND, "action: {action}");
    }
}

#[tokio::test]
async fn investigations_list_and_detail_tolerate_null_incident_id() {
    // Regression: suppression proposals create investigations with a NULL
    // incident_id; the list/detail read paths must serialize `null`
    // instead of 500ing on a non-nullable decode.
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Org A", "org-a").await;
    let admin = insert_user(&pool, "admin@a.test").await;
    insert_membership(&pool, admin, org_id, "admin").await;
    let monitor_id = insert_monitor(&pool, org_id, "api").await;
    insert_rule(&pool, org_id, monitor_id, 2.0).await;
    seed_baseline(&pool, monitor_id).await;
    insert_ai_settings(&pool, org_id, true).await;
    for _ in 0..4 {
        evaluate(&app, admin, monitor_id, 140.0).await;
    }

    let (status, body) = get(&app, "/api/v1/agent-investigations", auth(admin)).await;
    assert_eq!(status, StatusCode::OK, "list body: {body}");
    let listed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(listed["total"], 1);
    let investigation = &listed["items"][0];
    assert!(investigation["incident_id"].is_null());
    assert_eq!(investigation["provider"], "anomaly_suppression");
    let investigation_id = investigation["id"].as_i64().unwrap();

    let (status, body) = get(
        &app,
        &format!("/api/v1/agent-investigations/{investigation_id}"),
        auth(admin),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "detail body: {body}");
    let detail: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert!(detail["incident_id"].is_null());
}

#[tokio::test]
async fn cross_org_pending_proposal_is_not_executable() {
    // A tampered pending proposal whose payload points at another org's
    // monitor/rule must never execute: the decision routes are gone, so
    // approve/reject are 404, the row stays pending, and no silence is
    // created. (Live proposals are auto-executed only from the
    // server-generated payload, with org-scoped revalidation in the
    // executor.)
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_a = insert_org(&pool, "Org A", "org-a").await;
    let org_b = insert_org(&pool, "Org B", "org-b").await;
    let admin_a = insert_user(&pool, "admin@a.test").await;
    insert_membership(&pool, admin_a, org_a, "admin").await;
    let monitor_b = insert_monitor(&pool, org_b, "api-b").await;
    let rule_b = insert_rule(&pool, org_b, monitor_b, 2.0).await;

    let investigation_id: i32 = sqlx::query_scalar(
        "INSERT INTO agent_investigations \
         (org_id, incident_id, status, provider, model_name, summary, root_cause_hypothesis, confidence_score) \
         VALUES ($1, NULL, 'completed', 'anomaly_suppression', 'deterministic', '', '', 0) \
         RETURNING id",
    )
    .bind(org_a)
    .fetch_one(&pool)
    .await
    .unwrap();
    let payload = serde_json::json!({
        "monitor_id": monitor_b,
        "rule_id": rule_b,
        "minutes": 240,
        "reason": "tampered cross-org payload",
        "event_count": 4,
        "window_minutes": 60,
    });
    let action_id: i32 = sqlx::query_scalar(
        "INSERT INTO agent_proposed_actions \
         (investigation_id, org_id, action_type, title, rationale, payload_json, status, monitor_id, rule_id) \
         VALUES ($1, $2, 'propose_anomaly_suppression', 'tampered suppression', '', $3, 'pending', $4, $5) \
         RETURNING id",
    )
    .bind(investigation_id)
    .bind(org_a)
    .bind(payload.to_string())
    .bind(monitor_b)
    .bind(rule_b)
    .fetch_one(&pool)
    .await
    .unwrap();

    for action in ["approve", "reject"] {
        let (status, _body) = post(
            &app,
            &format!("/api/v1/agent-proposed-actions/{action_id}/{action}"),
            auth(admin_a),
            "{}",
        )
        .await;
        assert_eq!(status, StatusCode::NOT_FOUND, "action: {action}");
    }
    let (status, execution_source): (String, String) =
        sqlx::query_as("SELECT status, execution_source FROM agent_proposed_actions WHERE id = $1")
            .bind(action_id)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(status, "pending");
    assert_eq!(execution_source, "human");
    let silence_count: i64 =
        sqlx::query_scalar("SELECT COUNT(*) FROM alert_silences WHERE org_id = $1")
            .bind(org_b)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(silence_count, 0, "no cross-tenant silence may be created");
}
