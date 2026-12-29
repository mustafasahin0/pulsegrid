//! R0/R1 deprecation tests for manual maintenance-window writes:
//! session (UI) POST/PATCH/DELETE on `/api/v1/maintenance-windows`
//! return `410 Gone` pointing at the AI copilot, while API-key
//! (machine, write-scoped) callers — the Terraform path — keep full
//! write access through the same handlers. List, notices, occurrence
//! preview, and calendar reads stay live. Id-scoped session writes
//! resolve the org-owned window first, so a cross-tenant or unknown
//! id is `404`, not `410`, and members still get `403` from
//! `require_writer`. A `410` must not mutate the row or write an
//! audit row.
//!
//! Postgres-gated: tests no-op unless `TEST_DATABASE_URL` is set,
//! using a per-binary isolated database (see `per_binary_pool`).

use std::net::SocketAddr;
use std::sync::Arc;

use axum::body::Body;
use axum::extract::ConnectInfo;
use axum::http::{header, Method, Request, StatusCode};
use chrono::{Duration, SecondsFormat, Utc};
use pulsegrid_rust::app::build_router;
use pulsegrid_rust::config::Config;
use pulsegrid_rust::core::security::{create_token, hash_token};
use pulsegrid_rust::state::AppState;
use sqlx::PgPool;
use tokio::sync::Mutex;
use tower::ServiceExt;

const SECRET: &str = "integration-test-secret-at-least-32-chars-long";
const WRITE_KEY: &str = "pg_live_test_mw_write_0001";
const READ_KEY: &str = "pg_live_test_mw_read_0002";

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
    timeout_ms INTEGER NOT NULL DEFAULT 10000,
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
    ssl_expiry_warn_days INTEGER NOT NULL DEFAULT 14,
    escalation_policy_id INTEGER,
    probe_agent_id INTEGER,
    regions_json TEXT NOT NULL DEFAULT '[\"us-east\"]',
    failure_threshold INTEGER NOT NULL DEFAULT 1,
    group_id INTEGER,
    tags TEXT NOT NULL DEFAULT '[]',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_status TEXT,
    last_latency_ms INTEGER,
    last_checked_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (org_id, name)
);
CREATE TABLE IF NOT EXISTS maintenance_windows (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    monitor_id INTEGER,
    title TEXT NOT NULL,
    starts_at TIMESTAMPTZ NOT NULL,
    ends_at TIMESTAMPTZ NOT NULL,
    created_by INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    recurrence TEXT NOT NULL DEFAULT 'none',
    recurrence_interval INTEGER NOT NULL DEFAULT 1,
    recurrence_days TEXT,
    recurrence_until TIMESTAMPTZ,
    parent_id INTEGER,
    is_public BOOLEAN NOT NULL DEFAULT TRUE,
    notify_subscribers BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (parent_id, starts_at)
);
CREATE TABLE IF NOT EXISTS maintenance_notices (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    window_id INTEGER NOT NULL,
    kind TEXT NOT NULL,
    scheduled_for TIMESTAMPTZ NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    sent_at TIMESTAMPTZ,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (window_id, kind)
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
        "TRUNCATE organizations, users, memberships, monitors, \
         maintenance_windows, maintenance_notices, api_keys, audit_logs \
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

fn rfc3339(ts: chrono::DateTime<Utc>) -> String {
    ts.to_rfc3339_opts(SecondsFormat::Secs, true)
}

fn one_off_body(title: &str, start: chrono::DateTime<Utc>) -> String {
    format!(
        r#"{{"title": "{title}", "starts_at": "{}", "ends_at": "{}"}}"#,
        rfc3339(start),
        rfc3339(start + Duration::hours(2))
    )
}

fn daily_body(start: chrono::DateTime<Utc>, until: chrono::DateTime<Utc>) -> String {
    format!(
        r#"{{"title": "daily series", "starts_at": "{}", "ends_at": "{}", "recurrence": "daily", "recurrence_until": "{}", "notify_subscribers": true}}"#,
        rfc3339(start),
        rfc3339(start + Duration::hours(2)),
        rfc3339(until)
    )
}

async fn api_key_create(app: &axum::Router, raw_key: &str, body: &str) -> i64 {
    let (status, body) = post(
        app,
        "/api/v1/maintenance-windows",
        api_key_headers(raw_key),
        body,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    serde_json::from_str::<serde_json::Value>(&body).unwrap()["id"]
        .as_i64()
        .unwrap()
}

async fn count(pool: &PgPool, table: &str) -> i64 {
    sqlx::query_scalar(sqlx::AssertSqlSafe(format!("SELECT COUNT(*) FROM {table}")))
        .fetch_one(pool)
        .await
        .unwrap()
}

#[tokio::test]
async fn session_writes_410_api_key_writes_live_reads_preserved() {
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

    let now = Utc::now();
    let create_body = one_off_body("one-off", now + Duration::days(3));

    // Session create -> 410, no row, no audit (even with an invalid
    // body: the gate runs before body parsing).
    let (status, body) = post(
        &app,
        "/api/v1/maintenance-windows",
        bearer(owner),
        &create_body,
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    let (status, _) = post(
        &app,
        "/api/v1/maintenance-windows",
        bearer(owner),
        r#"{"title": 42}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    assert_eq!(count(&pool, "maintenance_windows").await, 0);
    assert_eq!(count(&pool, "audit_logs").await, 0);

    // Member still gets 403 from require_writer before the 410 gate.
    let (status, _) = post(
        &app,
        "/api/v1/maintenance-windows",
        bearer(member),
        &create_body,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // A read-only API key cannot write either (scope, not deprecation).
    let (status, _) = post(
        &app,
        "/api/v1/maintenance-windows",
        api_key_headers(READ_KEY),
        &create_body,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // Write-scoped API key creates normally (the Terraform path),
    // including a recurring series with subscriber notices planned.
    let one_off_id = api_key_create(&app, WRITE_KEY, &create_body).await;
    let template_id = api_key_create(
        &app,
        WRITE_KEY,
        &daily_body(now + Duration::days(2), now + Duration::days(6)),
    )
    .await;
    assert!(count(&pool, "maintenance_windows").await > 2);
    assert_eq!(count(&pool, "audit_logs").await, 2);
    assert!(count(&pool, "maintenance_notices").await >= 1);

    // Session PATCH -> 410; row and audit log untouched.
    let audits_before = count(&pool, "audit_logs").await;
    let (status, body) = patch(
        &app,
        &format!("/api/v1/maintenance-windows/{one_off_id}"),
        bearer(owner),
        r#"{"title": "renamed"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    let title: String = sqlx::query_scalar("SELECT title FROM maintenance_windows WHERE id = $1")
        .bind(one_off_id as i32)
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(title, "one-off");
    assert_eq!(count(&pool, "audit_logs").await, audits_before);

    // API-key PATCH still works, including validation (ends before
    // starts -> 422).
    let (status, body) = patch(
        &app,
        &format!("/api/v1/maintenance-windows/{one_off_id}"),
        api_key_headers(WRITE_KEY),
        r#"{"title": "renamed"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["title"],
        "renamed"
    );
    let (status, _) = patch(
        &app,
        &format!("/api/v1/maintenance-windows/{one_off_id}"),
        api_key_headers(WRITE_KEY),
        &format!(
            r#"{{"starts_at": "{}", "ends_at": "{}"}}"#,
            rfc3339(now + Duration::days(4)),
            rfc3339(now + Duration::days(3))
        ),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);

    // Session DELETE -> 410; row survives.
    let (status, _) = delete(
        &app,
        &format!("/api/v1/maintenance-windows/{one_off_id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/maintenance-windows/{template_id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    assert!(count(&pool, "maintenance_windows").await > 2);

    // Reads stay live for session callers: list, notices, preview,
    // calendar.
    let (status, body) = get(&app, "/api/v1/maintenance-windows", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body)
            .unwrap()
            .as_array()
            .unwrap()
            .len(),
        2
    );
    let (status, body) = get(
        &app,
        &format!("/api/v1/maintenance-windows/notices?window_id={template_id}"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(!serde_json::from_str::<serde_json::Value>(&body)
        .unwrap()
        .as_array()
        .unwrap()
        .is_empty());
    let (status, body) = get(
        &app,
        &format!(
            "/api/v1/maintenance-windows/{template_id}/occurrences?until={}",
            rfc3339(now + Duration::days(8))
        ),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(
        serde_json::from_str::<serde_json::Value>(&body)
            .unwrap()
            .as_array()
            .unwrap()
            .len()
            >= 4
    );
    let (status, body) = get(
        &app,
        &format!(
            "/api/v1/maintenance-windows/calendar?start={}&end={}",
            rfc3339(now - Duration::hours(1)),
            rfc3339(now + Duration::days(10))
        ),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(
        serde_json::from_str::<serde_json::Value>(&body)
            .unwrap()
            .as_array()
            .unwrap()
            .iter()
            .any(|e| e["title"] == "renamed"),
        "{body}"
    );

    // API-key DELETE still works.
    let (status, _) = delete(
        &app,
        &format!("/api/v1/maintenance-windows/{one_off_id}"),
        api_key_headers(WRITE_KEY),
    )
    .await;
    assert_eq!(status, StatusCode::NO_CONTENT);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/maintenance-windows/{template_id}"),
        api_key_headers(WRITE_KEY),
    )
    .await;
    assert_eq!(status, StatusCode::NO_CONTENT);
    assert_eq!(count(&pool, "maintenance_windows").await, 0);
    assert_eq!(count(&pool, "maintenance_notices").await, 0);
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

    let now = Utc::now();
    let id = api_key_create(
        &app,
        WRITE_KEY,
        &one_off_body("org-a window", now + Duration::days(3)),
    )
    .await;

    // Org B session owner: 404-first, never 410.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/maintenance-windows/{id}"),
        bearer(owner_b),
        r#"{"title": "stolen"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/maintenance-windows/{id}"),
        bearer(owner_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Unknown id: also 404.
    let (status, _) = patch(
        &app,
        "/api/v1/maintenance-windows/99999",
        bearer(owner_a),
        r#"{"title": "ghost"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(&app, "/api/v1/maintenance-windows/99999", bearer(owner_a)).await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // API-key callers are org-scoped too: Org B's key cannot patch A's.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/maintenance-windows/{id}"),
        api_key_headers(READ_KEY),
        r#"{"title": "stolen"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Session create in Org B is still 410 (no id to resolve).
    let (status, _) = post(
        &app,
        "/api/v1/maintenance-windows",
        bearer(owner_b),
        &one_off_body("org-b window", now + Duration::days(3)),
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
}
