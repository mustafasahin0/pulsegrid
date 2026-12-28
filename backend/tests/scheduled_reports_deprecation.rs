//! M7 R1 deprecation tests for `scheduled_reports`: create (POST),
//! update (PATCH), delete (DELETE) and the manual run trigger
//! (`POST /{id}/run`) return `410 Gone` pointing at AI briefings,
//! while list/get/runs keep working so existing schedules and their
//! history stay exportable until M8 removes the API. Id-scoped writes
//! resolve the org-owned report first, so a cross-tenant write is
//! `404`, not `410`, and members still get `403`. The 410 paths write
//! nothing: no new report, no field change, no `report_runs` row.
//! The worker `reports` sweep and `core::reports` engine are untouched
//! — existing schedules keep firing.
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
CREATE TABLE IF NOT EXISTS scheduled_reports (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    cadence TEXT NOT NULL,
    report_type TEXT NOT NULL,
    recipients_json TEXT NOT NULL DEFAULT '[]',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_sent_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS report_runs (
    id SERIAL PRIMARY KEY,
    report_id INTEGER NOT NULL REFERENCES scheduled_reports(id) ON DELETE CASCADE,
    period_start TIMESTAMPTZ NOT NULL,
    period_end TIMESTAMPTZ NOT NULL,
    summary_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'completed',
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
        "TRUNCATE report_runs, scheduled_reports, organizations, users, memberships \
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

/// Seed a report directly (creating via the API is now 410).
async fn insert_report(pool: &PgPool, org_id: i32, name: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO scheduled_reports (org_id, name, cadence, report_type, recipients_json) \
         VALUES ($1, $2, 'weekly', 'uptime_summary', '[\"ops@example.com\"]') RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn insert_run(pool: &PgPool, report_id: i32) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO report_runs (report_id, period_start, period_end, summary_json, status) \
         VALUES ($1, now() - interval '7 days', now(), '{}', 'completed') RETURNING id",
    )
    .bind(report_id)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn report_count(pool: &PgPool, org_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM scheduled_reports WHERE org_id = $1")
        .bind(org_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn run_count(pool: &PgPool, report_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM report_runs WHERE report_id = $1")
        .bind(report_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

fn assert_gone(body: &str) {
    assert!(
        body.contains("AI briefings") && body.contains("/dashboard/reports#ai-briefings"),
        "410 must point at the AI briefings replacement: {body}"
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
    let report_id = insert_report(&pool, org, "Weekly").await;
    let _run_id = insert_run(&pool, report_id).await;

    // Create: 410 for a valid body and for an invalid one alike (the
    // deprecation gate runs before any body validation or side effects).
    let (status, body) = post(
        &app,
        "/api/v1/scheduled-reports",
        bearer(writer),
        r#"{"name": "Monthly", "cadence": "monthly", "report_type": "slo_compliance", "recipients": ["ops@example.com"]}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_gone(&body);
    let (status, _) = post(&app, "/api/v1/scheduled-reports", bearer(writer), "{}").await;
    assert_eq!(status, StatusCode::GONE);

    // Update, delete and manual run: 410.
    let (status, body) = patch(
        &app,
        &format!("/api/v1/scheduled-reports/{report_id}"),
        bearer(writer),
        r#"{"name": "Renamed"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_gone(&body);
    let (status, body) = delete(
        &app,
        &format!("/api/v1/scheduled-reports/{report_id}"),
        bearer(writer),
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_gone(&body);
    let (status, body) = post(
        &app,
        &format!("/api/v1/scheduled-reports/{report_id}/run"),
        bearer(writer),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_gone(&body);

    // A report id that does not exist is still 404, not 410
    // (existence resolution precedes the deprecation gate).
    let (status, _) = patch(
        &app,
        "/api/v1/scheduled-reports/999999",
        bearer(writer),
        r#"{"name": "Renamed"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(&app, "/api/v1/scheduled-reports/999999", bearer(writer)).await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = post(
        &app,
        "/api/v1/scheduled-reports/999999/run",
        bearer(writer),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Member writes stay RBAC-gated (403), not 410.
    let (status, _) = post(
        &app,
        "/api/v1/scheduled-reports",
        bearer(member),
        r#"{"name": "Monthly", "cadence": "monthly", "report_type": "slo_compliance", "recipients": []}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/scheduled-reports/{report_id}"),
        bearer(member),
        r#"{"name": "Renamed"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/scheduled-reports/{report_id}"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = post(
        &app,
        &format!("/api/v1/scheduled-reports/{report_id}/run"),
        bearer(member),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // Unauthenticated writes are 401.
    let (status, _) = post(
        &app,
        "/api/v1/scheduled-reports",
        vec![],
        r#"{"name": "Monthly"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/scheduled-reports/{report_id}"),
        vec![],
        r#"{"name": "Renamed"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/scheduled-reports/{report_id}"),
        vec![],
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let (status, _) = post(
        &app,
        &format!("/api/v1/scheduled-reports/{report_id}/run"),
        vec![],
        "",
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    // No mutation happened: the seeded report is unchanged, no new
    // report was created, and no run was recorded by the 410s.
    assert_eq!(report_count(&pool, org).await, 1);
    assert_eq!(run_count(&pool, report_id).await, 1);
    let (status, body) = get(
        &app,
        &format!("/api/v1/scheduled-reports/{report_id}"),
        bearer(writer),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let report: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(report["name"], serde_json::json!("Weekly"));
    assert_eq!(report["is_active"], serde_json::json!(true));
    assert_eq!(report["last_sent_at"], serde_json::Value::Null);
    let (status, body) = get(&app, "/api/v1/scheduled-reports", bearer(writer)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<Vec<serde_json::Value>>(&body)
            .unwrap()
            .len(),
        1
    );
    let (status, body) = get(
        &app,
        &format!("/api/v1/scheduled-reports/{report_id}/runs"),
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
    let report_id = insert_report(&pool, org_a, "Weekly").await;

    // Cross-tenant id-scoped writes: 404 (existence check precedes
    // the 410 deprecation gate), never 410.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/scheduled-reports/{report_id}"),
        bearer(writer_b),
        r#"{"name": "Hijacked"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/scheduled-reports/{report_id}"),
        bearer(writer_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = post(
        &app,
        &format!("/api/v1/scheduled-reports/{report_id}/run"),
        bearer(writer_b),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Create has no id to resolve, so a writer in another org gets
    // 410 (still no row created for either org).
    let (status, _) = post(
        &app,
        "/api/v1/scheduled-reports",
        bearer(writer_b),
        r#"{"name": "Monthly"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);

    // Cross-tenant and nonexistent-report reads are 404 too.
    let (status, _) = get(
        &app,
        &format!("/api/v1/scheduled-reports/{report_id}"),
        bearer(writer_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = get(
        &app,
        &format!("/api/v1/scheduled-reports/{report_id}/runs"),
        bearer(writer_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = get(&app, "/api/v1/scheduled-reports/999999", bearer(writer_a)).await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Nothing changed for Org A, and Org B gained no report or run.
    assert_eq!(report_count(&pool, org_a).await, 1);
    assert_eq!(report_count(&pool, org_b).await, 0);
    assert_eq!(run_count(&pool, report_id).await, 0);
}
