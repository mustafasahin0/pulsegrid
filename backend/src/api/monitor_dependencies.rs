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
use sqlx::{Executor, FromRow, PgPool, Postgres};
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::is_unique_violation;
use crate::api::deps::CurrentMembership;
use crate::api::monitors::{get_org_monitor, require_writer, MonitorRow};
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

#[derive(Debug, Serialize, ToSchema)]
pub struct MonitorDependencyRead {
    pub id: i32,
    pub monitor_id: i32,
    pub monitor_name: String,
    pub depends_on_monitor_id: i32,
    pub depends_on_monitor_name: String,
    pub depends_on_monitor_status: Option<String>,
    pub created_at: DateTime<Utc>,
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

/// Whether `goal_id` is reachable from `start_id` following
/// `depends_on_monitor_id` edges, org-scoped. Implemented as a single
/// recursive CTE so it runs on either a pool or an open transaction
/// (the copilot write path checks for cycles *inside* its tx, closing
/// the pre-`begin` race the old handlers had).
async fn reaches_exec(
    executor: impl Executor<'_, Database = Postgres>,
    org_id: i32,
    start_id: i32,
    goal_id: i32,
) -> Result<bool, ApiError> {
    let found: Option<bool> = sqlx::query_scalar(
        "WITH RECURSIVE reach(id) AS ( \
             SELECT depends_on_monitor_id FROM monitor_dependencies \
             WHERE org_id = $1 AND monitor_id = $2 \
             UNION \
             SELECT md.depends_on_monitor_id FROM monitor_dependencies md \
             JOIN reach r ON md.monitor_id = r.id WHERE md.org_id = $1 \
         ) SELECT EXISTS(SELECT 1 FROM reach WHERE id = $3)",
    )
    .bind(org_id)
    .bind(start_id)
    .bind(goal_id)
    .fetch_optional(executor)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(found.unwrap_or(false))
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

async fn pair_exists_exec(
    executor: impl Executor<'_, Database = Postgres>,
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
    .fetch_optional(executor)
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

/// Shared write path for dependency creation, used by the copilot
/// `create_monitor_dependency` intent (the only writer since R1).
/// Both endpoints are pre-resolved org-owned `MonitorRow`s; the
/// self/duplicate/cycle rules are enforced *inside* the transaction,
/// the audit is written in-tx, and the read is built from the
/// `RETURNING` row plus the two monitor rows — no pool read after
/// commit.
pub(crate) async fn insert_monitor_dependency_in_tx(
    tx: &mut sqlx::Transaction<'_, Postgres>,
    org_id: i32,
    actor: Option<i32>,
    monitor: &MonitorRow,
    depends_on: &MonitorRow,
    ip: Option<&str>,
) -> Result<MonitorDependencyRead, ApiError> {
    if depends_on.id == monitor.id {
        return Err(ApiError::unprocessable("A monitor cannot depend on itself"));
    }
    if pair_exists_exec(&mut **tx, org_id, monitor.id, depends_on.id).await? {
        return Err(ApiError::conflict(DEPENDENCY_EXISTS));
    }
    if reaches_exec(&mut **tx, org_id, depends_on.id, monitor.id).await? {
        return Err(ApiError::unprocessable(
            "This dependency would create a cycle",
        ));
    }
    let created = sqlx::query_as::<_, EdgeRow>(
        "INSERT INTO monitor_dependencies (org_id, monitor_id, depends_on_monitor_id) \
         VALUES ($1, $2, $3) RETURNING id, org_id, monitor_id, depends_on_monitor_id, created_at",
    )
    .bind(org_id)
    .bind(monitor.id)
    .bind(depends_on.id)
    .fetch_one(&mut **tx)
    .await
    .map_err(|err| {
        if is_unique_violation(&err) {
            ApiError::conflict(DEPENDENCY_EXISTS)
        } else {
            ApiError::Internal
        }
    })?;
    record_audit(
        &mut **tx,
        org_id,
        "monitor.dependency.create",
        "monitor",
        Some(&monitor.id.to_string()),
        actor,
        Some(&serde_json::json!({
            "dependency_id": created.id,
            "monitor": monitor.name,
            "depends_on": depends_on.name,
        })),
        ip,
    )
    .await?;
    Ok(MonitorDependencyRead {
        id: created.id,
        monitor_id: monitor.id,
        monitor_name: monitor.name.clone(),
        depends_on_monitor_id: depends_on.id,
        depends_on_monitor_name: depends_on.name.clone(),
        depends_on_monitor_status: depends_on.last_status.clone(),
        created_at: created.created_at,
    })
}

/// Shared write path for dependency deletion, used by the copilot
/// `delete_monitor_dependency` intent. Finds the edge org-scoped
/// inside the tx (missing → `ApiError::not_found`, mapped to the
/// opaque `target_not_found` by the dispatch), audits in-tx with the
/// same metadata shape the manual handler used, then deletes. Returns
/// the deleted edge id.
pub(crate) async fn delete_monitor_dependency_in_tx(
    tx: &mut sqlx::Transaction<'_, Postgres>,
    org_id: i32,
    actor: Option<i32>,
    monitor: &MonitorRow,
    depends_on_monitor_id: i32,
    ip: Option<&str>,
) -> Result<i32, ApiError> {
    let edge_id: Option<i32> = sqlx::query_scalar(
        "SELECT id FROM monitor_dependencies \
         WHERE org_id = $1 AND monitor_id = $2 AND depends_on_monitor_id = $3",
    )
    .bind(org_id)
    .bind(monitor.id)
    .bind(depends_on_monitor_id)
    .fetch_optional(&mut **tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    let Some(edge_id) = edge_id else {
        return Err(ApiError::not_found(DEPENDENCY_NOT_FOUND));
    };
    record_audit(
        &mut **tx,
        org_id,
        "monitor.dependency.delete",
        "monitor",
        Some(&monitor.id.to_string()),
        actor,
        Some(&serde_json::json!({
            "dependency_id": edge_id,
            "monitor": monitor.id,
            "depends_on_monitor_id": depends_on_monitor_id,
        })),
        ip,
    )
    .await?;
    sqlx::query("DELETE FROM monitor_dependencies WHERE id = $1 AND org_id = $2")
        .bind(edge_id)
        .bind(org_id)
        .execute(&mut **tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    Ok(edge_id)
}

/// 410 for the manual dependency write endpoints (R1). Every
/// principal gets it — no Terraform, config_as_code, worker, or bulk
/// consumer of these routes exists — after `require_writer` (members
/// get 403) and the 404-first org fetch (unknown/foreign ids never
/// leak as 410). Reads, the graph, and suggestions stay live.
pub(crate) fn monitor_dependencies_deprecated() -> ApiError {
    ApiError::gone(
        "Monitor dependencies are deprecated for manual writes: create and remove \
         dependency edges through the AI copilot instead — ask it in natural \
         language on the dashboard (for example, \"make X depend on Y\"). \
         The dependency list, the graph, and the suggestions endpoint remain \
         available until the API is removed — no edges are deleted by this change.",
    )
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
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Resource not found"),
        (status = 410, description = "Manual dependency creation is deprecated; use the AI copilot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_monitor_dependency(
    State(state): State<Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    membership: CurrentMembership,
    Path(monitor_id): Path<i32>,
    _body: Bytes,
) -> Result<(StatusCode, Json<MonitorDependencyRead>), ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    get_org_monitor(pool, org_id, monitor_id).await?;
    // R0/R1: refuse before any body parsing or side effects. Copilot
    // creation goes through `insert_monitor_dependency_in_tx` directly.
    Err(monitor_dependencies_deprecated())
}

#[utoipa::path(
    delete,
    path = "/api/v1/monitors/{monitor_id}/dependencies",
    operation_id = "delete_monitor_dependency",
    params(
        ("monitor_id" = i32, Path),
    ),
    responses(
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Resource not found"),
        (status = 410, description = "Manual dependency deletion is deprecated; use the AI copilot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn delete_monitor_dependency(
    State(state): State<Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    membership: CurrentMembership,
    Path(monitor_id): Path<i32>,
    // The query parameter is intentionally unparsed: the handler refuses
    // before validating any part of the request (see `create` above).
    _query: Query<HashMap<String, String>>,
) -> Result<StatusCode, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    get_org_monitor(pool, org_id, monitor_id).await?;
    Err(monitor_dependencies_deprecated())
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

#[derive(Serialize, ToSchema)]
pub(crate) struct MonitorDependencySuggestion {
    pub monitor_id: i32,
    pub monitor_name: String,
    pub depends_on_monitor_id: i32,
    pub depends_on_monitor_name: String,
    /// `"shared_host"` | `"shared_service"` — the only signals ever
    /// emitted. No check-result correlation: co-failure proves a shared
    /// cause, not a dependency, and false edges suppress real incidents.
    pub signal: String,
    /// The shared host, or the shared service's name.
    pub shared_value: String,
}

#[derive(FromRow)]
struct SuggestionMonitorRow {
    id: i32,
    name: String,
    url: String,
    monitor_type: String,
}

#[derive(FromRow)]
struct SuggestionServiceRow {
    monitor_id: i32,
    service_id: i32,
    service_name: String,
}

/// Host used for the `shared_host` signal. http/https/tcp/grpc/udp
/// monitors carry a URL; `dns`-type monitors store a bare hostname in
/// `url`. Anything unparseable never matches.
fn suggestion_host(monitor_type: &str, url: &str) -> Option<String> {
    let trimmed = url.trim();
    if trimmed.is_empty() {
        return None;
    }
    if monitor_type == "dns" {
        return (!trimmed.contains('/')).then(|| trimmed.to_lowercase());
    }
    url::Url::parse(trimmed)
        .ok()
        .and_then(|parsed| parsed.host_str().map(str::to_lowercase))
}

/// Read-only, computed dependency suggestions for the org. Emits only
/// stated, inspectable signals — a shared service first, then a shared
/// host — for ordered pairs that have no existing edge in either
/// direction considered (an existing edge in the same direction
/// suppresses the suggestion; the reverse direction stays suggestible
/// and the copilot's cycle check is the write-time guard). Deterministic
/// order by `(monitor_id, depends_on_monitor_id)`, capped at 50. Never
/// stored, never auto-applied, no audit, no cycle check.
#[utoipa::path(
    get,
    path = "/api/v1/monitor-dependencies/suggestions",
    operation_id = "monitor_dependency_suggestions",
    responses(
        (status = 200, description = "Suggested monitor dependencies", body = Vec<MonitorDependencySuggestion>),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn monitor_dependency_suggestions(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<Json<Vec<MonitorDependencySuggestion>>, ApiError> {
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let monitors = sqlx::query_as::<_, SuggestionMonitorRow>(
        "SELECT id, name, url, monitor_type FROM monitors \
         WHERE org_id = $1 AND is_active = true ORDER BY id",
    )
    .bind(org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let service_rows = sqlx::query_as::<_, SuggestionServiceRow>(
        "SELECT sm.monitor_id, s.id AS service_id, s.name AS service_name \
         FROM service_monitors sm JOIN services s ON s.id = sm.service_id \
         WHERE s.org_id = $1 ORDER BY s.id",
    )
    .bind(org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let mut services_by_monitor: HashMap<i32, Vec<(i32, String)>> = HashMap::new();
    for row in service_rows {
        services_by_monitor
            .entry(row.monitor_id)
            .or_default()
            .push((row.service_id, row.service_name));
    }
    let existing: HashSet<(i32, i32)> = sqlx::query_as::<_, (i32, i32)>(
        "SELECT monitor_id, depends_on_monitor_id FROM monitor_dependencies WHERE org_id = $1",
    )
    .bind(org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .into_iter()
    .collect();

    let mut suggestions: Vec<MonitorDependencySuggestion> = Vec::new();
    for monitor in &monitors {
        for depends_on in &monitors {
            if monitor.id == depends_on.id
                || existing.contains(&(monitor.id, depends_on.id))
                || suggestions.len() >= 50
            {
                continue;
            }
            if let Some((_, shared_value)) = services_by_monitor
                .get(&monitor.id)
                .into_iter()
                .flatten()
                .find(|(service_id, _)| {
                    services_by_monitor
                        .get(&depends_on.id)
                        .is_some_and(|services| {
                            services.iter().any(|(other_id, _)| other_id == service_id)
                        })
                })
            {
                suggestions.push(MonitorDependencySuggestion {
                    monitor_id: monitor.id,
                    monitor_name: monitor.name.clone(),
                    depends_on_monitor_id: depends_on.id,
                    depends_on_monitor_name: depends_on.name.clone(),
                    signal: "shared_service".to_string(),
                    shared_value: shared_value.clone(),
                });
                continue;
            }
            if let (Some(host_a), Some(host_b)) = (
                suggestion_host(&monitor.monitor_type, &monitor.url),
                suggestion_host(&depends_on.monitor_type, &depends_on.url),
            ) {
                if host_a == host_b {
                    suggestions.push(MonitorDependencySuggestion {
                        monitor_id: monitor.id,
                        monitor_name: monitor.name.clone(),
                        depends_on_monitor_id: depends_on.id,
                        depends_on_monitor_name: depends_on.name.clone(),
                        signal: "shared_host".to_string(),
                        shared_value: host_a,
                    });
                }
            }
        }
    }
    Ok(Json(suggestions))
}
