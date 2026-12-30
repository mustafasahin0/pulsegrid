//! R1 deprecation tests for manual monitor-revision restore: session
//! (UI) `POST /api/v1/monitors/{id}/revisions/{revision_id}/restore`
//! returns `410 Gone` pointing at the AI copilot, while API-key
//! (machine, write-scoped) callers — the Terraform path — keep
//! restoring through the same handler. Revision list/get/diff reads
//! stay live. Id-scoped session restores resolve the org-owned
//! monitor and revision first, so a cross-tenant or unknown id is
//! `404`, not `410`, and members still get `403` from
//! `require_writer`. A `410` must not mutate the row, record a
//! revision, or write an audit row.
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
        "TRUNCATE organizations, users, memberships, monitors, monitor_revisions, \
         monitor_groups, monitor_dependencies, check_results, probe_agents, api_keys, \
         audit_logs RESTART IDENTITY CASCADE",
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

// Session-authenticated manual writes return 410 (M7 R0/R1), so
// HTTP monitor writes in this suite go through a write-scoped API
// key — the machine path Terraform uses.
async fn create_monitor(app: &axum::Router, raw_key: &str, body: &str) -> serde_json::Value {
    let (status, body) = post(app, "/api/v1/monitors", api_key_headers(raw_key), body).await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    serde_json::from_str(&body).unwrap()
}

async fn revision_count(pool: &PgPool, monitor_id: i64) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM monitor_revisions WHERE monitor_id = $1")
        .bind(monitor_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn audit_count(pool: &PgPool) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM audit_logs")
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn monitor_row(pool: &PgPool, monitor_id: i64) -> (String, i32) {
    sqlx::query_as::<_, (String, i32)>("SELECT url, interval_seconds FROM monitors WHERE id = $1")
        .bind(monitor_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn first_revision_id(app: &axum::Router, owner: i32, monitor_id: i64) -> i64 {
    let (status, body) = get(
        app,
        &format!("/api/v1/monitors/{monitor_id}/revisions"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let revisions: Vec<serde_json::Value> = serde_json::from_str(&body).unwrap();
    revisions
        .iter()
        .find(|r| r["version"] == serde_json::json!(1))
        .map(|r| r["id"].as_i64().unwrap())
        .expect("v1 revision present")
}

#[tokio::test]
async fn session_restore_410_api_key_restore_live_and_reads_preserved() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "owner@example.com").await;
    let member = insert_user(&pool, "member@example.com").await;
    let org = insert_org(&pool, "Restore Deprecation Org", "restore-deprecation-org").await;
    insert_membership(&pool, owner, org, "owner").await;
    insert_membership(&pool, member, org, "member").await;
    insert_api_key(&pool, org, WRITE_KEY, r#"["read", "write"]"#).await;

    let created = create_monitor(&app, WRITE_KEY, CREATE_HTTP).await;
    let id = created["id"].as_i64().unwrap();
    let (status, _) = patch(
        &app,
        &format!("/api/v1/monitors/{id}"),
        api_key_headers(WRITE_KEY),
        r#"{"url": "https://other.example.com", "interval_seconds": 300}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let v1_id = first_revision_id(&app, owner, id).await;
    assert_eq!(revision_count(&pool, id).await, 2);
    let audits_before = audit_count(&pool).await;

    // Session writer restore -> 410, pointing at the copilot, with
    // no mutation, revision, or audit row.
    let (status, body) = post(
        &app,
        &format!("/api/v1/monitors/{id}/revisions/{v1_id}/restore"),
        bearer(owner),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert!(
        body.contains("deprecated"),
        "410 should explain deprecation: {body}"
    );
    assert_eq!(
        monitor_row(&pool, id).await,
        ("https://other.example.com".to_string(), 300)
    );
    assert_eq!(revision_count(&pool, id).await, 2);
    assert_eq!(audit_count(&pool).await, audits_before);

    // Member still gets 403 from require_writer before the 410 gate.
    let (status, _) = post(
        &app,
        &format!("/api/v1/monitors/{id}/revisions/{v1_id}/restore"),
        bearer(member),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // Write-scoped API key restores normally (the Terraform path).
    let (status, body) = post(
        &app,
        &format!("/api/v1/monitors/{id}/revisions/{v1_id}/restore"),
        api_key_headers(WRITE_KEY),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let restored: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(restored["url"], serde_json::json!("https://example.com"));
    assert_eq!(restored["interval_seconds"], serde_json::json!(60));
    assert_eq!(revision_count(&pool, id).await, 3);

    // Reads stay live for session callers after the restore.
    let (status, body) = get(
        &app,
        &format!("/api/v1/monitors/{id}/revisions"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let revisions: Vec<serde_json::Value> = serde_json::from_str(&body).unwrap();
    assert_eq!(revisions.len(), 3);
    assert!(
        revisions[0]["change_summary"]
            .as_str()
            .is_some_and(|summary| summary.contains("Restored from v1")),
        "expected restore summary, got: {body}"
    );
    let (status, _) = get(
        &app,
        &format!("/api/v1/monitors/{id}/revisions/{v1_id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let (status, _) = get(
        &app,
        &format!("/api/v1/monitors/{id}/revisions/diff?from=1&to=2"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
}

#[tokio::test]
async fn cross_tenant_and_unknown_restore_targets_are_404() {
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

    let created = create_monitor(&app, WRITE_KEY, CREATE_HTTP).await;
    let id = created["id"].as_i64().unwrap();
    let v1_id = first_revision_id(&app, owner_a, id).await;
    let audits_before = audit_count(&pool).await;

    // Cross-tenant session restore -> 404 (existence not leaked via
    // a 410 ordering difference).
    let (status, _) = post(
        &app,
        &format!("/api/v1/monitors/{id}/revisions/{v1_id}/restore"),
        bearer(owner_b),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Unknown revision on an owned monitor -> 404.
    let (status, _) = post(
        &app,
        &format!("/api/v1/monitors/{id}/revisions/999999/restore"),
        bearer(owner_a),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Unknown monitor -> 404.
    let (status, _) = post(
        &app,
        "/api/v1/monitors/999999/revisions/1/restore",
        bearer(owner_a),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    assert_eq!(audit_count(&pool).await, audits_before);
    assert_eq!(revision_count(&pool, id).await, 1);
}
