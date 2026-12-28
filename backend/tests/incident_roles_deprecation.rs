//! M7 R1 deprecation tests for `incident_roles`: assign (POST) and
//! remove (DELETE) return `410 Gone` pointing at the AI Incident
//! Commander, while the role list keeps working so existing
//! assignments stay exportable until M8 removes the API. Writes
//! resolve the org-owned incident first, so a cross-tenant write is
//! `404`, not `410`, and members still get `403`.
//!
//! Postgres-gated: tests no-op unless `TEST_DATABASE_URL` is set, using
//! a per-binary isolated database (see `per_binary_pool`).

use std::net::SocketAddr;
use std::sync::Arc;

use axum::body::Body;
use axum::extract::ConnectInfo;
use axum::http::{header, Method, Request, StatusCode};
use pulsegrid_rust::app::build_router;
use pulsegrid_rust::config::Config;
use pulsegrid_rust::core::security::create_token;
use pulsegrid_rust::state::AppState;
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
CREATE TABLE IF NOT EXISTS incidents (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    monitor_id INTEGER,
    heartbeat_id INTEGER,
    title TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'major',
    status TEXT NOT NULL DEFAULT 'investigating',
    fingerprint TEXT,
    suppressed_by_dependency BOOLEAN,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at TIMESTAMPTZ,
    acknowledged_at TIMESTAMPTZ,
    acknowledged_by INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS incident_roles (
    id SERIAL PRIMARY KEY,
    incident_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    role TEXT NOT NULL,
    assigned_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (incident_id, role)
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
        "TRUNCATE incident_roles, incidents, organizations, users, memberships \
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

async fn insert_user(pool: &PgPool, email: &str, full_name: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO users (email, hashed_password, full_name) VALUES ($1, 'x', $2) \
         RETURNING id",
    )
    .bind(email)
    .bind(full_name)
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

/// Seed an incident directly (creation via the API is not under test here).
async fn insert_incident(pool: &PgPool, org_id: i32, title: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO incidents (org_id, title) VALUES ($1, $2) RETURNING id",
    )
    .bind(org_id)
    .bind(title)
    .fetch_one(pool)
    .await
    .unwrap()
}

/// Seed a role assignment directly (assigning via the API is now 410).
async fn insert_role(pool: &PgPool, incident_id: i32, user_id: i32, role: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO incident_roles (incident_id, user_id, role) \
         VALUES ($1, $2, $3) RETURNING id",
    )
    .bind(incident_id)
    .bind(user_id)
    .bind(role)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn role_count(pool: &PgPool, incident_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM incident_roles WHERE incident_id = $1")
        .bind(incident_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

fn assert_gone(body: &str) {
    assert!(
        body.contains("AI Incident Commander") && body.contains("/dashboard/incidents"),
        "410 must point at the AI replacement: {body}"
    );
}

#[tokio::test]
async fn writes_are_gone_for_writers_and_reads_still_work() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let writer = insert_user(&pool, "writer@example.com", "Writer").await;
    let member = insert_user(&pool, "member@example.com", "Member").await;
    let org = insert_org(&pool, "Org A", "org-a").await;
    insert_membership(&pool, writer, org, "owner").await;
    insert_membership(&pool, member, org, "member").await;
    let incident_id = insert_incident(&pool, org, "Roles incident").await;
    let role_id = insert_role(&pool, incident_id, member, "commander").await;

    // Assign: 410 for a valid body and for an invalid one alike (the
    // deprecation gate runs before any body validation or side effects).
    let (status, body) = post(
        &app,
        &format!("/api/v1/incidents/{incident_id}/roles"),
        bearer(writer),
        &format!(r#"{{"user_id": {member}, "role": "comms"}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_gone(&body);
    let (status, _) = post(
        &app,
        &format!("/api/v1/incidents/{incident_id}/roles"),
        bearer(writer),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::GONE);

    // Remove: 410.
    let (status, body) = delete(
        &app,
        &format!("/api/v1/incidents/{incident_id}/roles/{role_id}"),
        bearer(writer),
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_gone(&body);

    // A role_id that does not exist on this incident is still 404,
    // not 410 (existence resolution precedes the deprecation gate).
    let (status, _) = delete(
        &app,
        &format!("/api/v1/incidents/{incident_id}/roles/999999"),
        bearer(writer),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Member writes stay RBAC-gated (403), not 410.
    let (status, _) = post(
        &app,
        &format!("/api/v1/incidents/{incident_id}/roles"),
        bearer(member),
        &format!(r#"{{"user_id": {member}, "role": "comms"}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/incidents/{incident_id}/roles/{role_id}"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // Unauthenticated writes are 401.
    let (status, _) = post(
        &app,
        &format!("/api/v1/incidents/{incident_id}/roles"),
        vec![],
        &format!(r#"{{"user_id": {member}, "role": "comms"}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/incidents/{incident_id}/roles/{role_id}"),
        vec![],
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    // No mutation happened: the seeded assignment is still listed.
    assert_eq!(role_count(&pool, incident_id).await, 1);
    let (status, body) = get(
        &app,
        &format!("/api/v1/incidents/{incident_id}/roles"),
        bearer(writer),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let roles: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(roles.as_array().unwrap().len(), 1);
    assert_eq!(roles[0]["user_name"], serde_json::json!("Member"));
    assert_eq!(roles[0]["role"], serde_json::json!("commander"));
}

#[tokio::test]
async fn cross_tenant_writes_are_not_found_not_gone() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let writer_a = insert_user(&pool, "writer-a@example.com", "Writer A").await;
    let writer_b = insert_user(&pool, "writer-b@example.com", "Writer B").await;
    let member_a = insert_user(&pool, "member-a@example.com", "Member A").await;
    let org_a = insert_org(&pool, "Org A", "org-a").await;
    let org_b = insert_org(&pool, "Org B", "org-b").await;
    insert_membership(&pool, writer_a, org_a, "owner").await;
    insert_membership(&pool, member_a, org_a, "member").await;
    insert_membership(&pool, writer_b, org_b, "owner").await;
    let incident_id = insert_incident(&pool, org_a, "Org A incident").await;
    let role_id = insert_role(&pool, incident_id, member_a, "commander").await;

    // Cross-tenant writes: 404 (existence check precedes the 410
    // deprecation gate), never 410.
    let (status, _) = post(
        &app,
        &format!("/api/v1/incidents/{incident_id}/roles"),
        bearer(writer_b),
        &format!(r#"{{"user_id": {writer_b}, "role": "comms"}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/incidents/{incident_id}/roles/{role_id}"),
        bearer(writer_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Cross-tenant and nonexistent-incident reads are 404 too.
    let (status, _) = get(
        &app,
        &format!("/api/v1/incidents/{incident_id}/roles"),
        bearer(writer_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = get(&app, "/api/v1/incidents/999999/roles", bearer(writer_a)).await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // The assignment is untouched.
    assert_eq!(role_count(&pool, incident_id).await, 1);
}
