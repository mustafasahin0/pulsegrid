//! Port of `backend/app/api/v1/remediation.py` (V12.1) — org-scoped
//! CRUD for auto-remediation webhook actions plus manual test fires
//! and run history under `/api/v1/remediation-actions`.
//!
//! Issue #234: the action `url` is a capability secret (a token can
//! ride in the query string) and `headers` carry credentials, so both
//! are masked for everyone but a *human* writer role
//! (`core::redact::can_reveal_credentials`), and a PATCH carrying the
//! mask back is rejected rather than clobbering the stored secret
//! (#371). Audit metadata records names only — never the url (#261).
//! Outbound fires go through `core::remediation`, which re-pins every
//! redirect hop and strips credential headers cross-origin.

use std::collections::{BTreeMap, HashMap};
use std::net::SocketAddr;
use std::sync::Arc;

use axum::extract::{ConnectInfo, Path, Query, State};
use axum::http::{HeaderMap, StatusCode};
use axum::response::IntoResponse;
use axum::Json;
use chrono::{DateTime, Utc};
use serde::Serialize;
use serde_json::{json, Value};
use sqlx::FromRow;
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::deps::CurrentMembership;
use crate::api::monitors::{require_writer, ssrf_error, value_error};
use crate::api::validation::{
    field_present, opt_bool, opt_int_range, opt_string_len, parse_json_body, reject_explicit_nulls,
    req_enum, req_int_range, req_string_len, validation_error,
};
use crate::core::redact::{
    can_reveal_credentials, redact_headers, redacted_value_keys, REDACTED_VALUE,
};
use crate::core::remediation::{execute_remediation_action, RemediationActionData, RUN_SUCCESS};
use crate::core::ssrf::{validate_http_url, SsrfConfig, SystemResolver};
use crate::error::ApiError;
use crate::state::AppState;

const ACTION_COLUMNS: &str = "id, org_id, name, monitor_id, trigger, action_type, url, method, \
     headers, body_template, cooldown_seconds, enabled, created_at";

const METHODS: &[&str] = &["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"];

#[derive(Debug, Clone, Serialize, ToSchema, FromRow)]
pub struct RemediationActionRow {
    pub id: i32,
    pub org_id: i32,
    pub name: String,
    pub monitor_id: Option<i32>,
    pub trigger: String,
    pub action_type: String,
    pub url: String,
    pub method: String,
    pub headers: Option<String>,
    pub body_template: Option<String>,
    pub cooldown_seconds: i32,
    pub enabled: bool,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Clone, Serialize, ToSchema, FromRow)]
pub struct RemediationRunRow {
    pub id: i32,
    pub action_id: i32,
    pub incident_id: Option<i32>,
    pub status: String,
    pub response_code: Option<i32>,
    pub duration_ms: Option<i32>,
    pub error: Option<String>,
    pub created_at: DateTime<Utc>,
}

fn audit_ip(headers: &HeaderMap, peer: SocketAddr, state: &Arc<AppState>) -> Option<String> {
    request_client_ip(headers, Some(peer), &state.config.trusted_proxy_hosts)
}

fn reveal_for(membership: &CurrentMembership) -> bool {
    can_reveal_credentials(
        Some(&membership.membership.role),
        membership.principal.is_api_key(),
    )
}

/// Defensive header parse, mirroring the ORM `headers` property:
/// corrupt / non-object / non-string values read back as `{}`.
fn parse_headers(raw: Option<&str>) -> BTreeMap<String, String> {
    let Some(raw) = raw.filter(|r| !r.is_empty()) else {
        return BTreeMap::new();
    };
    let Ok(Value::Object(map)) = serde_json::from_str::<Value>(raw) else {
        return BTreeMap::new();
    };
    map.into_iter()
        .filter_map(|(k, v)| v.as_str().map(|s| (k, s.to_string())))
        .collect()
}

fn action_read(
    row: &RemediationActionRow,
    monitor_name: Option<&str>,
    reveal_secrets: bool,
) -> Value {
    let headers = parse_headers(row.headers.as_deref());
    json!({
        "id": row.id,
        "org_id": row.org_id,
        "name": row.name,
        "monitor_id": row.monitor_id,
        "monitor_name": monitor_name,
        "trigger": row.trigger,
        "action_type": row.action_type,
        "url": if reveal_secrets { row.url.clone() } else { REDACTED_VALUE.to_string() },
        "method": row.method,
        "headers": if reveal_secrets {
            headers
        } else {
            redact_headers(Some(&headers))
        },
        "body_template": row.body_template,
        "cooldown_seconds": row.cooldown_seconds,
        "enabled": row.enabled,
        "created_at": row.created_at,
    })
}

fn run_read(row: &RemediationRunRow) -> Value {
    json!({
        "id": row.id,
        "action_id": row.action_id,
        "incident_id": row.incident_id,
        "status": row.status,
        "response_code": row.response_code,
        "duration_ms": row.duration_ms,
        "error": row.error,
        "created_at": row.created_at,
    })
}

async fn get_org_action(
    pool: &sqlx::PgPool,
    org_id: i32,
    action_id: i32,
) -> Result<RemediationActionRow, ApiError> {
    sqlx::query_as::<_, RemediationActionRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {ACTION_COLUMNS} FROM remediation_actions WHERE id = $1 AND org_id = $2"
    )))
    .bind(action_id)
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::NotFound("Remediation action not found".into()))
}

async fn check_monitor(
    pool: &sqlx::PgPool,
    org_id: i32,
    monitor_id: Option<i32>,
) -> Result<(), ApiError> {
    let Some(monitor_id) = monitor_id else {
        return Ok(());
    };
    let exists: bool =
        sqlx::query_scalar("SELECT EXISTS(SELECT 1 FROM monitors WHERE id = $1 AND org_id = $2)")
            .bind(monitor_id)
            .bind(org_id)
            .fetch_one(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
    if exists {
        Ok(())
    } else {
        Err(ApiError::BadRequest(
            "Monitor not found in this organization".into(),
        ))
    }
}

async fn monitor_name(pool: &sqlx::PgPool, org_id: i32, monitor_id: Option<i32>) -> Option<String> {
    let monitor_id = monitor_id?;
    sqlx::query_scalar::<sqlx::Postgres, String>(
        "SELECT name FROM monitors WHERE id = $1 AND org_id = $2",
    )
    .bind(monitor_id)
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .ok()
    .flatten()
}

fn headers_from_body(
    body: &Value,
    field: &str,
) -> Result<Option<BTreeMap<String, String>>, ApiError> {
    let Some(value) = body.get(field) else {
        return Ok(None);
    };
    if value.is_null() {
        return Ok(None);
    }
    let Some(obj) = value.as_object() else {
        return Err(validation_error(
            vec![json!("body"), json!(field)],
            "Input should be a valid dictionary",
            "dict_type",
        ));
    };
    let mut map = BTreeMap::new();
    for (key, val) in obj {
        let Some(v) = val.as_str() else {
            return Err(validation_error(
                vec![json!("body"), json!(field), json!(key)],
                "Input should be a valid string",
                "string_type",
            ));
        };
        map.insert(key.clone(), v.to_string());
    }
    Ok(Some(map))
}

fn headers_to_json(headers: &Option<BTreeMap<String, String>>) -> Option<String> {
    headers.as_ref().map(|map| {
        let obj: serde_json::Map<String, Value> = map
            .iter()
            .map(|(k, v)| (k.clone(), Value::String(v.clone())))
            .collect();
        serde_json::to_string(&Value::Object(obj)).unwrap_or_else(|_| "{}".to_string())
    })
}

fn reject_masked_url(value: &str) -> Result<(), ApiError> {
    if value == REDACTED_VALUE {
        return Err(value_error("url cannot be set to a redacted value"));
    }
    Ok(())
}

fn reject_masked_headers(headers: &BTreeMap<String, String>) -> Result<(), ApiError> {
    let masked = redacted_value_keys(headers, None);
    if !masked.is_empty() {
        let joined = masked
            .iter()
            .map(|key| format!("headers.{key}"))
            .collect::<Vec<_>>()
            .join(", ");
        return Err(value_error(format!(
            "{joined} cannot be set to a redacted value"
        )));
    }
    Ok(())
}

fn opt_id(body: &Value, field: &str) -> Result<Option<i32>, ApiError> {
    match opt_int_range(body, field, None, None)? {
        Some(n) => i32::try_from(n).map(Some).map_err(|_| {
            validation_error(
                vec![json!("body"), json!(field)],
                "Input should be a valid integer",
                "int_type",
            )
        }),
        None => Ok(None),
    }
}

fn ssrf_check(ssrf: &SsrfConfig, url: &str) -> Result<(), ApiError> {
    let resolver = SystemResolver;
    validate_http_url(ssrf, &resolver, url).map_err(ssrf_error)
}

// --- CRUD --------------------------------------------------------------------

#[utoipa::path(
    get,
    path = "/api/v1/remediation-actions",
    operation_id = "list_remediation_actions",
    responses(
        (status = 200, description = "Remediation actions", body = Value),
        (status = 401, description = "Unauthenticated"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn list_remediation_actions(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<Json<Value>, ApiError> {
    let pool = state.require_pool()?;
    let rows: Vec<RemediationActionRow> =
        sqlx::query_as::<_, RemediationActionRow>(sqlx::AssertSqlSafe(format!(
            "SELECT {ACTION_COLUMNS} FROM remediation_actions WHERE org_id = $1 ORDER BY id"
        )))
        .bind(membership.membership.org_id)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
    // Bulk monitor-name lookup — no per-row queries.
    let ids: Vec<i32> = rows.iter().filter_map(|row| row.monitor_id).collect();
    let mut names: HashMap<i32, String> = HashMap::new();
    if !ids.is_empty() {
        let fetched: Vec<(i32, String)> =
            sqlx::query_as("SELECT id, name FROM monitors WHERE org_id = $1 AND id = ANY($2)")
                .bind(membership.membership.org_id)
                .bind(&ids)
                .fetch_all(pool)
                .await
                .map_err(|_| ApiError::Internal)?;
        names = fetched.into_iter().collect();
    }
    let reveal = reveal_for(&membership);
    Ok(Json(Value::Array(
        rows.iter()
            .map(|row| {
                action_read(
                    row,
                    row.monitor_id
                        .and_then(|id| names.get(&id).map(String::as_str)),
                    reveal,
                )
            })
            .collect(),
    )))
}

#[utoipa::path(
    post,
    path = "/api/v1/remediation-actions",
    operation_id = "create_remediation_action",
    request_body(content = Value, content_type = "application/json"),
    responses(
        (status = 201, description = "Created action", body = Value),
        (status = 401, description = "Unauthenticated"),
        (status = 403, description = "Requires a writer role"),
        (status = 400, description = "Monitor not found in this organization"),
        (status = 422, description = "Validation error"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn create_remediation_action(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    body_bytes: axum::body::Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let body = parse_json_body(&body_bytes)?;
    let name = req_string_len(&body, "name", 1, 120)?;
    let monitor_id = opt_id(&body, "monitor_id")?;
    let trigger = if field_present(&body, "trigger") {
        req_enum(&body, "trigger", &["incident_opened"])?
    } else {
        "incident_opened".to_string()
    };
    let action_type = if field_present(&body, "action_type") {
        req_enum(&body, "action_type", &["webhook"])?
    } else {
        "webhook".to_string()
    };
    let url = req_string_len(&body, "url", 8, 2048)?;
    let method = if field_present(&body, "method") && !body["method"].is_null() {
        req_enum(&body, "method", METHODS)?
    } else {
        "POST".to_string()
    };
    let action_headers = headers_from_body(&body, "headers")?;
    let body_template = opt_string_len(&body, "body_template", None, None)?;
    let cooldown_seconds =
        if field_present(&body, "cooldown_seconds") && !body["cooldown_seconds"].is_null() {
            req_int_range(&body, "cooldown_seconds", Some(0), Some(604_800))? as i32
        } else {
            0
        };
    let enabled = opt_bool(&body, "enabled")?.unwrap_or(true);
    reject_masked_url(&url)?;
    if let Some(headers) = &action_headers {
        reject_masked_headers(headers)?;
    }
    ssrf_check(&state.config.ssrf, &url)?;
    check_monitor(pool, membership.membership.org_id, monitor_id).await?;

    let mut tx = begin(pool).await?;
    let row: RemediationActionRow = sqlx::query_as::<_, RemediationActionRow>(sqlx::AssertSqlSafe(format!(
        "INSERT INTO remediation_actions (org_id, name, monitor_id, trigger, action_type, url, method, headers, body_template, cooldown_seconds, enabled) \
         VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11) RETURNING {ACTION_COLUMNS}"
    )))
    .bind(membership.membership.org_id)
    .bind(&name)
    .bind(monitor_id)
    .bind(&trigger)
    .bind(&action_type)
    .bind(&url)
    .bind(&method)
    .bind(headers_to_json(&action_headers))
    .bind(&body_template)
    .bind(cooldown_seconds)
    .bind(enabled)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    // Audit records the name only — never the url (#261).
    record_audit(
        &mut *tx,
        membership.membership.org_id,
        "remediation.create",
        "remediation_action",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({ "name": row.name })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    let monitor_name = monitor_name(pool, membership.membership.org_id, row.monitor_id).await;
    Ok((
        StatusCode::CREATED,
        Json(action_read(&row, monitor_name.as_deref(), true)),
    ))
}

#[utoipa::path(
    get,
    path = "/api/v1/remediation-actions/{action_id}",
    operation_id = "get_remediation_action",
    responses(
        (status = 200, description = "Remediation action", body = Value),
        (status = 401, description = "Unauthenticated"),
        (status = 404, description = "Remediation action not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn get_remediation_action(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(action_id): Path<i32>,
) -> Result<Json<Value>, ApiError> {
    let pool = state.require_pool()?;
    let row = get_org_action(pool, membership.membership.org_id, action_id).await?;
    let monitor_name = monitor_name(pool, membership.membership.org_id, row.monitor_id).await;
    Ok(Json(action_read(
        &row,
        monitor_name.as_deref(),
        reveal_for(&membership),
    )))
}

#[utoipa::path(
    patch,
    path = "/api/v1/remediation-actions/{action_id}",
    operation_id = "update_remediation_action",
    request_body(content = Value, content_type = "application/json"),
    responses(
        (status = 200, description = "Updated action", body = Value),
        (status = 401, description = "Unauthenticated"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Remediation action not found"),
        (status = 422, description = "Validation error"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn update_remediation_action(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(action_id): Path<i32>,
    body_bytes: axum::body::Bytes,
) -> Result<Json<Value>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let body = parse_json_body(&body_bytes)?;
    reject_explicit_nulls(
        &body,
        &["name", "url", "method", "cooldown_seconds", "enabled"],
    )?;
    let mut row = get_org_action(pool, membership.membership.org_id, action_id).await?;
    let mut changed: Vec<String> = body
        .as_object()
        .map(|obj| obj.keys().cloned().collect())
        .unwrap_or_default();
    changed.sort();

    if field_present(&body, "name") {
        row.name = req_string_len(&body, "name", 1, 120)?;
    }
    if field_present(&body, "url") {
        let url = req_string_len(&body, "url", 8, 2048)?;
        reject_masked_url(&url)?;
        ssrf_check(&state.config.ssrf, &url)?;
        row.url = url;
    }
    if field_present(&body, "method") {
        row.method = req_enum(&body, "method", METHODS)?;
    }
    if field_present(&body, "monitor_id") {
        let monitor_id = opt_id(&body, "monitor_id")?;
        check_monitor(pool, membership.membership.org_id, monitor_id).await?;
        row.monitor_id = monitor_id;
    }
    if field_present(&body, "headers") {
        let action_headers = headers_from_body(&body, "headers")?;
        if let Some(headers) = &action_headers {
            reject_masked_headers(headers)?;
        }
        row.headers = headers_to_json(&action_headers);
    }
    if field_present(&body, "body_template") {
        row.body_template = opt_string_len(&body, "body_template", None, None)?;
    }
    if field_present(&body, "cooldown_seconds") {
        row.cooldown_seconds =
            req_int_range(&body, "cooldown_seconds", Some(0), Some(604_800))? as i32;
    }
    if field_present(&body, "enabled") {
        row.enabled = opt_bool(&body, "enabled")?.unwrap_or_default();
    }

    let mut tx = begin(pool).await?;
    let updated: RemediationActionRow =
        sqlx::query_as::<_, RemediationActionRow>(sqlx::AssertSqlSafe(format!(
            "UPDATE remediation_actions SET name = $1, monitor_id = $2, url = $3, method = $4, \
         headers = $5, body_template = $6, cooldown_seconds = $7, enabled = $8 \
         WHERE id = $9 AND org_id = $10 RETURNING {ACTION_COLUMNS}"
        )))
        .bind(&row.name)
        .bind(row.monitor_id)
        .bind(&row.url)
        .bind(&row.method)
        .bind(&row.headers)
        .bind(&row.body_template)
        .bind(row.cooldown_seconds)
        .bind(row.enabled)
        .bind(row.id)
        .bind(membership.membership.org_id)
        .fetch_one(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        membership.membership.org_id,
        "remediation.update",
        "remediation_action",
        Some(&updated.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "name": updated.name,
            "changed": changed,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    let monitor_name = monitor_name(pool, membership.membership.org_id, updated.monitor_id).await;
    Ok(Json(action_read(
        &updated,
        monitor_name.as_deref(),
        reveal_for(&membership),
    )))
}

#[utoipa::path(
    delete,
    path = "/api/v1/remediation-actions/{action_id}",
    operation_id = "delete_remediation_action",
    responses(
        (status = 204, description = "Deleted"),
        (status = 401, description = "Unauthenticated"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Remediation action not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn delete_remediation_action(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(action_id): Path<i32>,
) -> Result<StatusCode, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let row = get_org_action(pool, membership.membership.org_id, action_id).await?;
    let mut tx = begin(pool).await?;
    record_audit(
        &mut *tx,
        membership.membership.org_id,
        "remediation.delete",
        "remediation_action",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({ "name": row.name })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    sqlx::query("DELETE FROM remediation_actions WHERE id = $1 AND org_id = $2")
        .bind(row.id)
        .bind(membership.membership.org_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

#[utoipa::path(
    post,
    path = "/api/v1/remediation-actions/{action_id}/test",
    operation_id = "test_remediation_action",
    responses(
        (status = 200, description = "Test result", body = Value),
        (status = 401, description = "Unauthenticated"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Remediation action not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn test_remediation_action(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(action_id): Path<i32>,
) -> Result<Json<Value>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let row = get_org_action(pool, membership.membership.org_id, action_id).await?;
    let name = monitor_name(pool, membership.membership.org_id, row.monitor_id)
        .await
        .unwrap_or_else(|| "test-monitor".to_string());
    let data = RemediationActionData {
        id: row.id,
        org_id: row.org_id,
        name: row.name,
        monitor_id: row.monitor_id,
        url: row.url,
        method: row.method,
        headers: parse_headers(row.headers.as_deref()),
        body_template: row.body_template,
        cooldown_seconds: row.cooldown_seconds,
        enabled: row.enabled,
    };
    let run =
        execute_remediation_action(pool, &state.config.ssrf, &data, None, Some(&name)).await?;
    Ok(Json(json!({
        "success": run.status == RUN_SUCCESS,
        "status_code": run.response_code,
        "error": run.error,
        "duration_ms": run.duration_ms.unwrap_or(0),
    })))
}

#[utoipa::path(
    get,
    path = "/api/v1/remediation-actions/{action_id}/runs",
    operation_id = "list_remediation_action_runs",
    params(
        ("limit" = Option<i64>, Query, description = "Maximum runs to return"),
    ),
    responses(
        (status = 200, description = "Run history", body = Value),
        (status = 401, description = "Unauthenticated"),
        (status = 404, description = "Remediation action not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn list_remediation_action_runs(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(action_id): Path<i32>,
    Query(params): Query<HashMap<String, String>>,
) -> Result<Json<Value>, ApiError> {
    let limit = match params.get("limit") {
        Some(raw) => {
            let parsed: i64 = raw.parse().map_err(|_| {
                validation_error(
                    vec![json!("query"), json!("limit")],
                    "Input should be a valid integer",
                    "int_type",
                )
            })?;
            if !(1..=200).contains(&parsed) {
                return Err(validation_error(
                    vec![json!("query"), json!("limit")],
                    "Input should be greater than or equal to 1 and less than or equal to 200",
                    "greater_than_equal",
                ));
            }
            parsed
        }
        None => 50,
    };
    let pool = state.require_pool()?;
    let row = get_org_action(pool, membership.membership.org_id, action_id).await?;
    let runs: Vec<RemediationRunRow> = sqlx::query_as::<_, RemediationRunRow>(
        "SELECT id, action_id, incident_id, status, response_code, duration_ms, error, created_at \
         FROM remediation_runs WHERE action_id = $1 ORDER BY id DESC LIMIT $2",
    )
    .bind(row.id)
    .bind(limit)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(Value::Array(runs.iter().map(run_read).collect())))
}
