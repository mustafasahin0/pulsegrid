//! R0/R1 deprecation coverage for the manual service-catalog write surface.
//!
//! `POST /api/v1/services`, `PATCH /api/v1/services/{id}` and
//! `DELETE /api/v1/services/{id}` now return `410 Gone` (manual-surface
//! retirement, plan A8) while reads, the service graph, monitor links and
//! dependency edges stay live, and the copilot / ai_config write paths keep
//! working through their internal helpers. This binary pins the HTTP
//! boundary: a member gets `403`, a writer gets `410`, an unknown or
//! cross-tenant id gets `404` (never `410`, so existence is not leaked by
//! the ordering), and the `410` path has no side effects (no new rows, no
//! edits, no audit rows).
//!
//! The `ai_config::approve_ai_cluster` path is exercised explicitly: it
//! inserts services and links directly (not through the gated HTTP
//! handlers), so approving a draft proposal must still create a service
//! and its monitor links after the deprecation.
//!
//! Postgres-gated: tests no-op unless `TEST_DATABASE_URL` is set, using a
//! per-binary isolated database (see `per_binary_pool`).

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

const SECRET: &str = "services-deprecation-test-secret-0123456789abcdef";

static LOCK: Mutex<()> = Mutex::const_new(());

const SCHEMA: &str = r#"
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
    user_id INTEGER NOT NULL REFERENCES users(id),
    org_id INTEGER NOT NULL REFERENCES organizations(id),
    role TEXT NOT NULL,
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
    service_id INTEGER NOT NULL REFERENCES services(id) ON DELETE CASCADE,
    monitor_id INTEGER NOT NULL REFERENCES monitors(id) ON DELETE CASCADE,
    PRIMARY KEY (service_id, monitor_id)
);
CREATE TABLE IF NOT EXISTS service_dependencies (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    service_id INTEGER NOT NULL REFERENCES services(id) ON DELETE CASCADE,
    depends_on_service_id INTEGER NOT NULL REFERENCES services(id) ON DELETE CASCADE,
    relationship_type TEXT NOT NULL DEFAULT 'hard',
    UNIQUE (service_id, depends_on_service_id)
);
CREATE TABLE IF NOT EXISTS ai_cluster_proposals (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id),
    created_by INTEGER NOT NULL REFERENCES users(id),
    clusters JSONB NOT NULL,
    status VARCHAR(16) NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'approved', 'discarded')),
    fallback BOOLEAN NOT NULL DEFAULT false,
    fallback_reason TEXT,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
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
"#;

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
        "TRUNCATE ai_cluster_proposals, service_dependencies, service_monitors, \
         services, monitors, audit_logs, organizations, users, memberships \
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
) -> (StatusCode, serde_json::Value) {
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
    let value = serde_json::from_slice(&bytes).unwrap_or(serde_json::Value::Null);
    (status, value)
}

async fn get(
    app: &axum::Router,
    path: &str,
    headers: Vec<(&str, String)>,
) -> (StatusCode, serde_json::Value) {
    request(app, Method::GET, path, headers, None).await
}

async fn post(
    app: &axum::Router,
    path: &str,
    headers: Vec<(&str, String)>,
    body: serde_json::Value,
) -> (StatusCode, serde_json::Value) {
    request(app, Method::POST, path, headers, Some(body.to_string())).await
}

async fn patch(
    app: &axum::Router,
    path: &str,
    headers: Vec<(&str, String)>,
    body: serde_json::Value,
) -> (StatusCode, serde_json::Value) {
    request(app, Method::PATCH, path, headers, Some(body.to_string())).await
}

async fn delete(
    app: &axum::Router,
    path: &str,
    headers: Vec<(&str, String)>,
) -> (StatusCode, serde_json::Value) {
    request(app, Method::DELETE, path, headers, None).await
}

async fn seed_org(pool: &PgPool, slug: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO organizations (name, slug) VALUES ($1, $2) RETURNING id",
    )
    .bind(format!("Org {slug}"))
    .bind(slug)
    .fetch_one(pool)
    .await
    .expect("org")
}

async fn seed_user(pool: &PgPool, email: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO users (email, hashed_password) VALUES ($1, 'x') RETURNING id",
    )
    .bind(email)
    .fetch_one(pool)
    .await
    .expect("user")
}

async fn seed_member(pool: &PgPool, user_id: i32, org_id: i32, role: &str) {
    sqlx::query(
        "INSERT INTO memberships (user_id, org_id, role) VALUES ($1, $2, $3) \
         ON CONFLICT (user_id, org_id) DO NOTHING",
    )
    .bind(user_id)
    .bind(org_id)
    .bind(role)
    .execute(pool)
    .await
    .expect("membership");
}

async fn seed_service(pool: &PgPool, org_id: i32, name: &str, slug: &str, tier: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO services (org_id, name, slug, tier) VALUES ($1, $2, $3, $4) RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .bind(slug)
    .bind(tier)
    .fetch_one(pool)
    .await
    .expect("service")
}

async fn seed_monitor(pool: &PgPool, org_id: i32, name: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO monitors (org_id, name, monitor_type, url) VALUES ($1, $2, 'http', $3) RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .bind(format!(
        "https://{}.example.com",
        name.to_lowercase().replace(' ', "-")
    ))
    .fetch_one(pool)
    .await
    .expect("monitor")
}

async fn service_count(pool: &PgPool, org_id: i32) -> i64 {
    sqlx::query_scalar::<_, i64>("SELECT COUNT(*) FROM services WHERE org_id = $1")
        .bind(org_id)
        .fetch_one(pool)
        .await
        .expect("count")
}

async fn audit_count(pool: &PgPool, org_id: i32) -> i64 {
    sqlx::query_scalar::<_, i64>("SELECT COUNT(*) FROM audit_logs WHERE org_id = $1")
        .bind(org_id)
        .fetch_one(pool)
        .await
        .expect("audit count")
}

fn assert_gone(body: &serde_json::Value) {
    let text = serde_json::to_string(body)
        .unwrap_or_default()
        .to_lowercase();
    assert!(
        text.contains("deprecated"),
        "410 body must say deprecated: {body}"
    );
    assert!(
        text.contains("copilot"),
        "410 body must point at the copilot: {body}"
    );
}

#[tokio::test]
async fn manual_writes_are_gone_for_writers_reads_still_work() {
    let Some((pool, app)) = setup().await else {
        eprintln!("TEST_DATABASE_URL unset — skipping");
        return;
    };
    let _guard = LOCK.lock().await;
    let org_id = seed_org(&pool, "svc-gone-a").await;
    let owner_id = seed_user(&pool, "svc-owner-a@example.com").await;
    let member_id = seed_user(&pool, "svc-member-a@example.com").await;
    seed_member(&pool, owner_id, org_id, "owner").await;
    seed_member(&pool, member_id, org_id, "member").await;

    let service_id = seed_service(&pool, org_id, "Checkout", "checkout", "critical").await;

    // Writer create → 410 with a valid body, and with an invalid body (the
    // gate must fire before body validation/mutation).
    let (status, body) = post(
        &app,
        "/api/v1/services",
        bearer(owner_id),
        serde_json::json!({"name": "Payments", "slug": "payments", "tier": "standard"}),
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "create: {body}");
    assert_gone(&body);
    let (status, body) = post(
        &app,
        "/api/v1/services",
        bearer(owner_id),
        serde_json::json!({}),
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "create with empty body: {body}");

    // Writer update → 410, service unchanged.
    let (status, body) = patch(
        &app,
        &format!("/api/v1/services/{service_id}"),
        bearer(owner_id),
        serde_json::json!({"name": "Renamed", "tier": "standard"}),
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "update: {body}");
    assert_gone(&body);

    // Writer delete → 410, service still present.
    let (status, body) = delete(
        &app,
        &format!("/api/v1/services/{service_id}"),
        bearer(owner_id),
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "delete: {body}");
    assert_gone(&body);
    assert_eq!(service_count(&pool, org_id).await, 1);

    // Unknown id → 404 (existence check precedes the 410).
    let (status, _) = patch(
        &app,
        "/api/v1/services/999999",
        bearer(owner_id),
        serde_json::json!({"name": "X"}),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(&app, "/api/v1/services/999999", bearer(owner_id)).await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Member → 403 on all three writes (role check precedes the 410).
    let (status, _) = post(
        &app,
        "/api/v1/services",
        bearer(member_id),
        serde_json::json!({"name": "Payments"}),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/services/{service_id}"),
        bearer(member_id),
        serde_json::json!({"name": "Renamed"}),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/services/{service_id}"),
        bearer(member_id),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // Unauthenticated → 401.
    let (status, _) = post(
        &app,
        "/api/v1/services",
        vec![],
        serde_json::json!({"name": "Payments"}),
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    // Reads still work: list and get return the seeded service unchanged.
    let (status, body) = get(&app, "/api/v1/services", bearer(owner_id)).await;
    assert_eq!(status, StatusCode::OK, "list: {body}");
    let items = body.as_array().expect("list items");
    assert_eq!(items.len(), 1);
    assert_eq!(items[0]["name"], "Checkout");
    assert_eq!(items[0]["slug"], "checkout");
    assert_eq!(items[0]["tier"], "critical");

    let (status, body) = get(
        &app,
        &format!("/api/v1/services/{service_id}"),
        bearer(owner_id),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "get: {body}");
    assert_eq!(body["name"], "Checkout");
    assert_eq!(body["tier"], "critical");

    // Service graph stays live (single seeded service, no edges).
    let (status, body) = get(&app, "/api/v1/services/graph", bearer(owner_id)).await;
    assert_eq!(status, StatusCode::OK, "graph: {body}");
    assert_eq!(body["nodes"].as_array().map(Vec::len), Some(1));
    assert_eq!(body["edges"].as_array().map(Vec::len), Some(0));

    // No side effects from any gated write: one service, no audit rows.
    assert_eq!(service_count(&pool, org_id).await, 1);
    assert_eq!(audit_count(&pool, org_id).await, 0);
}

#[tokio::test]
async fn cross_tenant_writes_are_not_found_not_gone() {
    let Some((pool, app)) = setup().await else {
        eprintln!("TEST_DATABASE_URL unset — skipping");
        return;
    };
    let _guard = LOCK.lock().await;
    let org_a = seed_org(&pool, "svc-gone-org-a").await;
    let org_b = seed_org(&pool, "svc-gone-org-b").await;
    let a_id = seed_user(&pool, "svc-owner-a-org@example.com").await;
    let b_id = seed_user(&pool, "svc-owner-b@example.com").await;
    seed_member(&pool, a_id, org_a, "owner").await;
    seed_member(&pool, b_id, org_b, "owner").await;

    let service_id = seed_service(&pool, org_a, "Checkout", "checkout", "critical").await;

    // Org B's writer patching/deleting/reading Org A's service → 404, not 410.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/services/{service_id}"),
        bearer(b_id),
        serde_json::json!({"name": "Stolen"}),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/services/{service_id}"),
        bearer(b_id),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = get(
        &app,
        &format!("/api/v1/services/{service_id}"),
        bearer(b_id),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Org B's list is empty and its own create is 410 (role passes, then gate).
    let (status, body) = get(&app, "/api/v1/services", bearer(b_id)).await;
    assert_eq!(status, StatusCode::OK);
    assert!(body.as_array().is_some_and(Vec::is_empty));
    let (status, body) = post(
        &app,
        "/api/v1/services",
        bearer(b_id),
        serde_json::json!({"name": "B Service"}),
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "org B create: {body}");
    assert_gone(&body);

    // Org A's service is untouched and no audit rows were written for either org.
    let (status, body) = get(
        &app,
        &format!("/api/v1/services/{service_id}"),
        bearer(a_id),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(body["name"], "Checkout");
    assert_eq!(service_count(&pool, org_a).await, 1);
    assert_eq!(audit_count(&pool, org_a).await, 0);
    assert_eq!(audit_count(&pool, org_b).await, 0);
}

#[tokio::test]
async fn ai_cluster_approve_still_creates_services() {
    let Some((pool, app)) = setup().await else {
        eprintln!("TEST_DATABASE_URL unset — skipping");
        return;
    };
    let _guard = LOCK.lock().await;
    let org_id = seed_org(&pool, "svc-cluster-a").await;
    let owner_id = seed_user(&pool, "svc-cluster-owner@example.com").await;
    let member_id = seed_user(&pool, "svc-cluster-member@example.com").await;
    seed_member(&pool, owner_id, org_id, "owner").await;
    seed_member(&pool, member_id, org_id, "member").await;

    let m1 = seed_monitor(&pool, org_id, "API").await;
    let m2 = seed_monitor(&pool, org_id, "Worker").await;
    let proposal_id = sqlx::query_scalar::<_, i32>(
        "INSERT INTO ai_cluster_proposals (org_id, created_by, clusters, status, expires_at) \
         VALUES ($1, $2, $3::jsonb, 'draft', now() + interval '1 hour') RETURNING id",
    )
    .bind(org_id)
    .bind(owner_id)
    .bind(
        serde_json::json!([{
            "suggested_name": "API Cluster",
            "monitor_ids": [m1, m2],
            "evidence": ["same hostname pattern"],
        }])
        .to_string(),
    )
    .fetch_one(&pool)
    .await
    .expect("proposal");

    // Member may not approve (pre-existing RBAC, unchanged by the deprecation).
    let (status, body) = post(
        &app,
        &format!("/api/v1/ai-config/clusters/{proposal_id}/approve"),
        bearer(member_id),
        serde_json::json!({}),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN, "member approve: {body}");
    assert_eq!(service_count(&pool, org_id).await, 0);

    // Owner approves: the ai_config path writes directly, bypassing the gated
    // HTTP service handlers, so the service and links must be created.
    let (status, body) = post(
        &app,
        &format!("/api/v1/ai-config/clusters/{proposal_id}/approve"),
        bearer(owner_id),
        serde_json::json!({}),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "approve: {body}");

    let (status, body) = get(&app, "/api/v1/services", bearer(owner_id)).await;
    assert_eq!(status, StatusCode::OK, "list after approve: {body}");
    let items = body.as_array().expect("list items");
    assert_eq!(
        items.len(),
        1,
        "approve should create exactly one service: {body}"
    );
    assert_eq!(items[0]["name"], "API Cluster");
    let created_id = items[0]["id"].as_i64().expect("created id");

    let links =
        sqlx::query_scalar::<_, i64>("SELECT COUNT(*) FROM service_monitors WHERE service_id = $1")
            .bind(created_id)
            .fetch_one(&pool)
            .await
            .expect("link count");
    assert_eq!(links, 2, "approve should link both monitors");
    let monitor_ids: Vec<i32> = sqlx::query_as::<_, (i32,)>(
        "SELECT monitor_id FROM service_monitors WHERE service_id = $1 ORDER BY monitor_id",
    )
    .bind(created_id)
    .fetch_all(&pool)
    .await
    .expect("links")
    .into_iter()
    .map(|(id,)| id)
    .collect();
    assert_eq!(monitor_ids, vec![m1.min(m2), m1.max(m2)]);

    // The created service is readable through the (ungated) get endpoint.
    let (status, body) = get(
        &app,
        &format!("/api/v1/services/{created_id}"),
        bearer(owner_id),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "get created: {body}");
    assert_eq!(body["name"], "API Cluster");
}
