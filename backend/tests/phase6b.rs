//! Integration tests for the Phase 6b routers: synthetic workflows
//! (credential masking, masked round-trip rejection, run-now), remediation
//! actions (masked url/headers, test fire, cooldown-independent runs),
//! config-as-code (export masking, dry-run/apply import, masked-credential
//! preservation, snapshots), retention settings (auto-provisioning,
//! effective-day fallback, bounds), maintenance windows (recurrence,
//! occurrence materialization, notices, calendar), and chaos drills
//! (M7 R1: read-only summary/detail, manual writes gated 410). All assert RBAC and cross-tenant
//! isolation (403 for member writes, 404 for other-org resources).
//!
//! Postgres-gated: tests no-op unless `TEST_DATABASE_URL` is set, using a
//! per-binary isolated database (see `per_binary_pool`).

use std::sync::Arc;
use tokio::sync::Mutex;

use std::net::SocketAddr;

use axum::body::Body;
use axum::extract::ConnectInfo;
use axum::http::{header, Method, Request, StatusCode};
use chrono::{Duration, SecondsFormat, Utc};
use pulsegrid_rust::app::build_router;
use pulsegrid_rust::config::Config;
use pulsegrid_rust::core::security::{create_token, hash_token};
use pulsegrid_rust::state::AppState;
use serde_json::Value;
use sqlx::PgPool;
use tower::ServiceExt;

const SECRET: &str = "integration-test-secret-at-least-32-chars-long";

// A public IP literal: SSRF validation accepts it without a DNS lookup,
// keeping these tests deterministic offline.
const PUBLIC_URL: &str = "https://93.184.216.34/hook";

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
CREATE TABLE IF NOT EXISTS monitors (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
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
    dns_record_type TEXT NOT NULL DEFAULT 'A',
    dns_expected_value TEXT,
    grpc_method TEXT,
    grpc_use_tls BOOLEAN,
    udp_payload TEXT,
    udp_expected_response TEXT,
    browser_steps_json TEXT,
    ssl_expiry_warn_days INTEGER NOT NULL DEFAULT 14,
    escalation_policy_id INTEGER,
    probe_agent_id INTEGER,
    regions_json TEXT NOT NULL DEFAULT '[\"us-east\"]',
    failure_threshold INTEGER NOT NULL DEFAULT 1,
    group_id INTEGER,
    tags TEXT NOT NULL DEFAULT '[]',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_status TEXT,
    last_latency_ms INTEGER,
    last_checked_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (org_id, name)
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
CREATE TABLE IF NOT EXISTS remediation_actions (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    monitor_id INTEGER,
    trigger TEXT NOT NULL DEFAULT 'incident_opened',
    action_type TEXT NOT NULL DEFAULT 'webhook',
    url TEXT NOT NULL,
    method TEXT NOT NULL DEFAULT 'POST',
    headers TEXT,
    body_template TEXT,
    cooldown_seconds INTEGER NOT NULL DEFAULT 0,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS remediation_runs (
    id SERIAL PRIMARY KEY,
    action_id INTEGER NOT NULL REFERENCES remediation_actions(id) ON DELETE CASCADE,
    incident_id INTEGER,
    status TEXT NOT NULL,
    response_code INTEGER,
    duration_ms INTEGER,
    error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_remediation_runs_one_pending_per_action
    ON remediation_runs (action_id) WHERE status = 'pending';
CREATE TABLE IF NOT EXISTS org_retention_settings (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE UNIQUE,
    check_results_days INTEGER,
    synthetic_runs_days INTEGER,
    webhook_deliveries_days INTEGER,
    notification_deliveries_days INTEGER,
    subscriber_notifications_days INTEGER,
    anomaly_events_days INTEGER,
    audit_logs_days INTEGER,
    report_runs_days INTEGER,
    inbound_events_days INTEGER,
    external_dependency_events_days INTEGER,
    remediation_runs_days INTEGER,
    agent_investigations_days INTEGER,
    monitor_revisions_days INTEGER,
    last_purged_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS services (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS chaos_drills (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    service_id INTEGER,
    drill_type TEXT NOT NULL DEFAULT 'failover',
    hypothesis TEXT,
    status TEXT NOT NULL DEFAULT 'planned',
    started_at TIMESTAMPTZ,
    ended_at TIMESTAMPTZ,
    outcome_notes TEXT,
    passed BOOLEAN,
    created_by_id INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS maintenance_windows (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    monitor_id INTEGER,
    title TEXT NOT NULL,
    starts_at TIMESTAMPTZ NOT NULL,
    ends_at TIMESTAMPTZ NOT NULL,
    created_by INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    recurrence TEXT NOT NULL DEFAULT 'none',
    recurrence_interval INTEGER NOT NULL DEFAULT 1,
    recurrence_days TEXT,
    recurrence_until TIMESTAMPTZ,
    parent_id INTEGER,
    is_public BOOLEAN NOT NULL DEFAULT TRUE,
    notify_subscribers BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (parent_id, starts_at)
);
CREATE TABLE IF NOT EXISTS maintenance_notices (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    window_id INTEGER NOT NULL,
    kind TEXT NOT NULL,
    scheduled_for TIMESTAMPTZ NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    sent_at TIMESTAMPTZ,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (window_id, kind)
);
CREATE TABLE IF NOT EXISTS api_keys (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    hashed_key TEXT NOT NULL UNIQUE,
    key_prefix TEXT NOT NULL,
    scopes_json TEXT NOT NULL DEFAULT '[\"read\"]',
    last_used_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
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
CREATE TABLE IF NOT EXISTS config_snapshots (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    format TEXT NOT NULL DEFAULT 'json',
    payload_json TEXT NOT NULL,
    monitors_count INTEGER NOT NULL DEFAULT 0,
    slos_count INTEGER NOT NULL DEFAULT 0,
    created_by_id INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS monitor_revisions (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    monitor_id INTEGER NOT NULL,
    version INTEGER NOT NULL,
    snapshot TEXT NOT NULL,
    changed_by_id INTEGER,
    change_summary TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (monitor_id, version)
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
        "TRUNCATE organizations, users, memberships, audit_logs, monitors, \
         synthetic_workflows, synthetic_runs, remediation_actions, \
         remediation_runs, org_retention_settings, services, chaos_drills, \
         maintenance_windows, maintenance_notices, api_keys, slo_targets, \
         config_snapshots, monitor_revisions \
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

fn api_key_headers(raw_key: &str) -> Vec<(&'static str, String)> {
    vec![("X-API-Key", raw_key.to_string())]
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

fn parsed(body: &str) -> Value {
    serde_json::from_str(body).unwrap_or(Value::Null)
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
        "INSERT INTO users (email, hashed_password, full_name) VALUES ($1, 'x', $2) RETURNING id",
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

async fn insert_api_key(pool: &PgPool, org_id: i32, raw_key: &str, scopes_json: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO api_keys (org_id, name, hashed_key, key_prefix, scopes_json) \
         VALUES ($1, 'fixture', $2, $3, $4) RETURNING id",
    )
    .bind(org_id)
    .bind(hash_token(raw_key))
    .bind(&raw_key[..16])
    .bind(scopes_json)
    .fetch_one(pool)
    .await
    .unwrap()
}

/// (owner, member, outsider, org, other_org)
async fn seed_org(pool: &PgPool, suffix: &str) -> (i32, i32, i32, i32, i32) {
    let owner = insert_user(pool, &format!("p6b-{suffix}-owner@example.com"), "Owner").await;
    let member = insert_user(pool, &format!("p6b-{suffix}-member@example.com"), "Member").await;
    let outsider = insert_user(pool, &format!("p6b-{suffix}-out@example.com"), "Outsider").await;
    let org = insert_org(pool, &format!("P6b {suffix} Org"), &format!("p6b-{suffix}")).await;
    let other_org = insert_org(
        pool,
        &format!("Other {suffix} Org"),
        &format!("other-{suffix}"),
    )
    .await;
    insert_membership(pool, owner, org, "owner").await;
    insert_membership(pool, member, org, "member").await;
    insert_membership(pool, outsider, other_org, "owner").await;
    (owner, member, outsider, org, other_org)
}

/// M7 R1: chaos drills are read-only via the API (manual writes are 410),
/// so tests seed rows directly.
async fn insert_drill(pool: &PgPool, org_id: i32, name: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO chaos_drills (org_id, name, drill_type, hypothesis, status) \
         VALUES ($1, $2, 'failover', 'failover succeeds', 'planned') RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .fetch_one(pool)
    .await
    .unwrap()
}

/// M7 R1: workflow authoring via the API is 410, so tests seed rows
/// directly. `steps_json` is stored verbatim (masked on read).
async fn insert_workflow(pool: &PgPool, org_id: i32, name: &str, steps_json: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO synthetic_workflows (org_id, name, interval_seconds, steps_json) \
         VALUES ($1, $2, 300, $3) RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .bind(steps_json)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn insert_run(pool: &PgPool, workflow_id: i32, status: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO synthetic_runs (workflow_id, status) VALUES ($1, $2) RETURNING id",
    )
    .bind(workflow_id)
    .bind(status)
    .fetch_one(pool)
    .await
    .unwrap()
}

fn rfc3339(ts: chrono::DateTime<Utc>) -> String {
    ts.to_rfc3339_opts(SecondsFormat::Secs, true)
}

#[tokio::test]
async fn workflows_crud_masking_rbac_ssrf_and_cross_tenant() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (owner, member, outsider, org, _other) = seed_org(&pool, "wf").await;

    // Member cannot create.
    let (status, _) = post(
        &app,
        "/api/v1/workflows",
        bearer(member),
        &format!(r#"{{"name": "wf", "steps": [{{"name": "s1", "url": "{PUBLIC_URL}"}}]}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // M7 R1: manual authoring is deprecated — a writer gets 410 for a
    // valid body and for a body that would previously fail SSRF
    // validation alike (the gate runs before body parsing).
    let (status, body) = post(
        &app,
        "/api/v1/workflows",
        bearer(owner),
        r#"{"name": "bad", "steps": [{"name": "s1", "url": "http://127.0.0.1/x"}]}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert!(body.contains("/dashboard/config"), "{body}");

    // Seed a workflow carrying credential headers and a secret body;
    // member reads see masked credentials.
    let id = insert_workflow(
        &pool,
        org,
        "flow",
        &format!(
            r#"[{{"name": "s1", "method": "GET", "url": "{PUBLIC_URL}", "headers": {{"Authorization": "Bearer topsecret"}}, "body": "secret-body", "expected_status": 200}}]"#
        ),
    )
    .await;
    let (status, body) = get(&app, &format!("/api/v1/workflows/{id}"), bearer(member)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let read = parsed(&body);
    assert_eq!(read["steps"][0]["headers"]["Authorization"], "********");
    assert_eq!(read["steps"][0]["body"], "********");

    // Patch and delete are 410 for the owner, not mutations.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/workflows/{id}"),
        bearer(owner),
        r#"{"name": "flow-renamed"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    let (status, body) = get(&app, &format!("/api/v1/workflows/{id}"), bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(parsed(&body)["name"], "flow");

    // Cross-tenant: outsider cannot read, mutate, or delete.
    assert_eq!(
        get(&app, &format!("/api/v1/workflows/{id}"), bearer(outsider))
            .await
            .0,
        StatusCode::NOT_FOUND
    );
    assert_eq!(
        patch(
            &app,
            &format!("/api/v1/workflows/{id}"),
            bearer(outsider),
            r#"{"name": "x"}"#
        )
        .await
        .0,
        StatusCode::NOT_FOUND
    );
    assert_eq!(
        delete(&app, &format!("/api/v1/workflows/{id}"), bearer(outsider))
            .await
            .0,
        StatusCode::NOT_FOUND
    );

    // Delete as owner is 410 too, and the workflow remains readable.
    assert_eq!(
        delete(&app, &format!("/api/v1/workflows/{id}"), bearer(owner))
            .await
            .0,
        StatusCode::GONE
    );
    assert_eq!(
        get(&app, &format!("/api/v1/workflows/{id}"), bearer(owner))
            .await
            .0,
        StatusCode::OK
    );
}

#[tokio::test]
async fn workflows_run_now_is_deprecated_and_history_stays_readable() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (owner, member, _outsider, org, _other) = seed_org(&pool, "run").await;

    let id = insert_workflow(
        &pool,
        org,
        "runner",
        &format!(
            r#"[{{"name": "only", "method": "GET", "url": "{PUBLIC_URL}", "expected_status": 200}}]"#
        ),
    )
    .await;
    // A pre-existing run row, as the worker sweep would record.
    insert_run(&pool, id, "up").await;

    // Members cannot trigger a run.
    assert_eq!(
        post(
            &app,
            &format!("/api/v1/workflows/{id}/run-now"),
            bearer(member),
            ""
        )
        .await
        .0,
        StatusCode::FORBIDDEN
    );

    // M7 R1: the manual trigger is 410 for writers and executes
    // nothing — no new run row and the workflow row stays unstamped.
    let (status, body) = post(
        &app,
        &format!("/api/v1/workflows/{id}/run-now"),
        bearer(owner),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert!(body.contains("/dashboard/config"), "{body}");
    let (status, body) = get(&app, &format!("/api/v1/workflows/{id}"), bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let read = parsed(&body);
    assert!(read["last_status"].is_null());
    assert!(read["last_run_at"].is_null());

    // Run history is still readable by members.
    let (status, body) = get(
        &app,
        &format!("/api/v1/workflows/{id}/runs"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(parsed(&body).as_array().unwrap().len(), 1);
}

#[tokio::test]
async fn remediation_crud_masking_and_test_fire() {
    let _guard = LOCK.lock().await;
    let Some((_pool, app)) = setup().await else {
        return;
    };
    let (owner, member, outsider, _org, _other) = seed_org(&_pool, "rem").await;

    // Member cannot create.
    assert_eq!(
        post(
            &app,
            "/api/v1/remediation-actions",
            bearer(member),
            &format!(r#"{{"name": "hook", "url": "{PUBLIC_URL}"}}"#),
        )
        .await
        .0,
        StatusCode::FORBIDDEN
    );

    // SSRF: private target rejected.
    assert_eq!(
        post(
            &app,
            "/api/v1/remediation-actions",
            bearer(owner),
            r#"{"name": "bad", "url": "http://10.0.0.1/x"}"#,
        )
        .await
        .0,
        StatusCode::UNPROCESSABLE_ENTITY
    );

    // Owner creates; capture-moment echo reveals url + headers.
    let (status, body) = post(
        &app,
        "/api/v1/remediation-actions",
        bearer(owner),
        &format!(
            r#"{{"name": "hook", "url": "{PUBLIC_URL}", "method": "POST", "headers": {{"X-Secret": "shhh"}}, "cooldown_seconds": 0}}"#
        ),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let created = parsed(&body);
    let id = created["id"].as_i64().unwrap() as i32;
    assert_eq!(created["url"], PUBLIC_URL);
    assert_eq!(created["headers"]["X-Secret"], "shhh");

    // Member reads see the url and header values masked.
    let (status, body) = get(
        &app,
        &format!("/api/v1/remediation-actions/{id}"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let read = parsed(&body);
    assert_eq!(read["url"], "********");
    assert_eq!(read["headers"]["X-Secret"], "********");

    // Masked placeholders are rejected on PATCH, never stored.
    assert_eq!(
        patch(
            &app,
            &format!("/api/v1/remediation-actions/{id}"),
            bearer(owner),
            r#"{"url": "********"}"#,
        )
        .await
        .0,
        StatusCode::UNPROCESSABLE_ENTITY
    );
    assert_eq!(
        patch(
            &app,
            &format!("/api/v1/remediation-actions/{id}"),
            bearer(owner),
            r#"{"headers": {"X-Secret": "********"}}"#,
        )
        .await
        .0,
        StatusCode::UNPROCESSABLE_ENTITY
    );

    // Unknown monitor scope is a 400.
    assert_eq!(
        post(
            &app,
            "/api/v1/remediation-actions",
            bearer(owner),
            &format!(r#"{{"name": "scoped", "url": "{PUBLIC_URL}", "monitor_id": 99999}}"#),
        )
        .await
        .0,
        StatusCode::BAD_REQUEST
    );

    // Test fire records a run (outcome depends on live network, so only
    // assert the shape and that the run landed).
    let (status, body) = post(
        &app,
        &format!("/api/v1/remediation-actions/{id}/test"),
        bearer(owner),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let result = parsed(&body);
    assert!(result["success"].is_boolean());
    assert!(result["duration_ms"].is_number());
    let (status, body) = get(
        &app,
        &format!("/api/v1/remediation-actions/{id}/runs"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let runs = parsed(&body);
    assert_eq!(runs.as_array().unwrap().len(), 1);
    assert_ne!(runs[0]["status"], "pending");

    // Cross-tenant isolation.
    assert_eq!(
        get(
            &app,
            &format!("/api/v1/remediation-actions/{id}"),
            bearer(outsider)
        )
        .await
        .0,
        StatusCode::NOT_FOUND
    );
}

#[tokio::test]
async fn config_import_export_masked_roundtrip() {
    let _guard = LOCK.lock().await;
    let Some((_pool, app)) = setup().await else {
        return;
    };
    let (owner, member, outsider, _org, _other) = seed_org(&_pool, "cfg").await;

    let doc = |dry_run: bool, header_value: &str| {
        format!(
            r#"{{"name": "init", "dry_run": {dry_run}, "monitors": [{{"name": "web", "url": "{PUBLIC_URL}", "request_headers": {{"Authorization": "{header_value}"}}}}], "slos": [{{"monitor": "web", "name": "avail", "target_pct": 99.9}}]}}"#
        )
    };

    // SSRF is enforced on import specs.
    assert_eq!(
        post(
            &app,
            "/api/v1/config/import",
            bearer(owner),
            r#"{"name": "bad", "dry_run": true, "monitors": [{"name": "m", "url": "http://127.0.0.1/"}], "slos": []}"#,
        )
        .await
        .0,
        StatusCode::UNPROCESSABLE_ENTITY
    );

    // Dry run previews but writes nothing.
    let (status, body) = post(
        &app,
        "/api/v1/config/import",
        bearer(owner),
        &doc(true, "Bearer abc123"),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let preview = parsed(&body);
    assert_eq!(preview["dry_run"], true);
    assert_eq!(preview["monitors_created"], 1);
    assert_eq!(preview["slos_created"], 1);
    assert!(preview["snapshot_id"].is_null());
    let (status, body) = get(&app, "/api/v1/config/export", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(parsed(&body)["monitors"].as_array().unwrap().len(), 0);

    // Real apply creates monitor + SLO and records a snapshot.
    let (status, body) = post(
        &app,
        "/api/v1/config/import",
        bearer(owner),
        &doc(false, "Bearer abc123"),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let applied = parsed(&body);
    assert_eq!(applied["monitors_created"], 1);
    assert_eq!(applied["slos_created"], 1);
    assert!(applied["snapshot_id"].is_number());

    // Export reveals credentials to a human writer, masks for a member.
    let (status, body) = get(&app, "/api/v1/config/export", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let export = parsed(&body);
    assert_eq!(export["monitors"].as_array().unwrap().len(), 1);
    assert_eq!(
        export["monitors"][0]["request_headers"]["Authorization"],
        "Bearer abc123"
    );
    assert_eq!(export["slos"].as_array().unwrap().len(), 1);

    let (status, body) = get(&app, "/api/v1/config/export", bearer(member)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        parsed(&body)["monitors"][0]["request_headers"]["Authorization"],
        "********"
    );

    // Snapshots list: member-facing payloads are masked.
    let (status, body) = get(&app, "/api/v1/config/snapshots", bearer(member)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let snapshots = parsed(&body);
    assert_eq!(snapshots["total"], 1);
    let payload: Value =
        serde_json::from_str(snapshots["items"][0]["payload_json"].as_str().unwrap()).unwrap();
    assert_eq!(
        payload["monitors"][0]["request_headers"]["Authorization"],
        "********"
    );

    // Re-importing with a masked header preserves the stored secret and
    // reports the monitor as unchanged (no column rewrite).
    let (status, body) = post(
        &app,
        "/api/v1/config/import",
        bearer(owner),
        &doc(false, "********"),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let roundtrip = parsed(&body);
    assert_eq!(roundtrip["monitors_created"], 0);
    assert_eq!(roundtrip["monitors_updated"], 0);
    let monitor_item = roundtrip["items"]
        .as_array()
        .unwrap()
        .iter()
        .find(|item| item["kind"] == "monitor")
        .unwrap();
    assert_eq!(monitor_item["action"], "unchanged");
    assert!(
        monitor_item["detail"]
            .as_str()
            .unwrap()
            .contains("preserved"),
        "{monitor_item}"
    );

    // Outsider sees only their own (empty) org.
    let (status, body) = get(&app, "/api/v1/config/export", bearer(outsider)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(parsed(&body)["monitors"].as_array().unwrap().len(), 0);
}

#[tokio::test]
async fn retention_settings_provision_patch_bounds_and_rbac() {
    let _guard = LOCK.lock().await;
    let Some((_pool, app)) = setup().await else {
        return;
    };
    let (owner, member, outsider, org, other_org) = seed_org(&_pool, "ret").await;

    // First read auto-provisions an all-NULL row; effective values fall
    // back to the global defaults.
    let (status, body) = get(&app, "/api/v1/retention/settings", bearer(member)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let read = parsed(&body);
    assert_eq!(read["org_id"], org);
    assert!(read["check_results_days"].is_null());
    assert_eq!(read["effective_check_results_days"], 90);
    assert_eq!(read["effective_audit_logs_days"], 365);

    // Members cannot patch; unknown fields and out-of-bounds values 422.
    assert_eq!(
        patch(
            &app,
            "/api/v1/retention/settings",
            bearer(member),
            r#"{"check_results_days": 45}"#
        )
        .await
        .0,
        StatusCode::FORBIDDEN
    );
    assert_eq!(
        patch(
            &app,
            "/api/v1/retention/settings",
            bearer(owner),
            r#"{"check_results_days": 10}"#
        )
        .await
        .0,
        StatusCode::UNPROCESSABLE_ENTITY
    );
    assert_eq!(
        patch(
            &app,
            "/api/v1/retention/settings",
            bearer(owner),
            r#"{"bogus_field": 1}"#
        )
        .await
        .0,
        StatusCode::UNPROCESSABLE_ENTITY
    );

    // Owner patch persists and drives the effective value.
    let (status, body) = patch(
        &app,
        "/api/v1/retention/settings",
        bearer(owner),
        r#"{"check_results_days": 45, "audit_logs_days": 400}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let updated = parsed(&body);
    assert_eq!(updated["check_results_days"], 45);
    assert_eq!(updated["effective_check_results_days"], 45);
    assert_eq!(updated["effective_audit_logs_days"], 400);

    // Clearing back to NULL restores the global default.
    let (status, body) = patch(
        &app,
        "/api/v1/retention/settings",
        bearer(owner),
        r#"{"check_results_days": null}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(parsed(&body)["check_results_days"].is_null());
    assert_eq!(parsed(&body)["effective_check_results_days"], 90);

    // Isolation: the outsider's row is their own org's, unaffected.
    let (status, body) = get(&app, "/api/v1/retention/settings", bearer(outsider)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(parsed(&body)["org_id"], other_org);
    assert!(parsed(&body)["check_results_days"].is_null());
}

#[tokio::test]
async fn maintenance_windows_recurrence_occurrences_calendar() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (owner, member, outsider, org, _other) = seed_org(&pool, "mw").await;

    // R0/R1: session maintenance writes are 410, so the creates below
    // go through a write-scoped API key (the Terraform path); session
    // reads and the member-403 assertion stay as-is.
    const WRITE_KEY: &str = "pg_live_test_p6b_mw_write_0001";
    insert_api_key(&pool, org, WRITE_KEY, r#"["read", "write"]"#).await;

    let now = Utc::now();
    let one_off_start = rfc3339(now + Duration::days(3));
    let one_off_end = rfc3339(now + Duration::days(3) + Duration::hours(2));
    let rec_start = rfc3339(now + Duration::days(2));
    let rec_end = rfc3339(now + Duration::days(2) + Duration::hours(2));
    let rec_until = rfc3339(now + Duration::days(6));

    // Member cannot create.
    assert_eq!(
        post(
            &app,
            "/api/v1/maintenance-windows",
            bearer(member),
            &format!(r#"{{"title": "one-off", "starts_at": "{one_off_start}", "ends_at": "{one_off_end}"}}"#),
        )
        .await
        .0,
        StatusCode::FORBIDDEN
    );

    // One-off window (API key: session creates are 410).
    let (status, body) = post(
        &app,
        "/api/v1/maintenance-windows",
        api_key_headers(WRITE_KEY),
        &format!(
            r#"{{"title": "one-off", "starts_at": "{one_off_start}", "ends_at": "{one_off_end}"}}"#
        ),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let one_off = parsed(&body);
    let one_off_id = one_off["id"].as_i64().unwrap() as i32;
    assert_eq!(one_off["recurrence"], "none");

    // Daily recurring template with subscriber notices opted in (API key).
    let (status, body) = post(
        &app,
        "/api/v1/maintenance-windows",
        api_key_headers(WRITE_KEY),
        &format!(
            r#"{{"title": "daily series", "starts_at": "{rec_start}", "ends_at": "{rec_end}", "recurrence": "daily", "recurrence_until": "{rec_until}", "notify_subscribers": true}}"#
        ),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let template = parsed(&body);
    let template_id = template["id"].as_i64().unwrap() as i32;
    assert!(template["next_occurrence_at"].is_string());

    // Default list shows templates only; include_occurrences materializes
    // the daily children created by the handler.
    let (status, body) = get(&app, "/api/v1/maintenance-windows", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(parsed(&body).as_array().unwrap().len(), 2);
    let (status, body) = get(
        &app,
        "/api/v1/maintenance-windows?include_occurrences=true",
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(parsed(&body).as_array().unwrap().len() > 2);

    // Occurrence preview expands the daily series.
    let until = rfc3339(now + Duration::days(8));
    let (status, body) = get(
        &app,
        &format!("/api/v1/maintenance-windows/{template_id}/occurrences?until={until}"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let occurrences = parsed(&body);
    assert!(occurrences.as_array().unwrap().len() >= 4, "{occurrences}");
    // One-off windows have no occurrences.
    let (status, body) = get(
        &app,
        &format!("/api/v1/maintenance-windows/{one_off_id}/occurrences"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(parsed(&body).as_array().unwrap().len(), 0);

    // Notices were planned for the opted-in series (starts within the
    // 7-day planning horizon).
    let (status, body) = get(
        &app,
        &format!("/api/v1/maintenance-windows/notices?window_id={template_id}"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(!parsed(&body).as_array().unwrap().is_empty());

    // Calendar over the next 10 days includes the one-off event.
    let cal_start = rfc3339(now - Duration::hours(1));
    let cal_end = rfc3339(now + Duration::days(10));
    let (status, body) = get(
        &app,
        &format!("/api/v1/maintenance-windows/calendar?start={cal_start}&end={cal_end}"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let events = parsed(&body);
    assert!(
        events
            .as_array()
            .unwrap()
            .iter()
            .any(|e| e["title"] == "one-off"),
        "{events}"
    );

    // Validation: ends_at must be after starts_at (API key, so the
    // request reaches validation instead of the session 410 gate).
    assert_eq!(
        post(
            &app,
            "/api/v1/maintenance-windows",
            api_key_headers(WRITE_KEY),
            &format!(
                r#"{{"title": "bad", "starts_at": "{one_off_end}", "ends_at": "{one_off_start}"}}"#
            ),
        )
        .await
        .0,
        StatusCode::UNPROCESSABLE_ENTITY
    );

    // Cross-tenant isolation: the outsider's listing must not include
    // this org's windows (the API has no single-window GET, mirroring
    // the Python router).
    let (status, body) = get(&app, "/api/v1/maintenance-windows", bearer(outsider)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(
        !parsed(&body)
            .as_array()
            .unwrap()
            .iter()
            .any(|w| w["id"] == one_off_id),
        "{body}"
    );
}

#[tokio::test]
async fn chaos_drills_lifecycle_and_cross_tenant() {
    let _guard = LOCK.lock().await;
    let Some((_pool, app)) = setup().await else {
        return;
    };
    let (owner, member, outsider, org, _other) = seed_org(&_pool, "drill").await;
    let id = insert_drill(&_pool, org, "primary failover").await;

    // M7 R1: manual writes are 410 for writers (no body validation on the
    // gated path), 403 for members. Reads keep working.
    assert_eq!(
        post(
            &app,
            "/api/v1/chaos-drills",
            bearer(member),
            r#"{"name": "d", "drill_type": "failover"}"#,
        )
        .await
        .0,
        StatusCode::FORBIDDEN
    );
    for payload in [
        r#"{"name": "d", "drill_type": "failover"}"#,
        r#"{"name": "d", "drill_type": "explode"}"#,
    ] {
        assert_eq!(
            post(&app, "/api/v1/chaos-drills", bearer(owner), payload)
                .await
                .0,
            StatusCode::GONE,
            "create should be 410 for payload {payload}"
        );
    }

    // Reads still work: summary counts the seeded planned drill and the
    // detail endpoint returns it.
    let (status, body) = get(&app, "/api/v1/chaos-drills/summary", bearer(member)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let summary = parsed(&body);
    assert_eq!(summary["total"], 1);
    assert_eq!(summary["planned"], 1);
    let (status, body) = get(&app, &format!("/api/v1/chaos-drills/{id}"), bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(parsed(&body)["status"], "planned");
    assert!(parsed(&body)["passed"].is_null());

    // Every id-scoped manual write is 410 for the owner, and the gated
    // paths have no side effects.
    for (method, path, body) in [
        ("start", format!("/api/v1/chaos-drills/{id}/start"), ""),
        (
            "complete",
            format!("/api/v1/chaos-drills/{id}/complete"),
            r#"{"passed": true, "outcome_notes": "failover worked"}"#,
        ),
        (
            "patch",
            format!("/api/v1/chaos-drills/{id}"),
            r#"{"name": "renamed"}"#,
        ),
    ] {
        let status = if method == "patch" {
            patch(&app, &path, bearer(owner), body).await.0
        } else {
            post(&app, &path, bearer(owner), body).await.0
        };
        assert_eq!(status, StatusCode::GONE, "{method} should be 410");
    }
    assert_eq!(
        delete(&app, &format!("/api/v1/chaos-drills/{id}"), bearer(owner))
            .await
            .0,
        StatusCode::GONE
    );
    let (status, body) = get(&app, &format!("/api/v1/chaos-drills/{id}"), bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(parsed(&body)["status"], "planned");
    assert_eq!(parsed(&body)["name"], "primary failover");

    // Cross-tenant isolation: reads and writes for another org are 404.
    assert_eq!(
        get(
            &app,
            &format!("/api/v1/chaos-drills/{id}"),
            bearer(outsider)
        )
        .await
        .0,
        StatusCode::NOT_FOUND
    );
    assert_eq!(
        post(
            &app,
            &format!("/api/v1/chaos-drills/{id}/start"),
            bearer(outsider),
            ""
        )
        .await
        .0,
        StatusCode::NOT_FOUND
    );
    assert_eq!(
        delete(
            &app,
            &format!("/api/v1/chaos-drills/{id}"),
            bearer(outsider)
        )
        .await
        .0,
        StatusCode::NOT_FOUND
    );

    // Summary is unchanged by the gated writes.
    let (status, body) = get(&app, "/api/v1/chaos-drills/summary", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(parsed(&body)["planned"], 1);
    assert_eq!(parsed(&body)["completed"], 0);
}
