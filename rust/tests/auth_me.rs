//! Integration tests for the migrated auth read slice
//! (`GET /api/v1/auth/me`, `GET /api/v1/auth/orgs`) against a real
//! PostgreSQL database — the dialect the Rust service runs in
//! production (unit tests only exercise the pure helpers).
//!
//! Gated on `TEST_DATABASE_URL` (postgres://…). CI provides a Postgres
//! service for the Rust job; locally run a throwaway container and set
//! the variable. When unset every test is a no-op pass, so `cargo
//! test` without a database stays green.
//!
//! The tables are created with the production column names the
//! handlers query (no DDL in the service itself — these fixtures
//! stand in for Alembic).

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

/// Serialize tests: each one truncates and reseeds the same tables.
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
CREATE TABLE IF NOT EXISTS api_keys (
    id SERIAL PRIMARY KEY,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    key_prefix TEXT NOT NULL,
    hashed_key TEXT NOT NULL UNIQUE,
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
        "TRUNCATE organizations, users, memberships, api_keys, \
         user_totp_secrets RESTART IDENTITY CASCADE",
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

async fn insert_org(pool: &PgPool, name: &str, slug: &str, plan: &str) -> i32 {
    insert_org_full(pool, name, slug, plan, 3, None, None, None).await
}

#[allow(clippy::too_many_arguments)]
async fn insert_org_full(
    pool: &PgPool,
    name: &str,
    slug: &str,
    plan: &str,
    max_monitors: i32,
    brand_color: Option<&str>,
    logo_url: Option<&str>,
    announcement_banner: Option<&str>,
) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO organizations \
         (name, slug, plan, max_monitors, brand_color, logo_url, announcement_banner) \
         VALUES ($1, $2, $3, $4, $5, $6, $7) RETURNING id",
    )
    .bind(name)
    .bind(slug)
    .bind(plan)
    .bind(max_monitors)
    .bind(brand_color)
    .bind(logo_url)
    .bind(announcement_banner)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn insert_user(pool: &PgPool, email: &str, full_name: &str) -> i32 {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO users (email, hashed_password, full_name) \
         VALUES ($1, 'x', $2) RETURNING id",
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

async fn insert_api_key(pool: &PgPool, org_id: i32, raw_key: &str, scopes_json: &str) {
    sqlx::query(
        "INSERT INTO api_keys (org_id, name, key_prefix, hashed_key, scopes_json) \
         VALUES ($1, 'test', 'pg_live_', $2, $3)",
    )
    .bind(org_id)
    .bind(hash_token(raw_key))
    .bind(scopes_json)
    .execute(pool)
    .await
    .unwrap();
}

fn token(user_id: i32) -> String {
    create_token(SECRET, user_id as i64, "access", 1800, None).unwrap()
}

async fn get(app: &axum::Router, path: &str, headers: Vec<(&str, String)>) -> (StatusCode, String) {
    let mut builder = Request::builder().method(Method::GET).uri(path);
    for (name, value) in headers {
        builder = builder.header(name, value);
    }
    let response = app
        .clone()
        .oneshot(builder.body(Body::empty()).unwrap())
        .await
        .unwrap();
    let status = response.status();
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    (status, String::from_utf8_lossy(&bytes).into_owned())
}

fn bearer(user_id: i32) -> Vec<(&'static str, String)> {
    vec![(
        header::AUTHORIZATION.as_str(),
        format!("Bearer {}", token(user_id)),
    )]
}

#[tokio::test]
async fn me_returns_first_membership_and_mfa_flag() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let org_a = insert_org_full(
        &pool,
        "Alpha",
        "alpha",
        "pro",
        25,
        Some("#3366ff"),
        Some("https://example.com/logo.png"),
        Some("Welcome back"),
    )
    .await;
    let org_b = insert_org(&pool, "Beta", "beta", "free").await;
    let user = insert_user(&pool, "ada@example.com", "Ada Lovelace").await;
    insert_membership(&pool, user, org_a, "admin").await;
    insert_membership(&pool, user, org_b, "member").await;

    // No X-Org-Slug: first membership by id (Alpha, admin).
    let (status, body) = get(&app, "/api/v1/auth/me", bearer(user)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let json: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(json["user"]["id"], user);
    assert_eq!(json["user"]["email"], "ada@example.com");
    assert_eq!(json["user"]["full_name"], "Ada Lovelace");
    assert_eq!(json["organization"]["slug"], "alpha");
    assert_eq!(json["organization"]["plan"], "pro");
    // Full OrgRead parity with Python's schemas.OrgRead: branding and
    // quota fields must round-trip, or the settings page would wipe
    // them on save.
    assert_eq!(json["organization"]["max_monitors"], 25);
    assert_eq!(json["organization"]["brand_color"], "#3366ff");
    assert_eq!(
        json["organization"]["logo_url"],
        "https://example.com/logo.png"
    );
    assert_eq!(json["organization"]["announcement_banner"], "Welcome back");
    assert!(
        json["organization"]["created_at"]
            .as_str()
            .is_some_and(|v| v.contains('T')),
        "created_at should be RFC 3339: {body}"
    );
    assert_eq!(json["role"], "admin");
    assert_eq!(json["mfa_enabled"], false);

    // Explicit slug selects that membership.
    let (status, body) = get(
        &app,
        "/api/v1/auth/me",
        vec![
            (
                header::AUTHORIZATION.as_str(),
                format!("Bearer {}", token(user)),
            ),
            ("X-Org-Slug", "beta".to_string()),
        ],
    )
    .await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let json: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(json["organization"]["slug"], "beta");
    assert_eq!(json["role"], "member");

    // Confirmed TOTP row flips mfa_enabled.
    sqlx::query(
        "INSERT INTO user_totp_secrets (user_id, secret_encrypted, confirmed_at) \
         VALUES ($1, 'ciphertext', now())",
    )
    .bind(user)
    .execute(&pool)
    .await
    .unwrap();
    let (_, body) = get(&app, "/api/v1/auth/me", bearer(user)).await;
    let json: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(json["mfa_enabled"], true);
}

#[tokio::test]
async fn me_cross_tenant_slug_is_forbidden() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let org_a = insert_org(&pool, "Alpha", "alpha", "free").await;
    insert_org(&pool, "Beta", "beta", "free").await;
    let user = insert_user(&pool, "solo@example.com", "Solo").await;
    insert_membership(&pool, user, org_a, "member").await;

    // Member of Alpha only: Beta slug must not leak (403, no oracle
    // between unknown and non-member slugs).
    let (status, body) = get(
        &app,
        "/api/v1/auth/me",
        vec![
            (
                header::AUTHORIZATION.as_str(),
                format!("Bearer {}", token(user)),
            ),
            ("X-Org-Slug", "beta".to_string()),
        ],
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN, "{body}");
    let json: serde_json::Value = serde_json::from_str(&body).unwrap();
    assert_eq!(
        json["detail"],
        "You are not a member of organization 'beta'"
    );
}

#[tokio::test]
async fn me_without_membership_is_bad_request_and_bad_tokens_are_unauthorized() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let (status, _) = get(&app, "/api/v1/auth/me", vec![]).await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let (status, _) = get(
        &app,
        "/api/v1/auth/me",
        vec![(
            header::AUTHORIZATION.as_str(),
            "Bearer not-a-jwt".to_string(),
        )],
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    // Refresh-type tokens are not access tokens.
    let refresh = create_token(SECRET, 1, "refresh", 1800, None).unwrap();
    let (status, _) = get(
        &app,
        "/api/v1/auth/me",
        vec![(header::AUTHORIZATION.as_str(), format!("Bearer {refresh}"))],
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    // Existing user with no membership rows: 400.
    let user = insert_user(&pool, "orphan@example.com", "Orphan").await;
    let (status, body) = get(&app, "/api/v1/auth/me", bearer(user)).await;
    assert_eq!(status, StatusCode::BAD_REQUEST, "{body}");
}

#[tokio::test]
async fn api_key_principal_gets_403_on_human_only_routes() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let org = insert_org(&pool, "Alpha", "alpha", "free").await;
    insert_api_key(&pool, org, "pg_live_testkey", r#"["read"]"#).await;

    for path in ["/api/v1/auth/me", "/api/v1/auth/orgs"] {
        let (status, body) = get(
            &app,
            path,
            vec![("X-API-Key", "pg_live_testkey".to_string())],
        )
        .await;
        assert_eq!(status, StatusCode::FORBIDDEN, "{path}: {body}");
        let json: serde_json::Value = serde_json::from_str(&body).unwrap();
        assert_eq!(
            json["detail"],
            "API keys cannot access this endpoint; a signed-in user is required"
        );
    }
    // Unknown key: 401.
    let (status, _) = get(
        &app,
        "/api/v1/auth/me",
        vec![("X-API-Key", "pg_live_unknown".to_string())],
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
}

#[tokio::test]
async fn orgs_lists_memberships_ordered_by_membership_id() {
    let _guard = LOCK.lock().await;
    let Some((pool, app)) = setup().await else {
        return;
    };
    let org_a = insert_org_full(
        &pool,
        "Alpha",
        "alpha",
        "pro",
        25,
        Some("#3366ff"),
        None,
        None,
    )
    .await;
    let org_b = insert_org(&pool, "Beta", "beta", "free").await;
    let user = insert_user(&pool, "multi@example.com", "Multi").await;
    // Insert Beta first so membership-id order differs from slug order.
    insert_membership(&pool, user, org_b, "member").await;
    insert_membership(&pool, user, org_a, "owner").await;

    let (status, body) = get(&app, "/api/v1/auth/orgs", bearer(user)).await;
    assert_eq!(status, StatusCode::OK, "{body}");
    let json: serde_json::Value = serde_json::from_str(&body).unwrap();
    let items = json.as_array().unwrap();
    assert_eq!(items.len(), 2);
    assert_eq!(items[0]["organization"]["slug"], "beta");
    assert_eq!(items[0]["role"], "member");
    assert_eq!(items[0]["organization"]["max_monitors"], 3);
    assert_eq!(
        items[0]["organization"]["brand_color"],
        serde_json::Value::Null
    );
    assert_eq!(items[1]["organization"]["slug"], "alpha");
    assert_eq!(items[1]["role"], "owner");
    assert_eq!(items[1]["organization"]["max_monitors"], 25);
    assert_eq!(items[1]["organization"]["brand_color"], "#3366ff");
    assert!(items[1]["organization"]["created_at"].is_string());
}
