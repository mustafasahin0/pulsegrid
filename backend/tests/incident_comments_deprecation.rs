//! R0/R1 deprecation tests for `incident_comments`: manual comment
//! creation (POST `/api/v1/incidents/{incident_id}/comments`) returns
//! `410 Gone` pointing at the copilot `post_incident_comment` intent,
//! while the list read and the PATCH/DELETE correction path keep
//! working for AI-posted comments. The incident is resolved org-scoped
//! first, so a cross-tenant or unknown incident is `404`, not `410`,
//! and members still get `403`. A `410` create must not insert a
//! comment or record an audit row. The `incident_comments` and
//! `incident_comment_mentions` tables are kept: the incident record
//! is kept forever.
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
    title TEXT NOT NULL DEFAULT '',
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
CREATE TABLE IF NOT EXISTS incident_comments (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    incident_id INTEGER NOT NULL,
    author_id INTEGER,
    body TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    edited_at TIMESTAMPTZ,
    deleted_at TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS incident_comment_mentions (
    id SERIAL PRIMARY KEY,
    comment_id INTEGER NOT NULL,
    org_id INTEGER NOT NULL,
    mentioned_user_id INTEGER NOT NULL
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
        "TRUNCATE audit_logs, incident_comment_mentions, incident_comments, \
         incidents, organizations, users, memberships RESTART IDENTITY CASCADE",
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

async fn insert_incident(pool: &PgPool, org_id: i32) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO incidents (org_id, title) VALUES ($1, 'API outage') RETURNING id",
    )
    .bind(org_id)
    .fetch_one(pool)
    .await
    .unwrap()
}

/// Seed a comment directly (manual creation via the API is now 410;
/// copilot creation is covered in copilot.rs).
async fn insert_comment(pool: &PgPool, org_id: i32, incident_id: i32, author_id: i32) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO incident_comments (org_id, incident_id, author_id, body) \
         VALUES ($1, $2, $3, 'Seeded comment') RETURNING id",
    )
    .bind(org_id)
    .bind(incident_id)
    .bind(author_id)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn comment_count(pool: &PgPool, org_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM incident_comments WHERE org_id = $1")
        .bind(org_id)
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

fn assert_gone(body: &str) {
    assert!(
        body.contains("deprecated") && body.contains("copilot"),
        "410 must point at the copilot post_incident_comment replacement: {body}"
    );
}

#[tokio::test]
async fn manual_create_is_gone_but_list_patch_delete_still_work() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "cm-owner@example.com", "Comment Owner").await;
    let member = insert_user(&pool, "cm-member@example.com", "Comment Member").await;
    let other = insert_user(&pool, "cm-other@example.com", "Comment Other").await;
    let org = insert_org(&pool, "Comment Org", "comment-org").await;
    insert_membership(&pool, owner, org, "owner").await;
    insert_membership(&pool, member, org, "member").await;
    insert_membership(&pool, other, org, "member").await;
    let incident_id = insert_incident(&pool, org).await;
    let comment_id = insert_comment(&pool, org, incident_id, owner).await;

    // Create: 410 for a valid body and for an invalid one alike (the
    // deprecation gate runs after the org-scoped incident check, before
    // any body parsing or side effects).
    let (status, body) = post(
        &app,
        &format!("/api/v1/incidents/{incident_id}/comments"),
        bearer(owner),
        r#"{"body": "Manual comment"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_gone(&body);
    let (status, _) = post(
        &app,
        &format!("/api/v1/incidents/{incident_id}/comments"),
        bearer(owner),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::GONE);

    // Members still get RBAC 403, not 410.
    let (status, _) = post(
        &app,
        &format!("/api/v1/incidents/{incident_id}/comments"),
        bearer(member),
        r#"{"body": "Manual comment"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // Unauthenticated writes are 401.
    let (status, _) = post(
        &app,
        &format!("/api/v1/incidents/{incident_id}/comments"),
        vec![],
        r#"{"body": "Manual comment"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    // Unknown incident is 404, not 410 (existence precedes the gate).
    let (status, _) = post(
        &app,
        "/api/v1/incidents/999999/comments",
        bearer(owner),
        r#"{"body": "Manual comment"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // No side effects: only the seeded comment exists, no audit rows.
    assert_eq!(comment_count(&pool, org).await, 1);
    assert_eq!(audit_count(&pool).await, 0);

    // Reads still work for members.
    let (status, body) = get(
        &app,
        &format!("/api/v1/incidents/{incident_id}/comments"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let list: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(list["total"], serde_json::json!(1));
    assert_eq!(
        list["items"][0]["body"],
        serde_json::json!("Seeded comment")
    );

    // Non-author patch stays forbidden (correction path is author-only).
    let (status, _) = patch(
        &app,
        &format!("/api/v1/incidents/{incident_id}/comments/{comment_id}"),
        bearer(other),
        r#"{"body": "Hijacked"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // Author patch still works and audits.
    let (status, body) = patch(
        &app,
        &format!("/api/v1/incidents/{incident_id}/comments/{comment_id}"),
        bearer(owner),
        r#"{"body": "Corrected comment"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["body"],
        serde_json::json!("Corrected comment")
    );
    assert_eq!(audit_count(&pool).await, 1);

    // Owner soft-deletes; reads redact the body and mark it deleted.
    let (status, _) = delete(
        &app,
        &format!("/api/v1/incidents/{incident_id}/comments/{comment_id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::NO_CONTENT);
    let (status, body) = get(
        &app,
        &format!("/api/v1/incidents/{incident_id}/comments"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let list: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(list["items"][0]["body"], serde_json::json!(""));
    assert_eq!(list["items"][0]["is_deleted"], serde_json::json!(true));
    assert_eq!(audit_count(&pool).await, 2);
}

#[tokio::test]
async fn cross_tenant_comments_are_not_found_not_gone() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let writer_a = insert_user(&pool, "cm-a@example.com", "Writer A").await;
    let writer_b = insert_user(&pool, "cm-b@example.com", "Writer B").await;
    let org_a = insert_org(&pool, "Org A", "org-a").await;
    let org_b = insert_org(&pool, "Org B", "org-b").await;
    insert_membership(&pool, writer_a, org_a, "owner").await;
    insert_membership(&pool, writer_b, org_b, "owner").await;
    let incident_a = insert_incident(&pool, org_a).await;
    let incident_b = insert_incident(&pool, org_b).await;
    let comment_a = insert_comment(&pool, org_a, incident_a, writer_a).await;

    // Org B cannot create on Org A's incident (404, not 410) or read
    // it, nor patch/delete Org A's comment via its own incident.
    let (status, _) = post(
        &app,
        &format!("/api/v1/incidents/{incident_a}/comments"),
        bearer(writer_b),
        r#"{"body": "Hijacked"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = get(
        &app,
        &format!("/api/v1/incidents/{incident_a}/comments"),
        bearer(writer_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/incidents/{incident_b}/comments/{comment_a}"),
        bearer(writer_b),
        r#"{"body": "Hijacked"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/incidents/{incident_b}/comments/{comment_a}"),
        bearer(writer_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Org B's own incident still gets the plain 410 on create.
    let (status, _) = post(
        &app,
        &format!("/api/v1/incidents/{incident_b}/comments"),
        bearer(writer_b),
        r#"{"body": "Manual comment"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);

    // Nothing changed for Org A, and Org B gained no comment or audit row.
    assert_eq!(comment_count(&pool, org_a).await, 1);
    assert_eq!(comment_count(&pool, org_b).await, 0);
    assert_eq!(audit_count(&pool).await, 0);
}
