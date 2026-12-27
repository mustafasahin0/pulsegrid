//! Port of `backend/app/api/v1/workflows.py` (V5.1) — org-scoped CRUD
//! for synthetic multi-step HTTP workflows, on-demand execution
//! (`POST /api/v1/workflows/{id}/run-now`) and run history.
//!
//! Issue #113: step `headers` / `body` carry credentials for the API
//! under test, so reads mask them for everyone but a *human* writer
//! role (`core::redact::can_reveal_credentials`), and a PATCH carrying
//! the masked values back is rejected rather than clobbering the
//! stored secrets (#371). Execution mirrors `app.worker`'s
//! `run_synthetic_workflow`: steps run sequentially, `{{var}}`
//! placeholders are substituted from earlier steps' extracted JSON
//! values, each hop is re-pinned through `core::ssrf::pin_http_url`
//! with credential headers stripped cross-origin, the status code is
//! recorded before the bounded body read, and the first failing step
//! ends the run.

use std::collections::{BTreeMap, HashMap};
use std::net::{IpAddr, SocketAddr};
use std::sync::Arc;
use std::time::{Duration, Instant};

use axum::extract::{ConnectInfo, Path, Query, State};
use axum::http::{HeaderMap, StatusCode};
use axum::response::IntoResponse;
use axum::Json;
use chrono::{DateTime, Utc};
use serde::Serialize;
use serde_json::{json, Map, Value};
use sqlx::FromRow;
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::deps::CurrentMembership;
use crate::api::monitors::{require_writer, ssrf_error, value_error};
use crate::api::validation::{
    field_present, opt_bool, parse_json_body, reject_explicit_nulls, req_int_range, req_string_len,
    validation_error,
};
use crate::core::redact::{
    can_reveal_credentials, is_redacted, redact_headers, redacted_value_keys, REDACTED_VALUE,
};
use crate::core::ssrf::{pin_http_url, validate_http_url, SsrfBlocked, SsrfConfig, SystemResolver};
use crate::error::ApiError;
use crate::state::AppState;

const WORKFLOW_COLUMNS: &str = "id, org_id, name, interval_seconds, steps_json, is_active, \
     last_status, last_duration_ms, last_run_at, created_at";

const MAX_STEPS: usize = 20;
const MAX_REDIRECTS: usize = 10;
const STEP_TIMEOUT: Duration = Duration::from_secs(10);
const MAX_BODY_BYTES: usize = 1 << 20;
const METHODS: &[&str] = &["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"];
const SENSITIVE_REDIRECT_HEADERS: &[&str] = &[
    "authorization",
    "cookie",
    "proxy-authorization",
    "x-api-key",
];

#[derive(Debug, Clone, Serialize, ToSchema, FromRow)]
pub struct WorkflowRow {
    pub id: i32,
    pub org_id: i32,
    pub name: String,
    pub interval_seconds: i32,
    pub steps_json: String,
    pub is_active: bool,
    pub last_status: Option<String>,
    pub last_duration_ms: Option<i32>,
    pub last_run_at: Option<DateTime<Utc>>,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Clone, Serialize, ToSchema, FromRow)]
pub struct SyntheticRunRow {
    pub id: i32,
    pub workflow_id: i32,
    pub status: String,
    pub total_duration_ms: i32,
    pub step_results_json: String,
    pub error_message: Option<String>,
    pub ran_at: DateTime<Utc>,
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

async fn get_org_workflow(
    pool: &sqlx::PgPool,
    org_id: i32,
    workflow_id: i32,
) -> Result<WorkflowRow, ApiError> {
    sqlx::query_as::<_, WorkflowRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {WORKFLOW_COLUMNS} FROM synthetic_workflows WHERE id = $1 AND org_id = $2"
    )))
    .bind(workflow_id)
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::NotFound("Workflow not found".into()))
}

/// Parse stored steps defensively: corrupt JSON / non-list / non-object
/// entries read back as `[]` / skipped, mirroring the ORM `steps`
/// property's tolerance.
pub(crate) fn stored_steps(steps_json: &str) -> Vec<Value> {
    match serde_json::from_str::<Value>(steps_json) {
        Ok(Value::Array(items)) => items.into_iter().filter(|v| v.is_object()).collect(),
        _ => Vec::new(),
    }
}

fn masked_step(step: &Value) -> Value {
    let mut step = step.clone();
    if let Some(obj) = step.as_object_mut() {
        if let Some(Value::Object(headers)) = obj.get_mut("headers") {
            if !headers.is_empty() {
                let map: BTreeMap<String, String> = headers
                    .iter()
                    .filter_map(|(k, v)| v.as_str().map(|s| (k.clone(), s.to_string())))
                    .collect();
                let masked = redact_headers(Some(&map));
                *headers = masked
                    .into_iter()
                    .map(|(k, v)| (k, Value::String(v)))
                    .collect();
            }
        }
        if let Some(body) = obj.get("body").and_then(Value::as_str) {
            if !body.is_empty() {
                obj.insert(
                    "body".to_string(),
                    Value::String(REDACTED_VALUE.to_string()),
                );
            }
        }
    }
    step
}

/// Response shape for a workflow row; step credentials masked unless
/// revealed. Response-only — the stored `steps_json` is never rewritten
/// with the mask.
fn workflow_read(row: &WorkflowRow, reveal_secrets: bool) -> Value {
    let steps = stored_steps(&row.steps_json);
    let steps: Vec<Value> = if reveal_secrets {
        steps
    } else {
        steps.iter().map(masked_step).collect()
    };
    json!({
        "id": row.id,
        "org_id": row.org_id,
        "name": row.name,
        "interval_seconds": row.interval_seconds,
        "steps": steps,
        "is_active": row.is_active,
        "last_status": row.last_status,
        "last_duration_ms": row.last_duration_ms,
        "last_run_at": row.last_run_at,
        "created_at": row.created_at,
    })
}

fn run_read(row: &SyntheticRunRow) -> Value {
    let step_results = serde_json::from_str::<Value>(&row.step_results_json)
        .ok()
        .filter(|v| v.is_array())
        .unwrap_or_else(|| Value::Array(Vec::new()));
    json!({
        "id": row.id,
        "workflow_id": row.workflow_id,
        "status": row.status,
        "total_duration_ms": row.total_duration_ms,
        "step_results": step_results,
        "error_message": row.error_message,
        "ran_at": row.ran_at,
    })
}

// --- Request validation ---------------------------------------------------

fn step_loc(index: usize, field: &str) -> Vec<Value> {
    vec![json!("body"), json!("steps"), json!(index), json!(field)]
}

fn step_missing(index: usize, field: &str) -> ApiError {
    validation_error(step_loc(index, field), "Field required", "missing")
}

fn step_wrong_type(index: usize, field: &str, expected: &str) -> ApiError {
    validation_error(
        step_loc(index, field),
        &format!("Input should be a valid {expected}"),
        match expected {
            "string" => "string_type",
            "integer" => "int_type",
            "object" => "dict_type",
            _ => "value_error",
        },
    )
}

fn step_length(
    index: usize,
    field: &str,
    value: &str,
    min: Option<usize>,
    max: Option<usize>,
) -> Result<(), ApiError> {
    let len = value.chars().count();
    if let Some(min) = min {
        if len < min {
            return Err(validation_error(
                step_loc(index, field),
                &format!("String should have at least {min} character(s)"),
                "string_too_short",
            ));
        }
    }
    if let Some(max) = max {
        if len > max {
            return Err(validation_error(
                step_loc(index, field),
                &format!("String should have at most {max} character(s)"),
                "string_too_long",
            ));
        }
    }
    Ok(())
}

fn step_req_string(
    step: &Map<String, Value>,
    index: usize,
    field: &str,
) -> Result<String, ApiError> {
    let Some(value) = step.get(field) else {
        return Err(step_missing(index, field));
    };
    value
        .as_str()
        .map(str::to_string)
        .ok_or_else(|| step_wrong_type(index, field, "string"))
}

fn step_opt_string(
    step: &Map<String, Value>,
    index: usize,
    field: &str,
    max: Option<usize>,
) -> Result<Option<String>, ApiError> {
    let Some(value) = step.get(field) else {
        return Ok(None);
    };
    if value.is_null() {
        return Ok(None);
    }
    let Some(s) = value.as_str() else {
        return Err(step_wrong_type(index, field, "string"));
    };
    step_length(index, field, s, None, max)?;
    Ok(Some(s.to_string()))
}

fn step_headers(
    step: &Map<String, Value>,
    index: usize,
) -> Result<Option<BTreeMap<String, String>>, ApiError> {
    let Some(value) = step.get("headers") else {
        return Ok(None);
    };
    if value.is_null() {
        return Ok(None);
    }
    let Some(obj) = value.as_object() else {
        return Err(step_wrong_type(index, "headers", "object"));
    };
    let mut map = BTreeMap::new();
    for (key, val) in obj {
        let Some(v) = val.as_str() else {
            return Err(validation_error(
                vec![
                    json!("body"),
                    json!("steps"),
                    json!(index),
                    json!("headers"),
                    json!(key),
                ],
                "Input should be a valid string",
                "string_type",
            ));
        };
        map.insert(key.clone(), v.to_string());
    }
    Ok(Some(map))
}

/// Validate a `steps` array (create or PATCH) and return normalized
/// step objects with every field spelled out, mirroring
/// `model_dump()` storage.
fn parse_steps(body: &Value, ssrf: &SsrfConfig) -> Result<Vec<Value>, ApiError> {
    let Some(raw) = body.get("steps") else {
        return Err(validation_error(
            vec![json!("body"), json!("steps")],
            "Field required",
            "missing",
        ));
    };
    let Some(items) = raw.as_array() else {
        return Err(validation_error(
            vec![json!("body"), json!("steps")],
            "Input should be a valid list",
            "list_type",
        ));
    };
    if items.is_empty() {
        return Err(validation_error(
            vec![json!("body"), json!("steps")],
            "List should have at least 1 item(s)",
            "too_short",
        ));
    }
    if items.len() > MAX_STEPS {
        return Err(validation_error(
            vec![json!("body"), json!("steps")],
            &format!("List should have at most {MAX_STEPS} item(s)"),
            "too_long",
        ));
    }
    let resolver = SystemResolver;
    let mut parsed = Vec::with_capacity(items.len());
    for (index, item) in items.iter().enumerate() {
        let Some(step) = item.as_object() else {
            return Err(validation_error(
                vec![json!("body"), json!("steps"), json!(index)],
                "Input should be a valid dictionary",
                "dict_type",
            ));
        };
        let name = step_req_string(step, index, "name")?;
        step_length(index, "name", &name, Some(1), Some(120))?;
        let method = if field_present(item, "method") && !item["method"].is_null() {
            let method = step_req_string(step, index, "method")?;
            if !METHODS.contains(&method.as_str()) {
                return Err(validation_error(
                    step_loc(index, "method"),
                    &format!("Input should be one of: {}", METHODS.join(", ")),
                    "enum",
                ));
            }
            method
        } else {
            "GET".to_string()
        };
        let url = step_req_string(step, index, "url")?;
        step_length(index, "url", &url, Some(1), Some(2048))?;
        let headers = step_headers(step, index)?;
        let body_value = step_opt_string(step, index, "body", Some(8192))?;
        let expected_status =
            if field_present(item, "expected_status") && !item["expected_status"].is_null() {
                let raw = &item["expected_status"];
                let Some(n) = raw.as_i64() else {
                    return Err(step_wrong_type(index, "expected_status", "integer"));
                };
                if !(100..=599).contains(&n) {
                    return Err(validation_error(
                    step_loc(index, "expected_status"),
                    "Input should be greater than or equal to 100 and less than or equal to 599",
                    "greater_than_equal",
                ));
                }
                n
            } else {
                200
            };
        let extract_var = step_opt_string(step, index, "extract_var", Some(64))?;
        let extract_path = step_opt_string(step, index, "extract_path", Some(255))?;
        if extract_var.as_deref().is_some() != extract_path.as_deref().is_some() {
            return Err(value_error(
                "extract_var and extract_path must be set together",
            ));
        }
        let assert_contains = step_opt_string(step, index, "assert_contains", Some(512))?;
        if !url.contains("{{") {
            validate_http_url(ssrf, &resolver, &url).map_err(ssrf_error)?;
        }
        parsed.push(json!({
            "name": name,
            "method": method,
            "url": url,
            "headers": headers.map(|h| {
                let mut obj = Map::new();
                for (k, v) in h {
                    obj.insert(k, Value::String(v));
                }
                Value::Object(obj)
            }),
            "body": body_value,
            "expected_status": expected_status,
            "extract_var": extract_var,
            "extract_path": extract_path,
            "assert_contains": assert_contains,
        }));
    }
    Ok(parsed)
}

/// Issue #371: reject steps carrying the mask read back from a masked
/// GET, before the wholesale replace can clobber stored secrets.
fn reject_masked_steps(steps: &[Value]) -> Result<(), ApiError> {
    for (index, step) in steps.iter().enumerate() {
        let Some(obj) = step.as_object() else {
            continue;
        };
        if let Some(Value::Object(headers)) = obj.get("headers") {
            let map: BTreeMap<String, String> = headers
                .iter()
                .filter_map(|(k, v)| v.as_str().map(|s| (k.clone(), s.to_string())))
                .collect();
            if let Some(key) = redacted_value_keys(&map, None).into_iter().next() {
                return Err(value_error(format!(
                    "steps[{index}].headers.{key} cannot be set to a redacted value"
                )));
            }
        }
        if let Some(body) = obj.get("body").and_then(Value::as_str) {
            if is_redacted(body) {
                return Err(value_error(format!(
                    "steps[{index}].body cannot be set to a redacted value"
                )));
            }
        }
    }
    Ok(())
}

fn parse_create(
    body: &Value,
    ssrf: &SsrfConfig,
) -> Result<(String, i32, Vec<Value>, bool), ApiError> {
    let name = req_string_len(body, "name", 1, 120)?;
    let interval_seconds =
        if field_present(body, "interval_seconds") && !body["interval_seconds"].is_null() {
            req_int_range(body, "interval_seconds", Some(60), Some(86_400))? as i32
        } else {
            300
        };
    let steps = parse_steps(body, ssrf)?;
    let is_active = opt_bool(body, "is_active")?.unwrap_or(true);
    Ok((name, interval_seconds, steps, is_active))
}

fn parse_update(body: &Value, ssrf: &SsrfConfig) -> Result<Map<String, Value>, ApiError> {
    reject_explicit_nulls(body, &["name", "interval_seconds", "steps", "is_active"])?;
    let mut updates = Map::new();
    if field_present(body, "name") {
        updates.insert(
            "name".to_string(),
            Value::String(req_string_len(body, "name", 1, 120)?),
        );
    }
    if field_present(body, "interval_seconds") {
        updates.insert(
            "interval_seconds".to_string(),
            json!(req_int_range(
                body,
                "interval_seconds",
                Some(60),
                Some(86_400)
            )?),
        );
    }
    if field_present(body, "steps") {
        updates.insert("steps".to_string(), Value::Array(parse_steps(body, ssrf)?));
    }
    if field_present(body, "is_active") {
        updates.insert(
            "is_active".to_string(),
            json!(opt_bool(body, "is_active")?.unwrap_or_default()),
        );
    }
    Ok(updates)
}

pub(crate) fn steps_json_of(steps: &[Value]) -> String {
    serde_json::to_string(&Value::Array(steps.to_vec())).unwrap_or_else(|_| "[]".to_string())
}

// --- CRUD --------------------------------------------------------------------

#[utoipa::path(
    get,
    path = "/api/v1/workflows",
    operation_id = "list_workflows",
    responses(
        (status = 200, description = "Workflows", body = Value),
        (status = 401, description = "Unauthenticated"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn list_workflows(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<Json<Value>, ApiError> {
    let pool = state.require_pool()?;
    let rows: Vec<WorkflowRow> = sqlx::query_as::<_, WorkflowRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {WORKFLOW_COLUMNS} FROM synthetic_workflows WHERE org_id = $1 ORDER BY id"
    )))
    .bind(membership.membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let reveal = reveal_for(&membership);
    Ok(Json(Value::Array(
        rows.iter().map(|row| workflow_read(row, reveal)).collect(),
    )))
}

#[utoipa::path(
    post,
    path = "/api/v1/workflows",
    operation_id = "create_workflow",
    request_body(content = Value, content_type = "application/json"),
    responses(
        (status = 201, description = "Created workflow", body = Value),
        (status = 401, description = "Unauthenticated"),
        (status = 403, description = "Requires a writer role"),
        (status = 422, description = "Validation error"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn create_workflow(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    body_bytes: axum::body::Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let body = parse_json_body(&body_bytes)?;
    let (name, interval_seconds, steps, is_active) = parse_create(&body, &state.config.ssrf)?;
    reject_masked_steps(&steps)?;

    let mut tx = begin(pool).await?;
    let row: WorkflowRow = sqlx::query_as::<_, WorkflowRow>(sqlx::AssertSqlSafe(format!(
        "INSERT INTO synthetic_workflows (org_id, name, interval_seconds, steps_json, is_active) \
         VALUES ($1, $2, $3, $4, $5) RETURNING {WORKFLOW_COLUMNS}"
    )))
    .bind(membership.membership.org_id)
    .bind(&name)
    .bind(interval_seconds)
    .bind(steps_json_of(&steps))
    .bind(is_active)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        membership.membership.org_id,
        "workflow.create",
        "workflow",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "name": row.name,
            "step_count": steps.len(),
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok((StatusCode::CREATED, Json(workflow_read(&row, true))))
}

#[utoipa::path(
    get,
    path = "/api/v1/workflows/{workflow_id}",
    operation_id = "get_workflow",
    responses(
        (status = 200, description = "Workflow", body = Value),
        (status = 401, description = "Unauthenticated"),
        (status = 404, description = "Workflow not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn get_workflow(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(workflow_id): Path<i32>,
) -> Result<Json<Value>, ApiError> {
    let pool = state.require_pool()?;
    let row = get_org_workflow(pool, membership.membership.org_id, workflow_id).await?;
    Ok(Json(workflow_read(&row, reveal_for(&membership))))
}

#[utoipa::path(
    patch,
    path = "/api/v1/workflows/{workflow_id}",
    operation_id = "update_workflow",
    request_body(content = Value, content_type = "application/json"),
    responses(
        (status = 200, description = "Updated workflow", body = Value),
        (status = 401, description = "Unauthenticated"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Workflow not found"),
        (status = 422, description = "Validation error"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn update_workflow(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(workflow_id): Path<i32>,
    body_bytes: axum::body::Bytes,
) -> Result<Json<Value>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let body = parse_json_body(&body_bytes)?;
    let mut updates = parse_update(&body, &state.config.ssrf)?;
    let mut row = get_org_workflow(pool, membership.membership.org_id, workflow_id).await?;
    let changed: Vec<String> = updates.keys().cloned().collect();
    let mut changed = changed;
    changed.sort();
    if let Some(Value::Array(steps)) = updates.remove("steps") {
        reject_masked_steps(&steps)?;
        row.steps_json = steps_json_of(&steps);
    }
    if let Some(Value::String(name)) = updates.remove("name") {
        row.name = name;
    }
    if let Some(Value::Number(interval)) = updates.remove("interval_seconds") {
        if let Some(n) = interval.as_i64() {
            row.interval_seconds = n as i32;
        }
    }
    if let Some(Value::Bool(is_active)) = updates.remove("is_active") {
        row.is_active = is_active;
    }

    let mut tx = begin(pool).await?;
    let updated: WorkflowRow = sqlx::query_as::<_, WorkflowRow>(sqlx::AssertSqlSafe(format!(
        "UPDATE synthetic_workflows SET name = $1, interval_seconds = $2, steps_json = $3, \
         is_active = $4 WHERE id = $5 AND org_id = $6 RETURNING {WORKFLOW_COLUMNS}"
    )))
    .bind(&row.name)
    .bind(row.interval_seconds)
    .bind(&row.steps_json)
    .bind(row.is_active)
    .bind(row.id)
    .bind(membership.membership.org_id)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        membership.membership.org_id,
        "workflow.update",
        "workflow",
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
    Ok(Json(workflow_read(&updated, reveal_for(&membership))))
}

#[utoipa::path(
    delete,
    path = "/api/v1/workflows/{workflow_id}",
    operation_id = "delete_workflow",
    responses(
        (status = 204, description = "Deleted"),
        (status = 401, description = "Unauthenticated"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Workflow not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn delete_workflow(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(workflow_id): Path<i32>,
) -> Result<StatusCode, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let row = get_org_workflow(pool, membership.membership.org_id, workflow_id).await?;

    let mut tx = begin(pool).await?;
    record_audit(
        &mut *tx,
        membership.membership.org_id,
        "workflow.delete",
        "workflow",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({ "name": row.name })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    sqlx::query("DELETE FROM synthetic_workflows WHERE id = $1 AND org_id = $2")
        .bind(row.id)
        .bind(membership.membership.org_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

// --- Execution ---------------------------------------------------------------

fn stringify_var(value: &Value) -> String {
    match value {
        Value::Bool(true) => "true".to_string(),
        Value::Bool(false) => "false".to_string(),
        Value::String(s) => s.clone(),
        Value::Object(_) | Value::Array(_) => serde_json::to_string(value).unwrap_or_default(),
        other => other.to_string(),
    }
}

fn extract_json_path(body: &str, path: &str) -> Result<Value, String> {
    let mut current: Value =
        serde_json::from_str(body).map_err(|_| "response body is not valid JSON".to_string())?;
    for segment in path.split('.') {
        match &current {
            Value::Object(obj) => {
                current = obj
                    .get(segment)
                    .cloned()
                    .ok_or_else(|| format!("path '{path}' not found in response"))?;
            }
            Value::Array(items) => {
                let idx = segment
                    .parse::<usize>()
                    .ok()
                    .filter(|i| *i < items.len())
                    .ok_or_else(|| format!("path '{path}' not found in response"))?;
                current = items[idx].clone();
            }
            _ => return Err(format!("path '{path}' not found in response")),
        }
    }
    Ok(current)
}

fn substitute_vars(text: &str, variables: &HashMap<String, Value>) -> Result<String, String> {
    let mut out = String::with_capacity(text.len());
    let mut rest = text;
    while let Some(open) = rest.find("{{") {
        out.push_str(&rest[..open]);
        let after = &rest[open + 2..];
        let trimmed = after.trim_start_matches(|c: char| c.is_whitespace());
        let mut end = 0;
        let mut chars = trimmed.char_indices().peekable();
        match chars.peek() {
            Some((_, first)) if first.is_ascii_alphabetic() || *first == '_' => {}
            _ => {
                out.push_str("{{");
                rest = after;
                continue;
            }
        }
        for (idx, c) in chars {
            if c.is_ascii_alphanumeric() || c == '_' {
                end = idx + c.len_utf8();
            } else {
                break;
            }
        }
        let name = &trimmed[..end];
        let tail = trimmed[end..].trim_start_matches(|c: char| c.is_whitespace());
        if let Some(stripped) = tail.strip_prefix("}}") {
            match variables.get(name) {
                Some(value) => out.push_str(&stringify_var(value)),
                None => {
                    return Err(format!(
                        "Variable '{name}' was not extracted by an earlier step"
                    ));
                }
            }
            rest = stripped;
        } else {
            out.push_str("{{");
            rest = after;
        }
    }
    out.push_str(rest);
    Ok(out)
}

fn resolve_redirect(current_url: &str, location: &str) -> Option<String> {
    url::Url::parse(current_url)
        .ok()?
        .join(location)
        .ok()
        .map(|u| u.to_string())
}

fn origin_key(url: &str) -> String {
    let Ok(parsed) = url::Url::parse(url) else {
        return url.to_string();
    };
    format!(
        "{}://{}:{}",
        parsed.scheme(),
        parsed.host_str().unwrap_or_default(),
        parsed.port_or_known_default().unwrap_or_default()
    )
}

fn host_from_header(header: &str) -> String {
    if let Some(stripped) = header.strip_prefix('[') {
        return stripped.split(']').next().unwrap_or(stripped).to_string();
    }
    header
        .rsplit_once(':')
        .filter(|(_, port)| !port.is_empty() && port.chars().all(|c| c.is_ascii_digit()))
        .map(|(host, _)| host.to_string())
        .unwrap_or_else(|| header.to_string())
}

/// Build a no-redirect client for `url` pinned to a validated IP (via
/// `reqwest` `resolve` when a host header is needed, so Host/SNI stay
/// the original host).
async fn build_pinned_client(
    ssrf: &SsrfConfig,
    url: &str,
) -> Result<(String, reqwest::Client), String> {
    let (pinned_url, host_header, sni) = pin_http_url(ssrf, url)
        .await
        .map_err(|err: SsrfBlocked| format!("SSRFBlocked: {err}"))?;
    let mut builder = reqwest::Client::builder()
        .timeout(STEP_TIMEOUT)
        .redirect(reqwest::redirect::Policy::none());
    let request_url = match host_header {
        Some(header) => {
            let pinned = url::Url::parse(&pinned_url)
                .map_err(|_| "RequestError: malformed pinned URL".to_string())?;
            let (Some(ip), Some(port)) = (
                pinned.host_str().and_then(|h| h.parse::<IpAddr>().ok()),
                pinned.port_or_known_default(),
            ) else {
                return Err("RequestError: malformed pinned URL".to_string());
            };
            let original_host = sni.unwrap_or_else(|| host_from_header(&header));
            let mut restored = pinned.clone();
            restored
                .set_host(Some(original_host.as_str()))
                .map_err(|_| "RequestError: malformed pinned URL".to_string())?;
            builder = builder.resolve(&original_host, SocketAddr::new(ip, port));
            restored.to_string()
        }
        None => pinned_url,
    };
    let client = builder
        .build()
        .map_err(|_| "RequestError: client build failed".to_string())?;
    Ok((request_url, client))
}

fn transport_message(err: &reqwest::Error) -> String {
    let kind = if err.is_timeout() {
        "TimeoutException"
    } else if err.is_connect() {
        "ConnectError"
    } else if err.is_redirect() {
        "TooManyRedirects"
    } else {
        "HTTPError"
    };
    format!("{kind}: {err}")
}

/// One step's outbound request with per-hop re-pinning. Returns
/// `(status_code, body)`; the status is captured before the bounded
/// body read, mirroring the worker's `_ssrf_guarded_request` +
/// `_read_bounded_body` ordering.
async fn fetch_step(
    ssrf: &SsrfConfig,
    method: reqwest::Method,
    url: &str,
    headers: &BTreeMap<String, String>,
    body: Option<&str>,
) -> Result<(u16, String), String> {
    let mut current_url = url.to_string();
    let mut current_method = method;
    let mut current_headers: Vec<(String, String)> = headers
        .iter()
        .map(|(k, v)| (k.clone(), v.clone()))
        .collect();
    let mut current_body: Option<String> = body.map(str::to_string);
    for hop in 0..=MAX_REDIRECTS {
        let (request_url, client) = build_pinned_client(ssrf, &current_url).await?;
        let mut req = client.request(current_method.clone(), &request_url);
        for (name, value) in &current_headers {
            req = req.header(name.as_str(), value.as_str());
        }
        if let Some(payload) = &current_body {
            req = req.body(payload.clone());
        }
        let resp = req.send().await.map_err(|err| transport_message(&err))?;
        let status = resp.status().as_u16();
        if !(300..400).contains(&status) || hop == MAX_REDIRECTS {
            let bytes = tokio::time::timeout(STEP_TIMEOUT, resp.bytes())
                .await
                .map_err(|_| {
                    "BodyReadTimeoutError: response body read exceeded the deadline".to_string()
                })?
                .map_err(|err| transport_message(&err))?;
            if bytes.len() > MAX_BODY_BYTES {
                return Err(format!(
                    "BodyTooLargeError: response body exceeded the {MAX_BODY_BYTES}-byte cap"
                ));
            }
            return Ok((status, String::from_utf8_lossy(&bytes).into_owned()));
        }
        let Some(location) = resp
            .headers()
            .get("location")
            .and_then(|v| v.to_str().ok())
            .map(str::to_string)
        else {
            return Ok((status, String::new()));
        };
        let next_url = resolve_redirect(&current_url, &location)
            .ok_or_else(|| "RedirectError: invalid redirect URL".to_string())?;
        if current_method != reqwest::Method::GET
            && current_method != reqwest::Method::HEAD
            && (status == 303
                || ((status == 301 || status == 302) && current_method == reqwest::Method::POST))
        {
            current_method = reqwest::Method::GET;
            current_body = None;
        }
        if origin_key(&current_url) != origin_key(&next_url) {
            current_headers.retain(|(name, _)| {
                !SENSITIVE_REDIRECT_HEADERS.contains(&name.to_ascii_lowercase().as_str())
            });
        }
        current_url = next_url;
    }
    Ok((0, String::new()))
}

async fn run_workflow_step(
    ssrf: &SsrfConfig,
    step: &Value,
    variables: &mut HashMap<String, Value>,
) -> Value {
    let started = Instant::now();
    let name = step
        .get("name")
        .and_then(Value::as_str)
        .filter(|n| !n.is_empty())
        .unwrap_or("step")
        .to_string();
    let mut result = json!({
        "name": name,
        "status": "pass",
        "duration_ms": 0,
        "status_code": Value::Null,
        "error": Value::Null,
    });
    let fail = |result: &mut Value, error: String| {
        if let Some(obj) = result.as_object_mut() {
            obj.insert("status".to_string(), Value::String("fail".to_string()));
            obj.insert("error".to_string(), Value::String(error));
            obj.insert(
                "duration_ms".to_string(),
                json!(started.elapsed().as_millis() as i64),
            );
        }
    };

    let url = match step.get("url").and_then(Value::as_str).unwrap_or("") {
        "" => {
            fail(&mut result, "step url is empty".to_string());
            return result;
        }
        url => match substitute_vars(url, variables) {
            Ok(substituted) => substituted,
            Err(err) => {
                fail(&mut result, err);
                return result;
            }
        },
    };
    let mut headers = BTreeMap::new();
    if let Some(Value::Object(map)) = step.get("headers") {
        for (key, value) in map {
            let Some(raw) = value.as_str() else { continue };
            match substitute_vars(raw, variables) {
                Ok(substituted) => {
                    headers.insert(key.clone(), substituted);
                }
                Err(err) => {
                    fail(&mut result, err);
                    return result;
                }
            }
        }
    }
    let body = match step.get("body").and_then(Value::as_str) {
        Some(raw) => match substitute_vars(raw, variables) {
            Ok(substituted) => Some(substituted),
            Err(err) => {
                fail(&mut result, err);
                return result;
            }
        },
        None => None,
    };
    let method = step
        .get("method")
        .and_then(Value::as_str)
        .unwrap_or("GET")
        .to_ascii_uppercase();
    let reqwest_method = match method.as_str() {
        "GET" => reqwest::Method::GET,
        "POST" => reqwest::Method::POST,
        "PUT" => reqwest::Method::PUT,
        "PATCH" => reqwest::Method::PATCH,
        "DELETE" => reqwest::Method::DELETE,
        "HEAD" => reqwest::Method::HEAD,
        _ => reqwest::Method::GET,
    };
    let expected_status = step
        .get("expected_status")
        .and_then(Value::as_i64)
        .unwrap_or(200);

    let (status_code, response_body) =
        match fetch_step(ssrf, reqwest_method, &url, &headers, body.as_deref()).await {
            Ok(pair) => pair,
            Err(err) => {
                fail(&mut result, err);
                return result;
            }
        };
    if let Some(obj) = result.as_object_mut() {
        obj.insert("status_code".to_string(), json!(status_code));
    }
    if i64::from(status_code) != expected_status {
        fail(
            &mut result,
            format!("Expected status {expected_status}, got {status_code}"),
        );
        return result;
    }
    if let Some(assert_contains) = step.get("assert_contains").and_then(Value::as_str) {
        if !response_body.contains(assert_contains) {
            fail(
                &mut result,
                format!("Expected body to contain '{assert_contains}'"),
            );
            return result;
        }
    }
    if let (Some(var), Some(path)) = (
        step.get("extract_var").and_then(Value::as_str),
        step.get("extract_path").and_then(Value::as_str),
    ) {
        match extract_json_path(&response_body, path) {
            Ok(value) => {
                variables.insert(var.to_string(), value);
            }
            Err(err) => {
                fail(&mut result, format!("Extract failed: {err}"));
                return result;
            }
        }
    }
    if let Some(obj) = result.as_object_mut() {
        obj.insert(
            "duration_ms".to_string(),
            json!(started.elapsed().as_millis() as i64),
        );
    }
    result
}

pub(crate) async fn run_synthetic_workflow(
    ssrf: &SsrfConfig,
    steps: &[Value],
) -> (String, i32, Vec<Value>, Option<String>, DateTime<Utc>) {
    let started = Instant::now();
    let ran_at = Utc::now();
    let mut variables: HashMap<String, Value> = HashMap::new();
    let mut step_results = Vec::new();
    let mut error_message: Option<String> = None;
    for step in steps {
        let result = run_workflow_step(ssrf, step, &mut variables).await;
        let failed = result.get("status").and_then(Value::as_str) == Some("fail");
        let name = result
            .get("name")
            .and_then(Value::as_str)
            .unwrap_or("step")
            .to_string();
        let error = result
            .get("error")
            .and_then(Value::as_str)
            .unwrap_or_default()
            .to_string();
        step_results.push(result);
        if failed {
            error_message = Some(format!("Step '{name}' failed: {error}"));
            break;
        }
    }
    let status = if error_message.is_some() {
        "down"
    } else {
        "up"
    };
    (
        status.to_string(),
        started.elapsed().as_millis() as i32,
        step_results,
        error_message,
        ran_at,
    )
}

#[utoipa::path(
    post,
    path = "/api/v1/workflows/{workflow_id}/run-now",
    operation_id = "run_workflow_now",
    responses(
        (status = 200, description = "Run result", body = Value),
        (status = 401, description = "Unauthenticated"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Workflow not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn run_workflow_now(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(workflow_id): Path<i32>,
) -> Result<Json<Value>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let row = get_org_workflow(pool, membership.membership.org_id, workflow_id).await?;
    let steps = stored_steps(&row.steps_json);
    let (status, total_duration_ms, step_results, error_message, ran_at) =
        run_synthetic_workflow(&state.config.ssrf, &steps).await;

    let mut tx = begin(pool).await?;
    let run: SyntheticRunRow = sqlx::query_as::<_, SyntheticRunRow>(
        "INSERT INTO synthetic_runs (workflow_id, status, total_duration_ms, step_results_json, error_message, ran_at) \
         VALUES ($1, $2, $3, $4, $5, $6) RETURNING id, workflow_id, status, total_duration_ms, step_results_json, error_message, ran_at",
    )
    .bind(row.id)
    .bind(&status)
    .bind(total_duration_ms)
    .bind(steps_json_of(&step_results))
    .bind(&error_message)
    .bind(ran_at)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    sqlx::query(
        "UPDATE synthetic_workflows SET last_status = $1, last_duration_ms = $2, last_run_at = $3 \
         WHERE id = $4 AND org_id = $5",
    )
    .bind(&status)
    .bind(total_duration_ms)
    .bind(ran_at)
    .bind(row.id)
    .bind(membership.membership.org_id)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(run_read(&run)))
}

#[utoipa::path(
    get,
    path = "/api/v1/workflows/{workflow_id}/runs",
    operation_id = "list_workflow_runs",
    params(
        ("limit" = Option<i64>, Query, description = "Maximum runs to return"),
    ),
    responses(
        (status = 200, description = "Run history", body = Value),
        (status = 401, description = "Unauthenticated"),
        (status = 404, description = "Workflow not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn list_workflow_runs(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(workflow_id): Path<i32>,
    Query(params): Query<HashMap<String, String>>,
) -> Result<Json<Value>, ApiError> {
    let limit = match params.get("limit") {
        Some(raw) => {
            let parsed: i64 = raw.parse().map_err(|_| {
                crate::api::validation::validation_error(
                    vec![json!("query"), json!("limit")],
                    "Input should be a valid integer",
                    "int_type",
                )
            })?;
            if !(1..=100).contains(&parsed) {
                return Err(crate::api::validation::validation_error(
                    vec![json!("query"), json!("limit")],
                    "Input should be greater than or equal to 1 and less than or equal to 100",
                    "greater_than_equal",
                ));
            }
            parsed
        }
        None => 20,
    };
    let pool = state.require_pool()?;
    let row = get_org_workflow(pool, membership.membership.org_id, workflow_id).await?;
    let runs: Vec<SyntheticRunRow> = sqlx::query_as::<_, SyntheticRunRow>(
        "SELECT id, workflow_id, status, total_duration_ms, step_results_json, error_message, ran_at \
         FROM synthetic_runs WHERE workflow_id = $1 ORDER BY ran_at DESC, id DESC LIMIT $2",
    )
    .bind(row.id)
    .bind(limit)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(Value::Array(runs.iter().map(run_read).collect())))
}
