//! Port of `backend/app/api/v1/silences.py` (V6.1 alert silences).
//!
//! A silence suppresses incident alert dispatch while its window is
//! active (`starts_at <= now <= ends_at` and `is_active`). Mutations are
//! writer-gated and audited; every lookup is org-scoped.

use std::net::SocketAddr;

use axum::extract::{ConnectInfo, Path, State};
use axum::http::{HeaderMap, StatusCode};
use axum::response::IntoResponse;
use chrono::{DateTime, Utc};
use serde::Serialize;
use serde_json::{json, Value};
use sqlx::FromRow;
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::deps::CurrentMembership;
use crate::api::monitors::require_writer;
use crate::api::validation::{
    as_object, field_present, opt_bool, opt_enum, opt_int_range, opt_string_len, parse_json_body,
    range_violation, reject_explicit_nulls, req_datetime, req_string_len,
};
use crate::error::ApiError;
use crate::state::AppState;

const SEVERITIES: [&str; 3] = ["critical", "major", "minor"];

fn audit_ip(
    headers: &HeaderMap,
    peer: SocketAddr,
    state: &std::sync::Arc<AppState>,
) -> Option<String> {
    request_client_ip(headers, Some(peer), &state.config.trusted_proxy_hosts)
}

#[derive(Debug, Clone, Serialize, ToSchema, FromRow)]
pub struct SilenceRow {
    pub id: i32,
    pub org_id: i32,
    pub name: String,
    pub monitor_id: Option<i32>,
    pub match_severity: Option<String>,
    pub reason: Option<String>,
    pub starts_at: DateTime<Utc>,
    pub ends_at: DateTime<Utc>,
    pub is_active: bool,
    pub suppressed_count: i32,
    pub created_by_id: Option<i32>,
    pub created_at: DateTime<Utc>,
}

const COLUMNS: &str = "id, org_id, name, monitor_id, match_severity, reason, starts_at, ends_at, \
     is_active, suppressed_count, created_by_id, created_at";

async fn get_org_silence<E>(
    executor: E,
    org_id: i32,
    silence_id: i32,
) -> Result<SilenceRow, ApiError>
where
    E: sqlx::PgExecutor<'static>,
{
    sqlx::query_as::<_, SilenceRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {COLUMNS} FROM alert_silences WHERE id = $1 AND org_id = $2"
    )))
    .bind(silence_id)
    .bind(org_id)
    .fetch_optional(executor)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Silence not found"))
}

async fn check_monitor<'a, E>(
    executor: E,
    org_id: i32,
    monitor_id: Option<i32>,
) -> Result<(), ApiError>
where
    E: sqlx::Executor<'a, Database = sqlx::Postgres>,
{
    if let Some(monitor_id) = monitor_id {
        let found: Option<bool> = sqlx::query_scalar(
            "SELECT EXISTS(SELECT 1 FROM monitors WHERE id = $1 AND org_id = $2)",
        )
        .bind(monitor_id)
        .bind(org_id)
        .fetch_one(executor)
        .await
        .map_err(|_| ApiError::Internal)?;
        if !found.unwrap_or(false) {
            return Err(ApiError::not_found("Monitor not found"));
        }
    }
    Ok(())
}

#[utoipa::path(
    get,
    path = "/api/v1/silences",
    operation_id = "list_silences",
    responses(
        (status = 200, description = "List silences"),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_silences(
    State(state): State<std::sync::Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, SilenceRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {COLUMNS} FROM alert_silences WHERE org_id = $1 \
         ORDER BY starts_at DESC, id DESC"
    )))
    .bind(membership.membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(axum::Json(rows))
}

#[utoipa::path(
    get,
    path = "/api/v1/silences/active",
    operation_id = "list_active_silences",
    responses(
        (status = 200, description = "List active silences"),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_active_silences(
    State(state): State<std::sync::Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    let pool = state.require_pool()?;
    let now = Utc::now();
    let rows = sqlx::query_as::<_, SilenceRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {COLUMNS} FROM alert_silences \
         WHERE org_id = $1 AND is_active IS TRUE AND starts_at <= $2 AND ends_at >= $2 \
         ORDER BY ends_at ASC"
    )))
    .bind(membership.membership.org_id)
    .bind(now)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(axum::Json(rows))
}

#[utoipa::path(
    post,
    path = "/api/v1/silences",
    operation_id = "create_silence",
    request_body(content = serde_json::Value, description = "Create silence request"),
    responses(
        (status = 200, description = "Create silence"),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_silence(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    body: axum::body::Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let parsed = parse_json_body(&body)?;
    let name = req_string_len(&parsed, "name", 1, 120)?;
    let monitor_id = opt_int_range(&parsed, "monitor_id", None, None)?.map(|v| v as i32);
    let match_severity = opt_enum(&parsed, "match_severity", &SEVERITIES)?;
    let reason = opt_string_len(&parsed, "reason", None, Some(500))?;
    let starts_at = req_datetime(&parsed, "starts_at")?;
    let ends_at = req_datetime(&parsed, "ends_at")?;
    if ends_at <= starts_at {
        return Err(range_violation("ends_at must be after starts_at"));
    }
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let mut tx = begin(pool).await?;
    let row = insert_silence_in_tx(
        &mut tx,
        org_id,
        membership.membership.user_id,
        actor_id(&membership.principal),
        &name,
        monitor_id,
        match_severity.as_deref(),
        reason.as_deref(),
        starts_at,
        ends_at,
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok((StatusCode::CREATED, axum::Json(row)))
}

/// Insert one silence inside the caller's transaction, including the
/// org-scoped monitor check and the audit row, so the HTTP handler and
/// the copilot executor share one write path. `created_by` is the
/// membership's user id (as the handler always used); `actor` is the
/// audit actor.
#[allow(clippy::too_many_arguments)]
pub(crate) async fn insert_silence_in_tx(
    tx: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    org_id: i32,
    created_by: Option<i32>,
    actor: Option<i32>,
    name: &str,
    monitor_id: Option<i32>,
    match_severity: Option<&str>,
    reason: Option<&str>,
    starts_at: DateTime<Utc>,
    ends_at: DateTime<Utc>,
    ip: Option<&str>,
) -> Result<SilenceRow, ApiError> {
    check_monitor(&mut **tx, org_id, monitor_id).await?;
    let row: SilenceRow = sqlx::query_as(sqlx::AssertSqlSafe(format!(
        "INSERT INTO alert_silences (org_id, name, monitor_id, match_severity, reason, \
         starts_at, ends_at, is_active, suppressed_count, created_by_id, created_at) \
         VALUES ($1, $2, $3, $4, $5, $6, $7, TRUE, 0, $8, now()) RETURNING {COLUMNS}"
    )))
    .bind(org_id)
    .bind(name)
    .bind(monitor_id)
    .bind(match_severity)
    .bind(reason)
    .bind(starts_at)
    .bind(ends_at)
    .bind(created_by)
    .fetch_one(&mut **tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut **tx,
        org_id,
        "silence.create",
        "alert_silence",
        Some(&row.id.to_string()),
        actor,
        Some(&json!({
            "name": row.name,
            "monitor_id": row.monitor_id,
            "match_severity": row.match_severity,
        })),
        ip,
    )
    .await?;
    Ok(row)
}

#[utoipa::path(
    patch,
    path = "/api/v1/silences/{silence_id}",
    operation_id = "update_silence",
    params(
        ("silence_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Update silence request"),
    responses(
        (status = 200, description = "Update silence"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn update_silence(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(silence_id): Path<i32>,
    membership: CurrentMembership,
    body: axum::body::Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let parsed = parse_json_body(&body)?;
    reject_explicit_nulls(&parsed, &["name", "is_active"])?;
    let obj = as_object(&parsed)?;
    let name = if field_present(&parsed, "name") {
        opt_string_len(&parsed, "name", Some(1), Some(120))?
    } else {
        None
    };
    let monitor_id = if field_present(&parsed, "monitor_id") {
        opt_int_range(&parsed, "monitor_id", None, None)?.map(|v| v as i32)
    } else {
        None
    };
    let match_severity = if field_present(&parsed, "match_severity") {
        opt_enum(&parsed, "match_severity", &SEVERITIES)?
    } else {
        None
    };
    let reason = if field_present(&parsed, "reason") {
        opt_string_len(&parsed, "reason", None, Some(500))?
    } else {
        None
    };
    let starts_at = if field_present(&parsed, "starts_at") {
        match obj.get("starts_at") {
            Some(Value::Null) => None,
            Some(value) => Some(crate::api::validation::parse_datetime_value(
                "starts_at",
                value,
            )?),
            None => None,
        }
    } else {
        None
    };
    let ends_at = if field_present(&parsed, "ends_at") {
        match obj.get("ends_at") {
            Some(Value::Null) => None,
            Some(value) => Some(crate::api::validation::parse_datetime_value(
                "ends_at", value,
            )?),
            None => None,
        }
    } else {
        None
    };
    let is_active = if field_present(&parsed, "is_active") {
        opt_bool(&parsed, "is_active")?
    } else {
        None
    };

    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    if field_present(&parsed, "monitor_id") {
        check_monitor(pool, org_id, monitor_id).await?;
    }
    let current = get_org_silence(pool, org_id, silence_id).await?;
    let new_name = name.unwrap_or_else(|| current.name.clone());
    let new_monitor_id = if field_present(&parsed, "monitor_id") {
        monitor_id
    } else {
        current.monitor_id
    };
    let new_match_severity = if field_present(&parsed, "match_severity") {
        match_severity
    } else {
        current.match_severity.clone()
    };
    let new_reason = if field_present(&parsed, "reason") {
        reason
    } else {
        current.reason.clone()
    };
    let new_starts_at = starts_at.unwrap_or(current.starts_at);
    let new_ends_at = ends_at.unwrap_or(current.ends_at);
    let new_is_active = is_active.unwrap_or(current.is_active);
    if new_ends_at <= new_starts_at {
        return Err(ApiError::unprocessable("ends_at must be after starts_at"));
    }
    let mut changed: Vec<&str> = Vec::new();
    if field_present(&parsed, "name") {
        changed.push("name");
    }
    if field_present(&parsed, "monitor_id") {
        changed.push("monitor_id");
    }
    if field_present(&parsed, "match_severity") {
        changed.push("match_severity");
    }
    if field_present(&parsed, "reason") {
        changed.push("reason");
    }
    if obj.get("starts_at").is_some_and(|v| !v.is_null()) {
        changed.push("starts_at");
    }
    if obj.get("ends_at").is_some_and(|v| !v.is_null()) {
        changed.push("ends_at");
    }
    if field_present(&parsed, "is_active") {
        changed.push("is_active");
    }
    changed.sort_unstable();

    let mut tx = begin(pool).await?;
    let row: SilenceRow = sqlx::query_as(sqlx::AssertSqlSafe(format!(
        "UPDATE alert_silences SET name = $2, monitor_id = $3, match_severity = $4, \
         reason = $5, starts_at = $6, ends_at = $7, is_active = $8 \
         WHERE id = $1 AND org_id = $9 RETURNING {COLUMNS}"
    )))
    .bind(current.id)
    .bind(&new_name)
    .bind(new_monitor_id)
    .bind(&new_match_severity)
    .bind(&new_reason)
    .bind(new_starts_at)
    .bind(new_ends_at)
    .bind(new_is_active)
    .bind(org_id)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org_id,
        "silence.update",
        "alert_silence",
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
    Ok(axum::Json(row))
}

#[utoipa::path(
    post,
    path = "/api/v1/silences/{silence_id}/expire",
    operation_id = "expire_silence",
    params(
        ("silence_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Expire silence"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn expire_silence(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(silence_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let current = get_org_silence(pool, org_id, silence_id).await?;
    let mut tx = begin(pool).await?;
    let row: SilenceRow = sqlx::query_as(sqlx::AssertSqlSafe(format!(
        "UPDATE alert_silences SET is_active = FALSE WHERE id = $1 AND org_id = $2 \
         RETURNING {COLUMNS}"
    )))
    .bind(current.id)
    .bind(org_id)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org_id,
        "silence.expire",
        "alert_silence",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "name": row.name,
            "suppressed_count": row.suppressed_count,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(axum::Json(row))
}

#[utoipa::path(
    delete,
    path = "/api/v1/silences/{silence_id}",
    operation_id = "delete_silence",
    params(
        ("silence_id" = i32, Path),
    ),
    responses(
        (status = 204, description = "Delete silence"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn delete_silence(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(silence_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let current = get_org_silence(pool, org_id, silence_id).await?;
    let mut tx = begin(pool).await?;
    record_audit(
        &mut *tx,
        org_id,
        "silence.delete",
        "alert_silence",
        Some(&current.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "name": current.name,
            "suppressed_count": current.suppressed_count,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    sqlx::query("DELETE FROM alert_silences WHERE id = $1 AND org_id = $2")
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

    #[test]
    fn create_range_violation_is_value_error_shape() {
        let err = range_violation("ends_at must be after starts_at");
        assert!(matches!(err, ApiError::Validation(_)));
    }
}
