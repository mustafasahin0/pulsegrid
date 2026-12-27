//! Integration tests for the AI Copilot command bar (M2): NL draft
//! creation (deterministic fallback when the LLM is unconfigured),
//! confirm through the normal monitor validation path, org isolation,
//! expiry/conflict handling, and RBAC.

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
    monitor_id INTEGER NOT NULL,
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
        "TRUNCATE organizations, users, memberships, monitors, monitor_revisions, \
         monitor_groups, monitor_dependencies, check_results, probe_agents, copilot_commands, ai_runs, audit_logs \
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

#[tokio::test]
async fn fallback_draft_from_url_prompt_confirms_to_monitor() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (_org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;

    // LLM unconfigured in tests -> deterministic fallback, no hard fail.
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Watch https://example.com every 60 seconds"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let draft: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(draft["kind"], "monitor");
    assert_eq!(draft["fallback"], true);
    assert_eq!(draft["fallback_reason"], "not_configured");
    assert_eq!(draft["draft"]["url"], "https://example.com");
    assert_eq!(draft["status"], "draft");
    let id = draft["id"].as_str().unwrap().to_string();

    // Draft creation alone must not write a monitor.
    assert_eq!(monitor_count(&pool, _org_a).await, 0);

    let (status, body) = post(
        &app,
        &format!("/api/v1/copilot/commands/{id}/confirm"),
        bearer(admin_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let confirmed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(confirmed["kind"], "monitor");
    assert_eq!(confirmed["monitor"]["url"], "https://example.com");
    assert_eq!(confirmed["monitor"]["method"], "GET");
    assert_eq!(monitor_count(&pool, _org_a).await, 1);

    // Metering recorded the fallback run.
    let runs: i64 = sqlx::query_scalar("SELECT COUNT(*) FROM ai_runs WHERE kind = 'copilot'")
        .fetch_one(&pool)
        .await
        .unwrap();
    assert!(runs >= 1);
}

#[tokio::test]
async fn ssrf_draft_rejected_422_before_any_write() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&pool).await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Watch http://127.0.0.1:8080/internal"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let draft: serde_json::Value = serde_json::from_str(&body).unwrap();
    let id = draft["id"].as_str().unwrap().to_string();

    let (status, body) = post(
        &app,
        &format!("/api/v1/copilot/commands/{id}/confirm"),
        bearer(admin_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert_eq!(monitor_count(&pool, org_a).await, 0);
    // Claim rolled back: draft is still pending, not stuck confirmed.
    let status_val: String =
        sqlx::query_scalar("SELECT status FROM copilot_commands WHERE id = $1::uuid")
            .bind(&id)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(status_val, "draft");
}

#[tokio::test]
async fn members_forbidden_on_both_endpoints() {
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

    // Confirm with a syntactically valid id is still writer-gated.
    let (status, _) = post(
        &app,
        "/api/v1/copilot/commands/00000000-0000-0000-0000-000000000000/confirm",
        bearer(member_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
}

#[tokio::test]
async fn cross_tenant_confirm_is_404_and_expired_or_confirmed_is_409() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (_org_a, _org_b, admin_a, _member_a, admin_b, _o) = seed(&pool).await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Watch https://example.com"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let draft: serde_json::Value = serde_json::from_str(&body).unwrap();
    let id = draft["id"].as_str().unwrap().to_string();

    // Org B cannot see or confirm Org A's draft.
    let (status, _) = post(
        &app,
        &format!("/api/v1/copilot/commands/{id}/confirm"),
        bearer(admin_b),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Expired drafts are 409, not 404.
    sqlx::query(
        "UPDATE copilot_commands SET expires_at = NOW() - INTERVAL '1 minute' WHERE id = $1::uuid",
    )
    .bind(&id)
    .execute(&pool)
    .await
    .unwrap();
    let (status, _) = post(
        &app,
        &format!("/api/v1/copilot/commands/{id}/confirm"),
        bearer(admin_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::CONFLICT);

    // Fresh draft: first confirm succeeds, second is 409.
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Watch https://other.example.com"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let second: serde_json::Value = serde_json::from_str(&body).unwrap();
    let second_id = second["id"].as_str().unwrap().to_string();
    let (status, _) = post(
        &app,
        &format!("/api/v1/copilot/commands/{second_id}/confirm"),
        bearer(admin_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::CREATED);
    let (status, _) = post(
        &app,
        &format!("/api/v1/copilot/commands/{second_id}/confirm"),
        bearer(admin_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::CONFLICT);
}

#[tokio::test]
async fn search_fallback_confirm_and_discard() {
    let _guard = LOCK.lock().await;
    let Some((_pool, app)) = setup().await else {
        return;
    };
    let (_org_a, _org_b, admin_a, _member_a, _admin_b, _o) = seed(&_pool).await;

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("show me open incidents"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let draft: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(draft["kind"], "search");
    let id = draft["id"].as_str().unwrap().to_string();

    let (status, body) = post(
        &app,
        &format!("/api/v1/copilot/commands/{id}/confirm"),
        bearer(admin_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let confirmed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(confirmed["query"], "show me open incidents");
    assert!(confirmed["monitor"].is_null());

    // Discard flow on a second draft.
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("find slow checks"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let second: serde_json::Value = serde_json::from_str(&body).unwrap();
    let second_id = second["id"].as_str().unwrap().to_string();
    let (status, _) = post(
        &app,
        &format!("/api/v1/copilot/commands/{second_id}/discard"),
        bearer(admin_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let (status, _) = post(
        &app,
        &format!("/api/v1/copilot/commands/{second_id}/confirm"),
        bearer(admin_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::CONFLICT);
}
