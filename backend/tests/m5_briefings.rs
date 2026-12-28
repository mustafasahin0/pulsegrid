//! M5 integration tests: AI status-update drafts (human approval gate),
//! postmortem drafting at resolution (unpublished by default) + publish
//! affordance, and NL-described briefings generating into `report_runs`.
//! All on the deterministic fallback path (LLM unconfigured), with
//! RBAC and cross-tenant isolation checks. Hand-written per-test DDL.

use std::net::SocketAddr;
use std::sync::Arc;
use tokio::sync::Mutex;

use axum::body::Body;
use axum::extract::ConnectInfo;
use axum::http::{header, Method, Request, StatusCode};
use pulsegrid_rust::app::build_router;
use pulsegrid_rust::config::Config;
use pulsegrid_rust::core::security::create_token;
use pulsegrid_rust::state::AppState;
use sqlx::PgPool;
use tower::ServiceExt;

const SECRET: &str = "integration-test-secret-at-least-32-chars-long";

static LOCK: Mutex<()> = Mutex::const_new(());

const SCHEMA: &str = "
CREATE TABLE organizations (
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
CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    hashed_password TEXT NOT NULL,
    full_name TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE memberships (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    role TEXT NOT NULL DEFAULT 'member',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, org_id)
);
CREATE TABLE audit_logs (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    actor_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT,
    metadata_json TEXT,
    ip_address TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE monitors (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    url TEXT NOT NULL DEFAULT '',
    method TEXT NOT NULL DEFAULT 'GET',
    interval_seconds INTEGER NOT NULL DEFAULT 60,
    timeout_ms INTEGER NOT NULL DEFAULT 10000,
    expected_status INTEGER NOT NULL DEFAULT 200,
    keyword TEXT,
    request_headers_json TEXT,
    request_body TEXT,
    json_path_assertion TEXT,
    degraded_threshold_ms INTEGER,
    monitor_type TEXT NOT NULL DEFAULT 'http',
    dns_record_type VARCHAR(8) NOT NULL DEFAULT 'A',
    dns_expected_value TEXT,
    grpc_method TEXT,
    grpc_use_tls BOOLEAN NOT NULL DEFAULT FALSE,
    udp_payload TEXT,
    udp_expected_response TEXT,
    browser_steps_json TEXT,
    ssl_expiry_warn_days INTEGER NOT NULL DEFAULT 14,
    regions_json TEXT NOT NULL DEFAULT '[\"us-east\"]',
    failure_threshold INTEGER NOT NULL DEFAULT 1,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_status TEXT,
    last_latency_ms INTEGER,
    last_checked_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE check_results (
    id SERIAL PRIMARY KEY,
    monitor_id INTEGER NOT NULL REFERENCES monitors(id) ON DELETE CASCADE,
    status VARCHAR(10) NOT NULL,
    region VARCHAR(20) NOT NULL DEFAULT 'us-east',
    latency_ms INTEGER,
    status_code INTEGER,
    error_message TEXT,
    checked_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE incidents (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    monitor_id INTEGER REFERENCES monitors(id) ON DELETE CASCADE,
    heartbeat_id INTEGER,
    title TEXT NOT NULL,
    kind TEXT,
    severity TEXT NOT NULL DEFAULT 'major',
    status TEXT NOT NULL DEFAULT 'investigating',
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at TIMESTAMPTZ,
    acknowledged_at TIMESTAMPTZ,
    acknowledged_by INTEGER,
    suppressed_by_dependency BOOLEAN,
    fingerprint TEXT,
    current_escalation_step INTEGER NOT NULL DEFAULT 0,
    last_escalated_at TIMESTAMPTZ
);
CREATE TABLE incident_updates (
    id SERIAL PRIMARY KEY,
    incident_id INTEGER NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    message TEXT NOT NULL,
    is_public BOOLEAN NOT NULL DEFAULT TRUE,
    status TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE postmortems (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    incident_id INTEGER NOT NULL UNIQUE,
    summary TEXT,
    root_cause TEXT,
    impact TEXT,
    action_items_json TEXT NOT NULL DEFAULT '[]',
    is_public BOOLEAN NOT NULL DEFAULT FALSE,
    published_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE status_update_drafts (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    incident_id INTEGER NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    message TEXT NOT NULL,
    is_public BOOLEAN NOT NULL DEFAULT FALSE,
    status VARCHAR(20) NOT NULL DEFAULT 'draft',
    source VARCHAR(16) NOT NULL DEFAULT 'fallback',
    created_by INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE briefings (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name VARCHAR(120) NOT NULL,
    prompt TEXT NOT NULL,
    cadence VARCHAR(20) NOT NULL,
    report_type VARCHAR(30) NOT NULL,
    recipients_json TEXT NOT NULL DEFAULT '[]',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_generated_at TIMESTAMPTZ,
    created_by INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE scheduled_reports (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name VARCHAR(120) NOT NULL,
    cadence VARCHAR(20) NOT NULL,
    report_type VARCHAR(30) NOT NULL,
    recipients_json TEXT NOT NULL DEFAULT '[]',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_sent_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE report_runs (
    id SERIAL PRIMARY KEY,
    report_id INTEGER,
    briefing_id INTEGER,
    period_start TIMESTAMPTZ NOT NULL,
    period_end TIMESTAMPTZ NOT NULL,
    summary_json TEXT NOT NULL DEFAULT '{}',
    status VARCHAR(20) NOT NULL DEFAULT 'completed',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE slo_targets (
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
CREATE TABLE ai_runs (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
    kind TEXT NOT NULL DEFAULT 'triage',
    model TEXT,
    prompt_tokens INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    total_tokens INTEGER NOT NULL DEFAULT 0,
    cost_estimate DOUBLE PRECISION,
    fallback_reason TEXT,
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
    sqlx::query("DROP SCHEMA public CASCADE; CREATE SCHEMA public")
        .execute(&pool)
        .await
        .ok()?;
    sqlx::raw_sql(SCHEMA).execute(&pool).await.ok()?;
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

#[allow(dead_code)]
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

#[allow(dead_code)]
struct Seed {
    org_a: i32,
    org_b: i32,
    owner_a: i32,
    admin_a: i32,
    member_a: i32,
    owner_b: i32,
}

async fn seed(pool: &PgPool) -> Seed {
    let org_a = insert_org(pool, "Org A", "org-a").await;
    let org_b = insert_org(pool, "Org B", "org-b").await;
    let owner_a = insert_user(pool, "owner-a@example.com").await;
    let admin_a = insert_user(pool, "admin-a@example.com").await;
    let member_a = insert_user(pool, "member-a@example.com").await;
    let owner_b = insert_user(pool, "owner-b@example.com").await;
    insert_membership(pool, owner_a, org_a, "owner").await;
    insert_membership(pool, admin_a, org_a, "admin").await;
    insert_membership(pool, member_a, org_a, "member").await;
    insert_membership(pool, owner_b, org_b, "owner").await;
    Seed {
        org_a,
        org_b,
        owner_a,
        admin_a,
        member_a,
        owner_b,
    }
}

async fn insert_monitor(pool: &PgPool, org_id: i32, name: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO monitors (org_id, name, url) VALUES ($1, $2, 'https://example.com') \
         RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn insert_incident(pool: &PgPool, org_id: i32, monitor_id: Option<i32>, status: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO incidents (org_id, monitor_id, title, severity, status, started_at) \
         VALUES ($1, $2, 'API is down', 'major', $3, now() - INTERVAL '1 hour') RETURNING id",
    )
    .bind(org_id)
    .bind(monitor_id)
    .bind(status)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn postmortem_row(pool: &PgPool, incident_id: i32) -> Option<(bool, Option<String>)> {
    sqlx::query_as("SELECT is_public, published_at::text FROM postmortems WHERE incident_id = $1")
        .bind(incident_id)
        .fetch_optional(pool)
        .await
        .ok()
        .flatten()
}

#[tokio::test]
async fn resolving_incident_auto_drafts_unpublished_postmortem() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let s = seed(&pool).await;
    let monitor = insert_monitor(&pool, s.org_a, "api").await;
    let incident = insert_incident(&pool, s.org_a, Some(monitor), "investigating").await;

    let (status, body) = patch(
        &app,
        &format!("/api/v1/incidents/{incident}"),
        bearer(s.owner_a),
        r#"{"status": "resolved"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");

    // Best-effort draft landed, unpublished, private.
    let row = postmortem_row(&pool, incident).await.expect("draft row");
    assert!(!row.0, "draft must not be public");
    assert!(row.1.is_none(), "draft must have published_at NULL");

    // The stored draft is readable as an unpublished draft.
    let (status, body) = get(
        &app,
        &format!("/api/v1/incidents/{incident}/postmortem"),
        bearer(s.member_a),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let pm: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(pm["is_public"], false);
    assert_eq!(pm["published_at"], serde_json::Value::Null);
    assert!(!pm["summary"].as_str().unwrap_or("").is_empty());

    // Metering recorded the fallback run.
    let runs: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM ai_runs WHERE kind = 'postmortem' AND fallback_reason = 'not_configured'",
    )
    .fetch_one(&pool)
    .await
    .unwrap();
    assert!(runs >= 1);
}

#[tokio::test]
async fn draft_postmortem_requires_resolved_and_publish_is_owner_admin_only() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let s = seed(&pool).await;
    let incident = insert_incident(&pool, s.org_a, None, "investigating").await;

    // Unresolved -> 409.
    let (status, body) = post(
        &app,
        &format!("/api/v1/incidents/{incident}/postmortem/draft"),
        bearer(s.owner_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::CONFLICT, "{body}");

    // Resolve, then draft explicitly -> unpublished draft.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/incidents/{incident}"),
        bearer(s.owner_a),
        r#"{"status": "resolved"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let (status, body) = post(
        &app,
        &format!("/api/v1/incidents/{incident}/postmortem/draft"),
        bearer(s.owner_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let drafted: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(drafted["draft"], true);
    assert_eq!(drafted["is_public"], false);
    assert_eq!(drafted["published_at"], serde_json::Value::Null);

    // Member cannot publish.
    let (status, body) = post(
        &app,
        &format!("/api/v1/incidents/{incident}/postmortem/publish"),
        bearer(s.member_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN, "{body}");

    // Owner publishes; second publish is idempotent (same published_at).
    let (status, body) = post(
        &app,
        &format!("/api/v1/incidents/{incident}/postmortem/publish"),
        bearer(s.owner_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let published: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(published["is_public"], true);
    assert_eq!(published["draft"], false);
    let first_published_at = published["published_at"].clone();
    assert_ne!(first_published_at, serde_json::Value::Null);

    let (status, body) = post(
        &app,
        &format!("/api/v1/incidents/{incident}/postmortem/publish"),
        bearer(s.admin_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let again: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(again["published_at"], first_published_at);

    // Publish with no postmortem at all -> 404.
    let other = insert_incident(&pool, s.org_a, None, "resolved").await;
    let (status, body) = post(
        &app,
        &format!("/api/v1/incidents/{other}/postmortem/publish"),
        bearer(s.owner_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND, "{body}");
}

#[tokio::test]
async fn status_update_draft_requires_approval_before_posting() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let s = seed(&pool).await;
    let monitor = insert_monitor(&pool, s.org_a, "api").await;
    let incident = insert_incident(&pool, s.org_a, Some(monitor), "investigating").await;
    sqlx::query(
        "INSERT INTO incident_updates (incident_id, message, is_public, status) \
                 VALUES ($1, 'Investigating the outage.', true, 'investigating')",
    )
    .bind(incident)
    .execute(&pool)
    .await
    .unwrap();

    // Members cannot create drafts (writer+).
    let (status, body) = post(
        &app,
        &format!("/api/v1/incidents/{incident}/status-update-drafts"),
        bearer(s.member_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN, "{body}");

    // Owner creates a fallback draft; nothing posts yet.
    let (status, body) = post(
        &app,
        &format!("/api/v1/incidents/{incident}/status-update-drafts"),
        bearer(s.owner_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let draft: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(draft["status"], "draft");
    assert_eq!(draft["source"], "fallback");
    assert_eq!(draft["is_public"], false);
    let draft_id = draft["id"].as_i64().unwrap();
    let updates: i64 =
        sqlx::query_scalar("SELECT COUNT(*) FROM incident_updates WHERE incident_id = $1")
            .bind(incident)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(updates, 1, "draft creation must not post");

    // Member cannot approve; owner approves -> posted to incident_updates.
    let (status, body) = post(
        &app,
        &format!("/api/v1/incidents/{incident}/status-update-drafts/{draft_id}/approve"),
        bearer(s.member_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN, "{body}");

    let (status, body) = post(
        &app,
        &format!("/api/v1/incidents/{incident}/status-update-drafts/{draft_id}/approve"),
        bearer(s.owner_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let approved: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(approved["status"], "posted");
    let posted: (String, bool, Option<String>) = sqlx::query_as(
        "SELECT message, is_public, status FROM incident_updates \
         WHERE incident_id = $1 AND message = $2",
    )
    .bind(incident)
    .bind(draft["message"].as_str().unwrap())
    .fetch_one(&pool)
    .await
    .unwrap();
    assert!(!posted.1, "approved draft keeps is_public=false");
    assert_eq!(posted.2.as_deref(), Some("investigating"));

    // Re-approve -> 409 (atomic claim already consumed).
    let (status, body) = post(
        &app,
        &format!("/api/v1/incidents/{incident}/status-update-drafts/{draft_id}/approve"),
        bearer(s.owner_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::CONFLICT, "{body}");

    // Second draft, rejected by an admin, never posts.
    let (status, body) = post(
        &app,
        &format!("/api/v1/incidents/{incident}/status-update-drafts"),
        bearer(s.admin_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let second: serde_json::Value = serde_json::from_str(&body).unwrap();
    let second_id = second["id"].as_i64().unwrap();
    let (status, body) = post(
        &app,
        &format!("/api/v1/incidents/{incident}/status-update-drafts/{second_id}/reject"),
        bearer(s.admin_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let rejected: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(rejected["status"], "rejected");
    let updates: i64 =
        sqlx::query_scalar("SELECT COUNT(*) FROM incident_updates WHERE incident_id = $1")
            .bind(incident)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(updates, 2);

    // List shows both decisions.
    let (status, body) = get(
        &app,
        &format!("/api/v1/incidents/{incident}/status-update-drafts"),
        bearer(s.member_a),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let listed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(listed.as_array().unwrap().len(), 2);
}

#[tokio::test]
async fn m5_endpoints_are_cross_tenant_isolated() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let s = seed(&pool).await;
    let incident = insert_incident(&pool, s.org_a, None, "resolved").await;
    // Seed a draft + briefing in org A for the foreign-tenant probes.
    let (status, _) = post(
        &app,
        &format!("/api/v1/incidents/{incident}/status-update-drafts"),
        bearer(s.owner_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::CREATED);
    let (status, body) = post(
        &app,
        "/api/v1/briefings",
        bearer(s.owner_a),
        r#"{"prompt": "daily uptime summary"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let briefing: serde_json::Value = serde_json::from_str(&body).unwrap();
    let briefing_id = briefing["id"].as_i64().unwrap();

    for (method, path, body) in [
        (
            Method::GET,
            format!("/api/v1/incidents/{incident}/status-update-drafts"),
            None,
        ),
        (
            Method::POST,
            format!("/api/v1/incidents/{incident}/status-update-drafts"),
            Some("{}".to_string()),
        ),
        (
            Method::POST,
            format!("/api/v1/incidents/{incident}/postmortem/draft"),
            Some("{}".to_string()),
        ),
        (
            Method::POST,
            format!("/api/v1/incidents/{incident}/postmortem/publish"),
            Some("{}".to_string()),
        ),
        (
            Method::GET,
            format!("/api/v1/briefings/{briefing_id}"),
            None,
        ),
        (
            Method::POST,
            format!("/api/v1/briefings/{briefing_id}/generate"),
            Some("{}".to_string()),
        ),
        (
            Method::GET,
            format!("/api/v1/briefings/{briefing_id}/runs"),
            None,
        ),
    ] {
        let method_label = method.clone();
        let (status, resp) = request(&app, method, &path, bearer(s.owner_b), body).await;
        let method = method_label;
        assert_eq!(status, StatusCode::NOT_FOUND, "{method} {path} -> {resp}");
    }

    // Org B sees none of org A's briefings.
    let (status, body) = get(&app, "/api/v1/briefings", bearer(s.owner_b)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let listed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert!(listed.as_array().unwrap().is_empty());
}

#[tokio::test]
async fn briefing_create_fallback_parse_and_generate_writes_report_run() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let s = seed(&pool).await;
    let monitor = insert_monitor(&pool, s.org_a, "api").await;
    sqlx::query(
        "INSERT INTO check_results (monitor_id, status, region, checked_at) \
                 VALUES ($1, 'up', 'us-east', now() - INTERVAL '1 hour')",
    )
    .bind(monitor)
    .execute(&pool)
    .await
    .unwrap();
    sqlx::query(
        "INSERT INTO slo_targets (org_id, monitor_id, name, target_pct) \
         VALUES ($1, $2, 'API 99.9', 99.9)",
    )
    .bind(s.org_a)
    .bind(monitor)
    .execute(&pool)
    .await
    .unwrap();

    // Seed a legacy scheduled report: briefing work must leave it alone.
    sqlx::query(
        "INSERT INTO scheduled_reports (org_id, name, cadence, report_type, recipients_json) \
         VALUES ($1, 'Legacy', 'daily', 'uptime_summary', '[]')",
    )
    .bind(s.org_a)
    .execute(&pool)
    .await
    .unwrap();

    // Empty prompt -> 400; member -> 403.
    let (status, body) = post(
        &app,
        "/api/v1/briefings",
        bearer(s.owner_a),
        r#"{"prompt": "   "}"#,
    )
    .await;
    assert_eq!(status, StatusCode::BAD_REQUEST, "{body}");
    let (status, body) = post(
        &app,
        "/api/v1/briefings",
        bearer(s.member_a),
        r#"{"prompt": "weekly slo compliance digest"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN, "{body}");

    // Fallback keyword parse: weekly + slo_compliance.
    let (status, body) = post(
        &app,
        "/api/v1/briefings",
        bearer(s.owner_a),
        r#"{"prompt": "Weekly SLO compliance digest", "recipients": ["team@example.com"]}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let created: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(created["cadence"], "weekly");
    assert_eq!(created["report_type"], "slo_compliance");
    assert_eq!(created["recipients"][0], "team@example.com");
    assert_eq!(created["is_active"], true);
    let briefing_id = created["id"].as_i64().unwrap();

    // Second prompt exercises the other deterministic branch.
    let (status, body) = post(
        &app,
        "/api/v1/briefings",
        bearer(s.owner_a),
        r#"{"prompt": "monthly incident digest"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let second: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(second["cadence"], "monthly");
    assert_eq!(second["report_type"], "incident_digest");

    // Generate: writes a report_runs row with briefing_id and no report_id.
    let (status, body) = post(
        &app,
        &format!("/api/v1/briefings/{briefing_id}/generate"),
        bearer(s.owner_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let run: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(run["briefing_id"], briefing_id);
    assert_eq!(run["report_id"], serde_json::Value::Null);
    assert_eq!(run["status"], "completed");
    assert!(run["summary"]["slos"].is_array());
    assert_eq!(run["summary"]["summary"]["slo_count"], 1);

    let row: (Option<i32>, i32, String) = sqlx::query_as(
        "SELECT report_id, briefing_id, status FROM report_runs WHERE briefing_id = $1",
    )
    .bind(briefing_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert!(row.0.is_none());
    assert_eq!(row.1 as i64, briefing_id);
    assert_eq!(row.2, "completed");

    let (status, body) = get(
        &app,
        &format!("/api/v1/briefings/{briefing_id}/runs"),
        bearer(s.member_a),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let runs: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(runs.as_array().unwrap().len(), 1);

    let (status, body) = get(&app, "/api/v1/briefings", bearer(s.owner_a)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let listed: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(listed.as_array().unwrap().len(), 2);

    // scheduled_reports untouched by briefing create/generate.
    let legacy: i64 =
        sqlx::query_scalar("SELECT COUNT(*) FROM scheduled_reports WHERE org_id = $1")
            .bind(s.org_a)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(legacy, 1);

    // Briefing metering recorded a fallback run.
    let runs: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM ai_runs WHERE kind = 'briefing' AND fallback_reason = 'not_configured'",
    )
    .fetch_one(&pool)
    .await
    .unwrap();
    assert!(runs >= 1);
}
