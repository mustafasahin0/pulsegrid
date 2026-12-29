//! M7 R1 deprecation tests for `alert_silences`: manual create
//! (POST), update (PATCH) and delete (DELETE) return `410 Gone`
//! pointing at AI-proposed silences, while the list/active reads and
//! the `expire` lifecycle transition keep working so existing
//! silences stay visible and stoppable until M8 removes the API.
//! Id-scoped writes resolve the org-owned silence first, so a
//! cross-tenant write is `404`, not `410`, and members still get
//! `403`. A `410` write must not mutate the silence or record an
//! audit row. The `alert_silences` table is kept: the worker's
//! delivery/escalation suppression still reads it.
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
CREATE TABLE IF NOT EXISTS alert_silences (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    monitor_id INTEGER,
    match_severity TEXT,
    reason TEXT,
    starts_at TIMESTAMPTZ NOT NULL,
    ends_at TIMESTAMPTZ NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    suppressed_count INTEGER NOT NULL DEFAULT 0,
    created_by_id INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS audit_logs (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
    actor_user_id INTEGER,
    action VARCHAR(64) NOT NULL,
    resource_type VARCHAR(32) NOT NULL,
    resource_id VARCHAR(64),
    metadata_json TEXT,
    ip_address VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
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
        "TRUNCATE audit_logs, alert_silences, organizations, users, memberships \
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

/// Seed a silence directly (manual creation via the API is now 410),
/// inside its window and active so it shows up in `/silences/active`.
async fn insert_silence(pool: &PgPool, org_id: i32, name: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO alert_silences \
         (org_id, name, starts_at, ends_at, is_active, suppressed_count) \
         VALUES ($1, $2, now() - interval '1 hour', now() + interval '1 hour', TRUE, 0) \
         RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn silence_count(pool: &PgPool, org_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM alert_silences WHERE org_id = $1")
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

async fn silence_state(pool: &PgPool, silence_id: i32) -> (String, bool) {
    sqlx::query_as("SELECT name, is_active FROM alert_silences WHERE id = $1")
        .bind(silence_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

fn assert_gone(body: &str) {
    assert!(
        body.contains("AI") && body.contains("/dashboard/agent-triage"),
        "410 must point at the AI-proposed-silences replacement: {body}"
    );
}

#[tokio::test]
async fn manual_writes_are_gone_for_writers_reads_and_expire_still_work() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let writer = insert_user(&pool, "writer@example.com", "Writer").await;
    let member = insert_user(&pool, "member@example.com", "Member").await;
    let org = insert_org(&pool, "Org A", "org-a").await;
    insert_membership(&pool, writer, org, "owner").await;
    insert_membership(&pool, member, org, "member").await;
    let silence_id = insert_silence(&pool, org, "Deploy window").await;
    let before = silence_state(&pool, silence_id).await;

    // Create: 410 for a valid body and for an invalid one alike (the
    // deprecation gate runs before any body validation or side effects).
    let (status, body) = post(
        &app,
        "/api/v1/silences",
        bearer(writer),
        r#"{"name": "New silence", "starts_at": "2030-01-01T00:00:00Z", "ends_at": "2030-01-01T01:00:00Z"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_gone(&body);
    let (status, _) = post(&app, "/api/v1/silences", bearer(writer), "{}").await;
    assert_eq!(status, StatusCode::GONE);

    // Update and delete: 410.
    let (status, body) = patch(
        &app,
        &format!("/api/v1/silences/{silence_id}"),
        bearer(writer),
        r#"{"name": "Renamed"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_gone(&body);
    let (status, body) = delete(
        &app,
        &format!("/api/v1/silences/{silence_id}"),
        bearer(writer),
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_gone(&body);

    // A silence id that does not exist is still 404, not 410
    // (existence resolution precedes the deprecation gate).
    let (status, _) = patch(
        &app,
        "/api/v1/silences/999999",
        bearer(writer),
        r#"{"name": "Renamed"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(&app, "/api/v1/silences/999999", bearer(writer)).await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Member writes stay RBAC-gated (403), not 410.
    let (status, _) = post(
        &app,
        "/api/v1/silences",
        bearer(member),
        r#"{"name": "New silence"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/silences/{silence_id}"),
        bearer(member),
        r#"{"name": "Renamed"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/silences/{silence_id}"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = post(
        &app,
        &format!("/api/v1/silences/{silence_id}/expire"),
        bearer(member),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // Unauthenticated writes are 401.
    let (status, _) = post(&app, "/api/v1/silences", vec![], r#"{"name": "New"}"#).await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/silences/{silence_id}"),
        vec![],
        r#"{"name": "Renamed"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let (status, _) = delete(&app, &format!("/api/v1/silences/{silence_id}"), vec![]).await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    // No side effects: the silence is unchanged, none was created,
    // and no audit rows were recorded by the gated writes.
    assert_eq!(silence_count(&pool, org).await, 1);
    assert_eq!(audit_count(&pool).await, 0);
    assert_eq!(silence_state(&pool, silence_id).await, before);
    assert!(before.1);

    // Reads still work: list and active.
    let (status, body) = get(&app, "/api/v1/silences", bearer(writer)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let rows: Vec<serde_json::Value> = serde_json::from_str(&body).unwrap();
    assert_eq!(rows.len(), 1);
    assert_eq!(rows[0]["name"], serde_json::json!("Deploy window"));
    let (status, body) = get(&app, "/api/v1/silences/active", bearer(writer)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<Vec<serde_json::Value>>(&body)
            .unwrap()
            .len(),
        1
    );

    // Expire is a lifecycle transition, not a manual write: it
    // still works for writers and records an audit row.
    let (status, body) = post(
        &app,
        &format!("/api/v1/silences/{silence_id}/expire"),
        bearer(writer),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["is_active"],
        serde_json::json!(false)
    );
    assert!(!silence_state(&pool, silence_id).await.1);
    assert_eq!(audit_count(&pool).await, 1);
}

#[tokio::test]
async fn cross_tenant_writes_are_not_found_not_gone() {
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
    let silence_id = insert_silence(&pool, org_a, "Deploy window").await;
    let before = silence_state(&pool, silence_id).await;

    // Cross-tenant id-scoped writes: 404 (existence check precedes
    // the 410 deprecation gate), never 410 — including expire.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/silences/{silence_id}"),
        bearer(writer_b),
        r#"{"name": "Hijacked"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/silences/{silence_id}"),
        bearer(writer_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = post(
        &app,
        &format!("/api/v1/silences/{silence_id}/expire"),
        bearer(writer_b),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Create has no id to resolve, so a writer in another org gets
    // 410 (still no row created for either org).
    let (status, _) = post(
        &app,
        "/api/v1/silences",
        bearer(writer_b),
        r#"{"name": "New silence"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);

    // Cross-tenant reads are isolated: Org B sees its own empty list.
    let (status, body) = get(&app, "/api/v1/silences", bearer(writer_b)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<Vec<serde_json::Value>>(&body)
            .unwrap()
            .len(),
        0
    );

    // Nothing changed for Org A, and Org B gained no silence or audit row.
    assert_eq!(silence_count(&pool, org_a).await, 1);
    assert_eq!(silence_count(&pool, org_b).await, 0);
    assert_eq!(audit_count(&pool).await, 0);
    assert_eq!(silence_state(&pool, silence_id).await, before);
}
