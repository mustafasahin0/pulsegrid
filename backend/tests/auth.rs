//! Integration tests for the migrated auth write slice (register,
//! login, refresh rotation, accept-invite) against real PostgreSQL.
//!
//! Gated on `TEST_DATABASE_URL`; without it every test is a no-op pass.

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
CREATE TABLE IF NOT EXISTS user_totp_secrets (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    secret_encrypted TEXT NOT NULL,
    confirmed_at TIMESTAMPTZ,
    last_verified_step BIGINT,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS mfa_login_challenges (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    jti VARCHAR(36) NOT NULL UNIQUE,
    expires_at TIMESTAMPTZ NOT NULL,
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
        "TRUNCATE organizations, users, memberships, refresh_tokens, org_invites, \
         user_totp_secrets, mfa_login_challenges, audit_logs RESTART IDENTITY CASCADE",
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

async fn post(
    app: &axum::Router,
    path: &str,
    headers: Vec<(&str, String)>,
    body: &str,
) -> (StatusCode, String) {
    request(app, Method::POST, path, headers, Some(body.to_string())).await
}

fn bearer(user_id: i32) -> Vec<(&'static str, String)> {
    vec![(
        header::AUTHORIZATION.as_str(),
        format!("Bearer {}", token(user_id)),
    )]
}

async fn insert_user_with_hash(pool: &PgPool, email: &str, hashed_password: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO users (email, hashed_password, full_name) VALUES ($1, $2, 'Fixture') \
         RETURNING id",
    )
    .bind(email)
    .bind(hashed_password)
    .fetch_one(pool)
    .await
    .unwrap()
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

async fn insert_invite(
    pool: &PgPool,
    org_id: i32,
    email: &str,
    role: &str,
    raw_token: &str,
) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO org_invites (org_id, email, role, token, expires_at) \
         VALUES ($1, $2, $3, $4, now() + interval '7 days') RETURNING id",
    )
    .bind(org_id)
    .bind(email)
    .bind(role)
    .bind(hash_token(raw_token))
    .fetch_one(pool)
    .await
    .unwrap()
}

#[tokio::test]
async fn register_creates_owner_login_roundtrip_and_rejects_duplicates() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (status, body) = post(
        &app,
        "/api/v1/auth/register",
        vec![],
        r#"{"email": "Ada@Example.com", "password": "password-123", "full_name": "Ada Lovelace", "org_name": "Acme Inc"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let json: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(json["token_type"], "bearer");
    let access = json["access_token"].as_str().unwrap().to_string();

    // Access token resolves through the migrated read slice.
    let (status, body) = request(
        &app,
        Method::GET,
        "/api/v1/auth/me",
        vec![(header::AUTHORIZATION.as_str(), format!("Bearer {access}"))],
        None,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let json: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(json["user"]["email"], "ada@example.com");
    assert_eq!(json["organization"]["slug"], "acme-inc");
    assert_eq!(json["role"], "owner");

    // Case-insensitive duplicate email conflicts.
    let (status, body) = post(
        &app,
        "/api/v1/auth/register",
        vec![],
        r#"{"email": "ada@example.com", "password": "password-123"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CONFLICT, "{body}");

    // Validation: short password and malformed email are 422 with detail list.
    let (status, body) = post(
        &app,
        "/api/v1/auth/register",
        vec![],
        r#"{"email": "short@example.com", "password": "short"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
    let json: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert!(json["detail"].is_array());

    let (status, _) = post(
        &app,
        "/api/v1/auth/register",
        vec![],
        r#"{"email": "not-an-email", "password": "password-123"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY);

    // Login round-trips; wrong password is 401.
    let (status, body) = post(
        &app,
        "/api/v1/auth/login",
        vec![],
        r#"{"email": "ada@example.com", "password": "password-123"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let (status, _) = post(
        &app,
        "/api/v1/auth/login",
        vec![],
        r#"{"email": "ada@example.com", "password": "wrong-password"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let _ = pool;
}

#[tokio::test]
async fn login_accepts_python_generated_bcrypt_hash() {
    let _guard = LOCK.lock().await;
    let Some((_pool, app)) = setup().await else {
        return;
    };
    // Generated by Python `bcrypt.hashpw` (cost 4) for password
    // "correct-horse-42" — the cross-stack fixture proving the Rust
    // verifier accepts hashes the Python stack produced.
    let fixture = "$2b$04$bWNO3v7buLgnGJAj5Ua1temR7S7/BaFFLecqeA5A8nHXCCk5BNTWK";
    insert_user_with_hash(&_pool, "fixture@example.com", fixture).await;
    let (status, body) = post(
        &app,
        "/api/v1/auth/login",
        vec![],
        r#"{"email": "fixture@example.com", "password": "correct-horse-42"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let json: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert!(json["access_token"].as_str().is_some_and(|t| !t.is_empty()));
}

#[tokio::test]
async fn refresh_rotates_single_use_and_reuse_revokes_family() {
    let _guard = LOCK.lock().await;
    let Some((_pool, app)) = setup().await else {
        return;
    };
    let (_, body) = post(
        &app,
        "/api/v1/auth/register",
        vec![],
        r#"{"email": "rot@example.com", "password": "password-123"}"#,
    )
    .await;
    let json: serde_json::Value = serde_json::from_str(&body).unwrap();
    let first_refresh = json["refresh_token"].as_str().unwrap().to_string();
    let first_access = json["access_token"].as_str().unwrap().to_string();

    // An access token is not a refresh token.
    let (status, _) = post(
        &app,
        "/api/v1/auth/refresh",
        vec![],
        &format!(r#"{{"refresh_token": "{first_access}"}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    // Rotation succeeds and mints a different refresh token.
    let (status, body) = post(
        &app,
        "/api/v1/auth/refresh",
        vec![],
        &format!(r#"{{"refresh_token": "{first_refresh}"}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let json: serde_json::Value = serde_json::from_str(&body).unwrap();
    let second_refresh = json["refresh_token"].as_str().unwrap().to_string();
    assert_ne!(first_refresh, second_refresh);

    // Replaying the spent token is reuse: 401 and the whole family dies.
    let (status, body) = post(
        &app,
        "/api/v1/auth/refresh",
        vec![],
        &format!(r#"{{"refresh_token": "{first_refresh}"}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED, "{body}");
    let json: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(
        json["detail"],
        "Refresh token was already used; session revoked"
    );

    let (status, body) = post(
        &app,
        "/api/v1/auth/refresh",
        vec![],
        &format!(r#"{{"refresh_token": "{second_refresh}"}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED, "{body}");
    let json: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(json["detail"], "Refresh token has been revoked");
}

#[tokio::test]
async fn confirmed_totp_gates_login_with_challenge() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let user = insert_user_with_hash(
        &pool,
        "mfa@example.com",
        "$2b$04$bWNO3v7buLgnGJAj5Ua1temR7S7/BaFFLecqeA5A8nHXCCk5BNTWK",
    )
    .await;
    // Unconfirmed enrollment does not gate.
    sqlx::query(
        "INSERT INTO user_totp_secrets (user_id, secret_encrypted) VALUES ($1, 'ciphertext')",
    )
    .bind(user)
    .execute(&pool)
    .await
    .unwrap();
    let (status, body) = post(
        &app,
        "/api/v1/auth/login",
        vec![],
        r#"{"email": "mfa@example.com", "password": "correct-horse-42"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let json: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert!(json["access_token"].is_string());

    // Confirming it switches login to the challenge response.
    sqlx::query("UPDATE user_totp_secrets SET confirmed_at = now() WHERE user_id = $1")
        .bind(user)
        .execute(&pool)
        .await
        .unwrap();
    let (status, body) = post(
        &app,
        "/api/v1/auth/login",
        vec![],
        r#"{"email": "mfa@example.com", "password": "correct-horse-42"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let json: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(json["mfa_required"], true);
    assert_eq!(json["expires_in"], 300);
    assert!(json["challenge_token"]
        .as_str()
        .is_some_and(|t| !t.is_empty()));
    assert!(json.get("access_token").is_none());

    // Wrong password never reveals MFA state.
    let (status, _) = post(
        &app,
        "/api/v1/auth/login",
        vec![],
        r#"{"email": "mfa@example.com", "password": "wrong-password"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
}

#[tokio::test]
async fn accept_invite_new_user_then_second_accept_is_gone() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let org = insert_org(&pool, "Invited Org", "invited-org").await;
    insert_invite(
        &pool,
        org,
        "newbie@example.com",
        "admin",
        "raw-invite-token-1",
    )
    .await;

    // Unknown token: 404.
    let (status, _) = post(
        &app,
        "/api/v1/auth/accept-invite",
        vec![],
        r#"{"token": "no-such-token", "password": "password-123"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    // New-user accept creates the account, membership, and token pair.
    let (status, body) = post(
        &app,
        "/api/v1/auth/accept-invite",
        vec![],
        r#"{"token": "raw-invite-token-1", "password": "password-123", "name": "New Bie"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let json: serde_json::Value = serde_json::from_str(&body).unwrap();
    let access = json["access_token"].as_str().unwrap().to_string();
    let (status, body) = request(
        &app,
        Method::GET,
        "/api/v1/auth/me",
        vec![(header::AUTHORIZATION.as_str(), format!("Bearer {access}"))],
        None,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let json: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(json["role"], "admin");

    // Stored invite holds only the digest, and acceptance is single-use.
    let stored: String = sqlx::query_scalar("SELECT token FROM org_invites WHERE org_id = $1")
        .bind(org)
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_ne!(stored, "raw-invite-token-1");
    assert_eq!(stored, hash_token("raw-invite-token-1"));

    let (status, _) = post(
        &app,
        "/api/v1/auth/accept-invite",
        vec![],
        r#"{"token": "raw-invite-token-1", "password": "password-123"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::GONE);
}

#[tokio::test]
async fn accept_invite_existing_user_requires_matching_email() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let org = insert_org(&pool, "Second Org", "second-org").await;
    let user = insert_user_with_hash(
        &pool,
        "member@example.com",
        "$2b$04$bWNO3v7buLgnGJAj5Ua1temR7S7/BaFFLecqeA5A8nHXCCk5BNTWK",
    )
    .await;
    insert_invite(
        &pool,
        org,
        "member@example.com",
        "member",
        "raw-token-existing",
    )
    .await;
    insert_invite(
        &pool,
        org,
        "someone-else@example.com",
        "member",
        "raw-token-mismatch",
    )
    .await;

    // Signed in as a different mailbox: 403.
    let (status, _) = post(
        &app,
        "/api/v1/auth/accept-invite",
        bearer(user),
        r#"{"token": "raw-token-mismatch"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    // Signed in as the invitee: joins without a password.
    let (status, body) = post(
        &app,
        "/api/v1/auth/accept-invite",
        bearer(user),
        r#"{"token": "raw-token-existing"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let count: i64 =
        sqlx::query_scalar("SELECT COUNT(*) FROM memberships WHERE user_id = $1 AND org_id = $2")
            .bind(user)
            .bind(org)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(count, 1);
}

#[tokio::test]
async fn register_allocates_unique_slugs_for_same_org_name() {
    let _guard = LOCK.lock().await;
    let Some((_pool, app)) = setup().await else {
        return;
    };
    let mut slugs: Vec<String> = Vec::new();
    for i in 0..3 {
        let (status, body) = post(
            &app,
            "/api/v1/auth/register",
            vec![],
            &format!(
                r#"{{"email": "slug{i}@example.com", "password": "password-123", "org_name": "Same Name"}}"#
            ),
        )
        .await;
        assert_eq!(status, StatusCode::CREATED, "{body}");
        let json: serde_json::Value = serde_json::from_str(&body).unwrap();
        let access = json["access_token"].as_str().unwrap().to_string();
        let (status, body) = request(
            &app,
            Method::GET,
            "/api/v1/auth/me",
            vec![(header::AUTHORIZATION.as_str(), format!("Bearer {access}"))],
            None,
        )
        .await;
        assert_eq!(status, StatusCode::OK, "{body}");
        slugs.push(
            serde_json::from_str::<serde_json::Value>(&body).unwrap()["organization"]["slug"]
                .as_str()
                .unwrap()
                .to_string(),
        );
    }
    slugs.sort();
    assert_eq!(slugs, vec!["same-name", "same-name-2", "same-name-3"]);
}
