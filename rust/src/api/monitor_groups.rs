//! Monitor group CRUD, ported from `backend/app/api/v1/monitor_groups.py`
//! (V6.2). Groups are named, colored folders; deleting a group ungroups
//! its monitors via an explicit UPDATE (never deletes them).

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
use serde_json::Value;
use sqlx::{FromRow, PgPool, Postgres, QueryBuilder};
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, is_unique_violation, request_client_ip};
use crate::api::deps::CurrentMembership;
use crate::api::monitors::require_writer;
use crate::api::validation::{
    as_object, field_present, opt_string, parse_json_body, req_string_len, validation_error,
};
use crate::error::ApiError;
use crate::state::AppState;

fn loc(field: &str) -> Vec<Value> {
    vec![serde_json::json!("body"), serde_json::json!(field)]
}

const SLUG_PATTERN: &str = r"^[a-z0-9]+(?:-[a-z0-9]+)*$";
const COLOR_PATTERN: &str = r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$";
const DEFAULT_COLOR: &str = "#3b82f6";
const GROUP_NOT_FOUND: &str = "Monitor group not found";
const SLUG_TAKEN: &str = "Slug already in use";

#[derive(Debug, Clone, FromRow)]
struct MonitorGroupRow {
    id: i32,
    org_id: i32,
    name: String,
    slug: String,
    description: Option<String>,
    color: String,
    created_at: DateTime<Utc>,
}

#[derive(Serialize, ToSchema)]
pub(crate) struct MonitorGroupRead {
    id: i32,
    org_id: i32,
    name: String,
    slug: String,
    description: Option<String>,
    color: String,
    created_at: DateTime<Utc>,
}

fn group_read(row: &MonitorGroupRow) -> MonitorGroupRead {
    MonitorGroupRead {
        id: row.id,
        org_id: row.org_id,
        name: row.name.clone(),
        slug: row.slug.clone(),
        description: row.description.clone(),
        color: row.color.clone(),
        created_at: row.created_at,
    }
}

/// Derive a URL-safe slug from a group name: lowercase, non-alphanumeric
/// runs collapsed to single dashes, leading/trailing dashes trimmed.
fn slugify(name: &str) -> String {
    let mut out = String::new();
    let mut pending_dash = false;
    for ch in name.chars() {
        if ch.is_ascii_alphanumeric() {
            if pending_dash && !out.is_empty() {
                out.push('-');
            }
            pending_dash = false;
            out.push(ch.to_ascii_lowercase());
        } else {
            pending_dash = true;
        }
    }
    out
}

fn valid_slug(slug: &str) -> bool {
    !slug.is_empty()
        && slug
            .chars()
            .all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '-')
        && !slug.starts_with('-')
        && !slug.ends_with('-')
        && !slug.contains("--")
}

fn valid_color(color: &str) -> bool {
    let Some(hex) = color.strip_prefix('#') else {
        return false;
    };
    (hex.len() == 3 || hex.len() == 6) && hex.chars().all(|c| c.is_ascii_hexdigit())
}

fn pattern_error(field: &str, pattern: &str) -> ApiError {
    validation_error(
        loc(field),
        &format!("String should match pattern '{pattern}'"),
        "pattern",
    )
}

async fn get_org_group(
    pool: &PgPool,
    org_id: i32,
    group_id: i32,
) -> Result<MonitorGroupRow, ApiError> {
    sqlx::query_as::<_, MonitorGroupRow>(
        "SELECT id, org_id, name, slug, description, color, created_at \
         FROM monitor_groups WHERE id = $1 AND org_id = $2",
    )
    .bind(group_id)
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found(GROUP_NOT_FOUND))
}

async fn slug_taken(
    pool: &PgPool,
    org_id: i32,
    slug: &str,
    exclude_id: Option<i32>,
) -> Result<bool, ApiError> {
    let exists: Option<i32> = match exclude_id {
        Some(id) => sqlx::query_scalar::<_, i32>(
            "SELECT id FROM monitor_groups WHERE org_id = $1 AND slug = $2 AND id != $3",
        )
        .bind(org_id)
        .bind(slug)
        .bind(id)
        .fetch_optional(pool)
        .await
        .map_err(|_| ApiError::Internal)?,
        None => sqlx::query_scalar::<_, i32>(
            "SELECT id FROM monitor_groups WHERE org_id = $1 AND slug = $2",
        )
        .bind(org_id)
        .bind(slug)
        .fetch_optional(pool)
        .await
        .map_err(|_| ApiError::Internal)?,
    };
    Ok(exists.is_some())
}

#[utoipa::path(
    get,
    path = "/api/v1/monitor-groups",
    operation_id = "list_groups",
    responses(
        (status = 200, description = "List groups", body = Vec<MonitorGroupRead>),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_groups(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<Json<Vec<MonitorGroupRead>>, ApiError> {
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, MonitorGroupRow>(
        "SELECT id, org_id, name, slug, description, color, created_at \
         FROM monitor_groups WHERE org_id = $1 ORDER BY name, id",
    )
    .bind(membership.membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(rows.iter().map(group_read).collect()))
}

#[utoipa::path(
    post,
    path = "/api/v1/monitor-groups",
    operation_id = "create_group",
    request_body(content = serde_json::Value, description = "Create group request"),
    responses(
        (status = 201, description = "Create group", body = MonitorGroupRead),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_group(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    body_bytes: Bytes,
) -> Result<(StatusCode, Json<MonitorGroupRead>), ApiError> {
    require_writer(&membership).await?;
    let body = parse_json_body(&body_bytes)?;
    let name = req_string_len(&body, "name", 1, 120)?;
    let slug = match as_object(&body)?.get("slug") {
        None | Some(Value::Null) => slugify(&name),
        Some(value) => {
            let text = value.as_str().ok_or_else(|| {
                validation_error(loc("slug"), "Input should be a valid string", "string_type")
            })?;
            if text.len() > 120 {
                return Err(validation_error(
                    loc("slug"),
                    "String should have at most 120 characters",
                    "string_too_long",
                ));
            }
            if !valid_slug(text) {
                return Err(pattern_error("slug", SLUG_PATTERN));
            }
            text.to_string()
        }
    };
    if slug.is_empty() || !valid_slug(&slug) {
        return Err(ApiError::unprocessable(
            "Could not derive a slug from the name — provide one explicitly \
             (lowercase letters, digits and single dashes)",
        ));
    }
    let description = opt_string(&body, "description", Some(500))?;
    let color = match as_object(&body)?.get("color") {
        None => DEFAULT_COLOR.to_string(),
        Some(Value::Null) => {
            return Err(validation_error(
                loc("color"),
                "Input should be a valid string",
                "string_type",
            ));
        }
        Some(value) => {
            let text = value.as_str().ok_or_else(|| {
                validation_error(
                    loc("color"),
                    "Input should be a valid string",
                    "string_type",
                )
            })?;
            if !valid_color(text) {
                return Err(pattern_error("color", COLOR_PATTERN));
            }
            text.to_string()
        }
    };
    let org_id = membership.membership.org_id;
    let pool = state.require_pool()?;
    if slug_taken(pool, org_id, &slug, None).await? {
        return Err(ApiError::conflict(SLUG_TAKEN));
    }
    let mut tx = begin(pool).await?;
    let created = sqlx::query_as::<_, MonitorGroupRow>(
        "INSERT INTO monitor_groups (org_id, name, slug, description, color) \
         VALUES ($1, $2, $3, $4, $5) RETURNING id, org_id, name, slug, description, color, created_at",
    )
    .bind(org_id)
    .bind(&name)
    .bind(&slug)
    .bind(&description)
    .bind(&color)
    .fetch_one(&mut *tx)
    .await
    .map_err(|err| {
        if is_unique_violation(&err) {
            ApiError::conflict(SLUG_TAKEN)
        } else {
            ApiError::Internal
        }
    })?;
    let ip = request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts);
    record_audit(
        &mut *tx,
        org_id,
        "monitor_group.create",
        "monitor_group",
        Some(&created.id.to_string()),
        actor_id(&membership.principal),
        Some(&serde_json::json!({ "name": created.name, "slug": created.slug })),
        ip.as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok((StatusCode::CREATED, Json(group_read(&created))))
}

#[utoipa::path(
    get,
    path = "/api/v1/monitor-groups/{group_id}",
    operation_id = "get_group",
    params(
        ("group_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Get group", body = MonitorGroupRead),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn get_group(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(group_id): Path<i32>,
) -> Result<Json<MonitorGroupRead>, ApiError> {
    let pool = state.require_pool()?;
    let row = get_org_group(pool, membership.membership.org_id, group_id).await?;
    Ok(Json(group_read(&row)))
}

/// Present-fields-only PATCH. `name`/`slug`/`color` reject explicit null;
/// `description` may be cleared with null.
#[utoipa::path(
    patch,
    path = "/api/v1/monitor-groups/{group_id}",
    operation_id = "update_group",
    params(
        ("group_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Update group request"),
    responses(
        (status = 200, description = "Update group", body = MonitorGroupRead),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn update_group(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(group_id): Path<i32>,
    body_bytes: Bytes,
) -> Result<Json<MonitorGroupRead>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let current = get_org_group(pool, org_id, group_id).await?;
    let body = parse_json_body(&body_bytes)?;
    let obj = as_object(&body)?;

    // Validate present fields, preserving omitted-vs-null semantics.
    let mut updates: Vec<(&str, Value)> = Vec::new();
    if field_present(&body, "name") {
        let Some(value) = obj.get("name") else {
            unreachable!("field_present checked");
        };
        if value.is_null() {
            return Err(ApiError::unprocessable("name cannot be null"));
        }
        let text = value.as_str().ok_or_else(|| {
            validation_error(loc("name"), "Input should be a valid string", "string_type")
        })?;
        if text.is_empty() {
            return Err(validation_error(
                loc("name"),
                "String should have at least 1 character",
                "string_too_short",
            ));
        }
        if text.len() > 120 {
            return Err(validation_error(
                loc("name"),
                "String should have at most 120 characters",
                "string_too_long",
            ));
        }
        updates.push(("name", Value::String(text.to_string())));
    }
    if field_present(&body, "slug") {
        let value = obj.get("slug").expect("field_present checked");
        if value.is_null() {
            return Err(ApiError::unprocessable("slug cannot be null"));
        }
        let text = value.as_str().ok_or_else(|| {
            validation_error(loc("slug"), "Input should be a valid string", "string_type")
        })?;
        if text.len() > 120 {
            return Err(validation_error(
                loc("slug"),
                "String should have at most 120 characters",
                "string_too_long",
            ));
        }
        if !valid_slug(text) {
            return Err(pattern_error("slug", SLUG_PATTERN));
        }
        updates.push(("slug", Value::String(text.to_string())));
    }
    if field_present(&body, "description") {
        let value = obj.get("description").expect("field_present checked");
        if value.is_null() {
            updates.push(("description", Value::Null));
        } else {
            let text = value.as_str().ok_or_else(|| {
                validation_error(
                    loc("description"),
                    "Input should be a valid string",
                    "string_type",
                )
            })?;
            if text.len() > 500 {
                return Err(validation_error(
                    loc("description"),
                    "String should have at most 500 characters",
                    "string_too_long",
                ));
            }
            updates.push(("description", Value::String(text.to_string())));
        }
    }
    if field_present(&body, "color") {
        let value = obj.get("color").expect("field_present checked");
        if value.is_null() {
            return Err(ApiError::unprocessable("color cannot be null"));
        }
        let text = value.as_str().ok_or_else(|| {
            validation_error(
                loc("color"),
                "Input should be a valid string",
                "string_type",
            )
        })?;
        if !valid_color(text) {
            return Err(pattern_error("color", COLOR_PATTERN));
        }
        updates.push(("color", Value::String(text.to_string())));
    }

    let contested_slug = updates
        .iter()
        .find(|(field, _)| *field == "slug")
        .and_then(|(_, value)| value.as_str());
    if let Some(slug) = contested_slug {
        if slug_taken(pool, org_id, slug, Some(group_id)).await? {
            return Err(ApiError::conflict(SLUG_TAKEN));
        }
    }

    let mut tx = begin(pool).await?;
    let mut updated = current.clone();
    if !updates.is_empty() {
        let mut qb = QueryBuilder::<Postgres>::new("UPDATE monitor_groups SET ");
        let mut first = true;
        for (field, value) in &updates {
            if !first {
                qb.push(", ");
            }
            first = false;
            qb.push(*field).push(" = ");
            match value {
                Value::String(text) => qb.push_bind(text.clone()),
                Value::Null => qb.push_bind::<Option<String>>(None),
                _ => unreachable!("updates only carry strings or null"),
            };
        }
        qb.push(" WHERE id = ").push_bind(group_id);
        qb.push(" AND org_id = ").push_bind(org_id);
        qb.push(" RETURNING id, org_id, name, slug, description, color, created_at");
        updated = qb
            .build_query_as::<MonitorGroupRow>()
            .fetch_optional(&mut *tx)
            .await
            .map_err(|err| {
                if is_unique_violation(&err) {
                    ApiError::conflict(SLUG_TAKEN)
                } else {
                    ApiError::Internal
                }
            })?
            .ok_or_else(|| ApiError::not_found(GROUP_NOT_FOUND))?;
    }
    let mut changed: Vec<&str> = updates.iter().map(|(field, _)| *field).collect();
    changed.sort_unstable();
    let ip = request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts);
    record_audit(
        &mut *tx,
        org_id,
        "monitor_group.update",
        "monitor_group",
        Some(&updated.id.to_string()),
        actor_id(&membership.principal),
        Some(&serde_json::json!({ "name": updated.name, "changed": changed })),
        ip.as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(group_read(&updated)))
}

#[utoipa::path(
    delete,
    path = "/api/v1/monitor-groups/{group_id}",
    operation_id = "delete_group",
    params(
        ("group_id" = i32, Path),
    ),
    responses(
        (status = 204, description = "Delete group"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn delete_group(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(group_id): Path<i32>,
) -> Result<StatusCode, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let group = get_org_group(pool, org_id, group_id).await?;
    let mut tx = begin(pool).await?;
    // Ungroup first: deleting a group never deletes its monitors.
    sqlx::query("UPDATE monitors SET group_id = NULL WHERE group_id = $1 AND org_id = $2")
        .bind(group_id)
        .bind(org_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    let ip = request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts);
    record_audit(
        &mut *tx,
        org_id,
        "monitor_group.delete",
        "monitor_group",
        Some(&group.id.to_string()),
        actor_id(&membership.principal),
        Some(&serde_json::json!({ "name": group.name, "slug": group.slug })),
        ip.as_deref(),
    )
    .await?;
    sqlx::query("DELETE FROM monitor_groups WHERE id = $1 AND org_id = $2")
        .bind(group_id)
        .bind(org_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}
