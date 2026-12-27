//! Third-party dependency tracking, ported from
//! `backend/app/api/v1/external_dependencies.py` (V8.2). CRUD plus a
//! status endpoint that records every transition in
//! `external_dependency_events`, a newest-first history, and an
//! org-wide per-status summary. `status_url` is rendered as a link in
//! the dashboard, so it is restricted to http(s) URLs (#81); it is
//! never probed server-side, so no SSRF check applies.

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
use serde_json::{json, Value};
use sqlx::{FromRow, Postgres, QueryBuilder};
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::deps::CurrentMembership;
use crate::api::monitors::require_writer;
use crate::api::validation::{
    as_object, field_present, opt_string, parse_json_body, req_string_len, require_http_url,
    validation_error,
};
use crate::error::ApiError;
use crate::state::AppState;

fn loc(field: &str) -> Vec<Value> {
    vec![json!("body"), json!(field)]
}

const NOT_FOUND: &str = "External dependency not found";
const DEPENDENCY_STATUSES: [&str; 4] = ["operational", "degraded", "outage", "maintenance"];

const COLUMNS: &str = "id, org_id, name, provider, status_url, current_status, \
     last_checked_at, last_note, created_at";

#[derive(Debug, Clone, FromRow)]
struct DependencyRow {
    id: i32,
    org_id: i32,
    name: String,
    provider: String,
    status_url: Option<String>,
    current_status: String,
    last_checked_at: Option<DateTime<Utc>>,
    last_note: Option<String>,
    created_at: DateTime<Utc>,
}

#[derive(Serialize, ToSchema)]
pub(crate) struct DependencyRead {
    id: i32,
    org_id: i32,
    name: String,
    provider: String,
    status_url: Option<String>,
    current_status: String,
    last_checked_at: Option<DateTime<Utc>>,
    last_note: Option<String>,
    created_at: DateTime<Utc>,
}

fn dependency_read(row: &DependencyRow) -> DependencyRead {
    DependencyRead {
        id: row.id,
        org_id: row.org_id,
        name: row.name.clone(),
        provider: row.provider.clone(),
        status_url: row.status_url.clone(),
        current_status: row.current_status.clone(),
        last_checked_at: row.last_checked_at,
        last_note: row.last_note.clone(),
        created_at: row.created_at,
    }
}

#[derive(Debug, Clone, FromRow)]
struct EventRow {
    id: i32,
    dependency_id: i32,
    previous_status: String,
    new_status: String,
    note: Option<String>,
    recorded_at: DateTime<Utc>,
}

#[derive(Serialize, ToSchema)]
pub(crate) struct DependencyEventRead {
    id: i32,
    dependency_id: i32,
    previous_status: String,
    new_status: String,
    note: Option<String>,
    recorded_at: DateTime<Utc>,
}

fn event_read(row: &EventRow) -> DependencyEventRead {
    DependencyEventRead {
        id: row.id,
        dependency_id: row.dependency_id,
        previous_status: row.previous_status.clone(),
        new_status: row.new_status.clone(),
        note: row.note.clone(),
        recorded_at: row.recorded_at,
    }
}

#[derive(Serialize, ToSchema)]
pub(crate) struct DependencySummary {
    total: i64,
    operational: i64,
    degraded: i64,
    outage: i64,
    maintenance: i64,
}

async fn get_org_dependency<'q, E>(
    executor: E,
    org_id: i32,
    dependency_id: i32,
) -> Result<DependencyRow, ApiError>
where
    E: sqlx::PgExecutor<'q>,
{
    sqlx::query_as::<_, DependencyRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {COLUMNS} FROM external_dependencies WHERE id = $1 AND org_id = $2"
    )))
    .bind(dependency_id)
    .bind(org_id)
    .fetch_optional(executor)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found(NOT_FOUND))
}

/// `status_url` is optional and nullable: absent or explicit `null`
/// yields `None`, otherwise it must be an http(s) URL.
fn status_url(body: &Value) -> Result<Option<String>, ApiError> {
    let Some(value) = as_object(body)?.get("status_url") else {
        return Ok(None);
    };
    if value.is_null() {
        return Ok(None);
    }
    let Some(text) = value.as_str() else {
        return Err(validation_error(
            loc("status_url"),
            "Input should be a valid string",
            "string_type",
        ));
    };
    if text.chars().count() > 500 {
        return Err(validation_error(
            loc("status_url"),
            "String should have at most 500 characters",
            "string_too_long",
        ));
    }
    Ok(Some(require_http_url("status_url", text)?))
}

#[utoipa::path(
    get,
    path = "/api/v1/external-dependencies/summary",
    operation_id = "dependency_summary",
    responses(
        (status = 200, description = "Dependency summary", body = DependencySummary),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn dependency_summary(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<Json<DependencySummary>, ApiError> {
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, (String, i64)>(
        "SELECT current_status, count(*) FROM external_dependencies \
         WHERE org_id = $1 GROUP BY current_status",
    )
    .bind(membership.membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let mut counts = [0i64; 4];
    let mut total = 0i64;
    for (status, count) in rows {
        total += count;
        if let Some(idx) = DEPENDENCY_STATUSES.iter().position(|s| *s == status) {
            counts[idx] = count;
        }
    }
    Ok(Json(DependencySummary {
        total,
        operational: counts[0],
        degraded: counts[1],
        outage: counts[2],
        maintenance: counts[3],
    }))
}

#[utoipa::path(
    get,
    path = "/api/v1/external-dependencies",
    operation_id = "list_dependencies",
    responses(
        (status = 200, description = "List dependencies", body = Vec<DependencyRead>),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_dependencies(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<Json<Vec<DependencyRead>>, ApiError> {
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, DependencyRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {COLUMNS} FROM external_dependencies WHERE org_id = $1 ORDER BY id"
    )))
    .bind(membership.membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(rows.iter().map(dependency_read).collect()))
}

#[utoipa::path(
    post,
    path = "/api/v1/external-dependencies",
    operation_id = "create_dependency",
    request_body(content = serde_json::Value, description = "Create dependency request"),
    responses(
        (status = 201, description = "Create dependency", body = DependencyRead),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_dependency(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    body: Bytes,
) -> Result<(StatusCode, Json<DependencyRead>), ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let body = parse_json_body(&body)?;
    let name = req_string_len(&body, "name", 1, 120)?;
    let provider = match as_object(&body)?.get("provider") {
        None | Some(Value::Null) => "custom".to_string(),
        Some(value) => {
            let text = value.as_str().ok_or_else(|| {
                validation_error(
                    loc("provider"),
                    "Input should be a valid string",
                    "string_type",
                )
            })?;
            if text.chars().count() < 1 {
                return Err(validation_error(
                    loc("provider"),
                    "String should have at least 1 character",
                    "string_too_short",
                ));
            }
            if text.chars().count() > 30 {
                return Err(validation_error(
                    loc("provider"),
                    "String should have at most 30 characters",
                    "string_too_long",
                ));
            }
            text.to_string()
        }
    };
    let url = status_url(&body)?;

    let mut tx = begin(pool).await?;
    let row = sqlx::query_as::<_, DependencyRow>(sqlx::AssertSqlSafe(format!(
        "INSERT INTO external_dependencies (org_id, name, provider, status_url) \
         VALUES ($1, $2, $3, $4) RETURNING {COLUMNS}"
    )))
    .bind(membership.membership.org_id)
    .bind(&name)
    .bind(&provider)
    .bind(&url)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        membership.membership.org_id,
        "external_dependency.create",
        "external_dependency",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({"name": name, "provider": provider})),
        request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok((StatusCode::CREATED, Json(dependency_read(&row))))
}

#[utoipa::path(
    get,
    path = "/api/v1/external-dependencies/{dependency_id}",
    operation_id = "get_dependency",
    params(
        ("dependency_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Get dependency", body = DependencyRead),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn get_dependency(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(dependency_id): Path<i32>,
) -> Result<Json<DependencyRead>, ApiError> {
    let pool = state.require_pool()?;
    let row = get_org_dependency(pool, membership.membership.org_id, dependency_id).await?;
    Ok(Json(dependency_read(&row)))
}

#[utoipa::path(
    patch,
    path = "/api/v1/external-dependencies/{dependency_id}",
    operation_id = "update_dependency",
    params(
        ("dependency_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Update dependency request"),
    responses(
        (status = 200, description = "Update dependency", body = DependencyRead),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn update_dependency(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(dependency_id): Path<i32>,
    body: Bytes,
) -> Result<Json<DependencyRead>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let body = parse_json_body(&body)?;
    as_object(&body)?;
    for field in ["name", "provider"] {
        if field_present(&body, field) && body[field].is_null() {
            return Err(ApiError::unprocessable(format!("{field} cannot be null")));
        }
    }
    let name = match as_object(&body)?.get("name") {
        None | Some(Value::Null) => None,
        Some(_) => Some(req_string_len(&body, "name", 1, 120)?),
    };
    let provider = match as_object(&body)?.get("provider") {
        None | Some(Value::Null) => None,
        Some(_) => Some(req_string_len(&body, "provider", 1, 30)?),
    };
    let url = status_url(&body)?;
    let note = if field_present(&body, "last_note") {
        Some(opt_string(&body, "last_note", Some(2000))?)
    } else {
        None
    };

    let mut tx = begin(pool).await?;
    let mut qb = QueryBuilder::<Postgres>::new("UPDATE external_dependencies SET ");
    let mut changed: Vec<&str> = Vec::new();
    if let Some(name) = name {
        qb.push("name = ").push_bind(name);
        changed.push("name");
    }
    if let Some(provider) = provider {
        if !changed.is_empty() {
            qb.push(", ");
        }
        qb.push("provider = ").push_bind(provider);
        changed.push("provider");
    }
    if field_present(&body, "status_url") {
        if !changed.is_empty() {
            qb.push(", ");
        }
        qb.push("status_url = ").push_bind(url);
        changed.push("status_url");
    }
    if let Some(note) = note {
        if !changed.is_empty() {
            qb.push(", ");
        }
        qb.push("last_note = ").push_bind(note);
        changed.push("last_note");
    }
    if changed.is_empty() {
        // No fields to update: still return the current row (Python
        // applies an empty exclude_unset dump as a no-op commit).
        let row = get_org_dependency(&mut *tx, membership.membership.org_id, dependency_id).await?;
        record_audit(
            &mut *tx,
            membership.membership.org_id,
            "external_dependency.update",
            "external_dependency",
            Some(&row.id.to_string()),
            actor_id(&membership.principal),
            Some(&json!({"changed": changed})),
            request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts).as_deref(),
        )
        .await?;
        tx.commit().await.map_err(|_| ApiError::Internal)?;
        return Ok(Json(dependency_read(&row)));
    }
    qb.push(" WHERE id = ").push_bind(dependency_id);
    qb.push(" AND org_id = ")
        .push_bind(membership.membership.org_id);
    qb.push(format!(" RETURNING {COLUMNS}"));
    let row = qb
        .build_query_as::<DependencyRow>()
        .fetch_optional(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?
        .ok_or_else(|| ApiError::not_found(NOT_FOUND))?;
    changed.sort_unstable();
    record_audit(
        &mut *tx,
        membership.membership.org_id,
        "external_dependency.update",
        "external_dependency",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({"changed": changed})),
        request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(dependency_read(&row)))
}

#[utoipa::path(
    delete,
    path = "/api/v1/external-dependencies/{dependency_id}",
    operation_id = "delete_dependency",
    params(
        ("dependency_id" = i32, Path),
    ),
    responses(
        (status = 204, description = "Delete dependency"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn delete_dependency(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(dependency_id): Path<i32>,
) -> Result<StatusCode, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let mut tx = begin(pool).await?;
    let row = get_org_dependency(&mut *tx, membership.membership.org_id, dependency_id).await?;
    record_audit(
        &mut *tx,
        membership.membership.org_id,
        "external_dependency.delete",
        "external_dependency",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({"name": row.name, "provider": row.provider})),
        request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts).as_deref(),
    )
    .await?;
    sqlx::query("DELETE FROM external_dependencies WHERE id = $1")
        .bind(row.id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

#[utoipa::path(
    post,
    path = "/api/v1/external-dependencies/{dependency_id}/status",
    operation_id = "update_dependency_status",
    params(
        ("dependency_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Update dependency status request"),
    responses(
        (status = 201, description = "Update dependency status", body = DependencyRead),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn update_dependency_status(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(dependency_id): Path<i32>,
    body: Bytes,
) -> Result<Json<DependencyRead>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let body = parse_json_body(&body)?;
    let status = as_object(&body)?
        .get("status")
        .and_then(Value::as_str)
        .ok_or_else(|| validation_error(loc("status"), "Field required", "missing"))?;
    if !DEPENDENCY_STATUSES.contains(&status) {
        return Err(validation_error(
            loc("status"),
            &format!("Input should be one of: {}", DEPENDENCY_STATUSES.join(", ")),
            "enum",
        ));
    }
    let note = opt_string(&body, "note", Some(2000))?;

    let mut tx = begin(pool).await?;
    let row = get_org_dependency(&mut *tx, membership.membership.org_id, dependency_id).await?;
    let previous = row.current_status.clone();
    let now = Utc::now();
    sqlx::query(
        "UPDATE external_dependencies \
         SET current_status = $2, last_checked_at = $3, last_note = $4 \
         WHERE id = $1",
    )
    .bind(row.id)
    .bind(status)
    .bind(now)
    .bind(&note)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    sqlx::query(
        "INSERT INTO external_dependency_events \
         (dependency_id, previous_status, new_status, note) VALUES ($1, $2, $3, $4)",
    )
    .bind(row.id)
    .bind(&previous)
    .bind(status)
    .bind(&note)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        membership.membership.org_id,
        "external_dependency.status_update",
        "external_dependency",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({"previous_status": previous, "new_status": status, "note": note})),
        request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts).as_deref(),
    )
    .await?;
    let updated = get_org_dependency(&mut *tx, membership.membership.org_id, row.id).await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(dependency_read(&updated)))
}

#[utoipa::path(
    get,
    path = "/api/v1/external-dependencies/{dependency_id}/events",
    operation_id = "list_dependency_events",
    params(
        ("dependency_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "List dependency events", body = Vec<DependencyEventRead>),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_dependency_events(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(dependency_id): Path<i32>,
) -> Result<Json<Vec<DependencyEventRead>>, ApiError> {
    let pool = state.require_pool()?;
    // Verify org ownership of the dependency before exposing its history.
    get_org_dependency(pool, membership.membership.org_id, dependency_id).await?;
    let rows = sqlx::query_as::<_, EventRow>(
        "SELECT id, dependency_id, previous_status, new_status, note, recorded_at \
         FROM external_dependency_events WHERE dependency_id = $1 \
         ORDER BY recorded_at DESC, id DESC",
    )
    .bind(dependency_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(rows.iter().map(event_read).collect()))
}
