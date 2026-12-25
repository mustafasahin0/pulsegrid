//! Integration tests for the Phase 6a routers: webhooks (HMAC secret
//! handling, SSRF, RBAC, cross-tenant isolation), alert channels
//! (secret split/encryption, masked round-trip, validation), inbound
//! integrations + public ingest (token auth, dedupe, incident opening,
//! body cap), and push subscriptions (upsert, foreign-endpoint 409).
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
use pulsegrid_rust::core::webpush::b64url_encode;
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
CREATE TABLE IF NOT EXISTS incident_clusters (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    fingerprint TEXT NOT NULL,
    title TEXT NOT NULL,
    occurrence_count INTEGER NOT NULL DEFAULT 1,
    first_seen TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (org_id, fingerprint)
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
CREATE TABLE IF NOT EXISTS push_subscriptions (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    endpoint TEXT NOT NULL UNIQUE,
    p256dh TEXT NOT NULL,
    auth_encrypted TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_used_at TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS inbound_integrations (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    source_type TEXT NOT NULL DEFAULT 'generic',
    ingest_token TEXT NOT NULL UNIQUE,
    default_severity TEXT NOT NULL DEFAULT 'warning',
    auto_create_incident BOOLEAN NOT NULL DEFAULT TRUE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    events_received INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS inbound_events (
    id SERIAL PRIMARY KEY,
    integration_id INTEGER NOT NULL REFERENCES inbound_integrations(id) ON DELETE CASCADE,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    external_id TEXT,
    title TEXT NOT NULL,
    severity TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    incident_id INTEGER,
    received_at TIMESTAMPTZ NOT NULL DEFAULT now()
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
        "TRUNCATE organizations, users, memberships, audit_logs, \
         incidents, incident_updates, incident_clusters, alert_channels, \
         webhook_endpoints, webhook_deliveries, notification_deliveries, \
         push_subscriptions, inbound_integrations, inbound_events \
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

/// (owner, member, outsider, org, other_org)
async fn seed_org(pool: &PgPool, suffix: &str) -> (i32, i32, i32, i32, i32) {
    let owner = insert_user(pool, &format!("p6a-{suffix}-owner@example.com"), "Owner").await;
    let member = insert_user(pool, &format!("p6a-{suffix}-member@example.com"), "Member").await;
    let outsider = insert_user(pool, &format!("p6a-{suffix}-out@example.com"), "Outsider").await;
    let org = insert_org(pool, &format!("P6a {suffix} Org"), &format!("p6a-{suffix}")).await;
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

/// 65-byte uncompressed P-256 point (0x04-prefixed) as base64url.
fn p256dh_b64() -> String {
    let mut bytes = vec![0x04u8];
    bytes.extend(0u8..64);
    b64url_encode(&bytes)
}

/// 16-byte auth secret as base64url.
fn auth_b64() -> String {
    b64url_encode(&[0u8; 16])
}

#[tokio::test]
async fn webhook_crud_rbac_ssrf_and_cross_tenant() {
    let _guard = LOCK.lock().await;
    let Some((_pool, app)) = setup().await else {
        return;
    };
    let (owner, member, outsider, _org, _other) = seed_org(&_pool, "wh").await;

    // Member cannot create.
    let (status, _) = post(
        &app,
        "/api/v1/webhooks",
        bearer(member),
        &format!(r#"{{"url": "{PUBLIC_URL}", "secret": "mysecret123"}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // Owner creates; capture moment echoes the URL, hint masks the secret.
    let (status, body) = post(
        &app,
        "/api/v1/webhooks",
        bearer(owner),
        &format!(
            r#"{{"url": "{PUBLIC_URL}", "name": "hooks", "secret": "mysecret123", "max_attempts": 3}}"#
        ),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let created = parsed(&body);
    let id = created["id"].as_i64().unwrap() as i32;
    assert_eq!(created["url"], PUBLIC_URL);
    assert_eq!(created["secret_hint"], "mysecret…");
    assert_eq!(created["max_attempts"], 3);

    // Reveal returns the full secret to a human owner.
    let (status, body) = get(
        &app,
        &format!("/api/v1/webhooks/{id}/secret"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(parsed(&body)["secret"], "mysecret123");

    // SSRF: private and metadata IPs rejected.
    for bad in [
        "https://127.0.0.1/hook",
        "https://10.0.0.1/hook",
        "https://169.254.169.254/latest",
    ] {
        let (status, _) = post(
            &app,
            "/api/v1/webhooks",
            bearer(owner),
            &format!(r#"{{"url": "{bad}"}}"#),
        )
        .await;
        assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{bad}");
    }

    // Member list sees the URL masked (non-writer role).
    let (status, body) = get(&app, "/api/v1/webhooks", bearer(member)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(parsed(&body)[0]["url"], "********");

    // Cross-tenant: outsider gets 404 on get-equivalent (PATCH/DELETE/secret).
    let (status, _) = patch(
        &app,
        &format!("/api/v1/webhooks/{id}"),
        bearer(outsider),
        r#"{"is_active": false}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(&app, &format!("/api/v1/webhooks/{id}"), bearer(outsider)).await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = get(
        &app,
        &format!("/api/v1/webhooks/{id}/secret"),
        bearer(outsider),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Explicit-null url rejected; null max_attempts leaves it unchanged.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/webhooks/{id}"),
        bearer(owner),
        r#"{"url": null}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
    let (status, body) = patch(
        &app,
        &format!("/api/v1/webhooks/{id}"),
        bearer(owner),
        r#"{"max_attempts": null}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(parsed(&body)["max_attempts"], 3);

    // Masked URL round-trip rejected.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/webhooks/{id}"),
        bearer(owner),
        r#"{"url": "********"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);

    // Owner deletes.
    let (status, _) = delete(&app, &format!("/api/v1/webhooks/{id}"), bearer(owner)).await;
    assert_eq!(status, StatusCode::NO_CONTENT);
    let (status, body) = get(&app, "/api/v1/webhooks", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(parsed(&body), Value::Array(vec![]));
}

#[tokio::test]
async fn alert_channel_secrets_masking_and_cross_tenant() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (owner, member, outsider, org, _other) = seed_org(&pool, "ac").await;

    // Member cannot create.
    let (status, _) = post(
        &app,
        "/api/v1/alert-channels",
        bearer(member),
        r#"{"type": "telegram", "config": {"bot_token": "123456:secret-token", "chat_id": "-1001"}}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // Owner creates a telegram channel; create echoes the submitted config.
    let (status, body) = post(
        &app,
        "/api/v1/alert-channels",
        bearer(owner),
        r#"{"type": "telegram", "config": {"bot_token": "123456:secret-token", "chat_id": "-1001"}}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let created = parsed(&body);
    let id = created["id"].as_i64().unwrap() as i32;
    assert_eq!(created["config"]["bot_token"], "123456:secret-token");

    // Telegram's bot_token lives in config_json (masked on read, as in
    // Python). Native-channel secrets (PagerDuty routing_key) are split
    // out and encrypted at rest — never plaintext in either column.
    let (status, body) = post(
        &app,
        "/api/v1/alert-channels",
        bearer(owner),
        r#"{"type": "pagerduty", "config": {"routing_key": "pd-secret-key-123"}}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let pd_id = parsed(&body)["id"].as_i64().unwrap() as i32;
    let (config_json, secrets_json): (String, Option<String>) =
        sqlx::query_as("SELECT config_json, secrets_json FROM alert_channels WHERE id = $1")
            .bind(pd_id)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert!(!config_json.contains("pd-secret-key-123"), "{config_json}");
    let secrets = secrets_json.expect("secret channel must store encrypted secrets");
    assert!(!secrets.contains("pd-secret-key-123"), "{secrets}");

    // Member list sees the token masked.
    let (status, body) = get(&app, "/api/v1/alert-channels", bearer(member)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(parsed(&body)[0]["config"]["bot_token"], "********");

    // Cross-tenant: outsider PATCH/DELETE/deliveries → 404.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/alert-channels/{id}"),
        bearer(outsider),
        r#"{"is_active": false}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/alert-channels/{id}"),
        bearer(outsider),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = get(
        &app,
        &format!("/api/v1/alert-channels/{id}/deliveries"),
        bearer(outsider),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Masked round-trip rejected.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/alert-channels/{id}"),
        bearer(owner),
        r#"{"config": {"bot_token": "********", "chat_id": "-1001"}}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);

    // Config replacement is wholesale: omitting bot_token (which lives
    // in config_json, not secrets_json) fails validation, exactly as in
    // Python — only stored *secrets* are preserved across a PATCH.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/alert-channels/{id}"),
        bearer(owner),
        r#"{"config": {"chat_id": "-2002"}}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);

    // A full replacement validates and is echoed back to the owner.
    let (status, body) = patch(
        &app,
        &format!("/api/v1/alert-channels/{id}"),
        bearer(owner),
        r#"{"config": {"bot_token": "123456:secret-token", "chat_id": "-2002"}}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(parsed(&body)["config"]["bot_token"], "123456:secret-token");
    assert_eq!(parsed(&body)["config"]["chat_id"], "-2002");

    // PATCH omitting a stored secret (PagerDuty routing_key) preserves
    // it: the public config updates and the encrypted secret still
    // decrypts to the original value.
    let (status, body) = patch(
        &app,
        &format!("/api/v1/alert-channels/{pd_id}"),
        bearer(owner),
        r#"{"config": {"source": "web"}}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(parsed(&body)["config"]["source"], "web");
    assert!(!parsed(&body)["config"]
        .to_string()
        .contains("pd-secret-key-123"));
    let (config_json, secrets_json): (String, Option<String>) =
        sqlx::query_as("SELECT config_json, secrets_json FROM alert_channels WHERE id = $1")
            .bind(pd_id)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert!(config_json.contains("\"source\":\"web\""), "{config_json}");
    assert!(!config_json.contains("pd-secret-key-123"), "{config_json}");
    let decrypted = pulsegrid_rust::core::channel_secrets::decrypt_stored_secrets(
        &Config {
            secret_key: Some(SECRET.to_string()),
            redis_url: None,
            ..Config::default()
        },
        "pagerduty",
        secrets_json.as_deref(),
    )
    .expect("preserved secret must still decrypt");
    assert_eq!(
        decrypted.get("routing_key").and_then(|v| v.as_str()),
        Some("pd-secret-key-123")
    );

    // Slack channel with a private webhook URL is SSRF-rejected; public IP passes.
    let (status, _) = post(
        &app,
        "/api/v1/alert-channels",
        bearer(owner),
        r#"{"type": "slack", "config": {"webhook_url": "https://127.0.0.1/hook"}}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
    let (status, _) = post(
        &app,
        "/api/v1/alert-channels",
        bearer(owner),
        &format!(r#"{{"type": "slack", "config": {{"webhook_url": "{PUBLIC_URL}"}}}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED);

    // SMS: consent required, template placeholders restricted.
    let (status, _) = post(
        &app,
        "/api/v1/alert-channels",
        bearer(owner),
        r#"{"type": "sms", "config": {"account_sid": "AC12345678", "auth_token": "token-12345", "from_number": "+15551234567", "recipients": ["+15550001111"], "consent_confirmed": false}}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
    let (status, _) = post(
        &app,
        "/api/v1/alert-channels",
        bearer(owner),
        r#"{"type": "sms", "config": {"account_sid": "AC12345678", "auth_token": "token-12345", "from_number": "+15551234567", "recipients": ["+15550001111"], "consent_confirmed": true, "body_template": "{details} down"}}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);

    // Test endpoint for a non-testable type is 422.
    let (status, _) = post(
        &app,
        &format!("/api/v1/alert-channels/{id}/test"),
        bearer(owner),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);

    // Owner deletes the telegram channel.
    let (status, _) = delete(&app, &format!("/api/v1/alert-channels/{id}"), bearer(owner)).await;
    assert_eq!(status, StatusCode::NO_CONTENT);
    let count: i64 = sqlx::query_scalar("SELECT COUNT(*) FROM alert_channels WHERE org_id = $1")
        .bind(org)
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(count, 2, "only the pagerduty and slack channels remain");
}

#[tokio::test]
async fn inbound_ingest_dedupe_and_cross_tenant() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (owner, member, outsider, _org, _other) = seed_org(&pool, "in").await;

    let (status, _) = post(
        &app,
        "/api/v1/inbound-integrations",
        bearer(member),
        r#"{"name": "Grafana"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    let (status, body) = post(
        &app,
        "/api/v1/inbound-integrations",
        bearer(owner),
        r#"{"name": "Grafana", "source_type": "grafana"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let created = parsed(&body);
    let id = created["id"].as_i64().unwrap() as i32;
    let token_value = created["ingest_token"].as_str().unwrap().to_string();
    assert_eq!(created["default_severity"], "warning");
    assert_eq!(created["auto_create_incident"], true);
    assert_eq!(created["events_received"], 0);

    // Cross-tenant: outsider cannot read/patch/delete; member cannot patch.
    let (status, _) = get(
        &app,
        &format!("/api/v1/inbound-integrations/{id}"),
        bearer(outsider),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/inbound-integrations/{id}"),
        bearer(outsider),
        r#"{"is_active": false}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = patch(
        &app,
        &format!("/api/v1/inbound-integrations/{id}"),
        bearer(member),
        r#"{"is_active": false}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // Explicit null on PATCH rejected.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/inbound-integrations/{id}"),
        bearer(owner),
        r#"{"name": null}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);

    // Unknown token → 404.
    let (status, _) = post(
        &app,
        "/api/v1/ingest/does-not-exist-token",
        vec![],
        r#"{"title": "x"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // First ingest opens an incident with the payload severity.
    let ingest = format!("/api/v1/ingest/{token_value}");
    let (status, body) = post(
        &app,
        &ingest,
        vec![],
        r#"{"title": "Disk full", "severity": "critical", "external_id": "ext-1"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let first = parsed(&body);
    assert_eq!(first["received"], true);
    let incident_id = first["incident_id"].as_i64().unwrap() as i32;
    let severity: String = sqlx::query_scalar("SELECT severity FROM incidents WHERE id = $1")
        .bind(incident_id)
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(severity, "critical");

    // Repeat with the same external_id dedupes onto the same open incident.
    let (status, body) = post(
        &app,
        &ingest,
        vec![],
        r#"{"title": "Disk full", "severity": "critical", "external_id": "ext-1"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(parsed(&body)["incident_id"], incident_id);
    let received: i32 =
        sqlx::query_scalar("SELECT events_received FROM inbound_integrations WHERE id = $1")
            .bind(id)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(received, 2);

    // Malformed payload falls back to the integration name as title.
    let (status, body) = post(&app, &ingest, vec![], "{not json").await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let event_id = parsed(&body)["event_id"].as_i64().unwrap() as i32;
    let title: String = sqlx::query_scalar("SELECT title FROM inbound_events WHERE id = $1")
        .bind(event_id)
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(title, "Grafana alert");

    // Events listing is org-scoped.
    let (status, body) = get(
        &app,
        &format!("/api/v1/inbound-integrations/{id}/events"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(parsed(&body).as_array().unwrap().len(), 3);
    let (status, _) = get(
        &app,
        &format!("/api/v1/inbound-integrations/{id}/events"),
        bearer(outsider),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Oversized body → 413.
    let big = "x".repeat(65_537);
    let (status, _) = post(&app, &ingest, vec![], &big).await;
    assert_eq!(status, StatusCode::PAYLOAD_TOO_LARGE);

    // Deactivate, then ingest → 403.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/inbound-integrations/{id}"),
        bearer(owner),
        r#"{"is_active": false}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let (status, _) = post(&app, &ingest, vec![], r#"{"title": "late"}"#).await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // Delete cascades events.
    let (status, _) = delete(
        &app,
        &format!("/api/v1/inbound-integrations/{id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::NO_CONTENT);
    let event_count: i64 =
        sqlx::query_scalar("SELECT COUNT(*) FROM inbound_events WHERE integration_id = $1")
            .bind(id)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(event_count, 0);
}

#[tokio::test]
async fn push_subscriptions_upsert_and_foreign_endpoint() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (owner, member, outsider, _org, _other) = seed_org(&pool, "push").await;

    // VAPID key unconfigured in development → 200 with an empty key.
    let (status, body) = get(
        &app,
        "/api/v1/push-subscriptions/vapid-public-key",
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(parsed(&body)["public_key"], "");

    let endpoint = "https://93.184.216.34/push/abc123";
    let sub_body = format!(
        r#"{{"endpoint": "{endpoint}", "p256dh": "{}", "auth": "{}"}}"#,
        p256dh_b64(),
        auth_b64()
    );

    // First create → 201, read exposes only the host.
    let (status, body) = post(&app, "/api/v1/push-subscriptions", bearer(owner), &sub_body).await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let created = parsed(&body);
    let sub_id = created["id"].as_i64().unwrap() as i32;
    assert_eq!(created["endpoint_host"], "93.184.216.34");
    assert!(created.get("endpoint").is_none(), "endpoint must not echo");

    // Same user re-subscribing the same endpoint refreshes → 200.
    let (status, _) = post(&app, "/api/v1/push-subscriptions", bearer(owner), &sub_body).await;
    assert_eq!(status, StatusCode::OK);

    // Another user (even in a different org) cannot claim the endpoint → 409.
    let (status, _) = post(
        &app,
        "/api/v1/push-subscriptions",
        bearer(outsider),
        &sub_body,
    )
    .await;
    assert_eq!(status, StatusCode::CONFLICT);

    // Invalid keys rejected.
    let (status, _) = post(
        &app,
        "/api/v1/push-subscriptions",
        bearer(owner),
        &format!(
            r#"{{"endpoint": "https://93.184.216.34/push/other", "p256dh": "AAAA", "auth": "{}"}}"#,
            auth_b64()
        ),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
    let (status, _) = post(
        &app,
        "/api/v1/push-subscriptions",
        bearer(owner),
        &format!(
            r#"{{"endpoint": "http://93.184.216.34/push/other", "p256dh": "{}", "auth": "{}"}}"#,
            p256dh_b64(),
            auth_b64()
        ),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);

    // List is own-rows only: member (same org, different user) sees none.
    let (status, body) = get(&app, "/api/v1/push-subscriptions", bearer(member)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(parsed(&body).as_array().unwrap().len(), 0);
    let (status, body) = get(&app, "/api/v1/push-subscriptions", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(parsed(&body).as_array().unwrap().len(), 1);

    // Foreign delete → 404; own delete → 200 (Python default).
    let (status, _) = delete(
        &app,
        &format!("/api/v1/push-subscriptions/{sub_id}"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/push-subscriptions/{sub_id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let count: i64 = sqlx::query_scalar("SELECT COUNT(*) FROM push_subscriptions")
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(count, 0);
}
