//! Port of `backend/app/api/v1/incident_roles.py` (V7.3 incident roles).
//!
//! Org-scoped incident role reads plus read-only write stubs.
//!
//! M7 R1 (deprecation wave 1): writes (assign and remove) return
//! `410 Gone` pointing at the AI Incident Commander; reads keep
//! working so existing assignments stay exportable until M8 removes
//! the API. The `incident_roles` table is untouched.

use axum::extract::{Path, State};
use axum::http::StatusCode;
use axum::response::IntoResponse;
use chrono::{DateTime, Utc};
use serde::Serialize;
use sqlx::FromRow;

use crate::api::deps::CurrentMembership;
use crate::api::incidents::get_org_incident;
use crate::api::monitors::require_writer;
use crate::error::ApiError;
use crate::state::AppState;

/// M7 R1 (deprecation wave 1): incident roles are read-only. Writes
/// return `410 Gone` pointing at the AI Incident Commander replacement;
/// existing assignments stay readable via the GET endpoint until M8
/// removes the API. Id-scoped writes resolve the org-owned incident
/// first, so a cross-tenant write still gets 404 rather than leaking
/// existence via a 410 ordering difference.
pub(crate) fn roles_deprecated() -> ApiError {
    ApiError::gone(
        "Incident roles are deprecated and read-only: incident \
         command is now handled by the AI Incident Commander. Manage \
         incidents from /dashboard/incidents instead of assigning or \
         removing roles manually. Existing role assignments remain \
         readable until the API is removed.",
    )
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
        (status = 410, description = "Incident roles are deprecated and read-only; use the AI Incident Commander"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn assign_incident_role(
    State(state): State<std::sync::Arc<AppState>>,
    Path(incident_id): Path<i32>,
    membership: CurrentMembership,
    _body: axum::body::Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    // Resolve the org-owned incident first so a cross-tenant write is
    // 404, not 410; only then refuse the (read-only) mutation. No
    // body validation, membership check, insert, or audit row follows.
    let _incident = get_org_incident(pool, membership.membership.org_id, incident_id).await?;
    Err::<StatusCode, _>(roles_deprecated())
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
        (status = 410, description = "Incident roles are deprecated and read-only; use the AI Incident Commander"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn remove_incident_role(
    State(state): State<std::sync::Arc<AppState>>,
    Path((incident_id, role_id)): Path<(i32, i32)>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    // Resolve the org-owned incident and the role assignment first so
    // a cross-tenant write (or a role_id that does not belong to this
    // incident) is 404, not 410; only then refuse the (read-only)
    // mutation. No delete or audit row follows.
    let incident = get_org_incident(pool, membership.membership.org_id, incident_id).await?;
    let row = fetch_role_row(pool, role_id).await?;
    if row.incident_id != incident.id {
        return Err(ApiError::not_found("Role assignment not found"));
    }
    Err::<StatusCode, _>(roles_deprecated())
}

#[cfg(test)]
mod tests {
    use super::*;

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
