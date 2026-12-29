//! Integration tests for the Phase 3b routers: heartbeats (CRUD, token
//! masking, public ping, incident auto-resolution, body cap, fail-open
//! rate limiting), certificates (CRUD, expiring ordering, record-check
//! status derivation), external dependencies (summary, status events),
//! and services (slug rules, graph health/impact, monitor links,
//! dependency cycle/duplicate guards), plus org isolation throughout.

use std::sync::Arc;
use tokio::sync::Mutex;

use std::net::SocketAddr;

use axum::body::Body;
use axum::extract::ConnectInfo;
use axum::http::{header, Method, Request, StatusCode};
use pulsegrid_rust::app::build_router;
use pulsegrid_rust::config::Config;
use pulsegrid_rust::core::security::{create_token, hash_token};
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
CREATE TABLE IF NOT EXISTS heartbeats (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    token TEXT NOT NULL UNIQUE,
    expected_interval_seconds INTEGER NOT NULL DEFAULT 3600,
    grace_seconds INTEGER NOT NULL DEFAULT 60,
    status TEXT NOT NULL DEFAULT 'pending',
    last_ping_at TIMESTAMPTZ,
    last_ping_ip TEXT,
    last_payload TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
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
CREATE TABLE IF NOT EXISTS incidents (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    monitor_id INTEGER,
    heartbeat_id INTEGER,
    title TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'major',
    status TEXT NOT NULL DEFAULT 'investigating',
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS incident_updates (
    id SERIAL PRIMARY KEY,
    incident_id INTEGER NOT NULL,
    message TEXT NOT NULL,
    is_public BOOLEAN NOT NULL DEFAULT TRUE,
    status TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS tracked_certificates (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    hostname TEXT NOT NULL,
    port INTEGER NOT NULL DEFAULT 443,
    issuer TEXT,
    subject TEXT,
    expires_at TIMESTAMPTZ,
    warn_days_before INTEGER NOT NULL DEFAULT 30,
    status TEXT NOT NULL DEFAULT 'valid',
    last_checked_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS external_dependencies (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    provider TEXT NOT NULL DEFAULT 'custom',
    status_url TEXT,
    current_status TEXT NOT NULL DEFAULT 'operational',
    last_checked_at TIMESTAMPTZ,
    last_note TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS external_dependency_events (
    id SERIAL PRIMARY KEY,
    dependency_id INTEGER NOT NULL,
    previous_status TEXT NOT NULL,
    new_status TEXT NOT NULL,
    note TEXT,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS monitors (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_status TEXT,
    last_checked_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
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
CREATE TABLE IF NOT EXISTS service_dependencies (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    service_id INTEGER NOT NULL REFERENCES services(id) ON DELETE CASCADE,
    depends_on_service_id INTEGER NOT NULL REFERENCES services(id) ON DELETE CASCADE,
    relationship_type TEXT NOT NULL DEFAULT 'hard',
    UNIQUE (service_id, depends_on_service_id)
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
        "TRUNCATE organizations, users, memberships, audit_logs, heartbeats, api_keys, \
         incidents, incident_updates, tracked_certificates, external_dependencies, \
         external_dependency_events, monitors, services, service_monitors, \
         service_dependencies RESTART IDENTITY CASCADE",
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

fn api_key_headers(raw_key: &str) -> Vec<(&'static str, String)> {
    vec![("X-API-Key", raw_key.to_string())]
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

/// Seed a heartbeat row directly: session POST is deprecated (410,
/// covered by `heartbeats_deprecation.rs`), so ping/read fixtures go
/// straight to the table with a known token.
async fn seed_heartbeat(pool: &PgPool, org_id: i32, name: &str) -> (i32, String) {
    let token = format!("seed-token-{name}");
    let id: i32 = sqlx::query_scalar(
        "INSERT INTO heartbeats (org_id, name, token) VALUES ($1, $2, $3) RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .bind(&token)
    .fetch_one(pool)
    .await
    .unwrap();
    (id, token)
}

async fn insert_monitor(
    pool: &PgPool,
    org_id: i32,
    name: &str,
    url: &str,
    last_status: Option<&str>,
) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO monitors (org_id, name, url, last_status) VALUES ($1, $2, $3, $4) \
         RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .bind(url)
    .bind(last_status)
    .fetch_one(pool)
    .await
    .unwrap()
}

#[tokio::test]
async fn heartbeat_crud_masks_token_for_members() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "hb-owner@example.com").await;
    let member = insert_user(&pool, "hb-member@example.com").await;
    let org = insert_org(&pool, "Heartbeat Org", "heartbeat-org").await;
    insert_membership(&pool, owner, org, "owner").await;
    insert_membership(&pool, member, org, "member").await;
    const WRITE_KEY: &str = "pg_live_phase3b_write_0001";
    insert_api_key(&pool, org, WRITE_KEY, r#"["read", "write"]"#).await;

    // Members still get 403 (require_writer runs before the 410 gate);
    // session writes are deprecated (410, covered in depth by
    // heartbeats_deprecation.rs); API-key create returns the freshly
    // minted token (capture moment).
    let (status, _) = post(
        &app,
        "/api/v1/heartbeats",
        bearer(member),
        r#"{"name": "nightly"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = post(
        &app,
        "/api/v1/heartbeats",
        bearer(owner),
        r#"{"name": "nightly"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    let (status, body) = post(
        &app,
        "/api/v1/heartbeats",
        api_key_headers(WRITE_KEY),
        r#"{"name": "nightly"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let created: serde_json::Value = serde_json::from_str(&body).unwrap();
    let id = created["id"].as_i64().unwrap();
    let token = created["token"].as_str().unwrap().to_string();
    assert!(!token.is_empty());
    assert_eq!(created["status"], serde_json::json!("pending"));
    assert_eq!(
        created["expected_interval_seconds"],
        serde_json::json!(3600)
    );
    assert_eq!(created["grace_seconds"], serde_json::json!(60));

    // Members see the masked token; human writers see the real one.
    let (status, body) = get(&app, "/api/v1/heartbeats", bearer(member)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let member_view: Vec<serde_json::Value> = serde_json::from_str(&body).unwrap();
    assert_eq!(member_view.len(), 1);
    assert_eq!(member_view[0]["token"], serde_json::json!("********"));
    let (status, body) = get(&app, "/api/v1/heartbeats", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let owner_view: Vec<serde_json::Value> = serde_json::from_str(&body).unwrap();
    assert_eq!(owner_view[0]["token"], serde_json::json!(token));

    // Session PATCH is 410 (even for an invalid body: gate precedes
    // parsing); member PATCH is 403; API-key PATCH validates (null 422)
    // and applies.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/heartbeats/{id}"),
        bearer(owner),
        r#"{"name": null}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/heartbeats/{id}"),
        bearer(member),
        r#"{"grace_seconds": 120}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/heartbeats/{id}"),
        api_key_headers(WRITE_KEY),
        r#"{"name": null}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
    let (status, body) = patch(
        &app,
        &format!("/api/v1/heartbeats/{id}"),
        api_key_headers(WRITE_KEY),
        r#"{"grace_seconds": 120}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["grace_seconds"],
        serde_json::json!(120)
    );

    // Session DELETE is 410 and the row survives; API-key DELETE works.
    let (status, _) = delete(&app, &format!("/api/v1/heartbeats/{id}"), bearer(owner)).await;
    assert_eq!(status, StatusCode::GONE);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/heartbeats/{id}"),
        api_key_headers(WRITE_KEY),
    )
    .await;
    assert_eq!(status, StatusCode::NO_CONTENT);
    let (status, body) = get(&app, "/api/v1/heartbeats", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<Vec<serde_json::Value>>(&body)
            .unwrap()
            .len(),
        0
    );
}

#[tokio::test]
async fn heartbeat_ping_get_post_payload_and_caps() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "ping-owner@example.com").await;
    let org = insert_org(&pool, "Ping Org", "ping-org").await;
    insert_membership(&pool, owner, org, "owner").await;
    let (_id, token) = seed_heartbeat(&pool, org, "backup-job").await;

    // Unknown token -> 404.
    let (status, _) = get(&app, "/api/v1/ping/does-not-exist", vec![]).await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // GET ping flips status to up and records last_ping_ip.
    let (status, body) = get(&app, &format!("/api/v1/ping/{token}"), vec![]).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let ping: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(ping["status"], serde_json::json!("ok"));
    assert_eq!(ping["name"], serde_json::json!("backup-job"));
    let row: (String, Option<String>, Option<String>) = sqlx::query_as(
        "SELECT status, last_ping_ip, last_payload FROM heartbeats WHERE token = $1",
    )
    .bind(&token)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(row.0, "up");
    assert_eq!(row.1.as_deref(), Some("127.0.0.1"));
    assert_eq!(row.2, None);

    // POST ping stores the payload, truncated to 2000 chars.
    let long_body = "x".repeat(2500);
    let (status, _) = post(&app, &format!("/api/v1/ping/{token}"), vec![], &long_body).await;
    assert_eq!(status, StatusCode::OK);
    let stored: Option<String> =
        sqlx::query_scalar("SELECT last_payload FROM heartbeats WHERE token = $1")
            .bind(&token)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(stored.as_ref().map(String::len), Some(2000));

    // GET ping leaves the stored payload untouched.
    let (status, _) = get(&app, &format!("/api/v1/ping/{token}"), vec![]).await;
    assert_eq!(status, StatusCode::OK);
    let stored_again: Option<String> =
        sqlx::query_scalar("SELECT last_payload FROM heartbeats WHERE token = $1")
            .bind(&token)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(stored, stored_again);

    // Body over the 16 KiB cap -> 413 and no mutation.
    let oversized = "y".repeat(1 << 14 | 1);
    let (status, _) = post(&app, &format!("/api/v1/ping/{token}"), vec![], &oversized).await;
    assert_eq!(status, StatusCode::PAYLOAD_TOO_LARGE);
    let stored_after: Option<String> =
        sqlx::query_scalar("SELECT last_payload FROM heartbeats WHERE token = $1")
            .bind(&token)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(stored, stored_after);

    // Inactive heartbeat -> 404.
    sqlx::query("UPDATE heartbeats SET is_active = FALSE WHERE token = $1")
        .bind(&token)
        .execute(&pool)
        .await
        .unwrap();
    let (status, _) = get(&app, &format!("/api/v1/ping/{token}"), vec![]).await;
    assert_eq!(status, StatusCode::NOT_FOUND);
}

#[tokio::test]
async fn heartbeat_ping_resolves_open_incidents() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "ping-inc-owner@example.com").await;
    let org = insert_org(&pool, "Ping Incident Org", "ping-incident-org").await;
    insert_membership(&pool, owner, org, "owner").await;
    let (heartbeat_id, token) = seed_heartbeat(&pool, org, "cron").await;

    sqlx::query_scalar::<_, i32>(
        "INSERT INTO incidents (org_id, heartbeat_id, title, severity, status) \
         VALUES ($1, $2, 'Heartbeat missed', 'major', 'investigating') RETURNING id",
    )
    .bind(org)
    .bind(heartbeat_id)
    .fetch_one(&pool)
    .await
    .unwrap();

    let (status, _) = get(&app, &format!("/api/v1/ping/{token}"), vec![]).await;
    assert_eq!(status, StatusCode::OK);
    let (status_val, resolved_at): (String, Option<chrono::DateTime<chrono::Utc>>) =
        sqlx::query_as("SELECT status, resolved_at FROM incidents WHERE heartbeat_id = $1")
            .bind(heartbeat_id)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(status_val, "resolved");
    assert!(resolved_at.is_some());
    let updates: Vec<(String, String)> =
        sqlx::query_as("SELECT message, status FROM incident_updates WHERE incident_id = $1")
            .bind(
                sqlx::query_scalar::<_, i32>("SELECT id FROM incidents WHERE heartbeat_id = $1")
                    .bind(heartbeat_id)
                    .fetch_one(&pool)
                    .await
                    .unwrap(),
            )
            .fetch_all(&pool)
            .await
            .unwrap();
    assert_eq!(updates.len(), 1);
    assert_eq!(updates[0].1, "resolved");
    assert!(updates[0].0.contains("Check-in received"));
}

#[tokio::test]
async fn heartbeat_ping_fails_open_without_redis() {
    // With no REDIS_URL configured the limiter fails open, exactly like
    // Python: pings well above the default 120/minute token limit still
    // succeed. Denial requires a live Redis and is covered by the
    // fail-open contract of `RedisRateLimiter::check_with_limit`.
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "ping-failopen-owner@example.com").await;
    let org = insert_org(&pool, "Ping Failopen Org", "ping-failopen-org").await;
    insert_membership(&pool, owner, org, "owner").await;
    let (_id, token) = seed_heartbeat(&pool, org, "frequent").await;
    for _ in 0..130 {
        let (status, _) = get(&app, &format!("/api/v1/ping/{token}"), vec![]).await;
        assert_eq!(status, StatusCode::OK);
    }
}

#[tokio::test]
async fn heartbeat_cross_tenant_isolation() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner_a = insert_user(&pool, "hb-a@example.com").await;
    let owner_b = insert_user(&pool, "hb-b@example.com").await;
    let org_a = insert_org(&pool, "HB Org A", "hb-org-a").await;
    let org_b = insert_org(&pool, "HB Org B", "hb-org-b").await;
    insert_membership(&pool, owner_a, org_a, "owner").await;
    insert_membership(&pool, owner_b, org_b, "owner").await;

    let (id, _token) = seed_heartbeat(&pool, org_a, "a-only").await;

    let (status, _) = patch(
        &app,
        &format!("/api/v1/heartbeats/{id}"),
        bearer(owner_b),
        r#"{"grace_seconds": 999}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(&app, &format!("/api/v1/heartbeats/{id}"), bearer(owner_b)).await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, body) = get(&app, "/api/v1/heartbeats", bearer(owner_b)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<Vec<serde_json::Value>>(&body)
            .unwrap()
            .len(),
        0
    );
}

#[tokio::test]
async fn certificate_crud_record_check_and_expiring_order() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "cert-owner@example.com").await;
    let member = insert_user(&pool, "cert-member@example.com").await;
    let org = insert_org(&pool, "Cert Org", "cert-org").await;
    insert_membership(&pool, owner, org, "owner").await;
    insert_membership(&pool, member, org, "member").await;

    let (status, _) = post(
        &app,
        "/api/v1/certificates",
        bearer(member),
        r#"{"hostname": "api.example.com"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    let (status, body) = post(
        &app,
        "/api/v1/certificates",
        bearer(owner),
        r#"{"hostname": "api.example.com"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let created: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(created["port"], serde_json::json!(443));
    assert_eq!(created["warn_days_before"], serde_json::json!(30));
    assert_eq!(created["status"], serde_json::json!("valid"));
    let id = created["id"].as_i64().unwrap();

    // record-check with a past expiry derives `expired` and stamps checks.
    let (status, body) = post(
        &app,
        &format!("/api/v1/certificates/{id}/record-check"),
        bearer(owner),
        r#"{"issuer": "Lets Encrypt", "expires_at": "2020-01-01T00:00:00Z"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let checked: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(checked["status"], serde_json::json!("expired"));
    assert_eq!(checked["issuer"], serde_json::json!("Lets Encrypt"));
    assert!(checked["last_checked_at"].is_string());

    // A far-future expiry derives `valid`; an in-window one `expiring_soon`.
    let (status, body) = post(
        &app,
        &format!("/api/v1/certificates/{id}/record-check"),
        bearer(owner),
        r#"{"expires_at": "2999-01-01T00:00:00Z"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["status"],
        serde_json::json!("valid")
    );
    let (status, body) = post(
        &app,
        &format!("/api/v1/certificates/{id}/record-check"),
        bearer(owner),
        r#"{"expires_at": "2030-06-15T12:00:00"}"#,
    )
    .await;
    // Naive datetime is normalized to UTC and, with the default 30-day
    // warn window, this date is far enough out to stay `valid`.
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["status"],
        serde_json::json!("valid")
    );
    // Put the first certificate back into `expired` (2020, before the
    // second certificate's 2021 expiry) so the ordering assertion below
    // has two expiring entries.
    let (status, _) = post(
        &app,
        &format!("/api/v1/certificates/{id}/record-check"),
        bearer(owner),
        r#"{"expires_at": "2020-01-01T00:00:00Z"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK);

    // Second certificate expiring sooner than the first: expiring list
    // orders by expires_at ascending.
    let (status, body) = post(
        &app,
        "/api/v1/certificates",
        bearer(owner),
        r#"{"hostname": "db.example.com", "warn_days_before": 365}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let second_id = serde_json::from_str::<serde_json::Value>(&body).unwrap()["id"]
        .as_i64()
        .unwrap();
    let (status, _) = post(
        &app,
        &format!("/api/v1/certificates/{second_id}/record-check"),
        bearer(owner),
        r#"{"expires_at": "2021-06-01T00:00:00Z"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK);

    let (status, body) = get(&app, "/api/v1/certificates/expiring", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let expiring: Vec<serde_json::Value> = serde_json::from_str(&body).unwrap();
    assert_eq!(expiring.len(), 2);
    assert_eq!(
        expiring[0]["hostname"],
        serde_json::json!("api.example.com")
    );
    assert_eq!(expiring[1]["hostname"], serde_json::json!("db.example.com"));

    // Explicit null on PATCH is a 422; empty record-check only restamps.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/certificates/{id}"),
        bearer(owner),
        r#"{"hostname": null}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
    let (status, body) = post(
        &app,
        &format!("/api/v1/certificates/{id}/record-check"),
        bearer(owner),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["last_checked_at"].is_string()
    );

    let (status, _) = delete(&app, &format!("/api/v1/certificates/{id}"), bearer(owner)).await;
    assert_eq!(status, StatusCode::NO_CONTENT);
    let (status, _) = get(&app, &format!("/api/v1/certificates/{id}"), bearer(owner)).await;
    assert_eq!(status, StatusCode::NOT_FOUND);
}

#[tokio::test]
async fn certificate_cross_tenant_isolation() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner_a = insert_user(&pool, "cert-a@example.com").await;
    let owner_b = insert_user(&pool, "cert-b@example.com").await;
    let org_a = insert_org(&pool, "Cert Org A", "cert-org-a").await;
    let org_b = insert_org(&pool, "Cert Org B", "cert-org-b").await;
    insert_membership(&pool, owner_a, org_a, "owner").await;
    insert_membership(&pool, owner_b, org_b, "owner").await;

    let (status, body) = post(
        &app,
        "/api/v1/certificates",
        bearer(owner_a),
        r#"{"hostname": "a.example.com"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let id = serde_json::from_str::<serde_json::Value>(&body).unwrap()["id"]
        .as_i64()
        .unwrap();

    let (status, _) = get(&app, &format!("/api/v1/certificates/{id}"), bearer(owner_b)).await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/certificates/{id}"),
        bearer(owner_b),
        r#"{"warn_days_before": 7}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(&app, &format!("/api/v1/certificates/{id}"), bearer(owner_b)).await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, body) = get(&app, "/api/v1/certificates", bearer(owner_b)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<Vec<serde_json::Value>>(&body)
            .unwrap()
            .len(),
        0
    );
}

#[tokio::test]
async fn external_dependency_crud_status_events_and_summary() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "dep-owner@example.com").await;
    let member = insert_user(&pool, "dep-member@example.com").await;
    let org = insert_org(&pool, "Dep Org", "dep-org").await;
    insert_membership(&pool, owner, org, "owner").await;
    insert_membership(&pool, member, org, "member").await;

    // Non-http status_url rejected; member create forbidden.
    let (status, _) = post(
        &app,
        "/api/v1/external-dependencies",
        bearer(owner),
        r#"{"name": "bad", "status_url": "ftp://example.com"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
    let (status, _) = post(
        &app,
        "/api/v1/external-dependencies",
        bearer(member),
        r#"{"name": "nope"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    let (status, body) = post(
        &app,
        "/api/v1/external-dependencies",
        bearer(owner),
        r#"{"name": "Stripe", "provider": "stripe", "status_url": "https://status.stripe.com"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let created: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(created["current_status"], serde_json::json!("operational"));
    let id = created["id"].as_i64().unwrap();

    // Summary counts by current status.
    let (status, body) = get(&app, "/api/v1/external-dependencies/summary", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let summary: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(summary["total"], serde_json::json!(1));
    assert_eq!(summary["operational"], serde_json::json!(1));
    assert_eq!(summary["outage"], serde_json::json!(0));

    // Invalid status is a 422; valid status update records an event.
    let (status, _) = post(
        &app,
        &format!("/api/v1/external-dependencies/{id}/status"),
        bearer(owner),
        r#"{"status": "broken"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
    let (status, body) = post(
        &app,
        &format!("/api/v1/external-dependencies/{id}/status"),
        bearer(owner),
        r#"{"status": "outage", "note": "elevated errors"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let updated: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(updated["current_status"], serde_json::json!("outage"));
    assert_eq!(updated["last_note"], serde_json::json!("elevated errors"));

    // An unchanged status still appends an event (Python parity).
    let (status, _) = post(
        &app,
        &format!("/api/v1/external-dependencies/{id}/status"),
        bearer(owner),
        r#"{"status": "outage"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let (status, body) = get(
        &app,
        &format!("/api/v1/external-dependencies/{id}/events"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let events: Vec<serde_json::Value> = serde_json::from_str(&body).unwrap();
    assert_eq!(events.len(), 2);
    // Newest first.
    assert_eq!(events[0]["previous_status"], serde_json::json!("outage"));
    assert_eq!(
        events[1]["previous_status"],
        serde_json::json!("operational")
    );

    let (status, body) = get(&app, "/api/v1/external-dependencies/summary", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let summary: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(summary["outage"], serde_json::json!(1));
    assert_eq!(summary["operational"], serde_json::json!(0));

    let (status, _) = delete(
        &app,
        &format!("/api/v1/external-dependencies/{id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::NO_CONTENT);
    let (status, _) = get(
        &app,
        &format!("/api/v1/external-dependencies/{id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let _ = pool;
}

#[tokio::test]
async fn external_dependency_cross_tenant_isolation() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner_a = insert_user(&pool, "dep-a@example.com").await;
    let owner_b = insert_user(&pool, "dep-b@example.com").await;
    let org_a = insert_org(&pool, "Dep Org A", "dep-org-a").await;
    let org_b = insert_org(&pool, "Dep Org B", "dep-org-b").await;
    insert_membership(&pool, owner_a, org_a, "owner").await;
    insert_membership(&pool, owner_b, org_b, "owner").await;

    let (status, body) = post(
        &app,
        "/api/v1/external-dependencies",
        bearer(owner_a),
        r#"{"name": "AWS"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let id = serde_json::from_str::<serde_json::Value>(&body).unwrap()["id"]
        .as_i64()
        .unwrap();

    let (status, _) = get(
        &app,
        &format!("/api/v1/external-dependencies/{id}"),
        bearer(owner_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = get(
        &app,
        &format!("/api/v1/external-dependencies/{id}/events"),
        bearer(owner_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = post(
        &app,
        &format!("/api/v1/external-dependencies/{id}/status"),
        bearer(owner_b),
        r#"{"status": "outage"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
}

/// Seed a service directly: manual service creation is deprecated (410,
/// covered by `services_deprecation.rs`), so graph/link fixtures go
/// straight to the table with an explicit slug and tier.
async fn insert_service(pool: &PgPool, org_id: i32, name: &str, slug: &str, tier: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO services (org_id, name, slug, tier) VALUES ($1, $2, $3, $4) RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .bind(slug)
    .bind(tier)
    .fetch_one(pool)
    .await
    .unwrap()
}

#[tokio::test]
async fn service_reads_and_deprecated_writes() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "svc-owner@example.com").await;
    let member = insert_user(&pool, "svc-member@example.com").await;
    let org = insert_org(&pool, "Service Org", "service-org").await;
    insert_membership(&pool, owner, org, "owner").await;
    insert_membership(&pool, member, org, "member").await;

    // Member create -> 403 (role check precedes the 410 gate).
    let (status, _) = post(
        &app,
        "/api/v1/services",
        bearer(member),
        r#"{"name": "Checkout API"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // Manual creation is deprecated: any writer body (valid, duplicate
    // slug, or empty-slug) -> 410, before validation or mutation.
    for body in [
        r#"{"name": "Checkout API"}"#,
        r#"{"name": "Checkout API", "slug": "checkout-api"}"#,
        r#"{"name": "!!!"}"#,
    ] {
        let (status, body) = post(&app, "/api/v1/services", bearer(owner), body).await;
        assert_eq!(status, StatusCode::GONE, "{body}");
    }

    // Seeded services read back with their stored slug/tier via list/get.
    let first = insert_service(&pool, org, "Checkout API", "checkout-api", "tier2").await;
    let second = insert_service(&pool, org, "Payments", "payments", "tier1").await;
    let (status, body) = get(&app, "/api/v1/services", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let listed: serde_json::Value = serde_json::from_str(&body).unwrap();
    let items = listed.as_array().unwrap();
    assert_eq!(items.len(), 2);
    let checkout = items
        .iter()
        .find(|s| s["id"] == serde_json::json!(first))
        .unwrap();
    assert_eq!(checkout["slug"], serde_json::json!("checkout-api"));
    assert_eq!(checkout["tier"], serde_json::json!("tier2"));
    let (status, body) = get(&app, &format!("/api/v1/services/{second}"), bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let read: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(read["slug"], serde_json::json!("payments"));
    assert_eq!(read["tier"], serde_json::json!("tier1"));

    // PATCH and DELETE are deprecated too (410) and leave the row untouched.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/services/{second}"),
        bearer(owner),
        r#"{"slug": "checkout-api"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/services/{second}"),
        bearer(owner),
        r#"{"name": null}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    let (status, _) = delete(&app, &format!("/api/v1/services/{second}"), bearer(owner)).await;
    assert_eq!(status, StatusCode::GONE);
    let (status, body) = get(&app, &format!("/api/v1/services/{second}"), bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let read: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(read["name"], serde_json::json!("Payments"));
    assert_eq!(read["slug"], serde_json::json!("payments"));
}

#[tokio::test]
async fn service_monitor_links_and_graph_health() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "svc-graph-owner@example.com").await;
    let org = insert_org(&pool, "Graph Org", "graph-org").await;
    insert_membership(&pool, owner, org, "owner").await;

    let api_id = insert_service(&pool, org, "API", "api", "tier1").await;
    let web_id = insert_service(&pool, org, "Web", "web", "tier2").await;
    let db_id = insert_service(&pool, org, "Database", "database", "tier2").await;

    let down_monitor = insert_monitor(
        &pool,
        org,
        "api-down",
        "https://api.example.com",
        Some("down"),
    )
    .await;
    let up_monitor =
        insert_monitor(&pool, org, "api-up", "https://api2.example.com", Some("up")).await;

    // Link both monitors to API; duplicate link -> 409.
    let (status, body) = post(
        &app,
        &format!("/api/v1/services/{api_id}/monitors/{down_monitor}"),
        bearer(owner),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let (status, _) = post(
        &app,
        &format!("/api/v1/services/{api_id}/monitors/{down_monitor}"),
        bearer(owner),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::CONFLICT);
    let (status, _) = post(
        &app,
        &format!("/api/v1/services/{api_id}/monitors/{up_monitor}"),
        bearer(owner),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::CREATED);

    // Web depends on API, API depends on Database.
    let (status, body) = post(
        &app,
        &format!("/api/v1/services/{web_id}/dependencies"),
        bearer(owner),
        &format!(r#"{{"depends_on_service_id": {api_id}}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let edge: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(edge["service_name"], serde_json::json!("Web"));
    assert_eq!(edge["depends_on_name"], serde_json::json!("API"));
    let (status, _) = post(
        &app,
        &format!("/api/v1/services/{api_id}/dependencies"),
        bearer(owner),
        &format!(r#"{{"depends_on_service_id": {db_id}}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED);

    // Duplicate dependency -> 409; cycle -> 422; self -> 422.
    let (status, _) = post(
        &app,
        &format!("/api/v1/services/{web_id}/dependencies"),
        bearer(owner),
        &format!(r#"{{"depends_on_service_id": {api_id}}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::CONFLICT);
    let (status, _) = post(
        &app,
        &format!("/api/v1/services/{db_id}/dependencies"),
        bearer(owner),
        &format!(r#"{{"depends_on_service_id": {web_id}}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
    let (status, _) = post(
        &app,
        &format!("/api/v1/services/{web_id}/dependencies"),
        bearer(owner),
        &format!(r#"{{"depends_on_service_id": {web_id}}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);

    // Graph: API is down (worst of its monitors), Web is unknown, Database
    // unknown; Web is impacted by the down API through the dependency.
    let (status, body) = get(&app, "/api/v1/services/graph", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let graph: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(graph["edges"].as_array().unwrap().len(), 2);
    let nodes = graph["nodes"].as_array().unwrap();
    assert_eq!(nodes.len(), 3);
    let api_node = nodes
        .iter()
        .find(|n| n["id"] == serde_json::json!(api_id))
        .unwrap();
    assert_eq!(api_node["health"]["status"], serde_json::json!("down"));
    assert_eq!(api_node["health"]["monitors"].as_array().unwrap().len(), 2);
    assert_eq!(api_node["impacted_services"], serde_json::json!([web_id]));
    let web_node = nodes
        .iter()
        .find(|n| n["id"] == serde_json::json!(web_id))
        .unwrap();
    assert_eq!(web_node["health"]["status"], serde_json::json!("unknown"));
    assert_eq!(web_node["dependencies"], serde_json::json!([api_id]));
    assert_eq!(
        web_node["dependents"],
        serde_json::json!(Vec::<serde_json::Value>::new())
    );

    // Unlink: 204 once, then 404.
    let (status, _) = delete(
        &app,
        &format!("/api/v1/services/{api_id}/monitors/{down_monitor}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::NO_CONTENT);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/services/{api_id}/monitors/{down_monitor}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Remove a service directly (manual DELETE is deprecated, 410): its
    // links and edges go with it, so the graph drops to 2 nodes / 1 edge.
    sqlx::query(
        "DELETE FROM service_dependencies WHERE service_id = $1 OR depends_on_service_id = $1",
    )
    .bind(web_id)
    .execute(&pool)
    .await
    .unwrap();
    sqlx::query("DELETE FROM service_monitors WHERE service_id = $1")
        .bind(web_id)
        .execute(&pool)
        .await
        .unwrap();
    sqlx::query("DELETE FROM services WHERE id = $1")
        .bind(web_id)
        .execute(&pool)
        .await
        .unwrap();
    let (status, body) = get(&app, "/api/v1/services/graph", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let graph: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(graph["nodes"].as_array().unwrap().len(), 2);
    assert_eq!(graph["edges"].as_array().unwrap().len(), 1);
}

#[tokio::test]
async fn service_cross_tenant_isolation() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner_a = insert_user(&pool, "svc-a@example.com").await;
    let owner_b = insert_user(&pool, "svc-b@example.com").await;
    let org_a = insert_org(&pool, "Svc Org A", "svc-org-a").await;
    let org_b = insert_org(&pool, "Svc Org B", "svc-org-b").await;
    insert_membership(&pool, owner_a, org_a, "owner").await;
    insert_membership(&pool, owner_b, org_b, "owner").await;

    let api_id = insert_service(&pool, org_a, "API", "api", "tier2").await;
    let monitor_b =
        insert_monitor(&pool, org_b, "b-mon", "https://b.example.com", Some("up")).await;

    let (status, _) = get(&app, &format!("/api/v1/services/{api_id}"), bearer(owner_b)).await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/services/{api_id}"),
        bearer(owner_b),
        r#"{"description": "hijack"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    // Linking Org B's monitor to Org A's service -> 404.
    let (status, _) = post(
        &app,
        &format!("/api/v1/services/{api_id}/monitors/{monitor_b}"),
        bearer(owner_a),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, body) = get(&app, "/api/v1/services/graph", bearer(owner_b)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let graph: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert!(graph["nodes"].as_array().unwrap().is_empty());
    assert!(graph["edges"].as_array().unwrap().is_empty());
}
