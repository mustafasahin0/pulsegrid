//! Integration tests for the migrated orgs write slice (current,
//! members, invites, member removal) plus the audit-log listing.

use std::sync::Arc;
use tokio::sync::Mutex;

use axum::body::Body;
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
    max_monitors INTEGER NOT NULL DEFAULT 3,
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
CREATE TABLE IF NOT EXISTS org_invites (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    email TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'member',
    token VARCHAR(64) NOT NULL UNIQUE,
    expires_at TIMESTAMPTZ NOT NULL,
    accepted_at TIMESTAMPTZ,
    superseded_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_org_invite_pending
    ON org_invites (org_id, (lower(email)))
    WHERE accepted_at IS NULL AND superseded_at IS NULL;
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
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    actor_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT,
    metadata_json TEXT,
    ip_address TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
";

/// Connect to a per-test-binary database so `cargo test` running all
/// integration binaries in parallel cannot TRUNCATE each other's tables.
/// The database name is derived from the test binary's file stem
/// (e.g. `mfa` -> `pulsegrid_test_mfa`) and created on first use; the
/// database named by `TEST_DATABASE_URL` is left untouched.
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
        "TRUNCATE organizations, users, memberships, org_invites, api_keys, audit_logs \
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
    let response = app
        .clone()
        .oneshot(builder.body(Body::from(body.unwrap_or_default())).unwrap())
        .await
        .unwrap();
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

async fn insert_api_key(pool: &PgPool, org_id: i32, raw_key: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO api_keys (org_id, name, hashed_key, key_prefix, scopes_json) \
         VALUES ($1, 'fixture', $2, $3, '[\"write\"]') RETURNING id",
    )
    .bind(org_id)
    .bind(hash_token(raw_key))
    .bind(&raw_key[..16])
    .fetch_one(pool)
    .await
    .unwrap()
}

#[tokio::test]
async fn patch_current_validates_rbac_and_fields_and_audits() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "owner@example.com", "Owner").await;
    let member = insert_user(&pool, "member@example.com", "Member").await;
    let org = insert_org(&pool, "Acme", "acme").await;
    insert_membership(&pool, owner, org, "owner").await;
    insert_membership(&pool, member, org, "member").await;

    // Read resolves the default org.
    let (status, body) = get(&app, "/api/v1/orgs/current", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let json: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(json["name"], "Acme");

    // Member cannot patch.
    let (status, _) = patch(
        &app,
        "/api/v1/orgs/current",
        bearer(member),
        r#"{"name": "Renamed"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // Billing-owned fields are forbidden (extra=forbid parity).
    let (status, body) = patch(
        &app,
        "/api/v1/orgs/current",
        bearer(owner),
        r#"{"plan": "pro"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");

    // Null name and malformed brand color are 422.
    let (status, _) = patch(
        &app,
        "/api/v1/orgs/current",
        bearer(owner),
        r#"{"name": null}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
    let (status, _) = patch(
        &app,
        "/api/v1/orgs/current",
        bearer(owner),
        r#"{"brand_color": "not-a-color"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
    let (status, _) = patch(
        &app,
        "/api/v1/orgs/current",
        bearer(owner),
        r#"{"logo_url": "ftp://example.com/logo.png"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);

    // Bare hex is normalized with a leading '#'; empty announcement clears.
    let (status, body) = patch(
        &app,
        "/api/v1/orgs/current",
        bearer(owner),
        r#"{"brand_color": "ff8800", "announcement_banner": "  " }"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let json: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(json["brand_color"], "#ff8800");
    assert!(json["announcement_banner"].is_null());

    // Audit row records only field names, sorted.
    let metadata: Option<String> =
        sqlx::query_scalar("SELECT metadata_json FROM audit_logs WHERE action = 'org.update'")
            .fetch_one(&pool)
            .await
            .unwrap();
    let parsed: serde_json::Value = serde_json::from_str(metadata.as_deref().unwrap()).unwrap();
    assert_eq!(
        parsed["fields"],
        serde_json::json!(["announcement_banner", "brand_color"])
    );
}

#[tokio::test]
async fn list_members_is_human_only_and_hides_invite_tokens() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "lead@example.com", "Lead").await;
    let member = insert_user(&pool, "peer@example.com", "Peer").await;
    let org = insert_org(&pool, "Members Org", "members-org").await;
    insert_membership(&pool, owner, org, "owner").await;
    insert_membership(&pool, member, org, "member").await;
    sqlx::query(
        "INSERT INTO org_invites (org_id, email, role, token, expires_at) \
         VALUES ($1, 'pending@example.com', 'admin', $2, now() + interval '7 days')",
    )
    .bind(org)
    .bind(hash_token("raw-pending-token"))
    .execute(&pool)
    .await
    .unwrap();
    // Expired pendings are not listed.
    sqlx::query(
        "INSERT INTO org_invites (org_id, email, role, token, expires_at) \
         VALUES ($1, 'stale@example.com', 'member', $2, now() - interval '1 day')",
    )
    .bind(org)
    .bind(hash_token("raw-stale-token"))
    .execute(&pool)
    .await
    .unwrap();

    let (status, body) = get(&app, "/api/v1/orgs/members", bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(!body.contains("raw-pending-token"));
    let json: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(json["members"].as_array().unwrap().len(), 2);
    assert_eq!(json["pending_invites"].as_array().unwrap().len(), 1);
    assert_eq!(json["pending_invites"][0]["email"], "pending@example.com");
    assert!(json["pending_invites"][0].get("token").is_none());

    // API keys are rejected even with write scope.
    let raw_key = "pg_live_fixture-write-key-1234567890";
    insert_api_key(&pool, org, raw_key).await;
    let (status, _) = get(
        &app,
        "/api/v1/orgs/members",
        vec![(header::AUTHORIZATION.as_str(), format!("ApiKey {raw_key}"))],
    )
    .await;
    // The auth extractor accepts `X-API-Key`; an unknown scheme is 401.
    // Retry with the proper header.
    assert!(status == StatusCode::UNAUTHORIZED || status == StatusCode::FORBIDDEN);
    let (status, _) = get(
        &app,
        "/api/v1/orgs/members",
        vec![("x-api-key", raw_key.to_string())],
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
}

#[tokio::test]
async fn create_invite_show_once_hashes_and_supersedes_expired() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "boss@example.com", "Boss").await;
    let member = insert_user(&pool, "existing@example.com", "Existing").await;
    let org = insert_org(&pool, "Invite Org", "invite-org").await;
    insert_membership(&pool, owner, org, "owner").await;
    insert_membership(&pool, member, org, "member").await;

    // Invalid role is 422; existing member is 400.
    let (status, _) = post(
        &app,
        "/api/v1/orgs/invites",
        bearer(owner),
        r#"{"email": "x@example.com", "role": "owner"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
    let (status, body) = post(
        &app,
        "/api/v1/orgs/invites",
        bearer(owner),
        r#"{"email": "existing@example.com"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::BAD_REQUEST, "{body}");

    // Create: raw token returned once, digest stored.
    let (status, body) = post(
        &app,
        "/api/v1/orgs/invites",
        bearer(owner),
        r#"{"email": "Fresh@Example.com"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let json: serde_json::Value = serde_json::from_str(&body).unwrap();
    let raw = json["token"].as_str().unwrap().to_string();
    assert!(!raw.is_empty());
    assert_eq!(json["email"], "fresh@example.com");
    assert_eq!(json["role"], "member");
    let stored: String = sqlx::query_scalar("SELECT token FROM org_invites WHERE org_id = $1")
        .bind(org)
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(stored, hash_token(&raw));

    // A live pending invite blocks a second one.
    let (status, body) = post(
        &app,
        "/api/v1/orgs/invites",
        bearer(owner),
        r#"{"email": "fresh@example.com"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CONFLICT, "{body}");

    // An expired invite is superseded and a fresh one issues cleanly.
    let (status, _) = post(
        &app,
        "/api/v1/orgs/invites",
        bearer(owner),
        r#"{"email": "stale@example.com"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED);
    sqlx::query(
        "UPDATE org_invites SET expires_at = now() - interval '1 hour' \
                 WHERE email = 'stale@example.com'",
    )
    .execute(&pool)
    .await
    .unwrap();
    let (status, body) = post(
        &app,
        "/api/v1/orgs/invites",
        bearer(owner),
        r#"{"email": "stale@example.com", "role": "admin"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let superseded: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM org_invites WHERE email = 'stale@example.com' AND superseded_at IS NOT NULL",
    )
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(superseded, 1);
}

#[tokio::test]
async fn remove_member_enforces_guards_and_org_scope() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "chief@example.com", "Chief").await;
    let other_owner = insert_user(&pool, "other@example.com", "Other").await;
    let member = insert_user(&pool, "leaver@example.com", "Leaver").await;
    let org = insert_org(&pool, "Removal Org", "removal-org").await;
    let other_org = insert_org(&pool, "Other Org", "other-org").await;
    insert_membership(&pool, owner, org, "owner").await;
    insert_membership(&pool, other_owner, other_org, "owner").await;
    insert_membership(&pool, member, org, "member").await;
    // Member has no membership in other_org; the other owner may not
    // reach into org's memberships.
    let (status, _) = delete(
        &app,
        &format!("/api/v1/orgs/members/{member}"),
        bearer(other_owner),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // Self-removal and owner removal are 400; unknown member is 404.
    let (status, _) = delete(
        &app,
        &format!("/api/v1/orgs/members/{owner}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::BAD_REQUEST);
    let (status, _) = delete(
        &app,
        &format!("/api/v1/orgs/members/{member}"),
        bearer(member),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = delete(&app, "/api/v1/orgs/members/99999", bearer(owner)).await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    let (status, _) = delete(
        &app,
        &format!("/api/v1/orgs/members/{member}"),
        bearer(owner),
    )
    .await;
    assert_eq!(status, StatusCode::NO_CONTENT);
    let remaining: i64 = sqlx::query_scalar("SELECT COUNT(*) FROM memberships WHERE user_id = $1")
        .bind(member)
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(remaining, 0);
}

#[tokio::test]
async fn audit_logs_owner_only_paginated_and_validated() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let owner = insert_user(&pool, "auditor@example.com", "Auditor").await;
    let admin = insert_user(&pool, "admin@example.com", "Admin").await;
    let member = insert_user(&pool, "viewer@example.com", "Viewer").await;
    let org = insert_org(&pool, "Audit Org", "audit-org").await;
    let other_org = insert_org(&pool, "Other Audit", "other-audit").await;
    insert_membership(&pool, owner, org, "owner").await;
    insert_membership(&pool, admin, org, "admin").await;
    insert_membership(&pool, member, org, "member").await;
    for (org_id, action) in [
        (org, "org.update"),
        (org, "api_key.create"),
        (other_org, "org.update"),
    ] {
        sqlx::query(
            "INSERT INTO audit_logs (org_id, actor_user_id, action, resource_type) \
             VALUES ($1, $2, $3, 'organization')",
        )
        .bind(org_id)
        .bind(owner)
        .bind(action)
        .execute(&pool)
        .await
        .unwrap();
    }

    // Member is forbidden; admin sees only their org's rows, newest first.
    let (status, _) = get(&app, "/api/v1/audit-logs", bearer(member)).await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, body) = get(&app, "/api/v1/audit-logs", bearer(admin)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let json: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(json["total"], 2);
    assert_eq!(json["items"][0]["action"], "api_key.create");

    // limit bounds mirror the Python Query(ge=1, le=200).
    let (status, _) = get(&app, "/api/v1/audit-logs?limit=0", bearer(admin)).await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
    let (status, _) = get(&app, "/api/v1/audit-logs?limit=201", bearer(admin)).await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);

    // Action filter narrows results.
    let (status, body) = get(&app, "/api/v1/audit-logs?action=org.update", bearer(admin)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let json: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(json["total"], 1);
}
