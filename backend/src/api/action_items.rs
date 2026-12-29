//! Port of `backend/app/api/v1/action_items.py` (V12.4 structured
//! action items — CRUD, filters, summary, incident scope).
//!
//! Org-isolated: any member can read, mutations require owner/admin
//! (WriterRole). Linked incidents, postmortems and owners are
//! validated against the caller's org (404 when missing or foreign).
//! `completed_at` is stamped by the API on the transition to `done`
//! and cleared when an item is reopened; "overdue" means `due_date`
//! strictly before today with a status other than `done`. This router
//! has no audit calls in Python, so none are ported.
//!
//! M7 R1 (deprecation wave 2, A17): manual creation returns `410
//! Gone` pointing at the AI `create_action_item` triage executor;
//! reads (list, summary, get, incident scope) and the operator
//! lifecycle (PATCH status advance/complete, DELETE) keep working so
//! existing and agent-created items stay manageable until M8 removes
//! the API. The `action_items` table is untouched — the executor
//! inserts into it directly — and no migration ships with this
//! change.

use std::collections::HashMap;

use axum::body::Bytes;
use axum::extract::{Path, Query, State};
use axum::http::StatusCode;
use axum::response::{IntoResponse, Json};
use chrono::{DateTime, NaiveDate, Utc};
use serde::Serialize;
use serde_json::{json, Value};
use sqlx::{FromRow, QueryBuilder};

use crate::api::monitors::{query_loc, query_opt_int, require_writer};
use crate::api::validation::{
    as_integer, as_object, field_present, opt_string, parse_json_body, req_string_len,
    validation_error,
};
use crate::error::ApiError;
use crate::state::AppState;

fn loc(field: &str) -> Vec<Value> {
    vec![json!("body"), json!(field)]
}

const PRIORITIES: [&str; 3] = ["low", "medium", "high"];
const STATUSES: [&str; 3] = ["open", "in_progress", "done"];

fn enum_error(loc: Vec<Value>, allowed: &[&str]) -> ApiError {
    let joined = allowed
        .iter()
        .map(|v| format!("'{v}'"))
        .collect::<Vec<_>>()
        .join(", ");
    validation_error(loc, &format!("Input should be {joined}"), "enum")
}

#[derive(Debug, Clone, Serialize)]
pub(crate) struct ActionItemRead {
    pub id: i32,
    pub org_id: i32,
    pub incident_id: Option<i32>,
    pub postmortem_id: Option<i32>,
    pub owner_user_id: Option<i32>,
    pub owner_name: Option<String>,
    pub title: String,
    pub description: Option<String>,
    pub priority: String,
    pub status: String,
    pub due_date: Option<NaiveDate>,
    pub created_at: DateTime<Utc>,
    pub completed_at: Option<DateTime<Utc>>,
}

#[derive(Debug, Clone, FromRow)]
struct ItemRow {
    id: i32,
    org_id: i32,
    incident_id: Option<i32>,
    postmortem_id: Option<i32>,
    owner_user_id: Option<i32>,
    title: String,
    description: Option<String>,
    priority: String,
    status: String,
    due_date: Option<NaiveDate>,
    created_at: DateTime<Utc>,
    completed_at: Option<DateTime<Utc>>,
    owner_name: Option<String>,
}

const ITEM_COLUMNS: &str = "ai.id, ai.org_id, ai.incident_id, ai.postmortem_id, \
     ai.owner_user_id, ai.title, ai.description, ai.priority, ai.status, ai.due_date, \
     ai.created_at, ai.completed_at, COALESCE(NULLIF(u.full_name, ''), u.email) AS owner_name";

fn item_read(row: ItemRow) -> ActionItemRead {
    ActionItemRead {
        id: row.id,
        org_id: row.org_id,
        incident_id: row.incident_id,
        postmortem_id: row.postmortem_id,
        owner_user_id: row.owner_user_id,
        owner_name: row.owner_name,
        title: row.title,
        description: row.description,
        priority: row.priority,
        status: row.status,
        due_date: row.due_date,
        created_at: row.created_at,
        completed_at: row.completed_at,
    }
}

async fn get_org_item<'q, E>(executor: E, org_id: i32, item_id: i32) -> Result<ItemRow, ApiError>
where
    E: sqlx::PgExecutor<'q>,
{
    sqlx::query_as::<_, ItemRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {ITEM_COLUMNS} FROM action_items ai \
         LEFT JOIN users u ON u.id = ai.owner_user_id \
         WHERE ai.id = $1 AND ai.org_id = $2"
    )))
    .bind(item_id)
    .bind(org_id)
    .fetch_optional(executor)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Action item not found"))
}

async fn validate_links(
    pool: &sqlx::PgPool,
    org_id: i32,
    incident_id: Option<i32>,
    postmortem_id: Option<i32>,
    owner_user_id: Option<i32>,
) -> Result<(), ApiError> {
    if let Some(incident_id) = incident_id {
        let found: Option<i32> =
            sqlx::query_scalar("SELECT id FROM incidents WHERE id = $1 AND org_id = $2")
                .bind(incident_id)
                .bind(org_id)
                .fetch_optional(pool)
                .await
                .map_err(|_| ApiError::Internal)?;
        if found.is_none() {
            return Err(ApiError::not_found("Incident not found"));
        }
    }
    if let Some(postmortem_id) = postmortem_id {
        let found: Option<i32> =
            sqlx::query_scalar("SELECT id FROM postmortems WHERE id = $1 AND org_id = $2")
                .bind(postmortem_id)
                .bind(org_id)
                .fetch_optional(pool)
                .await
                .map_err(|_| ApiError::Internal)?;
        if found.is_none() {
            return Err(ApiError::not_found("Postmortem not found"));
        }
    }
    if let Some(owner_user_id) = owner_user_id {
        let found: Option<i32> =
            sqlx::query_scalar("SELECT id FROM memberships WHERE user_id = $1 AND org_id = $2")
                .bind(owner_user_id)
                .bind(org_id)
                .fetch_optional(pool)
                .await
                .map_err(|_| ApiError::Internal)?;
        if found.is_none() {
            return Err(ApiError::not_found(
                "Owner is not a member of this organization",
            ));
        }
    }
    Ok(())
}

fn opt_int_field(body: &Value, field: &str) -> Result<Option<i32>, ApiError> {
    match as_object(body)?.get(field) {
        None | Some(Value::Null) => Ok(None),
        Some(value) => Ok(Some(as_integer(value, field)? as i32)),
    }
}

fn opt_enum_field(body: &Value, field: &str, allowed: &[&str]) -> Result<Option<String>, ApiError> {
    match as_object(body)?.get(field) {
        None | Some(Value::Null) => Ok(None),
        Some(Value::String(value)) => {
            if allowed.contains(&value.as_str()) {
                Ok(Some(value.clone()))
            } else {
                Err(enum_error(loc(field), allowed))
            }
        }
        Some(_) => Err(validation_error(
            loc(field),
            "Input should be a valid string",
            "string_type",
        )),
    }
}

fn opt_date_field(body: &Value, field: &str) -> Result<Option<NaiveDate>, ApiError> {
    match as_object(body)?.get(field) {
        None | Some(Value::Null) => Ok(None),
        Some(Value::String(value)) => NaiveDate::parse_from_str(value, "%Y-%m-%d")
            .map(Some)
            .map_err(|_| validation_error(loc(field), "Input should be a valid date", "date_type")),
        Some(_) => Err(validation_error(
            loc(field),
            "Input should be a valid date",
            "date_type",
        )),
    }
}

fn parse_bool_query(
    params: &HashMap<String, String>,
    field: &str,
) -> Result<Option<bool>, ApiError> {
    let Some(raw) = params.get(field) else {
        return Ok(None);
    };
    match raw.to_ascii_lowercase().as_str() {
        "true" | "1" | "yes" | "on" => Ok(Some(true)),
        "false" | "0" | "no" | "off" => Ok(Some(false)),
        _ => Err(validation_error(
            query_loc(field),
            "Input should be a valid boolean",
            "bool_type",
        )),
    }
}

fn today() -> NaiveDate {
    Utc::now().date_naive()
}

/// M7 R1 (deprecation wave 2, A17): manual action-item creation is
/// read-only. Creation returns `410 Gone` pointing at the AI
/// `create_action_item` triage executor; existing items stay readable
/// and manageable (PATCH advance/complete, DELETE) until M8 removes
/// the API. The gate runs after `require_writer` and before any body
/// parsing or side effects.
pub(crate) fn action_items_deprecated() -> ApiError {
    ApiError::gone(
        "Action item creation is deprecated for manual writes: action \
         items are now created by the AI agent during incident triage. \
         Use the AI agent triage surface at /dashboard/agent-triage \
         instead of creating action items manually. Existing action \
         items remain readable and can still be advanced or completed \
         until the API is removed.",
    )
}

#[utoipa::path(
    get,
    path = "/api/v1/action-items",
    operation_id = "list_action_items",
    responses(
        (status = 200, description = "List action items", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_action_items(
    State(state): State<std::sync::Arc<AppState>>,
    membership: crate::api::deps::CurrentMembership,
    Query(params): Query<HashMap<String, String>>,
) -> Result<Json<Vec<ActionItemRead>>, ApiError> {
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let item_status = params.get("status").filter(|value| !value.is_empty());
    let owner = query_opt_int(&params, "owner")?;
    let overdue = parse_bool_query(&params, "overdue")?;
    let today = today();
    let mut qb = QueryBuilder::<sqlx::Postgres>::new("SELECT ");
    qb.push(ITEM_COLUMNS).push(
        " FROM action_items ai LEFT JOIN users u ON u.id = ai.owner_user_id WHERE ai.org_id = ",
    );
    qb.push_bind(org_id);
    if let Some(status) = item_status {
        qb.push(" AND ai.status = ").push_bind(status.clone());
    }
    if let Some(owner) = owner {
        qb.push(" AND ai.owner_user_id = ").push_bind(owner);
    }
    match overdue {
        Some(true) => {
            qb.push(" AND ai.due_date < ").push_bind(today);
            qb.push(" AND ai.status != 'done'");
        }
        Some(false) => {
            qb.push(" AND (ai.due_date IS NULL OR ai.due_date >= ")
                .push_bind(today);
            qb.push(" OR ai.status = 'done')");
        }
        None => {}
    }
    qb.push(" ORDER BY ai.created_at DESC, ai.id DESC");
    let rows = qb
        .build_query_as::<ItemRow>()
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
    Ok(Json(rows.into_iter().map(item_read).collect()))
}

#[derive(Debug, Clone, Serialize)]
pub(crate) struct ActionItemSummary {
    pub open: i64,
    pub in_progress: i64,
    pub done: i64,
    pub overdue: i64,
}

#[utoipa::path(
    get,
    path = "/api/v1/action-items/summary",
    operation_id = "action_item_summary",
    responses(
        (status = 200, description = "Action item summary", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn action_item_summary(
    State(state): State<std::sync::Arc<AppState>>,
    membership: crate::api::deps::CurrentMembership,
) -> Result<Json<ActionItemSummary>, ApiError> {
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let rows = sqlx::query_as::<_, (String, i64)>(
        "SELECT status, COUNT(*) FROM action_items WHERE org_id = $1 GROUP BY status",
    )
    .bind(org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let mut counts: HashMap<String, i64> = HashMap::new();
    for (status, count) in rows {
        counts.insert(status, count);
    }
    let overdue: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM action_items \
         WHERE org_id = $1 AND due_date < $2 AND status != 'done'",
    )
    .bind(org_id)
    .bind(today())
    .fetch_one(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(ActionItemSummary {
        open: counts.get("open").copied().unwrap_or(0),
        in_progress: counts.get("in_progress").copied().unwrap_or(0),
        done: counts.get("done").copied().unwrap_or(0),
        overdue,
    }))
}

#[utoipa::path(
    get,
    path = "/api/v1/action-items/{item_id}",
    operation_id = "get_action_item",
    params(
        ("item_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Get action item", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn get_action_item(
    State(state): State<std::sync::Arc<AppState>>,
    Path(item_id): Path<i32>,
    membership: crate::api::deps::CurrentMembership,
) -> Result<Json<ActionItemRead>, ApiError> {
    let pool = state.require_pool()?;
    let row = get_org_item(pool, membership.membership.org_id, item_id).await?;
    Ok(Json(item_read(row)))
}

#[utoipa::path(
    post,
    path = "/api/v1/action-items",
    operation_id = "create_action_item",
    request_body(content = serde_json::Value, description = "Create action item request"),
    responses(
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires a writer role"),
        (status = 410, description = "Manual action-item creation is deprecated; use AI agent triage"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_action_item(
    State(_state): State<std::sync::Arc<AppState>>,
    membership: crate::api::deps::CurrentMembership,
    _body: Bytes,
) -> Result<Json<serde_json::Value>, ApiError> {
    require_writer(&membership).await?;
    // M7 R1: refuse before any body parsing or side effects. Agent
    // creation goes through `execute_create_action_item` directly.
    Err(action_items_deprecated())
}

#[utoipa::path(
    patch,
    path = "/api/v1/action-items/{item_id}",
    operation_id = "patch_action_item",
    params(
        ("item_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Patch action item request"),
    responses(
        (status = 200, description = "Patch action item", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn patch_action_item(
    State(state): State<std::sync::Arc<AppState>>,
    Path(item_id): Path<i32>,
    membership: crate::api::deps::CurrentMembership,
    body: Bytes,
) -> Result<Json<ActionItemRead>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let item = get_org_item(pool, org_id, item_id).await?;
    let body = parse_json_body(&body)?;
    let object = as_object(&body)?;
    if object.is_empty() {
        return Ok(Json(item_read(item)));
    }
    // title/priority/status are non-nullable — explicit null is an error.
    for field in ["title", "priority", "status"] {
        if field_present(&body, field) && object.get(field) == Some(&Value::Null) {
            return Err(ApiError::unprocessable(format!("{field} cannot be null")));
        }
    }
    let mut updates: Vec<(&str, Value)> = Vec::new();
    if field_present(&body, "title") {
        let title = req_string_len(&body, "title", 1, 255)?;
        updates.push(("title", json!(title)));
    }
    if field_present(&body, "description") {
        updates.push((
            "description",
            json!(opt_string(&body, "description", None)?),
        ));
    }
    if field_present(&body, "incident_id") {
        updates.push(("incident_id", json!(opt_int_field(&body, "incident_id")?)));
    }
    if field_present(&body, "postmortem_id") {
        updates.push((
            "postmortem_id",
            json!(opt_int_field(&body, "postmortem_id")?),
        ));
    }
    if field_present(&body, "owner_user_id") {
        updates.push((
            "owner_user_id",
            json!(opt_int_field(&body, "owner_user_id")?),
        ));
    }
    if field_present(&body, "priority") {
        updates.push((
            "priority",
            json!(opt_enum_field(&body, "priority", &PRIORITIES)?.expect("priority present")),
        ));
    }
    if field_present(&body, "status") {
        updates.push((
            "status",
            json!(opt_enum_field(&body, "status", &STATUSES)?.expect("status present")),
        ));
    }
    if field_present(&body, "due_date") {
        updates.push(("due_date", json!(opt_date_field(&body, "due_date")?)));
    }
    validate_links(
        pool,
        org_id,
        updates
            .iter()
            .find(|(key, _)| *key == "incident_id")
            .and_then(|(_, value)| value.as_i64())
            .map(|v| v as i32),
        updates
            .iter()
            .find(|(key, _)| *key == "postmortem_id")
            .and_then(|(_, value)| value.as_i64())
            .map(|v| v as i32),
        updates
            .iter()
            .find(|(key, _)| *key == "owner_user_id")
            .and_then(|(_, value)| value.as_i64())
            .map(|v| v as i32),
    )
    .await?;
    let old_status = item.status.clone();
    let new_status = updates
        .iter()
        .find(|(key, _)| *key == "status")
        .and_then(|(_, value)| value.as_str())
        .map(str::to_string);
    let mut completed_at: Option<DateTime<Utc>> = item.completed_at;
    if let Some(new_status) = &new_status {
        if new_status != &old_status {
            if new_status == "done" {
                completed_at = Some(Utc::now());
            } else if old_status == "done" {
                completed_at = None;
            }
        }
    }
    let mut qb = QueryBuilder::<sqlx::Postgres>::new("UPDATE action_items SET ");
    for (index, (key, value)) in updates.iter().enumerate() {
        if index > 0 {
            qb.push(", ");
        }
        qb.push(*key).push(" = ");
        match value {
            Value::Null => qb.push("NULL"),
            Value::String(s) => qb.push_bind(s.clone()),
            Value::Number(n) => qb.push_bind(n.as_i64().unwrap_or(0)),
            _ => qb.push("NULL"),
        };
    }
    qb.push(", completed_at = ").push_bind(completed_at);
    qb.push(" WHERE id = ").push_bind(item_id);
    qb.build()
        .execute(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
    let row = get_org_item(pool, org_id, item_id).await?;
    Ok(Json(item_read(row)))
}

#[utoipa::path(
    delete,
    path = "/api/v1/action-items/{item_id}",
    operation_id = "delete_action_item",
    params(
        ("item_id" = i32, Path),
    ),
    responses(
        (status = 204, description = "Delete action item"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn delete_action_item(
    State(state): State<std::sync::Arc<AppState>>,
    Path(item_id): Path<i32>,
    membership: crate::api::deps::CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    get_org_item(pool, membership.membership.org_id, item_id).await?;
    sqlx::query("DELETE FROM action_items WHERE id = $1")
        .bind(item_id)
        .execute(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

#[utoipa::path(
    get,
    path = "/api/v1/incidents/{incident_id}/action-items",
    operation_id = "list_incident_action_items",
    params(
        ("incident_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "List incident action items", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_incident_action_items(
    State(state): State<std::sync::Arc<AppState>>,
    Path(incident_id): Path<i32>,
    membership: crate::api::deps::CurrentMembership,
) -> Result<Json<Vec<ActionItemRead>>, ApiError> {
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    crate::api::incidents::get_org_incident(pool, org_id, incident_id).await?;
    let rows = sqlx::query_as::<_, ItemRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {ITEM_COLUMNS} FROM action_items ai \
         LEFT JOIN users u ON u.id = ai.owner_user_id \
         WHERE ai.org_id = $1 AND ai.incident_id = $2 \
         ORDER BY ai.created_at ASC, ai.id ASC"
    )))
    .bind(org_id)
    .bind(incident_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(rows.into_iter().map(item_read).collect()))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bool_query_parsing() {
        let mut params = HashMap::new();
        params.insert("overdue".to_string(), "true".to_string());
        assert_eq!(parse_bool_query(&params, "overdue").unwrap(), Some(true));
        params.insert("overdue".to_string(), "0".to_string());
        assert_eq!(parse_bool_query(&params, "overdue").unwrap(), Some(false));
        params.insert("overdue".to_string(), "maybe".to_string());
        assert!(parse_bool_query(&params, "overdue").is_err());
        assert_eq!(parse_bool_query(&HashMap::new(), "overdue").unwrap(), None);
    }
}
