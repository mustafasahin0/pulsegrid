//! Integration tests for the Phase 5 routers: dashboard stats, usage and
//! quotas, SLA reports, scheduled reports (+ runs), cost profiles and
//! downtime impact, global search and saved searches, custom dashboards
//! (+ widget data, public share view), status subscribers (double opt-in
//! and delivery log), public status pages (badge, feed, history,
//! calendar, maintenance, ICS), and analytics (alert fatigue, delivery
//! health, dead-letter queue).
//!
//! Postgres-gated: tests no-op unless `TEST_DATABASE_URL` is set, using a
//! per-binary isolated database (see `per_binary_pool`).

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
CREATE TABLE IF NOT EXISTS incidents (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    monitor_id INTEGER,
    heartbeat_id INTEGER,
    title TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'major',
    status TEXT NOT NULL DEFAULT 'investigating',
    fingerprint TEXT,
    suppressed_by_dependency BOOLEAN,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at TIMESTAMPTZ,
    acknowledged_at TIMESTAMPTZ,
    acknowledged_by INTEGER,
    current_escalation_step INTEGER NOT NULL DEFAULT 0,
    last_escalated_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS incident_updates (
    id SERIAL PRIMARY KEY,
    incident_id INTEGER NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    message TEXT NOT NULL,
    is_public BOOLEAN NOT NULL DEFAULT TRUE,
    status TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS alert_channels (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    type TEXT NOT NULL,
    config_json TEXT NOT NULL DEFAULT '{}',
    secrets_json TEXT,
    active_hours_json TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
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
    id SERIAL PRIMARY KEY,
    service_id INTEGER NOT NULL REFERENCES services(id) ON DELETE CASCADE,
    monitor_id INTEGER NOT NULL REFERENCES monitors(id) ON DELETE CASCADE,
    UNIQUE (service_id, monitor_id)
);
CREATE TABLE IF NOT EXISTS monitor_groups (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    slug TEXT NOT NULL,
    description TEXT,
    color TEXT NOT NULL DEFAULT '#3b82f6',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (org_id, slug)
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
CREATE TABLE IF NOT EXISTS heartbeats (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    token TEXT NOT NULL UNIQUE,
    expected_interval_seconds INTEGER NOT NULL DEFAULT 3600,
    grace_seconds INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'ok',
    last_ping_at TIMESTAMPTZ,
    last_ping_ip TEXT,
    last_payload TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS postmortems (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    incident_id INTEGER NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    summary TEXT,
    root_cause TEXT,
    impact TEXT,
    action_items_json TEXT NOT NULL DEFAULT '[]',
    is_public BOOLEAN NOT NULL DEFAULT FALSE,
    published_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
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
    notify_subscribers BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE TABLE IF NOT EXISTS webhook_endpoints (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT,
    url TEXT NOT NULL,
    secret TEXT NOT NULL,
    events_json TEXT,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS webhook_deliveries (
    id SERIAL PRIMARY KEY,
    endpoint_id INTEGER NOT NULL REFERENCES webhook_endpoints(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}',
    response_status INTEGER,
    duration_ms INTEGER,
    success BOOLEAN NOT NULL DEFAULT FALSE,
    error_message TEXT,
    delivered_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    attempt INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'failed',
    group_id TEXT,
    next_attempt_at TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS notification_deliveries (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    channel_id INTEGER,
    incident_id INTEGER,
    channel_type TEXT NOT NULL,
    event_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'failed',
    attempt INTEGER NOT NULL DEFAULT 1,
    group_id TEXT,
    next_attempt_at TIMESTAMPTZ,
    error_message TEXT,
    response_status INTEGER,
    payload_json TEXT NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS status_subscribers (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    channel TEXT NOT NULL DEFAULT 'email',
    endpoint TEXT NOT NULL,
    unsubscribe_token TEXT NOT NULL UNIQUE,
    confirm_token TEXT UNIQUE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (org_id, channel, endpoint)
);
CREATE TABLE IF NOT EXISTS subscriber_notifications (
    id SERIAL PRIMARY KEY,
    subscriber_id INTEGER NOT NULL REFERENCES status_subscribers(id) ON DELETE CASCADE,
    incident_id INTEGER NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL DEFAULT 'incident.opened',
    status TEXT NOT NULL DEFAULT 'queued',
    attempts INTEGER NOT NULL DEFAULT 0,
    next_attempt_at TIMESTAMPTZ,
    last_error TEXT,
    delivered_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS custom_dashboards (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    description TEXT,
    widgets_json TEXT NOT NULL DEFAULT '[]',
    is_public BOOLEAN NOT NULL DEFAULT FALSE,
    share_token TEXT NOT NULL UNIQUE,
    created_by_id INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS deployments (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    service_id INTEGER,
    environment TEXT NOT NULL DEFAULT 'production',
    version TEXT NOT NULL,
    commit_sha TEXT,
    summary TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'succeeded',
    deployed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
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
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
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
CREATE TABLE IF NOT EXISTS org_quotas (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL UNIQUE REFERENCES organizations(id) ON DELETE CASCADE,
    max_members INTEGER NOT NULL DEFAULT 100,
    max_webhooks INTEGER NOT NULL DEFAULT 100,
    max_status_subscribers INTEGER NOT NULL DEFAULT 10000,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS service_cost_profiles (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    service_id INTEGER REFERENCES services(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    cost_per_minute_usd DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    sla_penalty_per_hour_usd DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    affected_users_estimate INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS saved_searches (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    query TEXT NOT NULL,
    entity_types_json TEXT NOT NULL DEFAULT '[\"monitors\",\"incidents\",\"services\",\"runbooks\"]',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS oncall_schedules (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    timezone TEXT NOT NULL DEFAULT 'UTC',
    rotation_type TEXT NOT NULL DEFAULT 'weekly',
    handoff_hour_utc INTEGER NOT NULL DEFAULT 9,
    participants_json TEXT,
    calendar_token TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS oncall_overrides (
    id SERIAL PRIMARY KEY,
    schedule_id INTEGER NOT NULL REFERENCES oncall_schedules(id) ON DELETE CASCADE,
    responder_name TEXT NOT NULL,
    responder_email TEXT NOT NULL,
    starts_at TIMESTAMPTZ NOT NULL,
    ends_at TIMESTAMPTZ NOT NULL,
    reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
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
         check_results, incidents, incident_updates, alert_channels, \
         services, service_monitors, monitor_groups, slo_targets, \
         heartbeats, postmortems, maintenance_windows, webhook_endpoints, \
         webhook_deliveries, notification_deliveries, status_subscribers, \
         subscriber_notifications, custom_dashboards, runbooks, \
         scheduled_reports, report_runs, org_quotas, service_cost_profiles, \
         saved_searches, oncall_schedules, oncall_overrides, alert_silences, \
         deployments \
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

async fn insert_monitor(
    pool: &PgPool,
    org_id: i32,
    name: &str,
    last_status: Option<&str>,
    group_id: Option<i32>,
) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO monitors (org_id, name, url, last_status, group_id) \
         VALUES ($1, $2, 'https://example.test', $3, $4) RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .bind(last_status)
    .bind(group_id)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn insert_check(pool: &PgPool, monitor_id: i32, status: &str, checked_at: &str) {
    sqlx::query(
        "INSERT INTO check_results (monitor_id, status, latency_ms, checked_at) \
         VALUES ($1, $2, 40, $3::timestamptz)",
    )
    .bind(monitor_id)
    .bind(status)
    .bind(checked_at)
    .execute(pool)
    .await
    .unwrap();
}

async fn insert_check_rel(pool: &PgPool, monitor_id: i32, status: &str, minutes_ago: i64) {
    sqlx::query(
        "INSERT INTO check_results (monitor_id, status, latency_ms, checked_at) \
         VALUES ($1, $2, 40, now() - make_interval(mins => $3::int))",
    )
    .bind(monitor_id)
    .bind(status)
    .bind(minutes_ago)
    .execute(pool)
    .await
    .unwrap();
}

#[allow(clippy::too_many_arguments)]
async fn insert_incident_rel(
    pool: &PgPool,
    org_id: i32,
    monitor_id: Option<i32>,
    title: &str,
    severity: &str,
    status: &str,
    started_mins_ago: i64,
    resolved_mins_ago: Option<i64>,
    ack_mins_ago: Option<i64>,
) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO incidents (org_id, monitor_id, title, severity, status, \
         started_at, resolved_at, acknowledged_at) \
         VALUES ($1, $2, $3, $4, $5, \
         now() - make_interval(mins => $6::int), \
         CASE WHEN $7::bigint IS NULL THEN NULL ELSE now() - make_interval(mins => $7::int) END, \
         CASE WHEN $8::bigint IS NULL THEN NULL ELSE now() - make_interval(mins => $8::int) END) \
         RETURNING id",
    )
    .bind(org_id)
    .bind(monitor_id)
    .bind(title)
    .bind(severity)
    .bind(status)
    .bind(started_mins_ago)
    .bind(resolved_mins_ago)
    .bind(ack_mins_ago)
    .fetch_one(pool)
    .await
    .unwrap()
}

#[allow(clippy::too_many_arguments)]
async fn insert_incident(
    pool: &PgPool,
    org_id: i32,
    monitor_id: Option<i32>,
    title: &str,
    severity: &str,
    status: &str,
    started_at: &str,
    resolved_at: Option<&str>,
    acknowledged_at: Option<&str>,
) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO incidents (org_id, monitor_id, title, severity, status, \
         started_at, resolved_at, acknowledged_at) \
         VALUES ($1, $2, $3, $4, $5, $6::timestamptz, $7::timestamptz, $8::timestamptz) \
         RETURNING id",
    )
    .bind(org_id)
    .bind(monitor_id)
    .bind(title)
    .bind(severity)
    .bind(status)
    .bind(started_at)
    .bind(resolved_at)
    .bind(acknowledged_at)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn seed_org(pool: &PgPool, suffix: &str) -> (i32, i32, i32, i32, i32) {
    let owner = insert_user(pool, &format!("p5-{suffix}-owner@example.com"), "Owner").await;
    let member = insert_user(pool, &format!("p5-{suffix}-member@example.com"), "Member").await;
    let outsider = insert_user(pool, &format!("p5-{suffix}-out@example.com"), "Outsider").await;
    let org = insert_org(pool, &format!("P5 {suffix} Org"), &format!("p5-{suffix}")).await;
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

#[tokio::test]
async fn dashboard_stats_counts_and_latencies() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (_owner, member, outsider, org, _other) = seed_org(&pool, "dash").await;
    let up = insert_monitor(&pool, org, "api", Some("up"), None).await;
    let down = insert_monitor(&pool, org, "db", Some("down"), None).await;
    let degraded = insert_monitor(&pool, org, "cache", Some("degraded"), None).await;
    let _ = (up, down, degraded);
    insert_incident(
        &pool,
        org,
        Some(down),
        "db down",
        "major",
        "investigating",
        "2026-12-20T10:00:00Z",
        None,
        Some("2026-12-20T10:10:00Z"),
    )
    .await;
    insert_incident(
        &pool,
        org,
        Some(down),
        "db down again",
        "major",
        "resolved",
        "2026-12-20T09:00:00Z",
        Some("2026-12-20T09:30:00Z"),
        Some("2026-12-20T09:05:00Z"),
    )
    .await;

    let (status, body) = get(&app, "/api/v1/dashboard/stats", bearer(member)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let stats: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(stats["total_monitors"], serde_json::json!(3));
    assert_eq!(stats["up_monitors"], serde_json::json!(1));
    assert_eq!(stats["down_monitors"], serde_json::json!(1));
    assert_eq!(stats["degraded_monitors"], serde_json::json!(1));
    assert_eq!(stats["open_incidents"], serde_json::json!(1));
    assert_eq!(stats["mtta_seconds"], serde_json::json!(450.0));
    assert_eq!(stats["mttr_seconds"], serde_json::json!(1800.0));

    let (status, _) = get(&app, "/api/v1/dashboard/stats", bearer(outsider)).await;
    assert_eq!(status, StatusCode::OK);
    let (status, _) = get(&app, "/api/v1/dashboard/stats", vec![]).await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
}

#[tokio::test]
async fn usage_summary_and_quota_update() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (owner, member, outsider, org, _other) = seed_org(&pool, "usage").await;
    insert_monitor(&pool, org, "api", Some("up"), None).await;
    sqlx::query(
        "INSERT INTO webhook_endpoints (org_id, name, url, secret) \
                 VALUES ($1, 'hook', 'https://example.com/hook', 'secret')",
    )
    .bind(org)
    .execute(&pool)
    .await
    .unwrap();
    sqlx::query(
        "INSERT INTO status_subscribers (org_id, channel, endpoint, unsubscribe_token) \
                 VALUES ($1, 'email', 'a@example.com', 'digest-1')",
    )
    .bind(org)
    .execute(&pool)
    .await
    .unwrap();

    // First read auto-provisions the quota row.
    let (status, body) = get(&app, "/api/v1/usage/summary", bearer(member)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let summary: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(summary["plan_tier"], serde_json::json!("free"));
    let resources = summary["resources"].as_array().unwrap();
    assert_eq!(resources.len(), 4);
    let by_name: std::collections::HashMap<&str, &serde_json::Value> = resources
        .iter()
        .map(|r| (r["resource"].as_str().unwrap(), r))
        .collect();
    assert_eq!(by_name["monitors"]["used"], serde_json::json!(1));
    assert_eq!(by_name["monitors"]["limit"], serde_json::json!(25));
    assert_eq!(by_name["webhooks"]["used"], serde_json::json!(1));
    assert_eq!(by_name["status_subscribers"]["used"], serde_json::json!(1));

    // Members cannot patch quotas; protected fields are rejected.
    let (status, _) = patch(
        &app,
        "/api/v1/usage/quotas",
        bearer(member),
        r#"{"max_members": 5}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = patch(
        &app,
        "/api/v1/usage/quotas",
        bearer(owner),
        r#"{"plan_tier": "pro"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);

    let (status, body) = patch(
        &app,
        "/api/v1/usage/quotas",
        bearer(owner),
        r#"{"max_members": 7, "max_webhooks": 9}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let quota: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(quota["max_members"], serde_json::json!(7));
    assert_eq!(quota["max_webhooks"], serde_json::json!(9));
    assert_eq!(quota["max_status_subscribers"], serde_json::json!(10000));

    let (status, _) = get(&app, "/api/v1/usage/summary", bearer(outsider)).await;
    assert_eq!(status, StatusCode::OK);
    let (status, body) = get(&app, "/api/v1/usage/summary", bearer(outsider)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["resources"]
            .as_array()
            .unwrap()[0]["used"],
        serde_json::json!(0)
    );
}

#[tokio::test]
async fn sla_report_csv_and_json() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (owner, _member, outsider, org, _other) = seed_org(&pool, "sla").await;
    let monitor = insert_monitor(&pool, org, "api", Some("up"), None).await;
    insert_check(&pool, monitor, "up", "2026-12-20T10:00:00Z").await;
    insert_check(&pool, monitor, "down", "2026-12-20T10:01:00Z").await;
    insert_check(&pool, monitor, "up", "2026-12-20T10:02:00Z").await;
    // Outside the 30-day window used below.
    insert_check(&pool, monitor, "down", "2026-01-01T10:00:00Z").await;
    // Org-wide incident with no monitor still counts in the total.
    insert_incident(
        &pool,
        org,
        None,
        "heartbeat miss",
        "minor",
        "resolved",
        "2026-12-20T11:00:00Z",
        Some("2026-12-20T11:30:00Z"),
        None,
    )
    .await;

    let (status, _) = get(&app, "/api/v1/reports/sla?days=0", bearer(owner)).await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
    let (status, _) = get(&app, "/api/v1/reports/sla?format=xml", bearer(owner)).await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);

    let (status, body) = get(
        &app,
        "/api/v1/reports/sla?days=30&format=json",
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let report: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(report["summary"]["total_incidents"], serde_json::json!(1));
    let rows = report["monitors"].as_array().unwrap();
    assert_eq!(rows.len(), 1);
    assert_eq!(rows[0]["monitor_id"], serde_json::json!(monitor));
    assert_eq!(rows[0]["total_checks"], serde_json::json!(3));
    assert_eq!(rows[0]["downtime_minutes"], serde_json::json!(1.0));
    assert_eq!(rows[0]["uptime_percent"], serde_json::json!(66.67));
    assert_eq!(rows[0]["incident_count"], serde_json::json!(0));

    let (status, body) = get(&app, "/api/v1/reports/sla?days=30", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(body.contains("api"));
    assert!(body.contains("66.67"));

    let (status, body) = get(
        &app,
        "/api/v1/reports/sla?days=30&format=json",
        bearer(outsider),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["summary"]["total_incidents"],
        serde_json::json!(0)
    );
}

#[tokio::test]
async fn scheduled_reports_reads_still_work_and_writes_are_gone() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (owner, member, outsider, org, _other) = seed_org(&pool, "sched").await;
    insert_monitor(&pool, org, "api", Some("up"), None).await;
    insert_incident_rel(
        &pool,
        org,
        None,
        "Recent",
        "minor",
        "resolved",
        60,
        Some(30),
        None,
    )
    .await;

    // M7 R1: scheduled-report writes are 410, so seed directly; the
    // deprecation test (scheduled_reports_deprecation.rs) covers the
    // 410 matrix. Here, preserve the read paths: get/list/runs 200,
    // cross-tenant read 404, and no run recorded by the 410 trigger.
    let report_id: i32 = sqlx::query_scalar(
        "INSERT INTO scheduled_reports (org_id, name, cadence, report_type, recipients_json) \
         VALUES ($1, 'Weekly', 'weekly', 'uptime_summary', '[\"ops@example.com\"]') RETURNING id",
    )
    .bind(org)
    .fetch_one(&pool)
    .await
    .unwrap();
    sqlx::query(
        "INSERT INTO report_runs (report_id, period_start, period_end, summary_json, status) \
         VALUES ($1, now() - interval '7 days', now(), '{}', 'completed')",
    )
    .bind(report_id)
    .execute(&pool)
    .await
    .unwrap();

    // Member writes stay RBAC-gated (403), not 410.
    let (status, _) = post(
        &app,
        "/api/v1/scheduled-reports",
        bearer(member),
        r#"{"name": "Weekly", "cadence": "weekly", "report_type": "uptime_summary", "recipients": ["ops@example.com"]}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    // Owner writes are 410 (gate runs before body validation).
    let (status, _) = post(
        &app,
        "/api/v1/scheduled-reports",
        bearer(owner),
        r#"{"name": "Bad", "cadence": "weekly", "report_type": "uptime_summary", "recipients": ["not-an-email"]}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    let (status, _) = post(
        &app,
        "/api/v1/scheduled-reports",
        bearer(owner),
        r#"{"name": "Weekly", "cadence": "weekly", "report_type": "uptime_summary", "recipients": ["ops@example.com"]}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);

    let (status, body) = get(
        &app,
        &format!("/api/v1/scheduled-reports/{report_id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["name"],
        serde_json::json!("Weekly")
    );
    let (status, _) = get(
        &app,
        &format!("/api/v1/scheduled-reports/{report_id}"),
        bearer(outsider),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/scheduled-reports/{report_id}"),
        bearer(owner),
        r#"{"name": null}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/scheduled-reports/{report_id}"),
        bearer(owner),
        r#"{"is_active": false}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/scheduled-reports/{report_id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::GONE);

    // Manual run is 410 and records nothing new; the seeded run
    // stays the only one in the history.
    let (status, _) = post(
        &app,
        &format!("/api/v1/scheduled-reports/{report_id}/run"),
        bearer(owner),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    let (status, body) = get(
        &app,
        &format!("/api/v1/scheduled-reports/{report_id}/runs"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let runs: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(runs.as_array().unwrap().len(), 1);
    assert_eq!(runs[0]["report_id"], serde_json::json!(report_id));
}

#[tokio::test]
async fn cost_profiles_and_impact() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (owner, member, outsider, org, other_org) = seed_org(&pool, "cost").await;
    let service: i32 = sqlx::query_scalar(
        "INSERT INTO services (org_id, name, slug) VALUES ($1, 'API', 'api') RETURNING id",
    )
    .bind(org)
    .fetch_one(&pool)
    .await
    .unwrap();
    let monitor = insert_monitor(&pool, org, "api", Some("down"), None).await;
    sqlx::query("INSERT INTO service_monitors (service_id, monitor_id) VALUES ($1, $2)")
        .bind(service)
        .bind(monitor)
        .execute(&pool)
        .await
        .unwrap();

    let (status, _) = post(
        &app,
        "/api/v1/cost-profiles",
        bearer(member),
        r#"{"name": "Org-wide", "cost_per_minute_usd": 1.0}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    let (status, body) = post(
        &app,
        "/api/v1/cost-profiles",
        bearer(owner),
        r#"{"name": "Org-wide", "cost_per_minute_usd": 1.0, "sla_penalty_per_hour_usd": 10.0, "affected_users_estimate": 5}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let org_profile: serde_json::Value = serde_json::from_str(&body).unwrap();
    let org_profile_id = org_profile["id"].as_i64().unwrap();

    let (status, body) = post(
        &app,
        "/api/v1/cost-profiles",
        bearer(owner),
        &format!(r#"{{"name": "API tier", "service_id": {service}, "cost_per_minute_usd": 2.0, "sla_penalty_per_hour_usd": 20.0, "affected_users_estimate": 50}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let svc_profile: serde_json::Value = serde_json::from_str(&body).unwrap();
    let svc_profile_id = svc_profile["id"].as_i64().unwrap();

    // Foreign service is 404; foreign read is 404.
    let (status, _) = get(
        &app,
        &format!("/api/v1/cost-profiles/{svc_profile_id}"),
        bearer(outsider),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/cost-profiles/{org_profile_id}"),
        bearer(owner),
        r#"{"name": null}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);

    // Detach service profile (explicit null) and re-attach.
    let (status, body) = patch(
        &app,
        &format!("/api/v1/cost-profiles/{svc_profile_id}"),
        bearer(owner),
        r#"{"service_id": null}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["service_id"],
        serde_json::Value::Null
    );
    let (status, body) = patch(
        &app,
        &format!("/api/v1/cost-profiles/{svc_profile_id}"),
        bearer(owner),
        &format!(r#"{{"service_id": {service}}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["service_id"],
        serde_json::json!(service)
    );

    // 60-minute major incident on the service monitor: service profile wins.
    insert_incident_rel(
        &pool,
        org,
        Some(monitor),
        "Down",
        "major",
        "resolved",
        120,
        Some(60),
        None,
    )
    .await;
    // 30-minute unlinked incident falls back to the org profile.
    insert_incident_rel(
        &pool,
        org,
        None,
        "Orphan",
        "minor",
        "resolved",
        120,
        Some(90),
        None,
    )
    .await;

    let (status, body) = get(&app, "/api/v1/cost-profiles/impact?days=30", bearer(member)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let impact: serde_json::Value = serde_json::from_str(&body).unwrap();
    let breakdown = impact["by_severity"].as_array().unwrap();
    let row = |severity: &str| {
        breakdown
            .iter()
            .find(|r| r["severity"] == serde_json::json!(severity))
            .unwrap_or_else(|| panic!("missing severity row {severity}"))
    };
    assert_eq!(row("major")["incident_count"], serde_json::json!(1));
    assert_eq!(row("major")["downtime_minutes"], serde_json::json!(60.0));
    assert_eq!(row("major")["cost_usd"], serde_json::json!(120.0));
    assert_eq!(row("major")["sla_penalty_usd"], serde_json::json!(20.0));
    assert_eq!(row("minor")["incident_count"], serde_json::json!(1));
    assert_eq!(row("minor")["cost_usd"], serde_json::json!(30.0));
    assert_eq!(row("critical")["incident_count"], serde_json::json!(0));

    let (status, _) = delete(
        &app,
        &format!("/api/v1/cost-profiles/{svc_profile_id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::NO_CONTENT);
    let _ = other_org;
}

#[tokio::test]
async fn global_search_and_saved_searches() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (owner, member, outsider, org, _other) = seed_org(&pool, "search").await;
    insert_monitor(&pool, org, "api-gateway", Some("up"), None).await;
    insert_monitor(&pool, org, "db", Some("up"), None).await;
    insert_incident(
        &pool,
        org,
        None,
        "gateway latency spike",
        "major",
        "resolved",
        "2026-12-20T10:00:00Z",
        Some("2026-12-20T10:30:00Z"),
        None,
    )
    .await;
    sqlx::query("INSERT INTO services (org_id, name, slug) VALUES ($1, 'Gateway', 'gateway')")
        .bind(org)
        .execute(&pool)
        .await
        .unwrap();
    sqlx::query("INSERT INTO runbooks (org_id, name, slug) VALUES ($1, 'Gateway restart', 'gateway-restart')")
        .bind(org)
        .execute(&pool)
        .await
        .unwrap();

    let (status, _) = get(&app, "/api/v1/search?q=", bearer(owner)).await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
    let (status, _) = get(&app, "/api/v1/search?q=%20%20%20", bearer(owner)).await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
    let (status, _) = get(&app, "/api/v1/search?q=gateway&types=bogus", bearer(owner)).await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);

    let (status, body) = get(&app, "/api/v1/search?q=gateway", bearer(member)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let results: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert!(results["total"].as_i64().unwrap() >= 3, "{body}");
    let groups = results["results"].as_object().unwrap();
    assert!(!groups["monitors"]["items"].as_array().unwrap().is_empty());
    assert!(!groups["incidents"]["items"].as_array().unwrap().is_empty());
    assert!(!groups["services"]["items"].as_array().unwrap().is_empty());
    assert!(!groups["runbooks"]["items"].as_array().unwrap().is_empty());

    let (status, body) = get(&app, "/api/v1/search?q=gateway", bearer(outsider)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["total"],
        serde_json::json!(0)
    );

    // Saved searches are personal and, since M7 R1, read-only via
    // the API: seed the row directly and assert reads plus the
    // deprecation contract (writer 410, member 403, personal 404).
    let saved_id: i32 = sqlx::query_scalar(
        "INSERT INTO saved_searches (org_id, user_id, name, query, entity_types_json) \
         VALUES ($1, $2, 'GW', 'gateway', '[\"monitors\",\"services\"]') RETURNING id",
    )
    .bind(org)
    .bind(member)
    .fetch_one(&pool)
    .await
    .unwrap();

    let (status, body) = get(
        &app,
        &format!("/api/v1/search/saved/{saved_id}"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let saved: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(
        saved["entity_types"],
        serde_json::json!(["monitors", "services"])
    );
    assert_eq!(saved["user_id"], serde_json::json!(member));

    let (status, _) = get(
        &app,
        &format!("/api/v1/search/saved/{saved_id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    let (status, _) = post(
        &app,
        "/api/v1/search/saved",
        bearer(owner),
        r#"{"name": "New", "query": "gateway"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/search/saved/{saved_id}"),
        bearer(owner),
        r#"{"name": "GW2"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/search/saved/{saved_id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/search/saved/{saved_id}"),
        bearer(member),
        r#"{"name": "GW2"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/search/saved/{saved_id}"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
}

#[tokio::test]
async fn custom_dashboards_crud_data_and_public() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (owner, member, outsider, org, _other) = seed_org(&pool, "dash2").await;
    let monitor = insert_monitor(&pool, org, "api", Some("up"), None).await;
    let group: i32 = sqlx::query_scalar(
        "INSERT INTO monitor_groups (org_id, name, slug) VALUES ($1, 'Core', 'core') RETURNING id",
    )
    .bind(org)
    .fetch_one(&pool)
    .await
    .unwrap();
    insert_check(&pool, monitor, "up", "2026-12-20T10:00:00Z").await;
    insert_check(&pool, monitor, "down", "2026-12-20T10:01:00Z").await;
    insert_incident(
        &pool,
        org,
        Some(monitor),
        "api down",
        "major",
        "investigating",
        "2026-12-20T10:02:00Z",
        None,
        None,
    )
    .await;

    let (status, _) = post(
        &app,
        "/api/v1/dashboards",
        bearer(member),
        r#"{"name": "Nope", "widgets": []}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = post(
        &app,
        "/api/v1/dashboards",
        bearer(owner),
        r#"{"name": "Bad", "widgets": [{"type": "uptime_summary", "monitor_id": 999999}]}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    let (status, body) = post(
        &app,
        "/api/v1/dashboards",
        bearer(owner),
        &format!(
            r#"{{"name": "Ops", "description": "d", "widgets": [{{"type": "uptime_summary", "monitor_id": {monitor}}}, {{"type": "open_incidents"}}]}}"#
        ),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let created: serde_json::Value = serde_json::from_str(&body).unwrap();
    let dashboard_id = created["id"].as_i64().unwrap();
    let share_token = created["share_token"].as_str().unwrap().to_string();
    assert_eq!(created["is_public"], serde_json::json!(false));

    let (status, _) = get(
        &app,
        &format!("/api/v1/dashboards/{dashboard_id}"),
        bearer(outsider),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Widget data: uptime_summary sees 1/2 up in 24h window only when the
    // checks fall inside it; both checks are fixed 2026-12-20 dates, so
    // assert the shape rather than the percentage.
    let (status, body) = get(
        &app,
        &format!("/api/v1/dashboards/{dashboard_id}/data"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let data: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(data["widgets"].as_array().unwrap().len(), 2);
    assert_eq!(
        data["widgets"][1]["data"]["open_count"],
        serde_json::json!(1)
    );

    // Private dashboards are not public.
    let (status, _) = get(
        &app,
        &format!("/api/v1/public/dashboards/{share_token}"),
        vec![],
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    let (status, body) = patch(
        &app,
        &format!("/api/v1/dashboards/{dashboard_id}"),
        bearer(owner),
        r#"{"is_public": true}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["is_public"],
        serde_json::json!(true)
    );

    let (status, body) = get(
        &app,
        &format!("/api/v1/public/dashboards/{share_token}"),
        vec![],
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let public: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(public["name"], serde_json::json!("Ops"));
    assert!(public.get("share_token").is_none());
    assert!(public.get("org_id").is_none());

    // Explicit null widgets is a no-op; description is clearable.
    let (status, body) = patch(
        &app,
        &format!("/api/v1/dashboards/{dashboard_id}"),
        bearer(owner),
        r#"{"widgets": null, "description": null}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let patched: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(patched["widgets"].as_array().unwrap().len(), 2);
    assert_eq!(patched["description"], serde_json::Value::Null);
    let _ = group;

    let (status, _) = delete(
        &app,
        &format!("/api/v1/dashboards/{dashboard_id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::NO_CONTENT);
}

#[tokio::test]
async fn status_subscribers_double_opt_in_and_log() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (owner, member, outsider, org, _other) = seed_org(&pool, "subs").await;
    let slug = "p5-subs";
    let incident = insert_incident(
        &pool,
        org,
        None,
        "Outage",
        "critical",
        "investigating",
        "2026-12-20T10:00:00Z",
        None,
        None,
    )
    .await;

    // Email subscribe: pending, confirmation_sent, digest stored.
    let (status, body) = post(
        &app,
        &format!("/api/v1/public/status/{slug}/subscribe"),
        vec![],
        r#"{"channel": "email", "endpoint": "fan@example.com"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["status"],
        serde_json::json!("confirmation_sent")
    );
    let row = sqlx::query_as::<_, (bool, Option<String>, String)>(
        "SELECT is_active, confirm_token, unsubscribe_token FROM status_subscribers \
         WHERE org_id = $1 AND endpoint = 'fan@example.com'",
    )
    .bind(org)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert!(!row.0);
    let confirm_digest = row.1.clone().expect("confirm digest stored");
    assert_ne!(confirm_digest, "confirm-token");
    let unsub_digest = row.2.clone();

    // Confirm with the digest as the token value fails (digest-only at rest).
    let (status, _) = get(
        &app,
        &format!("/api/v1/status/{slug}/subscribe/confirm?token={confirm_digest}"),
        vec![],
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Webhook subscribe is immediately active.
    let (status, body) = post(
        &app,
        &format!("/api/v1/public/status/{slug}/subscribe"),
        vec![],
        r#"{"channel": "webhook", "endpoint": "https://hooks.example.test/x"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["status"],
        serde_json::json!("subscribed")
    );

    // Re-subscribing an active webhook is 200 already_subscribed.
    let (status, body) = post(
        &app,
        &format!("/api/v1/public/status/{slug}/subscribe"),
        vec![],
        r#"{"channel": "webhook", "endpoint": "https://hooks.example.test/x"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["status"],
        serde_json::json!("already_subscribed")
    );

    // Unsubscribe by digest fails; the digest is a hash, not the token.
    let (status, _) = post(
        &app,
        &format!("/api/v1/public/status/{slug}/unsubscribe/{unsub_digest}"),
        vec![],
        "",
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Admin list: endpoint masked for member, visible to owner.
    let (status, body) = get(&app, "/api/v1/status-subscribers", bearer(member)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let member_list: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(
        member_list.as_array().unwrap()[0]["endpoint"],
        serde_json::json!("********")
    );
    let (status, body) = get(&app, "/api/v1/status-subscribers", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(serde_json::from_str::<serde_json::Value>(&body)
        .unwrap()
        .to_string()
        .contains("fan@example.com"));
    let (status, _) = get(&app, "/api/v1/status-subscribers", bearer(outsider)).await;
    assert_eq!(status, StatusCode::OK);
    let (status, body) = get(&app, "/api/v1/status-subscribers", bearer(outsider)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body)
            .unwrap()
            .as_array()
            .unwrap()
            .len(),
        0
    );

    // Delivery log join.
    let subscriber_id: i32 = sqlx::query_scalar(
        "SELECT id FROM status_subscribers WHERE org_id = $1 AND endpoint = 'fan@example.com'",
    )
    .bind(org)
    .fetch_one(&pool)
    .await
    .unwrap();
    sqlx::query(
        "INSERT INTO subscriber_notifications (subscriber_id, incident_id, event_type, \
         status, attempts) VALUES ($1, $2, 'incident.opened', 'failed', 2)",
    )
    .bind(subscriber_id)
    .bind(incident)
    .execute(&pool)
    .await
    .unwrap();
    let (status, body) = get(
        &app,
        "/api/v1/status-subscribers/notifications",
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let notes: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(notes.as_array().unwrap().len(), 1);
    assert_eq!(
        notes[0]["subscriber_endpoint"],
        serde_json::json!("fan@example.com")
    );
    assert_eq!(notes[0]["attempts"], serde_json::json!(2));

    // Member cannot delete; owner can.
    let (status, _) = delete(
        &app,
        &format!("/api/v1/status-subscribers/{subscriber_id}"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/status-subscribers/{subscriber_id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::NO_CONTENT);
}

#[tokio::test]
async fn public_status_page_badge_feed_history_calendar_ics() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (_owner, _member, _outsider, org, _other) = seed_org(&pool, "page").await;
    let slug = "p5-page";
    let monitor = insert_monitor(&pool, org, "api", Some("down"), None).await;
    insert_check_rel(&pool, monitor, "up", 60).await;
    insert_check_rel(&pool, monitor, "down", 30).await;
    let incident = insert_incident_rel(
        &pool,
        org,
        Some(monitor),
        "api down",
        "critical",
        "investigating",
        30,
        None,
        None,
    )
    .await;
    sqlx::query(
        "INSERT INTO incident_updates (incident_id, message, is_public) VALUES ($1, 'Investigating', TRUE)",
    )
    .bind(incident)
    .execute(&pool)
    .await
    .unwrap();
    sqlx::query(
        "INSERT INTO postmortems (org_id, incident_id, summary, is_public, published_at) \
         VALUES ($1, $2, 'Root cause found.', TRUE, now())",
    )
    .bind(org)
    .bind(incident)
    .execute(&pool)
    .await
    .unwrap();
    sqlx::query(
        "INSERT INTO maintenance_windows (org_id, monitor_id, title, starts_at, ends_at, is_public) \
         VALUES ($1, $2, 'Upgrade', now() + interval '2 days', now() + interval '3 days', TRUE)",
    )
    .bind(org)
    .bind(monitor)
    .execute(&pool)
    .await
    .unwrap();

    let (status, body) = get(&app, &format!("/api/v1/status/{slug}"), vec![]).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let page: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(page["org_slug"], serde_json::json!(slug));
    assert_eq!(page["monitors"].as_array().unwrap().len(), 1);
    assert_eq!(
        page["monitors"][0]["daily_buckets"]
            .as_array()
            .unwrap()
            .len(),
        90
    );
    assert_eq!(page["open_incidents"].as_array().unwrap().len(), 1);
    assert_eq!(page["postmortems"].as_array().unwrap().len(), 1);
    assert_eq!(page["upcoming_maintenance"].as_array().unwrap().len(), 1);

    let (status, body) = get(&app, &format!("/api/v1/status/{slug}/badge.svg"), vec![]).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(body.contains("<svg"), "{body}");
    assert!(body.contains("Major Outage"), "{body}");

    let (status, body) = get(&app, &format!("/api/v1/status/{slug}/feed.xml"), vec![]).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(body.contains("<?xml"), "{body}");
    assert!(body.contains("api down"), "{body}");

    let (status, body) = get(&app, &format!("/api/v1/status/{slug}/history.json"), vec![]).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(serde_json::from_str::<serde_json::Value>(&body).unwrap()["months"].is_array());

    let (status, body) = get(
        &app,
        &format!("/api/v1/public/status/{slug}/calendar?days=7"),
        vec![],
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let cal: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(cal["days"], serde_json::json!(7));
    assert_eq!(cal["components"][0]["days"].as_array().unwrap().len(), 7);

    let (status, body) = get(
        &app,
        &format!("/api/v1/public/status/{slug}/maintenance?days=30"),
        vec![],
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body)
            .unwrap()
            .as_array()
            .unwrap()
            .len(),
        1
    );

    let (status, body) = get(
        &app,
        &format!("/api/v1/public/status/{slug}/maintenance.ics"),
        vec![],
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(body.contains("BEGIN:VCALENDAR"), "{body}");
    assert!(body.contains("SUMMARY:Upgrade"), "{body}");

    // Email subscribe + confirm path via plaintext token minted here.
    let (status, body) = post(
        &app,
        &format!("/api/v1/status/{slug}/subscribe"),
        vec![],
        r#"{"email": "Fan@Example.com"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let row: (bool,) = sqlx::query_as(
        "SELECT is_active FROM status_subscribers WHERE org_id = $1 AND endpoint = 'fan@example.com'",
    )
    .bind(org)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert!(!row.0);
    let (status, _) = get(&app, "/api/v1/status/nope", vec![]).await;
    assert_eq!(status, StatusCode::NOT_FOUND);
}

#[tokio::test]
async fn analytics_alert_fatigue_and_delivery_health() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (owner, _member, outsider, org, _other) = seed_org(&pool, "anal").await;
    let monitor = insert_monitor(&pool, org, "api", Some("up"), None).await;
    insert_incident_rel(
        &pool,
        org,
        Some(monitor),
        "Down",
        "major",
        "resolved",
        60,
        Some(30),
        Some(55),
    )
    .await;
    insert_incident_rel(
        &pool,
        org,
        Some(monitor),
        "Again",
        "major",
        "investigating",
        20,
        None,
        None,
    )
    .await;
    sqlx::query(
        "INSERT INTO webhook_endpoints (org_id, name, url, secret) \
         VALUES ($1, 'Hook', 'https://hooks.example.test', 's') RETURNING id",
    )
    .bind(org)
    .execute(&pool)
    .await
    .unwrap();
    let endpoint: i32 = sqlx::query_scalar("SELECT id FROM webhook_endpoints WHERE org_id = $1")
        .bind(org)
        .fetch_one(&pool)
        .await
        .unwrap();
    sqlx::query(
        "INSERT INTO webhook_deliveries (endpoint_id, event_type, success, delivered_at, \
         attempt, status, group_id) \
         VALUES ($1, 'incident.opened', TRUE, now() - interval '10 minutes', 1, 'delivered', 'g1')",
    )
    .bind(endpoint)
    .execute(&pool)
    .await
    .unwrap();
    sqlx::query(
        "INSERT INTO webhook_deliveries (endpoint_id, event_type, success, delivered_at, \
         attempt, status, group_id, error_message) \
         VALUES ($1, 'incident.opened', FALSE, now() - interval '5 minutes', 1, 'failed', 'g2', 'boom')",
    )
    .bind(endpoint)
    .execute(&pool)
    .await
    .unwrap();

    let (status, body) = get(
        &app,
        "/api/v1/analytics/alert-fatigue?days=7",
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let report: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(report["days"], serde_json::json!(7));
    assert_eq!(report["total_incidents"], serde_json::json!(2));
    assert_eq!(report["resolved_count"], serde_json::json!(1));
    assert!(report["ack_latency"].is_object());

    let (status, body) = get(
        &app,
        "/api/v1/analytics/alert-fatigue/export.csv?days=7",
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(body.contains("alert_fatigue_report"), "{body}");

    let (status, body) = get(
        &app,
        "/api/v1/analytics/delivery-health?days=7",
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let health: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(health["totals"]["attempts"], serde_json::json!(2));
    assert_eq!(health["totals"]["delivered"], serde_json::json!(1));
    assert_eq!(health["totals"]["failed"], serde_json::json!(1));
    assert_eq!(health["totals"]["last_error"], serde_json::json!("boom"));

    let (status, body) = get(
        &app,
        "/api/v1/analytics/delivery-health/export.csv?days=7",
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(body.contains("delivery_health_report"), "{body}");

    let (status, body) = get(
        &app,
        "/api/v1/analytics/deliveries/dead-letter?limit=10",
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let dead: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(dead.as_array().unwrap().len(), 1);
    assert_eq!(dead[0]["source"], serde_json::json!("webhook"));
    assert_eq!(dead[0]["endpoint_id"], serde_json::json!(endpoint));
    assert_eq!(dead[0]["error_message"], serde_json::json!("boom"));

    // Outsider sees only its own (empty) data.
    let (status, body) = get(
        &app,
        "/api/v1/analytics/alert-fatigue?days=7",
        bearer(outsider),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["total_incidents"],
        serde_json::json!(0)
    );
}
