//! M7 R0/R1 deprecation tests for manual monitor writes: session
//! (UI) POST/PATCH/DELETE on `/api/v1/monitors` and POST
//! `/api/v1/monitors/bulk` return `410 Gone` pointing at the AI
//! copilot, while API-key (machine, write-scoped) callers — the
//! Terraform path — keep full write access through the same
//! handlers. Reads, `check-now`, history and stats stay live.
//! Id-scoped session writes resolve the org-owned monitor first, so
//! a cross-tenant or unknown id is `404`, not `410`, and members
//! still get `403` from `require_writer`. A `410` must not mutate
//! the row, record a revision, or write an audit row.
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
use pulsegrid_rust::core::security::{create_token, hash_token};
use pulsegrid_rust::state::AppState;
use sqlx::PgPool;
use tokio::sync::Mutex;
use tower::ServiceExt;

const SECRET: &str = "integration-test-secret-at-least-32-chars-long";
const WRITE_KEY: &str = "pg_live_test_write_key_0001";
const READ_KEY: &str = "pg_live_test_read_key_0002";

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
         api_keys, check_results, audit_logs RESTART IDENTITY CASCADE",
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

fn api_key_headers(raw_key: &str) -> Vec<(&'static str, String)> {
    vec![("X-API-Key", raw_key.to_string())]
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

async fn insert_api_key(pool: &PgPool, org_id: i32, raw_key: &str, scopes_json: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO api_keys (org_id, name, hashed_key, key_prefix, scopes_json) \
         VALUES ($1, 'fixture', $2, $3, $4) RETURNING id",
    )
    .bind(org_id)
    .bind(hash_token(raw_key))
    .bind(&raw_key[..16])
    .bind(scopes_json)
    .fetch_one(pool)
    .await
    .unwrap()
}

const CREATE_HTTP: &str = r#"{
    "name": "api", "url": "https://example.com", "method": "GET",
    "interval_seconds": 60, "timeout_ms": 5000, "expected_status": 200,
    "failure_threshold": 3
}"#;

async fn api_key_create(app: &axum::Router, raw_key: &str, body: &str) -> i64 {
    let (status, body) = post(app, "/api/v1/monitors", api_key_headers(raw_key), body).await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    serde_json::from_str::<serde_json::Value>(&body).unwrap()["id"]
        .as_i64()
        .unwrap()
}

async fn count(pool: &PgPool, table: &str, monitor_id: Option<i32>) -> i64 {
    match monitor_id {
        Some(id) => sqlx::query_scalar(sqlx::AssertSqlSafe(format!(
            "SELECT COUNT(*) FROM {table} WHERE monitor_id = $1"
        )))
        .bind(id)
        .fetch_one(pool)
        .await
        .unwrap(),
        None => sqlx::query_scalar(sqlx::AssertSqlSafe(format!("SELECT COUNT(*) FROM {table}")))
            .fetch_one(pool)
            .await
            .unwrap(),
    }
}

#[tokio::test]
async fn session_writes_410_api_key_writes_live_and_reads_preserved() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "owner@example.com").await;
    let member = insert_user(&pool, "member@example.com").await;
    let org = insert_org(&pool, "Deprecation Org", "deprecation-org").await;
    insert_membership(&pool, owner, org, "owner").await;
    insert_membership(&pool, member, org, "member").await;
    insert_api_key(&pool, org, WRITE_KEY, r#"["read", "write"]"#).await;
    insert_api_key(&pool, org, READ_KEY, r#"["read"]"#).await;

    // Session create -> 410, no row, no audit.
    let (status, body) = post(&app, "/api/v1/monitors", bearer(owner), CREATE_HTTP).await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_eq!(count(&pool, "monitors", None).await, 0);
    assert_eq!(count(&pool, "audit_logs", None).await, 0);

    // Member still gets 403 from require_writer before the 410 gate.
    let (status, _) = post(&app, "/api/v1/monitors", bearer(member), CREATE_HTTP).await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // A read-only API key cannot write either (scope, not deprecation).
    let (status, _) = post(
        &app,
        "/api/v1/monitors",
        api_key_headers(READ_KEY),
        CREATE_HTTP,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // Write-scoped API key creates normally (the Terraform path).
    let id = api_key_create(&app, WRITE_KEY, CREATE_HTTP).await;
    assert_eq!(count(&pool, "monitors", None).await, 1);

    // Session PATCH -> 410; row, revisions and audit log untouched.
    let audits_before = count(&pool, "audit_logs", None).await;
    let (status, body) = patch(
        &app,
        &format!("/api/v1/monitors/{id}"),
        bearer(owner),
        r#"{"interval_seconds": 300}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    let stored: i32 = sqlx::query_scalar("SELECT interval_seconds FROM monitors WHERE id = $1")
        .bind(id as i32)
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(stored, 60);
    assert_eq!(count(&pool, "monitor_revisions", Some(id as i32)).await, 1);
    assert_eq!(count(&pool, "audit_logs", None).await, audits_before);

    // API-key PATCH still works.
    let (status, body) = patch(
        &app,
        &format!("/api/v1/monitors/{id}"),
        api_key_headers(WRITE_KEY),
        r#"{"interval_seconds": 300}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");

    // Session DELETE -> 410; row survives.
    let (status, _) = delete(&app, &format!("/api/v1/monitors/{id}"), bearer(owner)).await;
    assert_eq!(status, StatusCode::GONE);
    assert_eq!(count(&pool, "monitors", None).await, 1);

    // Session bulk -> 410 (UI-only surface); API-key bulk still works.
    let (status, _) = post(
        &app,
        "/api/v1/monitors/bulk",
        bearer(owner),
        &format!(r#"{{"action": "pause", "monitor_ids": [{id}]}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    let (status, body) = post(
        &app,
        "/api/v1/monitors/bulk",
        api_key_headers(WRITE_KEY),
        &format!(r#"{{"action": "pause", "monitor_ids": [{id}]}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let active: bool = sqlx::query_scalar("SELECT is_active FROM monitors WHERE id = $1")
        .bind(id as i32)
        .fetch_one(&pool)
        .await
        .unwrap();
    assert!(!active);

    // Reads stay live for session callers.
    let (status, _) = get(&app, "/api/v1/monitors", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK);
    let (status, _) = get(&app, &format!("/api/v1/monitors/{id}"), bearer(owner)).await;
    assert_eq!(status, StatusCode::OK);

    // check-now / history / stats stay live for session callers.
    let tcp_id = api_key_create(
        &app,
        WRITE_KEY,
        r#"{"name": "dead-tcp", "url": "1.1.1.1:1", "monitor_type": "tcp", "interval_seconds": 60, "timeout_ms": 2000, "expected_status": 200, "failure_threshold": 3}"#,
    )
    .await;
    let (status, body) = post(
        &app,
        &format!("/api/v1/monitors/{tcp_id}/check-now"),
        bearer(owner),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let (status, _) = get(
        &app,
        &format!("/api/v1/monitors/{tcp_id}/history"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let (status, _) = get(
        &app,
        &format!("/api/v1/monitors/{tcp_id}/stats"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK);

    // API-key DELETE still works.
    let (status, _) = delete(
        &app,
        &format!("/api/v1/monitors/{id}"),
        api_key_headers(WRITE_KEY),
    )
    .await;
    assert_eq!(status, StatusCode::NO_CONTENT);
}

#[tokio::test]
async fn cross_tenant_and_unknown_id_session_writes_are_404_not_410() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner_a = insert_user(&pool, "a@example.com").await;
    let owner_b = insert_user(&pool, "b@example.com").await;
    let org_a = insert_org(&pool, "Org A", "org-a").await;
    let org_b = insert_org(&pool, "Org B", "org-b").await;
    insert_membership(&pool, owner_a, org_a, "owner").await;
    insert_membership(&pool, owner_b, org_b, "owner").await;
    insert_api_key(&pool, org_a, WRITE_KEY, r#"["read", "write"]"#).await;
    insert_api_key(&pool, org_b, READ_KEY, r#"["read", "write"]"#).await;

    let id = api_key_create(&app, WRITE_KEY, CREATE_HTTP).await;

    // Org B session owner: 404-first, never 410.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/monitors/{id}"),
        bearer(owner_b),
        r#"{"interval_seconds": 90}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(&app, &format!("/api/v1/monitors/{id}"), bearer(owner_b)).await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Unknown id: also 404.
    let (status, _) = patch(
        &app,
        "/api/v1/monitors/99999",
        bearer(owner_a),
        r#"{"interval_seconds": 90}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(&app, "/api/v1/monitors/99999", bearer(owner_a)).await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // API-key callers are org-scoped too: Org B's key cannot patch A's.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/monitors/{id}"),
        api_key_headers(READ_KEY),
        r#"{"interval_seconds": 90}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Session create in Org B is still 410 (no id to resolve).
    let (status, _) = post(&app, "/api/v1/monitors", bearer(owner_b), CREATE_HTTP).await;
    assert_eq!(status, StatusCode::GONE);
}
