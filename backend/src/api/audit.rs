//! Audit-log writer and read endpoint, ported from
//! `backend/app/api/v1/audit.py`.
//!
//! `record_audit` stages a row on the caller's executor without
//! committing — the mutation and its audit entry commit together, and
//! an empty metadata object is stored as NULL (Python's `if metadata`).
//! Secrets are never written: callers pass only names, scopes, roles,
//! and emails (mirroring Python's redaction discipline).

use std::collections::HashMap;
use std::sync::Arc;

use axum::{
    extract::{Query, State},
    Json,
};
use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use serde_json::Value;
use sqlx::FromRow;
use utoipa::ToSchema;

use crate::api::deps::{require_role, CurrentMembership};
use crate::api::validation::validation_error;
use crate::error::ApiError;
use crate::state::AppState;

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct AuditLogRead {
    pub id: i32,
    pub org_id: i32,
    pub actor_user_id: Option<i32>,
    pub action: String,
    pub resource_type: String,
    pub resource_id: Option<String>,
    pub metadata: Option<Value>,
    pub ip_address: Option<String>,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct AuditLogListResponse {
    pub items: Vec<AuditLogRead>,
    pub total: i64,
    pub limit: i64,
    pub offset: i64,
}

#[derive(Debug, FromRow)]
struct AuditRow {
    id: i32,
    org_id: i32,
    actor_user_id: Option<i32>,
    action: String,
    resource_type: String,
    resource_id: Option<String>,
    metadata_json: Option<String>,
    ip_address: Option<String>,
    created_at: DateTime<Utc>,
}

fn to_read(row: AuditRow) -> AuditLogRead {
    AuditLogRead {
        id: row.id,
        org_id: row.org_id,
        actor_user_id: row.actor_user_id,
        action: row.action,
        resource_type: row.resource_type,
        resource_id: row.resource_id,
        // Unparseable metadata degrades to None, mirroring Python's _read.
        metadata: row
            .metadata_json
            .and_then(|raw| serde_json::from_str(&raw).ok()),
        ip_address: row.ip_address,
        created_at: row.created_at,
    }
}

/// Stage an audit row on `executor` (a pool or transaction) without
/// committing. `resource_id` is stringified; an empty metadata object
/// is stored as NULL.
#[allow(clippy::too_many_arguments)]
pub async fn record_audit<'a, E>(
    executor: E,
    org_id: i32,
    action: &str,
    resource_type: &str,
    resource_id: Option<&str>,
    actor_user_id: Option<i32>,
    metadata: Option<&Value>,
    ip_address: Option<&str>,
) -> Result<(), ApiError>
where
    E: sqlx::Executor<'a, Database = sqlx::Postgres>,
{
    let metadata_json = match metadata {
        Some(Value::Object(map)) if map.is_empty() => None,
        Some(value) => Some(value.to_string()),
        None => None,
    };
    sqlx::query(
        "INSERT INTO audit_logs \
         (org_id, actor_user_id, action, resource_type, resource_id, metadata_json, ip_address) \
         VALUES ($1, $2, $3, $4, $5, $6, $7)",
    )
    .bind(org_id)
    .bind(actor_user_id)
    .bind(action)
    .bind(resource_type)
    .bind(resource_id)
    .bind(metadata_json)
    .bind(ip_address)
    .execute(executor)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(())
}

fn query_param_error(field: &str, msg: &str, typ: &str) -> ApiError {
    validation_error(
        vec![serde_json::json!("query"), serde_json::json!(field)],
        msg,
        typ,
    )
}

fn parse_query_int(
    params: &HashMap<String, String>,
    field: &str,
    default: i64,
) -> Result<i64, ApiError> {
    let Some(raw) = params.get(field) else {
        return Ok(default);
    };
    // Python's Query(ge=...) rejects floats and non-numeric values the
    // same way; i64 parse covers both.
    raw.parse::<i64>()
        .map_err(|_| query_param_error(field, "Input should be a valid integer", "int_parsing"))
}

#[utoipa::path(
    get,
    path = "/api/v1/audit-logs",
    operation_id = "list_audit_logs",
    params(
        ("limit" = Option<i64>, Query, description = "Page size (1-200, default 50)"),
        ("offset" = Option<i64>, Query, description = "Row offset (default 0)"),
        ("action" = Option<String>, Query, description = "Exact action filter"),
        ("resource_type" = Option<String>, Query, description = "Exact resource_type filter"),
    ),
    responses(
        (status = 200, description = "Audit log page", body = AuditLogListResponse),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn list_audit_logs(
    State(state): State<Arc<AppState>>,
    Query(params): Query<HashMap<String, String>>,
    CurrentMembership { membership, .. }: CurrentMembership,
) -> Result<Json<AuditLogListResponse>, ApiError> {
    require_role(&membership, &["owner", "admin"])?;
    let pool = state.require_pool()?;
    let limit = parse_query_int(&params, "limit", 50)?;
    if limit < 1 {
        return Err(query_param_error(
            "limit",
            "Input should be greater than or equal to 1",
            "greater_than_equal",
        ));
    }
    if limit > 200 {
        return Err(query_param_error(
            "limit",
            "Input should be less than or equal to 200",
            "less_than_equal",
        ));
    }
    let offset = parse_query_int(&params, "offset", 0)?;
    if offset < 0 {
        return Err(query_param_error(
            "offset",
            "Input should be greater than or equal to 0",
            "greater_than_equal",
        ));
    }
    // Empty-string filters are falsy in Python (`if action:`) — no filter.
    let action = params.get("action").filter(|v| !v.is_empty());
    let resource_type = params.get("resource_type").filter(|v| !v.is_empty());

    let total: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM audit_logs WHERE org_id = $1 \
         AND ($2::text IS NULL OR action = $2) \
         AND ($3::text IS NULL OR resource_type = $3)",
    )
    .bind(membership.org_id)
    .bind(action)
    .bind(resource_type)
    .fetch_one(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let rows = sqlx::query_as::<_, AuditRow>(
        "SELECT id, org_id, actor_user_id, action, resource_type, resource_id, \
         metadata_json, ip_address, created_at FROM audit_logs \
         WHERE org_id = $1 \
         AND ($2::text IS NULL OR action = $2) \
         AND ($3::text IS NULL OR resource_type = $3) \
         ORDER BY created_at DESC, id DESC LIMIT $4 OFFSET $5",
    )
    .bind(membership.org_id)
    .bind(action)
    .bind(resource_type)
    .bind(limit)
    .bind(offset)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(AuditLogListResponse {
        items: rows.into_iter().map(to_read).collect(),
        total,
        limit,
        offset,
    }))
}
