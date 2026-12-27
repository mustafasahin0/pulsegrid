//! Monitor-to-monitor dependency edges and the org dependency graph,
//! ported from `backend/app/api/v1/monitor_dependencies.py` (V12.2).
//!
//! An edge `monitor_id -> depends_on_monitor_id` means the first monitor
//! depends on the second; the (Python) worker consults these edges for
//! cascade suppression — a monitor that goes down while an upstream
//! dependency is down opens a `suppressed_by_dependency` incident with
//! dispatch skipped. The Rust port preserves the edge contract (self
//! 422, duplicate 409, cycle 422, cross-org 404) and exposes the
//! depended-on monitor's `last_status` as the suppression signal.

use std::collections::{HashMap, HashSet};
use std::net::SocketAddr;
use std::sync::Arc;

use axum::{
    body::Bytes,
    extract::{ConnectInfo, Path, Query, State},
    http::{HeaderMap, StatusCode},
    Json,
};
use chrono::{DateTime, Utc};
use serde::Serialize;
use serde_json::Value;
use sqlx::{FromRow, PgPool};
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, is_unique_violation, request_client_ip};
use crate::api::deps::CurrentMembership;
use crate::api::monitors::{get_org_monitor, query_loc, require_writer};
use crate::api::validation::{as_object, parse_json_body, validation_error};
use crate::error::ApiError;
use crate::state::AppState;

const DEPENDENCY_NOT_FOUND: &str = "Dependency not found";
const DEPENDENCY_EXISTS: &str = "Dependency already exists";

#[derive(Debug, FromRow)]
struct EdgeRow {
    id: i32,
    #[allow(dead_code)]
    org_id: i32,
    monitor_id: i32,
    depends_on_monitor_id: i32,
    created_at: DateTime<Utc>,
}

#[derive(Debug, FromRow)]
struct MonitorLite {
    id: i32,
    name: String,
    last_status: Option<String>,
}

#[derive(Debug, FromRow)]
struct GraphNodeRow {
    id: i32,
    name: String,
    last_status: Option<String>,
    is_active: bool,
}

#[derive(Serialize, ToSchema)]
pub(crate) struct MonitorDependencyRead {
    id: i32,
    monitor_id: i32,
    monitor_name: String,
    depends_on_monitor_id: i32,
    depends_on_monitor_name: String,
    depends_on_monitor_status: Option<String>,
    created_at: DateTime<Utc>,
}

#[derive(Serialize, ToSchema)]
pub(crate) struct MonitorDependencyList {
    depends_on: Vec<MonitorDependencyRead>,
    used_by: Vec<MonitorDependencyRead>,
}

#[derive(Serialize, ToSchema)]
pub(crate) struct MonitorDependencyGraphNode {
    id: i32,
    name: String,
    last_status: Option<String>,
    is_active: bool,
}

#[derive(Serialize, ToSchema)]
pub(crate) struct MonitorDependencyGraphEdge {
    monitor_id: i32,
    depends_on_monitor_id: i32,
}

#[derive(Serialize, ToSchema)]
pub(crate) struct MonitorDependencyGraph {
    nodes: Vec<MonitorDependencyGraphNode>,
    edges: Vec<MonitorDependencyGraphEdge>,
}

async fn reaches(
    pool: &PgPool,
    org_id: i32,
    start_id: i32,
    goal_id: i32,
) -> Result<bool, ApiError> {
    let mut visited: HashSet<i32> = HashSet::new();
    let mut frontier: Vec<i32> = vec![start_id];
    while let Some(current) = frontier.pop() {
        if current == goal_id {
            return Ok(true);
        }
        if !visited.insert(current) {
            continue;
        }
        let nexts: Vec<i32> = sqlx::query_scalar(
            "SELECT depends_on_monitor_id FROM monitor_dependencies \
             WHERE org_id = $1 AND monitor_id = $2",
        )
        .bind(org_id)
        .bind(current)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
        frontier.extend(nexts);
    }
    Ok(false)
}

/// Resolve both endpoints' names/statuses for a batch of edges in one
/// query (no N+1), sorted by edge id — mirrors Python's `_edge_reads`.
async fn edge_reads(
    pool: &PgPool,
    org_id: i32,
    edges: &[EdgeRow],
) -> Result<Vec<MonitorDependencyRead>, ApiError> {
    if edges.is_empty() {
        return Ok(Vec::new());
    }
    let mut ids: HashSet<i32> = HashSet::new();
    for edge in edges {
        ids.insert(edge.monitor_id);
        ids.insert(edge.depends_on_monitor_id);
    }
    let id_list: Vec<i32> = ids.into_iter().collect();
    let rows = sqlx::query_as::<_, MonitorLite>(
        "SELECT id, name, last_status FROM monitors WHERE id = ANY($1) AND org_id = $2",
    )
    .bind(&id_list)
    .bind(org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let by_id: HashMap<i32, &MonitorLite> = rows.iter().map(|row| (row.id, row)).collect();
    let mut reads: Vec<MonitorDependencyRead> = edges
        .iter()
        .map(|edge| MonitorDependencyRead {
            id: edge.id,
            monitor_id: edge.monitor_id,
            monitor_name: by_id
                .get(&edge.monitor_id)
                .map_or_else(|| "?".to_string(), |row| row.name.clone()),
            depends_on_monitor_id: edge.depends_on_monitor_id,
            depends_on_monitor_name: by_id
                .get(&edge.depends_on_monitor_id)
                .map_or_else(|| "?".to_string(), |row| row.name.clone()),
            depends_on_monitor_status: by_id
                .get(&edge.depends_on_monitor_id)
                .and_then(|row| row.last_status.clone()),
            created_at: edge.created_at,
        })
        .collect();
    reads.sort_by_key(|read| read.id);
    Ok(reads)
}

async fn fetch_edges(
    pool: &PgPool,
    org_id: i32,
    column: &str,
    monitor_id: i32,
) -> Result<Vec<EdgeRow>, ApiError> {
    // `column` is a fixed internal constant, never user input.
    let sql = match column {
        "monitor_id" => {
            "SELECT id, org_id, monitor_id, depends_on_monitor_id, created_at \
             FROM monitor_dependencies WHERE org_id = $1 AND monitor_id = $2 ORDER BY id"
        }
        "depends_on_monitor_id" => {
            "SELECT id, org_id, monitor_id, depends_on_monitor_id, created_at \
             FROM monitor_dependencies WHERE org_id = $1 AND depends_on_monitor_id = $2 \
             ORDER BY id"
        }
        _ => return Err(ApiError::Internal),
    };
    sqlx::query_as::<_, EdgeRow>(sql)
        .bind(org_id)
        .bind(monitor_id)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)
}

async fn pair_exists(
    pool: &PgPool,
    org_id: i32,
    monitor_id: i32,
    depends_on_monitor_id: i32,
) -> Result<bool, ApiError> {
    let found: Option<i32> = sqlx::query_scalar(
        "SELECT id FROM monitor_dependencies \
         WHERE org_id = $1 AND monitor_id = $2 AND depends_on_monitor_id = $3",
    )
    .bind(org_id)
    .bind(monitor_id)
    .bind(depends_on_monitor_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(found.is_some())
}

#[utoipa::path(
    get,
    path = "/api/v1/monitors/{monitor_id}/dependencies",
    operation_id = "list_monitor_dependencies",
    params(
        ("monitor_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "List monitor dependencies", body = MonitorDependencyList),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_monitor_dependencies(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(monitor_id): Path<i32>,
) -> Result<Json<MonitorDependencyList>, ApiError> {
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    get_org_monitor(pool, org_id, monitor_id).await?;
    let upstream = fetch_edges(pool, org_id, "monitor_id", monitor_id).await?;
    let downstream = fetch_edges(pool, org_id, "depends_on_monitor_id", monitor_id).await?;
    Ok(Json(MonitorDependencyList {
        depends_on: edge_reads(pool, org_id, &upstream).await?,
        used_by: edge_reads(pool, org_id, &downstream).await?,
    }))
}

fn req_depends_on_id(body: &Value) -> Result<i32, ApiError> {
    let obj = as_object(body)?;
    let Some(value) = obj.get("depends_on_monitor_id") else {
        return Err(validation_error(
            vec![
                serde_json::json!("body"),
                serde_json::json!("depends_on_monitor_id"),
            ],
            "Field required",
            "missing",
        ));
    };
    let Some(n) = value.as_i64().and_then(|n| i32::try_from(n).ok()) else {
        return Err(validation_error(
            vec![
                serde_json::json!("body"),
                serde_json::json!("depends_on_monitor_id"),
            ],
            "Input should be a valid integer",
            "int_type",
        ));
    };
    if n < 1 {
        return Err(validation_error(
            vec![
                serde_json::json!("body"),
                serde_json::json!("depends_on_monitor_id"),
            ],
            "Input should be greater than or equal to 1",
            "greater_than_equal",
        ));
    }
    Ok(n)
}

#[utoipa::path(
    post,
    path = "/api/v1/monitors/{monitor_id}/dependencies",
    operation_id = "create_monitor_dependency",
    params(
        ("monitor_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Create monitor dependency request"),
    responses(
        (status = 201, description = "Create monitor dependency", body = MonitorDependencyRead),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_monitor_dependency(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(monitor_id): Path<i32>,
    body_bytes: Bytes,
) -> Result<(StatusCode, Json<MonitorDependencyRead>), ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let monitor = get_org_monitor(pool, org_id, monitor_id).await?;
    let body = parse_json_body(&body_bytes)?;
    let target_id = req_depends_on_id(&body)?;
    if target_id == monitor.id {
        return Err(ApiError::unprocessable("A monitor cannot depend on itself"));
    }
    let target = get_org_monitor(pool, org_id, target_id).await?;
    if pair_exists(pool, org_id, monitor.id, target.id).await? {
        return Err(ApiError::conflict(DEPENDENCY_EXISTS));
    }
    if reaches(pool, org_id, target.id, monitor.id).await? {
        return Err(ApiError::unprocessable(
            "This dependency would create a cycle",
        ));
    }
    let mut tx = begin(pool).await?;
    let created = sqlx::query_as::<_, EdgeRow>(
        "INSERT INTO monitor_dependencies (org_id, monitor_id, depends_on_monitor_id) \
         VALUES ($1, $2, $3) RETURNING id, org_id, monitor_id, depends_on_monitor_id, created_at",
    )
    .bind(org_id)
    .bind(monitor.id)
    .bind(target.id)
    .fetch_one(&mut *tx)
    .await
    .map_err(|err| {
        if is_unique_violation(&err) {
            ApiError::conflict(DEPENDENCY_EXISTS)
        } else {
            ApiError::Internal
        }
    })?;
    let ip = request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts);
    record_audit(
        &mut *tx,
        org_id,
        "monitor.dependency.create",
        "monitor",
        Some(&monitor.id.to_string()),
        actor_id(&membership.principal),
        Some(&serde_json::json!({
            "dependency_id": created.id,
            "monitor": monitor.name,
            "depends_on": target.name,
        })),
        ip.as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    let mut reads = edge_reads(pool, org_id, std::slice::from_ref(&created)).await?;
    let read = reads.pop().ok_or_else(|| ApiError::Internal)?;
    Ok((StatusCode::CREATED, Json(read)))
}

fn query_req_int(params: &HashMap<String, String>, field: &str) -> Result<i32, ApiError> {
    let Some(raw) = params.get(field) else {
        return Err(validation_error(
            query_loc(field),
            "Field required",
            "missing",
        ));
    };
    let Ok(n) = raw.parse::<i32>() else {
        return Err(validation_error(
            query_loc(field),
            "Input should be a valid integer",
            "int_type",
        ));
    };
    if n < 1 {
        return Err(validation_error(
            query_loc(field),
            "Input should be greater than or equal to 1",
            "greater_than_equal",
        ));
    }
    Ok(n)
}

#[utoipa::path(
    delete,
    path = "/api/v1/monitors/{monitor_id}/dependencies",
    operation_id = "delete_monitor_dependency",
    params(
        ("monitor_id" = i32, Path),
    ),
    responses(
        (status = 204, description = "Delete monitor dependency"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn delete_monitor_dependency(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(monitor_id): Path<i32>,
    Query(params): Query<HashMap<String, String>>,
) -> Result<StatusCode, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let monitor = get_org_monitor(pool, org_id, monitor_id).await?;
    let depends_on_id = query_req_int(&params, "depends_on_monitor_id")?;
    let edge_id: Option<i32> = sqlx::query_scalar(
        "SELECT id FROM monitor_dependencies \
         WHERE org_id = $1 AND monitor_id = $2 AND depends_on_monitor_id = $3",
    )
    .bind(org_id)
    .bind(monitor.id)
    .bind(depends_on_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let Some(edge_id) = edge_id else {
        return Err(ApiError::not_found(DEPENDENCY_NOT_FOUND));
    };
    let mut tx = begin(pool).await?;
    let ip = request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts);
    record_audit(
        &mut *tx,
        org_id,
        "monitor.dependency.delete",
        "monitor",
        Some(&monitor.id.to_string()),
        actor_id(&membership.principal),
        Some(&serde_json::json!({
            "dependency_id": edge_id,
            "monitor": monitor.id,
            "depends_on_monitor_id": depends_on_id,
        })),
        ip.as_deref(),
    )
    .await?;
    sqlx::query("DELETE FROM monitor_dependencies WHERE id = $1 AND org_id = $2")
        .bind(edge_id)
        .bind(org_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

#[utoipa::path(
    get,
    path = "/api/v1/monitor-dependencies/graph",
    operation_id = "monitor_dependency_graph",
    responses(
        (status = 200, description = "Monitor dependency graph", body = MonitorDependencyGraph),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn monitor_dependency_graph(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<Json<MonitorDependencyGraph>, ApiError> {
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let edges = sqlx::query_as::<_, EdgeRow>(
        "SELECT id, org_id, monitor_id, depends_on_monitor_id, created_at \
         FROM monitor_dependencies WHERE org_id = $1 ORDER BY id",
    )
    .bind(org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let mut involved: HashSet<i32> = HashSet::new();
    for edge in &edges {
        involved.insert(edge.monitor_id);
        involved.insert(edge.depends_on_monitor_id);
    }
    let involved: Vec<i32> = involved.into_iter().collect();
    let node_rows: Vec<GraphNodeRow> = if involved.is_empty() {
        Vec::new()
    } else {
        sqlx::query_as::<_, GraphNodeRow>(
            "SELECT id, name, last_status, is_active FROM monitors \
             WHERE org_id = $1 AND id = ANY($2) ORDER BY id",
        )
        .bind(org_id)
        .bind(&involved)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?
    };
    Ok(Json(MonitorDependencyGraph {
        nodes: node_rows
            .into_iter()
            .map(|row| MonitorDependencyGraphNode {
                id: row.id,
                name: row.name,
                last_status: row.last_status,
                is_active: row.is_active,
            })
            .collect(),
        edges: edges
            .into_iter()
            .map(|edge| MonitorDependencyGraphEdge {
                monitor_id: edge.monitor_id,
                depends_on_monitor_id: edge.depends_on_monitor_id,
            })
            .collect(),
    }))
}
