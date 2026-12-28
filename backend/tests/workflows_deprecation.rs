//! M7 R1 deprecation tests for `workflows` (builder only): create
//! (POST), update (PATCH), delete (DELETE) and the manual `run-now`
//! trigger return `410 Gone` pointing at AI-generated workflow
//! definitions, while the workflow list/get and run-history reads keep
//! working so existing workflows stay exportable until M8 removes the
//! API. Id-scoped writes resolve the org-owned workflow first, so a
//! cross-tenant write is `404`, not `410`, and members still get
//! `403`. The shared execution engine (`run_synthetic_workflow`) and
//! the worker sweep are untouched — a `410` `run-now` must not execute
//! steps, stamp `last_run_at`, or record a `synthetic_runs` row.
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
CREATE TABLE IF NOT EXISTS synthetic_workflows (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    interval_seconds INTEGER NOT NULL DEFAULT 300,
    steps_json TEXT NOT NULL DEFAULT '[]',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_status TEXT,
    last_duration_ms INTEGER,
    last_run_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS synthetic_runs (
    id SERIAL PRIMARY KEY,
    workflow_id INTEGER NOT NULL REFERENCES synthetic_workflows(id) ON DELETE CASCADE,
    status TEXT NOT NULL,
    total_duration_ms INTEGER NOT NULL DEFAULT 0,
    step_results_json TEXT NOT NULL DEFAULT '[]',
    error_message TEXT,
    ran_at TIMESTAMPTZ NOT NULL DEFAULT now()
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
        "TRUNCATE synthetic_runs, synthetic_workflows, organizations, users, memberships \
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

/// Seed a workflow directly (creating via the API is now 410).
async fn insert_workflow(pool: &PgPool, org_id: i32, name: &str, interval_seconds: i32) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO synthetic_workflows \
         (org_id, name, interval_seconds, steps_json, is_active, last_run_at) \
         VALUES ($1, $2, $3, $4, TRUE, now()) RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .bind(interval_seconds)
    .bind(r#"[{"name": "health", "method": "GET", "url": "https://example.com/health"}]"#)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn insert_run(pool: &PgPool, workflow_id: i32) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO synthetic_runs (workflow_id, status) VALUES ($1, 'success') RETURNING id",
    )
    .bind(workflow_id)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn workflow_count(pool: &PgPool, org_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM synthetic_workflows WHERE org_id = $1")
        .bind(org_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn run_count(pool: &PgPool, workflow_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM synthetic_runs WHERE workflow_id = $1")
        .bind(workflow_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn workflow_state(
    pool: &PgPool,
    workflow_id: i32,
) -> (String, i32, Option<chrono::DateTime<chrono::Utc>>) {
    sqlx::query_as(
        "SELECT name, interval_seconds, last_run_at FROM synthetic_workflows WHERE id = $1",
    )
    .bind(workflow_id)
    .fetch_one(pool)
    .await
    .unwrap()
}

fn assert_gone(body: &str) {
    assert!(
        body.contains("generated by AI") && body.contains("/dashboard/config"),
        "410 must point at the AI-generation replacement: {body}"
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
    let workflow_id = insert_workflow(&pool, org, "Health check", 300).await;
    insert_run(&pool, workflow_id).await;
    let (name_before, interval_before, last_run_before) = workflow_state(&pool, workflow_id).await;

    // Create: 410 for a valid body and for an invalid one alike (the
    // deprecation gate runs before any body validation or side effects).
    let (status, body) = post(
        &app,
        "/api/v1/workflows",
        bearer(writer),
        r#"{"name": "New flow", "steps": [{"name": "s", "url": "https://example.com"}]}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_gone(&body);
    let (status, _) = post(&app, "/api/v1/workflows", bearer(writer), "{}").await;
    assert_eq!(status, StatusCode::GONE);

    // Update, delete and the manual run-now trigger: 410.
    let (status, body) = patch(
        &app,
        &format!("/api/v1/workflows/{workflow_id}"),
        bearer(writer),
        r#"{"name": "Renamed"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_gone(&body);
    let (status, body) = delete(
        &app,
        &format!("/api/v1/workflows/{workflow_id}"),
        bearer(writer),
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_gone(&body);
    let (status, body) = post(
        &app,
        &format!("/api/v1/workflows/{workflow_id}/run-now"),
        bearer(writer),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_gone(&body);

    // A workflow id that does not exist is still 404, not 410
    // (existence resolution precedes the deprecation gate).
    let (status, _) = patch(
        &app,
        "/api/v1/workflows/999999",
        bearer(writer),
        r#"{"name": "Renamed"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(&app, "/api/v1/workflows/999999", bearer(writer)).await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = post(&app, "/api/v1/workflows/999999/run-now", bearer(writer), "").await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Member writes stay RBAC-gated (403), not 410.
    let (status, _) = post(
        &app,
        "/api/v1/workflows",
        bearer(member),
        r#"{"name": "New flow"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/workflows/{workflow_id}"),
        bearer(member),
        r#"{"name": "Renamed"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/workflows/{workflow_id}"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = post(
        &app,
        &format!("/api/v1/workflows/{workflow_id}/run-now"),
        bearer(member),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // Unauthenticated writes are 401.
    let (status, _) = post(&app, "/api/v1/workflows", vec![], r#"{"name": "New flow"}"#).await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/workflows/{workflow_id}"),
        vec![],
        r#"{"name": "Renamed"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let (status, _) = delete(&app, &format!("/api/v1/workflows/{workflow_id}"), vec![]).await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let (status, _) = post(
        &app,
        &format!("/api/v1/workflows/{workflow_id}/run-now"),
        vec![],
        "",
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    // No side effects: the seeded workflow is unchanged (including
    // `last_run_at`), no new workflow was created, the 410 run-now
    // recorded no `synthetic_runs` row, and reads still work.
    assert_eq!(workflow_count(&pool, org).await, 1);
    assert_eq!(run_count(&pool, workflow_id).await, 1);
    let (name, interval, last_run) = workflow_state(&pool, workflow_id).await;
    assert_eq!(name, name_before);
    assert_eq!(interval, interval_before);
    assert_eq!(last_run, last_run_before);

    let (status, body) = get(
        &app,
        &format!("/api/v1/workflows/{workflow_id}"),
        bearer(writer),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let workflow: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(workflow["name"], serde_json::json!("Health check"));
    assert_eq!(workflow["interval_seconds"], serde_json::json!(300));
    let (status, body) = get(&app, "/api/v1/workflows", bearer(writer)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<Vec<serde_json::Value>>(&body)
            .unwrap()
            .len(),
        1
    );
    let (status, body) = get(
        &app,
        &format!("/api/v1/workflows/{workflow_id}/runs"),
        bearer(writer),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<Vec<serde_json::Value>>(&body)
            .unwrap()
            .len(),
        1
    );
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
    let workflow_id = insert_workflow(&pool, org_a, "Health check", 300).await;
    insert_run(&pool, workflow_id).await;
    let (name_before, interval_before, last_run_before) = workflow_state(&pool, workflow_id).await;

    // Cross-tenant id-scoped writes and run-now: 404 (existence check
    // precedes the 410 deprecation gate), never 410.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/workflows/{workflow_id}"),
        bearer(writer_b),
        r#"{"name": "Hijacked"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/workflows/{workflow_id}"),
        bearer(writer_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = post(
        &app,
        &format!("/api/v1/workflows/{workflow_id}/run-now"),
        bearer(writer_b),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Create has no id to resolve, so a writer in another org gets
    // 410 (still no row created for either org).
    let (status, _) = post(
        &app,
        "/api/v1/workflows",
        bearer(writer_b),
        r#"{"name": "New flow"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);

    // Cross-tenant and nonexistent-workflow reads are 404 too.
    let (status, _) = get(
        &app,
        &format!("/api/v1/workflows/{workflow_id}"),
        bearer(writer_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = get(
        &app,
        &format!("/api/v1/workflows/{workflow_id}/runs"),
        bearer(writer_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = get(&app, "/api/v1/workflows/999999", bearer(writer_a)).await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Nothing changed for Org A, and Org B gained no workflow.
    assert_eq!(workflow_count(&pool, org_a).await, 1);
    assert_eq!(workflow_count(&pool, org_b).await, 0);
    assert_eq!(run_count(&pool, workflow_id).await, 1);
    let (name, interval, last_run) = workflow_state(&pool, workflow_id).await;
    assert_eq!(name, name_before);
    assert_eq!(interval, interval_before);
    assert_eq!(last_run, last_run_before);
}
