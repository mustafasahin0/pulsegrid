//! R1 deprecation tests for manual monitor-dependency writes plus the
//! read-only `/api/v1/monitor-dependencies/suggestions` endpoint.
//!
//! Manual POST/DELETE on `/api/v1/monitors/{id}/dependencies` return
//! `410 Gone` pointing at the AI copilot for **all** principals —
//! session and API-key alike, because no Terraform/config_as_code
//! consumer of these routes exists (same shape as the certificate
//! deprecation). The gate runs after `require_writer` (members get
//! `403`) and after the org-owned monitor fetch (unknown or
//! cross-tenant ids get `404`, never `410`), and before any body
//! parsing or side effects. Reads (per-monitor list, graph) stay live.
//!
//! Suggestions are computed, never stored or auto-applied, from stated
//! signals only: shared host (URL host, or the bare hostname stored
//! for dns-type monitors) and shared service. Correlation over
//! `check_results` is deliberately not a signal.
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
const WRITE_KEY: &str = "pg_live_test_dep_write_0001";
const READ_KEY: &str = "pg_live_test_dep_read_0002";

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
CREATE TABLE IF NOT EXISTS monitor_dependencies (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
    monitor_id INTEGER NOT NULL,
    depends_on_monitor_id INTEGER NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (monitor_id, depends_on_monitor_id)
);
CREATE TABLE IF NOT EXISTS services (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    slug TEXT NOT NULL,
    tier TEXT NOT NULL DEFAULT 'tier2',
    owner_email TEXT,
    repo_url TEXT,
    description TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (org_id, slug)
);
CREATE TABLE IF NOT EXISTS service_monitors (
    id SERIAL PRIMARY KEY,
    service_id INTEGER NOT NULL REFERENCES services(id) ON DELETE CASCADE,
    monitor_id INTEGER NOT NULL REFERENCES monitors(id) ON DELETE CASCADE,
    UNIQUE (service_id, monitor_id)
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
         audit_logs, monitor_dependencies, services, service_monitors \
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

async fn insert_monitor(pool: &PgPool, org_id: i32, name: &str, url: &str) -> i32 {
    insert_monitor_typed(pool, org_id, name, url, "http").await
}

async fn insert_monitor_typed(
    pool: &PgPool,
    org_id: i32,
    name: &str,
    url: &str,
    monitor_type: &str,
) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO monitors (org_id, name, url, monitor_type) \
         VALUES ($1, $2, $3, $4) RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .bind(url)
    .bind(monitor_type)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn insert_dependency(pool: &PgPool, org_id: i32, monitor_id: i32, depends_on_id: i32) {
    sqlx::query(
        "INSERT INTO monitor_dependencies (org_id, monitor_id, depends_on_monitor_id) \
         VALUES ($1, $2, $3)",
    )
    .bind(org_id)
    .bind(monitor_id)
    .bind(depends_on_id)
    .execute(pool)
    .await
    .unwrap();
}

async fn insert_service(pool: &PgPool, org_id: i32, name: &str, slug: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO services (org_id, name, slug) VALUES ($1, $2, $3) RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .bind(slug)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn link_service_monitor(pool: &PgPool, service_id: i32, monitor_id: i32) {
    sqlx::query("INSERT INTO service_monitors (service_id, monitor_id) VALUES ($1, $2)")
        .bind(service_id)
        .bind(monitor_id)
        .execute(pool)
        .await
        .unwrap();
}

async fn count(pool: &PgPool, table: &str) -> i64 {
    sqlx::query_scalar(sqlx::AssertSqlSafe(format!("SELECT COUNT(*) FROM {table}")))
        .fetch_one(pool)
        .await
        .unwrap()
}

#[tokio::test]
async fn manual_dependency_writes_410_all_principals_reads_preserved() {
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
    let api = insert_monitor(&pool, org, "api", "https://api.example.com").await;
    let db = insert_monitor(&pool, org, "db", "https://db.example.com").await;
    insert_dependency(&pool, org, api, db).await;

    // Session create -> 410, no row, no audit. The gate runs before
    // body parsing, so even a malformed body gets 410.
    let (status, body) = post(
        &app,
        &format!("/api/v1/monitors/{api}/dependencies"),
        bearer(owner),
        &format!(r#"{{"depends_on_monitor_id": {db}}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert!(body.contains("copilot"), "{body}");
    let (status, _) = post(
        &app,
        &format!("/api/v1/monitors/{api}/dependencies"),
        bearer(owner),
        r#"{"depends_on_monitor_id": 42}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    assert_eq!(count(&pool, "monitor_dependencies").await, 1);
    assert_eq!(count(&pool, "audit_logs").await, 0);

    // Member still gets 403 from require_writer before the 410 gate.
    let (status, _) = post(
        &app,
        &format!("/api/v1/monitors/{api}/dependencies"),
        bearer(member),
        &format!(r#"{{"depends_on_monitor_id": {db}}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // Write-scoped API keys get 410 too: no machine consumer exists.
    let (status, _) = post(
        &app,
        &format!("/api/v1/monitors/{api}/dependencies"),
        api_key_headers(WRITE_KEY),
        &format!(r#"{{"depends_on_monitor_id": {db}}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    assert_eq!(count(&pool, "monitor_dependencies").await, 1);

    // Delete -> 410 for session and API key; the edge survives.
    let (status, _) = delete(
        &app,
        &format!("/api/v1/monitors/{api}/dependencies?depends_on_monitor_id={db}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/monitors/{api}/dependencies?depends_on_monitor_id={db}"),
        api_key_headers(WRITE_KEY),
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    assert_eq!(count(&pool, "monitor_dependencies").await, 1);
    assert_eq!(count(&pool, "audit_logs").await, 0);

    // Reads stay live for members and read-scoped API keys.
    let (status, body) = get(
        &app,
        &format!("/api/v1/monitors/{api}/dependencies"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(body.contains("db"), "{body}");
    let (status, body) = get(&app, "/api/v1/monitor-dependencies/graph", bearer(member)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(body.contains("api"), "{body}");
    let (status, _) = get(
        &app,
        "/api/v1/monitor-dependencies/graph",
        api_key_headers(READ_KEY),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let (status, _) = get(
        &app,
        &format!("/api/v1/monitors/{api}/dependencies"),
        api_key_headers(READ_KEY),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
}

#[tokio::test]
async fn cross_tenant_and_unknown_monitor_404_not_410() {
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
    let api_a = insert_monitor(&pool, org_a, "api", "https://api.example.com").await;
    let db_a = insert_monitor(&pool, org_a, "db", "https://db.example.com").await;

    // Org B touching Org A's monitor gets 404 on both writes.
    let (status, _) = post(
        &app,
        &format!("/api/v1/monitors/{api_a}/dependencies"),
        bearer(owner_b),
        &format!(r#"{{"depends_on_monitor_id": {db_a}}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/monitors/{api_a}/dependencies?depends_on_monitor_id={db_a}"),
        bearer(owner_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Unknown monitor ids 404 too, for the owner as well.
    let (status, _) = post(
        &app,
        "/api/v1/monitors/999999/dependencies",
        bearer(owner_a),
        r#"{"depends_on_monitor_id": 1}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(
        &app,
        "/api/v1/monitors/999999/dependencies?depends_on_monitor_id=1",
        bearer(owner_a),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    assert_eq!(count(&pool, "monitor_dependencies").await, 0);
    assert_eq!(count(&pool, "audit_logs").await, 0);
}

#[tokio::test]
async fn suggestions_shared_host_and_shared_service() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "owner@example.com").await;
    let org = insert_org(&pool, "Suggestion Org", "suggestion-org").await;
    insert_membership(&pool, owner, org, "owner").await;
    // Same host, different paths: shared_host.
    let api = insert_monitor(&pool, org, "api", "https://example.com/api").await;
    let db = insert_monitor(&pool, org, "db", "https://example.com/db").await;
    // Same service but distinct hosts: shared_service.
    let web = insert_monitor(&pool, org, "web", "https://web.example.com").await;
    let worker = insert_monitor(&pool, org, "worker", "https://worker.example.com").await;
    let solo = insert_monitor(&pool, org, "solo", "https://solo.example.com").await;
    let checkout = insert_service(&pool, org, "Checkout", "checkout").await;
    link_service_monitor(&pool, checkout, web).await;
    link_service_monitor(&pool, checkout, worker).await;

    let (status, body) = get(
        &app,
        "/api/v1/monitor-dependencies/suggestions",
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let suggestions: Vec<serde_json::Value> = serde_json::from_str(&body).unwrap();
    // Ordered pairs only: api<->db (shared_host x2), web<->worker
    // (shared_service x2). `solo` shares nothing.
    assert_eq!(suggestions.len(), 4, "{body}");
    let pair = |s: &serde_json::Value| {
        (
            s["monitor_id"].as_i64().unwrap(),
            s["depends_on_monitor_id"].as_i64().unwrap(),
        )
    };
    assert_eq!(pair(&suggestions[0]), (api as i64, db as i64));
    assert_eq!(suggestions[0]["signal"], "shared_host");
    assert_eq!(suggestions[0]["shared_value"], "example.com");
    assert_eq!(pair(&suggestions[1]), (db as i64, api as i64));
    assert_eq!(suggestions[1]["signal"], "shared_host");
    assert_eq!(pair(&suggestions[2]), (web as i64, worker as i64));
    assert_eq!(suggestions[2]["signal"], "shared_service");
    assert_eq!(suggestions[2]["shared_value"], "Checkout");
    assert_eq!(pair(&suggestions[3]), (worker as i64, web as i64));
    assert!(suggestions.iter().all(|s| s["monitor_id"] != solo as i64));
    // Suggestions never write: no edges, no audit rows.
    assert_eq!(count(&pool, "monitor_dependencies").await, 0);
    assert_eq!(count(&pool, "audit_logs").await, 0);

    // An existing edge suppresses the same-direction suggestion only.
    insert_dependency(&pool, org, api, db).await;
    let (status, body) = get(
        &app,
        "/api/v1/monitor-dependencies/suggestions",
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let suggestions: Vec<serde_json::Value> = serde_json::from_str(&body).unwrap();
    assert_eq!(suggestions.len(), 3, "{body}");
    assert!(suggestions
        .iter()
        .any(|s| pair(s) == (db as i64, api as i64)));
}

#[tokio::test]
async fn suggestions_dns_bare_hostname_and_inactive_excluded() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "owner@example.com").await;
    let org = insert_org(&pool, "Dns Org", "dns-org").await;
    insert_membership(&pool, owner, org, "owner").await;
    // dns-type monitors store a bare hostname (uppercase here).
    let dns = insert_monitor_typed(&pool, org, "dns-api", "Example.COM", "dns").await;
    let http = insert_monitor(&pool, org, "http-api", "https://example.com/api").await;
    // Inactive monitors are excluded even when they share a host.
    let inactive = insert_monitor(&pool, org, "inactive-api", "https://example.com/inactive").await;
    sqlx::query("UPDATE monitors SET is_active = false WHERE id = $1")
        .bind(inactive)
        .execute(&pool)
        .await
        .unwrap();

    let (status, body) = get(
        &app,
        "/api/v1/monitor-dependencies/suggestions",
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let suggestions: Vec<serde_json::Value> = serde_json::from_str(&body).unwrap();
    assert_eq!(suggestions.len(), 2, "{body}");
    assert_eq!(suggestions[0]["signal"], "shared_host");
    assert_eq!(suggestions[0]["shared_value"], "example.com");
    let ids: Vec<i64> = suggestions
        .iter()
        .flat_map(|s| {
            [
                s["monitor_id"].as_i64().unwrap(),
                s["depends_on_monitor_id"].as_i64().unwrap(),
            ]
        })
        .collect();
    assert!(ids.contains(&(dns as i64)) && ids.contains(&(http as i64)));
    assert!(!ids.contains(&(inactive as i64)));
}

#[tokio::test]
async fn suggestions_org_isolated_and_member_readable() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner_a = insert_user(&pool, "owner-a@example.com").await;
    let member_a = insert_user(&pool, "member-a@example.com").await;
    let owner_b = insert_user(&pool, "owner-b@example.com").await;
    let org_a = insert_org(&pool, "Org A", "org-a").await;
    let org_b = insert_org(&pool, "Org B", "org-b").await;
    insert_membership(&pool, owner_a, org_a, "owner").await;
    insert_membership(&pool, member_a, org_a, "member").await;
    insert_membership(&pool, owner_b, org_b, "owner").await;
    // Both orgs have monitors on the same host; each sees only its own.
    insert_monitor(&pool, org_a, "api", "https://shared.example.com").await;
    insert_monitor(&pool, org_a, "db", "https://shared.example.com").await;
    insert_monitor(&pool, org_b, "api", "https://shared.example.com").await;
    insert_monitor(&pool, org_b, "db", "https://shared.example.com").await;

    let (status, body) = get(
        &app,
        "/api/v1/monitor-dependencies/suggestions",
        bearer(owner_a),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let suggestions: Vec<serde_json::Value> = serde_json::from_str(&body).unwrap();
    assert_eq!(suggestions.len(), 2, "{body}");
    assert!(suggestions.iter().all(|s| {
        s["monitor_name"].as_str() == Some("api") || s["monitor_name"].as_str() == Some("db")
    }));

    // Members may read suggestions (read-only endpoint).
    let (status, _) = get(
        &app,
        "/api/v1/monitor-dependencies/suggestions",
        bearer(member_a),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
}
