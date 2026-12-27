//! Port of `backend/app/api/v1/search.py` (unified global search and
//! personal saved queries).
//!
//! Global search is org-scoped, case-insensitive substring matching
//! across monitors, incidents, services, runbooks and deployments,
//! capped at 50 hits per type. Saved searches are personal — scoped
//! to both the org and the saving human user (another user in the same
//! org gets a 404) — and are member-writable, mirroring Python.

use std::collections::HashMap;
use std::net::SocketAddr;
use std::sync::Arc;

use axum::{
    extract::{ConnectInfo, Path, Query, State},
    http::HeaderMap,
    response::IntoResponse,
    Json,
};
use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use serde_json::{json, Map, Value};
use sqlx::postgres::PgRow;
use sqlx::FromRow;
use utoipa::ToSchema;

use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::deps::{fetch_org, require_human, CurrentMembership};
use crate::api::validation::{
    field_present, parse_json_body, reject_explicit_nulls, req_string_len,
};
use crate::error::ApiError;
use crate::state::AppState;

const MAX_PER_TYPE: i64 = 50;
const SEARCH_ENTITY_TYPES: [&str; 5] = [
    "monitors",
    "incidents",
    "services",
    "runbooks",
    "deployments",
];

const DEFAULT_SAVED_SEARCH_TYPES: [&str; 4] = ["monitors", "incidents", "services", "runbooks"];

fn like_pattern(query: &str) -> String {
    // Backslash first (it is the escape character itself), then `%`
    // and `_` so user text cannot widen the match.
    let escaped = query
        .replace('\\', "\\\\")
        .replace('%', "\\%")
        .replace('_', "\\_");
    format!("%{escaped}%")
}

fn parse_types(types: Option<&str>) -> Result<Vec<String>, ApiError> {
    let Some(types) = types else {
        return Ok(SEARCH_ENTITY_TYPES.iter().map(|t| t.to_string()).collect());
    };
    let mut requested: Vec<String> = Vec::new();
    for part in types.split(',') {
        let part = part.trim();
        if !part.is_empty() && !requested.iter().any(|t| t == part) {
            requested.push(part.to_string());
        }
    }
    if requested.is_empty() {
        return Err(ApiError::unprocessable(
            "At least one entity type is required",
        ));
    }
    let unknown: Vec<&str> = requested
        .iter()
        .filter(|t| !SEARCH_ENTITY_TYPES.contains(&t.as_str()))
        .map(|t| t.as_str())
        .collect();
    if !unknown.is_empty() {
        let mut sorted = unknown;
        sorted.sort_unstable();
        return Err(ApiError::unprocessable(format!(
            "Unknown entity types: {} (allowed: {})",
            sorted.join(", "),
            SEARCH_ENTITY_TYPES.join(", ")
        )));
    }
    Ok(requested)
}

#[derive(Debug, Serialize, ToSchema)]
pub struct SearchResultItem {
    id: i32,
    title: String,
    #[schema(nullable)]
    subtitle: Option<String>,
    #[schema(nullable)]
    status: Option<String>,
    #[schema(nullable)]
    severity: Option<String>,
    #[schema(nullable)]
    timestamp: Option<DateTime<Utc>>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct SearchTypeResults {
    count: i64,
    items: Vec<SearchResultItem>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct GlobalSearchResponse {
    query: String,
    total: i64,
    results: Map<String, Value>,
}

#[derive(Debug, FromRow)]
struct MonitorHit {
    id: i32,
    title: String,
    subtitle: String,
    status: String,
    timestamp: DateTime<Utc>,
}

#[derive(Debug, FromRow)]
struct IncidentHit {
    id: i32,
    title: String,
    status: String,
    severity: String,
    timestamp: DateTime<Utc>,
}

#[derive(Debug, FromRow)]
struct ServiceHit {
    id: i32,
    title: String,
    subtitle: String,
    timestamp: DateTime<Utc>,
}

#[derive(Debug, FromRow)]
struct RunbookHit {
    id: i32,
    title: String,
    subtitle: String,
    timestamp: DateTime<Utc>,
}

#[derive(Debug, FromRow)]
struct DeploymentHit {
    id: i32,
    title: String,
    subtitle: Option<String>,
    status: String,
    timestamp: DateTime<Utc>,
}

async fn search_rows<'q, E, R>(
    executor: E,
    sql: &str,
    org_id: i32,
    pattern: &str,
) -> Result<Vec<R>, ApiError>
where
    E: sqlx::PgExecutor<'q>,
    R: for<'r> FromRow<'r, PgRow> + Send + Unpin,
{
    sqlx::query_as::<_, R>(sqlx::AssertSqlSafe(sql.to_string()))
        .bind(org_id)
        .bind(pattern)
        .bind(MAX_PER_TYPE)
        .fetch_all(executor)
        .await
        .map_err(|_| ApiError::Internal)
}

fn query_param_error(field: &str, msg: &str, typ: &str) -> ApiError {
    crate::api::validation::validation_error(vec![json!("query"), json!(field)], msg, typ)
}

#[utoipa::path(
    get,
    path = "/api/v1/search",
    operation_id = "global_search",
    params(
        ("q" = String, Query, description = "Search text (1-200 chars)"),
        ("types" = Option<String>, Query, description = "Comma-separated entity types"),
    ),
    responses(
        (status = 200, description = "Grouped search results", body = GlobalSearchResponse),
    ),
)]
pub async fn global_search(
    State(state): State<Arc<AppState>>,
    CurrentMembership { membership, .. }: CurrentMembership,
    Query(params): Query<HashMap<String, String>>,
) -> Result<Json<GlobalSearchResponse>, ApiError> {
    fetch_org(&state, membership.org_id).await?;
    let pool = state.require_pool()?;
    let Some(raw_q) = params.get("q") else {
        return Err(query_param_error("q", "Field required", "missing"));
    };
    if raw_q.chars().count() < 1 {
        return Err(query_param_error(
            "q",
            "String should have at least 1 characters",
            "string_too_short",
        ));
    }
    if raw_q.chars().count() > 200 {
        return Err(query_param_error(
            "q",
            "String should have at most 200 characters",
            "string_too_long",
        ));
    }
    let query = raw_q.trim();
    if query.is_empty() {
        return Err(ApiError::unprocessable("Query must not be empty"));
    }
    let selected = parse_types(params.get("types").map(String::as_str))?;
    let pattern = like_pattern(query);

    let mut results = Map::new();

    if selected.iter().any(|t| t == "monitors") {
        let rows = search_rows::<_, MonitorHit>(
            pool,
            "SELECT id, name AS title, url AS subtitle, last_status AS status, \
             created_at AS timestamp FROM monitors \
             WHERE org_id = $1 AND (name ILIKE $2 ESCAPE '\\' OR url ILIKE $2 ESCAPE '\\') \
             ORDER BY created_at DESC, id DESC LIMIT $3",
            membership.org_id,
            &pattern,
        )
        .await?;
        let items: Vec<SearchResultItem> = rows
            .iter()
            .map(|r| SearchResultItem {
                id: r.id,
                title: r.title.clone(),
                subtitle: Some(r.subtitle.clone()),
                status: Some(r.status.clone()),
                severity: None,
                timestamp: Some(r.timestamp),
            })
            .collect();
        results.insert(
            "monitors".to_string(),
            json!(SearchTypeResults {
                count: items.len() as i64,
                items,
            }),
        );
    }

    if selected.iter().any(|t| t == "incidents") {
        let rows = search_rows::<_, IncidentHit>(
            pool,
            "SELECT id, title, status, severity, started_at AS timestamp FROM incidents \
             WHERE org_id = $1 AND title ILIKE $2 ESCAPE '\\' \
             ORDER BY started_at DESC, id DESC LIMIT $3",
            membership.org_id,
            &pattern,
        )
        .await?;
        let items: Vec<SearchResultItem> = rows
            .iter()
            .map(|r| SearchResultItem {
                id: r.id,
                title: r.title.clone(),
                subtitle: None,
                status: Some(r.status.clone()),
                severity: Some(r.severity.clone()),
                timestamp: Some(r.timestamp),
            })
            .collect();
        results.insert(
            "incidents".to_string(),
            json!(SearchTypeResults {
                count: items.len() as i64,
                items,
            }),
        );
    }

    if selected.iter().any(|t| t == "services") {
        let rows = search_rows::<_, ServiceHit>(
            pool,
            "SELECT id, name AS title, tier AS subtitle, created_at AS timestamp FROM services \
             WHERE org_id = $1 AND (name ILIKE $2 ESCAPE '\\' OR slug ILIKE $2 ESCAPE '\\' \
             OR description ILIKE $2 ESCAPE '\\') \
             ORDER BY name ASC, id ASC LIMIT $3",
            membership.org_id,
            &pattern,
        )
        .await?;
        let items: Vec<SearchResultItem> = rows
            .iter()
            .map(|r| SearchResultItem {
                id: r.id,
                title: r.title.clone(),
                subtitle: Some(r.subtitle.clone()),
                status: None,
                severity: None,
                timestamp: Some(r.timestamp),
            })
            .collect();
        results.insert(
            "services".to_string(),
            json!(SearchTypeResults {
                count: items.len() as i64,
                items,
            }),
        );
    }

    if selected.iter().any(|t| t == "runbooks") {
        let rows = search_rows::<_, RunbookHit>(
            pool,
            "SELECT id, name AS title, slug AS subtitle, updated_at AS timestamp FROM runbooks \
             WHERE org_id = $1 AND (name ILIKE $2 ESCAPE '\\' OR slug ILIKE $2 ESCAPE '\\' \
             OR description ILIKE $2 ESCAPE '\\') \
             ORDER BY name ASC, id ASC LIMIT $3",
            membership.org_id,
            &pattern,
        )
        .await?;
        let items: Vec<SearchResultItem> = rows
            .iter()
            .map(|r| SearchResultItem {
                id: r.id,
                title: r.title.clone(),
                subtitle: Some(r.subtitle.clone()),
                status: None,
                severity: None,
                timestamp: Some(r.timestamp),
            })
            .collect();
        results.insert(
            "runbooks".to_string(),
            json!(SearchTypeResults {
                count: items.len() as i64,
                items,
            }),
        );
    }

    if selected.iter().any(|t| t == "deployments") {
        let rows = search_rows::<_, DeploymentHit>(
            pool,
            "SELECT id, version AS title, summary AS subtitle, status, \
             deployed_at AS timestamp FROM deployments \
             WHERE org_id = $1 AND (version ILIKE $2 ESCAPE '\\' OR summary ILIKE $2 ESCAPE '\\' \
             OR commit_sha ILIKE $2 ESCAPE '\\') \
             ORDER BY deployed_at DESC, id DESC LIMIT $3",
            membership.org_id,
            &pattern,
        )
        .await?;
        let items: Vec<SearchResultItem> = rows
            .iter()
            .map(|r| SearchResultItem {
                id: r.id,
                title: r.title.clone(),
                subtitle: r.subtitle.clone(),
                status: Some(r.status.clone()),
                severity: None,
                timestamp: Some(r.timestamp),
            })
            .collect();
        results.insert(
            "deployments".to_string(),
            json!(SearchTypeResults {
                count: items.len() as i64,
                items,
            }),
        );
    }

    let total: i64 = results
        .values()
        .filter_map(|v| v.get("count").and_then(Value::as_i64))
        .sum();
    Ok(Json(GlobalSearchResponse {
        query: query.to_string(),
        total,
        results,
    }))
}

// --- saved queries (personal: org + user scoped) ----------------------------

#[derive(Debug, FromRow)]
struct SavedSearchRow {
    id: i32,
    org_id: i32,
    user_id: i32,
    name: String,
    query: String,
    entity_types_json: String,
    created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct SavedSearchRead {
    id: i32,
    org_id: i32,
    user_id: i32,
    name: String,
    query: String,
    entity_types: Vec<String>,
    created_at: DateTime<Utc>,
}

fn parse_stored_entity_types(raw: &str) -> Vec<String> {
    let Ok(Value::Array(items)) = serde_json::from_str::<Value>(raw) else {
        return Vec::new();
    };
    items
        .iter()
        .filter_map(|v| v.as_str().map(str::to_string))
        .collect()
}

fn to_read(row: &SavedSearchRow) -> SavedSearchRead {
    SavedSearchRead {
        id: row.id,
        org_id: row.org_id,
        user_id: row.user_id,
        name: row.name.clone(),
        query: row.query.clone(),
        entity_types: parse_stored_entity_types(&row.entity_types_json),
        created_at: row.created_at,
    }
}

async fn get_own_saved(
    pool: &sqlx::PgPool,
    org_id: i32,
    user_id: i32,
    saved_id: i32,
) -> Result<SavedSearchRow, ApiError> {
    sqlx::query_as::<_, SavedSearchRow>(
        "SELECT id, org_id, user_id, name, query, entity_types_json, created_at \
         FROM saved_searches WHERE id = $1 AND org_id = $2 AND user_id = $3",
    )
    .bind(saved_id)
    .bind(org_id)
    .bind(user_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Saved search not found"))
}

async fn get_own_saved_tx(
    tx: &mut sqlx::PgConnection,
    org_id: i32,
    user_id: i32,
    saved_id: i32,
) -> Result<SavedSearchRow, ApiError> {
    sqlx::query_as::<_, SavedSearchRow>(
        "SELECT id, org_id, user_id, name, query, entity_types_json, created_at \
         FROM saved_searches WHERE id = $1 AND org_id = $2 AND user_id = $3",
    )
    .bind(saved_id)
    .bind(org_id)
    .bind(user_id)
    .fetch_optional(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Saved search not found"))
}

fn validate_entity_types(value: &[String]) -> Result<Vec<String>, ApiError> {
    let loc = || vec![json!("body"), json!("entity_types")];
    if value.is_empty() {
        return Err(crate::api::validation::validation_error(
            loc(),
            "entity_types cannot be empty",
            "value_error",
        ));
    }
    let mut unknown: Vec<&str> = value
        .iter()
        .filter(|t| !SEARCH_ENTITY_TYPES.contains(&t.as_str()))
        .map(|t| t.as_str())
        .collect();
    unknown.sort_unstable();
    if !unknown.is_empty() {
        return Err(crate::api::validation::validation_error(
            loc(),
            &format!(
                "Unknown entity types: {} (allowed: {})",
                unknown.join(", "),
                SEARCH_ENTITY_TYPES.join(", ")
            ),
            "value_error",
        ));
    }
    let mut deduped: Vec<String> = Vec::new();
    for t in value {
        if !deduped.iter().any(|d| d == t) {
            deduped.push(t.clone());
        }
    }
    Ok(deduped)
}

fn parse_entity_types_value(value: &Value) -> Result<Vec<String>, ApiError> {
    let loc = || vec![json!("body"), json!("entity_types")];
    let Some(items) = value.as_array() else {
        return Err(crate::api::validation::validation_error(
            loc(),
            "Input should be a valid list",
            "list_type",
        ));
    };
    let mut parsed = Vec::with_capacity(items.len());
    for (index, item) in items.iter().enumerate() {
        let Some(text) = item.as_str() else {
            return Err(crate::api::validation::validation_error(
                vec![json!("body"), json!("entity_types"), json!(index)],
                "Input should be a valid string",
                "string_type",
            ));
        };
        parsed.push(text.to_string());
    }
    validate_entity_types(&parsed)
}

fn audit_ip(headers: &HeaderMap, peer: SocketAddr, state: &Arc<AppState>) -> Option<String> {
    request_client_ip(headers, Some(peer), &state.config.trusted_proxy_hosts)
}

fn human_user_id(principal: &crate::api::deps::Principal) -> Result<i32, ApiError> {
    require_human(principal)?;
    principal
        .human_user()
        .map(|user| user.id)
        .ok_or_else(ApiError::unauthorized)
}

#[utoipa::path(
    get,
    path = "/api/v1/search/saved",
    operation_id = "list_saved_searches",
    responses(
        (status = 200, description = "Caller's saved queries", body = Vec<SavedSearchRead>),
    ),
)]
pub async fn list_saved_searches(
    State(state): State<Arc<AppState>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
) -> Result<Json<Vec<SavedSearchRead>>, ApiError> {
    let user_id = human_user_id(&principal)?;
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, SavedSearchRow>(
        "SELECT id, org_id, user_id, name, query, entity_types_json, created_at \
         FROM saved_searches WHERE org_id = $1 AND user_id = $2 \
         ORDER BY name ASC, id ASC",
    )
    .bind(membership.org_id)
    .bind(user_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(rows.iter().map(to_read).collect()))
}

#[utoipa::path(
    post,
    path = "/api/v1/search/saved",
    operation_id = "create_saved_search",
    request_body(content = serde_json::Value, description = "SavedSearchCreateRequest"),
    responses(
        (status = 201, description = "Created saved query", body = SavedSearchRead),
    ),
)]
pub async fn create_saved_search(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    body: axum::body::Bytes,
) -> Result<(axum::http::StatusCode, Json<SavedSearchRead>), ApiError> {
    let user_id = human_user_id(&principal)?;
    let body = parse_json_body(&body)?;
    let obj = crate::api::validation::as_object(&body)?;
    let name = req_string_len(&body, "name", 1, 120)?;
    let query = req_string_len(&body, "query", 1, 500)?;
    let entity_types = match obj.get("entity_types") {
        None => DEFAULT_SAVED_SEARCH_TYPES
            .iter()
            .map(|t| t.to_string())
            .collect(),
        Some(Value::Null) => {
            return Err(crate::api::validation::validation_error(
                vec![json!("body"), json!("entity_types")],
                "Input should be a valid list",
                "list_type",
            ));
        }
        Some(value) => parse_entity_types_value(value)?,
    };
    let pool = state.require_pool()?;
    let mut tx = begin(pool).await?;
    let row = sqlx::query_as::<_, SavedSearchRow>(
        "INSERT INTO saved_searches (org_id, user_id, name, query, entity_types_json) \
         VALUES ($1, $2, $3, $4, $5) RETURNING \
         id, org_id, user_id, name, query, entity_types_json, created_at",
    )
    .bind(membership.org_id)
    .bind(user_id)
    .bind(&name)
    .bind(&query)
    .bind(serde_json::to_string(&entity_types).unwrap_or_default())
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    crate::api::audit::record_audit(
        &mut *tx,
        membership.org_id,
        "saved_search.create",
        "saved_search",
        Some(&row.id.to_string()),
        actor_id(&principal),
        Some(&json!({
            "name": row.name,
            "entity_types": entity_types,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok((axum::http::StatusCode::CREATED, Json(to_read(&row))))
}

#[utoipa::path(
    get,
    path = "/api/v1/search/saved/{saved_id}",
    operation_id = "get_saved_search",
    params(("saved_id" = i32, Path, description = "Saved search id")),
    responses(
        (status = 200, description = "Saved query", body = SavedSearchRead),
    ),
)]
pub async fn get_saved_search(
    State(state): State<Arc<AppState>>,
    Path(saved_id): Path<i32>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
) -> Result<Json<SavedSearchRead>, ApiError> {
    let user_id = human_user_id(&principal)?;
    let pool = state.require_pool()?;
    let row = get_own_saved(pool, membership.org_id, user_id, saved_id).await?;
    Ok(Json(to_read(&row)))
}

#[utoipa::path(
    patch,
    path = "/api/v1/search/saved/{saved_id}",
    operation_id = "update_saved_search",
    params(("saved_id" = i32, Path, description = "Saved search id")),
    request_body(content = serde_json::Value, description = "SavedSearchPatchRequest"),
    responses(
        (status = 200, description = "Updated saved query", body = SavedSearchRead),
    ),
)]
pub async fn update_saved_search(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(saved_id): Path<i32>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    body: axum::body::Bytes,
) -> Result<Json<SavedSearchRead>, ApiError> {
    let user_id = human_user_id(&principal)?;
    let body = parse_json_body(&body)?;
    reject_explicit_nulls(&body, &["name", "query", "entity_types"])?;
    let obj = crate::api::validation::as_object(&body)?;
    let new_name = if field_present(&body, "name") {
        Some(req_string_len(&body, "name", 1, 120)?)
    } else {
        None
    };
    let new_query = if field_present(&body, "query") {
        Some(req_string_len(&body, "query", 1, 500)?)
    } else {
        None
    };
    let new_entity_types = match obj.get("entity_types") {
        None => None,
        Some(value) => Some(parse_entity_types_value(value)?),
    };
    let mut changed: Vec<&str> = Vec::new();
    if field_present(&body, "name") {
        changed.push("name");
    }
    if field_present(&body, "query") {
        changed.push("query");
    }
    if field_present(&body, "entity_types") {
        changed.push("entity_types");
    }
    changed.sort_unstable();
    let pool = state.require_pool()?;
    let mut tx = begin(pool).await?;
    let mut row = get_own_saved_tx(&mut tx, membership.org_id, user_id, saved_id).await?;
    if let Some(name) = &new_name {
        row.name = name.clone();
    }
    if let Some(query) = &new_query {
        row.query = query.clone();
    }
    if let Some(types) = &new_entity_types {
        row.entity_types_json = serde_json::to_string(types).unwrap_or_default();
    }
    sqlx::query(
        "UPDATE saved_searches SET name = $1, query = $2, entity_types_json = $3 \
         WHERE id = $4 AND org_id = $5 AND user_id = $6",
    )
    .bind(&row.name)
    .bind(&row.query)
    .bind(&row.entity_types_json)
    .bind(row.id)
    .bind(membership.org_id)
    .bind(user_id)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    crate::api::audit::record_audit(
        &mut *tx,
        membership.org_id,
        "saved_search.update",
        "saved_search",
        Some(&row.id.to_string()),
        actor_id(&principal),
        Some(&json!({
            "name": row.name,
            "changed": changed,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(to_read(&row)))
}

#[utoipa::path(
    delete,
    path = "/api/v1/search/saved/{saved_id}",
    operation_id = "delete_saved_search",
    params(("saved_id" = i32, Path, description = "Saved search id")),
    responses((status = 204, description = "Deleted")),
)]
pub async fn delete_saved_search(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(saved_id): Path<i32>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    let user_id = human_user_id(&principal)?;
    let pool = state.require_pool()?;
    let mut tx = begin(pool).await?;
    let row = get_own_saved_tx(&mut tx, membership.org_id, user_id, saved_id).await?;
    sqlx::query("DELETE FROM saved_searches WHERE id = $1 AND org_id = $2 AND user_id = $3")
        .bind(row.id)
        .bind(membership.org_id)
        .bind(user_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    crate::api::audit::record_audit(
        &mut *tx,
        membership.org_id,
        "saved_search.delete",
        "saved_search",
        Some(&row.id.to_string()),
        actor_id(&principal),
        Some(&json!({ "name": row.name })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(axum::http::StatusCode::NO_CONTENT)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn like_pattern_escapes_metacharacters() {
        assert_eq!(like_pattern("50%_x\\y"), "%50\\%\\_x\\\\y%");
    }

    #[test]
    fn parse_types_defaults_and_dedupes() {
        assert_eq!(
            parse_types(None).unwrap(),
            SEARCH_ENTITY_TYPES
                .iter()
                .map(|t| t.to_string())
                .collect::<Vec<_>>()
        );
        assert_eq!(
            parse_types(Some(" monitors, monitors ,incidents")).unwrap(),
            vec!["monitors".to_string(), "incidents".to_string()]
        );
    }

    #[test]
    fn parse_types_rejects_empty_and_unknown() {
        assert!(matches!(
            parse_types(Some(" , ")),
            Err(ApiError::Unprocessable(_))
        ));
        assert!(matches!(
            parse_types(Some("monitors,widgets")),
            Err(ApiError::Unprocessable(_))
        ));
    }

    #[test]
    fn validate_entity_types_rejects_bad_values() {
        assert!(validate_entity_types(&[]).is_err());
        assert!(validate_entity_types(&["monitors".to_string(), "nope".to_string()]).is_err());
        assert_eq!(
            validate_entity_types(&[
                "monitors".to_string(),
                "monitors".to_string(),
                "services".to_string()
            ])
            .unwrap(),
            vec!["monitors".to_string(), "services".to_string()]
        );
    }
}
