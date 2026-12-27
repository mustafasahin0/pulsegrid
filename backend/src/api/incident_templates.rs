//! Port of `backend/app/api/v1/incident_templates.py` (V8.4 incident
//! templates & quick-declare).
//!
//! Org-scoped CRUD for reusable incident declaration blueprints plus
//! `POST /{id}/declare`, which opens an incident from a template.
//! Slugs follow the runbooks convention: derived from the name when
//! omitted, unique per org (409 on collision). Declare dispatch to
//! alert channels / webhooks is worker-side and not ported; recurrence
//! fingerprinting and monitor auto-attach runbooks are ported.

use std::net::SocketAddr;
use std::sync::Arc;

use axum::body::Bytes;
use axum::extract::{ConnectInfo, Path, State};
use axum::http::{HeaderMap, StatusCode};
use axum::response::{IntoResponse, Json};
use chrono::{DateTime, Utc};
use serde::Serialize;
use serde_json::{json, Value};
use sqlx::{FromRow, PgPool, QueryBuilder};

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, is_unique_violation, request_client_ip};
use crate::api::deps::CurrentMembership;
use crate::api::incidents::{get_org_incident, incident_read, IncidentRead};
use crate::api::monitors::require_writer;
use crate::api::runbooks::{auto_attach_runbooks, slugify, valid_slug};
use crate::api::validation::{
    as_integer, as_object, field_present, opt_string, parse_json_body, req_string_len,
    validation_error,
};
use crate::core::recurrence::{incident_fingerprint, record_incident_recurrence};
use crate::error::ApiError;
use crate::state::AppState;

fn loc(field: &str) -> Vec<Value> {
    vec![json!("body"), json!(field)]
}

const SEVERITIES: [&str; 3] = ["critical", "major", "minor"];

fn audit_ip(headers: &HeaderMap, peer: SocketAddr, state: &Arc<AppState>) -> Option<String> {
    request_client_ip(headers, Some(peer), &state.config.trusted_proxy_hosts)
}

fn enum_error(loc: Vec<Value>, allowed: &[&str]) -> ApiError {
    let joined = allowed
        .iter()
        .map(|v| format!("'{v}'"))
        .collect::<Vec<_>>()
        .join(", ");
    validation_error(loc, &format!("Input should be {joined}"), "enum")
}

fn slug_pattern_error() -> ApiError {
    validation_error(
        loc("slug"),
        "String should match pattern ^[a-z0-9]+(?:-[a-z0-9]+)*$",
        "pattern",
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

async fn slug_taken(
    pool: &PgPool,
    org_id: i32,
    slug: &str,
    exclude_id: Option<i32>,
) -> Result<bool, ApiError> {
    let found: Option<i32> = match exclude_id {
        Some(exclude) => sqlx::query_scalar(
            "SELECT id FROM incident_templates \
             WHERE org_id = $1 AND slug = $2 AND id != $3",
        )
        .bind(org_id)
        .bind(slug)
        .bind(exclude)
        .fetch_optional(pool)
        .await
        .map_err(|_| ApiError::Internal)?,
        None => {
            sqlx::query_scalar("SELECT id FROM incident_templates WHERE org_id = $1 AND slug = $2")
                .bind(org_id)
                .bind(slug)
                .fetch_optional(pool)
                .await
                .map_err(|_| ApiError::Internal)?
        }
    };
    Ok(found.is_some())
}

async fn validate_default_runbook(
    pool: &PgPool,
    org_id: i32,
    runbook_id: Option<i32>,
) -> Result<(), ApiError> {
    let Some(runbook_id) = runbook_id else {
        return Ok(());
    };
    let found: Option<i32> =
        sqlx::query_scalar("SELECT id FROM runbooks WHERE id = $1 AND org_id = $2")
            .bind(runbook_id)
            .bind(org_id)
            .fetch_optional(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
    if found.is_none() {
        return Err(ApiError::not_found("Runbook not found"));
    }
    Ok(())
}

fn opt_int_field(body: &Value, field: &str) -> Result<Option<i32>, ApiError> {
    match as_object(body)?.get(field) {
        None | Some(Value::Null) => Ok(None),
        Some(value) => Ok(Some(as_integer(value, field)? as i32)),
    }
}

fn opt_bool_field(body: &Value, field: &str) -> Result<Option<bool>, ApiError> {
    match as_object(body)?.get(field) {
        None | Some(Value::Null) => Ok(None),
        Some(value) => value.as_bool().map(Some).ok_or_else(|| {
            validation_error(loc(field), "Input should be a valid boolean", "bool_type")
        }),
    }
}

fn severity_field(body: &Value, field: &str) -> Result<Option<String>, ApiError> {
    match as_object(body)?.get(field) {
        None | Some(Value::Null) => Ok(None),
        Some(Value::String(sev)) => {
            if SEVERITIES.contains(&sev.as_str()) {
                Ok(Some(sev.clone()))
            } else {
                Err(enum_error(loc(field), &SEVERITIES))
            }
        }
        Some(_) => Err(validation_error(
            loc(field),
            "Input should be a valid string",
            "string_type",
        )),
    }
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
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_incident_template(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    body: Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let body = parse_json_body(&body)?;
    as_object(&body)?;
    let name = req_string_len(&body, "name", 1, 120)?;
    let slug = match opt_string(&body, "slug", Some(120))? {
        Some(slug) => {
            if !valid_slug(&slug) {
                return Err(slug_pattern_error());
            }
            slug
        }
        None => {
            let derived = slugify(&name);
            if derived.is_empty() {
                return Err(ApiError::unprocessable(
                    "Could not derive a slug from the name — provide one explicitly",
                ));
            }
            derived
        }
    };
    let default_title = req_string_len(&body, "default_title", 1, 255)?;
    let default_severity = match as_object(&body)?.get("default_severity") {
        None | Some(Value::Null) => "major".to_string(),
        Some(_) => severity_field(&body, "default_severity")?.expect("severity present"),
    };
    let default_message = match opt_string(&body, "default_message", Some(4000))? {
        Some(message) if message.chars().count() > 4000 => {
            return Err(validation_error(
                loc("default_message"),
                "String should have at most 4000 characters",
                "string_too_long",
            ))
        }
        other => other,
    };
    let is_public = opt_bool_field(&body, "is_public")?.unwrap_or(true);
    let default_runbook_id = opt_int_field(&body, "default_runbook_id")?;
    if slug_taken(pool, org_id, &slug, None).await? {
        return Err(ApiError::conflict("Slug already in use"));
    }
    validate_default_runbook(pool, org_id, default_runbook_id).await?;

    let mut tx = begin(pool).await?;
    let insert_result = sqlx::query_as::<_, TemplateRow>(sqlx::AssertSqlSafe(format!(
        "INSERT INTO incident_templates \
         (org_id, name, slug, default_title, default_severity, default_message, \
          is_public, default_runbook_id, created_by_id) \
         VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9) RETURNING {TEMPLATE_COLUMNS}"
    )))
    .bind(org_id)
    .bind(&name)
    .bind(&slug)
    .bind(&default_title)
    .bind(&default_severity)
    .bind(&default_message)
    .bind(is_public)
    .bind(default_runbook_id)
    .bind(actor_id(&membership.principal))
    .fetch_one(&mut *tx)
    .await;
    let row = match insert_result {
        Ok(row) => row,
        Err(err) if is_unique_violation(&err) => {
            tx.rollback().await.map_err(|_| ApiError::Internal)?;
            if slug_taken(pool, org_id, &slug, None).await? {
                return Err(ApiError::conflict("Slug already in use"));
            }
            return Err(ApiError::Internal);
        }
        Err(_) => return Err(ApiError::Internal),
    };
    record_audit(
        &mut *tx,
        org_id,
        "incident_template.create",
        "incident_template",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "name": row.name,
            "slug": slug,
            "default_severity": default_severity,
            "default_runbook_id": default_runbook_id,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok((StatusCode::CREATED, Json(template_read(&row))))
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
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn update_incident_template(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(template_id): Path<i32>,
    membership: CurrentMembership,
    body: Bytes,
) -> Result<Json<IncidentTemplateRead>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let row = get_org_template(pool, org_id, template_id).await?;
    let body = parse_json_body(&body)?;
    let object = as_object(&body)?;
    // NOT NULL fields reject explicit nulls at the schema level.
    for field in [
        "name",
        "slug",
        "default_title",
        "default_severity",
        "is_public",
    ] {
        if field_present(&body, field) && object.get(field) == Some(&Value::Null) {
            return Err(validation_error(
                loc(field),
                &format!("{field} cannot be null"),
                "value_error",
            ));
        }
    }
    let mut updates: Vec<(&str, Value)> = Vec::new();
    if let Some(_value) = object.get("name") {
        let name = req_string_len(&body, "name", 1, 120)?;
        updates.push(("name", json!(name)));
    }
    if let Some(value) = object.get("slug") {
        let slug = value.as_str().ok_or_else(|| {
            validation_error(loc("slug"), "Input should be a valid string", "string_type")
        })?;
        if slug.chars().count() > 120 {
            return Err(validation_error(
                loc("slug"),
                "String should have at most 120 characters",
                "string_too_long",
            ));
        }
        if !valid_slug(slug) {
            return Err(slug_pattern_error());
        }
        updates.push(("slug", json!(slug)));
    }
    if let Some(_value) = object.get("default_title") {
        let title = req_string_len(&body, "default_title", 1, 255)?;
        updates.push(("default_title", json!(title)));
    }
    if let Some(_value) = object.get("default_severity") {
        let severity = severity_field(&body, "default_severity")?.expect("severity present");
        updates.push(("default_severity", json!(severity)));
    }
    if let Some(value) = object.get("default_message") {
        if value.is_null() {
            updates.push(("default_message", Value::Null));
        } else {
            let message =
                opt_string(&body, "default_message", Some(4000))?.expect("message present");
            if message.chars().count() > 4000 {
                return Err(validation_error(
                    loc("default_message"),
                    "String should have at most 4000 characters",
                    "string_too_long",
                ));
            }
            updates.push(("default_message", json!(message)));
        }
    }
    if let Some(_value) = object.get("is_public") {
        let is_public = opt_bool_field(&body, "is_public")?.expect("is_public present");
        updates.push(("is_public", json!(is_public)));
    }
    if let Some(_value) = object.get("default_runbook_id") {
        let runbook_id = opt_int_field(&body, "default_runbook_id")?;
        validate_default_runbook(pool, org_id, runbook_id).await?;
        updates.push(("default_runbook_id", json!(runbook_id)));
    }
    if let Some((_, slug_value)) = updates.iter().find(|(key, _)| *key == "slug") {
        if slug_taken(
            pool,
            org_id,
            slug_value.as_str().unwrap_or_default(),
            Some(template_id),
        )
        .await?
        {
            return Err(ApiError::conflict("Slug already in use"));
        }
    }
    let changed: Vec<String> = updates
        .iter()
        .map(|(key, _)| key.to_string())
        .collect::<Vec<_>>();
    let mut changed_sorted = changed.clone();
    changed_sorted.sort();

    let mut tx = begin(pool).await?;
    if !updates.is_empty() {
        let mut qb = QueryBuilder::<sqlx::Postgres>::new("UPDATE incident_templates SET ");
        for (index, (key, value)) in updates.iter().enumerate() {
            if index > 0 {
                qb.push(", ");
            }
            qb.push(*key).push(" = ");
            match value {
                Value::Null => qb.push("NULL"),
                Value::Bool(b) => qb.push_bind(*b),
                Value::String(s) => qb.push_bind(s.clone()),
                Value::Number(n) => qb.push_bind(n.as_i64().unwrap_or(0)),
                _ => qb.push("NULL"),
            };
        }
        qb.push(" WHERE id = ").push_bind(template_id);
        qb.build()
            .execute(&mut *tx)
            .await
            .map_err(|_| ApiError::Internal)?;
    }
    record_audit(
        &mut *tx,
        org_id,
        "incident_template.update",
        "incident_template",
        Some(&template_id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({ "name": row.name, "changed": changed_sorted })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    match tx.commit().await {
        Ok(()) => {}
        Err(err) if is_unique_violation(&err) => {
            let contested = updates
                .iter()
                .find(|(key, _)| *key == "slug")
                .and_then(|(_, value)| value.as_str());
            if let Some(slug) = contested {
                if slug_taken(pool, org_id, slug, Some(template_id)).await? {
                    return Err(ApiError::conflict("Slug already in use"));
                }
            }
            return Err(ApiError::Internal);
        }
        Err(_) => return Err(ApiError::Internal),
    }
    let row = get_org_template(pool, org_id, template_id).await?;
    Ok(Json(template_read(&row)))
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
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn delete_incident_template(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(template_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let row = get_org_template(pool, org_id, template_id).await?;
    let mut tx = begin(pool).await?;
    record_audit(
        &mut *tx,
        org_id,
        "incident_template.delete",
        "incident_template",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({ "name": row.name })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    sqlx::query("DELETE FROM incident_templates WHERE id = $1")
        .bind(row.id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

#[derive(Serialize)]
pub(crate) struct DeclareResponse {
    pub incident: IncidentRead,
    pub runbook_run_id: Option<i32>,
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
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn declare_incident_from_template(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(template_id): Path<i32>,
    membership: CurrentMembership,
    body: Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let template = get_org_template(pool, org_id, template_id).await?;
    let body = parse_json_body(&body)?;
    let object = as_object(&body)?;
    let title = match object.get("title") {
        Some(Value::String(value)) if !value.is_empty() => {
            if value.chars().count() > 255 {
                return Err(validation_error(
                    loc("title"),
                    "String should have at most 255 characters",
                    "string_too_long",
                ));
            }
            value.clone()
        }
        Some(Value::String(_)) => template.default_title.clone(),
        Some(_) => {
            return Err(validation_error(
                loc("title"),
                "Input should be a valid string",
                "string_type",
            ))
        }
        None => template.default_title.clone(),
    };
    let severity = match severity_field(&body, "severity")? {
        Some(severity) => severity,
        None => template.default_severity.clone(),
    };
    // An explicit null message suppresses the initial update; an omitted
    // one falls back to the template's default_message.
    let message = if field_present(&body, "message") {
        match object.get("message") {
            Some(Value::Null) => None,
            Some(Value::String(value)) => {
                if value.chars().count() > 4000 {
                    return Err(validation_error(
                        loc("message"),
                        "String should have at most 4000 characters",
                        "string_too_long",
                    ));
                }
                Some(value.clone())
            }
            Some(_) => {
                return Err(validation_error(
                    loc("message"),
                    "Input should be a valid string",
                    "string_type",
                ))
            }
            None => None,
        }
    } else {
        template.default_message.clone()
    };
    let is_public = opt_bool_field(&body, "is_public")?.unwrap_or(template.is_public);
    let monitor_id = opt_int_field(&body, "monitor_id")?;
    if let Some(monitor_id) = monitor_id {
        let found: Option<i32> =
            sqlx::query_scalar("SELECT id FROM monitors WHERE id = $1 AND org_id = $2")
                .bind(monitor_id)
                .bind(org_id)
                .fetch_optional(pool)
                .await
                .map_err(|_| ApiError::Internal)?;
        if found.is_none() {
            return Err(ApiError::not_found("Monitor not found"));
        }
    }

    let mut tx = begin(pool).await?;
    let incident_id: i32 = sqlx::query_scalar(
        "INSERT INTO incidents (org_id, monitor_id, title, severity, status) \
         VALUES ($1, $2, $3, $4, 'investigating') RETURNING id",
    )
    .bind(org_id)
    .bind(monitor_id)
    .bind(&title)
    .bind(&severity)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    // V11.2: fingerprint + cluster upsert (same transaction).
    let fingerprint = incident_fingerprint(monitor_id, None, &title);
    sqlx::query("UPDATE incidents SET fingerprint = $1 WHERE id = $2")
        .bind(&fingerprint)
        .bind(incident_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    record_incident_recurrence(&mut tx, org_id, &fingerprint, &title).await;
    if let Some(message) = &message {
        if !message.is_empty() {
            sqlx::query(
                "INSERT INTO incident_updates (incident_id, message, is_public, status) \
                 VALUES ($1, $2, $3, 'investigating')",
            )
            .bind(incident_id)
            .bind(message)
            .bind(is_public)
            .execute(&mut *tx)
            .await
            .map_err(|_| ApiError::Internal)?;
        }
    }
    let mut runbook_run_id: Option<i32> = None;
    if let Some(default_runbook_id) = template.default_runbook_id {
        let found: Option<i32> =
            sqlx::query_scalar("SELECT id FROM runbooks WHERE id = $1 AND org_id = $2")
                .bind(default_runbook_id)
                .bind(org_id)
                .fetch_optional(&mut *tx)
                .await
                .map_err(|_| ApiError::Internal)?;
        if let Some(runbook_id) = found {
            let run_id: i32 = sqlx::query_scalar(
                "INSERT INTO incident_runbook_runs (incident_id, runbook_id) \
                 VALUES ($1, $2) RETURNING id",
            )
            .bind(incident_id)
            .bind(runbook_id)
            .fetch_one(&mut *tx)
            .await
            .map_err(|_| ApiError::Internal)?;
            runbook_run_id = Some(run_id);
        }
    }
    record_audit(
        &mut *tx,
        org_id,
        "incident_template.declare",
        "incident_template",
        Some(&template.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "name": template.name,
            "incident_id": incident_id,
            "severity": severity,
            "runbook_run_id": runbook_run_id,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;

    // Monitor auto-attach runbooks also fire for declared incidents.
    // Dispatch to alert channels / webhooks is worker-side and not ported.
    let mut tx = begin(pool).await?;
    let _ = auto_attach_runbooks(&mut tx, org_id, incident_id, monitor_id).await;
    tx.commit().await.map_err(|_| ApiError::Internal)?;

    let incident_row = get_org_incident(pool, org_id, incident_id).await?;
    Ok((
        StatusCode::CREATED,
        Json(DeclareResponse {
            incident: incident_read(&incident_row),
            runbook_run_id,
        }),
    ))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn slug_derivation_matches_python() {
        assert_eq!(slugify("Database Outage!"), "database-outage");
        assert_eq!(slugify("!!!"), "");
        assert!(valid_slug("db-outage"));
        assert!(!valid_slug("db--outage"));
    }
}
