//! Schema application for the `pulsegrid-rust migrate` subcommand.
//!
//! The server never runs DDL. Compose and `make up` run this once,
//! before any container starts, so startup `create_all`-style collisions
//! are impossible — the same safe order Alembic used until Phase 9a
//! froze it at head `0081`.
//!
//! The embedded `backend/migrations/` baseline is a squashed pg_dump of the
//! schema Alembic head `0081` produced (plan §5.1(a)). That creates two
//! database shapes the runner must handle:
//!
//! * **Fresh database** — no `alembic_version` table: apply the baseline
//!   with `Migrator::run`.
//! * **Alembic-built database at head `0081`** — every deployment from
//!   Phases 0–8c. The baseline's plain `CREATE TABLE` statements would
//!   fail against tables that already exist, so instead the runner
//!   *adopts* the database: `Migrator::skip` records the baseline in
//!   `_sqlx_migrations` with the migrator's own checksum without
//!   executing its DDL, then `run` applies anything newer (today:
//!   nothing). This is idempotent — a second run finds the baseline
//!   already recorded with a matching checksum and is a no-op.
//! * **Any other `alembic_version`** — a database behind head, or one
//!   built by some other chain. Refuse to guess: fail closed with a
//!   message telling the operator to run `alembic upgrade head` first
//!   (while `backend/` still ships) or drop and recreate the database.
//!   No partial state is left behind in this case.

use sqlx::PgPool;
use thiserror::Error;

/// The Alembic head the sqlx baseline was generated from. Databases at
/// exactly this revision (with the application schema present) are
/// adoptable; anything else is refused.
pub const ALEMBIC_HEAD: &str = "0081";

#[derive(Debug, Error)]
pub enum ApplyMigrationsError {
    #[error("sqlx migration failed: {0}")]
    Migration(#[from] sqlx::migrate::MigrateError),
    #[error("failed to probe the database state: {0}")]
    Query(#[from] sqlx::Error),
    #[error("database is not adoptable: {0}")]
    NotAdoptable(String),
    #[error("embedded sqlx migration set is empty")]
    EmptyMigrationSet,
}

/// Apply the embedded sqlx migrations to `pool`, adopting an
/// Alembic-built database at head [`ALEMBIC_HEAD`] instead of re-running
/// its DDL. Fails closed (no partial state) on any other Alembic
/// revision or on a database claiming the head without the application
/// schema.
pub async fn apply_migrations(pool: &PgPool) -> Result<(), ApplyMigrationsError> {
    let migrator = sqlx::migrate!("./migrations");

    let has_alembic_table: Option<String> =
        sqlx::query_scalar("SELECT to_regclass('public.alembic_version')::text")
            .fetch_one(pool)
            .await?;
    let Some(_) = has_alembic_table else {
        // No alembic_version table: a fresh database. Run the baseline.
        migrator.run(pool).await?;
        return Ok(());
    };

    // Alembic maintains exactly one row in `alembic_version`. Refuse
    // anything else: `LIMIT 1` alone would adopt on scan order when
    // the table somehow holds multiple (possibly conflicting) rows.
    let row_count: i64 = sqlx::query_scalar("SELECT COUNT(*) FROM alembic_version")
        .fetch_one(pool)
        .await?;
    if row_count != 1 {
        return Err(ApplyMigrationsError::NotAdoptable(format!(
            "alembic_version must contain exactly one revision row, found \
             {row_count}; run `alembic upgrade head` first or drop and \
             recreate the database"
        )));
    }
    let revision: String = sqlx::query_scalar("SELECT version_num FROM alembic_version")
        .fetch_one(pool)
        .await?;
    if revision != ALEMBIC_HEAD {
        return Err(ApplyMigrationsError::NotAdoptable(format!(
            "alembic_version is {revision}, not {ALEMBIC_HEAD}; run \
             `alembic upgrade head` first or drop and recreate the database"
        )));
    }
    // A database claiming the head must actually carry the application
    // schema; otherwise the baseline's `CREATE TABLE` statements would
    // only partially succeed. Refuse instead of adopting a phantom head.
    let organizations: Option<String> =
        sqlx::query_scalar("SELECT to_regclass('public.organizations')::text")
            .fetch_one(pool)
            .await?;
    if organizations.is_none() {
        return Err(ApplyMigrationsError::NotAdoptable(format!(
            "alembic_version claims {ALEMBIC_HEAD} but the organizations \
             table is missing; drop and recreate the database"
        )));
    }

    // Adopt: record every migration up to and including the baseline in
    // _sqlx_migrations without executing its DDL, then run normally so
    // any future migration applies on top. The baseline is the first
    // embedded migration; read its version rather than hardcoding it.
    let first_version = migrator
        .iter()
        .next()
        .ok_or(ApplyMigrationsError::EmptyMigrationSet)?
        .version;
    migrator.skip(pool, Some(first_version)).await?;
    migrator.run(pool).await?;
    Ok(())
}
