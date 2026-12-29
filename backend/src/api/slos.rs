//! Port of `backend/app/api/v1/slos.py` (V5.2 SLOs & error budgets).
//!
//! CRUD for the org's service-level objectives. Every response carries
//! live metrics computed from `check_results` in the trailing
//! `window_days`: current uptime, error-budget minutes, burn rate and a
//! healthy / warning / exhausted status. Downtime is priced per DOWN
//! check cycle (distinct `checked_at` stamps), not per region row
//! (issue #185), and `degraded` counts as good. Names are unique per
//! monitor (issue #180) with the `uq_slo_targets_monitor_name`
//! constraint as the race backstop. Mutations are writer-gated and
//! audited.

use std::net::SocketAddr;

use axum::extract::{ConnectInfo, Path, State};
use axum::http::{HeaderMap, StatusCode};
use axum::response::IntoResponse;
use chrono::{DateTime, Duration, Utc};
use serde::Serialize;
use serde_json::json;
use sqlx::FromRow;
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, is_unique_violation, request_client_ip};
use crate::api::deps::CurrentMembership;
use crate::api::monitors::require_writer;
use crate::api::validation::{
    field_present, opt_float_range, opt_int_range, opt_string_len, parse_json_body,
    reject_explicit_nulls, req_float_range, req_int_range, req_string_len,
};
use crate::core::round_py;
use crate::error::ApiError;
use crate::state::AppState;

fn audit_ip(
    headers: &HeaderMap,
    peer: SocketAddr,
    state: &std::sync::Arc<AppState>,
) -> Option<String> {
    request_client_ip(headers, Some(peer), &state.config.trusted_proxy_hosts)
}

#[derive(Debug, Clone, Serialize, FromRow)]
pub(crate) struct SloTargetRow {
    pub(crate) id: i32,
    org_id: i32,
    monitor_id: i32,
    name: String,
    target_pct: f64,
    window_days: i32,
    burn_rate_threshold: f64,
    created_at: DateTime<Utc>,
}

#[derive(Debug, Clone, FromRow)]
struct SloJoinedRow {
    id: i32,
    org_id: i32,
    monitor_id: i32,
    name: String,
    target_pct: f64,
    window_days: i32,
    burn_rate_threshold: f64,
    created_at: DateTime<Utc>,
    monitor_name: String,
    interval_seconds: i32,
}

#[derive(Debug, Clone, Serialize, FromRow)]
pub(crate) struct MonitorRow {
    id: i32,
    org_id: i32,
    name: String,
    interval_seconds: i32,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct SloRead {
    id: i32,
    org_id: i32,
    monitor_id: i32,
    monitor_name: String,
    name: String,
    target_pct: f64,
    window_days: i32,
    burn_rate_threshold: f64,
    created_at: DateTime<Utc>,
    current_uptime_pct: Option<f64>,
    error_budget_total_minutes: f64,
    error_budget_remaining_minutes: f64,
    error_budget_remaining_pct: f64,
    burn_rate: f64,
    status: String,
}

const SLO_COLUMNS: &str =
    "id, org_id, monitor_id, name, target_pct, window_days, burn_rate_threshold, created_at";

fn duplicate_error() -> ApiError {
    ApiError::conflict("An SLO with this name already exists on this monitor")
}

async fn get_org_slo<E>(executor: E, org_id: i32, slo_id: i32) -> Result<SloTargetRow, ApiError>
where
    E: sqlx::PgExecutor<'static>,
{
    sqlx::query_as::<_, SloTargetRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {SLO_COLUMNS} FROM slo_targets WHERE id = $1 AND org_id = $2"
    )))
    .bind(slo_id)
    .bind(org_id)
    .fetch_optional(executor)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("SLO not found"))
}

pub(crate) async fn get_org_monitor<E>(
    executor: E,
    org_id: i32,
    monitor_id: i32,
) -> Result<MonitorRow, ApiError>
where
    E: sqlx::PgExecutor<'static>,
{
    sqlx::query_as::<_, MonitorRow>(
        "SELECT id, org_id, name, interval_seconds FROM monitors \
         WHERE id = $1 AND org_id = $2",
    )
    .bind(monitor_id)
    .bind(org_id)
    .fetch_optional(executor)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Monitor not found"))
}

async fn get_monitor<E>(executor: E, monitor_id: i32) -> Result<MonitorRow, ApiError>
where
    E: sqlx::PgExecutor<'static>,
{
    sqlx::query_as::<_, MonitorRow>(
        "SELECT id, org_id, name, interval_seconds FROM monitors WHERE id = $1",
    )
    .bind(monitor_id)
    .fetch_optional(executor)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Monitor not found"))
}

async fn slo_name_taken<E>(
    executor: E,
    monitor_id: i32,
    name: &str,
    exclude_id: Option<i32>,
) -> Result<bool, ApiError>
where
    E: sqlx::PgExecutor<'static>,
{
    let found: Option<i32> = if let Some(exclude_id) = exclude_id {
        sqlx::query_scalar(
            "SELECT id FROM slo_targets WHERE monitor_id = $1 AND name = $2 AND id <> $3",
        )
        .bind(monitor_id)
        .bind(name)
        .bind(exclude_id)
        .fetch_optional(executor)
        .await
    } else {
        sqlx::query_scalar("SELECT id FROM slo_targets WHERE monitor_id = $1 AND name = $2")
            .bind(monitor_id)
            .bind(name)
            .fetch_optional(executor)
            .await
    }
    .map_err(|_| ApiError::Internal)?;
    Ok(found.is_some())
}

#[derive(Debug, FromRow)]
struct StatusCountRow {
    status: String,
    n: i64,
    distinct_stamps: i64,
}

/// Pure port of `compute_slo_metrics` from `slos.py` (unit-testable).
/// `counts` tallies CheckResult rows; `down_cycles` is the number of
/// distinct DOWN check cycles.
pub(crate) fn compute_slo_metrics(
    target_pct: f64,
    window_days: i32,
    burn_rate_threshold: f64,
    interval_seconds: i32,
    counts: &[(String, i64)],
    down_cycles: i64,
) -> (Option<f64>, f64, f64, f64, f64, &'static str) {
    let mut total: i64 = 0;
    let mut good: i64 = 0;
    for (status, n) in counts {
        total += *n;
        if status == "up" || status == "degraded" {
            good += *n;
        }
    }
    let total_minutes = window_days as f64 * 1440.0 * (100.0 - target_pct) / 100.0;
    let downtime_minutes = down_cycles as f64 * interval_seconds as f64 / 60.0;
    let remaining_minutes = total_minutes - downtime_minutes;
    let (uptime_pct, burn) = if total > 0 {
        (
            Some(round_py(100.0 * good as f64 / total as f64, 2)),
            round_py(
                (100.0 * (total - good) as f64 / total as f64) / (100.0 - target_pct),
                4,
            ),
        )
    } else {
        (None, 0.0)
    };
    let status = if remaining_minutes <= 0.0 {
        "exhausted"
    } else if burn >= burn_rate_threshold {
        "warning"
    } else {
        "healthy"
    };
    (
        uptime_pct,
        round_py(total_minutes, 2),
        round_py(remaining_minutes, 2),
        round_py(100.0 * remaining_minutes / total_minutes, 2),
        burn,
        status,
    )
}

pub(crate) async fn read_with_metrics<E>(
    executor: E,
    slo: &SloTargetRow,
    monitor: &MonitorRow,
) -> Result<SloRead, ApiError>
where
    E: sqlx::PgExecutor<'static> + Clone,
{
    let cutoff = Utc::now() - Duration::days(slo.window_days as i64);
    let rows = sqlx::query_as::<_, StatusCountRow>(
        "SELECT status, COUNT(*) AS n, COUNT(DISTINCT checked_at) AS distinct_stamps \
         FROM check_results WHERE monitor_id = $1 AND checked_at >= $2 GROUP BY status",
    )
    .bind(slo.monitor_id)
    .bind(cutoff)
    .fetch_all(executor.clone())
    .await
    .map_err(|_| ApiError::Internal)?;
    let mut down_cycles: i64 = 0;
    let counts: Vec<(String, i64)> = rows
        .iter()
        .map(|row| {
            if row.status == "down" {
                down_cycles = row.distinct_stamps;
            }
            (row.status.clone(), row.n)
        })
        .collect();
    let (
        current_uptime_pct,
        error_budget_total_minutes,
        error_budget_remaining_minutes,
        error_budget_remaining_pct,
        burn_rate,
        status,
    ) = compute_slo_metrics(
        slo.target_pct,
        slo.window_days,
        slo.burn_rate_threshold,
        monitor.interval_seconds,
        &counts,
        down_cycles,
    );
    Ok(SloRead {
        id: slo.id,
        org_id: slo.org_id,
        monitor_id: slo.monitor_id,
        monitor_name: monitor.name.clone(),
        name: slo.name.clone(),
        target_pct: slo.target_pct,
        window_days: slo.window_days,
        burn_rate_threshold: slo.burn_rate_threshold,
        created_at: slo.created_at,
        current_uptime_pct,
        error_budget_total_minutes,
        error_budget_remaining_minutes,
        error_budget_remaining_pct,
        burn_rate,
        status: status.to_string(),
    })
}

fn slo_row_from_joined(joined: &SloJoinedRow) -> SloTargetRow {
    SloTargetRow {
        id: joined.id,
        org_id: joined.org_id,
        monitor_id: joined.monitor_id,
        name: joined.name.clone(),
        target_pct: joined.target_pct,
        window_days: joined.window_days,
        burn_rate_threshold: joined.burn_rate_threshold,
        created_at: joined.created_at,
    }
}

fn monitor_row_from_joined(joined: &SloJoinedRow) -> MonitorRow {
    MonitorRow {
        id: joined.monitor_id,
        org_id: joined.org_id,
        name: joined.monitor_name.clone(),
        interval_seconds: joined.interval_seconds,
    }
}

#[utoipa::path(
    get,
    path = "/api/v1/slos",
    operation_id = "list_slos",
    responses(
        (status = 200, description = "List slos"),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_slos(
    State(state): State<std::sync::Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, SloJoinedRow>(sqlx::AssertSqlSafe(format!(
        "SELECT s.{SLO_COLUMNS}, m.name AS monitor_name, \
         m.interval_seconds AS interval_seconds \
         FROM slo_targets s JOIN monitors m ON m.id = s.monitor_id \
         WHERE s.org_id = $1 ORDER BY s.id"
    )))
    .bind(membership.membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let mut reads = Vec::with_capacity(rows.len());
    for joined in &rows {
        reads.push(
            read_with_metrics(
                pool,
                &slo_row_from_joined(joined),
                &monitor_row_from_joined(joined),
            )
            .await?,
        );
    }
    Ok(axum::Json(reads))
}

#[utoipa::path(
    post,
    path = "/api/v1/slos",
    operation_id = "create_slo",
    request_body(content = serde_json::Value, description = "Create slo request"),
    responses(
        (status = 200, description = "Create slo"),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_slo(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    body: axum::body::Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let parsed = parse_json_body(&body)?;
    let name = req_string_len(&parsed, "name", 1, 120)?;
    let monitor_id = req_int_range(&parsed, "monitor_id", None, None)? as i32;
    let target_pct = req_float_range(&parsed, "target_pct", Some(90.0), None, Some(99.999))?;
    let window_days =
        opt_int_range(&parsed, "window_days", Some(1), Some(365))?.unwrap_or(30) as i32;
    let burn_rate_threshold =
        opt_float_range(&parsed, "burn_rate_threshold", Some(1.0), None, Some(100.0))?
            .unwrap_or(2.0);
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    // Resolve the monitor before the name probe so a foreign
    // `monitor_id` 404s instead of leaking a 409 existence oracle.
    let monitor = get_org_monitor(pool, org_id, monitor_id).await?;
    let mut tx = begin(pool).await?;
    let row = insert_slo_in_tx(
        &mut tx,
        pool,
        org_id,
        actor_id(&membership.principal),
        &monitor,
        &name,
        target_pct,
        window_days,
        burn_rate_threshold,
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok((
        StatusCode::CREATED,
        axum::Json(read_with_metrics(pool, &row, &monitor).await?),
    ))
}

/// Shared write path for SLO creation, used by the form handler and
/// the copilot `create_slo` intent. The caller resolves the monitor
/// org-scoped first (preserving the 404-before-409 ordering); this
/// helper probes the (monitor, name) uniqueness, inserts, and audits
/// `slo.create`. The response metrics read happens after commit in
/// the caller, as in the form handler.
#[allow(clippy::too_many_arguments)]
pub(crate) async fn insert_slo_in_tx(
    tx: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    pool: &sqlx::PgPool,
    org_id: i32,
    actor: Option<i32>,
    monitor: &MonitorRow,
    name: &str,
    target_pct: f64,
    window_days: i32,
    burn_rate_threshold: f64,
    ip: Option<&str>,
) -> Result<SloTargetRow, ApiError> {
    // `slo_name_taken` needs a `'static` executor, so the probe
    // runs on the pool (the unique-violation branch below covers
    // the race window).
    if slo_name_taken(pool, monitor.id, name, None).await? {
        return Err(duplicate_error());
    }
    let insert_result: Result<SloTargetRow, sqlx::Error> =
        sqlx::query_as(sqlx::AssertSqlSafe(format!(
            "INSERT INTO slo_targets (org_id, monitor_id, name, target_pct, \
             window_days, burn_rate_threshold, created_at) \
             VALUES ($1, $2, $3, $4, $5, $6, now()) RETURNING {SLO_COLUMNS}"
        )))
        .bind(org_id)
        .bind(monitor.id)
        .bind(name)
        .bind(target_pct)
        .bind(window_days)
        .bind(burn_rate_threshold)
        .fetch_one(&mut **tx)
        .await;
    let row = match insert_result {
        Ok(row) => row,
        Err(err) if is_unique_violation(&err) => {
            // The caller rolls the aborted transaction back; the
            // winner probe runs on the pool, a separate connection.
            let winner: Option<i32> = sqlx::query_scalar(
                "SELECT id FROM slo_targets WHERE monitor_id = $1 AND name = $2",
            )
            .bind(monitor.id)
            .bind(name)
            .fetch_optional(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
            if winner.is_some() {
                return Err(duplicate_error());
            }
            return Err(ApiError::Internal);
        }
        Err(_) => return Err(ApiError::Internal),
    };
    record_audit(
        &mut **tx,
        org_id,
        "slo.create",
        "slo",
        Some(&row.id.to_string()),
        actor,
        Some(&json!({
            "name": row.name,
            "monitor_id": row.monitor_id,
            "target_pct": row.target_pct,
            "window_days": row.window_days,
        })),
        ip,
    )
    .await?;
    Ok(row)
}

#[utoipa::path(
    patch,
    path = "/api/v1/slos/{slo_id}",
    operation_id = "update_slo",
    params(
        ("slo_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Update slo request"),
    responses(
        (status = 200, description = "Update slo"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn update_slo(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(slo_id): Path<i32>,
    membership: CurrentMembership,
    body: axum::body::Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let parsed = parse_json_body(&body)?;
    reject_explicit_nulls(
        &parsed,
        &[
            "name",
            "monitor_id",
            "target_pct",
            "window_days",
            "burn_rate_threshold",
        ],
    )?;
    let new_name = opt_string_len(&parsed, "name", Some(1), Some(120))?;
    let new_monitor_id = opt_int_range(&parsed, "monitor_id", None, None)?;
    let new_target_pct = opt_float_range(&parsed, "target_pct", Some(90.0), None, Some(99.999))?;
    let new_window_days = opt_int_range(&parsed, "window_days", Some(1), Some(365))?;
    let new_burn = opt_float_range(&parsed, "burn_rate_threshold", Some(1.0), None, Some(100.0))?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let current = get_org_slo(pool, org_id, slo_id).await?;
    let mut changed: Vec<&str> = Vec::new();
    for field in [
        "name",
        "monitor_id",
        "target_pct",
        "window_days",
        "burn_rate_threshold",
    ] {
        if field_present(&parsed, field) {
            changed.push(field);
        }
    }
    changed.sort_unstable();
    let target_name = new_name.clone().unwrap_or_else(|| current.name.clone());
    let target_monitor_id = new_monitor_id
        .map(|v| v as i32)
        .unwrap_or(current.monitor_id);
    let name_contested = field_present(&parsed, "name") && target_name != current.name;
    let monitor_contested =
        field_present(&parsed, "monitor_id") && target_monitor_id != current.monitor_id;
    // Resolve the monitor before the name probe so a foreign
    // `monitor_id` 404s instead of leaking a 409 existence oracle (#180).
    let monitor = if field_present(&parsed, "monitor_id") {
        get_org_monitor(pool, org_id, target_monitor_id).await?
    } else {
        get_monitor(pool, current.monitor_id).await?
    };
    if (name_contested || monitor_contested)
        && slo_name_taken(pool, target_monitor_id, &target_name, Some(current.id)).await?
    {
        return Err(duplicate_error());
    }
    let mut tx = begin(pool).await?;
    let update_result: Result<SloTargetRow, sqlx::Error> =
        sqlx::query_as(sqlx::AssertSqlSafe(format!(
            "UPDATE slo_targets SET monitor_id = $2, name = $3, target_pct = $4, \
             window_days = $5, burn_rate_threshold = $6 \
             WHERE id = $1 AND org_id = $7 RETURNING {SLO_COLUMNS}"
        )))
        .bind(current.id)
        .bind(target_monitor_id)
        .bind(&target_name)
        .bind(new_target_pct.unwrap_or(current.target_pct))
        .bind(
            new_window_days
                .map(|v| v as i32)
                .unwrap_or(current.window_days),
        )
        .bind(new_burn.unwrap_or(current.burn_rate_threshold))
        .bind(org_id)
        .fetch_one(&mut *tx)
        .await;
    let row = match update_result {
        Ok(row) => row,
        Err(err) if is_unique_violation(&err) => {
            tx.rollback().await.map_err(|_| ApiError::Internal)?;
            if name_contested || monitor_contested {
                let winner: Option<i32> = sqlx::query_scalar(
                    "SELECT id FROM slo_targets \
                     WHERE monitor_id = $1 AND name = $2 AND id <> $3",
                )
                .bind(target_monitor_id)
                .bind(&target_name)
                .bind(current.id)
                .fetch_optional(pool)
                .await
                .map_err(|_| ApiError::Internal)?;
                if winner.is_some() {
                    return Err(duplicate_error());
                }
            }
            return Err(ApiError::Internal);
        }
        Err(_) => return Err(ApiError::Internal),
    };
    record_audit(
        &mut *tx,
        org_id,
        "slo.update",
        "slo",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "name": row.name,
            "changed": changed,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(axum::Json(read_with_metrics(pool, &row, &monitor).await?))
}

#[utoipa::path(
    delete,
    path = "/api/v1/slos/{slo_id}",
    operation_id = "delete_slo",
    params(
        ("slo_id" = i32, Path),
    ),
    responses(
        (status = 204, description = "Delete slo"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn delete_slo(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(slo_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let current = get_org_slo(pool, org_id, slo_id).await?;
    let mut tx = begin(pool).await?;
    record_audit(
        &mut *tx,
        org_id,
        "slo.delete",
        "slo",
        Some(&current.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "name": current.name,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    sqlx::query("DELETE FROM slo_targets WHERE id = $1 AND org_id = $2")
        .bind(current.id)
        .bind(org_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn counts(up: i64, degraded: i64, down: i64) -> Vec<(String, i64)> {
        vec![
            ("up".to_string(), up),
            ("degraded".to_string(), degraded),
            ("down".to_string(), down),
        ]
    }

    #[test]
    fn metrics_empty_window() {
        let (uptime, total, remaining, pct, burn, status) =
            compute_slo_metrics(99.9, 30, 2.0, 60, &counts(0, 0, 0), 0);
        assert_eq!(uptime, None);
        assert_eq!(total, 43.2);
        assert_eq!(remaining, 43.2);
        assert_eq!(pct, 100.0);
        assert_eq!(burn, 0.0);
        assert_eq!(status, "healthy");
    }

    #[test]
    fn metrics_degraded_counts_as_good() {
        // 10 up + 10 degraded + 0 down of 20 -> 100% uptime, burn 0.
        let (uptime, _, _, _, burn, status) =
            compute_slo_metrics(99.0, 30, 2.0, 60, &counts(10, 10, 0), 0);
        assert_eq!(uptime, Some(100.0));
        assert_eq!(burn, 0.0);
        assert_eq!(status, "healthy");
    }

    #[test]
    fn metrics_downtime_priced_per_cycle_not_region_row() {
        // 3-region monitor: 30 down rows but only 2 distinct cycles.
        // Downtime = 2 cycles x 60s = 2 minutes, not 30 minutes.
        let (_, _, remaining, _, _, status) =
            compute_slo_metrics(99.0, 30, 2.0, 60, &counts(12970, 0, 30), 2);
        assert_eq!(remaining, 30.0 * 1440.0 * 0.01 - 2.0);
        assert_eq!(status, "healthy");
    }

    #[test]
    fn metrics_exhausted_wins_over_warning() {
        // 100% down for 30 days at 99.9 target exhausts the 43.2-min
        // budget long before the burn-rate check.
        let (uptime, _, remaining, pct, _, status) =
            compute_slo_metrics(99.9, 30, 2.0, 60, &counts(0, 0, 50), 50);
        assert_eq!(uptime, Some(0.0));
        assert!(remaining < 0.0);
        assert!(pct < 0.0);
        assert_eq!(status, "exhausted");
    }

    #[test]
    fn metrics_warning_on_burn_rate() {
        // 50% uptime vs 99% target: burn = 50 / 1 = 50 >= 2.0 while
        // budget (432 min - 1 min downtime) still remains.
        let (_, _, remaining, _, burn, status) =
            compute_slo_metrics(99.0, 30, 2.0, 60, &counts(5, 0, 5), 1);
        assert!(remaining > 0.0);
        assert_eq!(burn, 50.0);
        assert_eq!(status, "warning");
    }
}
