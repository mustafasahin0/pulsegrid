//! Integration tests for `pulsegrid_rust::core::migrations::apply_migrations`
//! — the `pulsegrid-rust migrate` entry point.
//!
//! Phase 9a froze Alembic at head `0081` and squashed its schema into a
//! single sqlx baseline. Existing deployments already run on
//! Alembic-built databases, so the runner must *adopt* a database at
//! head `0081` (record the baseline in `_sqlx_migrations` without
//! re-running its `CREATE TABLE` DDL) instead of failing, must apply
//! the baseline normally to a fresh database, and must fail closed on
//! any other Alembic revision.
//!
//! Postgres-gated: tests no-op unless `TEST_DATABASE_URL` is set, and
//! each test gets a freshly dropped-and-recreated database so parallel
//! runs cannot interfere.

use pulsegrid_rust::core::migrations::{apply_migrations, ALEMBIC_HEAD};
use sqlx::PgPool;

/// A fresh, empty database per test: drop and recreate so leftover
/// state from a previous run cannot leak between tests.
async fn fresh_pool(suffix: &str) -> Option<PgPool> {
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
    let db_name = format!("pulsegrid_test_{safe}_{suffix}");
    let admin = PgPool::connect(&format!("{head}/postgres{query}"))
        .await
        .ok()?;
    sqlx::query(sqlx::AssertSqlSafe(format!(
        "DROP DATABASE IF EXISTS \"{db_name}\" WITH (FORCE)"
    )))
    .execute(&admin)
    .await
    .ok()?;
    sqlx::query(sqlx::AssertSqlSafe(format!(
        "CREATE DATABASE \"{db_name}\""
    )))
    .execute(&admin)
    .await
    .ok()?;
    drop(admin);
    PgPool::connect(&format!("{head}/{db_name}{query}"))
        .await
        .ok()
}

async fn regclass_exists(pool: &PgPool, name: &str) -> bool {
    sqlx::query_scalar::<_, Option<String>>("SELECT to_regclass($1)::text")
        .bind(format!("public.{name}"))
        .fetch_one(pool)
        .await
        .map(|v| v.is_some())
        .unwrap_or(false)
}

async fn applied_migrations(pool: &PgPool) -> Vec<(i64, bool)> {
    sqlx::query_as("SELECT version, success FROM _sqlx_migrations ORDER BY version")
        .fetch_all(pool)
        .await
        .unwrap_or_default()
}

#[tokio::test]
async fn fresh_database_applies_baseline_and_is_idempotent() {
    let Some(pool) = fresh_pool("fresh_baseline").await else {
        return;
    };
    apply_migrations(&pool)
        .await
        .expect("fresh database migrates");

    assert!(
        regclass_exists(&pool, "organizations").await,
        "baseline must create the application schema"
    );
    let applied = applied_migrations(&pool).await;
    assert_eq!(
        applied.len(),
        7,
        "baseline plus the AI settings/usage, copilot, anomaly-explanation, suppression-dedup, M5 and M6 migrations"
    );
    assert!(
        regclass_exists(&pool, "ai_settings").await,
        "AI migration must create ai_settings"
    );
    assert!(
        regclass_exists(&pool, "ai_runs").await,
        "AI migration must create ai_runs"
    );
    assert!(applied[0].1, "baseline must be recorded as successful");

    // Re-running must be a no-op, not an error.
    apply_migrations(&pool)
        .await
        .expect("re-running migrations on a migrated database succeeds");
    assert_eq!(
        applied_migrations(&pool).await.len(),
        7,
        "second run must not record a duplicate migration"
    );
    assert!(
        regclass_exists(&pool, "copilot_commands").await,
        "copilot migration must create copilot_commands"
    );
    assert!(
        regclass_exists(&pool, "status_update_drafts").await
            && regclass_exists(&pool, "briefings").await,
        "M5 migration must create status_update_drafts and briefings"
    );
    assert!(
        regclass_exists(&pool, "ai_config_diffs").await
            && regclass_exists(&pool, "ai_cluster_proposals").await,
        "M6 migration must create ai_config_diffs and ai_cluster_proposals"
    );
    let explanation_columns: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM information_schema.columns \
         WHERE table_name = 'anomaly_events' AND column_name = 'explanation'",
    )
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(
        explanation_columns, 1,
        "anomaly-explanation migration must add the explanation column"
    );
}

#[tokio::test]
async fn alembic_head_database_is_adopted_without_running_ddl() {
    let Some(pool) = fresh_pool("adopt_head").await else {
        return;
    };
    // Simulate an Alembic-built database at head 0081: the real
    // `alembic_version` marker plus an application table whose shape
    // deliberately differs from the baseline's (a sentinel column).
    // If the runner re-ran the baseline DDL, `CREATE TABLE organizations`
    // would either fail outright or the sentinel shape/data would change.
    sqlx::query("CREATE TABLE alembic_version (version_num VARCHAR(32) PRIMARY KEY)")
        .execute(&pool)
        .await
        .unwrap();
    sqlx::query("INSERT INTO alembic_version VALUES ($1)")
        .bind(ALEMBIC_HEAD)
        .execute(&pool)
        .await
        .unwrap();
    sqlx::query(
        "CREATE TABLE organizations (
             id SERIAL PRIMARY KEY,
             sentinel TEXT NOT NULL
         )",
    )
    .execute(&pool)
    .await
    .unwrap();
    sqlx::query("INSERT INTO organizations (sentinel) VALUES ('pre-9a-row')")
        .execute(&pool)
        .await
        .unwrap();
    // Sentinel `users` too: post-baseline migrations FK into it, but
    // its shape must likewise survive adoption untouched.
    sqlx::query("CREATE TABLE users (id SERIAL PRIMARY KEY)")
        .execute(&pool)
        .await
        .unwrap();
    // Minimal baseline tables the anomaly-explanation migration
    // ALTERs in place; a real Alembic-head database has all of them.
    sqlx::query(
        "CREATE TABLE anomaly_events (id SERIAL PRIMARY KEY, org_id INTEGER, monitor_id INTEGER, detected_at TIMESTAMPTZ)",
    )
    .execute(&pool)
    .await
    .unwrap();
    sqlx::query(
        "CREATE TABLE agent_investigations (id SERIAL PRIMARY KEY, incident_id INTEGER NOT NULL)",
    )
    .execute(&pool)
    .await
    .unwrap();
    sqlx::query(
        "CREATE TABLE agent_proposed_actions (id SERIAL PRIMARY KEY, org_id INTEGER, action_type VARCHAR(64), status VARCHAR(20))",
    )
    .execute(&pool)
    .await
    .unwrap();
    // Minimal baseline tables the M5 migration FKs into / ALTERs in
    // place; a real Alembic-head database has all of them.
    sqlx::query("CREATE TABLE incidents (id SERIAL PRIMARY KEY)")
        .execute(&pool)
        .await
        .unwrap();
    sqlx::query(
        "CREATE TABLE report_runs (id SERIAL PRIMARY KEY, report_id INTEGER NOT NULL, \
         period_start TIMESTAMPTZ NOT NULL, period_end TIMESTAMPTZ NOT NULL, \
         summary_json TEXT NOT NULL DEFAULT '{}', status VARCHAR(20) NOT NULL DEFAULT 'completed', \
         created_at TIMESTAMPTZ NOT NULL DEFAULT now())",
    )
    .execute(&pool)
    .await
    .unwrap();

    apply_migrations(&pool)
        .await
        .expect("database at Alembic head must be adopted");

    // The baseline is recorded as applied, without its DDL running.
    let applied = applied_migrations(&pool).await;
    assert_eq!(
        applied.len(),
        7,
        "adoption records the baseline once and runs newer migrations"
    );
    assert!(applied[0].1, "adopted baseline must be recorded successful");

    // Sentinel data and shape are untouched.
    let sentinel: String = sqlx::query_scalar("SELECT sentinel FROM organizations")
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(sentinel, "pre-9a-row");
    let column_count: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM information_schema.columns WHERE table_name = 'organizations'",
    )
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(column_count, 2, "baseline DDL must not have run");

    // Adoption is idempotent.
    apply_migrations(&pool)
        .await
        .expect("re-running adoption must succeed");
    assert_eq!(applied_migrations(&pool).await.len(), 7);
}

#[tokio::test]
async fn alembic_revision_behind_head_is_refused_without_side_effects() {
    let Some(pool) = fresh_pool("refuse_behind").await else {
        return;
    };
    sqlx::query("CREATE TABLE alembic_version (version_num VARCHAR(32) PRIMARY KEY)")
        .execute(&pool)
        .await
        .unwrap();
    sqlx::query("INSERT INTO alembic_version VALUES ('0079')")
        .execute(&pool)
        .await
        .unwrap();

    let error = apply_migrations(&pool)
        .await
        .expect_err("revision behind head must be refused");
    assert!(
        error.to_string().contains("0079"),
        "error must name the offending revision: {error}"
    );

    // Fail-closed: no bookkeeping table, no baseline applied.
    assert!(
        !regclass_exists(&pool, "_sqlx_migrations").await,
        "a refused database must not gain _sqlx_migrations"
    );
}

#[tokio::test]
async fn multi_row_alembic_version_is_refused_regardless_of_scan_order() {
    let Some(pool) = fresh_pool("refuse_multi_row").await else {
        return;
    };
    // Two rows, one at the head and one behind it: a `LIMIT 1` probe
    // would adopt or refuse depending on scan order. Alembic maintains
    // exactly one row, so an ambiguous table must always be refused.
    sqlx::query("CREATE TABLE alembic_version (version_num VARCHAR(32) PRIMARY KEY)")
        .execute(&pool)
        .await
        .unwrap();
    sqlx::query("INSERT INTO alembic_version VALUES ($1), ($2)")
        .bind(ALEMBIC_HEAD)
        .bind("0079")
        .execute(&pool)
        .await
        .unwrap();
    sqlx::query(
        "CREATE TABLE organizations (
             id SERIAL PRIMARY KEY,
             sentinel TEXT NOT NULL
         )",
    )
    .execute(&pool)
    .await
    .unwrap();

    let error = apply_migrations(&pool)
        .await
        .expect_err("multi-row alembic_version must be refused");
    assert!(
        error.to_string().contains("exactly one"),
        "error must state the single-row requirement: {error}"
    );
    assert!(!regclass_exists(&pool, "_sqlx_migrations").await);
}

#[tokio::test]
async fn empty_alembic_version_is_refused() {
    let Some(pool) = fresh_pool("refuse_empty").await else {
        return;
    };
    sqlx::query("CREATE TABLE alembic_version (version_num VARCHAR(32) PRIMARY KEY)")
        .execute(&pool)
        .await
        .unwrap();

    let error = apply_migrations(&pool)
        .await
        .expect_err("empty alembic_version must be refused");
    assert!(
        error.to_string().contains("exactly one"),
        "error must state the single-row requirement: {error}"
    );
    assert!(!regclass_exists(&pool, "_sqlx_migrations").await);
}

#[tokio::test]
async fn alembic_head_without_application_schema_is_refused() {
    let Some(pool) = fresh_pool("refuse_phantom_head").await else {
        return;
    };
    // Claims the head but has no application tables: adopting it would
    // leave the baseline half-applied, so the runner must refuse.
    sqlx::query("CREATE TABLE alembic_version (version_num VARCHAR(32) PRIMARY KEY)")
        .execute(&pool)
        .await
        .unwrap();
    sqlx::query("INSERT INTO alembic_version VALUES ($1)")
        .bind(ALEMBIC_HEAD)
        .execute(&pool)
        .await
        .unwrap();

    let error = apply_migrations(&pool)
        .await
        .expect_err("phantom head must be refused");
    assert!(
        error.to_string().contains("organizations"),
        "error must name the missing table: {error}"
    );
    assert!(!regclass_exists(&pool, "_sqlx_migrations").await);
}
