//! R0/R1 deprecation tests for `slos` and `sla_policies`: manual
//! writes (POST create, PATCH, DELETE) return `410 Gone` pointing at
//! the copilot `create_slo` / `create_sla_policy` intents, while the
//! list/get reads and error-budget views keep working so existing
//! SLOs and SLA policies stay usable until the API is removed.
//! Id-scoped writes resolve the org-owned row first, so a cross-tenant
//! write is `404`, not `410`, and members still get `403`. A `410`
//! write must not mutate the row or record an audit row. The
//! `slo_targets` and `sla_policies` tables are kept: worker/analytics/
//! scorecards/dashboards still read them.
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
CREATE TABLE IF NOT EXISTS monitors (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    interval_seconds INTEGER NOT NULL DEFAULT 60,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_status TEXT,
    last_latency_ms INTEGER,
    last_checked_at TIMESTAMPTZ,
    escalation_policy_id INTEGER,
    group_id INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS check_results (
    id SERIAL PRIMARY KEY,
    monitor_id INTEGER NOT NULL,
    status TEXT NOT NULL,
    region TEXT NOT NULL DEFAULT 'us-east',
    latency_ms INTEGER,
    status_code INTEGER,
    error_message TEXT,
    assertion_error TEXT,
    ssl_expiry_days INTEGER,
    checked_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS slo_targets (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    monitor_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    target_pct DOUBLE PRECISION NOT NULL,
    window_days INTEGER NOT NULL DEFAULT 30,
    burn_rate_threshold DOUBLE PRECISION NOT NULL DEFAULT 2.0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (monitor_id, name)
);
CREATE TABLE IF NOT EXISTS sla_policies (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    severity TEXT NOT NULL,
    ack_target_minutes INTEGER NOT NULL DEFAULT 15,
    resolve_target_minutes INTEGER NOT NULL DEFAULT 120,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (org_id, severity)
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
        "TRUNCATE audit_logs, sla_policies, slo_targets, check_results, \
         monitors, organizations, users, memberships RESTART IDENTITY CASCADE",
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

async fn insert_monitor(pool: &PgPool, org_id: i32, name: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO monitors (org_id, name, url) VALUES ($1, $2, 'https://example.test') \
         RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .fetch_one(pool)
    .await
    .unwrap()
}

/// Seed an SLO directly (manual creation via the API is now 410).
async fn insert_slo(pool: &PgPool, org_id: i32, monitor_id: i32) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO slo_targets (org_id, monitor_id, name, target_pct, window_days, \
         burn_rate_threshold) VALUES ($1, $2, 'Avail', 99.9, 30, 2.0) RETURNING id",
    )
    .bind(org_id)
    .bind(monitor_id)
    .fetch_one(pool)
    .await
    .unwrap()
}

/// Seed an SLA policy directly (manual creation via the API is now 410).
async fn insert_sla_policy(pool: &PgPool, org_id: i32) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO sla_policies (org_id, severity, ack_target_minutes, \
         resolve_target_minutes) VALUES ($1, 'critical', 15, 120) RETURNING id",
    )
    .bind(org_id)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn slo_count(pool: &PgPool, org_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM slo_targets WHERE org_id = $1")
        .bind(org_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn sla_policy_count(pool: &PgPool, org_id: i32) -> i64 {
    sqlx::query_scalar("SELECT COUNT(*) FROM sla_policies WHERE org_id = $1")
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

async fn slo_state(pool: &PgPool, slo_id: i32) -> (String, f64, i32, f64) {
    sqlx::query_as(
        "SELECT name, target_pct, window_days, burn_rate_threshold FROM slo_targets WHERE id = $1",
    )
    .bind(slo_id)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn sla_policy_state(pool: &PgPool, policy_id: i32) -> (String, i32, i32) {
    sqlx::query_as(
        "SELECT severity, ack_target_minutes, resolve_target_minutes FROM sla_policies \
         WHERE id = $1",
    )
    .bind(policy_id)
    .fetch_one(pool)
    .await
    .unwrap()
}

fn assert_gone(body: &str) {
    assert!(
        body.contains("deprecated") && body.contains("copilot"),
        "410 must point at the copilot replacement: {body}"
    );
}

#[tokio::test]
async fn slo_manual_writes_are_gone_for_writers_list_still_works() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let writer = insert_user(&pool, "writer@example.com", "Writer").await;
    let member = insert_user(&pool, "member@example.com", "Member").await;
    let org = insert_org(&pool, "Org A", "org-a").await;
    insert_membership(&pool, writer, org, "owner").await;
    insert_membership(&pool, member, org, "member").await;
    let monitor = insert_monitor(&pool, org, "api").await;
    let slo_id = insert_slo(&pool, org, monitor).await;
    let before = slo_state(&pool, slo_id).await;

    // Create: 410 for a valid body and for an invalid one alike (the
    // deprecation gate runs before any body validation or side effects).
    let (status, body) = post(
        &app,
        "/api/v1/slos",
        bearer(writer),
        &format!(r#"{{"name": "New", "monitor_id": {monitor}, "target_pct": 99.5}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_gone(&body);
    let (status, _) = post(&app, "/api/v1/slos", bearer(writer), "{}").await;
    assert_eq!(status, StatusCode::GONE);

    // Update and delete: 410.
    let (status, body) = patch(
        &app,
        &format!("/api/v1/slos/{slo_id}"),
        bearer(writer),
        r#"{"name": "Renamed"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_gone(&body);
    let (status, body) = delete(&app, &format!("/api/v1/slos/{slo_id}"), bearer(writer)).await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_gone(&body);

    // An SLO id that does not exist is still 404, not 410
    // (existence resolution precedes the deprecation gate).
    let (status, _) = patch(
        &app,
        "/api/v1/slos/999999",
        bearer(writer),
        r#"{"name": "Renamed"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(&app, "/api/v1/slos/999999", bearer(writer)).await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Member writes stay RBAC-gated (403), not 410.
    let (status, _) = post(
        &app,
        "/api/v1/slos",
        bearer(member),
        &format!(r#"{{"name": "New", "monitor_id": {monitor}, "target_pct": 99.5}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/slos/{slo_id}"),
        bearer(member),
        r#"{"name": "Renamed"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = delete(&app, &format!("/api/v1/slos/{slo_id}"), bearer(member)).await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // Unauthenticated writes are 401.
    let (status, _) = post(&app, "/api/v1/slos", vec![], "{}").await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/slos/{slo_id}"),
        vec![],
        r#"{"name": "Renamed"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let (status, _) = delete(&app, &format!("/api/v1/slos/{slo_id}"), vec![]).await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    // No side effects: the SLO is unchanged, none was created, and no
    // audit rows were recorded by the gated writes.
    assert_eq!(slo_count(&pool, org).await, 1);
    assert_eq!(audit_count(&pool).await, 0);
    assert_eq!(slo_state(&pool, slo_id).await, before);

    // The list read still works and computes error-budget metrics:
    // 99.9% over 30 days with no check results is a full 43.2-minute
    // budget in a healthy state.
    let (status, body) = get(&app, "/api/v1/slos", bearer(writer)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let rows: Vec<serde_json::Value> = serde_json::from_str(&body).unwrap();
    assert_eq!(rows.len(), 1);
    assert_eq!(rows[0]["name"], serde_json::json!("Avail"));
    assert_eq!(rows[0]["monitor_name"], serde_json::json!("api"));
    assert_eq!(
        rows[0]["error_budget_total_minutes"],
        serde_json::json!(43.2)
    );
    assert_eq!(
        rows[0]["error_budget_remaining_minutes"],
        serde_json::json!(43.2)
    );
    assert_eq!(rows[0]["status"], serde_json::json!("healthy"));
    assert!(rows[0]["current_uptime_pct"].is_null());
}

#[tokio::test]
async fn sla_manual_writes_are_gone_for_writers_reads_still_work() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let writer = insert_user(&pool, "writer@example.com", "Writer").await;
    let member = insert_user(&pool, "member@example.com", "Member").await;
    let org = insert_org(&pool, "Org A", "org-a").await;
    insert_membership(&pool, writer, org, "owner").await;
    insert_membership(&pool, member, org, "member").await;
    let policy_id = insert_sla_policy(&pool, org).await;
    let before = sla_policy_state(&pool, policy_id).await;

    // Create: 410 even for a duplicate severity (the gate runs before
    // the uniqueness probe) and for an invalid body alike.
    let (status, body) = post(
        &app,
        "/api/v1/sla-policies",
        bearer(writer),
        r#"{"severity": "critical"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_gone(&body);
    let (status, _) = post(&app, "/api/v1/sla-policies", bearer(writer), "{}").await;
    assert_eq!(status, StatusCode::GONE);

    // Patch and delete: 410.
    let (status, body) = patch(
        &app,
        &format!("/api/v1/sla-policies/{policy_id}"),
        bearer(writer),
        r#"{"ack_target_minutes": 30}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_gone(&body);
    let (status, body) = delete(
        &app,
        &format!("/api/v1/sla-policies/{policy_id}"),
        bearer(writer),
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert_gone(&body);

    // A policy id that does not exist is still 404, not 410.
    let (status, _) = patch(
        &app,
        "/api/v1/sla-policies/999999",
        bearer(writer),
        r#"{"ack_target_minutes": 30}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(&app, "/api/v1/sla-policies/999999", bearer(writer)).await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Member writes stay RBAC-gated (403), not 410.
    let (status, _) = post(
        &app,
        "/api/v1/sla-policies",
        bearer(member),
        r#"{"severity": "major"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/sla-policies/{policy_id}"),
        bearer(member),
        r#"{"ack_target_minutes": 30}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/sla-policies/{policy_id}"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // Unauthenticated writes are 401.
    let (status, _) = post(&app, "/api/v1/sla-policies", vec![], "{}").await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/sla-policies/{policy_id}"),
        vec![],
        r#"{"ack_target_minutes": 30}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let (status, _) = delete(&app, &format!("/api/v1/sla-policies/{policy_id}"), vec![]).await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    // No side effects: the policy is unchanged, none was created, and
    // no audit rows were recorded by the gated writes.
    assert_eq!(sla_policy_count(&pool, org).await, 1);
    assert_eq!(audit_count(&pool).await, 0);
    assert_eq!(sla_policy_state(&pool, policy_id).await, before);

    // List and get-by-id reads still work.
    let (status, body) = get(&app, "/api/v1/sla-policies", bearer(writer)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let rows: Vec<serde_json::Value> = serde_json::from_str(&body).unwrap();
    assert_eq!(rows.len(), 1);
    assert_eq!(rows[0]["severity"], serde_json::json!("critical"));
    let (status, body) = get(
        &app,
        &format!("/api/v1/sla-policies/{policy_id}"),
        bearer(writer),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["id"],
        serde_json::json!(policy_id)
    );
    let (status, _) = get(&app, "/api/v1/sla-policies/999999", bearer(writer)).await;
    assert_eq!(status, StatusCode::NOT_FOUND);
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
    let monitor = insert_monitor(&pool, org_a, "api").await;
    let slo_id = insert_slo(&pool, org_a, monitor).await;
    let policy_id = insert_sla_policy(&pool, org_a).await;
    let slo_before = slo_state(&pool, slo_id).await;
    let policy_before = sla_policy_state(&pool, policy_id).await;

    // Cross-tenant id-scoped writes: 404 (existence check precedes the
    // 410 deprecation gate), never 410 — for SLOs and SLA policies.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/slos/{slo_id}"),
        bearer(writer_b),
        r#"{"name": "Hijacked"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(&app, &format!("/api/v1/slos/{slo_id}"), bearer(writer_b)).await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/sla-policies/{policy_id}"),
        bearer(writer_b),
        r#"{"ack_target_minutes": 99}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/sla-policies/{policy_id}"),
        bearer(writer_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = get(
        &app,
        &format!("/api/v1/sla-policies/{policy_id}"),
        bearer(writer_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Create has no id to resolve, so a writer in another org gets 410
    // (still no row created for either org).
    let (status, _) = post(
        &app,
        "/api/v1/slos",
        bearer(writer_b),
        &format!(r#"{{"name": "New", "monitor_id": {monitor}, "target_pct": 99.5}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    let (status, _) = post(
        &app,
        "/api/v1/sla-policies",
        bearer(writer_b),
        r#"{"severity": "major"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);

    // Cross-tenant reads are isolated: Org B sees its own empty lists.
    let (status, body) = get(&app, "/api/v1/slos", bearer(writer_b)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<Vec<serde_json::Value>>(&body)
            .unwrap()
            .len(),
        0
    );
    let (status, body) = get(&app, "/api/v1/sla-policies", bearer(writer_b)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<Vec<serde_json::Value>>(&body)
            .unwrap()
            .len(),
        0
    );

    // Nothing changed for Org A, and Org B gained no rows or audit rows.
    assert_eq!(slo_count(&pool, org_a).await, 1);
    assert_eq!(slo_count(&pool, org_b).await, 0);
    assert_eq!(sla_policy_count(&pool, org_a).await, 1);
    assert_eq!(sla_policy_count(&pool, org_b).await, 0);
    assert_eq!(audit_count(&pool).await, 0);
    assert_eq!(slo_state(&pool, slo_id).await, slo_before);
    assert_eq!(sla_policy_state(&pool, policy_id).await, policy_before);
}
