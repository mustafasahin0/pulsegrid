//! Monitor configuration revisions — history, diff & restore, ported
//! from `backend/app/api/v1/monitor_revisions.py` (V11.1).
//!
//! Parity notes (Phase 3a):
//! - All endpoints are tenant-isolated: the monitor must belong to the
//!   caller's org and revisions are matched on both `monitor_id` and
//!   `org_id`. Only restore is writer-gated.
//! - Snapshot credential values are masked for everyone but a *human*
//!   writer role (issue #112), response-only — snapshots are never
//!   rewritten, so restore still re-applies the real stored values.
//! - Restore re-validates the effective row (shape, FK existence, SSRF,
//!   agent-type and browser rules) before applying anything, records a
//!   `Restored from vN` revision, and audits `monitor.restore`.

use std::collections::HashMap;
use std::net::SocketAddr;
use std::sync::Arc;

use axum::{
    extract::{ConnectInfo, Path, Query, State},
    http::HeaderMap,
    Json,
};
use chrono::{DateTime, Utc};
use serde::Serialize;
use serde_json::{json, Map, Value};
use sqlx::{FromRow, PgPool, Postgres, QueryBuilder};
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, is_unique_violation, request_client_ip};
use crate::api::deps::CurrentMembership;
use crate::api::monitors::{
    attach_extras, changed_fields, get_org_monitor, monitor_name_taken, monitor_read,
    monitor_snapshot, parse_browser_steps, parse_regions, push_update_value, record_revision,
    require_writer, ssrf_error, valid_grpc_method, value_error, MonitorRead, MonitorRow,
    RevisionInsertError, CREDENTIAL_FIELDS, FILL_VALUE_MASK, MAX_BROWSER_STEPS, MONITOR_COLUMNS,
    MONITOR_CONFIG_FIELDS, MONITOR_TYPES, NAME_TAKEN_DETAIL, REVISION_CONFLICT_DETAIL,
    UPDATE_COLUMNS,
};
use crate::api::validation::validation_error;
use crate::core::redact::{can_reveal_credentials, redact_headers_json, REDACTED_VALUE};
use crate::core::ssrf::{
    validate_dns_hostname, validate_http_url, validate_tcp_target, SsrfConfig, SystemResolver,
};
use crate::error::ApiError;
use crate::state::AppState;

#[derive(Debug, FromRow)]
pub(crate) struct RevisionRow {
    pub(crate) id: i32,
    #[allow(dead_code)]
    org_id: i32,
    monitor_id: i32,
    version: i32,
    snapshot: String,
    changed_by_id: Option<i32>,
    change_summary: String,
    created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct MonitorRevisionRead {
    pub id: i32,
    pub monitor_id: i32,
    pub version: i32,
    pub snapshot: Value,
    pub changed_by_id: Option<i32>,
    pub change_summary: String,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct RevisionDiffChange {
    pub field: String,
    pub from_value: Value,
    pub to_value: Value,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct RevisionDiffResponse {
    pub monitor_id: i32,
    pub from_version: i32,
    pub to_version: i32,
    pub from_revision_id: i32,
    pub to_revision_id: i32,
    pub changes: Vec<RevisionDiffChange>,
}

const REVISION_NOT_FOUND: &str = "Revision not found";

/// Defensive snapshot parse: `{}` for empty, corrupt, or non-object rows.
fn parse_snapshot(raw: &str) -> Map<String, Value> {
    match serde_json::from_str::<Value>(raw) {
        Ok(Value::Object(map)) => map,
        _ => Map::new(),
    }
}

fn mask_snapshot_value(value: &Value) -> Value {
    match value {
        Value::String(text) => Value::String(redact_headers_json(Some(text)).unwrap_or_default()),
        Value::Null => Value::Null,
        _ => Value::String(REDACTED_VALUE.to_string()),
    }
}

fn mask_fill_values(steps: &Value) -> Value {
    let Value::Array(items) = steps else {
        return steps.clone();
    };
    Value::Array(
        items
            .iter()
            .map(|step| {
                let mut step = step.clone();
                if let Some(obj) = step.as_object_mut() {
                    if obj.get("action").and_then(Value::as_str) == Some("fill") {
                        obj.insert(
                            "value".to_string(),
                            Value::String(FILL_VALUE_MASK.to_string()),
                        );
                    }
                }
                step
            })
            .collect(),
    )
}

fn mask_snapshot(snapshot: &Map<String, Value>) -> Map<String, Value> {
    let mut masked = snapshot.clone();
    if let Some(value) = masked.get("request_headers_json").cloned() {
        masked.insert("request_headers_json".into(), mask_snapshot_value(&value));
    }
    if masked.get("udp_payload").is_some_and(|v| !v.is_null()) {
        masked.insert(
            "udp_payload".into(),
            Value::String(REDACTED_VALUE.to_string()),
        );
    }
    if matches!(masked.get("browser_steps"), Some(Value::Array(items)) if !items.is_empty()) {
        let steps = masked.get("browser_steps").cloned().unwrap_or(Value::Null);
        masked.insert("browser_steps".into(), mask_fill_values(&steps));
    }
    masked
}

fn reveal_secrets(membership: &CurrentMembership) -> bool {
    can_reveal_credentials(
        Some(&membership.membership.role),
        membership.principal.is_api_key(),
    )
}

fn revision_read(row: &RevisionRow, reveal: bool) -> MonitorRevisionRead {
    let snapshot = parse_snapshot(&row.snapshot);
    MonitorRevisionRead {
        id: row.id,
        monitor_id: row.monitor_id,
        version: row.version,
        snapshot: if reveal {
            Value::Object(snapshot)
        } else {
            Value::Object(mask_snapshot(&snapshot))
        },
        changed_by_id: row.changed_by_id,
        change_summary: row.change_summary.clone(),
        created_at: row.created_at,
    }
}

pub(crate) async fn get_org_revision(
    pool: &PgPool,
    org_id: i32,
    monitor_id: i32,
    revision_id: i32,
) -> Result<RevisionRow, ApiError> {
    sqlx::query_as::<_, RevisionRow>(
        "SELECT id, org_id, monitor_id, version, snapshot, changed_by_id, \
         change_summary, created_at FROM monitor_revisions \
         WHERE id = $1 AND org_id = $2 AND monitor_id = $3",
    )
    .bind(revision_id)
    .bind(org_id)
    .bind(monitor_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found(REVISION_NOT_FOUND))
}

pub(crate) async fn get_revision_by_version(
    pool: &PgPool,
    org_id: i32,
    monitor_id: i32,
    version: i32,
) -> Result<RevisionRow, ApiError> {
    sqlx::query_as::<_, RevisionRow>(
        "SELECT id, org_id, monitor_id, version, snapshot, changed_by_id, \
         change_summary, created_at FROM monitor_revisions \
         WHERE monitor_id = $1 AND org_id = $2 AND version = $3 ORDER BY id DESC LIMIT 1",
    )
    .bind(monitor_id)
    .bind(org_id)
    .bind(version)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found(REVISION_NOT_FOUND))
}

#[utoipa::path(
    get,
    path = "/api/v1/monitors/{monitor_id}/revisions",
    operation_id = "list_revisions",
    params(
        ("monitor_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "List revisions", body = Vec<MonitorRevisionRead>),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_revisions(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(monitor_id): Path<i32>,
    Query(params): Query<HashMap<String, String>>,
) -> Result<Json<Vec<MonitorRevisionRead>>, ApiError> {
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    get_org_monitor(pool, org_id, monitor_id).await?;
    let limit = crate::api::monitors::query_int(&params, "limit", 100, 1, 500)?;
    let rows = sqlx::query_as::<_, RevisionRow>(
        "SELECT id, org_id, monitor_id, version, snapshot, changed_by_id, \
         change_summary, created_at FROM monitor_revisions \
         WHERE monitor_id = $1 AND org_id = $2 ORDER BY version DESC, id DESC LIMIT $3",
    )
    .bind(monitor_id)
    .bind(org_id)
    .bind(limit)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let reveal = reveal_secrets(&membership);
    Ok(Json(
        rows.iter().map(|row| revision_read(row, reveal)).collect(),
    ))
}

fn query_req_int(params: &HashMap<String, String>, field: &str) -> Result<i32, ApiError> {
    let Some(raw) = params.get(field) else {
        return Err(validation_error(
            vec![json!("query"), json!(field)],
            "Field required",
            "missing",
        ));
    };
    raw.parse().map_err(|_| {
        validation_error(
            vec![json!("query"), json!(field)],
            "Input should be a valid integer",
            "int_type",
        )
    })
}

#[utoipa::path(
    get,
    path = "/api/v1/monitors/{monitor_id}/revisions/diff",
    operation_id = "diff_revisions",
    params(
        ("monitor_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Diff revisions", body = RevisionDiffResponse),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn diff_revisions(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(monitor_id): Path<i32>,
    Query(params): Query<HashMap<String, String>>,
) -> Result<Json<RevisionDiffResponse>, ApiError> {
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    get_org_monitor(pool, org_id, monitor_id).await?;
    let from_version = query_req_int(&params, "from")?;
    let to_version = query_req_int(&params, "to")?;
    let from_rev = get_revision_by_version(pool, org_id, monitor_id, from_version).await?;
    let to_rev = get_revision_by_version(pool, org_id, monitor_id, to_version).await?;
    let from_snapshot = parse_snapshot(&from_rev.snapshot);
    let to_snapshot = parse_snapshot(&to_rev.snapshot);
    let reveal = reveal_secrets(&membership);
    let changes = changed_fields(&from_snapshot, &to_snapshot)
        .into_iter()
        .map(|field| {
            let mut from_value = from_snapshot.get(field).cloned().unwrap_or(Value::Null);
            let mut to_value = to_snapshot.get(field).cloned().unwrap_or(Value::Null);
            if !reveal && field == "request_headers_json" {
                from_value = mask_snapshot_value(&from_value);
                to_value = mask_snapshot_value(&to_value);
            }
            RevisionDiffChange {
                field: field.to_string(),
                from_value,
                to_value,
            }
        })
        .collect();
    Ok(Json(RevisionDiffResponse {
        monitor_id,
        from_version: from_rev.version,
        to_version: to_rev.version,
        from_revision_id: from_rev.id,
        to_revision_id: to_rev.id,
        changes,
    }))
}

#[utoipa::path(
    get,
    path = "/api/v1/monitors/{monitor_id}/revisions/{revision_id}",
    operation_id = "get_revision",
    params(
        ("monitor_id" = i32, Path),
        ("revision_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Get revision", body = MonitorRevisionRead),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn get_revision(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path((monitor_id, revision_id)): Path<(i32, i32)>,
) -> Result<Json<MonitorRevisionRead>, ApiError> {
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    get_org_monitor(pool, org_id, monitor_id).await?;
    let row = get_org_revision(pool, org_id, monitor_id, revision_id).await?;
    Ok(Json(revision_read(&row, reveal_secrets(&membership))))
}

const METHODS_ALLOWLIST: &[&str] = &["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"];
const DNS_RECORD_TYPES_ALLOWLIST: &[&str] = &["A", "AAAA", "CNAME", "MX", "TXT", "NS"];
const REGIONS_ALLOWLIST: &[&str] = &["us-east", "eu-west", "ap-south"];

fn is_real_int(value: &Value) -> Option<i32> {
    match value {
        Value::Number(number) => number.as_i64().and_then(|n| i32::try_from(n).ok()),
        _ => None,
    }
}

fn in_allowlist(value: Option<&Value>, allowed: &[&str]) -> bool {
    value
        .and_then(Value::as_str)
        .is_some_and(|text| allowed.contains(&text))
}

/// 422 on any malformed-typed snapshot value, before anything is applied.
/// Mirrors `_validate_restore_snapshot` in the Python router.
fn validate_restore_snapshot(
    snapshot: &Map<String, Value>,
    effective_type: &str,
) -> Result<(), ApiError> {
    if let Some(value) = snapshot.get("url") {
        let Some(text) = value.as_str() else {
            return Err(value_error("Invalid monitor url"));
        };
        if !(8..=2048).contains(&text.len()) {
            return Err(value_error("Invalid monitor url"));
        }
    }
    if let Some(value) = snapshot.get("name") {
        let Some(text) = value.as_str() else {
            return Err(value_error("Invalid monitor name"));
        };
        if !(1..=120).contains(&text.len()) {
            return Err(value_error("Invalid monitor name"));
        }
    }
    if snapshot.contains_key("method") && !in_allowlist(snapshot.get("method"), METHODS_ALLOWLIST) {
        return Err(value_error("Invalid monitor method"));
    }
    if let Some(value) = snapshot.get("interval_seconds") {
        if !is_real_int(value).is_some_and(|n| (30..=86400).contains(&n)) {
            return Err(value_error("Invalid monitor interval_seconds"));
        }
    }
    if let Some(value) = snapshot.get("timeout_ms") {
        if !is_real_int(value).is_some_and(|n| (100..=60000).contains(&n)) {
            return Err(value_error("Invalid monitor timeout_ms"));
        }
    }
    if let Some(value) = snapshot.get("expected_status") {
        if !is_real_int(value).is_some_and(|n| (100..=599).contains(&n)) {
            return Err(value_error("Invalid monitor expected_status"));
        }
    }
    let opt_str = |field: &str, max_len: usize| -> Result<(), ApiError> {
        if let Some(value) = snapshot.get(field) {
            if !value.is_null() && value.as_str().is_none_or(|text| text.len() > max_len) {
                return Err(value_error(format!("Invalid monitor {field}")));
            }
        }
        Ok(())
    };
    let opt_int = |field: &str, lo: i32, hi: i32| -> Result<(), ApiError> {
        if let Some(value) = snapshot.get(field) {
            if !value.is_null() && !is_real_int(value).is_some_and(|n| (lo..=hi).contains(&n)) {
                return Err(value_error(format!("Invalid monitor {field}")));
            }
        }
        Ok(())
    };
    let opt_fk = |field: &str| -> Result<(), ApiError> {
        if let Some(value) = snapshot.get(field) {
            if !value.is_null() && !is_real_int(value).is_some_and(|n| n >= 1) {
                return Err(value_error(format!("Invalid monitor {field}")));
            }
        }
        Ok(())
    };
    opt_str("keyword", 255)?;
    if snapshot.contains_key("monitor_type")
        && !in_allowlist(snapshot.get("monitor_type"), &MONITOR_TYPES)
    {
        return Err(value_error("Invalid monitor monitor_type"));
    }
    if snapshot.contains_key("dns_record_type")
        && !in_allowlist(snapshot.get("dns_record_type"), DNS_RECORD_TYPES_ALLOWLIST)
    {
        return Err(value_error("Invalid monitor dns_record_type"));
    }
    opt_str("dns_expected_value", 255)?;
    if let Some(value) = snapshot.get("grpc_method") {
        if !value.is_null() {
            if !matches!(value.as_str(), Some(text) if text.len() <= 255) {
                return Err(value_error("Invalid monitor grpc_method"));
            }
            if effective_type == "grpc" && !valid_grpc_method(value.as_str()) {
                return Err(value_error("Invalid monitor grpc_method"));
            }
        }
    }
    if let Some(value) = snapshot.get("grpc_use_tls") {
        if !value.is_null() && !value.is_boolean() {
            return Err(value_error("Invalid monitor grpc_use_tls"));
        }
    }
    opt_str("udp_payload", 65536)?;
    opt_str("udp_expected_response", 255)?;
    if let Some(value) = snapshot.get("browser_steps") {
        if !value.is_null() && !value.is_array() {
            return Err(value_error("Invalid monitor browser_steps"));
        }
    }
    opt_int("ssl_expiry_warn_days", 0, 365)?;
    if let Some(value) = snapshot.get("request_headers_json") {
        if !value.is_null() {
            let Some(text) = value.as_str() else {
                return Err(value_error("Invalid monitor request_headers_json"));
            };
            if !text.is_empty() {
                match serde_json::from_str::<Value>(text) {
                    Ok(Value::Object(map)) if map.values().all(|v| v.is_string()) => {
                        // JSON object of string headers — valid.
                    }
                    _ => return Err(value_error("Invalid monitor request_headers_json")),
                }
            }
        }
    }
    if let Some(value) = snapshot.get("request_body") {
        if !value.is_null() && !value.is_string() {
            return Err(value_error("Invalid monitor request_body"));
        }
    }
    opt_str("json_path_assertion", 255)?;
    opt_int("degraded_threshold_ms", 1, 300_000)?;
    for fk_field in ["escalation_policy_id", "probe_agent_id", "group_id"] {
        opt_fk(fk_field)?;
    }
    if let Some(value) = snapshot.get("regions") {
        let Value::Array(items) = value else {
            return Err(value_error("Invalid monitor regions"));
        };
        if items.is_empty()
            || items.iter().any(|item| {
                !item
                    .as_str()
                    .is_some_and(|region| REGIONS_ALLOWLIST.contains(&region))
            })
        {
            return Err(value_error("Invalid monitor regions"));
        }
    }
    if let Some(value) = snapshot.get("failure_threshold") {
        if !is_real_int(value).is_some_and(|n| (1..=100).contains(&n)) {
            return Err(value_error("Invalid monitor failure_threshold"));
        }
    }
    if let Some(value) = snapshot.get("tags") {
        let Value::Array(items) = value else {
            return Err(value_error("Invalid monitor tags"));
        };
        if items.iter().any(|item| {
            !item.as_str().is_some_and(|tag| {
                let trimmed = tag.trim();
                !trimmed.is_empty() && trimmed.len() <= 50
            })
        }) {
            return Err(value_error("Invalid monitor tags"));
        }
    }
    if let Some(value) = snapshot.get("is_active") {
        if !value.is_boolean() {
            return Err(value_error("Invalid monitor is_active"));
        }
    }
    Ok(())
}

const BROWSER_STEP_FIELDS: &[(&str, &[&str])] = &[
    ("goto", &["name", "action", "timeout_ms", "url"]),
    ("click", &["name", "action", "timeout_ms", "selector"]),
    (
        "fill",
        &["name", "action", "timeout_ms", "selector", "value"],
    ),
    (
        "assert_text",
        &["name", "action", "timeout_ms", "selector", "text"],
    ),
    (
        "assert_visible",
        &["name", "action", "timeout_ms", "selector"],
    ),
    ("wait", &["name", "action", "timeout_ms", "selector", "ms"]),
];

fn restore_step_str(
    step: &Map<String, Value>,
    key: &str,
    min_len: usize,
    max_len: usize,
) -> Result<String, ApiError> {
    match step.get(key).and_then(Value::as_str) {
        Some(text) if (min_len..=max_len).contains(&text.len()) => Ok(text.to_string()),
        _ => Err(value_error(format!("Invalid browser step '{key}'"))),
    }
}

fn restore_step_opt_str(
    step: &Map<String, Value>,
    key: &str,
    max_len: usize,
) -> Result<Option<String>, ApiError> {
    match step.get(key) {
        None | Some(Value::Null) => Ok(None),
        Some(Value::String(text)) if text.len() <= max_len => Ok(Some(text.clone())),
        _ => Err(value_error(format!("Invalid browser step '{key}'"))),
    }
}

/// 422 on any malformed browser step, before anything is applied.
/// Mirrors `_validate_browser_step_shapes` in the Python router.
fn validate_restore_browser_steps(
    steps: &Value,
    timeout_ms: i32,
    ssrf: &SsrfConfig,
) -> Result<(), ApiError> {
    let Value::Array(items) = steps else {
        return Err(value_error("Invalid monitor browser_steps"));
    };
    if items.is_empty() {
        return Err(value_error("Browser monitors require at least one step"));
    }
    if items.len() > MAX_BROWSER_STEPS {
        return Err(value_error(format!(
            "Browser monitors support at most {MAX_BROWSER_STEPS} steps"
        )));
    }
    let first_is_goto = items
        .first()
        .and_then(Value::as_object)
        .and_then(|step| step.get("action"))
        .and_then(Value::as_str)
        == Some("goto");
    if !first_is_goto {
        return Err(value_error("The first browser step must be a goto step"));
    }
    let resolver = SystemResolver;
    for step_value in items {
        let Some(step) = step_value.as_object() else {
            return Err(value_error("Invalid browser step"));
        };
        let Some(action) = step.get("action").and_then(Value::as_str) else {
            return Err(value_error("Invalid browser step action"));
        };
        let Some(allowed) = BROWSER_STEP_FIELDS.iter().find(|(name, _)| *name == action) else {
            return Err(value_error("Invalid browser step action"));
        };
        if step.keys().any(|key| !allowed.1.contains(&key.as_str())) {
            return Err(value_error(format!(
                "Browser step '{action}' has unexpected fields"
            )));
        }
        restore_step_str(step, "name", 1, 80)?;
        let step_timeout = match step.get("timeout_ms") {
            None => 10_000,
            Some(value) => {
                is_real_int(value).ok_or_else(|| value_error("Invalid browser step timeout_ms"))?
            }
        };
        if !(100..=30000).contains(&step_timeout) {
            return Err(value_error("Invalid browser step timeout_ms"));
        }
        if step_timeout > timeout_ms {
            return Err(value_error(
                "Each browser step timeout_ms must not exceed the monitor's timeout_ms",
            ));
        }
        match action {
            "goto" => {
                let url = restore_step_str(step, "url", 1, 2048)?;
                validate_http_url(ssrf, &resolver, &url).map_err(ssrf_error)?;
            }
            "click" | "assert_visible" => {
                restore_step_str(step, "selector", 1, 500)?;
            }
            "fill" => {
                restore_step_str(step, "selector", 1, 500)?;
                let value = restore_step_str(step, "value", 0, 4096)?;
                if value == FILL_VALUE_MASK {
                    return Err(value_error(
                        "fill step value cannot be \"***\" (the masked placeholder); submit the real value",
                    ));
                }
            }
            "assert_text" => {
                restore_step_opt_str(step, "selector", 500)?;
                restore_step_str(step, "text", 1, 1000)?;
            }
            "wait" => {
                let selector = restore_step_opt_str(step, "selector", 500)?;
                let ms = match step.get("ms") {
                    None | Some(Value::Null) => None,
                    Some(value) => Some(
                        is_real_int(value).ok_or_else(|| value_error("Invalid browser wait ms"))?,
                    ),
                };
                if selector.is_some() == ms.is_some() {
                    return Err(value_error(
                        "wait steps require exactly one of selector or ms",
                    ));
                }
                if let Some(ms) = ms {
                    if !(100..=30000).contains(&ms) {
                        return Err(value_error("Invalid browser wait ms"));
                    }
                }
            }
            _ => unreachable!("action allowlisted above"),
        }
    }
    Ok(())
}

/// FK existence for restore, 400 on a missing org-owned target.
/// Mirrors Python's `_check_org_reference`.
async fn check_org_reference(
    pool: &PgPool,
    org_id: i32,
    table: &str,
    ref_id: i32,
    label: &str,
) -> Result<(), ApiError> {
    let sql = match table {
        "escalation_policies" => "SELECT id FROM escalation_policies WHERE id = $1 AND org_id = $2",
        "monitor_groups" => "SELECT id FROM monitor_groups WHERE id = $1 AND org_id = $2",
        "probe_agents" => "SELECT id FROM probe_agents WHERE id = $1 AND org_id = $2",
        _ => return Err(ApiError::Internal),
    };
    let exists: Option<i32> = sqlx::query_scalar::<_, i32>(sql)
        .bind(ref_id)
        .bind(org_id)
        .fetch_optional(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
    if exists.is_none() {
        return Err(ApiError::bad_request(format!("{label} not found")));
    }
    Ok(())
}

fn presence_based<'a>(snapshot: &'a Map<String, Value>, key: &str) -> Option<&'a Value> {
    snapshot.get(key)
}

fn opt_int_presence(value: Option<&Value>) -> Option<i32> {
    value.and_then(is_real_int)
}

/// Restore one revision over its monitor, revalidating the snapshot against
/// the effective row. Mirrors `restore_revision` in the Python router.
/// Restore `monitor_id` to the snapshot stored in `revision_id`, in
/// the caller's transaction. Shared by the form handler
/// (`restore_revision`) and the copilot `restore_monitor_revision`
/// intent: same validation order (snapshot shape, FK existence, SSRF,
/// probe-agent type and browser rules, name uniqueness), same
/// `UPDATE ... WHERE id AND org_id RETURNING`, same unconditional
/// `Restored from vN` revision and `monitor.restore` audit row.
/// Reads (FK/name checks) use `pool`; the write and audit use `tx`.
/// The caller commits (or rolls back) the transaction.
#[allow(clippy::too_many_arguments)]
pub(crate) async fn restore_revision_in_tx(
    pool: &PgPool,
    tx: &mut sqlx::Transaction<'_, Postgres>,
    ssrf: &SsrfConfig,
    org_id: i32,
    actor: Option<i32>,
    ip: Option<&str>,
    monitor_id: i32,
    revision_id: i32,
) -> Result<MonitorRow, ApiError> {
    let monitor = get_org_monitor(pool, org_id, monitor_id).await?;
    let revision = get_org_revision(pool, org_id, monitor_id, revision_id).await?;
    let snapshot = parse_snapshot(&revision.snapshot);
    if snapshot.is_empty() {
        return Err(ApiError::bad_request("Revision snapshot is invalid"));
    }

    // Effective type/url/agent presence-based: present non-null snapshot
    // values win over the current row.
    let effective_type = presence_based(&snapshot, "monitor_type")
        .and_then(Value::as_str)
        .unwrap_or(&monitor.monitor_type)
        .to_string();
    validate_restore_snapshot(&snapshot, &effective_type)?;

    for (field, table, label) in [
        (
            "escalation_policy_id",
            "escalation_policies",
            "Escalation policy",
        ),
        ("group_id", "monitor_groups", "Monitor group"),
        ("probe_agent_id", "probe_agents", "Probe agent"),
    ] {
        if let Some(ref_id) = presence_based(&snapshot, field).and_then(is_real_int) {
            check_org_reference(pool, org_id, table, ref_id, label).await?;
        }
    }

    let effective_url: Option<String> = presence_based(&snapshot, "url")
        .map(|value| value.as_str().map(str::to_string))
        .unwrap_or_else(|| Some(monitor.url.clone()));
    let Some(effective_url) = effective_url else {
        return Err(value_error("Invalid monitor URL"));
    };
    if effective_url.trim().is_empty() {
        return Err(value_error("Invalid monitor URL"));
    }
    let effective_agent_id: Option<i32> = match presence_based(&snapshot, "probe_agent_id") {
        Some(value) => is_real_int(value),
        None => monitor.probe_agent_id,
    };

    if effective_agent_id.is_some() && !matches!(effective_type.as_str(), "http" | "tcp") {
        return Err(value_error(format!(
            "{type_upper} monitors cannot be assigned to a probe agent (only http/tcp monitors can in V16)",
            type_upper = effective_type.to_uppercase()
        )));
    }

    if effective_agent_id.is_none() {
        let resolver = SystemResolver;
        match effective_type.as_str() {
            "http" => validate_http_url(ssrf, &resolver, &effective_url).map_err(ssrf_error)?,
            "tcp" | "grpc" | "udp" => {
                validate_tcp_target(ssrf, &resolver, &effective_url).map_err(ssrf_error)?
            }
            "dns" => {
                validate_dns_hostname(ssrf, &SystemResolver, &effective_url).map_err(ssrf_error)?
            }
            _ => {}
        }
    }

    let effective_timeout_ms =
        opt_int_presence(presence_based(&snapshot, "timeout_ms")).unwrap_or(monitor.timeout_ms);
    let effective_interval = opt_int_presence(presence_based(&snapshot, "interval_seconds"))
        .unwrap_or(monitor.interval_seconds);
    let effective_regions: Vec<Value> = presence_based(&snapshot, "regions")
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_else(|| {
            parse_regions(monitor.regions_json.as_deref())
                .into_iter()
                .map(Value::String)
                .collect()
        });

    if effective_type == "browser" {
        if effective_url.is_empty() {
            return Err(value_error("Invalid browser URL"));
        }
        validate_http_url(ssrf, &SystemResolver, &effective_url).map_err(ssrf_error)?;
        if !(100..=60000).contains(&effective_timeout_ms) {
            return Err(value_error("Invalid browser timeout_ms"));
        }
        let steps_value = presence_based(&snapshot, "browser_steps")
            .map(Value::to_owned)
            .unwrap_or_else(|| {
                parse_browser_steps(monitor.browser_steps_json.as_deref()).unwrap_or(Value::Null)
            });
        let Value::Array(steps) = &steps_value else {
            return Err(value_error("Invalid browser steps"));
        };
        if steps.is_empty() {
            return Err(value_error("Browser monitors require at least one step"));
        }
        if steps.len() > MAX_BROWSER_STEPS {
            return Err(value_error(format!(
                "Browser monitors support at most {MAX_BROWSER_STEPS} steps"
            )));
        }
        validate_restore_browser_steps(&steps_value, effective_timeout_ms, ssrf)?;
        if effective_interval < 60 {
            return Err(value_error(
                "Browser monitors require an interval_seconds of at least 60",
            ));
        }
        let regions_match =
            effective_regions.len() == 1 && effective_regions[0].as_str() == Some("us-east");
        if !regions_match {
            return Err(value_error(
                "Browser monitors currently run only in \"us-east\"",
            ));
        }
    } else if let Some(Value::Array(steps)) = presence_based(&snapshot, "browser_steps") {
        if !steps.is_empty() {
            validate_restore_browser_steps(
                &Value::Array(steps.clone()),
                effective_timeout_ms,
                ssrf,
            )?;
        }
    }

    let restored_name: Option<String> = presence_based(&snapshot, "name")
        .and_then(Value::as_str)
        .map(str::to_string);
    let name_restored = restored_name
        .as_deref()
        .is_some_and(|name| name != monitor.name);
    if let Some(name) = &restored_name {
        if name_restored && monitor_name_taken(pool, org_id, name, Some(monitor.id)).await? {
            return Err(ApiError::conflict(NAME_TAKEN_DETAIL));
        }
    }

    // Apply snapshot fields present in MONITOR_CONFIG_FIELDS, exactly as
    // Python's setattr loop does. Preserve current values for non-config
    // fields.
    let mut updates: Map<String, Value> = Map::new();
    for field in MONITOR_CONFIG_FIELDS {
        if let Some(value) = snapshot.get(*field) {
            updates.insert((*field).to_string(), value.clone());
        }
    }

    let mut qb = QueryBuilder::<Postgres>::new("UPDATE monitors SET ");
    let mut first = true;
    for (field, value) in &updates {
        let Some((_, column, kind)) = UPDATE_COLUMNS
            .iter()
            .find(|(name, _, _)| *name == field.as_str())
        else {
            continue;
        };
        if !first {
            qb.push(", ");
        }
        first = false;
        qb.push(*column).push(" = ");
        push_update_value(&mut qb, *kind, value);
    }
    qb.push(" WHERE id = ").push_bind(monitor_id);
    qb.push(" AND org_id = ").push_bind(org_id);
    qb.push(" RETURNING ").push(MONITOR_COLUMNS);
    let updated = match qb.build_query_as::<MonitorRow>().fetch_one(&mut **tx).await {
        Ok(row) => row,
        Err(error) if is_unique_violation(&error) => {
            // Caller owns the transaction and rolls it back on Err.
            // Re-probe the *restored* name (the pre-restore name is
            // this monitor's own and can never collide).
            if name_restored {
                if let Some(restored) = &restored_name {
                    if monitor_name_taken(pool, org_id, restored, Some(monitor.id)).await? {
                        return Err(ApiError::conflict(NAME_TAKEN_DETAIL));
                    }
                }
            }
            return Err(ApiError::conflict(REVISION_CONFLICT_DETAIL));
        }
        Err(_) => return Err(ApiError::Internal),
    };

    let after_snapshot = monitor_snapshot(&updated);
    // Python records a revision unconditionally on restore (even when
    // the snapshot equals the current row), so mirror that here.
    let summary = format!("Restored from v{}", revision.version);
    match record_revision(
        &mut *tx,
        org_id,
        monitor_id,
        &after_snapshot,
        actor,
        &summary,
    )
    .await
    {
        Ok(_) => {}
        // The caller owns the transaction and rolls it back on Err;
        // dropping an uncommitted transaction rolls back regardless.
        Err(RevisionInsertError::UniqueViolation) => {
            return Err(ApiError::conflict(REVISION_CONFLICT_DETAIL));
        }
        Err(RevisionInsertError::Internal) => return Err(ApiError::Internal),
    }
    let metadata = serde_json::json!({
        "name": updated.name,
        "revision_id": revision.id,
        "restored_from_version": revision.version,
    });
    record_audit(
        &mut **tx,
        org_id,
        "monitor.restore",
        "monitor",
        Some(&monitor_id.to_string()),
        actor,
        Some(&metadata),
        ip,
    )
    .await?;
    Ok(updated)
}

/// 410 for session-authenticated (UI) manual revision restores.
/// Restoring a monitor revision is now done through the AI copilot
/// (`restore_monitor_revision`); API-key (machine) callers — the
/// Terraform path — keep restoring through this handler. Id-scoped
/// session restores resolve the org-owned monitor and revision first
/// (`get_org_monitor` + `get_org_revision`), so a cross-tenant or
/// unknown id still gets 404 rather than leaking existence via a 410
/// ordering difference.
pub(crate) fn revision_restore_deprecated() -> ApiError {
    ApiError::gone(
        "Manual revision restore is deprecated: restore a monitor \
         revision through the AI copilot instead. The revision list, \
         diff, and detail remain available, and API-key clients \
         (Terraform) keep full restore access.",
    )
}

#[utoipa::path(
    post,
    path = "/api/v1/monitors/{monitor_id}/revisions/{revision_id}/restore",
    summary = "Restore one revision over its monitor, revalidating the snapshot against\nthe effective row. Mirrors `restore_revision` in the Python router.\nSession callers get 410 (use the AI copilot); API-key callers restore normally.",
    params(
        ("monitor_id" = i32, Path),
        ("revision_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Monitor restored from the revision (API-key callers only)", body = MonitorRead),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Forbidden"),
        (status = 404, description = "Monitor or revision not found"),
        (status = 409, description = "Name conflict or revision race"),
        (status = 410, description = "Manual revision restore is deprecated for session callers; use the AI copilot"),
        (status = 422, description = "Invalid revision snapshot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn restore_revision(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path((monitor_id, revision_id)): Path<(i32, i32)>,
) -> Result<Json<MonitorRead>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    // 404-first, then refuse session restores: no transaction,
    // mutation, or audit row follows on the 410 path.
    get_org_monitor(pool, org_id, monitor_id).await?;
    get_org_revision(pool, org_id, monitor_id, revision_id).await?;
    if !membership.principal.is_api_key() {
        return Err(revision_restore_deprecated());
    }
    let mut tx = begin(pool).await?;
    let updated = match restore_revision_in_tx(
        pool,
        &mut tx,
        &state.config.ssrf,
        org_id,
        actor_id(&membership.principal),
        request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts).as_deref(),
        monitor_id,
        revision_id,
    )
    .await
    {
        Ok(updated) => updated,
        Err(err) => {
            let _ = tx.rollback().await;
            return Err(err);
        }
    };
    tx.commit().await.map_err(|_| ApiError::Internal)?;

    let extras = attach_extras(pool, std::slice::from_ref(&updated)).await?;
    let reveal = if crate::core::redact::can_reveal_credentials(
        Some(&membership.membership.role),
        membership.principal.is_api_key(),
    ) {
        CREDENTIAL_FIELDS.to_vec()
    } else {
        Vec::new()
    };
    Ok(Json(monitor_read(&updated, &extras[0], &reveal)))
}
