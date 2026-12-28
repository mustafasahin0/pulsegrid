//! Port of `backend/app/api/v1/chaos_drills.py` (V10.1).
//!
//! Org-scoped CRUD for planned resilience exercises plus the exercise
//! lifecycle and a statistics endpoint under `/api/v1/chaos-drills`.
//! The lifecycle is a strict state machine: `planned` -> `running` ->
//! `completed`. Transitions are atomic conditional UPDATEs (the status
//! guard rides in the WHERE), so concurrent start/complete calls cannot
//! both win. PATCH only touches planning fields.
//!
//! M7 R1 (deprecation wave 1): manual writes (create, PATCH, DELETE,
//! start, complete) return `410 Gone` pointing at AI-proposed drills;
//! reads (summary, list, get) keep working so existing drills stay
//! exportable until M8 removes the API. The `chaos_drills` table is
//! untouched and no migration ships with this change.

use std::collections::HashMap;
use std::net::SocketAddr;
use std::sync::Arc;

use axum::extract::{ConnectInfo, Path, Query, State};
use axum::http::{HeaderMap, StatusCode};
use axum::Json;
use chrono::{DateTime, Utc};
use serde::Serialize;
use serde_json::Value;
use sqlx::FromRow;
use utoipa::ToSchema;

use crate::api::deps::CurrentMembership;
use crate::api::monitors::require_writer;
use crate::core::round_py;
use crate::error::ApiError;
use crate::state::AppState;

const DRILL_COLUMNS: &str =
    "id, org_id, name, service_id, drill_type, hypothesis, status, started_at, ended_at, \
     outcome_notes, passed, created_by_id, created_at";

#[derive(Debug, Clone, Serialize, ToSchema, FromRow)]
pub struct ChaosDrillRow {
    id: i32,
    org_id: i32,
    name: String,
    service_id: Option<i32>,
    drill_type: String,
    hypothesis: Option<String>,
    status: String,
    started_at: Option<DateTime<Utc>>,
    ended_at: Option<DateTime<Utc>>,
    outcome_notes: Option<String>,
    passed: Option<bool>,
    created_by_id: Option<i32>,
    created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct ChaosDrillSummary {
    total: i64,
    planned: i64,
    running: i64,
    completed: i64,
    passed: i64,
    failed: i64,
    pass_rate: Option<f64>,
}

async fn get_org_drill(
    pool: &sqlx::PgPool,
    org_id: i32,
    drill_id: i32,
) -> Result<ChaosDrillRow, ApiError> {
    sqlx::query_as::<_, ChaosDrillRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {DRILL_COLUMNS} FROM chaos_drills WHERE id = $1 AND org_id = $2"
    )))
    .bind(drill_id)
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Chaos drill not found"))
}

/// M7 R1 (deprecation wave 1): chaos drills are read-only. Manual
/// planning and lifecycle writes return `410 Gone` pointing at
/// AI-proposed drills; existing drills stay readable until M8
/// removes the API. Id-scoped writes resolve the org-owned drill
/// first, so a cross-tenant write still gets 404 rather than
/// leaking existence via a 410 ordering difference.
pub(crate) fn chaos_drills_deprecated() -> ApiError {
    ApiError::gone(
        "Chaos drills are deprecated and read-only: drills are now \
         proposed by AI with blast-radius guardrails. Use the AI \
         agent triage surface at /dashboard/agent-triage instead of \
         planning, editing, deleting, starting, or completing drills \
         manually. Existing drills remain readable until the API is \
         removed.",
    )
}

#[utoipa::path(
    get,
    path = "/api/v1/chaos-drills/summary",
    operation_id = "drill_summary",
    responses(
        (status = 200, description = "Drill statistics", body = ChaosDrillSummary),
        (status = 401, description = "Unauthenticated"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn drill_summary(
    State(state): State<Arc<AppState>>,
    CurrentMembership { membership, .. }: CurrentMembership,
) -> Result<Json<ChaosDrillSummary>, ApiError> {
    let pool = state.require_pool()?;
    let rows: Vec<(String, i64)> = sqlx::query_as(
        "SELECT status, COUNT(id) FROM chaos_drills WHERE org_id = $1 GROUP BY status",
    )
    .bind(membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let mut planned = 0i64;
    let mut running = 0i64;
    let mut completed = 0i64;
    for (status, count) in rows {
        match status.as_str() {
            "planned" => planned = count,
            "running" => running = count,
            "completed" => completed = count,
            _ => {}
        }
    }
    let passed: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM chaos_drills WHERE org_id = $1 AND passed IS TRUE",
    )
    .bind(membership.org_id)
    .fetch_one(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let pass_rate = if completed > 0 {
        Some(round_py(passed as f64 / completed as f64 * 100.0, 1))
    } else {
        None
    };
    Ok(Json(ChaosDrillSummary {
        total: planned + running + completed,
        planned,
        running,
        completed,
        passed,
        failed: completed - passed,
        pass_rate,
    }))
}

#[utoipa::path(
    get,
    path = "/api/v1/chaos-drills",
    operation_id = "list_drills",
    responses(
        (status = 200, description = "Drills, newest first", body = Vec<ChaosDrillRow>),
        (status = 401, description = "Unauthenticated"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn list_drills(
    State(state): State<Arc<AppState>>,
    Query(params): Query<HashMap<String, String>>,
    CurrentMembership { membership, .. }: CurrentMembership,
) -> Result<Json<Vec<ChaosDrillRow>>, ApiError> {
    let pool = state.require_pool()?;
    let status_filter = params.get("status");
    let rows = match status_filter {
        Some(status) => {
            sqlx::query_as::<_, ChaosDrillRow>(sqlx::AssertSqlSafe(format!(
                "SELECT {DRILL_COLUMNS} FROM chaos_drills WHERE org_id = $1 AND status = $2 \
                 ORDER BY created_at DESC, id DESC"
            )))
            .bind(membership.org_id)
            .bind(status)
            .fetch_all(pool)
            .await
        }
        None => {
            sqlx::query_as::<_, ChaosDrillRow>(sqlx::AssertSqlSafe(format!(
                "SELECT {DRILL_COLUMNS} FROM chaos_drills WHERE org_id = $1 \
             ORDER BY created_at DESC, id DESC"
            )))
            .bind(membership.org_id)
            .fetch_all(pool)
            .await
        }
    }
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(rows))
}

#[utoipa::path(
    post,
    path = "/api/v1/chaos-drills",
    operation_id = "create_drill",
    request_body(content = Value, content_type = "application/json"),
    responses(
        (status = 401, description = "Unauthenticated"),
        (status = 403, description = "Requires a writer role"),
        (status = 410, description = "Chaos drills are deprecated and read-only; use AI-proposed drills"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn create_drill(
    State(_state): State<Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    membership: CurrentMembership,
    _body_bytes: axum::body::Bytes,
) -> Result<Json<Value>, ApiError> {
    require_writer(&membership).await?;
    // M7 R1: refuse before any body parsing or side effects.
    Err(chaos_drills_deprecated())
}

#[utoipa::path(
    get,
    path = "/api/v1/chaos-drills/{drill_id}",
    operation_id = "get_drill",
    responses(
        (status = 200, description = "Drill", body = ChaosDrillRow),
        (status = 401, description = "Unauthenticated"),
        (status = 404, description = "Chaos drill not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn get_drill(
    State(state): State<Arc<AppState>>,
    CurrentMembership { membership, .. }: CurrentMembership,
    Path(drill_id): Path<i32>,
) -> Result<Json<ChaosDrillRow>, ApiError> {
    let pool = state.require_pool()?;
    Ok(Json(
        get_org_drill(pool, membership.org_id, drill_id).await?,
    ))
}

#[utoipa::path(
    patch,
    path = "/api/v1/chaos-drills/{drill_id}",
    operation_id = "update_drill",
    request_body(content = Value, content_type = "application/json"),
    responses(
        (status = 401, description = "Unauthenticated"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Chaos drill not found"),
        (status = 410, description = "Chaos drills are deprecated and read-only; use AI-proposed drills"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn update_drill(
    State(state): State<Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    membership: CurrentMembership,
    Path(drill_id): Path<i32>,
    _body_bytes: axum::body::Bytes,
) -> Result<Json<ChaosDrillRow>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    // Resolve the org-owned drill first so a cross-tenant write is
    // 404, not 410; only then refuse the (read-only) mutation. No
    // body parsing, update, or audit row follows.
    let _drill = get_org_drill(pool, membership.membership.org_id, drill_id).await?;
    Err(chaos_drills_deprecated())
}

#[utoipa::path(
    delete,
    path = "/api/v1/chaos-drills/{drill_id}",
    operation_id = "delete_drill",
    responses(
        (status = 401, description = "Unauthenticated"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Chaos drill not found"),
        (status = 410, description = "Chaos drills are deprecated and read-only; use AI-proposed drills"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn delete_drill(
    State(state): State<Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    membership: CurrentMembership,
    Path(drill_id): Path<i32>,
) -> Result<StatusCode, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    // Resolve the org-owned drill first so a cross-tenant write is
    // 404, not 410; only then refuse the (read-only) deletion. No
    // delete or audit row follows.
    let _drill = get_org_drill(pool, membership.membership.org_id, drill_id).await?;
    Err(chaos_drills_deprecated())
}

#[utoipa::path(
    post,
    path = "/api/v1/chaos-drills/{drill_id}/start",
    operation_id = "start_drill",
    responses(
        (status = 401, description = "Unauthenticated"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Chaos drill not found"),
        (status = 410, description = "Chaos drills are deprecated and read-only; use AI-proposed drills"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn start_drill(
    State(state): State<Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    membership: CurrentMembership,
    Path(drill_id): Path<i32>,
) -> Result<Json<ChaosDrillRow>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    // Resolve the org-owned drill first so a cross-tenant write is
    // 404, not 410; only then refuse the lifecycle transition,
    // before any transaction, update, or audit row.
    let _drill = get_org_drill(pool, membership.membership.org_id, drill_id).await?;
    Err(chaos_drills_deprecated())
}

#[utoipa::path(
    post,
    path = "/api/v1/chaos-drills/{drill_id}/complete",
    operation_id = "complete_drill",
    request_body(content = Value, content_type = "application/json"),
    responses(
        (status = 401, description = "Unauthenticated"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Chaos drill not found"),
        (status = 410, description = "Chaos drills are deprecated and read-only; use AI-proposed drills"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn complete_drill(
    State(state): State<Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    membership: CurrentMembership,
    Path(drill_id): Path<i32>,
    _body_bytes: axum::body::Bytes,
) -> Result<Json<ChaosDrillRow>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    // Resolve the org-owned drill first so a cross-tenant write is
    // 404, not 410; only then refuse the lifecycle transition. No
    // body parsing, transaction, update, or audit row follows.
    let _drill = get_org_drill(pool, membership.membership.org_id, drill_id).await?;
    Err(chaos_drills_deprecated())
}
