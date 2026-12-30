//! R1 deprecation tests for manual certificate writes: every write
//! handler on `/api/v1/certificates` (create, update, delete,
//! record-check) returns `410 Gone` pointing at the AI copilot for
//! **all** principals — session and API-key alike, because no
//! Terraform/config_as_code consumer of these routes exists. The
//! gate runs after `require_writer` (members get `403`) and, for
//! id-scoped handlers, after the org-owned row fetch (unknown or
//! cross-tenant ids get `404`, never `410`). A `410` must not mutate
//! the row or write an audit row. Reads (list, by-id, expiring,
//! digest) stay live.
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
const WRITE_KEY: &str = "pg_live_test_cert_write_0001";
const READ_KEY: &str = "pg_live_test_cert_read_0002";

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
    monitor_type TEXT NOT NULL DEFAULT 'http',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (org_id, name)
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
    org_id INTEGER NOT NULL,
    actor_user_id INTEGER,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT,
    metadata_json TEXT,
    ip_address TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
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

async fn setup() -> Option<(PgPool, axum::Router)> {
    let pool = per_binary_pool().await?;
    sqlx::raw_sql(SCHEMA).execute(&pool).await.ok()?;
    sqlx::query(
        "TRUNCATE organizations, users, memberships, monitors, api_keys, \
         audit_logs, tracked_certificates RESTART IDENTITY CASCADE",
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

async fn insert_certificate(pool: &PgPool, org_id: i32, hostname: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO tracked_certificates (org_id, hostname, port, warn_days_before) \
         VALUES ($1, $2, 443, 30) RETURNING id",
    )
    .bind(org_id)
    .bind(hostname)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn count(pool: &PgPool, table: &str) -> i64 {
    sqlx::query_scalar(sqlx::AssertSqlSafe(format!("SELECT COUNT(*) FROM {table}")))
        .fetch_one(pool)
        .await
        .unwrap()
}

const CREATE_CERT: &str = r#"{"hostname": "new.example.com", "port": 443, "warn_days_before": 30}"#;

#[tokio::test]
async fn session_and_api_key_writes_all_410_reads_preserved() {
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
    let cert_id = insert_certificate(&pool, org, "existing.example.com").await;

    // Session create -> 410, no row, no audit (gate runs before body
    // parsing, so even a malformed body gets 410).
    let (status, body) = post(&app, "/api/v1/certificates", bearer(owner), CREATE_CERT).await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert!(body.contains("copilot"), "{body}");
    let (status, _) = post(
        &app,
        "/api/v1/certificates",
        bearer(owner),
        r#"{"hostname": 42}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    assert_eq!(count(&pool, "tracked_certificates").await, 1);
    assert_eq!(count(&pool, "audit_logs").await, 0);

    // Member still gets 403 from require_writer before the 410 gate.
    let (status, _) = post(&app, "/api/v1/certificates", bearer(member), CREATE_CERT).await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // Write-scoped API keys get 410 too: no machine consumer exists.
    let (status, _) = post(
        &app,
        "/api/v1/certificates",
        api_key_headers(WRITE_KEY),
        CREATE_CERT,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    assert_eq!(count(&pool, "tracked_certificates").await, 1);

    // Id-scoped session writes -> 410, row untouched, no audit.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/certificates/{cert_id}"),
        bearer(owner),
        r#"{"warn_days_before": 7}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/certificates/{cert_id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    let (status, _) = post(
        &app,
        &format!("/api/v1/certificates/{cert_id}/record-check"),
        bearer(owner),
        r#"{"status": "valid"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    let (warn, checked): (i32, Option<chrono::DateTime<chrono::Utc>>) = sqlx::query_as(
        "SELECT warn_days_before, last_checked_at FROM tracked_certificates WHERE id = $1",
    )
    .bind(cert_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(warn, 30);
    assert!(checked.is_none());
    assert_eq!(count(&pool, "tracked_certificates").await, 1);
    assert_eq!(count(&pool, "audit_logs").await, 0);

    // API-key id-scoped writes are 410 as well.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/certificates/{cert_id}"),
        api_key_headers(WRITE_KEY),
        r#"{"warn_days_before": 7}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);

    // Reads stay live for members, owners, and read-scoped API keys.
    let (status, body) = get(&app, "/api/v1/certificates", bearer(member)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(body.contains("existing.example.com"), "{body}");
    let (status, _) = get(
        &app,
        &format!("/api/v1/certificates/{cert_id}"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let (status, _) = get(&app, "/api/v1/certificates/expiring", bearer(member)).await;
    assert_eq!(status, StatusCode::OK);
    let (status, _) = get(&app, "/api/v1/certificates/digest", bearer(member)).await;
    assert_eq!(status, StatusCode::OK);
    let (status, _) = get(&app, "/api/v1/certificates", api_key_headers(READ_KEY)).await;
    assert_eq!(status, StatusCode::OK);
    let (status, _) = get(
        &app,
        "/api/v1/certificates/digest",
        api_key_headers(READ_KEY),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
}

#[tokio::test]
async fn cross_tenant_and_unknown_ids_404_not_410() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner_a = insert_user(&pool, "owner-a@example.com").await;
    let owner_b = insert_user(&pool, "owner-b@example.com").await;
    let org_a = insert_org(&pool, "Org A", "org-a").await;
    let org_b = insert_org(&pool, "Org B", "org-b").await;
    insert_membership(&pool, owner_a, org_a, "owner").await;
    insert_membership(&pool, owner_b, org_b, "owner").await;
    let cert_id = insert_certificate(&pool, org_a, "a-only.example.com").await;

    // Org B touching Org A's id gets 404 on every id-scoped write.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/certificates/{cert_id}"),
        bearer(owner_b),
        r#"{"warn_days_before": 7}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/certificates/{cert_id}"),
        bearer(owner_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = post(
        &app,
        &format!("/api/v1/certificates/{cert_id}/record-check"),
        bearer(owner_b),
        r#"{"status": "valid"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = get(
        &app,
        &format!("/api/v1/certificates/{cert_id}"),
        bearer(owner_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Unknown ids 404 too, for the owner as well.
    let (status, _) = patch(
        &app,
        "/api/v1/certificates/999999",
        bearer(owner_a),
        r#"{"warn_days_before": 7}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(&app, "/api/v1/certificates/999999", bearer(owner_a)).await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    assert_eq!(count(&pool, "tracked_certificates").await, 1);
    assert_eq!(count(&pool, "audit_logs").await, 0);
}
