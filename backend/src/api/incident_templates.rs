//! Port of `backend/app/api/v1/incident_templates.py` (V8.4 incident
//! templates & quick-declare).
//!
//! Org-scoped incident template reads plus read-only write stubs.
//!
//! M7 R1 (deprecation wave 1): writes (create, update, delete, and
//! `POST /{id}/declare`) return `410 Gone` pointing at the AI Incident
//! Commander; reads keep working so existing rows stay exportable until
//! M8 removes the API. The `incident_templates` table is untouched.

use std::net::SocketAddr;
use std::sync::Arc;

use axum::body::Bytes;
use axum::extract::{ConnectInfo, Path, State};
use axum::http::HeaderMap;
use axum::response::{IntoResponse, Json};
use chrono::{DateTime, Utc};
use serde::Serialize;
use sqlx::FromRow;

use crate::api::deps::CurrentMembership;
use crate::api::monitors::require_writer;
use crate::error::ApiError;
use crate::state::AppState;

/// M7 R1 (deprecation wave 1): incident templates are read-only. Writes
/// return `410 Gone` pointing at the AI Incident Commander replacement;
/// existing rows stay readable via the GET endpoints until M8 removes
/// the API. Id-scoped writes resolve the org-owned row first, so a
/// cross-tenant write still gets 404 rather than leaking existence via
/// a 410 ordering difference.
pub(crate) fn templates_deprecated() -> ApiError {
    ApiError::gone(
        "Incident templates are deprecated and read-only: incidents are now \
         auto-investigated by the AI Incident Commander. Manage incidents \
         from /dashboard/incidents instead of creating or editing templates. \
         Existing templates remain readable until the API is removed.",
    )
}

#[derive(Debug, Clone, Serialize)]
pub(crate) struct IncidentTemplateRead {
    pub id: i32,
    pub org_id: i32,
    pub name: String,
    pub slug: String,
    pub default_title: String,
    pub default_severity: String,
    pub default_message: Option<String>,
    pub is_public: bool,
    pub default_runbook_id: Option<i32>,
    pub created_by_id: Option<i32>,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Clone, FromRow)]
struct TemplateRow {
    id: i32,
    org_id: i32,
    name: String,
    slug: String,
    default_title: String,
    default_severity: String,
    default_message: Option<String>,
    is_public: bool,
    default_runbook_id: Option<i32>,
    created_by_id: Option<i32>,
    created_at: DateTime<Utc>,
}

const TEMPLATE_COLUMNS: &str = "id, org_id, name, slug, default_title, default_severity, \
     default_message, is_public, default_runbook_id, created_by_id, created_at";

fn template_read(row: &TemplateRow) -> IncidentTemplateRead {
    IncidentTemplateRead {
        id: row.id,
        org_id: row.org_id,
        name: row.name.clone(),
        slug: row.slug.clone(),
        default_title: row.default_title.clone(),
        default_severity: row.default_severity.clone(),
        default_message: row.default_message.clone(),
        is_public: row.is_public,
        default_runbook_id: row.default_runbook_id,
        created_by_id: row.created_by_id,
        created_at: row.created_at,
    }
}

async fn get_org_template<'q, E>(
    executor: E,
    org_id: i32,
    template_id: i32,
) -> Result<TemplateRow, ApiError>
where
    E: sqlx::PgExecutor<'q>,
{
    sqlx::query_as::<_, TemplateRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {TEMPLATE_COLUMNS} FROM incident_templates \
         WHERE id = $1 AND org_id = $2"
    )))
    .bind(template_id)
    .bind(org_id)
    .fetch_optional(executor)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Template not found"))
}

#[utoipa::path(
    get,
    path = "/api/v1/incident-templates",
    operation_id = "list_incident_templates",
    responses(
        (status = 200, description = "List incident templates", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_incident_templates(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<Json<Vec<IncidentTemplateRead>>, ApiError> {
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, TemplateRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {TEMPLATE_COLUMNS} FROM incident_templates \
         WHERE org_id = $1 ORDER BY name, id"
    )))
    .bind(membership.membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(rows.iter().map(template_read).collect()))
}

#[utoipa::path(
    post,
    path = "/api/v1/incident-templates",
    operation_id = "create_incident_template",
    request_body(content = serde_json::Value, description = "Create incident template request"),
    responses(
        (status = 200, description = "Create incident template"),
        (status = 401, description = "Unauthorized"),
        (status = 410, description = "Incident templates are deprecated and read-only; use the AI Incident Commander"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_incident_template(
    State(_state): State<Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    membership: CurrentMembership,
    _body: Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    // M7 R1: refuse before any body parsing or side effects.
    Err::<(axum::http::StatusCode, Json<IncidentTemplateRead>), _>(templates_deprecated())
}
#[utoipa::path(
    get,
    path = "/api/v1/incident-templates/{template_id}",
    operation_id = "get_incident_template",
    params(
        ("template_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Get incident template", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn get_incident_template(
    State(state): State<Arc<AppState>>,
    Path(template_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<Json<IncidentTemplateRead>, ApiError> {
    let pool = state.require_pool()?;
    let row = get_org_template(pool, membership.membership.org_id, template_id).await?;
    Ok(Json(template_read(&row)))
}

#[utoipa::path(
    patch,
    path = "/api/v1/incident-templates/{template_id}",
    operation_id = "update_incident_template",
    params(
        ("template_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Update incident template request"),
    responses(
        (status = 200, description = "Update incident template", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
        (status = 410, description = "Incident templates are deprecated and read-only; use the AI Incident Commander"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn update_incident_template(
    State(state): State<Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    Path(template_id): Path<i32>,
    membership: CurrentMembership,
    _body: Bytes,
) -> Result<Json<IncidentTemplateRead>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    // Resolve the org-owned row first so a cross-tenant write is 404,
    // not 410; only then refuse the (read-only) mutation.
    let _row = get_org_template(pool, membership.membership.org_id, template_id).await?;
    Err::<Json<IncidentTemplateRead>, _>(templates_deprecated())
}
#[utoipa::path(
    delete,
    path = "/api/v1/incident-templates/{template_id}",
    operation_id = "delete_incident_template",
    params(
        ("template_id" = i32, Path),
    ),
    responses(
        (status = 204, description = "Delete incident template"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
        (status = 410, description = "Incident templates are deprecated and read-only; use the AI Incident Commander"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn delete_incident_template(
    State(state): State<Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    Path(template_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    // Resolve the org-owned row first so a cross-tenant write is 404,
    // not 410; only then refuse the (read-only) mutation.
    let _row = get_org_template(pool, membership.membership.org_id, template_id).await?;
    Err::<axum::http::StatusCode, _>(templates_deprecated())
}
#[utoipa::path(
    post,
    path = "/api/v1/incident-templates/{template_id}/declare",
    operation_id = "declare_incident_from_template",
    params(
        ("template_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Declare incident from template request"),
    responses(
        (status = 200, description = "Declare incident from template"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
        (status = 410, description = "Incident templates are deprecated and read-only; use the AI Incident Commander"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn declare_incident_from_template(
    State(state): State<Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    Path(template_id): Path<i32>,
    membership: CurrentMembership,
    _body: Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    // Resolve the org-owned row first so a cross-tenant write is 404,
    // not 410; only then refuse the (read-only) mutation. No incident,
    // update, runbook run, or audit row is created.
    let _template = get_org_template(pool, membership.membership.org_id, template_id).await?;
    Err::<axum::http::StatusCode, _>(templates_deprecated())
}
#[cfg(test)]
mod tests {

    #[test]
    fn slug_derivation_matches_python() {
        use crate::api::runbooks::{slugify, valid_slug};
        assert_eq!(slugify("Database Outage!"), "database-outage");
        assert_eq!(slugify("!!!"), "");
        assert!(valid_slug("db-outage"));
        assert!(!valid_slug("db--outage"));
    }
}
