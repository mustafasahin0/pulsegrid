//! Integration tests for the Phase 3a monitors core: CRUD + validation,
//! credential masking and masked round-trip preservation, revision
//! restore with redaction, check-now persistence, and org isolation
//! across monitors, groups, and dependencies.

use std::sync::Arc;
use tokio::sync::Mutex;

use std::net::SocketAddr;

use axum::body::Body;
use axum::extract::ConnectInfo;
use axum::http::{header, Method, Request, StatusCode};
use pulsegrid_rust::app::build_router;
use pulsegrid_rust::config::Config;
use pulsegrid_rust::core::security::{create_token, hash_token};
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
CREATE TABLE IF NOT EXISTS monitor_revisions (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
    monitor_id INTEGER NOT NULL,
    version INTEGER NOT NULL,
    snapshot TEXT NOT NULL,
    changed_by_id INTEGER,
    change_summary TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (monitor_id, version)
);
CREATE TABLE IF NOT EXISTS monitor_groups (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    slug TEXT NOT NULL,
    description TEXT,
    color TEXT NOT NULL DEFAULT '#3b82f6',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (org_id, slug)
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
CREATE TABLE IF NOT EXISTS probe_agents (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL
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
        "TRUNCATE organizations, users, memberships, monitors, monitor_revisions, \
         monitor_groups, monitor_dependencies, check_results, probe_agents, api_keys, audit_logs \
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

fn api_key_headers(raw_key: &str) -> Vec<(&'static str, String)> {
    vec![("X-API-Key", raw_key.to_string())]
}

const WRITE_KEY: &str = "pg_live_test_write_key_0001";

const CREATE_HTTP: &str = r#"{
    "name": "api", "url": "https://example.com", "method": "GET",
    "interval_seconds": 60, "timeout_ms": 5000, "expected_status": 200,
    "failure_threshold": 3,
    "request_headers_json": "{\"Authorization\": \"Bearer s3cr3t\"}"
}"#;

// Session-authenticated manual writes return 410 (M7 R0/R1), so
// HTTP monitor writes in this suite go through a write-scoped API
// key — the machine path Terraform uses.
async fn create_monitor(app: &axum::Router, raw_key: &str, body: &str) -> serde_json::Value {
    let (status, body) = post(app, "/api/v1/monitors", api_key_headers(raw_key), body).await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    serde_json::from_str(&body).unwrap()
}

#[tokio::test]
async fn crud_masks_credentials_and_preserves_masked_round_trip() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "owner@example.com").await;
    let member = insert_user(&pool, "member@example.com").await;
    let org = insert_org(&pool, "Monitors Org", "monitors-org").await;
    insert_membership(&pool, owner, org, "owner").await;
    insert_membership(&pool, member, org, "member").await;
    insert_api_key(&pool, org, WRITE_KEY, r#"["read", "write"]"#).await;

    // Members cannot create monitors.
    let (status, _) = post(&app, "/api/v1/monitors", bearer(member), CREATE_HTTP).await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // Validation: bad method -> 422 (via API key; session writes 410).
    let (status, _) = post(
        &app,
        "/api/v1/monitors",
        api_key_headers(WRITE_KEY),
        r#"{"name": "bad", "url": "https://example.com", "method": "FETCH", "interval_seconds": 60, "timeout_ms": 5000, "expected_status": 200, "failure_threshold": 3}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);

    let created = create_monitor(&app, WRITE_KEY, CREATE_HTTP).await;
    let id = created["id"].as_i64().unwrap();
    // API-key write responses mask credentials; human writer reads
    // reveal them (Python parity); members see the masked form.
    assert!(!created.to_string().contains("s3cr3t"), "{created}");
    let (status, body) = get(&app, &format!("/api/v1/monitors/{id}"), bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(
        body.contains("s3cr3t"),
        "owner read should reveal credential: {body}"
    );
    let (status, body) = get(&app, &format!("/api/v1/monitors/{id}"), bearer(member)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let member_view: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(
        member_view["request_headers_json"],
        serde_json::json!("{\"Authorization\": \"********\"}")
    );
    assert!(!member_view.to_string().contains("s3cr3t"));

    // Duplicate name in the same org -> 409.
    let (status, _) = post(
        &app,
        "/api/v1/monitors",
        api_key_headers(WRITE_KEY),
        CREATE_HTTP,
    )
    .await;
    assert_eq!(status, StatusCode::CONFLICT);

    // Masked round-trip PATCH must not clobber the stored secret.
    let (status, body) = patch(
        &app,
        &format!("/api/v1/monitors/{id}"),
        api_key_headers(WRITE_KEY),
        r#"{"interval_seconds": 120, "request_headers_json": "{\"Authorization\": \"********\"}"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let stored: String =
        sqlx::query_scalar("SELECT request_headers_json FROM monitors WHERE id = $1")
            .bind(id as i32)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert!(
        stored.contains("s3cr3t"),
        "stored headers clobbered: {stored}"
    );

    // A revision was recorded for the change (v1 initial + v2 patch).
    let (status, body) = get(
        &app,
        &format!("/api/v1/monitors/{id}/revisions"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let revisions: Vec<serde_json::Value> = serde_json::from_str(&body).unwrap();
    assert_eq!(revisions.len(), 2);
    assert_eq!(revisions[0]["version"], serde_json::json!(2));

    // Delete -> 204, then get -> 404.
    let (status, _) = delete(
        &app,
        &format!("/api/v1/monitors/{id}"),
        api_key_headers(WRITE_KEY),
    )
    .await;
    assert_eq!(status, StatusCode::NO_CONTENT);
    let (status, _) = get(&app, &format!("/api/v1/monitors/{id}"), bearer(owner)).await;
    assert_eq!(status, StatusCode::NOT_FOUND);
}

#[tokio::test]
async fn revision_restore_reverts_and_redacts() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "restore-owner@example.com").await;
    let org = insert_org(&pool, "Restore Org", "restore-org").await;
    insert_membership(&pool, owner, org, "owner").await;
    insert_api_key(&pool, org, WRITE_KEY, r#"["read", "write"]"#).await;

    let created = create_monitor(&app, WRITE_KEY, CREATE_HTTP).await;
    let id = created["id"].as_i64().unwrap();
    let (status, _) = patch(
        &app,
        &format!("/api/v1/monitors/{id}"),
        api_key_headers(WRITE_KEY),
        r#"{"url": "https://other.example.com", "interval_seconds": 300}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK);

    let (status, body) = get(
        &app,
        &format!("/api/v1/monitors/{id}/revisions"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let revisions: Vec<serde_json::Value> = serde_json::from_str(&body).unwrap();
    let v1 = revisions
        .iter()
        .find(|r| r["version"] == serde_json::json!(1))
        .unwrap();
    let v1_id = v1["id"].as_i64().unwrap();

    // Member reads mask the credential snapshot; only human writers see it.
    let member = insert_user(&pool, "restore-member@example.com").await;
    insert_membership(&pool, member, org, "member").await;
    let (status, body) = get(
        &app,
        &format!("/api/v1/monitors/{id}/revisions/{v1_id}"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(
        !body.contains("s3cr3t"),
        "revision leaked secret to member: {body}"
    );
    let (status, body) = get(
        &app,
        &format!("/api/v1/monitors/{id}/revisions/{v1_id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(
        body.contains("s3cr3t"),
        "writer should see stored credential: {body}"
    );

    // Restore v1 via API key (manual session restores are deprecated
    // with 410): url and interval revert.
    let (status, body) = post(
        &app,
        &format!("/api/v1/monitors/{id}/revisions/{v1_id}/restore"),
        api_key_headers(WRITE_KEY),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let restored: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(restored["url"], serde_json::json!("https://example.com"));
    assert_eq!(restored["interval_seconds"], serde_json::json!(60));
}

#[tokio::test]
async fn check_now_persists_down_result_and_history() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "check-owner@example.com").await;
    let org = insert_org(&pool, "Check Org", "check-org").await;
    insert_membership(&pool, owner, org, "owner").await;
    insert_api_key(&pool, org, WRITE_KEY, r#"["read", "write"]"#).await;

    let created = create_monitor(
        &app,
        WRITE_KEY,
        r#"{"name": "dead-tcp", "url": "1.1.1.1:1", "monitor_type": "tcp", "interval_seconds": 60, "timeout_ms": 2000, "expected_status": 200, "failure_threshold": 3}"#,
    )
    .await;
    let id = created["id"].as_i64().unwrap();

    let (status, body) = post(
        &app,
        &format!("/api/v1/monitors/{id}/check-now"),
        bearer(owner),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let result: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(result["monitor_id"], serde_json::json!(id));
    assert_eq!(result["status"], serde_json::json!("down"));
    assert_eq!(result["region"], serde_json::json!("us-east"));

    let (status, body) = get(
        &app,
        &format!("/api/v1/monitors/{id}/history"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let history: Vec<serde_json::Value> = serde_json::from_str(&body).unwrap();
    assert_eq!(history.len(), 1);
    assert_eq!(history[0]["status"], serde_json::json!("down"));

    let (status, _) = get(&app, &format!("/api/v1/monitors/{id}/stats"), bearer(owner)).await;
    assert_eq!(status, StatusCode::OK);
}

#[tokio::test]
async fn check_now_blocks_private_tcp_target_at_probe_time() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "probe-guard-owner@example.com").await;
    let org = insert_org(&pool, "Probe Guard Org", "probe-guard-org").await;
    insert_membership(&pool, owner, org, "owner").await;

    // Insert a loopback TCP monitor directly, bypassing save-time SSRF
    // validation, so the check-time pin must be what blocks the dial.
    let id: i32 = sqlx::query_scalar(
        "INSERT INTO monitors (org_id, name, url, monitor_type, regions_json, \
         interval_seconds, timeout_ms, expected_status, failure_threshold) \
         VALUES ($1, 'loopback-tcp', '127.0.0.1:1', 'tcp', '[\"us-east\"]', \
         60, 2000, 200, 3) RETURNING id",
    )
    .bind(org)
    .fetch_one(&pool)
    .await
    .expect("direct insert");

    let (status, body) = post(
        &app,
        &format!("/api/v1/monitors/{id}/check-now"),
        bearer(owner),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let result: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(result["status"], serde_json::json!("down"));
    assert!(
        result["error_message"]
            .as_str()
            .is_some_and(|msg| msg.contains("SSRFBlocked")),
        "expected SSRFBlocked at probe time, got: {body}"
    );
}

#[tokio::test]
async fn restore_with_no_changes_still_records_a_revision() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "restore-noop-owner@example.com").await;
    let org = insert_org(&pool, "Restore Noop Org", "restore-noop-org").await;
    insert_membership(&pool, owner, org, "owner").await;
    insert_api_key(&pool, org, WRITE_KEY, r#"["read", "write"]"#).await;

    let created = create_monitor(&app, WRITE_KEY, CREATE_HTTP).await;
    let id = created["id"].as_i64().unwrap();

    let (status, body) = get(
        &app,
        &format!("/api/v1/monitors/{id}/revisions"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let revisions: Vec<serde_json::Value> = serde_json::from_str(&body).unwrap();
    assert_eq!(revisions.len(), 1, "expected only v1 after create: {body}");
    let v1_id = revisions[0]["id"].as_i64().unwrap();

    // Restoring v1 while the monitor is already at v1 state changes
    // nothing; Python still records a revision unconditionally.
    // Manual session restores are deprecated (410), so this goes
    // through the API-key path.
    let (status, body) = post(
        &app,
        &format!("/api/v1/monitors/{id}/revisions/{v1_id}/restore"),
        api_key_headers(WRITE_KEY),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");

    let (status, body) = get(
        &app,
        &format!("/api/v1/monitors/{id}/revisions"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let revisions: Vec<serde_json::Value> = serde_json::from_str(&body).unwrap();
    assert_eq!(
        revisions.len(),
        2,
        "restore must record a revision even with no changes: {body}"
    );
    assert_eq!(revisions[0]["version"], serde_json::json!(2));
    assert!(
        revisions[0]["change_summary"]
            .as_str()
            .is_some_and(|summary| summary.contains("Restored from v1")),
        "expected restore summary, got: {body}"
    );
}

#[tokio::test]
async fn cross_tenant_isolation_for_monitors_groups_and_dependencies() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner_a = insert_user(&pool, "a@example.com").await;
    let owner_b = insert_user(&pool, "b@example.com").await;
    let org_a = insert_org(&pool, "Org A", "org-a").await;
    let org_b = insert_org(&pool, "Org B", "org-b").await;
    insert_membership(&pool, owner_a, org_a, "owner").await;
    insert_membership(&pool, owner_b, org_b, "owner").await;
    insert_api_key(&pool, org_a, WRITE_KEY, r#"["read", "write"]"#).await;

    let first = create_monitor(&app, WRITE_KEY, CREATE_HTTP).await;
    let first_id = first["id"].as_i64().unwrap();
    let second = create_monitor(
        &app,
        WRITE_KEY,
        r#"{"name": "db", "url": "1.1.1.1:5432", "monitor_type": "tcp", "interval_seconds": 60, "timeout_ms": 2000, "expected_status": 200, "failure_threshold": 3}"#,
    )
    .await;
    let second_id = second["id"].as_i64().unwrap();

    // Org B cannot read, patch, or delete Org A's monitors.
    for (method, path) in [
        (Method::GET, format!("/api/v1/monitors/{first_id}")),
        (Method::PATCH, format!("/api/v1/monitors/{first_id}")),
        (Method::DELETE, format!("/api/v1/monitors/{first_id}")),
    ] {
        let (status, _) = request(
            &app,
            method,
            &path,
            bearer(owner_b),
            Some(r#"{"interval_seconds": 90}"#.to_string()),
        )
        .await;
        assert_eq!(status, StatusCode::NOT_FOUND, "{path}");
    }
    let (status, body) = get(&app, "/api/v1/monitors", bearer(owner_b)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<Vec<serde_json::Value>>(&body)
            .unwrap()
            .len(),
        0
    );

    // Groups: M7 R1 makes group writes 410, so seed directly; the
    // same slug is fine in another org and Org B cannot see A's group.
    let group_a_id: i32 = sqlx::query_scalar(
        "INSERT INTO monitor_groups (org_id, name, slug) \
         VALUES ($1, 'Critical', 'critical') RETURNING id",
    )
    .bind(org_a)
    .fetch_one(&pool)
    .await
    .unwrap();
    let (status, body) = get(
        &app,
        &format!("/api/v1/monitor-groups/{group_a_id}"),
        bearer(owner_a),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body).unwrap()["slug"],
        serde_json::json!("critical")
    );
    let (status, _) = get(
        &app,
        &format!("/api/v1/monitor-groups/{group_a_id}"),
        bearer(owner_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    sqlx::query(
        "INSERT INTO monitor_groups (org_id, name, slug) \
         VALUES ($1, 'Critical', 'critical')",
    )
    .bind(org_b)
    .execute(&pool)
    .await
    .unwrap();

    // Dependencies: self -> 422, duplicate -> 409, cycle -> 422.
    let (status, _) = post(
        &app,
        &format!("/api/v1/monitors/{first_id}/dependencies"),
        bearer(owner_a),
        &format!(r#"{{"depends_on_monitor_id": {first_id}}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
    let (status, body) = post(
        &app,
        &format!("/api/v1/monitors/{first_id}/dependencies"),
        bearer(owner_a),
        &format!(r#"{{"depends_on_monitor_id": {second_id}}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let (status, _) = post(
        &app,
        &format!("/api/v1/monitors/{first_id}/dependencies"),
        bearer(owner_a),
        &format!(r#"{{"depends_on_monitor_id": {second_id}}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::CONFLICT);
    let (status, _) = post(
        &app,
        &format!("/api/v1/monitors/{second_id}/dependencies"),
        bearer(owner_a),
        &format!(r#"{{"depends_on_monitor_id": {first_id}}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);

    // Org B cannot list Org A's monitor dependencies.
    let (status, _) = get(
        &app,
        &format!("/api/v1/monitors/{first_id}/dependencies"),
        bearer(owner_b),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Graph exposes the edge and both endpoints, org-scoped.
    let (status, body) = get(&app, "/api/v1/monitor-dependencies/graph", bearer(owner_a)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let graph: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(graph["edges"].as_array().unwrap().len(), 1);
    assert_eq!(graph["nodes"].as_array().unwrap().len(), 2);
    let (status, body) = get(&app, "/api/v1/monitor-dependencies/graph", bearer(owner_b)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let graph: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert!(graph["edges"].as_array().unwrap().is_empty());
    assert!(graph["nodes"].as_array().unwrap().is_empty());
}
