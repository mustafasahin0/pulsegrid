//! Port of `backend/app/api/v1/dashboard.py` (V3.2).
//!
//! `GET /dashboard/stats` — monitor health counts plus MTTA/MTTR
//! averages, computed in SQL (grouped monitor counts, open-incident
//! predicate, `AVG` over Postgres timestamp deltas).

use std::sync::Arc;

use axum::{extract::State, Json};
use serde::Serialize;
use utoipa::ToSchema;

use crate::api::deps::{fetch_org, CurrentMembership};
use crate::core::round_py;
use crate::error::ApiError;
use crate::state::AppState;

#[derive(Debug, Serialize, ToSchema)]
pub struct DashboardStats {
    pub total_monitors: i64,
    pub active_monitors: i64,
    pub up_monitors: i64,
    pub down_monitors: i64,
    pub degraded_monitors: i64,
    pub open_incidents: i64,
    pub mtta_seconds: Option<f64>,
    pub mttr_seconds: Option<f64>,
}

#[derive(Debug, sqlx::FromRow)]
struct StatusCountRow {
    last_status: Option<String>,
    is_active: bool,
    count: i64,
}

#[derive(Debug, sqlx::FromRow)]
struct IncidentAggRow {
    open_incidents: i64,
    mtta_seconds: Option<f64>,
    mttr_seconds: Option<f64>,
}

#[utoipa::path(
    get,
    path = "/api/v1/dashboard/stats",
    operation_id = "dashboard_stats",
    responses(
        (status = 200, description = "Dashboard aggregates", body = DashboardStats),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn dashboard_stats(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<Json<DashboardStats>, ApiError> {
    // get_current_org 404s on a missing org row, mirroring Python.
    let _org = fetch_org(&state, membership.membership.org_id).await?;
    let org_id = membership.membership.org_id;
    let pool = state.require_pool()?;

    let monitor_rows: Vec<StatusCountRow> = sqlx::query_as(
        "SELECT last_status, is_active, COUNT(*) AS count FROM monitors \
         WHERE org_id = $1 GROUP BY last_status, is_active",
    )
    .bind(org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;

    let total_monitors: i64 = monitor_rows.iter().map(|r| r.count).sum();
    let active_monitors: i64 = monitor_rows
        .iter()
        .filter(|r| r.is_active)
        .map(|r| r.count)
        .sum();
    let status_counts = |wanted: &str| -> i64 {
        monitor_rows
            .iter()
            .filter(|r| r.last_status.as_deref() == Some(wanted))
            .map(|r| r.count)
            .sum()
    };

    let agg: IncidentAggRow = sqlx::query_as(
        "SELECT COUNT(*) FILTER (WHERE status <> 'resolved') AS open_incidents, \
         AVG(EXTRACT(EPOCH FROM (acknowledged_at - started_at)))::DOUBLE PRECISION AS mtta_seconds, \
         AVG(EXTRACT(EPOCH FROM (resolved_at - started_at)))::DOUBLE PRECISION AS mttr_seconds \
         FROM incidents WHERE org_id = $1",
    )
    .bind(org_id)
    .fetch_one(pool)
    .await
    .map_err(|_| ApiError::Internal)?;

    Ok(Json(DashboardStats {
        total_monitors,
        active_monitors,
        up_monitors: status_counts("up"),
        down_monitors: status_counts("down"),
        degraded_monitors: status_counts("degraded"),
        open_incidents: agg.open_incidents,
        mtta_seconds: agg.mtta_seconds.map(|v| round_py(v, 1)),
        mttr_seconds: agg.mttr_seconds.map(|v| round_py(v, 1)),
    }))
}
