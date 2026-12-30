//! Integration tests for certificate-digest-autotrack: copilot
//! `create_certificate` / `update_certificate` / `delete_certificate`
//! intents (LLM draft → `*_in_tx` helpers, dedup, SSRF pre-write
//! rejection, org isolation, RBAC, `ai_settings` kill switch), the
//! read-only `GET /api/v1/certificates/digest`, and the deterministic
//! worker sweep (probe-failure freshness advance, SSRF skip).
//!
//! Postgres-gated: tests no-op unless `TEST_DATABASE_URL` is set,
//! using a per-binary isolated database (see `per_binary_pool`).

use std::net::SocketAddr;
use std::sync::Arc;

use axum::body::Body;
use axum::extract::ConnectInfo;
use axum::http::{header, Method, Request, StatusCode};
use pulsegrid_rust::app::build_router;
use pulsegrid_rust::config::Config;
use pulsegrid_rust::core::security::create_token;
use pulsegrid_rust::core::ssrf::SsrfConfig;
use pulsegrid_rust::state::AppState;
use serde_json::{json, Value};
use sqlx::PgPool;
use tokio::sync::Mutex;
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
CREATE TABLE IF NOT EXISTS tracked_certificates (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
    hostname VARCHAR(255) NOT NULL,
    port INTEGER NOT NULL DEFAULT 443,
    issuer VARCHAR(255),
    subject VARCHAR(255),
    expires_at TIMESTAMPTZ,
    warn_days_before INTEGER NOT NULL DEFAULT 30,
    status VARCHAR(20) NOT NULL DEFAULT 'valid',
    last_checked_at TIMESTAMPTZ,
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

async fn fresh_pool() -> Option<PgPool> {
    let pool = per_binary_pool().await?;
    sqlx::raw_sql(SCHEMA).execute(&pool).await.ok()?;
    sqlx::query(
        "TRUNCATE organizations, users, memberships, api_keys, monitors, \
         copilot_commands, ai_runs, audit_logs, ai_settings, tracked_certificates \
         RESTART IDENTITY CASCADE",
    )
    .execute(&pool)
    .await
    .ok()?;
    Some(pool)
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

/// OpenAI-compatible chat-completions stub returning the given copilot
/// draft. Returns the endpoint URL and the server handle (abort when
/// the test ends).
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

/// Like the copilot harness's `setup_llm_on_pool`: the SSRF config
/// opts out only the stub host (`127.0.0.1`), so draft hostnames in
/// private ranges (e.g. `10.x`) stay blocked.
async fn setup_llm(
    pool: PgPool,
    draft: serde_json::Value,
) -> Option<(
    PgPool,
    axum::Router,
    tokio::task::JoinHandle<std::io::Result<()>>,
)> {
    let (url, handle) = start_llm_stub(draft).await;
    let mut ssrf = SsrfConfig::default();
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

/// (org_a, org_b, admin_a, member_a, admin_b)
async fn seed(pool: &PgPool) -> (i32, i32, i32, i32, i32) {
    let org_a = insert_org(pool, "Org A", "org-a").await;
    let org_b = insert_org(pool, "Org B", "org-b").await;
    let admin_a = insert_user(pool, "admin-a@example.com").await;
    let member_a = insert_user(pool, "member-a@example.com").await;
    let admin_b = insert_user(pool, "admin-b@example.com").await;
    insert_membership(pool, admin_a, org_a, "owner").await;
    insert_membership(pool, member_a, org_a, "member").await;
    insert_membership(pool, admin_b, org_b, "owner").await;
    (org_a, org_b, admin_a, member_a, admin_b)
}

fn prompt_body(prompt: &str) -> String {
    serde_json::json!({ "prompt": prompt }).to_string()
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

fn llm_draft(kind: &str, draft: serde_json::Value) -> serde_json::Value {
    serde_json::json!({ "kind": kind, "draft": draft })
}

async fn insert_certificate(
    pool: &PgPool,
    org_id: i32,
    hostname: &str,
    port: i32,
    warn_days_before: i32,
) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO tracked_certificates (org_id, hostname, port, warn_days_before) \
         VALUES ($1, $2, $3, $4) RETURNING id",
    )
    .bind(org_id)
    .bind(hostname)
    .bind(port)
    .bind(warn_days_before)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn certificate_count(pool: &PgPool, org_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM tracked_certificates WHERE org_id = $1")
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

async fn insert_monitor(pool: &PgPool, org_id: i32, name: &str, url: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO monitors (org_id, name, url) VALUES ($1, $2, $3) RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .bind(url)
    .fetch_one(pool)
    .await
    .unwrap()
}

#[tokio::test]
async fn copilot_create_certificate_via_llm() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let Some((pool, app, stub)) = setup_llm(
        pool,
        llm_draft(
            "create_certificate",
            json!({ "hostname": "example.com", "port": 8443, "warn_days_before": 14 }),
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
        &prompt_body("Track the certificate for example.com on port 8443"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "create_certificate");
    assert_eq!(executed["certificate"]["hostname"], "example.com");
    assert_eq!(executed["certificate"]["port"], 8443);
    assert_eq!(executed["certificate"]["warn_days_before"], 14);
    assert_eq!(certificate_count(&pool, org_a).await, 1);
    assert_eq!(audit_count(&pool, org_a, "certificate.create").await, 1);
    stub.abort();
}

#[tokio::test]
async fn copilot_create_certificate_duplicate_returns_existing() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let Some((pool, app, stub)) = setup_llm(
        pool,
        llm_draft(
            "create_certificate",
            json!({ "hostname": "dup.example.com" }),
        ),
    )
    .await
    else {
        return;
    };
    let prompt = "Track the certificate for dup.example.com";
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body(prompt),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let first: Value = serde_json::from_str(&body).unwrap();
    let first_id = first["certificate"]["id"].as_i64().unwrap();

    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body(prompt),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let second: Value = serde_json::from_str(&body).unwrap();
    assert_eq!(second["certificate"]["id"].as_i64().unwrap(), first_id);
    // Idempotent dedup: one row, one audit row, defaults applied.
    assert_eq!(certificate_count(&pool, org_a).await, 1);
    assert_eq!(audit_count(&pool, org_a, "certificate.create").await, 1);
    assert_eq!(second["certificate"]["port"], 443);
    assert_eq!(second["certificate"]["warn_days_before"], 30);
    stub.abort();
}

#[tokio::test]
async fn copilot_create_certificate_private_host_rejected_422() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let Some((pool, app, stub)) = setup_llm(
        pool,
        llm_draft("create_certificate", json!({ "hostname": "10.1.2.3" })),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_a),
        &prompt_body("Track the certificate for 10.1.2.3"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert_eq!(certificate_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn copilot_update_certificate_by_id_and_by_hostname() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let cert_id = insert_certificate(&pool, org_a, "upd.example.com", 443, 30).await;

    // By id: tighten the warn threshold.
    let Some((pool, app, stub)) = setup_llm(
        pool,
        llm_draft(
            "update_certificate",
            json!({ "certificate_id": cert_id, "warn_days_before": 7 }),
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
        &prompt_body("Warn me 7 days before upd.example.com expires"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["certificate"]["warn_days_before"], 7);
    assert_eq!(executed["certificate"]["port"], 443);
    stub.abort();

    // By hostname + target_port: move the port.
    let Some((pool, app, stub)) = setup_llm(
        pool,
        llm_draft(
            "update_certificate",
            json!({ "hostname": "upd.example.com", "target_port": 443, "new_port": 8443 }),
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
        &prompt_body("Move upd.example.com certificate tracking to port 8443"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["certificate"]["port"], 8443);
    assert_eq!(executed["certificate"]["warn_days_before"], 7);
    assert_eq!(audit_count(&pool, org_a, "certificate.update").await, 2);
    stub.abort();
}

#[tokio::test]
async fn copilot_update_certificate_ambiguous_hostname_422() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    insert_certificate(&pool, org_a, "multi.example.com", 443, 30).await;
    insert_certificate(&pool, org_a, "multi.example.com", 8443, 30).await;
    let Some((pool, app, stub)) = setup_llm(
        pool,
        llm_draft(
            "update_certificate",
            json!({ "hostname": "multi.example.com", "warn_days_before": 7 }),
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
        &prompt_body("Warn 7 days before multi.example.com expires"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    assert!(body.contains("ambiguous"), "{body}");
    // Nothing mutated.
    let warn: i32 = sqlx::query_scalar(
        "SELECT warn_days_before FROM tracked_certificates WHERE hostname = 'multi.example.com' ORDER BY port LIMIT 1",
    )
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(warn, 30);
    stub.abort();
}

#[tokio::test]
async fn copilot_delete_certificate_and_cross_tenant_404() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, admin_b) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    insert_ai_settings(&pool, _org_b, true).await;
    let cert_id = insert_certificate(&pool, org_a, "del.example.com", 443, 30).await;

    // Cross-tenant delete by id -> 404, row untouched.
    let Some((pool, app, stub)) = setup_llm(
        pool,
        llm_draft("delete_certificate", json!({ "certificate_id": cert_id })),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_b),
        &prompt_body("Delete that certificate"),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND, "{body}");
    assert_eq!(certificate_count(&pool, org_a).await, 1);
    stub.abort();

    // Cross-tenant update by id -> 404 too.
    let Some((pool, app, stub)) = setup_llm(
        pool,
        llm_draft(
            "update_certificate",
            json!({ "certificate_id": cert_id, "warn_days_before": 5 }),
        ),
    )
    .await
    else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/copilot/commands",
        bearer(admin_b),
        &prompt_body("Change the warn threshold"),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND, "{body}");
    stub.abort();

    // Owner deletes by hostname -> row gone, audit written.
    let Some((pool, app, stub)) = setup_llm(
        pool,
        llm_draft(
            "delete_certificate",
            json!({ "hostname": "del.example.com" }),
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
        &prompt_body("Stop tracking del.example.com"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let executed: Value = serde_json::from_str(&body).unwrap();
    assert_eq!(executed["kind"], "delete_certificate");
    assert_eq!(certificate_count(&pool, org_a).await, 0);
    assert_eq!(audit_count(&pool, org_a, "certificate.delete").await, 1);
    stub.abort();
}

#[tokio::test]
async fn copilot_certificate_write_member_403() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, _admin_a, member_a, _admin_b) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, true).await;
    let Some((pool, app, stub)) = setup_llm(
        pool,
        llm_draft(
            "create_certificate",
            json!({ "hostname": "member.example.com" }),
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
        &prompt_body("Track the certificate for member.example.com"),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    assert_eq!(certificate_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn copilot_certificate_503_when_ai_disabled() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, admin_a, _member_a, _admin_b) = seed(&pool).await;
    insert_ai_settings(&pool, org_a, false).await;
    let Some((pool, app, stub)) = setup_llm(
        pool,
        llm_draft(
            "create_certificate",
            json!({ "hostname": "disabled.example.com" }),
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
        &prompt_body("Track the certificate for disabled.example.com"),
    )
    .await;
    assert_eq!(status, StatusCode::SERVICE_UNAVAILABLE, "{body}");
    assert!(body.contains("ai_disabled"), "{body}");
    assert_eq!(certificate_count(&pool, org_a).await, 0);
    stub.abort();
}

#[tokio::test]
async fn certificate_digest_counts_ordering_and_untracked() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, org_b, admin_a, member_a, admin_b) = seed(&pool).await;
    // Seed rows covering every digest bucket.
    sqlx::query(
        "INSERT INTO tracked_certificates (org_id, hostname, port, warn_days_before, status, expires_at) \
         VALUES ($1, 'valid.example.com', 443, 30, 'valid', now() + interval '90 days'), \
                ($1, 'soon.example.com', 443, 30, 'expiring_soon', now() + interval '10 days'), \
                ($1, 'expired.example.com', 443, 30, 'expired', now() - interval '1 day'), \
                ($1, 'fresh.example.com', 443, 30, 'valid', NULL), \
                ($1, 'tracked.example.com', 443, 30, 'valid', now() + interval '60 days')",
    )
    .bind(org_a)
    .execute(&pool)
    .await
    .unwrap();
    // Org B row must never leak into Org A's digest.
    insert_certificate(&pool, org_b, "b-only.example.com", 443, 30).await;

    // Monitors: two URL variants of one untracked https host, a tracked
    // host (excluded), a plain-http host (excluded), and an Org B host.
    insert_monitor(&pool, org_a, "api-1", "https://api.example.com/health").await;
    insert_monitor(&pool, org_a, "api-2", "https://api.example.com/v2/status").await;
    insert_monitor(&pool, org_a, "tracked", "https://tracked.example.com/").await;
    insert_monitor(&pool, org_a, "insecure", "http://plain.example.com/").await;
    insert_monitor(&pool, org_b, "b-api", "https://b-api.example.com/").await;

    // The digest is member-readable (no require_writer).
    let (status, body) = get(
        &app_for(&pool).await,
        "/api/v1/certificates/digest",
        bearer(member_a),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let digest: Value = serde_json::from_str(&body).unwrap();
    assert_eq!(digest["total"], 5);
    assert_eq!(digest["valid"], 3);
    assert_eq!(digest["expiring_soon"], 1);
    assert_eq!(digest["expired"], 1);
    assert_eq!(digest["never_checked"], 1);
    // Expiring list: expired first, then expiring_soon.
    let expiring = digest["expiring"].as_array().unwrap();
    assert_eq!(expiring.len(), 2);
    assert_eq!(expiring[0]["hostname"], "expired.example.com");
    assert_eq!(expiring[0]["status"], "expired");
    assert!(expiring[0]["days_until_expiry"].is_number());
    assert!(expiring[0]["days_until_expiry"].as_i64().unwrap() < 0);
    assert_eq!(expiring[1]["hostname"], "soon.example.com");
    // Floor-div from a capture a moment before the read: +10d floors to 9 or 10.
    assert!((9..=10).contains(&expiring[1]["days_until_expiry"].as_i64().unwrap()));
    // Untracked: deduped by host, counts summed, tracked/http excluded.
    let untracked = digest["untracked_https_hosts"].as_array().unwrap();
    assert_eq!(untracked.len(), 1);
    assert_eq!(untracked[0]["hostname"], "api.example.com");
    assert_eq!(untracked[0]["port"], 443);
    assert_eq!(untracked[0]["monitor_count"], 2);

    // Org B sees only its own digest.
    let (status, body) = get(
        &app_for(&pool).await,
        "/api/v1/certificates/digest",
        bearer(admin_b),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let digest_b: Value = serde_json::from_str(&body).unwrap();
    assert_eq!(digest_b["total"], 1);
    assert_eq!(digest_b["never_checked"], 1);
    assert!(digest_b["untracked_https_hosts"]
        .as_array()
        .unwrap()
        .iter()
        .any(|h| h["hostname"] == "b-api.example.com"));
    let _ = admin_a;
}

async fn app_for(pool: &PgPool) -> axum::Router {
    let config = Config {
        secret_key: Some(SECRET.to_string()),
        redis_url: None,
        ..Config::default()
    };
    build_router(Arc::new(AppState::new(config, Some(pool.clone()))))
}

#[tokio::test]
async fn sweep_advances_last_checked_on_probe_failure() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, _admin_a, _member_a, _admin_b) = seed(&pool).await;
    // Stale row pointing at a closed port: probe fails, freshness must
    // advance while the stored snapshot stays intact.
    let cert_id = sqlx::query_scalar::<_, i32>(
        "INSERT INTO tracked_certificates \
         (org_id, hostname, port, issuer, expires_at, warn_days_before, status, last_checked_at) \
         VALUES ($1, '127.0.0.1', 1, 'CN=Preset Issuer', now() + interval '90 days', 30, 'valid', \
                 now() - interval '2 hours') RETURNING id",
    )
    .bind(org_a)
    .fetch_one(&pool)
    .await
    .unwrap();
    // Fresh row must be left entirely alone.
    let fresh_id = sqlx::query_scalar::<_, i32>(
        "INSERT INTO tracked_certificates (org_id, hostname, port, last_checked_at) \
         VALUES ($1, '127.0.0.1', 1, now()) RETURNING id",
    )
    .bind(org_a)
    .fetch_one(&pool)
    .await
    .unwrap();
    let before: chrono::DateTime<chrono::Utc> =
        sqlx::query_scalar("SELECT last_checked_at FROM tracked_certificates WHERE id = $1")
            .bind(cert_id)
            .fetch_one(&pool)
            .await
            .unwrap();
    let fresh_before: chrono::DateTime<chrono::Utc> =
        sqlx::query_scalar("SELECT last_checked_at FROM tracked_certificates WHERE id = $1")
            .bind(fresh_id)
            .fetch_one(&pool)
            .await
            .unwrap();

    let config = Config {
        ssrf: SsrfConfig {
            allow_private_targets: true,
            allowed_hosts: Vec::new(),
        },
        cert_check_interval_seconds: 3600,
        ..Config::default()
    };
    pulsegrid_rust::worker::certificates::sweep_tracked_certificates(&pool, &config, "test-worker")
        .await;

    let (after, issuer, status): (chrono::DateTime<chrono::Utc>, Option<String>, String) =
        sqlx::query_as(
            "SELECT last_checked_at, issuer, status FROM tracked_certificates WHERE id = $1",
        )
        .bind(cert_id)
        .fetch_one(&pool)
        .await
        .unwrap();
    assert!(
        after > before,
        "last_checked_at should advance on probe failure"
    );
    assert_eq!(issuer.as_deref(), Some("CN=Preset Issuer"));
    assert_eq!(status, "valid");
    let fresh_after: chrono::DateTime<chrono::Utc> =
        sqlx::query_scalar("SELECT last_checked_at FROM tracked_certificates WHERE id = $1")
            .bind(fresh_id)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(fresh_after, fresh_before, "fresh row must not be rewritten");
}

#[tokio::test]
async fn sweep_skips_ssrf_blocked_row() {
    let _guard = LOCK.lock().await;
    let Some(pool) = fresh_pool().await else {
        return;
    };
    let (org_a, _org_b, _admin_a, _member_a, _admin_b) = seed(&pool).await;
    let cert_id = sqlx::query_scalar::<_, i32>(
        "INSERT INTO tracked_certificates \
         (org_id, hostname, port, issuer, expires_at, warn_days_before, status, last_checked_at) \
         VALUES ($1, '10.9.9.9', 443, 'CN=Preset Issuer', now() + interval '90 days', 30, 'valid', \
                 now() - interval '2 hours') RETURNING id",
    )
    .bind(org_a)
    .fetch_one(&pool)
    .await
    .unwrap();
    let before: chrono::DateTime<chrono::Utc> =
        sqlx::query_scalar("SELECT last_checked_at FROM tracked_certificates WHERE id = $1")
            .bind(cert_id)
            .fetch_one(&pool)
            .await
            .unwrap();

    // Default SSRF config blocks private ranges: the sweep must leave
    // the row completely untouched (not even freshness).
    let config = Config {
        cert_check_interval_seconds: 3600,
        ..Config::default()
    };
    pulsegrid_rust::worker::certificates::sweep_tracked_certificates(&pool, &config, "test-worker")
        .await;

    let after: chrono::DateTime<chrono::Utc> =
        sqlx::query_scalar("SELECT last_checked_at FROM tracked_certificates WHERE id = $1")
            .bind(cert_id)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(after, before, "SSRF-blocked rows must be left untouched");
}
