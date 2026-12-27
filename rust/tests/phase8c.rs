//! Phase 8c integration tests: agentic incident triage — trigger,
//! incident/org-wide lists, detail, and the human approve/reject
//! decision loop, all on the deterministic (no-LLM) path. The LLM
//! synthesis path is exercised at unit level in `core::agent_triage`
//! (SSRF rules block loopback mock servers by design).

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
    fingerprint TEXT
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
    sqlx::query(
        "TRUNCATE agent_proposed_actions, agent_investigation_steps, \
         agent_investigations, action_items, incident_runbook_runs, \
         runbooks, anomaly_events, service_monitors, deployments, \
         monitor_dependencies, incident_updates, check_results, \
         incidents, monitors, audit_logs, memberships, users, \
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
    let mut req = builder.body(Body::from(body.unwrap_or_default())).unwrap();
    // Handlers taking `ConnectInfo<SocketAddr>` fail extraction (500) when
    // the extension is absent; production supplies it via
    // `into_make_service_with_connect_info`, so inject it here.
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

async fn insert_check(pool: &PgPool, monitor_id: i32, status: &str, error_message: Option<&str>) {
    sqlx::query(
        // Two hours ago: before the incident start (one hour ago) and
        // inside the 24h closed check window `[started-24h, started]`.
        "INSERT INTO check_results (monitor_id, status, error_message, checked_at) \
         VALUES ($1, $2, $3, now() - interval '2 hours')",
    )
    .bind(monitor_id)
    .bind(status)
    .bind(error_message)
    .execute(pool)
    .await
    .unwrap();
}

async fn insert_runbook(pool: &PgPool, org_id: i32, name: &str, monitor_id: Option<i32>) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO runbooks (org_id, name, slug, trigger_monitor_id) \
         VALUES ($1, $2, $3, $4) RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .bind(name.to_lowercase().replace(' ', "-"))
    .bind(monitor_id)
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

async fn action_row(pool: &PgPool, action_id: i32) -> (String, Option<String>, Option<i32>) {
    sqlx::query_as::<_, (String, Option<String>, Option<i32>)>(
        "SELECT status, execution_result, executed_resource_id FROM agent_proposed_actions \
         WHERE id = $1",
    )
    .bind(action_id)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn audit_rows(pool: &PgPool, action: &str) -> Vec<(String, Option<String>)> {
    sqlx::query_as::<_, (String, Option<String>)>(
        "SELECT action, metadata_json FROM audit_logs WHERE action = $1 ORDER BY id",
    )
    .bind(action)
    .fetch_all(pool)
    .await
    .unwrap()
}

#[tokio::test]
async fn trigger_runs_six_tools_deterministic_and_audits() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner_id = insert_user(&pool, "owner@example.com").await;
    let member_id = insert_user(&pool, "member@example.com").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;
    insert_membership(&pool, member_id, org_id, "member").await;
    let monitor_id = insert_monitor(&pool, org_id, "edge", Some("down")).await;
    let incident_id = insert_incident(&pool, org_id, Some(monitor_id), "critical").await;
    insert_check(
        &pool,
        monitor_id,
        "down",
        Some("connect failed via https://user:secret@internal.example.com/health"),
    )
    .await;

    // Members are read-only.
    let (status, _) = post(
        &app,
        &format!("/api/v1/incidents/{incident_id}/investigations"),
        bearer(member_id),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    let (status, detail) = trigger(&app, owner_id, incident_id).await;
    assert_eq!(status, StatusCode::CREATED, "{detail}");
    assert_eq!(detail["status"], "completed");
    assert_eq!(detail["provider"], "deterministic");
    assert_eq!(detail["model_name"], serde_json::Value::Null);
    assert_eq!(detail["fallback_reason"], serde_json::Value::Null);
    assert_eq!(detail["incident_title"], "Monitor down");
    assert_eq!(detail["step_count"], 6);
    assert!(detail["pending_action_count"].as_i64().unwrap() >= 3);

    let tool_names: Vec<&str> = detail["steps"]
        .as_array()
        .unwrap()
        .iter()
        .map(|step| step["tool_name"].as_str().unwrap())
        .collect();
    assert_eq!(
        tool_names,
        [
            "inspect_monitor_checks",
            "correlate_deployments",
            "check_dependencies",
            "detect_anomalies_and_recurrence",
            "match_runbooks",
            "synthesize_triage",
        ]
    );
    assert!(detail["proposed_actions"]
        .as_array()
        .unwrap()
        .iter()
        .any(|a| a["action_type"] == "acknowledge_incident"));

    // Evidence is scrubbed before persistence: the credential-bearing
    // URL must not survive into the stored step JSON.
    let evidence_json: String = sqlx::query_scalar(
        "SELECT evidence_json FROM agent_investigation_steps \
         WHERE investigation_id = $1 AND step_order = 1",
    )
    .bind(detail["id"].as_i64().unwrap() as i32)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert!(
        !evidence_json.contains("internal.example.com"),
        "credential URL leaked into evidence: {evidence_json}"
    );
    assert!(
        evidence_json.contains("[redacted-url]"),
        "expected URL redaction in evidence: {evidence_json}"
    );

    let audits = audit_rows(&pool, "agent_investigation.triggered").await;
    assert_eq!(audits.len(), 1);
    let metadata: serde_json::Value = serde_json::from_str(audits[0].1.as_ref().unwrap()).unwrap();
    assert_eq!(metadata["incident_id"], incident_id);
    assert_eq!(metadata["provider"], "deterministic");
    assert_eq!(metadata["status"], "completed");
    assert_eq!(metadata["confidence_score"], detail["confidence_score"]);
}

#[tokio::test]
async fn lists_and_detail_are_org_scoped_and_validated() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner_id = insert_user(&pool, "owner@example.com").await;
    let member_id = insert_user(&pool, "member@example.com").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;
    insert_membership(&pool, member_id, org_id, "member").await;
    let monitor_id = insert_monitor(&pool, org_id, "edge", Some("down")).await;
    let incident_id = insert_incident(&pool, org_id, Some(monitor_id), "major").await;
    let (status, detail) = trigger(&app, owner_id, incident_id).await;
    assert_eq!(status, StatusCode::CREATED, "{detail}");
    let investigation_id = detail["id"].as_i64().unwrap() as i32;

    // Members can read everything.
    let (status, body) = get(
        &app,
        &format!("/api/v1/incidents/{incident_id}/investigations"),
        bearer(member_id),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let list: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(list["total"], 1);
    assert_eq!(list["items"][0]["id"], investigation_id);
    assert_eq!(list["items"][0]["step_count"], 6);

    let (status, body) = get(
        &app,
        "/api/v1/agent-investigations?status=completed",
        bearer(member_id),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["total"],
        1
    );

    // Invalid filter / pagination values are FastAPI-style 422s.
    for path in [
        "/api/v1/agent-investigations?status=bogus",
        "/api/v1/agent-investigations?limit=0",
        "/api/v1/agent-investigations?limit=101",
        "/api/v1/agent-investigations?offset=-1",
        "/api/v1/agent-investigations?limit=abc",
    ] {
        let (status, body) = get(&app, path, bearer(owner_id)).await;
        assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{path}: {body}");
    }

    let (status, body) = get(
        &app,
        &format!("/api/v1/agent-investigations/{investigation_id}"),
        bearer(member_id),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let detail: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(detail["steps"].as_array().unwrap().len(), 6);
    assert!(!detail["proposed_actions"].as_array().unwrap().is_empty());

    let (status, _) = get(
        &app,
        "/api/v1/agent-investigations/999999",
        bearer(owner_id),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = get(
        &app,
        "/api/v1/incidents/999999/investigations",
        bearer(owner_id),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
}

#[tokio::test]
async fn cross_tenant_is_404_everywhere() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let other_org_id = insert_org(&pool, "Other", "other").await;
    let owner_id = insert_user(&pool, "owner@example.com").await;
    let other_owner_id = insert_user(&pool, "other@example.com").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;
    insert_membership(&pool, other_owner_id, other_org_id, "owner").await;
    let monitor_id = insert_monitor(&pool, org_id, "edge", Some("down")).await;
    let incident_id = insert_incident(&pool, org_id, Some(monitor_id), "major").await;
    let (status, detail) = trigger(&app, owner_id, incident_id).await;
    assert_eq!(status, StatusCode::CREATED, "{detail}");
    let investigation_id = detail["id"].as_i64().unwrap() as i32;
    let action_id = first_action_id(&pool, investigation_id, "acknowledge_incident")
        .await
        .unwrap();

    let (status, _) = get(
        &app,
        &format!("/api/v1/incidents/{incident_id}/investigations"),
        bearer(other_owner_id),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    let (status, body) = get(&app, "/api/v1/agent-investigations", bearer(other_owner_id)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["total"],
        0
    );

    let (status, _) = get(
        &app,
        &format!("/api/v1/agent-investigations/{investigation_id}"),
        bearer(other_owner_id),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    let (status, _) = post(
        &app,
        &format!("/api/v1/agent-proposed-actions/{action_id}/approve"),
        bearer(other_owner_id),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = post(
        &app,
        &format!("/api/v1/agent-proposed-actions/{action_id}/reject"),
        bearer(other_owner_id),
        r#"{"reason": "not mine"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // The foreign attempts must not have decided the action.
    let (row_status, _, _) = action_row(&pool, action_id).await;
    assert_eq!(row_status, "pending");
}

#[tokio::test]
async fn approve_acknowledge_then_second_approve_409() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner_id = insert_user(&pool, "owner@example.com").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;
    let monitor_id = insert_monitor(&pool, org_id, "edge", Some("down")).await;
    let incident_id = insert_incident(&pool, org_id, Some(monitor_id), "major").await;
    let (status, detail) = trigger(&app, owner_id, incident_id).await;
    assert_eq!(status, StatusCode::CREATED, "{detail}");
    let investigation_id = detail["id"].as_i64().unwrap() as i32;
    let action_id = first_action_id(&pool, investigation_id, "acknowledge_incident")
        .await
        .unwrap();

    let (status, body) = post(
        &app,
        &format!("/api/v1/agent-proposed-actions/{action_id}/approve"),
        bearer(owner_id),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let approved: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(approved["status"], "approved");
    assert!(approved["execution_result"]
        .as_str()
        .unwrap()
        .contains("acknowledged"));

    let acknowledged_at: Option<chrono::DateTime<chrono::Utc>> =
        sqlx::query_scalar("SELECT acknowledged_at FROM incidents WHERE id = $1")
            .bind(incident_id)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert!(acknowledged_at.is_some());

    // The atomic pending claim makes the second approval lose.
    let (status, _) = post(
        &app,
        &format!("/api/v1/agent-proposed-actions/{action_id}/approve"),
        bearer(owner_id),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::CONFLICT);

    let audits = audit_rows(&pool, "agent_action.approved").await;
    assert_eq!(audits.len(), 1);
    let metadata: serde_json::Value = serde_json::from_str(audits[0].1.as_ref().unwrap()).unwrap();
    assert_eq!(metadata["action_type"], "acknowledge_incident");
    assert_eq!(metadata["investigation_id"], investigation_id);
    assert_eq!(metadata["incident_id"], incident_id);
}

#[tokio::test]
async fn approve_post_update_is_internal_and_reject_reason_row_only() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner_id = insert_user(&pool, "owner@example.com").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;
    let monitor_id = insert_monitor(&pool, org_id, "edge", Some("down")).await;
    let incident_id = insert_incident(&pool, org_id, Some(monitor_id), "major").await;
    let (status, detail) = trigger(&app, owner_id, incident_id).await;
    assert_eq!(status, StatusCode::CREATED, "{detail}");
    let investigation_id = detail["id"].as_i64().unwrap() as i32;

    let update_action = first_action_id(&pool, investigation_id, "post_incident_update")
        .await
        .unwrap();
    let (status, _) = post(
        &app,
        &format!("/api/v1/agent-proposed-actions/{update_action}/approve"),
        bearer(owner_id),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let (is_public, update_status): (bool, Option<String>) = sqlx::query_as(
        "SELECT is_public, status FROM incident_updates WHERE incident_id = $1 ORDER BY id DESC LIMIT 1",
    )
    .bind(incident_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert!(!is_public, "agent updates must never be public");
    assert_eq!(update_status.as_deref(), Some("investigating"));

    let item_action = first_action_id(&pool, investigation_id, "create_action_item")
        .await
        .unwrap();
    let (status, body) = post(
        &app,
        &format!("/api/v1/agent-proposed-actions/{item_action}/reject"),
        bearer(owner_id),
        r#"{"reason": "too broad"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let (_, execution_result, _) = action_row(&pool, item_action).await;
    assert_eq!(execution_result.as_deref(), Some("rejected: too broad"));

    // The reason lives only on the row; audit metadata must not carry it.
    let audits = audit_rows(&pool, "agent_action.rejected").await;
    assert_eq!(audits.len(), 1);
    let metadata: serde_json::Value = serde_json::from_str(audits[0].1.as_ref().unwrap()).unwrap();
    assert_eq!(metadata["action_type"], "create_action_item");
    assert_eq!(metadata["investigation_id"], investigation_id);
    assert!(metadata.get("reason").is_none());
    assert!(!audits[0].1.as_ref().unwrap().contains("too broad"));
}

#[tokio::test]
async fn reject_bare_post_without_reason() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner_id = insert_user(&pool, "owner@example.com").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;
    let monitor_id = insert_monitor(&pool, org_id, "edge", Some("down")).await;
    let incident_id = insert_incident(&pool, org_id, Some(monitor_id), "major").await;
    let (status, detail) = trigger(&app, owner_id, incident_id).await;
    assert_eq!(status, StatusCode::CREATED, "{detail}");
    let investigation_id = detail["id"].as_i64().unwrap() as i32;
    let action_id = first_action_id(&pool, investigation_id, "create_action_item")
        .await
        .unwrap();

    let (status, body) = post(
        &app,
        &format!("/api/v1/agent-proposed-actions/{action_id}/reject"),
        bearer(owner_id),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let (_, execution_result, _) = action_row(&pool, action_id).await;
    assert_eq!(
        execution_result.as_deref(),
        Some("rejected: no reason given")
    );
}

#[tokio::test]
async fn member_cannot_decide() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner_id = insert_user(&pool, "owner@example.com").await;
    let member_id = insert_user(&pool, "member@example.com").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;
    insert_membership(&pool, member_id, org_id, "member").await;
    let monitor_id = insert_monitor(&pool, org_id, "edge", Some("down")).await;
    let incident_id = insert_incident(&pool, org_id, Some(monitor_id), "major").await;
    let (status, detail) = trigger(&app, owner_id, incident_id).await;
    assert_eq!(status, StatusCode::CREATED, "{detail}");
    let investigation_id = detail["id"].as_i64().unwrap() as i32;
    let action_id = first_action_id(&pool, investigation_id, "acknowledge_incident")
        .await
        .unwrap();

    let (status, _) = post(
        &app,
        &format!("/api/v1/agent-proposed-actions/{action_id}/approve"),
        bearer(member_id),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = post(
        &app,
        &format!("/api/v1/agent-proposed-actions/{action_id}/reject"),
        bearer(member_id),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    let (row_status, _, _) = action_row(&pool, action_id).await;
    assert_eq!(row_status, "pending");
}

#[tokio::test]
async fn approve_unknown_action_parks_failed_and_422() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner_id = insert_user(&pool, "owner@example.com").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;
    let monitor_id = insert_monitor(&pool, org_id, "edge", Some("down")).await;
    let incident_id = insert_incident(&pool, org_id, Some(monitor_id), "major").await;
    let (status, detail) = trigger(&app, owner_id, incident_id).await;
    assert_eq!(status, StatusCode::CREATED, "{detail}");
    let investigation_id = detail["id"].as_i64().unwrap() as i32;

    let action_id: i32 = sqlx::query_scalar(
        "INSERT INTO agent_proposed_actions \
         (investigation_id, org_id, action_type, title, rationale, payload_json, status) \
         VALUES ($1, $2, 'teleport_server', 'Teleport it', 'because', '{}', 'pending') \
         RETURNING id",
    )
    .bind(investigation_id)
    .bind(org_id)
    .fetch_one(&pool)
    .await
    .unwrap();

    let (status, body) = post(
        &app,
        &format!("/api/v1/agent-proposed-actions/{action_id}/approve"),
        bearer(owner_id),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    let (row_status, execution_result, _) = action_row(&pool, action_id).await;
    assert_eq!(row_status, "failed");
    assert!(execution_result
        .unwrap()
        .starts_with("unsupported action type: teleport_server"));
}

#[tokio::test]
async fn approve_attach_runbook_missing_target_parks_failed_and_404() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner_id = insert_user(&pool, "owner@example.com").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;
    let monitor_id = insert_monitor(&pool, org_id, "edge", Some("down")).await;
    let incident_id = insert_incident(&pool, org_id, Some(monitor_id), "major").await;
    let (status, detail) = trigger(&app, owner_id, incident_id).await;
    assert_eq!(status, StatusCode::CREATED, "{detail}");
    let investigation_id = detail["id"].as_i64().unwrap() as i32;

    let action_id: i32 = sqlx::query_scalar(
        "INSERT INTO agent_proposed_actions \
         (investigation_id, org_id, action_type, title, rationale, payload_json, status) \
         VALUES ($1, $2, 'attach_runbook', 'Attach ghost', 'because', \
         '{\"runbook_id\": 999999}', 'pending') RETURNING id",
    )
    .bind(investigation_id)
    .bind(org_id)
    .fetch_one(&pool)
    .await
    .unwrap();

    let (status, body) = post(
        &app,
        &format!("/api/v1/agent-proposed-actions/{action_id}/approve"),
        bearer(owner_id),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND, "{body}");
    let (row_status, execution_result, _) = action_row(&pool, action_id).await;
    assert_eq!(row_status, "failed");
    assert!(execution_result
        .unwrap()
        .contains("Runbook no longer exists"));
}

#[tokio::test]
async fn approve_create_action_item_links_incident() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner_id = insert_user(&pool, "owner@example.com").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;
    let monitor_id = insert_monitor(&pool, org_id, "edge", Some("down")).await;
    let incident_id = insert_incident(&pool, org_id, Some(monitor_id), "major").await;
    let (status, detail) = trigger(&app, owner_id, incident_id).await;
    assert_eq!(status, StatusCode::CREATED, "{detail}");
    let investigation_id = detail["id"].as_i64().unwrap() as i32;
    let action_id = first_action_id(&pool, investigation_id, "create_action_item")
        .await
        .unwrap();

    let (status, body) = post(
        &app,
        &format!("/api/v1/agent-proposed-actions/{action_id}/approve"),
        bearer(owner_id),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let (_, _, executed_resource_id) = action_row(&pool, action_id).await;
    let resource_id = executed_resource_id.expect("action item id");
    let (row_org, row_incident, row_status, row_priority): (i32, i32, String, String) =
        sqlx::query_as(
            "SELECT org_id, incident_id, status, priority FROM action_items WHERE id = $1",
        )
        .bind(resource_id)
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(row_org, org_id);
    assert_eq!(row_incident, incident_id);
    assert_eq!(row_status, "open");
    assert!(["low", "medium", "high"].contains(&row_priority.as_str()));
}

#[tokio::test]
async fn attach_runbook_approve_is_idempotent_on_existing_run() {
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner_id = insert_user(&pool, "owner@example.com").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;
    let monitor_id = insert_monitor(&pool, org_id, "edge", Some("down")).await;
    let incident_id = insert_incident(&pool, org_id, Some(monitor_id), "major").await;
    let runbook_id = insert_runbook(&pool, org_id, "Restart edge", Some(monitor_id)).await;

    let (status, detail) = trigger(&app, owner_id, incident_id).await;
    assert_eq!(status, StatusCode::CREATED, "{detail}");
    let investigation_id = detail["id"].as_i64().unwrap() as i32;
    let action_id = first_action_id(&pool, investigation_id, "attach_runbook")
        .await
        .expect("trigger should propose the unattached runbook");

    let (status, body) = post(
        &app,
        &format!("/api/v1/agent-proposed-actions/{action_id}/approve"),
        bearer(owner_id),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let (_, execution_result, _) = action_row(&pool, action_id).await;
    assert!(
        execution_result.unwrap().contains("attached"),
        "expected attachment result"
    );
    let run_count: i64 = sqlx::query_scalar(
        "SELECT count(*) FROM incident_runbook_runs \
         WHERE incident_id = $1 AND runbook_id = $2",
    )
    .bind(incident_id)
    .bind(runbook_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(run_count, 1);

    // A second pending proposal for the same runbook reuses the run
    // instead of creating a duplicate.
    let duplicate_id: i32 = sqlx::query_scalar(
        "INSERT INTO agent_proposed_actions \
         (investigation_id, org_id, action_type, title, rationale, payload_json, status) \
         VALUES ($1, $2, 'attach_runbook', 'Attach again', 'because', \
         $3, 'pending') RETURNING id",
    )
    .bind(investigation_id)
    .bind(org_id)
    .bind(serde_json::json!({"runbook_id": runbook_id}).to_string())
    .fetch_one(&pool)
    .await
    .unwrap();
    let (status, body) = post(
        &app,
        &format!("/api/v1/agent-proposed-actions/{duplicate_id}/approve"),
        bearer(owner_id),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let (_, execution_result, _) = action_row(&pool, duplicate_id).await;
    assert!(
        execution_result.unwrap().contains("already attached"),
        "expected reuse result"
    );
    let run_count: i64 = sqlx::query_scalar(
        "SELECT count(*) FROM incident_runbook_runs \
         WHERE incident_id = $1 AND runbook_id = $2",
    )
    .bind(incident_id)
    .bind(runbook_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(run_count, 1);
}

#[tokio::test]
async fn approve_with_missing_parent_parks_failed_and_404() {
    // Regression: when the parent investigation (or incident) is
    // unreachable at execution time, the execution-context lookup fails
    // after the `pending -> approved` claim. The proposal must be parked
    // `failed` and committed (not left `approved` but unexecuted and
    // unretryable), and the handler returns 404.
    let Some((pool, app, _guard)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner_id = insert_user(&pool, "owner@example.com").await;
    insert_membership(&pool, owner_id, org_id, "owner").await;
    let monitor_id = insert_monitor(&pool, org_id, "edge", Some("down")).await;
    let incident_id = insert_incident(&pool, org_id, Some(monitor_id), "major").await;
    // A second org's incident, used to make a parent invisible to the
    // org-scoped execution-context lookups without breaking FKs (the
    // parent FKs cascade on DELETE, and a dangling FK would also abort
    // the park UPDATE itself).
    let other_org_id = insert_org(&pool, "Other", "other").await;
    let other_incident_id = insert_incident(&pool, other_org_id, None, "major").await;

    // Scenario 1: parent investigation unreachable. Move the
    // investigation into the other org so the org-scoped lookup in
    // `execution_context` returns no row — the same branch a parent
    // that disappeared after the proposal was loaded would hit.
    let (status, detail) = trigger(&app, owner_id, incident_id).await;
    assert_eq!(status, StatusCode::CREATED, "{detail}");
    let investigation_id = detail["id"].as_i64().unwrap() as i32;
    let action_id = first_action_id(&pool, investigation_id, "acknowledge_incident")
        .await
        .unwrap();
    sqlx::query("UPDATE agent_investigations SET org_id = $1 WHERE id = $2")
        .bind(other_org_id)
        .bind(investigation_id)
        .execute(&pool)
        .await
        .unwrap();
    let (status, body) = post(
        &app,
        &format!("/api/v1/agent-proposed-actions/{action_id}/approve"),
        bearer(owner_id),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND, "{body}");
    let (row_status, execution_result, executed_resource_id) = action_row(&pool, action_id).await;
    assert_eq!(row_status, "failed");
    assert!(execution_result
        .unwrap()
        .contains("Parent investigation not found"));
    assert_eq!(executed_resource_id, None);

    // Scenario 2: parent incident unreachable, investigation retained.
    let (status, detail) = trigger(&app, owner_id, incident_id).await;
    assert_eq!(status, StatusCode::CREATED, "{detail}");
    let investigation_id = detail["id"].as_i64().unwrap() as i32;
    let action_id = first_action_id(&pool, investigation_id, "acknowledge_incident")
        .await
        .unwrap();
    sqlx::query("UPDATE agent_investigations SET incident_id = $1 WHERE id = $2")
        .bind(other_incident_id)
        .bind(investigation_id)
        .execute(&pool)
        .await
        .unwrap();
    let (status, body) = post(
        &app,
        &format!("/api/v1/agent-proposed-actions/{action_id}/approve"),
        bearer(owner_id),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND, "{body}");
    let (row_status, execution_result, executed_resource_id) = action_row(&pool, action_id).await;
    assert_eq!(row_status, "failed");
    assert!(execution_result
        .unwrap()
        .contains("Parent incident not found"));
    assert_eq!(executed_resource_id, None);
}
