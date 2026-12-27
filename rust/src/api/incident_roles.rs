//! Port of `backend/app/api/v1/incident_roles.py` (V7.3 incident roles).
//!
//! One row per (incident, role) — a duplicate assignment 409s. Only org
//! members can be assigned (a foreign user 404s). Mutations are
//! writer-gated and audited.

use std::net::SocketAddr;

use axum::extract::{ConnectInfo, Path, State};
use axum::http::{HeaderMap, StatusCode};
use axum::response::IntoResponse;
use chrono::{DateTime, Utc};
use serde::Serialize;
use serde_json::{json, Value};
use sqlx::FromRow;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, is_unique_violation, request_client_ip};
use crate::api::deps::CurrentMembership;
use crate::api::incidents::{get_org_incident, IncidentRow};
use crate::api::monitors::require_writer;
use crate::api::validation::{as_integer, as_object, parse_json_body, validation_error};
use crate::error::ApiError;
use crate::state::AppState;

const ROLES: [&str; 4] = ["commander", "comms", "scribe", "responder"];

fn loc(field: &str) -> Vec<Value> {
    vec![json!("body"), json!(field)]
}

fn audit_ip(
    headers: &HeaderMap,
    peer: SocketAddr,
    state: &std::sync::Arc<AppState>,
) -> Option<String> {
    request_client_ip(headers, Some(peer), &state.config.trusted_proxy_hosts)
}

#[derive(Debug, Clone, Serialize)]
pub(crate) struct IncidentRoleRead {
    pub id: i32,
    pub incident_id: i32,
    pub user_id: i32,
    pub user_name: String,
    pub user_email: String,
    pub role: String,
    pub assigned_at: DateTime<Utc>,
}

#[derive(Debug, FromRow)]
struct RoleRow {
    id: i32,
    incident_id: i32,
    user_id: i32,
    role: String,
    assigned_at: DateTime<Utc>,
    user_full_name: Option<String>,
    user_email: Option<String>,
}

fn role_read(row: RoleRow) -> IncidentRoleRead {
    let user_name = row
        .user_full_name
        .filter(|n| !n.trim().is_empty())
        .or(row.user_email.clone())
        .unwrap_or_else(|| "?".to_string());
    IncidentRoleRead {
        id: row.id,
        incident_id: row.incident_id,
        user_id: row.user_id,
        user_name,
        user_email: row.user_email.unwrap_or_else(|| "?".to_string()),
        role: row.role,
        assigned_at: row.assigned_at,
    }
}

const ROLE_COLUMNS: &str = "ir.id, ir.incident_id, ir.user_id, ir.role, ir.assigned_at, \
     u.full_name AS user_full_name, u.email AS user_email";

async fn fetch_role_row<E>(executor: E, role_id: i32) -> Result<RoleRow, ApiError>
where
    E: sqlx::PgExecutor<'static>,
{
    sqlx::query_as::<_, RoleRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {ROLE_COLUMNS} FROM incident_roles ir \
         LEFT JOIN users u ON u.id = ir.user_id WHERE ir.id = $1"
    )))
    .bind(role_id)
    .fetch_optional(executor)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Role assignment not found"))
}

async fn fetch_role_by_pair<E>(
    executor: E,
    incident_id: i32,
    role: &str,
) -> Result<Option<RoleRow>, ApiError>
where
    E: sqlx::PgExecutor<'static>,
{
    sqlx::query_as::<_, RoleRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {ROLE_COLUMNS} FROM incident_roles ir \
         LEFT JOIN users u ON u.id = ir.user_id \
         WHERE ir.incident_id = $1 AND ir.role = $2"
    )))
    .bind(incident_id)
    .bind(role)
    .fetch_optional(executor)
    .await
    .map_err(|_| ApiError::Internal)
}

fn validate_role(value: Option<&Value>) -> Result<String, ApiError> {
    match value {
        Some(Value::String(role)) if ROLES.contains(&role.as_str()) => Ok(role.clone()),
        Some(Value::String(_other)) => Err(validation_error(
            loc("role"),
            &format!("Input should be one of: {}", ROLES.join(", ")),
            "enum",
        )),
        Some(_) => Err(validation_error(
            loc("role"),
            "Input should be a valid string",
            "string_type",
        )),
        None => Err(validation_error(loc("role"), "Field required", "missing")),
    }
}

fn parse_assign_body(body: &[u8]) -> Result<(i32, String), ApiError> {
    let parsed = parse_json_body(body)?;
    let object = as_object(&parsed)?;
    let user_id = match object.get("user_id") {
        Some(value) => as_integer(value, "user_id")? as i32,
        None => {
            return Err(validation_error(
                loc("user_id"),
                "Field required",
                "missing",
            ))
        }
    };
    let role = validate_role(object.get("role"))?;
    Ok((user_id, role))
}

#[utoipa::path(
    get,
    path = "/api/v1/incidents/{incident_id}/roles",
    operation_id = "list_incident_roles",
    params(
        ("incident_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "List incident roles"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_incident_roles(
    State(state): State<std::sync::Arc<AppState>>,
    Path(incident_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    get_org_incident(pool, org_id, incident_id).await?;
    let rows = sqlx::query_as::<_, RoleRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {ROLE_COLUMNS} FROM incident_roles ir \
         LEFT JOIN users u ON u.id = ir.user_id \
         WHERE ir.incident_id = $1 ORDER BY ir.assigned_at, ir.id"
    )))
    .bind(incident_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(axum::Json(
        rows.into_iter().map(role_read).collect::<Vec<_>>(),
    ))
}

#[utoipa::path(
    post,
    path = "/api/v1/incidents/{incident_id}/roles",
    operation_id = "assign_incident_role",
    params(
        ("incident_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Assign incident role request"),
    responses(
        (status = 200, description = "Assign incident role"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn assign_incident_role(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(incident_id): Path<i32>,
    membership: CurrentMembership,
    body: axum::body::Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let (user_id, role) = parse_assign_body(&body)?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let incident: IncidentRow = get_org_incident(pool, org_id, incident_id).await?;
    let is_member: Option<bool> = sqlx::query_scalar(
        "SELECT EXISTS(SELECT 1 FROM memberships \
         WHERE user_id = $1 AND org_id = $2)",
    )
    .bind(user_id)
    .bind(org_id)
    .fetch_one(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    if !is_member.unwrap_or(false) {
        return Err(ApiError::not_found("User not found"));
    }
    if fetch_role_by_pair(pool, incident.id, &role)
        .await?
        .is_some()
    {
        return Err(ApiError::conflict(format!(
            "Role '{role}' is already assigned"
        )));
    }
    let mut tx = begin(pool).await?;
    let insert_result = sqlx::query_scalar::<_, i32>(
        "INSERT INTO incident_roles (incident_id, user_id, role) \
         VALUES ($1, $2, $3) RETURNING id",
    )
    .bind(incident.id)
    .bind(user_id)
    .bind(&role)
    .fetch_one(&mut *tx)
    .await;
    let row_id = match insert_result {
        Ok(id) => id,
        Err(err) if is_unique_violation(&err) => {
            tx.rollback().await.map_err(|_| ApiError::Internal)?;
            if fetch_role_by_pair(pool, incident.id, &role)
                .await?
                .is_some()
            {
                return Err(ApiError::conflict(format!(
                    "Role '{role}' is already assigned"
                )));
            }
            return Err(ApiError::Internal);
        }
        Err(_err) => return Err(ApiError::Internal),
    };
    record_audit(
        &mut *tx,
        org_id,
        "incident_role.assign",
        "incident_role",
        Some(&row_id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "incident_id": incident.id,
            "user_id": user_id,
            "role": role,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    let row = fetch_role_row(pool, row_id).await?;
    Ok((StatusCode::CREATED, axum::Json(role_read(row))))
}

#[utoipa::path(
    delete,
    path = "/api/v1/incidents/{incident_id}/roles/{role_id}",
    operation_id = "remove_incident_role",
    params(
        ("incident_id" = i32, Path),
        ("role_id" = i32, Path),
    ),
    responses(
        (status = 204, description = "Remove incident role"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn remove_incident_role(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path((incident_id, role_id)): Path<(i32, i32)>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let incident: IncidentRow = get_org_incident(pool, org_id, incident_id).await?;
    let row = fetch_role_row(pool, role_id).await?;
    if row.incident_id != incident.id {
        return Err(ApiError::not_found("Role assignment not found"));
    }
    let mut tx = begin(pool).await?;
    record_audit(
        &mut *tx,
        org_id,
        "incident_role.remove",
        "incident_role",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "incident_id": incident.id,
            "user_id": row.user_id,
            "role": row.role,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    sqlx::query("DELETE FROM incident_roles WHERE id = $1")
        .bind(row.id)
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
    fn role_validation() {
        assert_eq!(
            validate_role(Some(&json!("commander"))).unwrap(),
            "commander"
        );
        assert!(validate_role(Some(&json!("lead"))).is_err());
        assert!(validate_role(None).is_err());
    }

    #[test]
    fn role_read_falls_back_to_question_mark() {
        let row = RoleRow {
            id: 1,
            incident_id: 2,
            user_id: 3,
            role: "scribe".into(),
            assigned_at: Utc::now(),
            user_full_name: None,
            user_email: None,
        };
        let read = role_read(row);
        assert_eq!(read.user_name, "?");
        assert_eq!(read.user_email, "?");
    }
}
