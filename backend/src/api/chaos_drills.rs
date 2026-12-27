//! Port of `backend/app/api/v1/chaos_drills.py` (V10.1).
//!
//! Org-scoped CRUD for planned resilience exercises plus the exercise
//! lifecycle and a statistics endpoint under `/api/v1/chaos-drills`.
//! The lifecycle is a strict state machine: `planned` -> `running` ->
//! `completed`. Transitions are atomic conditional UPDATEs (the status
//! guard rides in the WHERE), so concurrent start/complete calls cannot
//! both win. PATCH only touches planning fields.

use std::collections::HashMap;
use std::net::SocketAddr;
use std::sync::Arc;

use axum::extract::{ConnectInfo, Path, Query, State};
use axum::http::{HeaderMap, StatusCode};
use axum::response::IntoResponse;
use axum::Json;
use chrono::{DateTime, Utc};
use serde::Serialize;
use serde_json::{json, Value};
use sqlx::FromRow;
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::deps::CurrentMembership;
use crate::api::monitors::{require_writer, value_error};
use crate::api::validation::{
    field_present, opt_bool, opt_int_range, opt_string_len, parse_json_body, reject_explicit_nulls,
    req_enum, req_string_len, validation_error,
};
use crate::core::round_py;
use crate::error::ApiError;
use crate::state::AppState;

const DRILL_TYPES: &[&str] = &[
    "failover",
    "latency",
    "error_injection",
    "resource_exhaustion",
    "network_partition",
    "dependency_failure",
];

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

fn audit_ip(headers: &HeaderMap, peer: SocketAddr, state: &Arc<AppState>) -> Option<String> {
    request_client_ip(headers, Some(peer), &state.config.trusted_proxy_hosts)
}

/// `opt_int_range` returns `Option<i64>`; drill ids/service ids are i32.
fn opt_id(body: &Value, field: &str) -> Result<Option<i32>, ApiError> {
    opt_int_range(body, field, None, None)?
        .map(|n| i32::try_from(n).map_err(|_| value_error(format!("{field} out of range"))))
        .transpose()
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

async fn validate_service(
    pool: &sqlx::PgPool,
    org_id: i32,
    service_id: Option<i32>,
) -> Result<(), ApiError> {
    let Some(service_id) = service_id else {
        return Ok(());
    };
    let exists: Option<i32> =
        sqlx::query_scalar("SELECT id FROM services WHERE id = $1 AND org_id = $2")
            .bind(service_id)
            .bind(org_id)
            .fetch_optional(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
    exists
        .ok_or_else(|| ApiError::not_found("Service not found"))
        .map(|_| ())
}

/// After a conditional UPDATE loses the race, re-read the status so the
/// 409 names the current state (or 404 if deleted mid-flight).
async fn transition_conflict(pool: &sqlx::PgPool, drill_id: i32, from: &str) -> ApiError {
    let current: Option<String> =
        match sqlx::query_as::<_, (String,)>("SELECT status FROM chaos_drills WHERE id = $1")
            .bind(drill_id)
            .fetch_optional(pool)
            .await
        {
            Ok(row) => row.map(|(status,)| status),
            Err(_) => return ApiError::Internal,
        };
    match current {
        None => ApiError::not_found("Chaos drill not found"),
        Some(status) => ApiError::conflict(format!("Drill is {status}, not {from}")),
    }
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
        (status = 201, description = "Created drill", body = ChaosDrillRow),
        (status = 401, description = "Unauthenticated"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Service not found"),
        (status = 422, description = "Validation error"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn create_drill(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    body_bytes: axum::body::Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let body = parse_json_body(&body_bytes)?;
    let name = req_string_len(&body, "name", 1, 120)?;
    let drill_type = if field_present(&body, "drill_type") {
        req_enum(&body, "drill_type", DRILL_TYPES)?
    } else {
        "failover".to_string()
    };
    let service_id = opt_id(&body, "service_id")?;
    let hypothesis = opt_string_len(&body, "hypothesis", None, Some(4000))?;
    validate_service(pool, membership.membership.org_id, service_id).await?;

    let mut tx = begin(pool).await?;
    let row: ChaosDrillRow = sqlx::query_as::<_, ChaosDrillRow>(sqlx::AssertSqlSafe(format!(
        "INSERT INTO chaos_drills (org_id, name, service_id, drill_type, hypothesis, status, created_by_id) \
         VALUES ($1, $2, $3, $4, $5, 'planned', $6) RETURNING {DRILL_COLUMNS}"
    )))
    .bind(membership.membership.org_id)
    .bind(&name)
    .bind(service_id)
    .bind(&drill_type)
    .bind(&hypothesis)
    .bind(actor_id(&membership.principal))
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        membership.membership.org_id,
        "chaos_drill.create",
        "chaos_drill",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "name": row.name,
            "drill_type": row.drill_type,
            "service_id": row.service_id,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok((StatusCode::CREATED, Json(row)))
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
        (status = 200, description = "Updated drill", body = ChaosDrillRow),
        (status = 401, description = "Unauthenticated"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Not found"),
        (status = 422, description = "Validation error"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn update_drill(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(drill_id): Path<i32>,
    body_bytes: axum::body::Bytes,
) -> Result<Json<ChaosDrillRow>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let body = parse_json_body(&body_bytes)?;
    reject_explicit_nulls(&body, &["name", "drill_type"])?;
    let mut drill = get_org_drill(pool, membership.membership.org_id, drill_id).await?;
    let mut changed: Vec<&str> = Vec::new();
    if field_present(&body, "name") {
        drill.name = req_string_len(&body, "name", 1, 120)?;
        changed.push("name");
    }
    if field_present(&body, "drill_type") {
        drill.drill_type = req_enum(&body, "drill_type", DRILL_TYPES)?;
        changed.push("drill_type");
    }
    if field_present(&body, "service_id") {
        let service_id = opt_id(&body, "service_id")?;
        validate_service(pool, membership.membership.org_id, service_id).await?;
        drill.service_id = service_id;
        changed.push("service_id");
    }
    if field_present(&body, "hypothesis") {
        drill.hypothesis = opt_string_len(&body, "hypothesis", None, Some(4000))?;
        changed.push("hypothesis");
    }
    changed.sort_unstable();

    let mut tx = begin(pool).await?;
    sqlx::query(
        "UPDATE chaos_drills SET name = $2, drill_type = $3, service_id = $4, hypothesis = $5 \
         WHERE id = $1 AND org_id = $6",
    )
    .bind(drill.id)
    .bind(&drill.name)
    .bind(&drill.drill_type)
    .bind(drill.service_id)
    .bind(&drill.hypothesis)
    .bind(membership.membership.org_id)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        membership.membership.org_id,
        "chaos_drill.update",
        "chaos_drill",
        Some(&drill.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({ "name": drill.name, "changed": changed })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(
        get_org_drill(pool, membership.membership.org_id, drill_id).await?,
    ))
}

#[utoipa::path(
    delete,
    path = "/api/v1/chaos-drills/{drill_id}",
    operation_id = "delete_drill",
    responses(
        (status = 204, description = "Deleted"),
        (status = 401, description = "Unauthenticated"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Chaos drill not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn delete_drill(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(drill_id): Path<i32>,
) -> Result<StatusCode, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let drill = get_org_drill(pool, membership.membership.org_id, drill_id).await?;
    let mut tx = begin(pool).await?;
    sqlx::query("DELETE FROM chaos_drills WHERE id = $1 AND org_id = $2")
        .bind(drill.id)
        .bind(membership.membership.org_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        membership.membership.org_id,
        "chaos_drill.delete",
        "chaos_drill",
        Some(&drill.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({ "name": drill.name })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

#[utoipa::path(
    post,
    path = "/api/v1/chaos-drills/{drill_id}/start",
    operation_id = "start_drill",
    responses(
        (status = 200, description = "Running drill", body = ChaosDrillRow),
        (status = 401, description = "Unauthenticated"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Chaos drill not found"),
        (status = 409, description = "Drill is not planned"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn start_drill(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(drill_id): Path<i32>,
) -> Result<Json<ChaosDrillRow>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let drill = get_org_drill(pool, membership.membership.org_id, drill_id).await?;
    let mut tx = begin(pool).await?;
    let result = sqlx::query(
        "UPDATE chaos_drills SET status = 'running', started_at = $3 \
         WHERE id = $1 AND org_id = $2 AND status = 'planned'",
    )
    .bind(drill.id)
    .bind(membership.membership.org_id)
    .bind(Utc::now())
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    if result.rows_affected() != 1 {
        return Err(transition_conflict(pool, drill.id, "planned").await);
    }
    record_audit(
        &mut *tx,
        membership.membership.org_id,
        "chaos_drill.start",
        "chaos_drill",
        Some(&drill.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({ "name": drill.name, "drill_type": drill.drill_type })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(
        get_org_drill(pool, membership.membership.org_id, drill_id).await?,
    ))
}

#[utoipa::path(
    post,
    path = "/api/v1/chaos-drills/{drill_id}/complete",
    operation_id = "complete_drill",
    request_body(content = Value, content_type = "application/json"),
    responses(
        (status = 200, description = "Completed drill", body = ChaosDrillRow),
        (status = 401, description = "Unauthenticated"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Chaos drill not found"),
        (status = 409, description = "Drill is not running"),
        (status = 422, description = "Validation error"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn complete_drill(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(drill_id): Path<i32>,
    body_bytes: axum::body::Bytes,
) -> Result<Json<ChaosDrillRow>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let body = parse_json_body(&body_bytes)?;
    let passed = opt_bool(&body, "passed")?.ok_or_else(|| {
        validation_error(
            vec![json!("body"), json!("passed")],
            "Field required",
            "missing",
        )
    })?;
    let outcome_notes = opt_string_len(&body, "outcome_notes", None, Some(4000))?;
    let drill = get_org_drill(pool, membership.membership.org_id, drill_id).await?;
    let mut tx = begin(pool).await?;
    let result = sqlx::query(
        "UPDATE chaos_drills SET status = 'completed', ended_at = $3, passed = $4, \
         outcome_notes = $5 WHERE id = $1 AND org_id = $2 AND status = 'running'",
    )
    .bind(drill.id)
    .bind(membership.membership.org_id)
    .bind(Utc::now())
    .bind(passed)
    .bind(&outcome_notes)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    if result.rows_affected() != 1 {
        return Err(transition_conflict(pool, drill.id, "running").await);
    }
    record_audit(
        &mut *tx,
        membership.membership.org_id,
        "chaos_drill.complete",
        "chaos_drill",
        Some(&drill.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "name": drill.name,
            "passed": passed,
            "outcome_notes": outcome_notes,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(
        get_org_drill(pool, membership.membership.org_id, drill_id).await?,
    ))
}
