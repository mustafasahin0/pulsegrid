//! Integration tests for the migrated MFA slice (enroll, confirm, status,
//! disable, backup-code regeneration, login challenge verify) against real
//! PostgreSQL. Ported from `backend/tests/test_mfa_enrollment.py` and
//! `backend/tests/test_mfa_login.py`.
//!
//! Gated on `TEST_DATABASE_URL`; without it every test is a no-op pass.

use std::sync::Arc;
use tokio::sync::Mutex;

use axum::body::Body;
use axum::http::{header, Method, Request, StatusCode};
use chrono::{Duration, Utc};
use pulsegrid_rust::app::build_router;
use pulsegrid_rust::config::Config;
use pulsegrid_rust::core::security::{create_token, hash_token};
use pulsegrid_rust::core::totp::{decrypt_secret, totp_code, totp_code_at};
use pulsegrid_rust::state::AppState;
use sqlx::PgPool;
use tower::ServiceExt;

const SECRET: &str = "integration-test-secret-at-least-32-chars-long";
const PASSWORD: &str = "password-123";
const MFA: &str = "/api/v1/auth/mfa";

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
CREATE TABLE IF NOT EXISTS user_mfa_backup_codes (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    code_hash VARCHAR(64) NOT NULL,
    used_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, code_hash)
);
CREATE TABLE IF NOT EXISTS mfa_login_challenges (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    jti VARCHAR(36) NOT NULL UNIQUE,
    expires_at TIMESTAMPTZ NOT NULL,
    consumed_at TIMESTAMPTZ,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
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
         user_totp_secrets, user_mfa_backup_codes, mfa_login_challenges, audit_logs \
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

fn test_config() -> Config {
    Config {
        secret_key: Some(SECRET.to_string()),
        redis_url: None,
        ..Config::default()
    }
}

fn token(user_id: i32) -> String {
    create_token(SECRET, user_id as i64, "access", 1800, None).unwrap()
}

fn bearer_raw(access_token: &str) -> Vec<(&'static str, String)> {
    vec![(
        header::AUTHORIZATION.as_str(),
        format!("Bearer {access_token}"),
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

fn parse(body: &str) -> serde_json::Value {
    serde_json::from_str(body).unwrap()
}

/// Register a fresh owner; returns (user_id, access_token).
async fn register(app: &axum::Router, pool: &PgPool, email: &str) -> (i32, String) {
    let (status, body) = post(
        app,
        "/api/v1/auth/register",
        vec![],
        &format!(
            r#"{{"email": "{email}", "password": "{PASSWORD}", "full_name": "Fixture", "org_name": "Fixture Org"}}"#
        ),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{body}");
    let access = parse(&body)["access_token"].as_str().unwrap().to_string();
    let user_id: i32 = sqlx::query_scalar("SELECT id FROM users WHERE email = $1")
        .bind(email)
        .fetch_one(pool)
        .await
        .unwrap();
    (user_id, access)
}

async fn enroll(app: &axum::Router, access: &str) -> serde_json::Value {
    let (status, body) = post(app, &format!("{MFA}/enroll"), bearer_raw(access), "{}").await;
    assert_eq!(status, StatusCode::OK, "{body}");
    parse(&body)
}

async fn confirm(app: &axum::Router, access: &str, secret: &str) -> (StatusCode, String) {
    let code = totp_code(secret).unwrap();
    post(
        app,
        &format!("{MFA}/confirm"),
        bearer_raw(access),
        &format!(r#"{{"code": "{code}"}}"#),
    )
    .await
}

/// Enable MFA for a registered user; returns (enrolled secret, confirm body).
async fn enable(app: &axum::Router, access: &str) -> (String, serde_json::Value) {
    let data = enroll(app, access).await;
    let secret = data["secret"].as_str().unwrap().to_string();
    let (status, body) = confirm(app, access, &secret).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    (secret, parse(&body))
}

/// Next-step code: confirm consumed the current step as
/// `last_verified_step`, so a same-window code is a replay.
fn next_step_code(secret: &str) -> String {
    totp_code_at(secret, Utc::now() + Duration::seconds(30)).unwrap()
}

async fn insert_api_key(pool: &PgPool, org_id: i32, raw_key: &str) -> i32 {
    sqlx::query_scalar(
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
async fn enroll_returns_secret_and_stores_only_ciphertext() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (user_id, access) = register(&app, &pool, "enroll@test.io").await;
    let data = enroll(&app, &access).await;
    let secret = data["secret"].as_str().unwrap();
    assert!(!secret.is_empty());
    assert!(data["otpauth_uri"]
        .as_str()
        .unwrap()
        .starts_with("otpauth://totp/PulseGrid:"));
    let (ciphertext, confirmed_at, failed_attempts): (String, Option<String>, i32) =
        sqlx::query_as(
            "SELECT secret_encrypted, confirmed_at::text, failed_attempts \
         FROM user_totp_secrets WHERE user_id = $1",
        )
        .bind(user_id)
        .fetch_one(&pool)
        .await
        .unwrap();
    assert!(confirmed_at.is_none());
    assert_eq!(failed_attempts, 0);
    assert!(
        !ciphertext.contains(secret),
        "secret must be encrypted at rest"
    );
}

#[tokio::test]
async fn enroll_again_replaces_pending_enrollment() {
    let _guard = LOCK.lock().await;
    let Some((_pool, app)) = setup().await else {
        return;
    };
    let (_user_id, access) = register(&app, &_pool, "replace@test.io").await;
    let first = enroll(&app, &access).await;
    let second = enroll(&app, &access).await;
    assert_ne!(first["secret"], second["secret"]);
    let first_secret = first["secret"].as_str().unwrap().to_string();
    let second_secret = second["secret"].as_str().unwrap().to_string();
    let (status, _) = confirm(&app, &access, &first_secret).await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let (status, _) = confirm(&app, &access, &second_secret).await;
    assert_eq!(status, StatusCode::OK);
}

#[tokio::test]
async fn confirm_success_enables_mfa_and_returns_10_backup_codes() {
    let _guard = LOCK.lock().await;
    let Some((_pool, app)) = setup().await else {
        return;
    };
    let (_user_id, access) = register(&app, &_pool, "confirm@test.io").await;
    let (_secret, confirmed) = enable(&app, &access).await;
    assert_eq!(confirmed["mfa_enabled"], serde_json::json!(true));
    assert_eq!(confirmed["backup_codes"].as_array().unwrap().len(), 10);
    let (status, body) = get(&app, &format!("{MFA}/status"), bearer_raw(&access)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let status_body = parse(&body);
    assert_eq!(status_body["mfa_enabled"], serde_json::json!(true));
    assert!(status_body["confirmed_at"].is_string());
    assert_eq!(status_body["backup_codes_remaining"], serde_json::json!(10));
    assert!(!status_body.to_string().contains("secret"));
    assert!(!status_body.to_string().contains("backup_codes\""));
}

#[tokio::test]
async fn confirm_bad_code_401_and_pending_survives() {
    let _guard = LOCK.lock().await;
    let Some((_pool, app)) = setup().await else {
        return;
    };
    let (_user_id, access) = register(&app, &_pool, "badcode@test.io").await;
    let data = enroll(&app, &access).await;
    let (status, _) = post(
        &app,
        &format!("{MFA}/confirm"),
        bearer_raw(&access),
        r#"{"code": "000000"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let secret = data["secret"].as_str().unwrap().to_string();
    let (status, _) = confirm(&app, &access, &secret).await;
    assert_eq!(status, StatusCode::OK);
}

#[tokio::test]
async fn confirm_malformed_code_is_422_and_without_pending_is_409() {
    let _guard = LOCK.lock().await;
    let Some((_pool, app)) = setup().await else {
        return;
    };
    let (_user_id, access) = register(&app, &_pool, "malformed@test.io").await;
    // No pending enrollment yet.
    let (status, _) = post(
        &app,
        &format!("{MFA}/confirm"),
        bearer_raw(&access),
        r#"{"code": "123456"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::CONFLICT);
    enroll(&app, &access).await;
    for bad in ["123", "12345", "abcdef", "12345x"] {
        let (status, _) = post(
            &app,
            &format!("{MFA}/confirm"),
            bearer_raw(&access),
            &format!(r#"{{"code": "{bad}"}}"#),
        )
        .await;
        assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "code {bad}");
    }
}

#[tokio::test]
async fn confirm_attempt_cap_forces_re_enrollment() {
    let _guard = LOCK.lock().await;
    let Some((_pool, app)) = setup().await else {
        return;
    };
    let (_user_id, access) = register(&app, &_pool, "cap@test.io").await;
    let data = enroll(&app, &access).await;
    let secret = data["secret"].as_str().unwrap().to_string();
    for _ in 0..5 {
        let (status, _) = post(
            &app,
            &format!("{MFA}/confirm"),
            bearer_raw(&access),
            r#"{"code": "000000"}"#,
        )
        .await;
        assert_eq!(status, StatusCode::UNAUTHORIZED);
    }
    // Cap hit: even the correct code is refused and the pending row is gone.
    let (status, _) = confirm(&app, &access, &secret).await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let (status, _) = confirm(&app, &access, &secret).await;
    assert_eq!(status, StatusCode::CONFLICT);
    enroll(&app, &access).await;
}

#[tokio::test]
async fn enroll_when_already_enabled_is_409() {
    let _guard = LOCK.lock().await;
    let Some((_pool, app)) = setup().await else {
        return;
    };
    let (_user_id, access) = register(&app, &_pool, "enabled@test.io").await;
    enable(&app, &access).await;
    let (status, _) = post(&app, &format!("{MFA}/enroll"), bearer_raw(&access), "{}").await;
    assert_eq!(status, StatusCode::CONFLICT);
}

#[tokio::test]
async fn status_reports_disabled_for_fresh_user() {
    let _guard = LOCK.lock().await;
    let Some((_pool, app)) = setup().await else {
        return;
    };
    let (_user_id, access) = register(&app, &_pool, "fresh@test.io").await;
    let (status, body) = get(&app, &format!("{MFA}/status"), bearer_raw(&access)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        parse(&body),
        serde_json::json!({"mfa_enabled": false, "confirmed_at": null, "backup_codes_remaining": 0})
    );
}

#[tokio::test]
async fn disable_requires_password_and_code() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (user_id, access) = register(&app, &pool, "disable@test.io").await;
    enable(&app, &access).await;
    // Re-enroll is blocked once enabled, so read the stored secret back.
    let ciphertext: String =
        sqlx::query_scalar("SELECT secret_encrypted FROM user_totp_secrets WHERE user_id = $1")
            .bind(user_id)
            .fetch_one(&pool)
            .await
            .unwrap();
    let secret = decrypt_secret(&test_config(), &ciphertext).unwrap();
    let (status, _) = post(
        &app,
        &format!("{MFA}/disable"),
        bearer_raw(&access),
        &format!(
            r#"{{"password": "wrong-password", "code": "{}"}}"#,
            next_step_code(&secret)
        ),
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let (status, _) = post(
        &app,
        &format!("{MFA}/disable"),
        bearer_raw(&access),
        &format!(r#"{{"password": "{PASSWORD}", "code": "000000"}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let (status, body) = post(
        &app,
        &format!("{MFA}/disable"),
        bearer_raw(&access),
        &format!(
            r#"{{"password": "{PASSWORD}", "code": "{}"}}"#,
            next_step_code(&secret)
        ),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(parse(&body), serde_json::json!({"mfa_enabled": false}));
    let (status, body) = get(&app, &format!("{MFA}/status"), bearer_raw(&access)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(parse(&body)["mfa_enabled"], serde_json::json!(false));
    let remaining: i64 = sqlx::query_scalar("SELECT COUNT(*) FROM user_totp_secrets")
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(remaining, 0);
    let remaining: i64 = sqlx::query_scalar("SELECT COUNT(*) FROM user_mfa_backup_codes")
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(remaining, 0);
}

#[tokio::test]
async fn disable_without_mfa_is_409_and_with_backup_code_works() {
    let _guard = LOCK.lock().await;
    let Some((_pool, app)) = setup().await else {
        return;
    };
    let (_user_id, access) = register(&app, &_pool, "disable2@test.io").await;
    let (status, _) = post(
        &app,
        &format!("{MFA}/disable"),
        bearer_raw(&access),
        &format!(r#"{{"password": "{PASSWORD}", "code": "123456"}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::CONFLICT);

    let (_secret, confirmed) = enable(&app, &access).await;
    let first_code = confirmed["backup_codes"][0].as_str().unwrap().to_string();
    let (status, _) = post(
        &app,
        &format!("{MFA}/disable"),
        bearer_raw(&access),
        &format!(r#"{{"password": "{PASSWORD}", "code": "{first_code}"}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
}

#[tokio::test]
async fn regenerate_requires_step_up_and_invalidates_old_codes() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (user_id, access) = register(&app, &pool, "regen@test.io").await;
    let (_secret, confirmed) = enable(&app, &access).await;
    let old_codes: Vec<String> = confirmed["backup_codes"]
        .as_array()
        .unwrap()
        .iter()
        .map(|c| c.as_str().unwrap().to_string())
        .collect();
    let ciphertext: String =
        sqlx::query_scalar("SELECT secret_encrypted FROM user_totp_secrets WHERE user_id = $1")
            .bind(user_id)
            .fetch_one(&pool)
            .await
            .unwrap();
    let secret = decrypt_secret(&test_config(), &ciphertext).unwrap();
    let (status, _) = post(
        &app,
        &format!("{MFA}/backup-codes/regenerate"),
        bearer_raw(&access),
        &format!(
            r#"{{"password": "wrong-password", "code": "{}"}}"#,
            next_step_code(&secret)
        ),
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let (status, body) = post(
        &app,
        &format!("{MFA}/backup-codes/regenerate"),
        bearer_raw(&access),
        &format!(
            r#"{{"password": "{PASSWORD}", "code": "{}"}}"#,
            next_step_code(&secret)
        ),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let new_codes: Vec<String> = parse(&body)["backup_codes"]
        .as_array()
        .unwrap()
        .iter()
        .map(|c| c.as_str().unwrap().to_string())
        .collect();
    assert_eq!(new_codes.len(), 10);
    assert!(new_codes.iter().all(|c| !old_codes.contains(c)));
    let (status, body) = get(&app, &format!("{MFA}/status"), bearer_raw(&access)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(
        parse(&body)["backup_codes_remaining"],
        serde_json::json!(10)
    );
}

#[tokio::test]
async fn mfa_endpoints_are_human_only() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (user_id, access) = register(&app, &pool, "human-only@test.io").await;
    enable(&app, &access).await;
    let org_id: i32 =
        sqlx::query_scalar("SELECT org_id FROM memberships WHERE user_id = $1 ORDER BY id LIMIT 1")
            .bind(user_id)
            .fetch_one(&pool)
            .await
            .unwrap();
    insert_api_key(&pool, org_id, "pg_live_mfa-human-only-123456").await;
    let key_headers = vec![("X-API-Key", "pg_live_mfa-human-only-123456".to_string())];
    let (status, _) = request(
        &app,
        Method::GET,
        &format!("{MFA}/status"),
        key_headers.clone(),
        None,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = post(&app, &format!("{MFA}/enroll"), key_headers.clone(), "{}").await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = post(
        &app,
        &format!("{MFA}/confirm"),
        key_headers.clone(),
        r#"{"code": "123456"}"#,
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    let (status, _) = post(
        &app,
        &format!("{MFA}/disable"),
        key_headers,
        &format!(r#"{{"password": "{PASSWORD}", "code": "123456"}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
}

#[tokio::test]
async fn other_users_session_sees_only_own_state() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (_owner, access) = register(&app, &pool, "first@test.io").await;
    enable(&app, &access).await;
    let (_second, second_access) = register(&app, &pool, "second@test.io").await;
    let (status, body) = get(&app, &format!("{MFA}/status"), bearer_raw(&second_access)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    assert_eq!(parse(&body)["mfa_enabled"], serde_json::json!(false));
    let (status, _) = post(
        &app,
        &format!("{MFA}/enroll"),
        bearer_raw(&second_access),
        "{}",
    )
    .await;
    assert_eq!(status, StatusCode::OK);
}

#[tokio::test]
async fn mfa_events_are_audited() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (_user_id, access) = register(&app, &pool, "audit@test.io").await;
    enable(&app, &access).await;
    let actions: Vec<String> =
        sqlx::query_scalar("SELECT action FROM audit_logs WHERE action LIKE 'mfa.%' ORDER BY id")
            .fetch_all(&pool)
            .await
            .unwrap();
    assert!(
        actions.contains(&"mfa.enrollment_started".to_string()),
        "{actions:?}"
    );
    assert!(actions.contains(&"mfa.enrolled".to_string()), "{actions:?}");
}

#[tokio::test]
async fn pending_enrollment_does_not_gate_login() {
    let _guard = LOCK.lock().await;
    let Some((_pool, app)) = setup().await else {
        return;
    };
    let (_user_id, access) = register(&app, &_pool, "pending@test.io").await;
    enroll(&app, &access).await; // never confirmed
    let (status, body) = post(
        &app,
        "/api/v1/auth/login",
        vec![],
        &format!(r#"{{"email": "pending@test.io", "password": "{PASSWORD}"}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let login = parse(&body);
    assert!(login["access_token"].is_string());
    assert!(login.get("mfa_required").is_none());
}

#[tokio::test]
async fn login_with_confirmed_mfa_requires_challenge_then_verifies() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (user_id, access) = register(&app, &pool, "challenge@test.io").await;
    enable(&app, &access).await;
    let ciphertext: String =
        sqlx::query_scalar("SELECT secret_encrypted FROM user_totp_secrets WHERE user_id = $1")
            .bind(user_id)
            .fetch_one(&pool)
            .await
            .unwrap();
    let secret = decrypt_secret(&test_config(), &ciphertext).unwrap();

    let (status, body) = post(
        &app,
        "/api/v1/auth/login",
        vec![],
        &format!(r#"{{"email": "challenge@test.io", "password": "{PASSWORD}"}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let challenge = parse(&body);
    assert_eq!(challenge["mfa_required"], serde_json::json!(true));
    assert!(challenge.get("access_token").is_none());
    let challenge_token = challenge["challenge_token"].as_str().unwrap().to_string();

    // Wrong code: generic 401, challenge survives.
    let (status, _) = post(
        &app,
        &format!("{MFA}/verify"),
        vec![],
        &format!(r#"{{"challenge_token": "{challenge_token}", "code": "000000"}}"#),
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    // Correct next-step code completes the login.
    let (status, body) = post(
        &app,
        &format!("{MFA}/verify"),
        vec![],
        &format!(
            r#"{{"challenge_token": "{challenge_token}", "code": "{}"}}"#,
            next_step_code(&secret)
        ),
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let pair = parse(&body);
    assert!(pair["access_token"].is_string());
    assert!(pair["refresh_token"].is_string());
    assert_eq!(pair["token_type"], serde_json::json!("bearer"));

    // Consumed challenge cannot be replayed.
    let (status, _) = post(
        &app,
        &format!("{MFA}/verify"),
        vec![],
        &format!(
            r#"{{"challenge_token": "{challenge_token}", "code": "{}"}}"#,
            next_step_code(&secret)
        ),
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    // A plain access token is not a challenge token.
    let (status, _) = post(
        &app,
        &format!("{MFA}/verify"),
        vec![],
        &format!(
            r#"{{"challenge_token": "{}", "code": "{}"}}"#,
            token(user_id),
            next_step_code(&secret)
        ),
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
}
