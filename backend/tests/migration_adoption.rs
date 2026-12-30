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
        18,
        "baseline plus the AI settings/usage, copilot, anomaly-explanation, suppression-dedup, M5, M6, agentic-autonomy, copilot edit/delete, copilot authoring, copilot escalation-policy, copilot routing-rule, copilot service-discovery, copilot revision-restore, agent remediation-intents and copilot oncall-schedule, copilot certificate-kinds and copilot monitor-dependency-kinds migrations"
    );
    assert!(
        regclass_exists(&pool, "ai_settings").await,
        "AI migration must create ai_settings"
    );
    assert!(
        regclass_exists(&pool, "ai_runs").await,
        "AI migration must create ai_runs"
    );
    assert!(
        regclass_exists(&pool, "remediation_fire_intents").await,
        "remediation-intents migration must create remediation_fire_intents"
    );
    assert!(applied[0].1, "baseline must be recorded as successful");

    // Re-running must be a no-op, not an error.
    apply_migrations(&pool)
        .await
        .expect("re-running migrations on a migrated database succeeds");
    assert_eq!(
        applied_migrations(&pool).await.len(),
        18,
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
    // Agentic autonomy migration: execution_source column, frozen
    // autonomy CHECK, widened copilot kind/status CHECKs.
    let execution_source_columns: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM information_schema.columns \
         WHERE table_name = 'agent_proposed_actions' AND column_name = 'execution_source'",
    )
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(
        execution_source_columns, 1,
        "autonomy migration must add execution_source"
    );
    let autonomy_check: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM pg_constraint \
         WHERE conrelid = 'public.ai_settings'::regclass AND conname = 'ai_settings_autonomy_check' \
           AND pg_get_constraintdef(oid) LIKE '%full_auto%'",
    )
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(
        autonomy_check, 1,
        "autonomy column must be frozen to 'full_auto'"
    );
    let copilot_kind_check: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM pg_constraint \
         WHERE conrelid = 'public.copilot_commands'::regclass AND conname = 'copilot_commands_kind_check' \
           AND pg_get_constraintdef(oid) LIKE '%heartbeat%' AND pg_get_constraintdef(oid) LIKE '%silence%'",
    )
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(
        copilot_kind_check, 1,
        "copilot kind CHECK must admit the new intents"
    );
    let copilot_status_check: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM pg_constraint \
         WHERE conrelid = 'public.copilot_commands'::regclass AND conname = 'copilot_commands_status_check' \
           AND pg_get_constraintdef(oid) LIKE '%executed%'",
    )
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(
        copilot_status_check, 1,
        "copilot status CHECK must admit 'executed'"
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
        18,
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
    assert_eq!(applied_migrations(&pool).await.len(), 18);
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

#[tokio::test]
async fn agentic_autonomy_migration_enforces_frozen_autonomy_and_new_intents() {
    let Some(pool) = fresh_pool("agentic_autonomy").await else {
        return;
    };
    apply_migrations(&pool)
        .await
        .expect("fresh database migrates");

    let org_id: i32 = sqlx::query_scalar(
        "INSERT INTO organizations (name, slug) VALUES ('Autonomy Org', 'autonomy-org') RETURNING id",
    )
    .fetch_one(&pool)
    .await
    .unwrap();

    // Default autonomy is the frozen value; legacy tiers are rejected.
    let autonomy: String =
        sqlx::query_scalar("INSERT INTO ai_settings (org_id) VALUES ($1) RETURNING autonomy")
            .bind(org_id)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(autonomy, "full_auto");
    let legacy = sqlx::query("UPDATE ai_settings SET autonomy = 'low_risk_auto' WHERE org_id = $1")
        .bind(org_id)
        .execute(&pool)
        .await;
    assert!(legacy.is_err(), "frozen CHECK must reject legacy tiers");

    // execution_source defaults to 'human' and accepts only human/agent.
    let incident_id: i32 = sqlx::query_scalar(
        "INSERT INTO incidents (org_id, title) VALUES ($1, 'Test incident') RETURNING id",
    )
    .bind(org_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    let investigation_id: i32 = sqlx::query_scalar(
        "INSERT INTO agent_investigations (org_id, incident_id) VALUES ($1, $2) RETURNING id",
    )
    .bind(org_id)
    .bind(incident_id)
    .bind(org_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    let source: String = sqlx::query_scalar(
        "INSERT INTO agent_proposed_actions (org_id, action_type, title, status, investigation_id) \
         VALUES ($1, 'acknowledge_incident', 'Acknowledge', 'pending', $2) RETURNING execution_source",
    )
    .bind(org_id)
    .bind(investigation_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(source, "human");

    // New copilot intents and the executed terminal status are storable.
    sqlx::query(
        "INSERT INTO copilot_commands (org_id, kind, prompt, draft, status, expires_at) \
         VALUES ($1, 'heartbeat', 'ping', '{}'::jsonb, 'executed', now() + interval '24 hours')",
    )
    .bind(org_id)
    .execute(&pool)
    .await
    .expect("heartbeat/executed copilot row must be accepted");
    let bad_status = sqlx::query(
        "INSERT INTO copilot_commands (org_id, kind, prompt, draft, status, expires_at) \
         VALUES ($1, 'search', 'q', '{}'::jsonb, 'pending', now() + interval '1 hour')",
    )
    .bind(org_id)
    .execute(&pool)
    .await;
    assert!(
        bad_status.is_err(),
        "unknown copilot status must be rejected"
    );

    // Edit/delete copilot intents (20260109000000) are storable too; a kind
    // outside the 12-value CHECK is still rejected.
    for kind in [
        "update_monitor",
        "delete_monitor",
        "update_heartbeat",
        "delete_heartbeat",
        "patch_maintenance",
        "delete_maintenance",
        // Authoring copilot intents (20260110000000) widen the CHECK
        // to 16 values.
        "create_runbook",
        "create_slo",
        "create_sla_policy",
        "post_incident_comment",
        // Escalation-policy (20260111000000) and routing-rule
        // (20260112000000) intents widen the CHECK to 20 values.
        "create_escalation_policy",
        "update_escalation_policy",
        "create_routing_rule",
        "update_routing_rule",
        // Service-discovery intents (20260113000000) widen the CHECK
        // to 22 values.
        "create_service",
        "update_service",
        // Revision-restore intent (20260114000000) widens the CHECK
        // to 23 values.
        "restore_monitor_revision",
    ] {
        sqlx::query(
            "INSERT INTO copilot_commands (org_id, kind, prompt, draft, status, expires_at) \
             VALUES ($1, $2, 'q', '{}'::jsonb, 'draft', now() + interval '1 hour')",
        )
        .bind(org_id)
        .bind(kind)
        .execute(&pool)
        .await
        .unwrap_or_else(|e| panic!("{kind} copilot row must be accepted: {e}"));
    }
    let bad_kind = sqlx::query(
        "INSERT INTO copilot_commands (org_id, kind, prompt, draft, status, expires_at) \
         VALUES ($1, 'obliterate_monitor', 'q', '{}'::jsonb, 'draft', now() + interval '1 hour')",
    )
    .bind(org_id)
    .execute(&pool)
    .await;
    assert!(bad_kind.is_err(), "unknown copilot kind must be rejected");
}
