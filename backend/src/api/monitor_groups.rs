//! Monitor group reads, ported from `backend/app/api/v1/monitor_groups.py`
//! (V6.2). Groups are named, colored folders.
//!
//! M7 R1 (deprecation wave 1): writes (create, update, delete) return
//! `410 Gone` pointing at AI clustering; reads keep working so existing
//! groups stay exportable until M8 removes the API. The `monitor_groups`
//! table is untouched, and monitor-side `group_id` filtering / bulk
//! assign stay live.

use std::net::SocketAddr;
use std::sync::Arc;

use axum::{
    body::Bytes,
    extract::{ConnectInfo, Path, State},
    http::{HeaderMap, StatusCode},
    Json,
};
use chrono::{DateTime, Utc};
use serde::Serialize;
use sqlx::{FromRow, PgPool};
use utoipa::ToSchema;

use crate::api::deps::CurrentMembership;
use crate::api::monitors::require_writer;
use crate::error::ApiError;
use crate::state::AppState;

const GROUP_NOT_FOUND: &str = "Monitor group not found";

/// M7 R1 (deprecation wave 1): monitor groups are read-only. Writes
/// return `410 Gone` pointing at the AI clustering replacement (M6);
/// existing groups stay readable via the GET endpoints until M8
/// removes the API. Id-scoped writes resolve the org-owned group
/// first, so a cross-tenant write still gets 404 rather than leaking
/// existence via a 410 ordering difference.
pub(crate) fn groups_deprecated() -> ApiError {
    ApiError::gone(
        "Monitor groups are deprecated and read-only: monitors are now \
         clustered automatically by AI. Use AI clustering from \
         /dashboard/services instead of creating, editing, or deleting \
         groups manually. Existing groups remain readable until the \
         API is removed.",
    )
}

#[derive(Debug, Clone, FromRow)]
struct MonitorGroupRow {
    id: i32,
    org_id: i32,
    name: String,
    slug: String,
    description: Option<String>,
    color: String,
    created_at: DateTime<Utc>,
}

#[derive(Serialize, ToSchema)]
pub(crate) struct MonitorGroupRead {
    id: i32,
    org_id: i32,
    name: String,
    slug: String,
    description: Option<String>,
    color: String,
    created_at: DateTime<Utc>,
}

fn group_read(row: &MonitorGroupRow) -> MonitorGroupRead {
    MonitorGroupRead {
        id: row.id,
        org_id: row.org_id,
        name: row.name.clone(),
        slug: row.slug.clone(),
        description: row.description.clone(),
        color: row.color.clone(),
        created_at: row.created_at,
    }
}

async fn get_org_group(
    pool: &PgPool,
    org_id: i32,
    group_id: i32,
) -> Result<MonitorGroupRow, ApiError> {
    sqlx::query_as::<_, MonitorGroupRow>(
        "SELECT id, org_id, name, slug, description, color, created_at \
         FROM monitor_groups WHERE id = $1 AND org_id = $2",
    )
    .bind(group_id)
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found(GROUP_NOT_FOUND))
}

#[utoipa::path(
    get,
    path = "/api/v1/monitor-groups",
    operation_id = "list_groups",
    responses(
        (status = 200, description = "List groups", body = Vec<MonitorGroupRead>),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_groups(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<Json<Vec<MonitorGroupRead>>, ApiError> {
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, MonitorGroupRow>(
        "SELECT id, org_id, name, slug, description, color, created_at \
         FROM monitor_groups WHERE org_id = $1 ORDER BY name, id",
    )
    .bind(membership.membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(rows.iter().map(group_read).collect()))
}

#[utoipa::path(
    post,
    path = "/api/v1/monitor-groups",
    operation_id = "create_group",
    request_body(content = serde_json::Value, description = "Create group request"),
    responses(
        (status = 201, description = "Create group", body = MonitorGroupRead),
        (status = 401, description = "Unauthorized"),
        (status = 410, description = "Monitor groups are deprecated and read-only; use AI clustering"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_group(
    State(_state): State<Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    membership: CurrentMembership,
    _body: Bytes,
) -> Result<(StatusCode, Json<MonitorGroupRead>), ApiError> {
    require_writer(&membership).await?;
    // M7 R1: refuse before any body parsing or side effects.
    Err(groups_deprecated())
}

#[utoipa::path(
    get,
    path = "/api/v1/monitor-groups/{group_id}",
    operation_id = "get_group",
    params(
        ("group_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Get group", body = MonitorGroupRead),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn get_group(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(group_id): Path<i32>,
) -> Result<Json<MonitorGroupRead>, ApiError> {
    let pool = state.require_pool()?;
    let row = get_org_group(pool, membership.membership.org_id, group_id).await?;
    Ok(Json(group_read(&row)))
}

#[utoipa::path(
    patch,
    path = "/api/v1/monitor-groups/{group_id}",
    operation_id = "update_group",
    params(
        ("group_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Update group request"),
    responses(
        (status = 200, description = "Update group", body = MonitorGroupRead),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
        (status = 410, description = "Monitor groups are deprecated and read-only; use AI clustering"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn update_group(
    State(state): State<Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    membership: CurrentMembership,
    Path(group_id): Path<i32>,
    _body: Bytes,
) -> Result<Json<MonitorGroupRead>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    // Resolve the org-owned group first so a cross-tenant write is
    // 404, not 410; only then refuse the (read-only) mutation. No
    // body parsing, update, or audit row follows.
    let _group = get_org_group(pool, membership.membership.org_id, group_id).await?;
    Err(groups_deprecated())
}

#[utoipa::path(
    delete,
    path = "/api/v1/monitor-groups/{group_id}",
    operation_id = "delete_group",
    params(
        ("group_id" = i32, Path),
    ),
    responses(
        (status = 204, description = "Delete group"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
        (status = 410, description = "Monitor groups are deprecated and read-only; use AI clustering"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn delete_group(
    State(state): State<Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    membership: CurrentMembership,
    Path(group_id): Path<i32>,
) -> Result<StatusCode, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    // Resolve the org-owned group first so a cross-tenant write is
    // 404, not 410; only then refuse the (read-only) mutation. No
    // ungroup UPDATE, delete, or audit row follows.
    let _group = get_org_group(pool, membership.membership.org_id, group_id).await?;
    Err(groups_deprecated())
}
