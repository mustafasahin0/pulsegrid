//! Integration tests for the Phase 4a routers: incident lifecycle
//! (create/acknowledge/patch/resolve, updates, metrics, postmortems),
//! comments + mentions, recurrence (similar incidents, clusters),
//! incident roles, templates + declare, runbooks + auto-attach/runs,
//! and action items — plus org isolation throughout.
//!
//! Postgres-gated: tests no-op unless `TEST_DATABASE_URL` is set, using
//! a per-binary isolated database (see `per_binary_pool`).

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
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_status TEXT,
    last_checked_at TIMESTAMPTZ,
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
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS incident_updates (
    id SERIAL PRIMARY KEY,
    incident_id INTEGER NOT NULL,
    message TEXT NOT NULL,
    is_public BOOLEAN NOT NULL DEFAULT TRUE,
    status TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS incident_comments (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    incident_id INTEGER NOT NULL,
    author_id INTEGER,
    body TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    edited_at TIMESTAMPTZ,
    deleted_at TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS incident_comment_mentions (
    id SERIAL PRIMARY KEY,
    comment_id INTEGER NOT NULL,
    org_id INTEGER NOT NULL,
    mentioned_user_id INTEGER NOT NULL,
    UNIQUE (comment_id, mentioned_user_id)
);
CREATE TABLE IF NOT EXISTS incident_clusters (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
    fingerprint TEXT NOT NULL,
    title TEXT NOT NULL,
    occurrence_count INTEGER NOT NULL DEFAULT 1,
    first_seen TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (org_id, fingerprint)
);
CREATE TABLE IF NOT EXISTS incident_roles (
    id SERIAL PRIMARY KEY,
    incident_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    role TEXT NOT NULL,
    assigned_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (incident_id, role)
);
CREATE TABLE IF NOT EXISTS sla_policies (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
    severity TEXT NOT NULL,
    ack_target_minutes INTEGER NOT NULL DEFAULT 15,
    resolve_target_minutes INTEGER NOT NULL DEFAULT 120,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (org_id, severity)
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
CREATE TABLE IF NOT EXISTS incident_templates (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    slug TEXT NOT NULL,
    default_title TEXT NOT NULL,
    default_severity TEXT NOT NULL DEFAULT 'major',
    default_message TEXT,
    is_public BOOLEAN NOT NULL DEFAULT TRUE,
    default_runbook_id INTEGER,
    created_by_id INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (org_id, slug)
);
CREATE TABLE IF NOT EXISTS postmortems (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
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
CREATE TABLE IF NOT EXISTS action_items (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL,
    incident_id INTEGER,
    postmortem_id INTEGER,
    owner_user_id INTEGER,
    title TEXT NOT NULL,
    description TEXT,
    priority TEXT NOT NULL DEFAULT 'medium',
    status TEXT NOT NULL DEFAULT 'open',
    due_date DATE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ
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
         incidents, incident_updates, incident_comments, incident_comment_mentions, \
         incident_clusters, incident_roles, sla_policies, runbooks, \
         incident_runbook_runs, incident_templates, postmortems, action_items \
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

async fn put(
    app: &axum::Router,
    path: &str,
    headers: Vec<(&str, String)>,
    body: &str,
) -> (StatusCode, String) {
    request(app, Method::PUT, path, headers, Some(body.to_string())).await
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

async fn create_incident(
    app: &axum::Router,
    owner: i32,
    monitor_id: i32,
    title: &str,
) -> serde_json::Value {
    let (status, body) = post(
        app,
        "/api/v1/incidents",
        bearer(owner),
        &format!(r#"{{"monitor_id": {monitor_id}, "title": "{title}", "severity": "major"}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    serde_json::from_str(&body).unwrap()
}

#[tokio::test]
async fn incident_lifecycle_ack_resolve_metrics_and_isolation() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "inc-owner@example.com", "Owner One").await;
    let member = insert_user(&pool, "inc-member@example.com", "Member Two").await;
    let outsider = insert_user(&pool, "inc-out@example.com", "Out Sider").await;
    let org = insert_org(&pool, "Incident Org", "incident-org").await;
    let other_org = insert_org(&pool, "Other Org", "other-org").await;
    insert_membership(&pool, owner, org, "owner").await;
    insert_membership(&pool, member, org, "member").await;
    insert_membership(&pool, outsider, other_org, "owner").await;
    let monitor = insert_monitor(&pool, org, "api").await;

    // Members cannot open incidents; foreign monitors are 404.
    let (status, _) = post(
        &app,
        "/api/v1/incidents",
        bearer(member),
        &format!(r#"{{"monitor_id": {monitor}, "title": "Nope"}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = post(
        &app,
        "/api/v1/incidents",
        bearer(outsider),
        &format!(r#"{{"monitor_id": {monitor}, "title": "Nope"}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    let created = create_incident(&app, owner, monitor, "API down").await;
    let id = created["id"].as_i64().unwrap();
    assert_eq!(created["status"], serde_json::json!("investigating"));
    // Fingerprint is `"<source>:<16 hex>"` (Python parity), so a
    // monitor incident's prefix is `m<monitor_id>:`.
    assert!(created["fingerprint"]
        .as_str()
        .is_some_and(|f| f.starts_with(&format!("m{monitor}:"))
            && f.len() == format!("m{monitor}:").len() + 16));

    // Cross-tenant read is 404.
    let (status, _) = get(&app, &format!("/api/v1/incidents/{id}"), bearer(outsider)).await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Members may acknowledge; a second acknowledgement conflicts.
    let (status, body) = post(
        &app,
        &format!("/api/v1/incidents/{id}/acknowledge"),
        bearer(member),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let acked: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert!(acked["acknowledged_at"].is_string());
    assert_eq!(acked["acknowledged_by"], serde_json::json!(member));
    let (status, _) = post(
        &app,
        &format!("/api/v1/incidents/{id}/acknowledge"),
        bearer(member),
        "",
    )
    .await;
    assert_eq!(status, StatusCode::CONFLICT);

    // Timeline carries the opened + acknowledged notes.
    let (status, body) = get(
        &app,
        &format!("/api/v1/incidents/{id}/updates"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    assert!(body.contains("Incident opened manually."));
    assert!(body.contains("Incident acknowledged by Member Two."));

    // Resolve stamps resolved_at.
    let (status, body) = patch(
        &app,
        &format!("/api/v1/incidents/{id}"),
        bearer(owner),
        r#"{"status": "resolved"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let resolved: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert!(resolved["resolved_at"].is_string());

    // Metrics aggregates over the org and always lists all severities.
    let (status, body) = get(&app, "/api/v1/incidents/metrics", bearer(member)).await;
    assert_eq!(status, StatusCode::OK);
    let metrics: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(metrics["total_incidents"], serde_json::json!(1));
    assert_eq!(metrics["acknowledged_incidents"], serde_json::json!(1));
    assert_eq!(metrics["resolved_incidents"], serde_json::json!(1));
    assert_eq!(metrics["by_severity"].as_array().unwrap().len(), 3);
}

#[tokio::test]
async fn incident_comments_mentions_rbac_and_soft_delete() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "cm-owner@example.com", "Comment Owner").await;
    let member = insert_user(&pool, "cm-member@example.com", "Comment Member").await;
    let other = insert_user(&pool, "cm-other@example.com", "Comment Other").await;
    let org = insert_org(&pool, "Comment Org", "comment-org").await;
    insert_membership(&pool, owner, org, "owner").await;
    insert_membership(&pool, member, org, "member").await;
    insert_membership(&pool, other, org, "member").await;
    let monitor = insert_monitor(&pool, org, "api").await;
    let incident = create_incident(&app, owner, monitor, "Comment incident").await;
    let incident_id = incident["id"].as_i64().unwrap();

    // Members cannot comment.
    let (status, _) = post(
        &app,
        &format!("/api/v1/incidents/{incident_id}/comments"),
        bearer(member),
        r#"{"body": "hi"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // Seed a comment directly (manual HTTP creation is now 410;
    // copilot creation is covered in copilot.rs), mentioning the
    // member by id (syntax: @[Name]:<id>).
    let comment_id = sqlx::query_scalar::<_, i32>(
        "INSERT INTO incident_comments (org_id, incident_id, author_id, body) \
         VALUES ($1, $2, $3, $4) RETURNING id",
    )
    .bind(org)
    .bind(incident_id)
    .bind(owner)
    .bind(format!("ping @[Comment Member]:{member} please"))
    .fetch_one(&pool)
    .await
    .unwrap();
    sqlx::query(
        "INSERT INTO incident_comment_mentions (comment_id, org_id, mentioned_user_id) \
         VALUES ($1, $2, $3)",
    )
    .bind(comment_id)
    .bind(org)
    .bind(member)
    .execute(&pool)
    .await
    .unwrap();
    // The seeded comment reads back with its mention resolved.
    let (status, body) = get(
        &app,
        &format!("/api/v1/incidents/{incident_id}/comments"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let list: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(list["total"], serde_json::json!(1));
    assert_eq!(
        list["items"][0]["mentioned_user_ids"],
        serde_json::json!([member])
    );

    // Non-author patch is forbidden.
    let (status, _) = patch(
        &app,
        &format!("/api/v1/incidents/{incident_id}/comments/{comment_id}"),
        bearer(other),
        r#"{"body": "edited"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // Envelope list.
    let (status, body) = get(
        &app,
        &format!("/api/v1/incidents/{incident_id}/comments"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let list: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(list["total"], serde_json::json!(1));
    assert_eq!(list["items"].as_array().unwrap().len(), 1);

    // Member (non-author, non-owner) cannot delete.
    let (status, _) = delete(
        &app,
        &format!("/api/v1/incidents/{incident_id}/comments/{comment_id}"),
        bearer(other),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // Owner soft-deletes; reads redact the body and mentions.
    let (status, _) = delete(
        &app,
        &format!("/api/v1/incidents/{incident_id}/comments/{comment_id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::NO_CONTENT);
    let (status, body) = get(
        &app,
        &format!("/api/v1/incidents/{incident_id}/comments"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let list: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(list["items"][0]["body"], serde_json::json!(""));
    assert_eq!(list["items"][0]["is_deleted"], serde_json::json!(true));
    assert_eq!(
        list["items"][0]["mentioned_user_ids"],
        serde_json::json!([])
    );
}

#[tokio::test]
async fn incident_recurrence_similar_and_clusters() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "rec-owner@example.com", "Rec Owner").await;
    let org = insert_org(&pool, "Recurrence Org", "recurrence-org").await;
    insert_membership(&pool, owner, org, "owner").await;
    let monitor = insert_monitor(&pool, org, "api").await;

    let first = create_incident(&app, owner, monitor, "Database connection pool exhausted").await;
    let second = create_incident(&app, owner, monitor, "Database connection pool exhausted").await;
    assert_eq!(first["fingerprint"], second["fingerprint"]);

    let second_id = second["id"].as_i64().unwrap();
    let (status, body) = get(
        &app,
        &format!("/api/v1/incidents/{second_id}/similar"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let similar: Vec<serde_json::Value> = serde_json::from_str(&body).unwrap();
    assert_eq!(similar.len(), 1);
    assert_eq!(
        similar[0]["incident"]["id"],
        serde_json::json!(first["id"].as_i64().unwrap())
    );
    assert_eq!(similar[0]["same_fingerprint"], serde_json::json!(true));

    let (status, body) = get(&app, "/api/v1/incident-clusters", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK);
    let clusters: Vec<serde_json::Value> = serde_json::from_str(&body).unwrap();
    assert_eq!(clusters.len(), 1);
    assert_eq!(clusters[0]["occurrence_count"], serde_json::json!(2));
}

#[tokio::test]
async fn incident_roles_writes_are_gone_and_reads_still_work() {
    // M7 R1: assign/remove return 410 (read-only deprecation); the
    // seeded assignment stays readable via GET until M8 removes the API.
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "role-owner@example.com", "Role Owner").await;
    let member = insert_user(&pool, "role-member@example.com", "Role Member").await;
    let outsider = insert_user(&pool, "role-out@example.com", "Role Out").await;
    let org = insert_org(&pool, "Roles Org", "roles-org").await;
    let other_org = insert_org(&pool, "Roles Other", "roles-other").await;
    insert_membership(&pool, owner, org, "owner").await;
    insert_membership(&pool, member, org, "member").await;
    insert_membership(&pool, outsider, other_org, "owner").await;
    let monitor = insert_monitor(&pool, org, "api").await;
    let incident = create_incident(&app, owner, monitor, "Roles incident").await;
    let incident_id = incident["id"].as_i64().unwrap();
    let role_id: i32 = sqlx::query_scalar(
        "INSERT INTO incident_roles (incident_id, user_id, role) \
         VALUES ($1, $2, 'commander') RETURNING id",
    )
    .bind(incident_id)
    .bind(member)
    .fetch_one(&pool)
    .await
    .unwrap();

    // Assign: 410 even with a valid body, and even for a foreign user
    // (the deprecation gate runs before membership/duplicate checks).
    for (status, body) in [
        post(
            &app,
            &format!("/api/v1/incidents/{incident_id}/roles"),
            bearer(owner),
            &format!(r#"{{"user_id": {member}, "role": "comms"}}"#),
        )
        .await,
        post(
            &app,
            &format!("/api/v1/incidents/{incident_id}/roles"),
            bearer(owner),
            &format!(r#"{{"user_id": {outsider}, "role": "commander"}}"#),
        )
        .await,
    ] {
        assert_eq!(status, StatusCode::GONE, "{body}");
        assert!(
            body.contains("AI Incident Commander"),
            "410 must point at the AI replacement: {body}"
        );
    }

    // Remove: 410, and the assignment is untouched.
    let (status, body) = delete(
        &app,
        &format!("/api/v1/incidents/{incident_id}/roles/{role_id}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");

    // Reads still work: the seeded assignment is listed.
    let (status, body) = get(
        &app,
        &format!("/api/v1/incidents/{incident_id}/roles"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let roles: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(roles.as_array().unwrap().len(), 1);
    assert_eq!(roles[0]["user_name"], serde_json::json!("Role Member"));
    assert_eq!(roles[0]["role"], serde_json::json!("commander"));
}

#[tokio::test]
async fn runbooks_auto_attach_and_run_completion() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "rb-owner@example.com", "Runbook Owner").await;
    let org = insert_org(&pool, "Runbook Org", "runbook-org").await;
    insert_membership(&pool, owner, org, "owner").await;
    let monitor = insert_monitor(&pool, org, "api").await;

    // Manual runbook creation is deprecated (R0/R1, see
    // runbooks_deprecation.rs): the write is 410, so seed the runbook
    // directly to exercise auto-attach and run completion.
    let (status, body) = post(
        &app,
        "/api/v1/runbooks",
        bearer(owner),
        &format!(
            r#"{{"name": "API outage", "steps": [{{"title": "Check status"}}],
               "trigger_monitor_id": {monitor}, "auto_attach": true}}"#
        ),
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    let runbook_id: i32 = sqlx::query_scalar(
        "INSERT INTO runbooks \
         (org_id, name, slug, steps_json, trigger_monitor_id, auto_attach, created_by_id) \
         VALUES ($1, 'API outage', 'api-outage', '[{\"title\":\"Check status\"}]', $2, TRUE, $3) \
         RETURNING id",
    )
    .bind(org)
    .bind(monitor)
    .bind(owner)
    .fetch_one(&pool)
    .await
    .unwrap();
    let runbook_id = i64::from(runbook_id);

    // Opening an incident on the trigger monitor auto-attaches a run.
    let incident = create_incident(&app, owner, monitor, "API outage").await;
    let incident_id = incident["id"].as_i64().unwrap();
    let (status, body) = get(
        &app,
        &format!("/api/v1/incidents/{incident_id}/runbooks"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let runs: Vec<serde_json::Value> = serde_json::from_str(&body).unwrap();
    assert_eq!(runs.len(), 1);
    assert_eq!(runs[0]["runbook_id"], serde_json::json!(runbook_id));
    assert_eq!(runs[0]["status"], serde_json::json!("in_progress"));
    let run_id = runs[0]["id"].as_i64().unwrap();

    // Checking the only step auto-completes the run.
    let (status, body) = patch(
        &app,
        &format!("/api/v1/incidents/{incident_id}/runbooks/{run_id}"),
        bearer(owner),
        r#"{"completed_steps": [0]}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let run: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(run["status"], serde_json::json!("completed"));
    assert!(run["completed_at"].is_string());
}

#[tokio::test]
async fn incident_templates_writes_are_gone_reads_still_work() {
    // M7 R1: template creation and declare are now 410 Gone (see
    // incident_templates_deprecation.rs for the full matrix); reads
    // still return seeded rows.
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "tpl-owner@example.com", "Template Owner").await;
    let org = insert_org(&pool, "Template Org", "template-org").await;
    insert_membership(&pool, owner, org, "owner").await;

    let (status, body) = post(
        &app,
        "/api/v1/incident-templates",
        bearer(owner),
        r#"{"name": "DB outage", "default_title": "Database outage"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");
    assert!(body.contains("AI Incident Commander"), "{body}");

    let template_id: i32 = sqlx::query_scalar(
        "INSERT INTO incident_templates          (org_id, name, slug, default_title, default_severity)          VALUES ($1, 'DB outage', 'db-outage', 'Database outage', 'critical')          RETURNING id",
    )
    .bind(org)
    .fetch_one(&pool)
    .await
    .unwrap();

    let (status, body) = post(
        &app,
        &format!("/api/v1/incident-templates/{template_id}/declare"),
        bearer(owner),
        r#"{}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE, "{body}");

    let (status, body) = get(&app, "/api/v1/incident-templates", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&body)
            .unwrap()
            .as_array()
            .unwrap()
            .len(),
        1
    );
}

#[tokio::test]
async fn action_items_lifecycle_overdue_summary_and_isolation() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "ai-owner@example.com", "Item Owner").await;
    let outsider = insert_user(&pool, "ai-out@example.com", "Item Out").await;
    let org = insert_org(&pool, "Items Org", "items-org").await;
    let other_org = insert_org(&pool, "Items Other", "items-other").await;
    insert_membership(&pool, owner, org, "owner").await;
    insert_membership(&pool, outsider, other_org, "owner").await;

    // Manual creation via the API is deprecated (M7 R1, A17: POST
    // returns 410), so seed the item directly — the overdue/summary/
    // complete/isolation behavior under test is unchanged.
    let item_id: i32 = sqlx::query_scalar(
        "INSERT INTO action_items \
         (org_id, title, status, due_date) \
         VALUES ($1, 'Postmortem follow-up', 'open', DATE '2000-01-01') \
         RETURNING id",
    )
    .bind(org)
    .fetch_one(&pool)
    .await
    .unwrap();

    // Cross-tenant read is 404.
    let (status, _) = get(
        &app,
        &format!("/api/v1/action-items/{item_id}"),
        bearer(outsider),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Overdue summary counts it; completing stamps completed_at.
    let (status, body) = get(&app, "/api/v1/action-items/summary", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK);
    let summary: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(summary["overdue"], serde_json::json!(1));
    assert_eq!(summary["open"], serde_json::json!(1));

    let (status, body) = patch(
        &app,
        &format!("/api/v1/action-items/{item_id}"),
        bearer(owner),
        r#"{"status": "done"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let done: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert!(done["completed_at"].is_string());

    let (status, body) = get(&app, "/api/v1/action-items/summary", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK);
    let summary: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(summary["overdue"], serde_json::json!(0));
    assert_eq!(summary["done"], serde_json::json!(1));
}

#[tokio::test]
async fn postmortem_upsert_and_markdown() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "pm-owner@example.com", "Postmortem Owner").await;
    let org = insert_org(&pool, "Postmortem Org", "postmortem-org").await;
    insert_membership(&pool, owner, org, "owner").await;
    let monitor = insert_monitor(&pool, org, "api").await;
    let incident = create_incident(&app, owner, monitor, "PM incident").await;
    let incident_id = incident["id"].as_i64().unwrap();

    let (status, body) = put(
        &app,
        &format!("/api/v1/incidents/{incident_id}/postmortem"),
        bearer(owner),
        r#"{"summary": "Investigated", "is_public": true}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let postmortem: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(postmortem["summary"], serde_json::json!("Investigated"));
    assert!(postmortem["published_at"].is_string());

    let (status, body) = get(
        &app,
        &format!("/api/v1/incidents/{incident_id}/postmortem.md"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    assert!(body.contains("Postmortem"), "{body}");
    assert!(body.contains("PM incident"), "{body}");
}
