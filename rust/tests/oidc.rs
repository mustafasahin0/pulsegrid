//! Integration tests for the migrated OIDC slice (provider CRUD, public
//! listing, authorize/callback failure paths, link/unlink) against real
//! PostgreSQL. Ported from `backend/tests/test_oidc_providers.py` and
//! `backend/tests/test_oidc_flow.py`.
//!
//! Gated on `TEST_DATABASE_URL`; without it every test is a no-op pass.
//! Discovery-dependent success paths cannot run without a live IdP, so the
//! tests below cover validation, RBAC, cross-tenant isolation, SSRF
//! blocking, and the state-spend failure paths, mirroring what the Python
//! suite proves without a mock transport.

use std::sync::Arc;
use tokio::sync::Mutex;

use axum::body::Body;
use axum::http::{header, Method, Request, StatusCode};
use chrono::{Duration, Utc};
use pulsegrid_rust::app::build_router;
use pulsegrid_rust::config::Config;
use pulsegrid_rust::core::security::{create_token, hash_password, hash_token};
use pulsegrid_rust::state::AppState;
use sqlx::PgPool;
use tower::ServiceExt;

const SECRET: &str = "integration-test-secret-at-least-32-chars-long";
const PASSWORD: &str = "password-123";
const PROVIDERS: &str = "/api/v1/oidc-providers";
const ISSUER: &str = "https://idp.example";
const CREATE_PAYLOAD: &str = r#"{"slug": "corporate", "display_name": "Corporate IdP", "issuer_url": "https://idp.example", "client_id": "pulsegrid-client", "client_secret": "initial-secret", "scopes": "email profile"}"#;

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
CREATE TABLE IF NOT EXISTS refresh_tokens (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    jti VARCHAR(36) NOT NULL UNIQUE,
    family_id VARCHAR(36) NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    consumed_at TIMESTAMPTZ,
    revoked_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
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
CREATE TABLE IF NOT EXISTS oidc_providers (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    slug VARCHAR(64) NOT NULL,
    display_name VARCHAR(120) NOT NULL,
    issuer_url VARCHAR(2048) NOT NULL,
    client_id VARCHAR(255) NOT NULL,
    client_secret_encrypted TEXT NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT true,
    scopes TEXT NOT NULL DEFAULT 'openid email profile',
    discovery_verified_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (org_id, slug)
);
CREATE TABLE IF NOT EXISTS user_oidc_identities (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    provider_id INTEGER NOT NULL REFERENCES oidc_providers(id) ON DELETE CASCADE,
    issuer VARCHAR(2048) NOT NULL,
    subject VARCHAR(255) NOT NULL,
    email_at_link VARCHAR(255),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (provider_id, subject),
    UNIQUE (user_id, provider_id)
);
CREATE TABLE IF NOT EXISTS oidc_login_flows (
    id SERIAL PRIMARY KEY,
    provider_id INTEGER NOT NULL REFERENCES oidc_providers(id) ON DELETE CASCADE,
    purpose VARCHAR(16) NOT NULL DEFAULT 'login',
    state_hash VARCHAR(64) NOT NULL UNIQUE,
    code_verifier_encrypted TEXT NOT NULL,
    nonce_hash VARCHAR(64) NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    consumed_at TIMESTAMPTZ,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS oidc_pending_links (
    id SERIAL PRIMARY KEY,
    provider_id INTEGER NOT NULL REFERENCES oidc_providers(id) ON DELETE CASCADE,
    token_hash VARCHAR(64) NOT NULL UNIQUE,
    subject VARCHAR(255) NOT NULL,
    issuer VARCHAR(2048) NOT NULL,
    email VARCHAR(255) NOT NULL,
    full_name VARCHAR(120) NOT NULL DEFAULT '',
    expires_at TIMESTAMPTZ NOT NULL,
    consumed_at TIMESTAMPTZ,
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
        "TRUNCATE organizations, users, memberships, refresh_tokens, api_keys, \
         oidc_providers, user_oidc_identities, oidc_login_flows, oidc_pending_links, \
         audit_logs RESTART IDENTITY CASCADE",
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

fn parse(body: &str) -> serde_json::Value {
    serde_json::from_str(body).unwrap()
}

async fn insert_user(pool: &PgPool, email: &str) -> i32 {
    sqlx::query_scalar(
        "INSERT INTO users (email, hashed_password, full_name) VALUES ($1, $2, 'Fixture') RETURNING id",
    )
    .bind(email)
    .bind(hash_password(PASSWORD).unwrap())
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn insert_org(pool: &PgPool, name: &str, slug: &str) -> i32 {
    sqlx::query_scalar("INSERT INTO organizations (name, slug) VALUES ($1, $2) RETURNING id")
        .bind(name)
        .bind(slug)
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

async fn insert_api_key(pool: &PgPool, org_id: i32, raw_key: &str) {
    sqlx::query(
        "INSERT INTO api_keys (org_id, name, hashed_key, key_prefix, scopes_json) \
         VALUES ($1, 'fixture', $2, $3, '[\"write\"]')",
    )
    .bind(org_id)
    .bind(hash_token(raw_key))
    .bind(&raw_key[..16])
    .execute(pool)
    .await
    .unwrap();
}

/// Seed (org, owner) and create a provider via the API; returns (org_id,
/// provider_id).
async fn seed_provider(app: &axum::Router, pool: &PgPool) -> (i32, i32) {
    let org_id = insert_org(pool, "Acme", "acme").await;
    let owner = insert_user(pool, "owner@acme.test").await;
    insert_membership(pool, owner, org_id, "owner").await;
    let (status, body) = post(app, PROVIDERS, bearer(owner), CREATE_PAYLOAD).await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let provider_id = parse(&body)["id"].as_i64().unwrap() as i32;
    (org_id, provider_id)
}

/// Insert a provider row directly (bypasses API validation, e.g. SSRF).
async fn seed_provider_row(
    pool: &PgPool,
    org_id: i32,
    slug: &str,
    issuer: &str,
    enabled: bool,
) -> i32 {
    sqlx::query_scalar(
        "INSERT INTO oidc_providers (org_id, slug, display_name, issuer_url, client_id, \
         client_secret_encrypted, enabled, scopes) VALUES ($1, $2, 'Fixture IdP', $3, 'cid', 'ciphertext', $4, 'openid email profile') \
         RETURNING id",
    )
    .bind(org_id)
    .bind(slug)
    .bind(issuer)
    .bind(enabled)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn seed_flow(pool: &PgPool, provider_id: i32, raw_state: &str) {
    sqlx::query(
        "INSERT INTO oidc_login_flows (provider_id, state_hash, code_verifier_encrypted, nonce_hash, expires_at) \
         VALUES ($1, $2, 'ciphertext', $3, $4)",
    )
    .bind(provider_id)
    .bind(hash_token(raw_state))
    .bind(hash_token("nonce"))
    .bind(Utc::now() + Duration::minutes(10))
    .execute(pool)
    .await
    .unwrap();
}

#[tokio::test]
async fn create_shows_secret_once_and_stores_only_ciphertext() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (_org_id, provider_id) = seed_provider(&app, &pool).await;
    let owner =
        sqlx::query_scalar::<_, i32>("SELECT user_id FROM memberships WHERE role = 'owner'")
            .fetch_one(&pool)
            .await
            .unwrap();
    // GET never echoes the secret.
    let (status, body) = get(&app, &format!("{PROVIDERS}/{provider_id}"), bearer(owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let read = parse(&body);
    assert_eq!(read["has_client_secret"], serde_json::json!(true));
    assert!(read.get("client_secret").is_none());
    assert_eq!(read["scopes"], serde_json::json!("openid email profile"));
    // DB holds ciphertext, not the plaintext.
    let ciphertext: String =
        sqlx::query_scalar("SELECT client_secret_encrypted FROM oidc_providers WHERE id = $1")
            .bind(provider_id)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_ne!(ciphertext, "initial-secret");
}

#[tokio::test]
async fn create_validation_and_duplicate_slug() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner = insert_user(&pool, "owner@acme.test").await;
    insert_membership(&pool, owner, org_id, "owner").await;
    let (status, body) = post(&app, PROVIDERS, bearer(owner), CREATE_PAYLOAD).await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    assert_eq!(
        parse(&body)["client_secret"],
        serde_json::json!("initial-secret")
    );
    // Duplicate slug in the same org.
    let (status, _) = post(&app, PROVIDERS, bearer(owner), CREATE_PAYLOAD).await;
    assert_eq!(status, StatusCode::CONFLICT);
    // Bad slug.
    let (status, _) = post(
        &app,
        PROVIDERS,
        bearer(owner),
        &CREATE_PAYLOAD.replace("\"corporate\"", "\"Bad Slug!\""),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
    // Non-https issuer.
    let (status, _) = post(
        &app,
        PROVIDERS,
        bearer(owner),
        &CREATE_PAYLOAD
            .replace("\"corporate\"", "\"http-idp\"")
            .replace(ISSUER, "http://idp.example"),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
    // Missing client_secret.
    let (status, _) = post(
        &app,
        PROVIDERS,
        bearer(owner),
        &CREATE_PAYLOAD.replace(", \"client_secret\": \"initial-secret\"", ""),
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
    // Unauthenticated.
    let (status, _) = post(&app, PROVIDERS, vec![], CREATE_PAYLOAD).await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
}

#[tokio::test]
async fn member_and_api_key_cannot_manage_providers() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_id, provider_id) = seed_provider(&app, &pool).await;
    let member = insert_user(&pool, "member@acme.test").await;
    insert_membership(&pool, member, org_id, "member").await;
    let (status, _) = get(&app, &format!("{PROVIDERS}/{provider_id}"), bearer(member)).await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = post(&app, PROVIDERS, bearer(member), CREATE_PAYLOAD).await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    insert_api_key(&pool, org_id, "pg_live_oidc-rbac-12345678").await;
    let key_headers = vec![("X-API-Key", "pg_live_oidc-rbac-12345678".to_string())];
    let (status, _) = get(
        &app,
        &format!("{PROVIDERS}/{provider_id}"),
        key_headers.clone(),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = post(&app, PROVIDERS, key_headers, CREATE_PAYLOAD).await;
    assert_eq!(status, StatusCode::FORBIDDEN);
}

#[tokio::test]
async fn other_org_cannot_read_mutate_or_delete_provider() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (_org_a, provider_id) = seed_provider(&app, &pool).await;
    let org_b = insert_org(&pool, "Globex", "globex").await;
    let other_owner = insert_user(&pool, "owner@globex.test").await;
    insert_membership(&pool, other_owner, org_b, "owner").await;
    let (status, _) = get(
        &app,
        &format!("{PROVIDERS}/{provider_id}"),
        bearer(other_owner),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = patch(
        &app,
        &format!("{PROVIDERS}/{provider_id}"),
        bearer(other_owner),
        r#"{"display_name": "Hijacked"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = delete(
        &app,
        &format!("{PROVIDERS}/{provider_id}"),
        bearer(other_owner),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    // Same slug in a different org is allowed.
    let (status, body) = post(&app, PROVIDERS, bearer(other_owner), CREATE_PAYLOAD).await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    // Lists stay org-scoped.
    let (status, body) = get(&app, PROVIDERS, bearer(other_owner)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let list = parse(&body);
    let items = list["items"].as_array().unwrap();
    assert_eq!(items.len(), 1);
    assert_eq!(items[0]["org_id"], serde_json::json!(org_b));
}

#[tokio::test]
async fn update_rotates_secret_and_rejects_masked_sentinel() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (_org_id, provider_id) = seed_provider(&app, &pool).await;
    let owner =
        sqlx::query_scalar::<_, i32>("SELECT user_id FROM memberships WHERE role = 'owner'")
            .fetch_one(&pool)
            .await
            .unwrap();
    let (status, body) = patch(
        &app,
        &format!("{PROVIDERS}/{provider_id}"),
        bearer(owner),
        r#"{"display_name": "Renamed", "client_secret": "rotated-secret"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let read = parse(&body);
    assert_eq!(read["display_name"], serde_json::json!("Renamed"));
    assert!(read.get("client_secret").is_none());
    let ciphertext: String =
        sqlx::query_scalar("SELECT client_secret_encrypted FROM oidc_providers WHERE id = $1")
            .bind(provider_id)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_ne!(ciphertext, "rotated-secret");
    // Masked placeholder must not rotate (and must not clear) the secret.
    let (status, _) = patch(
        &app,
        &format!("{PROVIDERS}/{provider_id}"),
        bearer(owner),
        r#"{"client_secret": "********"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
    let after: String =
        sqlx::query_scalar("SELECT client_secret_encrypted FROM oidc_providers WHERE id = $1")
            .bind(provider_id)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(after, ciphertext);
    // Non-https issuer rejected.
    let (status, _) = patch(
        &app,
        &format!("{PROVIDERS}/{provider_id}"),
        bearer(owner),
        r#"{"issuer_url": "http://idp.example"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
    // Unrelated PATCH leaves the secret untouched.
    let (status, _) = patch(
        &app,
        &format!("{PROVIDERS}/{provider_id}"),
        bearer(owner),
        r#"{"enabled": false}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let after: String =
        sqlx::query_scalar("SELECT client_secret_encrypted FROM oidc_providers WHERE id = $1")
            .bind(provider_id)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(after, ciphertext);
}

#[tokio::test]
async fn delete_removes_provider() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (_org_id, provider_id) = seed_provider(&app, &pool).await;
    let owner =
        sqlx::query_scalar::<_, i32>("SELECT user_id FROM memberships WHERE role = 'owner'")
            .fetch_one(&pool)
            .await
            .unwrap();
    let (status, _) = delete(&app, &format!("{PROVIDERS}/{provider_id}"), bearer(owner)).await;
    assert_eq!(status, StatusCode::NO_CONTENT);
    let (status, _) = get(&app, &format!("{PROVIDERS}/{provider_id}"), bearer(owner)).await;
    assert_eq!(status, StatusCode::NOT_FOUND);
}

#[tokio::test]
async fn public_listing_is_enabled_only_and_org_scoped() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_id, provider_id) = seed_provider(&app, &pool).await;
    let owner =
        sqlx::query_scalar::<_, i32>("SELECT user_id FROM memberships WHERE role = 'owner'")
            .fetch_one(&pool)
            .await
            .unwrap();
    seed_provider_row(&pool, org_id, "disabled-idp", ISSUER, false).await;
    let (status, body) = get(&app, "/api/v1/auth/oidc/providers?org_slug=acme", vec![]).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let listed = parse(&body);
    let items = listed.as_array().unwrap();
    assert_eq!(items.len(), 1);
    assert_eq!(items[0]["provider_slug"], serde_json::json!("corporate"));
    // Disabling the last enabled provider empties the public list.
    let (status, _) = patch(
        &app,
        &format!("{PROVIDERS}/{provider_id}"),
        bearer(owner),
        r#"{"enabled": false}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let (status, body) = get(&app, "/api/v1/auth/oidc/providers?org_slug=acme", vec![]).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(parse(&body).as_array().unwrap().is_empty());
    // Unknown org and missing/empty param.
    let (status, _) = get(&app, "/api/v1/auth/oidc/providers?org_slug=nope", vec![]).await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = get(&app, "/api/v1/auth/oidc/providers", vec![]).await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);
}

#[tokio::test]
async fn authorize_unknown_provider_is_404() {
    let _guard = LOCK.lock().await;
    let Some((_pool, app)) = setup().await else {
        return;
    };
    let (status, _) = get(&app, "/api/v1/auth/oidc/acme/nope/authorize", vec![]).await;
    assert_eq!(status, StatusCode::NOT_FOUND);
    let (status, _) = get(&app, "/api/v1/auth/oidc/no-org/nope/authorize", vec![]).await;
    assert_eq!(status, StatusCode::NOT_FOUND);
}

#[tokio::test]
async fn test_provider_reports_ssrf_blocked_for_private_issuer() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let owner = insert_user(&pool, "owner@acme.test").await;
    insert_membership(&pool, owner, org_id, "owner").await;
    let provider_id =
        seed_provider_row(&pool, org_id, "loopback", "https://127.0.0.1:8443", true).await;
    let (status, body) = post(
        &app,
        &format!("{PROVIDERS}/{provider_id}/test"),
        bearer(owner),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let result = parse(&body);
    assert_eq!(result["ok"], serde_json::json!(false));
    assert_eq!(result["error"], serde_json::json!("ssrf_blocked"));
}

#[tokio::test]
async fn callback_rejects_unknown_state() {
    let _guard = LOCK.lock().await;
    let Some((_pool, app)) = setup().await else {
        return;
    };
    let (status, _) = post(
        &app,
        "/api/v1/auth/oidc/callback",
        vec![],
        r#"{"code": "authcode", "state": "unknown-state"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
}

#[tokio::test]
async fn callback_disabled_provider_fails_login_and_bumps_attempts() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let provider_id = seed_provider_row(&pool, org_id, "disabled", ISSUER, false).await;
    seed_flow(&pool, provider_id, "state-disabled").await;
    let (status, _) = post(
        &app,
        "/api/v1/auth/oidc/callback",
        vec![],
        r#"{"code": "authcode", "state": "state-disabled"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let attempts: i32 =
        sqlx::query_scalar("SELECT failed_attempts FROM oidc_login_flows WHERE state_hash = $1")
            .bind(hash_token("state-disabled"))
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(attempts, 1);
    let actions: Vec<String> =
        sqlx::query_scalar("SELECT action FROM audit_logs WHERE action = 'oidc.login_failed'")
            .fetch_all(&pool)
            .await
            .unwrap();
    assert_eq!(actions.len(), 1);
}

#[tokio::test]
async fn callback_discovery_failure_is_502() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let org_id = insert_org(&pool, "Acme", "acme").await;
    let provider_id =
        seed_provider_row(&pool, org_id, "loopback", "https://127.0.0.1:8443", true).await;
    seed_flow(&pool, provider_id, "state-discovery").await;
    let (status, _) = post(
        &app,
        "/api/v1/auth/oidc/callback",
        vec![],
        r#"{"code": "authcode", "state": "state-discovery"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::BAD_GATEWAY);
}

async fn seed_pending_link(
    pool: &PgPool,
    provider_id: i32,
    email: &str,
    expires_in: Duration,
    raw_token: &str,
) -> String {
    sqlx::query(
        "INSERT INTO oidc_pending_links (provider_id, token_hash, subject, issuer, email, full_name, expires_at) \
         VALUES ($1, $2, 'sub-1', $3, $4, 'Fixture User', $5)",
    )
    .bind(provider_id)
    .bind(hash_token(raw_token))
    .bind(ISSUER)
    .bind(email)
    .bind(Utc::now() + expires_in)
    .execute(pool)
    .await
    .unwrap();
    raw_token.to_string()
}

#[tokio::test]
async fn link_completes_pending_and_is_single_use() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_id, provider_id) = seed_provider(&app, &pool).await;
    let user = insert_user(&pool, "alice@acme.test").await;
    insert_membership(&pool, user, org_id, "member").await;
    let raw_token = seed_pending_link(
        &pool,
        provider_id,
        "alice@acme.test",
        Duration::minutes(10),
        "link-token-linked-1234567890",
    )
    .await;
    let (status, body) = post(
        &app,
        "/api/v1/auth/oidc/link",
        bearer(user),
        &format!(r#"{{"link_token": "{raw_token}"}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(parse(&body), serde_json::json!({"status": "linked"}));
    // Replay is gone.
    let (status, _) = post(
        &app,
        "/api/v1/auth/oidc/link",
        bearer(user),
        &format!(r#"{{"link_token": "{raw_token}"}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    // The link is listed and can be unlinked.
    let (status, body) = get(&app, "/api/v1/auth/oidc/links", bearer(user)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let listed = parse(&body);
    let links = listed.as_array().unwrap();
    assert_eq!(links.len(), 1);
    assert_eq!(links[0]["provider_slug"], serde_json::json!("corporate"));
    assert_eq!(links[0]["issuer"], serde_json::json!(ISSUER));
    let (status, _) = delete(
        &app,
        &format!("/api/v1/auth/oidc/link/{provider_id}"),
        bearer(user),
    )
    .await;
    assert_eq!(status, StatusCode::NO_CONTENT);
    let (status, body) = get(&app, "/api/v1/auth/oidc/links", bearer(user)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert!(parse(&body).as_array().unwrap().is_empty());
    // Unlinking again is a 404.
    let (status, _) = delete(
        &app,
        &format!("/api/v1/auth/oidc/link/{provider_id}"),
        bearer(user),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);
}

#[tokio::test]
async fn link_rejects_wrong_email_and_expired_token() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_id, provider_id) = seed_provider(&app, &pool).await;
    let user = insert_user(&pool, "alice@acme.test").await;
    insert_membership(&pool, user, org_id, "member").await;
    // Bound to a different mailbox.
    let raw_token = seed_pending_link(
        &pool,
        provider_id,
        "bob@acme.test",
        Duration::minutes(10),
        "link-token-wrong-email-12345",
    )
    .await;
    let (status, _) = post(
        &app,
        "/api/v1/auth/oidc/link",
        bearer(user),
        &format!(r#"{{"link_token": "{raw_token}"}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    // Expired.
    let expired = seed_pending_link(
        &pool,
        provider_id,
        "alice@acme.test",
        Duration::seconds(-60),
        "link-token-expired-12345678",
    )
    .await;
    let (status, _) = post(
        &app,
        "/api/v1/auth/oidc/link",
        bearer(user),
        &format!(r#"{{"link_token": "{expired}"}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
    // Unknown token.
    let (status, _) = post(
        &app,
        "/api/v1/auth/oidc/link",
        bearer(user),
        r#"{"link_token": "never-issued"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
}

#[tokio::test]
async fn links_endpoints_are_human_only() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (org_id, _provider_id) = seed_provider(&app, &pool).await;
    insert_api_key(&pool, org_id, "pg_live_oidc-human-12345678").await;
    let key_headers = vec![("X-API-Key", "pg_live_oidc-human-12345678".to_string())];
    let (status, _) = get(&app, "/api/v1/auth/oidc/links", key_headers.clone()).await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = post(
        &app,
        "/api/v1/auth/oidc/link",
        key_headers,
        r#"{"link_token": "whatever"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
}
