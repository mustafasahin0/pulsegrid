//! M7 R1 deprecation tests for `incident_templates`: every write
//! (create / PATCH / DELETE / declare) returns `410 Gone` pointing at
//! the AI Incident Commander, while reads keep working so existing rows
//! stay exportable until M8. Id-scoped writes resolve the org-owned row
//! first, so a cross-tenant write is `404`, not `410`.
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
CREATE TABLE IF NOT EXISTS incident_templates (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    slug TEXT NOT NULL,
    default_title TEXT NOT NULL,
    default_severity TEXT NOT NULL DEFAULT 'major',
    default_message TEXT,
    is_public BOOLEAN NOT NULL DEFAULT TRUE,
    default_runbook_id INTEGER,
    created_by_id INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (org_id, slug)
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
        "TRUNCATE incident_templates, organizations, users, memberships \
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

/// Seed a template row directly (creation via the API is now 410).
async fn insert_template(pool: &PgPool, org_id: i32, slug: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO incident_templates \
         (org_id, name, slug, default_title, default_severity, default_message, is_public) \
         VALUES ($1, $2, $3, $4, 'major', 'Opening message', true) RETURNING id",
    )
    .bind(org_id)
    .bind(format!("Template {slug}"))
    .bind(slug)
    .bind(format!("{slug} incident"))
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn template_count(pool: &PgPool, org_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM incident_templates WHERE org_id = $1")
        .bind(org_id)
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
async fn writes_are_gone_for_writer_and_reads_still_work() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let writer = insert_user(&pool, "writer@example.com", "Writer").await;
    let member = insert_user(&pool, "member@example.com", "Member").await;
    let org = insert_org(&pool, "Org A", "org-a").await;
    insert_membership(&pool, writer, org, "owner").await;
    insert_membership(&pool, member, org, "member").await;
    let template_id = insert_template(&pool, org, "db-outage").await;

    // Create: 410 even with a valid body, and even with an invalid one
    // (the deprecation gate runs before any validation).
    let (status, body) = post(
        &app,
        "/api/v1/incident-templates",
        bearer(writer),
        r#"{"name": "New", "default_title": "New incident"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_gone(&body);
    let (status, body) = post(&app, "/api/v1/incident-templates", bearer(writer), "{}").await;
    assert_eq!(status, StatusCode::GONE, "{body}");

    // PATCH / DELETE / declare on an own template: 410.
    let (status, body) = patch(
        &app,
        &format!("/api/v1/incident-templates/{template_id}"),
        bearer(writer),
        r#"{"name": "Renamed"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_gone(&body);
    let (status, body) = delete(
        &app,
        &format!("/api/v1/incident-templates/{template_id}"),
        bearer(writer),
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    let (status, body) = post(
        &app,
        &format!("/api/v1/incident-templates/{template_id}/declare"),
        bearer(writer),
        r#"{}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_gone(&body);

    // Member writes stay RBAC-gated (403) rather than leaking via 410.
    let (status, _) = post(
        &app,
        "/api/v1/incident-templates",
        bearer(member),
        r#"{"name": "New", "default_title": "New incident"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // No mutation happened: the row is unchanged and still readable.
    assert_eq!(template_count(&pool, org).await, 1);
    let (status, body) = get(
        &app,
        &format!("/api/v1/incident-templates/{template_id}"),
        bearer(writer),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let v: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(v["name"], serde_json::json!("Template db-outage"));
    assert_eq!(v["slug"], serde_json::json!("db-outage"));

    let (status, body) = get(&app, "/api/v1/incident-templates", bearer(writer)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let list: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(list.as_array().unwrap().len(), 1);
}

#[tokio::test]
async fn cross_tenant_reads_and_writes_do_not_leak() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let writer_a = insert_user(&pool, "writer-a@example.com", "Writer A").await;
    let writer_b = insert_user(&pool, "writer-b@example.com", "Writer B").await;
    let org_a = insert_org(&pool, "Org A", "org-a").await;
    let org_b = insert_org(&pool, "Org B", "org-b").await;
    insert_membership(&pool, writer_a, org_a, "owner").await;
    insert_membership(&pool, writer_b, org_b, "owner").await;
    let template_id = insert_template(&pool, org_a, "db-outage").await;

    // Cross-tenant GET: 404, and the list only shows the caller's org.
    let (status, _) = get(
        &app,
        &format!("/api/v1/incident-templates/{template_id}"),
        bearer(writer_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, body) = get(&app, "/api/v1/incident-templates", bearer(writer_b)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap(),
        serde_json::json!([])
    );

    // Cross-tenant id-scoped writes: 404 (existence check precedes the
    // 410 deprecation gate), never 410.
    for (status, _) in [
        patch(
            &app,
            &format!("/api/v1/incident-templates/{template_id}"),
            bearer(writer_b),
            r#"{"name": "Hijacked"}"#,
        )
        .await,
        delete(
            &app,
            &format!("/api/v1/incident-templates/{template_id}"),
            bearer(writer_b),
        )
        .await,
        post(
            &app,
            &format!("/api/v1/incident-templates/{template_id}/declare"),
            bearer(writer_b),
            r#"{}"#,
        )
        .await,
    ] {
        assert_eq!(status, StatusCode::NOT_FOUND);
    }

    // The row is untouched, and a create in org B is still 410 (create
    // has no id to resolve, so the deprecation gate applies directly).
    assert_eq!(template_count(&pool, org_a).await, 1);
    let (status, body) = post(
        &app,
        "/api/v1/incident-templates",
        bearer(writer_b),
        r#"{"name": "New", "default_title": "New incident"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
}
