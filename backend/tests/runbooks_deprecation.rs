//! R0/R1 deprecation tests for `runbooks`: manual library writes
//! (POST create, PATCH, DELETE on `/api/v1/runbooks`) return
//! `410 Gone` pointing at the copilot `create_runbook` intent, while
//! the list/get reads, incident attach, and run check-off updates
//! keep working so existing runbooks stay usable until the API is
//! removed. Id-scoped writes resolve the org-owned runbook first, so a
//! cross-tenant write is `404`, not `410`, and members still get
//! `403`. A `410` write must not mutate the runbook or record an audit
//! row. The `runbooks` and `incident_runbook_runs` tables are kept:
//! auto-attach on incident open and triage `match_runbooks` still
//! read them.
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
    title TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS runbooks (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    slug TEXT NOT NULL,
    description TEXT,
    steps_json TEXT NOT NULL DEFAULT '[]',
    trigger_monitor_id INTEGER,
    auto_attach BOOLEAN NOT NULL DEFAULT FALSE,
    created_by_id INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (org_id, slug)
);
CREATE TABLE IF NOT EXISTS incident_runbook_runs (
    id SERIAL PRIMARY KEY,
    incident_id INTEGER NOT NULL,
    runbook_id INTEGER NOT NULL,
    completed_steps_json TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'in_progress',
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ,
    UNIQUE (incident_id, runbook_id)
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
        "TRUNCATE audit_logs, incident_runbook_runs, runbooks, incidents, \
         organizations, users, memberships RESTART IDENTITY CASCADE",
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

/// Seed a runbook directly (manual creation via the API is now 410),
/// with one checklist step so run completion can be exercised.
async fn insert_runbook(pool: &PgPool, org_id: i32, name: &str, slug: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO runbooks (org_id, name, slug, steps_json, auto_attach) \
         VALUES ($1, $2, $3, '[{\"title\":\"Check status\"}]', TRUE) RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .bind(slug)
    .fetch_one(pool)
    .await
    .unwrap()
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

async fn runbook_count(pool: &PgPool, org_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM runbooks WHERE org_id = $1")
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

async fn runbook_state(pool: &PgPool, runbook_id: i32) -> (String, String, bool) {
    sqlx::query_as("SELECT name, steps_json, auto_attach FROM runbooks WHERE id = $1")
        .bind(runbook_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

fn assert_gone(body: &str) {
    assert!(
        body.contains("deprecated") && body.contains("copilot"),
        "410 must point at the copilot create_runbook replacement: {body}"
    );
}

#[tokio::test]
async fn manual_writes_are_gone_for_writers_reads_attach_and_runs_still_work() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let writer = insert_user(&pool, "writer@example.com", "Writer").await;
    let member = insert_user(&pool, "member@example.com", "Member").await;
    let org = insert_org(&pool, "Org A", "org-a").await;
    insert_membership(&pool, writer, org, "owner").await;
    insert_membership(&pool, member, org, "member").await;
    let runbook_id = insert_runbook(&pool, org, "API outage", "api-outage").await;
    let before = runbook_state(&pool, runbook_id).await;

    // Create: 410 for a valid body and for an invalid one alike (the
    // deprecation gate runs before any body validation or side effects).
    let (status, body) = post(
        &app,
        "/api/v1/runbooks",
        bearer(writer),
        r#"{"name": "New runbook", "steps": [{"title": "First step"}]}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_gone(&body);
    let (status, _) = post(&app, "/api/v1/runbooks", bearer(writer), "{}").await;
    assert_eq!(status, StatusCode::GONE);

    // Update and delete: 410.
    let (status, body) = patch(
        &app,
        &format!("/api/v1/runbooks/{runbook_id}"),
        bearer(writer),
        r#"{"name": "Renamed"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_gone(&body);
    let (status, body) = delete(
        &app,
        &format!("/api/v1/runbooks/{runbook_id}"),
        bearer(writer),
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_gone(&body);

    // A runbook id that does not exist is still 404, not 410
    // (existence resolution precedes the deprecation gate).
    let (status, _) = patch(
        &app,
        "/api/v1/runbooks/999999",
        bearer(writer),
        r#"{"name": "Renamed"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(&app, "/api/v1/runbooks/999999", bearer(writer)).await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Member writes stay RBAC-gated (403), not 410.
    let (status, _) = post(
        &app,
        "/api/v1/runbooks",
        bearer(member),
        r#"{"name": "New runbook"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/runbooks/{runbook_id}"),
        bearer(member),
        r#"{"name": "Renamed"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/runbooks/{runbook_id}"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // Unauthenticated writes are 401.
    let (status, _) = post(&app, "/api/v1/runbooks", vec![], r#"{"name": "New"}"#).await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/runbooks/{runbook_id}"),
        vec![],
        r#"{"name": "Renamed"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let (status, _) = delete(&app, &format!("/api/v1/runbooks/{runbook_id}"), vec![]).await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    // No side effects: the runbook is unchanged, none was created,
    // and no audit rows were recorded by the gated writes.
    assert_eq!(runbook_count(&pool, org).await, 1);
    assert_eq!(audit_count(&pool).await, 0);
    assert_eq!(runbook_state(&pool, runbook_id).await, before);

    // Reads still work: list and get by id.
    let (status, body) = get(&app, "/api/v1/runbooks", bearer(writer)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let rows: Vec<serde_json::Value> = serde_json::from_str(&body).unwrap();
    assert_eq!(rows.len(), 1);
    assert_eq!(rows[0]["name"], serde_json::json!("API outage"));
    assert_eq!(rows[0]["slug"], serde_json::json!("api-outage"));
    let (status, body) = get(
        &app,
        &format!("/api/v1/runbooks/{runbook_id}"),
        bearer(writer),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["id"],
        serde_json::json!(runbook_id)
    );

    // Attach is an incident action, not a library write: it still
    // works (201, then 409 on a duplicate), and the run can still be
    // checked off to completion. Both record audit rows.
    let incident_id = insert_incident(&pool, org).await;
    let attach_path = format!("/api/v1/incidents/{incident_id}/runbooks/{runbook_id}/attach");
    let (status, body) = post(&app, &attach_path, bearer(writer), "").await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let run: serde_json::Value = serde_json::from_str(&body).unwrap();
    let run_id = run["id"].as_i64().unwrap();
    assert_eq!(run["status"], serde_json::json!("in_progress"));
    let (status, _) = post(&app, &attach_path, bearer(writer), "").await;
    assert_eq!(status, StatusCode::CONFLICT);

    let (status, body) = get(
        &app,
        &format!("/api/v1/incidents/{incident_id}/runbooks"),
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

    let (status, body) = patch(
        &app,
        &format!("/api/v1/incidents/{incident_id}/runbooks/{run_id}"),
        bearer(writer),
        r#"{"completed_steps": [0]}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let run: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(run["status"], serde_json::json!("completed"));
    assert!(run["completed_at"].is_string());
    assert_eq!(audit_count(&pool).await, 2);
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
    let runbook_id = insert_runbook(&pool, org_a, "API outage", "api-outage").await;
    let incident_b = insert_incident(&pool, org_b).await;
    let before = runbook_state(&pool, runbook_id).await;

    // Cross-tenant id-scoped writes: 404 (existence check precedes
    // the 410 deprecation gate), never 410 — including attach and get.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/runbooks/{runbook_id}"),
        bearer(writer_b),
        r#"{"name": "Hijacked"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/runbooks/{runbook_id}"),
        bearer(writer_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = get(
        &app,
        &format!("/api/v1/runbooks/{runbook_id}"),
        bearer(writer_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = post(
        &app,
        &format!("/api/v1/incidents/{incident_b}/runbooks/{runbook_id}/attach"),
        bearer(writer_b),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Create has no id to resolve, so a writer in another org gets
    // 410 (still no row created for either org).
    let (status, _) = post(
        &app,
        "/api/v1/runbooks",
        bearer(writer_b),
        r#"{"name": "New runbook"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);

    // Cross-tenant reads are isolated: Org B sees its own empty list.
    let (status, body) = get(&app, "/api/v1/runbooks", bearer(writer_b)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<Vec<serde_json::Value>>(&body)
            .unwrap()
            .len(),
        0
    );

    // Nothing changed for Org A, and Org B gained no runbook or audit row.
    assert_eq!(runbook_count(&pool, org_a).await, 1);
    assert_eq!(runbook_count(&pool, org_b).await, 0);
    assert_eq!(audit_count(&pool).await, 0);
    assert_eq!(runbook_state(&pool, runbook_id).await, before);
}
