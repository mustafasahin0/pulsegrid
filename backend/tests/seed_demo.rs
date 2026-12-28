//! Integration tests for `pulsegrid_rust::core::seed::seed_demo_data`
//! against a real PostgreSQL database — the dialect the Rust service
//! runs in production.
//!
//! Gated on `TEST_DATABASE_URL` (postgres://…). CI provides a Postgres
//! service; locally run a throwaway container and set the variable.
//! When unset every test is a no-op pass, so `cargo test` without a
//! database stays green.
//!
//! The schema is applied with the production embedded sqlx migrations
//! (`core::migrations::apply_migrations`) so the seed is exercised
//! against the exact columns the service queries.

use pulsegrid_rust::config::Config;
use pulsegrid_rust::core::migrations::apply_migrations;
use pulsegrid_rust::core::security::verify_password;
use pulsegrid_rust::core::seed::{seed_demo_data, DEMO_EMAIL, DEMO_PASSWORD};
use sqlx::PgPool;
use tokio::sync::Mutex;

/// Serialize tests: each one truncates and reseeds the same tables.
static LOCK: Mutex<()> = Mutex::const_new(());

/// Connect to a per-test-binary database so `cargo test` running all
/// integration binaries in parallel cannot TRUNCATE each other's tables.
/// The database name is derived from the test binary's file stem
/// (e.g. `seed_demo` -> `pulsegrid_test_seed_demo`) and created on
/// first use; the database named by `TEST_DATABASE_URL` is left
/// untouched.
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

async fn setup() -> Option<PgPool> {
    let pool = per_binary_pool().await?;
    apply_migrations(&pool).await.ok()?;
    sqlx::query(
        "TRUNCATE organizations, users, memberships, monitors, \
         check_results, incidents, incident_updates \
         RESTART IDENTITY CASCADE",
    )
    .execute(&pool)
    .await
    .ok()?;
    Some(pool)
}

fn config(seed_demo_data: bool) -> Config {
    Config {
        seed_demo_data,
        ..Config::default()
    }
}

async fn count(pool: &PgPool, table: &str) -> i64 {
    sqlx::query_scalar(sqlx::AssertSqlSafe(format!("SELECT COUNT(*) FROM {table}")))
        .fetch_one(pool)
        .await
        .unwrap()
}

#[tokio::test]
async fn seed_creates_demo_tenant() {
    let _guard = LOCK.lock().await;
    let Some(pool) = setup().await else {
        return;
    };

    let seeded = seed_demo_data(&pool, &config(true)).await.unwrap();
    assert!(seeded);

    // Demo user: bcrypt hash verifies, plaintext never stored.
    let (email, hashed): (String, String) =
        sqlx::query_as("SELECT email, hashed_password FROM users")
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(email, DEMO_EMAIL);
    assert_ne!(hashed, DEMO_PASSWORD);
    assert!(verify_password(DEMO_PASSWORD, &hashed));
    assert!(!verify_password("wrong-password", &hashed));

    // Org + owner membership.
    let (slug, plan, max_monitors): (String, String, i32) =
        sqlx::query_as("SELECT slug, plan, max_monitors FROM organizations")
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(slug, "acme-cloud");
    assert_eq!(plan, "pro");
    assert_eq!(max_monitors, 25);
    let role: String = sqlx::query_scalar(
        "SELECT m.role FROM memberships m \
         JOIN users u ON u.id = m.user_id \
         JOIN organizations o ON o.id = m.org_id \
         WHERE u.email = $1 AND o.slug = 'acme-cloud'",
    )
    .bind(DEMO_EMAIL)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(role, "owner");

    // Three monitors, 96 check results each.
    assert_eq!(count(&pool, "monitors").await, 3);
    assert_eq!(count(&pool, "check_results").await, 288);

    // Monitor #2: outage window of 10 down results (503, no latency),
    // last step back up so the monitor reads healthy at the end.
    let api_monitor: i32 =
        sqlx::query_scalar("SELECT id FROM monitors WHERE name = 'Acme API Health'")
            .fetch_one(&pool)
            .await
            .unwrap();
    let down: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM check_results \
         WHERE monitor_id = $1 AND status = 'down' AND status_code = 503 AND latency_ms IS NULL",
    )
    .bind(api_monitor)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(down, 10);
    let (last_status, last_latency): (Option<String>, Option<i32>) =
        sqlx::query_as("SELECT last_status, last_latency_ms FROM monitors WHERE id = $1")
            .bind(api_monitor)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(last_status.as_deref(), Some("up"));
    assert!(last_latency.unwrap() >= 20);

    // One resolved incident on monitor #2 with the four timeline
    // updates in lifecycle order.
    let (title, severity, status): (String, String, String) =
        sqlx::query_as("SELECT title, severity, status FROM incidents WHERE monitor_id = $1")
            .bind(api_monitor)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(title, "Acme API Health is down");
    assert_eq!(severity, "major");
    assert_eq!(status, "resolved");
    let update_statuses: Vec<String> = sqlx::query_scalar(
        "SELECT status FROM incident_updates WHERE incident_id = \
         (SELECT id FROM incidents WHERE monitor_id = $1) ORDER BY id",
    )
    .bind(api_monitor)
    .fetch_all(&pool)
    .await
    .unwrap();
    assert_eq!(
        update_statuses,
        vec![
            "investigating".to_string(),
            "identified".to_string(),
            "monitoring".to_string(),
            "resolved".to_string()
        ]
    );
    assert_eq!(count(&pool, "incidents").await, 1);
    assert_eq!(count(&pool, "incident_updates").await, 4);
}

#[tokio::test]
async fn seed_is_idempotent() {
    let _guard = LOCK.lock().await;
    let Some(pool) = setup().await else {
        return;
    };

    assert!(seed_demo_data(&pool, &config(true)).await.unwrap());
    assert!(!seed_demo_data(&pool, &config(true)).await.unwrap());

    assert_eq!(count(&pool, "organizations").await, 1);
    assert_eq!(count(&pool, "users").await, 1);
    assert_eq!(count(&pool, "memberships").await, 1);
    assert_eq!(count(&pool, "monitors").await, 3);
    assert_eq!(count(&pool, "check_results").await, 288);
    assert_eq!(count(&pool, "incidents").await, 1);
}

#[tokio::test]
async fn seed_skipped_when_organization_already_exists() {
    let _guard = LOCK.lock().await;
    let Some(pool) = setup().await else {
        return;
    };

    sqlx::query("INSERT INTO organizations (name, slug) VALUES ('Other Co', 'other-co')")
        .execute(&pool)
        .await
        .unwrap();

    assert!(!seed_demo_data(&pool, &config(true)).await.unwrap());
    assert_eq!(count(&pool, "organizations").await, 1);
    assert_eq!(count(&pool, "users").await, 0);
    assert_eq!(count(&pool, "monitors").await, 0);
    assert_eq!(count(&pool, "check_results").await, 0);
}

#[tokio::test]
async fn seed_skipped_in_production_like_environment() {
    let _guard = LOCK.lock().await;
    let Some(pool) = setup().await else {
        return;
    };

    let prod = Config {
        environment: "production".to_string(),
        seed_demo_data: true,
        ..Config::default()
    };
    assert!(!seed_demo_data(&pool, &prod).await.unwrap());
    assert_eq!(count(&pool, "organizations").await, 0);
    assert_eq!(count(&pool, "users").await, 0);
}

#[tokio::test]
async fn seed_skipped_when_flag_disabled() {
    let _guard = LOCK.lock().await;
    let Some(pool) = setup().await else {
        return;
    };

    assert!(!seed_demo_data(&pool, &config(false)).await.unwrap());
    assert_eq!(count(&pool, "organizations").await, 0);
    assert_eq!(count(&pool, "users").await, 0);
}

#[test]
fn demo_credentials_match_the_landing_page() {
    // The frontend "Demo Login" button (frontend/src/app/page.tsx)
    // posts these exact credentials; keep the constants in sync.
    assert_eq!(DEMO_EMAIL, "demo@pulsegrid.io");
    assert_eq!(DEMO_PASSWORD, "demo1234");
}
