//! Port of `backend/app/core/retention.py`: the purge job (Phase 7b).
//!
//! Spec-driven purge of expired rows, mirroring Python exactly:
//! - The 14 `TABLE_SPECS` in Python order, safety predicates baked into
//!   the candidate SQL.
//! - Per-field fail-closed window resolution: an invalid stored window
//!   skips only its own table (never crashes the pass).
//! - Generic batch loop `min(batch_size, remaining)` under a per-org
//!   cap, one transaction per table.
//! - `check_results` special: SLO-window clamp (`min` with
//!   `now - max(window_days)`) plus the unresolved-incident evidence
//!   guard.
//! - `purge_all` fairness ordering: settings rows `NULLS FIRST`, then
//!   oldest `last_purged_at`, then `org_id`; orgs without a settings
//!   row appended sorted. After a real run with deletions, one
//!   `retention.purge` audit row (counts only) and the `last_purged_at`
//!   stamp are committed together — after the audit-log purge, so the
//!   audit row survives its own run.
//!
//! Throttling is handled by `sweeps::SweepThrottles` in `sweeps.rs`
//! (process-local, stamped only on success), matching `run_cycle`.

use chrono::{DateTime, Duration, Utc};
use serde_json::{json, Map, Value};
use sqlx::{PgPool, Row};
use std::collections::HashMap;
use tracing::{info, warn};

use crate::config::Config;
use crate::core::retention::{RetentionGlobals, StoredRetention, WINDOWS};

/// One purgeable table. `candidate_sql` returns ids ordered by
/// `(ts, id)` and binds `$1` = org_id, `$2` = cutoff; the caller appends
/// `LIMIT $3` for batched deletes.
struct TableSpec {
    key: &'static str,
    table: &'static str,
    window_field: &'static str,
    candidate_sql: &'static str,
    /// Delete investigation children before deleting parent rows.
    pre_delete_investigations: bool,
    /// `check_results` gets the SLO-clamp / incident-evidence purge.
    special: bool,
}

const TABLE_SPECS: &[TableSpec] = &[
    TableSpec {
        key: "check_results",
        table: "check_results",
        window_field: "check_results_days",
        candidate_sql: "",
        pre_delete_investigations: false,
        special: true,
    },
    TableSpec {
        key: "synthetic_runs",
        table: "synthetic_runs",
        window_field: "synthetic_runs_days",
        candidate_sql: "SELECT sr.id FROM synthetic_runs sr \
            JOIN synthetic_workflows sw ON sr.workflow_id = sw.id \
            WHERE sw.org_id = $1 AND sr.ran_at < $2 ORDER BY sr.ran_at, sr.id",
        pre_delete_investigations: false,
        special: false,
    },
    TableSpec {
        key: "webhook_deliveries",
        table: "webhook_deliveries",
        window_field: "webhook_deliveries_days",
        candidate_sql: "SELECT wd.id FROM webhook_deliveries wd \
            JOIN webhook_endpoints we ON wd.endpoint_id = we.id \
            WHERE we.org_id = $1 AND wd.delivered_at < $2 \
            AND status NOT IN ('retry_scheduled', 'queued', 'pending') AND next_attempt_at IS NULL \
            ORDER BY wd.delivered_at, wd.id",
        pre_delete_investigations: false,
        special: false,
    },
    TableSpec {
        key: "notification_deliveries",
        table: "notification_deliveries",
        window_field: "notification_deliveries_days",
        candidate_sql: "SELECT id FROM notification_deliveries \
            WHERE org_id = $1 AND created_at < $2 \
            AND status NOT IN ('retry_scheduled', 'queued', 'pending') AND next_attempt_at IS NULL \
            ORDER BY created_at, id",
        pre_delete_investigations: false,
        special: false,
    },
    TableSpec {
        key: "subscriber_notifications",
        table: "subscriber_notifications",
        window_field: "subscriber_notifications_days",
        candidate_sql: "SELECT sn.id FROM subscriber_notifications sn \
            JOIN status_subscribers ss ON sn.subscriber_id = ss.id \
            WHERE ss.org_id = $1 AND sn.created_at < $2 \
            AND status NOT IN ('retry_scheduled', 'queued', 'pending') AND next_attempt_at IS NULL \
            ORDER BY sn.created_at, sn.id",
        pre_delete_investigations: false,
        special: false,
    },
    TableSpec {
        key: "anomaly_events",
        table: "anomaly_events",
        window_field: "anomaly_events_days",
        candidate_sql: "SELECT id FROM anomaly_events \
            WHERE org_id = $1 AND detected_at < $2 AND status <> 'open' ORDER BY detected_at, id",
        pre_delete_investigations: false,
        special: false,
    },
    TableSpec {
        key: "audit_logs",
        table: "audit_logs",
        window_field: "audit_logs_days",
        candidate_sql: "SELECT id FROM audit_logs \
            WHERE org_id = $1 AND created_at < $2 ORDER BY created_at, id",
        pre_delete_investigations: false,
        special: false,
    },
    TableSpec {
        key: "report_runs",
        table: "report_runs",
        window_field: "report_runs_days",
        candidate_sql: "SELECT rr.id FROM report_runs rr \
            JOIN scheduled_reports sr ON rr.report_id = sr.id \
            WHERE sr.org_id = $1 AND rr.created_at < $2 AND rr.period_end < $2 \
            ORDER BY rr.created_at, rr.id",
        pre_delete_investigations: false,
        special: false,
    },
    TableSpec {
        key: "inbound_events",
        table: "inbound_events",
        window_field: "inbound_events_days",
        candidate_sql: "SELECT id FROM inbound_events \
            WHERE org_id = $1 AND received_at < $2 ORDER BY received_at, id",
        pre_delete_investigations: false,
        special: false,
    },
    TableSpec {
        key: "external_dependency_events",
        table: "external_dependency_events",
        window_field: "external_dependency_events_days",
        candidate_sql: "SELECT ede.id FROM external_dependency_events ede \
            JOIN external_dependencies ed ON ede.dependency_id = ed.id \
            WHERE ed.org_id = $1 AND ede.recorded_at < $2 ORDER BY ede.recorded_at, ede.id",
        pre_delete_investigations: false,
        special: false,
    },
    TableSpec {
        key: "remediation_runs",
        table: "remediation_runs",
        window_field: "remediation_runs_days",
        candidate_sql: "SELECT mr.id FROM remediation_runs mr \
            JOIN remediation_actions ma ON mr.action_id = ma.id \
            WHERE ma.org_id = $1 AND mr.created_at < $2 AND mr.status <> 'pending' \
            ORDER BY mr.created_at, mr.id",
        pre_delete_investigations: false,
        special: false,
    },
    TableSpec {
        key: "agent_investigations",
        table: "agent_investigations",
        window_field: "agent_investigations_days",
        candidate_sql: "SELECT id FROM agent_investigations \
            WHERE org_id = $1 AND started_at < $2 AND status <> 'running' ORDER BY started_at, id",
        pre_delete_investigations: true,
        special: false,
    },
    TableSpec {
        key: "monitor_revisions",
        table: "monitor_revisions",
        window_field: "monitor_revisions_days",
        candidate_sql: "SELECT id FROM monitor_revisions \
            WHERE org_id = $1 AND created_at < $2 ORDER BY created_at, id",
        pre_delete_investigations: false,
        special: false,
    },
    TableSpec {
        key: "browser_runs",
        table: "browser_runs",
        window_field: "browser_runs_days",
        candidate_sql: "SELECT id FROM browser_runs \
            WHERE org_id = $1 AND ran_at < $2 ORDER BY ran_at, id",
        pre_delete_investigations: false,
        special: false,
    },
];

/// Stored retention settings row (per-org window columns only; the
/// `last_purged_at` ordering is done in SQL).
#[derive(Debug, Clone, Copy, Default)]
struct StoredRow {
    stored: StoredRetention,
}

impl StoredRow {
    fn from_row(row: &sqlx::postgres::PgRow) -> Self {
        Self {
            stored: StoredRetention {
                check_results_days: row.get("check_results_days"),
                synthetic_runs_days: row.get("synthetic_runs_days"),
                webhook_deliveries_days: row.get("webhook_deliveries_days"),
                notification_deliveries_days: row.get("notification_deliveries_days"),
                subscriber_notifications_days: row.get("subscriber_notifications_days"),
                anomaly_events_days: row.get("anomaly_events_days"),
                audit_logs_days: row.get("audit_logs_days"),
                report_runs_days: row.get("report_runs_days"),
                inbound_events_days: row.get("inbound_events_days"),
                external_dependency_events_days: row.get("external_dependency_events_days"),
                remediation_runs_days: row.get("remediation_runs_days"),
                agent_investigations_days: row.get("agent_investigations_days"),
                monitor_revisions_days: row.get("monitor_revisions_days"),
            },
        }
    }
}

/// Stored value when set, else the global default — validated against
/// the window bounds. `None` means fail closed for that field only.
fn resolve_days(
    field: &str,
    stored: Option<&StoredRetention>,
    globals: &RetentionGlobals,
) -> Option<i32> {
    if field == "browser_runs_days" {
        // Global-only window: no per-org column exists.
        return Some(globals.browser_runs_days);
    }
    let window = WINDOWS.iter().find(|w| w.field == field)?;
    let value = stored
        .and_then(|s| s.value_for(field))
        .or_else(|| globals.value_for(field))?;
    if (window.min..=window.max).contains(&value) {
        Some(value)
    } else {
        None
    }
}

struct PurgeParams<'a> {
    pool: &'a PgPool,
    org_id: i32,
    now: DateTime<Utc>,
    days: i32,
    dry_run: bool,
    batch_size: i64,
    cap: i64,
}

async fn purge_generic(params: &PurgeParams<'_>, spec: &TableSpec) -> Result<i64, sqlx::Error> {
    let PurgeParams {
        pool,
        org_id,
        now,
        days,
        dry_run,
        batch_size,
        cap,
    } = *params;
    let cutoff = now - Duration::days(i64::from(days));
    if dry_run {
        let row = sqlx::query(sqlx::AssertSqlSafe(format!(
            "SELECT COUNT(*) AS count FROM ({})",
            spec.candidate_sql
        )))
        .bind(org_id)
        .bind(cutoff)
        .fetch_one(pool)
        .await?;
        return Ok(row.get::<i64, _>("count"));
    }
    let mut tx = pool.begin().await?;
    let mut deleted: i64 = 0;
    while deleted < cap {
        let batch = batch_size.min(cap - deleted);
        let rows = sqlx::query(sqlx::AssertSqlSafe(format!(
            "{} LIMIT $3",
            spec.candidate_sql
        )))
        .bind(org_id)
        .bind(cutoff)
        .bind(batch)
        .fetch_all(&mut *tx)
        .await?;
        let ids: Vec<i32> = rows.iter().map(|r| r.get::<i32, _>("id")).collect();
        if ids.is_empty() {
            break;
        }
        if spec.pre_delete_investigations {
            sqlx::query("DELETE FROM agent_investigation_steps WHERE investigation_id = ANY($1)")
                .bind(&ids)
                .execute(&mut *tx)
                .await?;
            sqlx::query("DELETE FROM agent_proposed_actions WHERE investigation_id = ANY($1)")
                .bind(&ids)
                .execute(&mut *tx)
                .await?;
        }
        sqlx::query(sqlx::AssertSqlSafe(format!(
            "DELETE FROM {} WHERE id = ANY($1)",
            spec.table
        )))
        .bind(&ids)
        .execute(&mut *tx)
        .await?;
        deleted += ids.len() as i64;
        if (ids.len() as i64) < batch {
            break;
        }
    }
    tx.commit().await?;
    Ok(deleted)
}

const CHECK_RESULTS_CANDIDATE: &str = "SELECT id FROM check_results \
    WHERE monitor_id = ANY($1) AND checked_at < $2 \
    AND NOT EXISTS (SELECT 1 FROM incidents \
        WHERE incidents.monitor_id = check_results.monitor_id \
        AND incidents.status <> 'resolved' \
        AND incidents.started_at <= check_results.checked_at) \
    ORDER BY checked_at, id";

async fn purge_check_results(params: &PurgeParams<'_>) -> Result<i64, sqlx::Error> {
    let PurgeParams {
        pool,
        org_id,
        now,
        days,
        dry_run,
        batch_size,
        cap,
    } = *params;
    let retention_cutoff = now - Duration::days(i64::from(days));
    let slo_rows = sqlx::query(
        "SELECT slo.monitor_id AS monitor_id, MAX(slo.window_days) AS window_days \
         FROM slo_targets slo JOIN monitors m ON slo.monitor_id = m.id \
         WHERE m.org_id = $1 GROUP BY slo.monitor_id",
    )
    .bind(org_id)
    .fetch_all(pool)
    .await?;
    let slo_windows: HashMap<i32, i32> = slo_rows
        .iter()
        .map(|r| {
            (
                r.get::<i32, _>("monitor_id"),
                r.get::<i32, _>("window_days"),
            )
        })
        .collect();
    let monitor_rows = sqlx::query("SELECT id FROM monitors WHERE org_id = $1")
        .bind(org_id)
        .fetch_all(pool)
        .await?;
    // Group monitor ids by their effective cutoff, preserving first-seen
    // order (Python builds the same grouping from the monitor query).
    let mut groups: Vec<(DateTime<Utc>, Vec<i32>)> = Vec::new();
    for row in &monitor_rows {
        let monitor_id: i32 = row.get("id");
        let mut cutoff = retention_cutoff;
        if let Some(window_days) = slo_windows.get(&monitor_id) {
            cutoff = cutoff.min(now - Duration::days(i64::from(*window_days)));
        }
        match groups.iter_mut().find(|(existing, _)| *existing == cutoff) {
            Some((_, ids)) => ids.push(monitor_id),
            None => groups.push((cutoff, vec![monitor_id])),
        }
    }
    let mut total: i64 = 0;
    if dry_run {
        for (cutoff, group_ids) in &groups {
            let row = sqlx::query(sqlx::AssertSqlSafe(format!(
                "SELECT COUNT(*) AS count FROM ({CHECK_RESULTS_CANDIDATE})"
            )))
            .bind(group_ids)
            .bind(*cutoff)
            .fetch_one(pool)
            .await?;
            total += row.get::<i64, _>("count");
        }
        return Ok(total);
    }
    let mut tx = pool.begin().await?;
    for (cutoff, group_ids) in &groups {
        while total < cap {
            let batch = batch_size.min(cap - total);
            let rows = sqlx::query(sqlx::AssertSqlSafe(format!(
                "{CHECK_RESULTS_CANDIDATE} LIMIT $3"
            )))
            .bind(group_ids)
            .bind(*cutoff)
            .bind(batch)
            .fetch_all(&mut *tx)
            .await?;
            let ids: Vec<i32> = rows.iter().map(|r| r.get::<i32, _>("id")).collect();
            if ids.is_empty() {
                break;
            }
            sqlx::query("DELETE FROM check_results WHERE id = ANY($1)")
                .bind(&ids)
                .execute(&mut *tx)
                .await?;
            total += ids.len() as i64;
            if (ids.len() as i64) < batch {
                break;
            }
        }
    }
    tx.commit().await?;
    Ok(total)
}

/// Purge one org's expired rows table by table; commit per table. A bad
/// stored window or a DB error for one table rolls back and the
/// remaining tables still purge — never raises out of the pass.
/// Returns per-table deleted (or, in dry-run, counted) rows in
/// `TABLE_SPECS` order.
async fn purge_org(
    pool: &PgPool,
    config: &Config,
    org_id: i32,
    stored: Option<&StoredRetention>,
    now: DateTime<Utc>,
    dry_run: bool,
) -> Vec<(&'static str, i64)> {
    let globals = RetentionGlobals::from_config(config);
    let batch_size = config.retention_batch_size;
    let cap = config.retention_max_rows_per_org_per_run;
    let mut results = Vec::with_capacity(TABLE_SPECS.len());
    for spec in TABLE_SPECS {
        let Some(days) = resolve_days(spec.window_field, stored, &globals) else {
            warn!(
                org_id,
                table = spec.key,
                "retention: skipping invalid window"
            );
            results.push((spec.key, 0));
            continue;
        };
        let params = PurgeParams {
            pool,
            org_id,
            now,
            days,
            dry_run,
            batch_size,
            cap,
        };
        let purged = if spec.special {
            purge_check_results(&params).await
        } else {
            purge_generic(&params, spec).await
        };
        match purged {
            Ok(count) => results.push((spec.key, count)),
            Err(err) => {
                warn!(%err, org_id, table = spec.key, "retention purge failed for table");
                results.push((spec.key, 0));
            }
        }
    }
    results
}

async fn stamp_and_audit(
    pool: &PgPool,
    org_id: i32,
    has_settings_row: bool,
    results: &[(&'static str, i64)],
    now: DateTime<Utc>,
) {
    let mut metadata = Map::new();
    for (key, count) in results {
        if *count != 0 {
            metadata.insert((*key).to_string(), json!(*count));
        }
    }
    let metadata_json = Value::Object(metadata).to_string();
    let mut tx = match pool.begin().await {
        Ok(tx) => tx,
        Err(err) => {
            warn!(%err, org_id, "retention: failed to stamp/audit purge");
            return;
        }
    };
    if let Err(err) = sqlx::query(
        "INSERT INTO audit_logs \
         (org_id, actor_user_id, action, resource_type, resource_id, metadata_json, ip_address) \
         VALUES ($1, NULL, 'retention.purge', 'org_retention_settings', $2, $3, NULL)",
    )
    .bind(org_id)
    .bind(org_id.to_string())
    .bind(&metadata_json)
    .execute(&mut *tx)
    .await
    {
        warn!(%err, org_id, "retention: failed to stamp/audit purge");
        return;
    }
    if has_settings_row {
        if let Err(err) =
            sqlx::query("UPDATE org_retention_settings SET last_purged_at = $2 WHERE org_id = $1")
                .bind(org_id)
                .bind(now)
                .execute(&mut *tx)
                .await
        {
            warn!(%err, org_id, "retention: failed to stamp/audit purge");
            return;
        }
    }
    if let Err(err) = tx.commit().await {
        warn!(%err, org_id, "retention: failed to stamp/audit purge");
    }
}

/// Purge every org, least-recently-purged first. Returns the total
/// deleted (or counted, in dry-run) rows. Never fails a cycle:
/// per-org errors are logged and skipped.
pub async fn purge_all(pool: &PgPool, config: &Config, now: DateTime<Utc>) -> usize {
    if !config.retention_enabled {
        return 0;
    }
    let dry_run = config.retention_dry_run;
    let org_rows = match sqlx::query("SELECT id FROM organizations")
        .fetch_all(pool)
        .await
    {
        Ok(rows) => rows,
        Err(err) => {
            warn!(%err, "retention: failed to list organizations");
            return 0;
        }
    };
    let mut org_ids: Vec<i32> = org_rows.iter().map(|r| r.get("id")).collect();
    let settings_rows = match sqlx::query(
        "SELECT org_id, last_purged_at, check_results_days, synthetic_runs_days, \
         webhook_deliveries_days, notification_deliveries_days, \
         subscriber_notifications_days, anomaly_events_days, audit_logs_days, \
         report_runs_days, inbound_events_days, external_dependency_events_days, \
         remediation_runs_days, agent_investigations_days, monitor_revisions_days \
         FROM org_retention_settings ORDER BY last_purged_at ASC NULLS FIRST, org_id ASC",
    )
    .fetch_all(pool)
    .await
    {
        Ok(rows) => rows,
        Err(err) => {
            warn!(%err, "retention: failed to list retention settings");
            return 0;
        }
    };
    let mut sequence: Vec<(i32, Option<StoredRow>)> = settings_rows
        .iter()
        .map(|r| (r.get::<i32, _>("org_id"), Some(StoredRow::from_row(r))))
        .collect();
    org_ids.sort_unstable();
    let known: std::collections::HashSet<i32> = sequence.iter().map(|(id, _)| *id).collect();
    sequence.extend(
        org_ids
            .iter()
            .filter(|id| !known.contains(id))
            .map(|id| (*id, None)),
    );

    let mut total_deleted: usize = 0;
    for (org_id, row) in &sequence {
        let stored = row.as_ref().map(|r| &r.stored);
        let results = purge_org(pool, config, *org_id, stored, now, dry_run).await;
        let total: i64 = results.iter().map(|(_, count)| *count).sum();
        total_deleted += total as usize;
        if total > 0 && !dry_run {
            stamp_and_audit(pool, *org_id, stored.is_some(), &results, now).await;
        }
    }
    if total_deleted > 0 {
        info!(total_deleted, dry_run, "retention purge complete");
    }
    total_deleted
}
