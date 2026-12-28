//! Integration tests for M6 AI configuration: NL config diff proposals
//! (deterministic fallback when the LLM is unconfigured), apply that
//! never touches secret-bearing columns, advisory clustering with
//! owner/admin approval, and SLO/cost explanations. All queries run
//! against a real PostgreSQL via `TEST_DATABASE_URL`.

use std::sync::Arc;
use tokio::sync::Mutex;

use std::net::SocketAddr;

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
CREATE TABLE IF NOT EXISTS slo_targets (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    monitor_id INTEGER NOT NULL REFERENCES monitors(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    target_pct DOUBLE PRECISION NOT NULL,
    window_days INTEGER NOT NULL DEFAULT 30,
    burn_rate_threshold DOUBLE PRECISION NOT NULL DEFAULT 2.0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS services (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name VARCHAR(120) NOT NULL,
    slug VARCHAR(120) NOT NULL,
    tier VARCHAR(20) NOT NULL DEFAULT 'tier2',
    owner_email TEXT,
    repo_url TEXT,
    description TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (org_id, slug)
);
CREATE TABLE IF NOT EXISTS service_monitors (
    id SERIAL PRIMARY KEY,
    service_id INTEGER NOT NULL REFERENCES services(id) ON DELETE CASCADE,
    monitor_id INTEGER NOT NULL REFERENCES monitors(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS monitor_dependencies (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
    monitor_id INTEGER NOT NULL,
    depends_on_monitor_id INTEGER NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (monitor_id, depends_on_monitor_id)
);
CREATE TABLE IF NOT EXISTS check_results (
    id SERIAL PRIMARY KEY,
    monitor_id INTEGER NOT NULL,
    status TEXT NOT NULL,
    region TEXT NOT NULL,
    latency_ms INTEGER,
    status_code INTEGER,
    error_message TEXT,
    assertion_error TEXT,
    ssl_expiry_days INTEGER,
    checked_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS incidents (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    monitor_id INTEGER,
    title TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'major',
    status TEXT NOT NULL DEFAULT 'investigating',
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS service_cost_profiles (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    service_id INTEGER,
    name TEXT NOT NULL,
    cost_per_minute_usd DOUBLE PRECISION NOT NULL DEFAULT 100,
    sla_penalty_per_hour_usd DOUBLE PRECISION NOT NULL DEFAULT 0,
    affected_users_estimate INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS ai_config_diffs (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    prompt VARCHAR(1000) NOT NULL,
    changes JSONB NOT NULL DEFAULT '[]'::jsonb,
    preview JSONB NOT NULL DEFAULT '[]'::jsonb,
    status VARCHAR(16) NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'applied', 'discarded')),
    fallback BOOLEAN NOT NULL DEFAULT FALSE,
    fallback_reason VARCHAR(255),
    hint VARCHAR(1000),
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS ai_cluster_proposals (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    clusters JSONB NOT NULL DEFAULT '[]'::jsonb,
    status VARCHAR(16) NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'approved', 'discarded')),
    fallback BOOLEAN NOT NULL DEFAULT FALSE,
    fallback_reason VARCHAR(255),
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS ai_runs (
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
        "TRUNCATE organizations, users, memberships, monitors, slo_targets, services, \
         service_monitors, monitor_dependencies, check_results, incidents, \
         service_cost_profiles, ai_config_diffs, ai_cluster_proposals, ai_runs, audit_logs \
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

/// (org_a, org_b, owner_a, member_a, owner_b)
async fn seed(pool: &PgPool) -> (i32, i32, i32, i32, i32) {
    let org_a = insert_org(pool, "Org A", "org-a").await;
    let org_b = insert_org(pool, "Org B", "org-b").await;
    let owner_a = insert_user(pool, "owner-a@example.com").await;
    let member_a = insert_user(pool, "member-a@example.com").await;
    let owner_b = insert_user(pool, "owner-b@example.com").await;
    insert_membership(pool, owner_a, org_a, "owner").await;
    insert_membership(pool, member_a, org_a, "member").await;
    insert_membership(pool, owner_b, org_b, "owner").await;
    (org_a, org_b, owner_a, member_a, owner_b)
}

/// Seed a monitor carrying secret-bearing columns so apply tests can
/// prove they are never touched.
async fn insert_monitor(
    pool: &PgPool,
    org_id: i32,
    name: &str,
    url: &str,
    tags: Option<&str>,
) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO monitors (org_id, name, url, interval_seconds, timeout_ms, \
         expected_status, request_headers_json, udp_payload, browser_steps_json, tags) \
         VALUES ($1, $2, $3, 60, 5000, 200, $4, 'secret-payload', $5, $6) RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .bind(url)
    .bind(r#"{"Authorization": "********"}"#)
    .bind(r##"[{"selector": "#pw", "value": "********"}]"##)
    .bind(tags)
    .fetch_one(pool)
    .await
    .unwrap()
}

fn prompt_body(prompt: &str) -> String {
    serde_json::json!({ "prompt": prompt }).to_string()
}

async fn monitor_field(pool: &PgPool, monitor_id: i32, column: &str) -> Option<serde_json::Value> {
    // `column` is a fixed literal from the tests below.
    let text: Option<String> = sqlx::query_scalar(sqlx::AssertSqlSafe(format!(
        "SELECT {column}::text FROM monitors WHERE id = $1"
    )))
    .bind(monitor_id)
    .fetch_optional(pool)
    .await
    .unwrap();
    text.map(|value| serde_json::from_str(&value).unwrap_or(serde_json::Value::String(value)))
}

#[tokio::test]
async fn regions_change_applies_to_regions_json_column() {
    // Regression: the allowlist field `regions` is stored in the
    // `regions_json` column; applying must map the name, not emit a
    // SQL error on the nonexistent `regions` column.
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_a, _org_b, owner_a, _member_a, _owner_b) = seed(&pool).await;
    let monitor_id = insert_monitor(&pool, org_a, "api", "https://api.example.com", None).await;

    let diff_id: i32 = sqlx::query_scalar(
        "INSERT INTO ai_config_diffs \
         (org_id, created_by, prompt, changes, preview, status, fallback, expires_at) \
         VALUES ($1, $2, 'seeded regions proposal', $3, $4, 'draft', TRUE, NOW() + INTERVAL '24 hours') \
         RETURNING id",
    )
    .bind(org_a)
    .bind(owner_a)
    .bind(serde_json::json!([{
        "kind": "monitor",
        "name": "api",
        "fields": { "regions": ["eu-west"] }
    }]))
    .bind(serde_json::json!([{
        "kind": "monitor", "name": "api", "field": "regions",
        "before": ["us-east"], "after": ["eu-west"]
    }]))
    .fetch_one(&pool)
    .await
    .unwrap();

    let (status, body) = post(
        &app,
        &format!("/api/v1/ai-config/diffs/{diff_id}/apply"),
        bearer(owner_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        monitor_field(&pool, monitor_id, "regions_json").await,
        Some(serde_json::json!(["eu-west"]))
    );
    // Interval untouched by a regions-only proposal.
    assert_eq!(
        monitor_field(&pool, monitor_id, "interval_seconds").await,
        Some(serde_json::json!(60))
    );
}

#[tokio::test]
async fn fallback_diff_previews_and_applies_only_interval() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_a, _org_b, owner_a, _member_a, _owner_b) = seed(&pool).await;
    let monitor_id = insert_monitor(&pool, org_a, "api", "https://api.example.com", None).await;

    // LLM unconfigured in tests -> deterministic fallback, never hard-fails.
    let (status, body) = post(
        &app,
        "/api/v1/ai-config/diffs",
        bearer(owner_a),
        &prompt_body("Set the api interval to 120 seconds"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let proposal: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(proposal["status"], "draft");
    assert_eq!(proposal["fallback"], true);
    assert_eq!(proposal["fallback_reason"], "llm_not_configured");
    assert_eq!(proposal["preview"].as_array().unwrap().len(), 1);
    let entry = &proposal["preview"][0];
    assert_eq!(entry["kind"], "monitor");
    assert_eq!(entry["field"], "interval_seconds");
    assert_eq!(entry["before"], 60);
    assert_eq!(entry["after"], 120);
    let diff_id = proposal["id"].as_i64().unwrap();

    // A proposal alone must not write anything.
    assert_eq!(
        monitor_field(&pool, monitor_id, "interval_seconds").await,
        Some(serde_json::json!(60))
    );

    let (status, body) = post(
        &app,
        &format!("/api/v1/ai-config/diffs/{diff_id}/apply"),
        bearer(owner_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let applied: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(applied["status"], "applied");

    // Only the proposed field moved; secret-bearing columns are intact.
    assert_eq!(
        monitor_field(&pool, monitor_id, "interval_seconds").await,
        Some(serde_json::json!(120))
    );
    assert_eq!(
        monitor_field(&pool, monitor_id, "timeout_ms").await,
        Some(serde_json::json!(5000))
    );
    assert_eq!(
        monitor_field(&pool, monitor_id, "request_headers_json").await,
        Some(serde_json::json!({"Authorization": "********"}))
    );
    assert_eq!(
        monitor_field(&pool, monitor_id, "udp_payload").await,
        Some(serde_json::json!("secret-payload"))
    );
    assert_eq!(
        monitor_field(&pool, monitor_id, "browser_steps_json").await,
        Some(serde_json::json!([{"selector": "#pw", "value": "********"}]))
    );

    // A second apply conflicts — the draft claim is atomic.
    let (status, _body) = post(
        &app,
        &format!("/api/v1/ai-config/diffs/{diff_id}/apply"),
        bearer(owner_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::CONFLICT);

    // Metering recorded the fallback run.
    let runs: i64 =
        sqlx::query_scalar("SELECT COUNT(*) FROM ai_runs WHERE kind = 'ai_config_diff'")
            .fetch_one(&pool)
            .await
            .unwrap();
    assert!(runs >= 1);
}

#[tokio::test]
async fn diff_member_forbidden_and_cross_tenant_404() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_a, _org_b, owner_a, member_a, owner_b) = seed(&pool).await;
    insert_monitor(&pool, org_a, "api", "https://api.example.com", None).await;

    let (status, _body) = post(
        &app,
        "/api/v1/ai-config/diffs",
        bearer(member_a),
        &prompt_body("Set the api interval to 120 seconds"),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    let (status, body) = post(
        &app,
        "/api/v1/ai-config/diffs",
        bearer(owner_a),
        &prompt_body("Set the api interval to 120 seconds"),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let proposal: serde_json::Value = serde_json::from_str(&body).unwrap();
    let diff_id = proposal["id"].as_i64().unwrap();

    // Members may not apply, and Org B cannot even see the proposal.
    let (status, _body) = post(
        &app,
        &format!("/api/v1/ai-config/diffs/{diff_id}/apply"),
        bearer(member_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _body) = get(
        &app,
        &format!("/api/v1/ai-config/diffs/{diff_id}"),
        bearer(owner_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
}

#[tokio::test]
async fn cluster_propose_is_advisory_until_owner_approves() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_a, _org_b, owner_a, member_a, _owner_b) = seed(&pool).await;
    let m1 = insert_monitor(
        &pool,
        org_a,
        "api-a",
        "https://api.example.com/a",
        Some(r#"["backend"]"#),
    )
    .await;
    let m2 = insert_monitor(
        &pool,
        org_a,
        "api-b",
        "https://api.example.com/b",
        Some(r#"["backend"]"#),
    )
    .await;

    // Members cannot propose.
    let (status, _body) = post(
        &app,
        "/api/v1/ai-config/clusters/propose",
        bearer(member_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    let (status, body) = post(
        &app,
        "/api/v1/ai-config/clusters/propose",
        bearer(owner_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let proposal: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(proposal["status"], "draft");
    assert_eq!(proposal["fallback"], true);
    assert_eq!(proposal["fallback_reason"], "deterministic");
    let clusters = proposal["clusters"].as_array().unwrap();
    assert!(
        !clusters.is_empty(),
        "expected at least one cluster: {body}"
    );
    assert!(
        clusters.iter().any(|c| {
            let ids: Vec<i64> = c["monitor_ids"]
                .as_array()
                .unwrap()
                .iter()
                .map(|v| v.as_i64().unwrap())
                .collect();
            ids.contains(&(m1 as i64)) && ids.contains(&(m2 as i64))
        }),
        "expected a cluster covering both monitors: {body}"
    );
    let proposal_id = proposal["id"].as_i64().unwrap();

    // Advisory only: nothing written yet.
    let services: i64 = sqlx::query_scalar("SELECT COUNT(*) FROM services")
        .fetch_one(&pool)
        .await
        .unwrap();
    let links: i64 = sqlx::query_scalar("SELECT COUNT(*) FROM service_monitors")
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(services, 0);
    assert_eq!(links, 0);

    // Approval requires owner/admin.
    let (status, _body) = post(
        &app,
        &format!("/api/v1/ai-config/clusters/{proposal_id}/approve"),
        bearer(member_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    let (status, body) = post(
        &app,
        &format!("/api/v1/ai-config/clusters/{proposal_id}/approve"),
        bearer(owner_a),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let approved: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(approved["status"], "approved");

    let services: i64 = sqlx::query_scalar("SELECT COUNT(*) FROM services WHERE org_id = $1")
        .bind(org_a)
        .fetch_one(&pool)
        .await
        .unwrap();
    let links: i64 = sqlx::query_scalar("SELECT COUNT(*) FROM service_monitors")
        .fetch_one(&pool)
        .await
        .unwrap();
    assert!(services >= 1, "approval should create a service");
    assert!(links >= 2, "approval should link both monitors");
}

#[tokio::test]
async fn slo_explanation_uses_deterministic_fallback_and_is_org_scoped() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_a, _org_b, _owner_a, member_a, owner_b) = seed(&pool).await;
    let monitor_id = insert_monitor(&pool, org_a, "api", "https://api.example.com", None).await;
    let slo_id: i32 = sqlx::query_scalar(
        "INSERT INTO slo_targets (org_id, monitor_id, name, target_pct, window_days, burn_rate_threshold) \
         VALUES ($1, $2, 'Availability', 99.9, 30, 2.0) RETURNING id",
    )
    .bind(org_a)
    .bind(monitor_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    sqlx::query(
        "INSERT INTO check_results (monitor_id, status, region, checked_at) \
         VALUES ($1, 'up', 'us-east', now() - interval '1 day')",
    )
    .bind(monitor_id)
    .execute(&pool)
    .await
    .unwrap();
    sqlx::query(
        "INSERT INTO check_results (monitor_id, status, region, checked_at) \
         VALUES ($1, 'down', 'us-east', now() - interval '2 days')",
    )
    .bind(monitor_id)
    .execute(&pool)
    .await
    .unwrap();

    // Any member may read the explanation.
    let (status, body) = get(
        &app,
        &format!("/api/v1/ai-config/explanations/slo/{slo_id}"),
        bearer(member_a),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let explanation: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(explanation["kind"], "slo");
    assert_eq!(explanation["fallback"], true);
    assert!(explanation["explanation"]
        .as_str()
        .unwrap()
        .contains("Availability"));
    assert!(explanation["evidence"]["status"].is_string());

    // Org B cannot see Org A's SLO.
    let (status, _body) = get(
        &app,
        &format!("/api/v1/ai-config/explanations/slo/{slo_id}"),
        bearer(owner_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    let runs: i64 =
        sqlx::query_scalar("SELECT COUNT(*) FROM ai_runs WHERE kind = 'slo_explanation'")
            .fetch_one(&pool)
            .await
            .unwrap();
    assert!(runs >= 1);
}

#[tokio::test]
async fn cost_explanation_uses_org_default_profile_and_validates_days() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_a, _org_b, _owner_a, member_a, _owner_b) = seed(&pool).await;
    sqlx::query(
        "INSERT INTO service_cost_profiles (org_id, service_id, name, cost_per_minute_usd, sla_penalty_per_hour_usd) \
         VALUES ($1, NULL, 'org default', 2.0, 60.0)",
    )
    .bind(org_a)
    .execute(&pool)
    .await
    .unwrap();
    sqlx::query(
        "INSERT INTO incidents (org_id, monitor_id, title, severity, started_at, resolved_at) \
         VALUES ($1, NULL, 'outage', 'major', now() - interval '60 minutes', now() - interval '30 minutes')",
    )
    .bind(org_a)
    .execute(&pool)
    .await
    .unwrap();

    let (status, body) = get(
        &app,
        "/api/v1/ai-config/explanations/cost?days=30",
        bearer(member_a),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let explanation: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(explanation["kind"], "cost");
    assert_eq!(explanation["fallback"], true);
    assert_eq!(explanation["evidence"]["incident_count"], 1);
    assert_eq!(explanation["evidence"]["total_downtime_minutes"], 30.0);
    assert_eq!(explanation["evidence"]["total_cost_usd"], 60.0);
    assert_eq!(explanation["evidence"]["total_sla_penalty_usd"], 30.0);
    assert_eq!(explanation["evidence"]["total_impact_usd"], 90.0);

    let (status, _body) = get(
        &app,
        "/api/v1/ai-config/explanations/cost?days=0",
        bearer(member_a),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
}
