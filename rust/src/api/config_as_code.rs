//! Config-as-code (V10.2): JSON export, import, and config snapshots.
//!
//! Mirrors `backend/app/api/v1/config_as_code.py`. `GET /config/export`
//! serialises the org's monitors and SLOs into a portable document;
//! `POST /config/import` upserts it back (monitors by name, SLOs by
//! (monitor name, SLO name)), `dry_run` by default, recording a
//! `config_snapshots` row and `monitor_revisions` for created/changed
//! monitors on a real apply. `GET /config/snapshots` lists that history,
//! newest first. Reads mask header credentials for everyone but a human
//! writer role; import treats the mask sentinel as "withheld" rather than
//! a literal value, so a round-tripped export never clobbers a stored
//! credential.

use std::collections::{HashMap, HashSet};
use std::net::SocketAddr;
use std::sync::Arc;

use axum::{
    extract::{ConnectInfo, Query, State},
    http::HeaderMap,
    Json,
};
use chrono::{DateTime, Utc};
use serde::Serialize;
use serde_json::{json, Map, Value};
use sqlx::{FromRow, Transaction};
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, is_unique_violation, request_client_ip};
use crate::api::deps::{fetch_org, CurrentMembership};
use crate::api::monitors::{
    changed_fields, monitor_snapshot, parse_browser_steps, parse_regions, parse_tags, query_int,
    record_revision, require_writer, ssrf_error, update_change_summary, valid_dns_hostname,
    valid_grpc_method, valid_host_port, valid_tcp_target, RevisionInsertError,
    DNS_DEFAULT_RECORD_TYPE, FILL_VALUE_MASK, MAX_BROWSER_STEPS, METHODS, MONITOR_COLUMNS,
    MONITOR_TYPES, REVISION_CONFLICT_DETAIL, VALID_REGIONS,
};
use crate::api::validation::{
    as_integer, as_object, field_present, opt_bool, opt_int_range, opt_string_len, parse_json_body,
    req_enum, req_float_range, req_int_range, req_string_len, validation_error,
};
use crate::core::redact::{can_reveal_credentials, is_redacted, REDACTED_VALUE};
use crate::core::ssrf::{
    validate_dns_hostname, validate_http_url, validate_tcp_target, SsrfConfig, SystemResolver,
};
use crate::error::ApiError;
use crate::state::AppState;

pub const EXPORT_VERSION: i32 = 1;

const SNAPSHOT_COLUMNS: &str =
    "id, org_id, name, format, payload_json, monitors_count, slos_count, created_by_id, created_at";

#[derive(Debug, Serialize, ToSchema, FromRow)]
pub struct ConfigSnapshotRead {
    pub id: i32,
    pub org_id: i32,
    pub name: String,
    pub format: String,
    pub payload_json: String,
    pub monitors_count: i32,
    pub slos_count: i32,
    pub created_by_id: Option<i32>,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct ConfigSnapshotListResponse {
    pub items: Vec<ConfigSnapshotRead>,
    pub total: i64,
    pub limit: i32,
    pub offset: i32,
}

/// An SLO's mutable triple: `(target_pct, window_days, burn_rate_threshold)`.
type SloValues = (f64, i32, f64);

/// A queued SLO upsert: the desired values and the stored row they diff
/// against (`None` when the SLO does not exist yet).
type PendingSlo = (SloValues, Option<SloRow>);

/// `org_id` is decoded for row identity but not read in this module.
#[derive(Debug, Clone, FromRow)]
#[allow(dead_code)]
struct SloRow {
    id: i32,
    org_id: i32,
    monitor_id: i32,
    name: String,
    target_pct: f64,
    window_days: i32,
    burn_rate_threshold: f64,
}

/// SLO joined to its monitor's name for export; `monitor_name` is NULL
/// when the monitor row is gone (Python skips such SLOs). The `id`,
/// `org_id`, and `monitor_id` columns are decoded but not read here.
#[derive(Debug, Clone, FromRow)]
#[allow(dead_code)]
struct SloExportRow {
    monitor_name: Option<String>,
    id: i32,
    org_id: i32,
    monitor_id: i32,
    name: String,
    target_pct: f64,
    window_days: i32,
    burn_rate_threshold: f64,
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

/// `SELECT id FROM organizations ... FOR UPDATE` (issue #78 org-row lock).
async fn lock_org_row(
    tx: &mut Transaction<'_, sqlx::Postgres>,
    org_id: i32,
) -> Result<(), ApiError> {
    sqlx::query_scalar::<_, i32>("SELECT id FROM organizations WHERE id = $1 FOR UPDATE")
        .bind(org_id)
        .fetch_one(&mut **tx)
        .await
        .map_err(|err| {
            eprintln!("DEBUG lock_org_row failed: {err}");
            ApiError::Internal
        })?;
    Ok(())
}

fn body_loc(field: &str) -> Vec<Value> {
    vec![Value::String("body".into()), Value::String(field.into())]
}

fn range_violation(msg: &str) -> ApiError {
    validation_error(
        vec![Value::String("body".into())],
        &format!("Value error, {msg}"),
        "value_error",
    )
}

fn value_error(msg: impl Into<String>) -> ApiError {
    range_violation(&msg.into())
}

/// `def` helpers: default when the key is absent, strict when present
/// (explicit null is a 422, matching the pydantic required-with-default).
fn def_int(
    body: &Value,
    field: &str,
    default: i64,
    ge: Option<i64>,
    le: Option<i64>,
) -> Result<i64, ApiError> {
    if !field_present(body, field) {
        return Ok(default);
    }
    req_int_range(body, field, ge, le)
}

fn def_bool(body: &Value, field: &str, default: bool) -> Result<bool, ApiError> {
    if !field_present(body, field) {
        return Ok(default);
    }
    let Some(value) = opt_bool(body, field)? else {
        return Err(value_error(format!("{field} cannot be null")));
    };
    Ok(value)
}

fn def_enum(
    body: &Value,
    field: &str,
    allowed: &[&str],
    default: &str,
) -> Result<String, ApiError> {
    if !field_present(body, field) {
        return Ok(default.to_string());
    }
    req_enum(body, field, allowed)
}

fn def_float(
    body: &Value,
    field: &str,
    default: f64,
    ge: Option<f64>,
    le: Option<f64>,
) -> Result<f64, ApiError> {
    if !field_present(body, field) {
        return Ok(default);
    }
    req_float_range(body, field, ge, None, le)
}

fn region_error(unknown: &[String]) -> ApiError {
    value_error(format!(
        "Unknown region(s): {}. Allowed regions: {}",
        unknown.join(", "),
        VALID_REGIONS.join(", ")
    ))
}

fn clean_tags(tags: Vec<String>) -> Result<Vec<String>, ApiError> {
    let mut cleaned: Vec<String> = Vec::new();
    for tag in tags {
        let t = tag.trim();
        if t.is_empty() {
            return Err(value_error("tags must not contain blank entries"));
        }
        if t.chars().count() > 50 {
            return Err(value_error("each tag must be 50 characters or fewer"));
        }
        if !cleaned.contains(&t.to_string()) {
            cleaned.push(t.to_string());
        }
    }
    Ok(cleaned)
}

/// Parse a `regions`/`tags` body field: array of strings, or `default`
/// when absent; explicit null is a 422.
fn req_string_array(
    body: &Value,
    field: &str,
    default: Vec<String>,
) -> Result<Vec<String>, ApiError> {
    let obj = as_object(body)?;
    let Some(value) = obj.get(field) else {
        return Ok(default);
    };
    if value.is_null() {
        return Err(value_error(format!("{field} cannot be null")));
    }
    let Value::Array(items) = value else {
        return Err(validation_error(
            body_loc(field),
            "Input should be a valid list",
            "list_type",
        ));
    };
    items
        .iter()
        .map(|v| {
            v.as_str().map(str::to_string).ok_or_else(|| {
                validation_error(
                    body_loc(field),
                    "Input should be a valid string",
                    "string_type",
                )
            })
        })
        .collect()
}

fn parse_regions_field(body: &Value) -> Result<Vec<String>, ApiError> {
    let regions = req_string_array(body, "regions", vec!["us-east".to_string()])?;
    if regions.is_empty() {
        return Err(value_error("regions must contain at least one region"));
    }
    let unknown: Vec<String> = regions
        .iter()
        .filter(|r| !VALID_REGIONS.contains(&r.as_str()))
        .cloned()
        .collect();
    if !unknown.is_empty() {
        return Err(region_error(&unknown));
    }
    let mut deduped: Vec<String> = Vec::new();
    for region in regions {
        if !deduped.contains(&region) {
            deduped.push(region);
        }
    }
    Ok(deduped)
}

fn parse_tags_field(body: &Value) -> Result<Vec<String>, ApiError> {
    clean_tags(req_string_array(body, "tags", Vec::new())?)
}

/// The stored header map, or `None` when there is nothing to keep
/// (corrupt/non-object columns yield `None`, never an error).
fn stored_header_values(raw: Option<&str>) -> Option<Map<String, Value>> {
    let raw = raw.filter(|s| !s.is_empty())?;
    let parsed: Value = serde_json::from_str(raw).ok()?;
    match parsed {
        Value::Object(map) => Some(map),
        _ => None,
    }
}

fn mask_header_map(headers: &Map<String, Value>) -> Map<String, Value> {
    headers
        .iter()
        .map(|(k, _)| (k.clone(), Value::String(REDACTED_VALUE.to_string())))
        .collect()
}

fn withheld_header_keys(headers: Option<&Map<String, Value>>) -> Vec<String> {
    headers
        .map(|headers| {
            headers
                .iter()
                .filter(|(_, v)| v.as_str().is_some_and(is_redacted))
                .map(|(k, _)| k.clone())
                .collect()
        })
        .unwrap_or_default()
}

/// Resolve masked fill values in imported browser steps against the
/// stored monitor's steps (one-for-one by selector). Returns `true`
/// when a masked fill could not be resolved.
fn guard_browser_fill_steps(values: &mut Map<String, Value>, stored_steps: Option<&Value>) -> bool {
    let Value::Array(incoming) = values.get("browser_steps").cloned().unwrap_or(Value::Null) else {
        return false;
    };
    let masked_indexes: Vec<usize> = incoming
        .iter()
        .enumerate()
        .filter(|(_, step)| {
            step.get("action").and_then(Value::as_str) == Some("fill")
                && step.get("value").and_then(Value::as_str) == Some(FILL_VALUE_MASK)
        })
        .map(|(i, _)| i)
        .collect();
    if masked_indexes.is_empty() {
        return false;
    }
    let Some(Value::Array(stored)) = stored_steps else {
        return true;
    };
    if stored.is_empty() {
        return true;
    }
    let mut guarded = incoming.clone();
    let mut consumed: HashSet<usize> = HashSet::new();
    for i in masked_indexes {
        let selector = incoming[i].get("selector").cloned();
        let match_idx = stored.iter().enumerate().find(|(j, stored_step)| {
            !consumed.contains(j)
                && stored_step.get("action").and_then(Value::as_str) == Some("fill")
                && stored_step.get("selector").cloned() == selector
                && matches!(stored_step.get("value"), Some(v) if !matches!(v, Value::Null) && !matches!(v, Value::String(s) if s == FILL_VALUE_MASK))
        }).map(|(j, _)| j);
        let Some(j) = match_idx else {
            return true;
        };
        consumed.insert(j);
        if let Some(step) = guarded.get_mut(i).and_then(Value::as_object_mut) {
            step.insert(
                "value".to_string(),
                stored[j].get("value").cloned().unwrap_or(Value::Null),
            );
        }
    }
    values.insert("browser_steps".to_string(), Value::Array(guarded));
    false
}

/// Issue #228: make a masked header value mean "no change supplied".
/// Returns `(withheld header key names, udp_payload was masked,
/// browser fill value(s) masked but unresolvable)`.
fn guard_withheld_credentials(
    values: &mut Map<String, Value>,
    headers: Option<&Map<String, Value>>,
    udp_payload: Option<&str>,
    stored_headers: Option<&Map<String, Value>>,
    stored_steps: Option<&Value>,
) -> (Vec<String>, bool, bool) {
    let withheld = withheld_header_keys(headers);
    let udp_withheld = udp_payload == Some(REDACTED_VALUE);
    if udp_withheld {
        values.remove("udp_payload");
    }
    let browser_withheld = guard_browser_fill_steps(values, stored_steps);
    if withheld.is_empty() {
        return (Vec::new(), udp_withheld, browser_withheld);
    }
    let mut preserved = stored_headers.cloned().unwrap_or_default();
    if let Some(headers) = headers {
        for (key, value) in headers {
            if !value.as_str().is_some_and(is_redacted) {
                preserved.insert(key.clone(), value.clone());
            }
        }
    }
    if preserved == stored_headers.cloned().unwrap_or_default() {
        values.remove("request_headers_json");
    } else if preserved.is_empty() {
        values.insert("request_headers_json".to_string(), Value::Null);
    } else {
        values.insert(
            "request_headers_json".to_string(),
            Value::String(serde_json::to_string(&Value::Object(preserved)).unwrap_or_default()),
        );
    }
    (withheld, udp_withheld, browser_withheld)
}

fn withheld_detail(
    keys: &[String],
    preserved: bool,
    udp_payload_withheld: bool,
    browser_steps_withheld: bool,
) -> Option<String> {
    if keys.is_empty() && !udp_payload_withheld && !browser_steps_withheld {
        return None;
    }
    let outcome = if preserved {
        "the stored values were preserved"
    } else {
        "there was no stored value to preserve"
    };
    let mut parts: Vec<String> = Vec::new();
    if !keys.is_empty() {
        parts.push(format!(
            "{} credential header value(s) masked in this document ({})",
            keys.len(),
            keys.join(", ")
        ));
    }
    if udp_payload_withheld {
        parts.push("the UDP payload masked in this document".to_string());
    }
    if browser_steps_withheld {
        parts.push("browser step fill value(s) masked in this document".to_string());
    }
    Some(format!(
        "{} were not applied — {outcome}",
        parts.join(" and ")
    ))
}

/// The row's value for a config field, in snapshot representation.
fn row_field_value(row: &crate::api::monitors::MonitorRow, field: &str) -> Value {
    let opt_str = |v: &Option<String>| v.clone().map_or(Value::Null, Value::String);
    let opt_int = |v: Option<i32>| v.map_or(Value::Null, |n| Value::Number(n.into()));
    match field {
        "name" => Value::String(row.name.clone()),
        "url" => Value::String(row.url.clone()),
        "method" => Value::String(row.method.clone()),
        "interval_seconds" => Value::Number(row.interval_seconds.into()),
        "timeout_ms" => Value::Number(row.timeout_ms.into()),
        "expected_status" => Value::Number(row.expected_status.into()),
        "keyword" => opt_str(&row.keyword),
        "monitor_type" => Value::String(row.monitor_type.clone()),
        "dns_record_type" => Value::String(row.dns_record_type.clone()),
        "dns_expected_value" => opt_str(&row.dns_expected_value),
        "grpc_method" => opt_str(&row.grpc_method),
        "grpc_use_tls" => row.grpc_use_tls.map_or(Value::Null, Value::Bool),
        "udp_payload" => opt_str(&row.udp_payload),
        "udp_expected_response" => opt_str(&row.udp_expected_response),
        "browser_steps" => {
            parse_browser_steps(row.browser_steps_json.as_deref()).unwrap_or(Value::Null)
        }
        "ssl_expiry_warn_days" => opt_int(row.ssl_expiry_warn_days),
        "request_headers_json" => opt_str(&row.request_headers_json),
        "request_body" => opt_str(&row.request_body),
        "json_path_assertion" => opt_str(&row.json_path_assertion),
        "degraded_threshold_ms" => opt_int(row.degraded_threshold_ms),
        "regions" => Value::Array(
            parse_regions(row.regions_json.as_deref())
                .into_iter()
                .map(Value::String)
                .collect(),
        ),
        "failure_threshold" => Value::Number(row.failure_threshold.into()),
        "tags" => Value::Array(
            parse_tags(row.tags.as_deref())
                .into_iter()
                .map(Value::String)
                .collect(),
        ),
        "is_active" => Value::Bool(row.is_active),
        _ => Value::Null,
    }
}

fn monitor_changed(row: &crate::api::monitors::MonitorRow, values: &Map<String, Value>) -> bool {
    for (field, new) in values {
        if field == "request_headers_json" {
            let current: Option<Value> = row
                .request_headers_json
                .as_deref()
                .filter(|s| !s.is_empty())
                .and_then(|s| serde_json::from_str(s).ok());
            let new_headers: Option<Value> = new
                .as_str()
                .filter(|s| !s.is_empty())
                .and_then(|s| serde_json::from_str(s).ok());
            if current != new_headers {
                return true;
            }
        } else if row_field_value(row, field) != *new {
            return true;
        }
    }
    false
}

fn apply_values(row: &mut crate::api::monitors::MonitorRow, values: &Map<String, Value>) {
    for (field, new) in values {
        match field.as_str() {
            "name" => {
                if let Some(s) = new.as_str() {
                    row.name = s.to_string();
                }
            }
            "url" => {
                if let Some(s) = new.as_str() {
                    row.url = s.to_string();
                }
            }
            "method" => {
                if let Some(s) = new.as_str() {
                    row.method = s.to_string();
                }
            }
            "interval_seconds" => {
                if let Some(n) = new.as_i64() {
                    row.interval_seconds = n as i32;
                }
            }
            "timeout_ms" => {
                if let Some(n) = new.as_i64() {
                    row.timeout_ms = n as i32;
                }
            }
            "expected_status" => {
                if let Some(n) = new.as_i64() {
                    row.expected_status = n as i32;
                }
            }
            "keyword" => row.keyword = new.as_str().map(str::to_string),
            "monitor_type" => {
                if let Some(s) = new.as_str() {
                    row.monitor_type = s.to_string();
                }
            }
            "dns_record_type" => {
                if let Some(s) = new.as_str() {
                    row.dns_record_type = s.to_string();
                }
            }
            "dns_expected_value" => row.dns_expected_value = new.as_str().map(str::to_string),
            "grpc_method" => row.grpc_method = new.as_str().map(str::to_string),
            "grpc_use_tls" => row.grpc_use_tls = new.as_bool(),
            "udp_payload" => row.udp_payload = new.as_str().map(str::to_string),
            "udp_expected_response" => row.udp_expected_response = new.as_str().map(str::to_string),
            "browser_steps" => {
                row.browser_steps_json = match new {
                    Value::Null => None,
                    Value::Array(_) => serde_json::to_string(new).ok(),
                    _ => row.browser_steps_json.clone(),
                };
            }
            "ssl_expiry_warn_days" => row.ssl_expiry_warn_days = new.as_i64().map(|n| n as i32),
            "request_headers_json" => row.request_headers_json = new.as_str().map(str::to_string),
            "request_body" => row.request_body = new.as_str().map(str::to_string),
            "json_path_assertion" => row.json_path_assertion = new.as_str().map(str::to_string),
            "degraded_threshold_ms" => row.degraded_threshold_ms = new.as_i64().map(|n| n as i32),
            "regions" => {
                if let Some(items) = new.as_array() {
                    row.regions_json = serde_json::to_string(items).ok();
                }
            }
            "failure_threshold" => {
                if let Some(n) = new.as_i64() {
                    row.failure_threshold = n as i32;
                }
            }
            "tags" => {
                if let Some(items) = new.as_array() {
                    row.tags = serde_json::to_string(items).ok();
                }
            }
            "is_active" => {
                if let Some(b) = new.as_bool() {
                    row.is_active = b;
                }
            }
            _ => {}
        }
    }
}

fn browser_cap_for_plan(plan: &str) -> i32 {
    match plan {
        "pro" => 3,
        "enterprise" => 10,
        _ => 0,
    }
}

fn req_step_str(
    step: &Map<String, Value>,
    field: &str,
    min: usize,
    max: usize,
) -> Result<String, ApiError> {
    let Some(value) = step.get(field) else {
        return Err(validation_error(
            vec![Value::String("body".into()), Value::String(field.into())],
            "Field required",
            "missing",
        ));
    };
    let Some(s) = value.as_str() else {
        return Err(validation_error(
            vec![Value::String("body".into()), Value::String(field.into())],
            "Input should be a valid string",
            "string_type",
        ));
    };
    if s.len() < min {
        return Err(validation_error(
            vec![Value::String("body".into()), Value::String(field.into())],
            &format!("String should have at least {min} characters"),
            "string_too_short",
        ));
    }
    if s.len() > max {
        return Err(validation_error(
            vec![Value::String("body".into()), Value::String(field.into())],
            &format!("String should have at most {max} characters"),
            "string_too_long",
        ));
    }
    Ok(s.to_string())
}

fn opt_step_str(
    step: &Map<String, Value>,
    field: &str,
    max: usize,
) -> Result<Option<String>, ApiError> {
    let Some(value) = step.get(field) else {
        return Ok(None);
    };
    if value.is_null() {
        return Ok(None);
    }
    let Some(s) = value.as_str() else {
        return Err(validation_error(
            vec![Value::String("body".into()), Value::String(field.into())],
            "Input should be a valid string",
            "string_type",
        ));
    };
    if s.len() > max {
        return Err(validation_error(
            vec![Value::String("body".into()), Value::String(field.into())],
            &format!("String should have at most {max} characters"),
            "string_too_long",
        ));
    }
    Ok(Some(s.to_string()))
}

fn req_step_int(step: &Map<String, Value>, field: &str, ge: i64, le: i64) -> Result<i64, ApiError> {
    let Some(value) = step.get(field) else {
        return Err(validation_error(
            vec![Value::String("body".into()), Value::String(field.into())],
            "Field required",
            "missing",
        ));
    };
    as_integer(value, field).and_then(|n| {
        if n < ge {
            Err(validation_error(
                vec![Value::String("body".into()), Value::String(field.into())],
                &format!("Input should be greater than or equal to {ge}"),
                "greater_than_equal",
            ))
        } else if n > le {
            Err(validation_error(
                vec![Value::String("body".into()), Value::String(field.into())],
                &format!("Input should be less than or equal to {le}"),
                "less_than_equal",
            ))
        } else {
            Ok(n)
        }
    })
}

/// Parse and normalise one browser step into the `model_dump` field order
/// (`name`, `timeout_ms`, `action`, then action-specific fields).
fn parse_browser_step(raw: &Value) -> Result<Map<String, Value>, ApiError> {
    let step = as_object(raw)?;
    let action = step
        .get("action")
        .and_then(Value::as_str)
        .ok_or_else(|| value_error("browser step requires an 'action' field"))?
        .to_string();
    let allowed_extra: &[&str] = match action.as_str() {
        "goto" => &["url"],
        "click" => &["selector"],
        "fill" => &["selector", "value"],
        "assert_text" => &["selector", "text"],
        "assert_visible" => &["selector"],
        "wait" => &["selector", "ms"],
        _ => {
            return Err(value_error(format!(
                "Unknown browser step action '{action}'"
            )))
        }
    };
    for key in step.keys() {
        if !matches!(key.as_str(), "name" | "timeout_ms" | "action")
            && !allowed_extra.contains(&key.as_str())
        {
            return Err(value_error(format!(
                "Extra inputs are not permitted for browser step action '{action}': {key}"
            )));
        }
    }
    let name = req_step_str(step, "name", 1, 80)?;
    let timeout_ms = match step.get("timeout_ms") {
        None | Some(Value::Null) => 10000,
        Some(value) => as_integer(value, "timeout_ms").and_then(|n| {
            if n < 100 {
                Err(validation_error(
                    vec![
                        Value::String("body".into()),
                        Value::String("timeout_ms".into()),
                    ],
                    "Input should be greater than or equal to 100",
                    "greater_than_equal",
                ))
            } else if n > 30000 {
                Err(validation_error(
                    vec![
                        Value::String("body".into()),
                        Value::String("timeout_ms".into()),
                    ],
                    "Input should be less than or equal to 30000",
                    "less_than_equal",
                ))
            } else {
                Ok(n)
            }
        })?,
    };
    let mut out = Map::new();
    out.insert("name".to_string(), Value::String(name));
    out.insert("timeout_ms".to_string(), Value::Number(timeout_ms.into()));
    out.insert("action".to_string(), Value::String(action.clone()));
    match action.as_str() {
        "goto" => {
            out.insert(
                "url".to_string(),
                Value::String(req_step_str(step, "url", 1, 2048)?),
            );
        }
        "click" => {
            out.insert(
                "selector".to_string(),
                Value::String(req_step_str(step, "selector", 1, 500)?),
            );
        }
        "fill" => {
            out.insert(
                "selector".to_string(),
                Value::String(req_step_str(step, "selector", 1, 500)?),
            );
            out.insert(
                "value".to_string(),
                Value::String(req_step_str(step, "value", 0, 4096)?),
            );
        }
        "assert_text" => {
            out.insert(
                "selector".to_string(),
                opt_step_str(step, "selector", 500)?.map_or(Value::Null, Value::String),
            );
            out.insert(
                "text".to_string(),
                Value::String(req_step_str(step, "text", 1, 1000)?),
            );
        }
        "assert_visible" => {
            out.insert(
                "selector".to_string(),
                Value::String(req_step_str(step, "selector", 1, 500)?),
            );
        }
        "wait" => {
            let selector = opt_step_str(step, "selector", 500)?;
            let ms = match step.get("ms") {
                None | Some(Value::Null) => None,
                Some(_value) => Some(req_step_int(step, "ms", 100, 30000)?),
            };
            if (selector.is_none()) == (ms.is_none()) {
                return Err(value_error(
                    "wait steps require exactly one of selector or ms",
                ));
            }
            out.insert(
                "selector".to_string(),
                selector.map_or(Value::Null, Value::String),
            );
            out.insert(
                "ms".to_string(),
                ms.map_or(Value::Null, |n| Value::Number(n.into())),
            );
        }
        _ => unreachable!(),
    }
    Ok(out)
}

fn validate_browser_step_list(
    raw: &Value,
    timeout_ms: i32,
    ssrf: &SsrfConfig,
) -> Result<Vec<Value>, ApiError> {
    let Value::Array(items) = raw else {
        return Err(validation_error(
            body_loc("browser_steps"),
            "Input should be a valid list",
            "list_type",
        ));
    };
    if items.is_empty() {
        return Err(value_error("Browser monitors require at least one step"));
    }
    if items.len() > MAX_BROWSER_STEPS {
        return Err(value_error(format!(
            "Browser monitors support at most {MAX_BROWSER_STEPS} steps"
        )));
    }
    let parsed: Vec<Value> = items
        .iter()
        .map(|step| parse_browser_step(step).map(Value::Object))
        .collect::<Result<Vec<_>, _>>()?;
    if parsed
        .first()
        .and_then(|s| s.get("action").and_then(Value::as_str))
        != Some("goto")
    {
        return Err(value_error("The first browser step must be a goto step"));
    }
    let resolver = SystemResolver;
    for step in &parsed {
        if step.get("action").and_then(Value::as_str) == Some("goto") {
            if let Some(url) = step.get("url").and_then(Value::as_str) {
                validate_http_url(ssrf, &resolver, url).map_err(ssrf_error)?;
            }
        }
        if let Some(step_timeout) = step.get("timeout_ms").and_then(Value::as_i64) {
            if step_timeout > i64::from(timeout_ms) {
                return Err(value_error(
                    "Each browser step timeout_ms must not exceed the monitor's timeout_ms",
                ));
            }
        }
    }
    Ok(parsed)
}

struct MonitorSpec {
    /// `model_dump()`-equivalent export document entry (used for the
    /// stored snapshot payload).
    dump: Map<String, Value>,
    /// `_monitor_values()`-equivalent column values.
    values: Map<String, Value>,
    name: String,
    monitor_type: String,
    udp_payload: Option<String>,
    request_headers: Option<Map<String, Value>>,
}

fn parse_monitor_spec(raw: &Value, ssrf: &SsrfConfig) -> Result<MonitorSpec, ApiError> {
    let obj = as_object(raw)?;
    let name = req_string_len(raw, "name", 1, 120)?;
    let url = req_string_len(raw, "url", 8, 2048)?;
    let method = def_enum(raw, "method", &METHODS, "GET")?;
    let interval_seconds = def_int(raw, "interval_seconds", 60, Some(30), Some(86400))? as i32;
    let timeout_ms = def_int(raw, "timeout_ms", 10000, Some(100), Some(60000))? as i32;
    let expected_status = def_int(raw, "expected_status", 200, Some(100), Some(599))? as i32;
    let keyword = opt_string_len(raw, "keyword", None, Some(255))?;
    let monitor_type = def_enum(raw, "monitor_type", &MONITOR_TYPES, "http")?;
    let mut dns_record_type = def_enum(
        raw,
        "dns_record_type",
        &["A", "AAAA", "CNAME", "MX", "TXT", "NS"],
        DNS_DEFAULT_RECORD_TYPE,
    )?;
    let mut dns_expected_value = opt_string_len(raw, "dns_expected_value", None, Some(255))?;
    let mut grpc_method = opt_string_len(raw, "grpc_method", None, Some(255))?;
    let mut grpc_use_tls = opt_bool(raw, "grpc_use_tls")?;
    let mut udp_payload = opt_string_len(raw, "udp_payload", None, Some(65536))?;
    let mut udp_expected_response = opt_string_len(raw, "udp_expected_response", None, Some(255))?;
    let browser_steps_raw = if field_present(raw, "browser_steps") {
        match obj.get("browser_steps") {
            None | Some(Value::Null) => None,
            Some(value) => Some(value.clone()),
        }
    } else {
        None
    };
    let ssl_expiry_warn_days = match opt_int_range(raw, "ssl_expiry_warn_days", Some(0), Some(365))?
    {
        Some(n) => Some(n as i32),
        None => {
            if field_present(raw, "ssl_expiry_warn_days") {
                None
            } else {
                Some(14)
            }
        }
    };
    let request_headers: Option<Map<String, Value>> = match obj.get("request_headers") {
        None | Some(Value::Null) => None,
        Some(Value::Object(map)) => {
            for (k, v) in map {
                if !v.is_string() {
                    return Err(validation_error(
                        body_loc("request_headers"),
                        &format!("Input should be a valid string for header '{k}'"),
                        "string_type",
                    ));
                }
            }
            Some(map.clone())
        }
        Some(_) => {
            return Err(validation_error(
                body_loc("request_headers"),
                "Input should be a valid dictionary",
                "dict_type",
            ))
        }
    };
    let request_body = match obj.get("request_body") {
        None | Some(Value::Null) => None,
        Some(Value::String(s)) => Some(s.clone()),
        Some(_) => {
            return Err(validation_error(
                body_loc("request_body"),
                "Input should be a valid string",
                "string_type",
            ))
        }
    };
    let json_path_assertion = opt_string_len(raw, "json_path_assertion", None, Some(255))?;
    let degraded_threshold_ms =
        opt_int_range(raw, "degraded_threshold_ms", Some(1), Some(300000))?.map(|n| n as i32);
    let regions = parse_regions_field(raw)?;
    let failure_threshold = def_int(raw, "failure_threshold", 1, Some(1), Some(100))? as i32;
    let tags = parse_tags_field(raw)?;
    let is_active = def_bool(raw, "is_active", true)?;

    if monitor_type == "tcp" && !valid_tcp_target(&url) {
        return Err(value_error(
            "TCP monitors require a host:port target (e.g. db.example.com:5432)",
        ));
    }
    if monitor_type == "dns" {
        if !valid_dns_hostname(&url) {
            return Err(value_error(
                "DNS monitors require a valid hostname (e.g. example.com — no spaces, port or path)",
            ));
        }
        dns_expected_value = dns_expected_value
            .map(|v| v.trim().to_string())
            .filter(|v| !v.is_empty());
    } else {
        dns_record_type = DNS_DEFAULT_RECORD_TYPE.to_string();
        dns_expected_value = None;
    }
    if monitor_type == "grpc" {
        if !valid_host_port(&url) {
            return Err(value_error(
                "gRPC monitors require a host:port target (e.g. api.example.com:443)",
            ));
        }
        if !valid_grpc_method(grpc_method.as_deref()) {
            return Err(value_error(
                "gRPC monitors require a grpc_method in \"Service/Method\" form (e.g. health.v1.Health/Check)",
            ));
        }
        udp_payload = None;
        udp_expected_response = None;
    } else if monitor_type == "udp" {
        if !valid_host_port(&url) {
            return Err(value_error(
                "UDP monitors require a host:port target (e.g. dns.example.com:53)",
            ));
        }
        udp_expected_response = udp_expected_response
            .map(|v| v.trim().to_string())
            .filter(|v| !v.is_empty());
        grpc_method = None;
        grpc_use_tls = None;
    } else {
        grpc_method = None;
        grpc_use_tls = None;
        udp_payload = None;
        udp_expected_response = None;
    }

    let browser_steps: Option<Vec<Value>>;
    if monitor_type == "browser" {
        let Some(raw_steps) = browser_steps_raw else {
            return Err(value_error("Browser monitors require browser_steps"));
        };
        validate_http_url(ssrf, &SystemResolver, &url).map_err(ssrf_error)?;
        browser_steps = Some(validate_browser_step_list(&raw_steps, timeout_ms, ssrf)?);
        if interval_seconds < 60 {
            return Err(value_error(
                "Browser monitors require interval_seconds of at least 60",
            ));
        }
        if regions != vec!["us-east".to_string()] {
            return Err(value_error(
                "Browser monitors run in a single region: [\"us-east\"]",
            ));
        }
    } else {
        browser_steps = None;
    }

    let resolver = SystemResolver;
    match monitor_type.as_str() {
        "http" => validate_http_url(ssrf, &resolver, &url).map_err(ssrf_error)?,
        "tcp" | "grpc" | "udp" => validate_tcp_target(ssrf, &resolver, &url).map_err(ssrf_error)?,
        "dns" => validate_dns_hostname(ssrf, &resolver, &url).map_err(ssrf_error)?,
        _ => {}
    }

    let opt_str = |v: &Option<String>| v.clone().map_or(Value::Null, Value::String);
    let opt_int = |v: Option<i32>| v.map_or(Value::Null, |n| Value::Number(n.into()));
    let mut dump = Map::new();
    dump.insert("name".into(), Value::String(name.clone()));
    dump.insert("url".into(), Value::String(url.clone()));
    dump.insert("method".into(), Value::String(method.clone()));
    dump.insert(
        "interval_seconds".into(),
        Value::Number(interval_seconds.into()),
    );
    dump.insert("timeout_ms".into(), Value::Number(timeout_ms.into()));
    dump.insert(
        "expected_status".into(),
        Value::Number(expected_status.into()),
    );
    dump.insert("keyword".into(), opt_str(&keyword));
    dump.insert("monitor_type".into(), Value::String(monitor_type.clone()));
    dump.insert(
        "dns_record_type".into(),
        Value::String(dns_record_type.clone()),
    );
    dump.insert("dns_expected_value".into(), opt_str(&dns_expected_value));
    dump.insert("grpc_method".into(), opt_str(&grpc_method));
    dump.insert(
        "grpc_use_tls".into(),
        grpc_use_tls.map_or(Value::Null, Value::Bool),
    );
    dump.insert("udp_payload".into(), opt_str(&udp_payload));
    dump.insert(
        "udp_expected_response".into(),
        opt_str(&udp_expected_response),
    );
    dump.insert(
        "browser_steps".into(),
        browser_steps.clone().map_or(Value::Null, Value::Array),
    );
    dump.insert("ssl_expiry_warn_days".into(), opt_int(ssl_expiry_warn_days));
    dump.insert(
        "request_headers".into(),
        request_headers.clone().map_or(Value::Null, Value::Object),
    );
    dump.insert("request_body".into(), opt_str(&request_body));
    dump.insert("json_path_assertion".into(), opt_str(&json_path_assertion));
    dump.insert(
        "degraded_threshold_ms".into(),
        opt_int(degraded_threshold_ms),
    );
    dump.insert(
        "regions".into(),
        Value::Array(regions.iter().cloned().map(Value::String).collect()),
    );
    dump.insert(
        "failure_threshold".into(),
        Value::Number(failure_threshold.into()),
    );
    dump.insert(
        "tags".into(),
        Value::Array(tags.iter().cloned().map(Value::String).collect()),
    );
    dump.insert("is_active".into(), Value::Bool(is_active));

    let mut values = Map::new();
    values.insert("name".into(), Value::String(name.clone()));
    values.insert("url".into(), Value::String(url.clone()));
    values.insert("method".into(), Value::String(method.clone()));
    values.insert(
        "interval_seconds".into(),
        Value::Number(interval_seconds.into()),
    );
    values.insert("timeout_ms".into(), Value::Number(timeout_ms.into()));
    values.insert(
        "expected_status".into(),
        Value::Number(expected_status.into()),
    );
    values.insert("keyword".into(), opt_str(&keyword));
    values.insert("monitor_type".into(), Value::String(monitor_type.clone()));
    values.insert(
        "dns_record_type".into(),
        Value::String(dns_record_type.clone()),
    );
    values.insert("dns_expected_value".into(), opt_str(&dns_expected_value));
    values.insert("grpc_method".into(), opt_str(&grpc_method));
    values.insert(
        "grpc_use_tls".into(),
        grpc_use_tls.map_or(Value::Null, Value::Bool),
    );
    values.insert("udp_payload".into(), opt_str(&udp_payload));
    values.insert(
        "udp_expected_response".into(),
        opt_str(&udp_expected_response),
    );
    values.insert(
        "browser_steps".into(),
        browser_steps.clone().map_or(Value::Null, Value::Array),
    );
    values.insert("ssl_expiry_warn_days".into(), opt_int(ssl_expiry_warn_days));
    values.insert(
        "request_headers_json".into(),
        match &request_headers {
            Some(headers) if !headers.is_empty() => Value::String(
                serde_json::to_string(&Value::Object(headers.clone())).unwrap_or_default(),
            ),
            _ => Value::Null,
        },
    );
    values.insert("request_body".into(), opt_str(&request_body));
    values.insert("json_path_assertion".into(), opt_str(&json_path_assertion));
    values.insert(
        "degraded_threshold_ms".into(),
        opt_int(degraded_threshold_ms),
    );
    values.insert(
        "regions".into(),
        Value::Array(regions.iter().cloned().map(Value::String).collect()),
    );
    values.insert(
        "failure_threshold".into(),
        Value::Number(failure_threshold.into()),
    );
    values.insert(
        "tags".into(),
        Value::Array(tags.iter().cloned().map(Value::String).collect()),
    );
    values.insert("is_active".into(), Value::Bool(is_active));

    Ok(MonitorSpec {
        dump,
        values,
        name,
        monitor_type,
        udp_payload,
        request_headers,
    })
}

struct SloSpec {
    dump: Map<String, Value>,
    monitor: String,
    name: String,
    target_pct: f64,
    window_days: i32,
    burn_rate_threshold: f64,
}

fn parse_slo_spec(raw: &Value) -> Result<SloSpec, ApiError> {
    let monitor = req_string_len(raw, "monitor", 1, 120)?;
    let name = req_string_len(raw, "name", 1, 120)?;
    let target_pct = req_float_range(raw, "target_pct", Some(90.0), None, Some(99.999))?;
    let window_days = def_int(raw, "window_days", 30, Some(1), Some(365))? as i32;
    let burn_rate_threshold = def_float(raw, "burn_rate_threshold", 2.0, Some(1.0), Some(100.0))?;
    let mut dump = Map::new();
    dump.insert("monitor".into(), Value::String(monitor.clone()));
    dump.insert("name".into(), Value::String(name.clone()));
    dump.insert(
        "target_pct".into(),
        serde_json::Number::from_f64(target_pct).map_or(Value::Null, Value::Number),
    );
    dump.insert("window_days".into(), Value::Number(window_days.into()));
    dump.insert(
        "burn_rate_threshold".into(),
        serde_json::Number::from_f64(burn_rate_threshold).map_or(Value::Null, Value::Number),
    );
    Ok(SloSpec {
        dump,
        monitor,
        name,
        target_pct,
        window_days,
        burn_rate_threshold,
    })
}

/// Copy of `mask_fill_values`: every `fill` step's value becomes `"***"`.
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

fn mask_payload_entry(entry: &Map<String, Value>) -> Map<String, Value> {
    let mut masked = entry.clone();
    match masked.get("request_headers") {
        None => {}
        Some(Value::Object(headers)) => {
            masked.insert(
                "request_headers".to_string(),
                Value::Object(mask_header_map(headers)),
            );
        }
        Some(_) => {
            masked.insert(
                "request_headers".to_string(),
                Value::String(REDACTED_VALUE.to_string()),
            );
        }
    }
    masked
}

/// Response-safe copy of a stored import document (issue #117): anything
/// whose shape is not the document `import` writes is masked whole.
fn mask_snapshot_payload(payload_json: &str) -> String {
    if payload_json.is_empty() {
        return payload_json.to_string();
    }
    let Ok(Value::Object(mut document)) = serde_json::from_str::<Value>(payload_json) else {
        return REDACTED_VALUE.to_string();
    };
    let Value::Array(monitors) = document.get("monitors").cloned().unwrap_or(Value::Null) else {
        return REDACTED_VALUE.to_string();
    };
    let mut masked_monitors = Vec::with_capacity(monitors.len());
    for entry in monitors {
        let Value::Object(entry) = entry else {
            return REDACTED_VALUE.to_string();
        };
        masked_monitors.push(Value::Object(mask_payload_entry(&entry)));
    }
    document.insert("monitors".to_string(), Value::Array(masked_monitors));
    serde_json::to_string(&Value::Object(document)).unwrap_or_default()
}

fn monitor_export(
    row: &crate::api::monitors::MonitorRow,
    reveal_secrets: bool,
) -> Map<String, Value> {
    let opt_str = |v: &Option<String>| v.clone().map_or(Value::Null, Value::String);
    let opt_int = |v: Option<i32>| v.map_or(Value::Null, |n| Value::Number(n.into()));
    let headers: Option<Value> = row
        .request_headers_json
        .as_deref()
        .filter(|s| !s.is_empty())
        .and_then(|s| serde_json::from_str::<Value>(s).ok())
        .filter(|v| v.is_object())
        .map(|v| {
            if reveal_secrets {
                v
            } else if let Value::Object(map) = v {
                Value::Object(mask_header_map(&map))
            } else {
                v
            }
        });
    let udp_payload = if !reveal_secrets && row.udp_payload.is_some() {
        Some(REDACTED_VALUE.to_string())
    } else {
        row.udp_payload.clone()
    };
    let browser_steps = parse_browser_steps(row.browser_steps_json.as_deref()).map(|steps| {
        if !reveal_secrets && matches!(&steps, Value::Array(items) if !items.is_empty()) {
            mask_fill_values(&steps)
        } else {
            steps
        }
    });
    let mut out = Map::new();
    out.insert("name".into(), Value::String(row.name.clone()));
    out.insert("url".into(), Value::String(row.url.clone()));
    out.insert("method".into(), Value::String(row.method.clone()));
    out.insert(
        "interval_seconds".into(),
        Value::Number(row.interval_seconds.into()),
    );
    out.insert("timeout_ms".into(), Value::Number(row.timeout_ms.into()));
    out.insert(
        "expected_status".into(),
        Value::Number(row.expected_status.into()),
    );
    out.insert("keyword".into(), opt_str(&row.keyword));
    out.insert(
        "monitor_type".into(),
        Value::String(row.monitor_type.clone()),
    );
    out.insert(
        "dns_record_type".into(),
        Value::String(row.dns_record_type.clone()),
    );
    out.insert(
        "dns_expected_value".into(),
        opt_str(&row.dns_expected_value),
    );
    out.insert("grpc_method".into(), opt_str(&row.grpc_method));
    out.insert(
        "grpc_use_tls".into(),
        row.grpc_use_tls.map_or(Value::Null, Value::Bool),
    );
    out.insert("udp_payload".into(), opt_str(&udp_payload));
    out.insert(
        "udp_expected_response".into(),
        opt_str(&row.udp_expected_response),
    );
    out.insert("browser_steps".into(), browser_steps.unwrap_or(Value::Null));
    out.insert(
        "ssl_expiry_warn_days".into(),
        opt_int(row.ssl_expiry_warn_days),
    );
    out.insert("request_headers".into(), headers.unwrap_or(Value::Null));
    out.insert("request_body".into(), opt_str(&row.request_body));
    out.insert(
        "json_path_assertion".into(),
        opt_str(&row.json_path_assertion),
    );
    out.insert(
        "degraded_threshold_ms".into(),
        opt_int(row.degraded_threshold_ms),
    );
    out.insert(
        "regions".into(),
        Value::Array(
            parse_regions(row.regions_json.as_deref())
                .into_iter()
                .map(Value::String)
                .collect(),
        ),
    );
    out.insert(
        "failure_threshold".into(),
        Value::Number(row.failure_threshold.into()),
    );
    out.insert(
        "tags".into(),
        Value::Array(
            parse_tags(row.tags.as_deref())
                .into_iter()
                .map(Value::String)
                .collect(),
        ),
    );
    out.insert("is_active".into(), Value::Bool(row.is_active));
    out
}

#[utoipa::path(
    get,
    path = "/api/v1/config/export",
    operation_id = "export_config",
    responses(
        (status = 200, description = "Config export document", body = Value),
        (status = 401, description = "Unauthenticated"),
    ),
    security(("BearerAuth" = [])),
)]
pub async fn export_config(
    State(state): State<Arc<AppState>>,
    membership_ext: CurrentMembership,
) -> Result<Json<Value>, ApiError> {
    let pool = state.require_pool()?;
    let reveal = reveal_for(&membership_ext);
    let membership = &membership_ext.membership;
    let rows: Vec<crate::api::monitors::MonitorRow> = sqlx::query_as::<_, _>(sqlx::AssertSqlSafe(
        format!("SELECT {MONITOR_COLUMNS} FROM monitors WHERE org_id = $1 ORDER BY id"),
    ))
    .bind(membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let slo_rows: Vec<SloExportRow> = sqlx::query_as(
        "SELECT m.name, s.id, s.org_id, s.monitor_id, s.name, s.target_pct, \
         s.window_days, s.burn_rate_threshold FROM slo_targets s \
         LEFT JOIN monitors m ON m.id = s.monitor_id \
         WHERE s.org_id = $1 ORDER BY s.id",
    )
    .bind(membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let mut slos = Vec::new();
    for slo in slo_rows {
        let Some(monitor_name) = slo.monitor_name else {
            continue;
        };
        let mut entry = Map::new();
        entry.insert("monitor".into(), Value::String(monitor_name));
        entry.insert("name".into(), Value::String(slo.name));
        entry.insert(
            "target_pct".into(),
            serde_json::Number::from_f64(slo.target_pct).map_or(Value::Null, Value::Number),
        );
        entry.insert("window_days".into(), Value::Number(slo.window_days.into()));
        entry.insert(
            "burn_rate_threshold".into(),
            serde_json::Number::from_f64(slo.burn_rate_threshold)
                .map_or(Value::Null, Value::Number),
        );
        slos.push(Value::Object(entry));
    }
    let mut out = Map::new();
    out.insert("version".into(), Value::Number(EXPORT_VERSION.into()));
    out.insert("exported_at".into(), Value::String(Utc::now().to_rfc3339()));
    out.insert(
        "monitors".into(),
        Value::Array(
            rows.iter()
                .map(|r| Value::Object(monitor_export(r, reveal)))
                .collect(),
        ),
    );
    out.insert("slos".into(), Value::Array(slos));
    Ok(Json(Value::Object(out)))
}

fn str_f(values: &Map<String, Value>, key: &str) -> String {
    values
        .get(key)
        .and_then(Value::as_str)
        .unwrap_or_default()
        .to_string()
}

fn opt_str_f(values: &Map<String, Value>, key: &str) -> Option<String> {
    values.get(key).and_then(Value::as_str).map(str::to_string)
}

fn i32_f(values: &Map<String, Value>, key: &str) -> i32 {
    values.get(key).and_then(Value::as_i64).unwrap_or_default() as i32
}

fn opt_i32_f(values: &Map<String, Value>, key: &str) -> Option<i32> {
    values.get(key).and_then(Value::as_i64).map(|n| n as i32)
}

fn bool_f(values: &Map<String, Value>, key: &str) -> bool {
    values.get(key).and_then(Value::as_bool).unwrap_or(false)
}

fn opt_bool_f(values: &Map<String, Value>, key: &str) -> Option<bool> {
    values.get(key).and_then(Value::as_bool)
}

fn json_f(values: &Map<String, Value>, key: &str) -> Option<String> {
    match values.get(key) {
        Some(Value::Array(_)) => serde_json::to_string(values.get(key).unwrap()).ok(),
        _ => None,
    }
}

fn values_to_monitor_row(
    org_id: i32,
    values: &Map<String, Value>,
) -> crate::api::monitors::MonitorRow {
    crate::api::monitors::MonitorRow {
        id: -1,
        org_id,
        name: str_f(values, "name"),
        url: str_f(values, "url"),
        method: str_f(values, "method"),
        interval_seconds: i32_f(values, "interval_seconds"),
        timeout_ms: i32_f(values, "timeout_ms"),
        expected_status: i32_f(values, "expected_status"),
        keyword: opt_str_f(values, "keyword"),
        request_headers_json: opt_str_f(values, "request_headers_json"),
        request_body: opt_str_f(values, "request_body"),
        json_path_assertion: opt_str_f(values, "json_path_assertion"),
        degraded_threshold_ms: opt_i32_f(values, "degraded_threshold_ms"),
        monitor_type: str_f(values, "monitor_type"),
        dns_record_type: str_f(values, "dns_record_type"),
        dns_expected_value: opt_str_f(values, "dns_expected_value"),
        grpc_method: opt_str_f(values, "grpc_method"),
        grpc_use_tls: opt_bool_f(values, "grpc_use_tls"),
        udp_payload: opt_str_f(values, "udp_payload"),
        udp_expected_response: opt_str_f(values, "udp_expected_response"),
        browser_steps_json: json_f(values, "browser_steps"),
        ssl_expiry_warn_days: opt_i32_f(values, "ssl_expiry_warn_days"),
        escalation_policy_id: None,
        probe_agent_id: None,
        regions_json: json_f(values, "regions"),
        failure_threshold: i32_f(values, "failure_threshold"),
        group_id: None,
        tags: json_f(values, "tags"),
        is_active: bool_f(values, "is_active"),
        last_status: None,
        last_latency_ms: None,
        last_checked_at: None,
        created_at: Utc::now(),
    }
}

async fn insert_monitor_row(
    executor: &mut sqlx::PgConnection,
    org_id: i32,
    values: &Map<String, Value>,
) -> Result<crate::api::monitors::MonitorRow, ApiError> {
    sqlx::query_as::<_, crate::api::monitors::MonitorRow>(sqlx::AssertSqlSafe(format!(
        "INSERT INTO monitors (org_id, name, url, method, interval_seconds, \
         timeout_ms, expected_status, keyword, request_headers_json, request_body, \
         json_path_assertion, degraded_threshold_ms, monitor_type, dns_record_type, \
         dns_expected_value, grpc_method, grpc_use_tls, udp_payload, \
         udp_expected_response, browser_steps_json, ssl_expiry_warn_days, \
         regions_json, failure_threshold, tags, is_active) \
         VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, \
         $16, $17, $18, $19, $20, $21, $22, $23, $24, $25) RETURNING {MONITOR_COLUMNS}"
    )))
    .bind(org_id)
    .bind(str_f(values, "name"))
    .bind(str_f(values, "url"))
    .bind(str_f(values, "method"))
    .bind(i32_f(values, "interval_seconds"))
    .bind(i32_f(values, "timeout_ms"))
    .bind(i32_f(values, "expected_status"))
    .bind(opt_str_f(values, "keyword"))
    .bind(opt_str_f(values, "request_headers_json"))
    .bind(opt_str_f(values, "request_body"))
    .bind(opt_str_f(values, "json_path_assertion"))
    .bind(opt_i32_f(values, "degraded_threshold_ms"))
    .bind(str_f(values, "monitor_type"))
    .bind(str_f(values, "dns_record_type"))
    .bind(opt_str_f(values, "dns_expected_value"))
    .bind(opt_str_f(values, "grpc_method"))
    .bind(opt_bool_f(values, "grpc_use_tls"))
    .bind(opt_str_f(values, "udp_payload"))
    .bind(opt_str_f(values, "udp_expected_response"))
    .bind(json_f(values, "browser_steps"))
    .bind(opt_i32_f(values, "ssl_expiry_warn_days"))
    .bind(json_f(values, "regions"))
    .bind(i32_f(values, "failure_threshold"))
    .bind(json_f(values, "tags"))
    .bind(bool_f(values, "is_active"))
    .fetch_one(executor)
    .await
    .map_err(|err| {
        eprintln!("DEBUG insert_monitor_row failed: {err}");
        ApiError::Internal
    })
}

async fn update_monitor_row(
    executor: &mut sqlx::PgConnection,
    org_id: i32,
    monitor_id: i32,
    values: &Map<String, Value>,
) -> Result<(), ApiError> {
    sqlx::query(
        "UPDATE monitors SET name = $1, url = $2, method = $3, \
         interval_seconds = $4, timeout_ms = $5, expected_status = $6, \
         keyword = $7, request_headers_json = $8, request_body = $9, \
         json_path_assertion = $10, degraded_threshold_ms = $11, \
         monitor_type = $12, dns_record_type = $13, dns_expected_value = $14, \
         grpc_method = $15, grpc_use_tls = $16, udp_payload = $17, \
         udp_expected_response = $18, browser_steps_json = $19, \
         ssl_expiry_warn_days = $20, regions_json = $21, \
         failure_threshold = $22, tags = $23, is_active = $24 \
         WHERE org_id = $25 AND id = $26",
    )
    .bind(str_f(values, "name"))
    .bind(str_f(values, "url"))
    .bind(str_f(values, "method"))
    .bind(i32_f(values, "interval_seconds"))
    .bind(i32_f(values, "timeout_ms"))
    .bind(i32_f(values, "expected_status"))
    .bind(opt_str_f(values, "keyword"))
    .bind(opt_str_f(values, "request_headers_json"))
    .bind(opt_str_f(values, "request_body"))
    .bind(opt_str_f(values, "json_path_assertion"))
    .bind(opt_i32_f(values, "degraded_threshold_ms"))
    .bind(str_f(values, "monitor_type"))
    .bind(str_f(values, "dns_record_type"))
    .bind(opt_str_f(values, "dns_expected_value"))
    .bind(opt_str_f(values, "grpc_method"))
    .bind(opt_bool_f(values, "grpc_use_tls"))
    .bind(opt_str_f(values, "udp_payload"))
    .bind(opt_str_f(values, "udp_expected_response"))
    .bind(json_f(values, "browser_steps"))
    .bind(opt_i32_f(values, "ssl_expiry_warn_days"))
    .bind(json_f(values, "regions"))
    .bind(i32_f(values, "failure_threshold"))
    .bind(json_f(values, "tags"))
    .bind(bool_f(values, "is_active"))
    .bind(org_id)
    .bind(monitor_id)
    .execute(executor)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(())
}

fn import_item(kind: &str, name: &str, action: &str, detail: Option<String>) -> Value {
    let mut item = Map::new();
    item.insert("kind".into(), Value::String(kind.into()));
    item.insert("name".into(), Value::String(name.into()));
    item.insert("action".into(), Value::String(action.into()));
    item.insert("detail".into(), detail.map_or(Value::Null, Value::String));
    Value::Object(item)
}

fn masked_fill_detail() -> String {
    "Browser step fill value(s) are masked in this document and no stored value exists to preserve them — re-import with the real values".to_string()
}

fn parse_body_array(body: &Value, field: &str) -> Result<Vec<Value>, ApiError> {
    match body.get(field) {
        None => Ok(Vec::new()),
        Some(Value::Array(items)) => Ok(items.clone()),
        Some(Value::Null) => Err(validation_error(
            body_loc(field),
            &format!("{field} cannot be null"),
            "value_error",
        )),
        Some(_) => Err(validation_error(
            body_loc(field),
            "Input should be a valid list",
            "list_type",
        )),
    }
}

#[utoipa::path(
    post,
    path = "/api/v1/config/import",
    operation_id = "import_config",
    request_body(content = Value, content_type = "application/json"),
    responses(
        (status = 200, description = "Import plan / result", body = Value),
        (status = 401, description = "Unauthenticated"),
        (status = 403, description = "Writer role required"),
    ),
    security(("BearerAuth" = [])),
)]
pub async fn import_config(
    State(state): State<Arc<AppState>>,
    membership_ext: CurrentMembership,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    body: axum::body::Bytes,
) -> Result<Json<Value>, ApiError> {
    require_writer(&membership_ext).await?;
    let membership = &membership_ext.membership;
    let org_id = membership.org_id;
    let body = parse_json_body(&body)?;
    let name = req_string_len(&body, "name", 1, 120)?;
    let dry_run = def_bool(&body, "dry_run", true)?;
    let monitor_specs: Vec<MonitorSpec> = parse_body_array(&body, "monitors")?
        .iter()
        .map(|raw| parse_monitor_spec(raw, &state.config.ssrf))
        .collect::<Result<Vec<_>, _>>()?;
    let slo_specs: Vec<SloSpec> = parse_body_array(&body, "slos")?
        .iter()
        .map(parse_slo_spec)
        .collect::<Result<Vec<_>, _>>()?;

    let pool = state.require_pool()?;
    let org = fetch_org(&state, org_id).await?;
    let max_monitors = org.max_monitors;
    let browser_cap = browser_cap_for_plan(&org.plan);

    // Always run the plan inside a transaction so a real apply commits
    // atomically; a dry run rolls back at the end instead of committing.
    let mut tx = begin(pool).await?;
    if !dry_run {
        lock_org_row(&mut tx, org_id).await?;
    }
    let monitor_rows: Vec<crate::api::monitors::MonitorRow> =
        sqlx::query_as::<_, _>(sqlx::AssertSqlSafe(format!(
            "SELECT {MONITOR_COLUMNS} FROM monitors WHERE org_id = $1"
        )))
        .bind(org_id)
        .fetch_all(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    let slo_rows: Vec<SloRow> = sqlx::query_as(
        "SELECT id, org_id, monitor_id, name, target_pct, window_days, \
         burn_rate_threshold FROM slo_targets WHERE org_id = $1",
    )
    .bind(org_id)
    .fetch_all(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;

    let mut monitor_name_counts: HashMap<String, i32> = HashMap::new();
    for row in &monitor_rows {
        *monitor_name_counts.entry(row.name.clone()).or_default() += 1;
    }
    let ambiguous_monitor_names: HashSet<String> = monitor_name_counts
        .iter()
        .filter(|(_, count)| **count > 1)
        .map(|(name, _)| name.clone())
        .collect();
    let mut existing: HashMap<String, crate::api::monitors::MonitorRow> = monitor_rows
        .iter()
        .filter(|row| !ambiguous_monitor_names.contains(&row.name))
        .map(|row| (row.name.clone(), row.clone()))
        .collect();
    let mut slo_key_counts: HashMap<(i32, String), i32> = HashMap::new();
    for row in &slo_rows {
        *slo_key_counts
            .entry((row.monitor_id, row.name.clone()))
            .or_default() += 1;
    }
    let ambiguous_slo_keys: HashSet<(i32, String)> = slo_key_counts
        .iter()
        .filter(|(_, count)| **count > 1)
        .map(|(key, _)| key.clone())
        .collect();
    let slo_by_key: HashMap<(i32, String), SloRow> = slo_rows
        .iter()
        .filter(|row| !ambiguous_slo_keys.contains(&(row.monitor_id, row.name.clone())))
        .map(|row| ((row.monitor_id, row.name.clone()), row.clone()))
        .collect();

    let mut items: Vec<Value> = Vec::new();
    let mut monitors_created = 0i64;
    let mut monitors_updated = 0i64;
    let mut slos_created = 0i64;
    let mut slos_updated = 0i64;
    let mut projected = monitor_rows.len() as i64;
    let mut projected_browser = monitor_rows
        .iter()
        .filter(|r| r.monitor_type == "browser")
        .count() as i64;
    let actor = actor_id(&membership_ext.principal);
    let ip = audit_ip(&headers, peer, &state);

    for spec in &monitor_specs {
        let mut values = spec.values.clone();
        if ambiguous_monitor_names.contains(&spec.name) {
            items.push(import_item(
                "monitor",
                &spec.name,
                "error",
                Some(
                    "Multiple existing monitors share this name — rename or delete the duplicates before importing"
                        .to_string(),
                ),
            ));
            continue;
        }
        let stored = existing.get(&spec.name).cloned();
        let stored_headers = stored
            .as_ref()
            .and_then(|row| stored_header_values(row.request_headers_json.as_deref()));
        let stored_steps = stored
            .as_ref()
            .and_then(|row| parse_browser_steps(row.browser_steps_json.as_deref()));
        let (withheld_keys, udp_withheld, browser_withheld) = guard_withheld_credentials(
            &mut values,
            spec.request_headers.as_ref(),
            spec.udp_payload.as_deref(),
            stored_headers.as_ref(),
            stored_steps.as_ref(),
        );
        if let Some(mut row) = stored {
            if matches!(
                spec.monitor_type.as_str(),
                "dns" | "grpc" | "udp" | "browser"
            ) && row.probe_agent_id.is_some()
            {
                items.push(import_item(
                    "monitor",
                    &spec.name,
                    "error",
                    Some(format!(
                        "{} monitors cannot be assigned to a probe agent (only http/tcp monitors can in V16)",
                        spec.monitor_type.to_uppercase()
                    )),
                ));
                continue;
            }
            if spec.monitor_type == "browser"
                && row.monitor_type != "browser"
                && projected_browser >= i64::from(browser_cap)
            {
                items.push(import_item(
                    "monitor",
                    &spec.name,
                    "error",
                    Some(format!(
                        "Browser monitor limit reached for plan (max {browser_cap}). Upgrade your plan to add more."
                    )),
                ));
                continue;
            }
            if browser_withheld {
                items.push(import_item(
                    "monitor",
                    &spec.name,
                    "error",
                    Some(masked_fill_detail()),
                ));
                continue;
            }
            if spec.monitor_type == "browser" && row.monitor_type != "browser" {
                projected_browser += 1;
            }
            let changed = monitor_changed(&row, &values);
            if changed {
                if !dry_run {
                    let before = monitor_snapshot(&row);
                    apply_values(&mut row, &values);
                    let after = monitor_snapshot(&row);
                    let revised = changed_fields(&before, &after);
                    if !revised.is_empty() {
                        record_revision(
                            &mut tx,
                            org_id,
                            row.id,
                            &after,
                            actor,
                            &update_change_summary(&revised),
                        )
                        .await
                        .map_err(|err| match err {
                            RevisionInsertError::UniqueViolation => {
                                ApiError::conflict(REVISION_CONFLICT_DETAIL)
                            }
                            RevisionInsertError::Internal => ApiError::Internal,
                        })?;
                    }
                    update_monitor_row(&mut tx, org_id, row.id, &values).await?;
                }
                monitors_updated += 1;
                existing.insert(row.name.clone(), row);
                items.push(import_item(
                    "monitor",
                    &spec.name,
                    "update",
                    withheld_detail(&withheld_keys, true, udp_withheld, browser_withheld),
                ));
            } else {
                items.push(import_item(
                    "monitor",
                    &spec.name,
                    "unchanged",
                    withheld_detail(&withheld_keys, true, udp_withheld, browser_withheld),
                ));
            }
            continue;
        }
        // Create path.
        if projected >= i64::from(max_monitors) {
            items.push(import_item(
                "monitor",
                &spec.name,
                "error",
                Some(format!("Plan monitor limit reached (max {max_monitors})")),
            ));
            continue;
        }
        if spec.monitor_type == "browser" && projected_browser >= i64::from(browser_cap) {
            items.push(import_item(
                "monitor",
                &spec.name,
                "error",
                Some(format!(
                    "Browser monitor limit reached for plan (max {browser_cap}). Upgrade your plan to add more."
                )),
            ));
            continue;
        }
        if browser_withheld {
            items.push(import_item(
                "monitor",
                &spec.name,
                "error",
                Some(masked_fill_detail()),
            ));
            continue;
        }
        projected += 1;
        if spec.monitor_type == "browser" {
            projected_browser += 1;
        }
        let new_row = if dry_run {
            values_to_monitor_row(org_id, &values)
        } else {
            let inserted = insert_monitor_row(&mut tx, org_id, &values).await?;
            let snapshot = monitor_snapshot(&inserted);
            record_revision(
                &mut tx,
                org_id,
                inserted.id,
                &snapshot,
                actor,
                "Initial configuration",
            )
            .await
            .map_err(|err| match err {
                RevisionInsertError::UniqueViolation => {
                    ApiError::conflict(REVISION_CONFLICT_DETAIL)
                }
                RevisionInsertError::Internal => ApiError::Internal,
            })?;
            inserted
        };
        existing.insert(spec.name.clone(), new_row);
        monitors_created += 1;
        items.push(import_item(
            "monitor",
            &spec.name,
            "create",
            withheld_detail(&withheld_keys, false, udp_withheld, browser_withheld),
        ));
    }

    if !dry_run && monitors_created > 0 {
        // Issue #78 safety net: re-read the org's monitor count now that
        // the creates are staged and abort atomically past the plan limit.
        let staged: i64 = sqlx::query_scalar("SELECT COUNT(*) FROM monitors WHERE org_id = $1")
            .bind(org_id)
            .fetch_one(&mut *tx)
            .await
            .map_err(|err| {
                eprintln!("DEBUG count safety-net failed: {err}");
                ApiError::Internal
            })?;
        if staged > i64::from(max_monitors) {
            let _ = tx.rollback().await;
            return Err(ApiError::bad_request(format!(
                "Plan monitor limit reached (max {max_monitors})"
            )));
        }
    }

    let mut pending_slos: HashMap<(String, String), PendingSlo> = HashMap::new();
    for spec in &slo_specs {
        if ambiguous_monitor_names.contains(&spec.monitor) {
            items.push(import_item(
                "slo",
                &spec.name,
                "error",
                Some(format!(
                    "Multiple existing monitors share the name '{}' — rename or delete the duplicates before importing",
                    spec.monitor
                )),
            ));
            continue;
        }
        let Some(monitor) = existing.get(&spec.monitor).cloned() else {
            items.push(import_item(
                "slo",
                &spec.name,
                "error",
                Some(format!("Monitor '{}' not found", spec.monitor)),
            ));
            continue;
        };
        let new_values = (spec.target_pct, spec.window_days, spec.burn_rate_threshold);
        if ambiguous_slo_keys.contains(&(monitor.id, spec.name.clone())) {
            items.push(import_item(
                "slo",
                &spec.name,
                "error",
                Some(
                    "Multiple SLOs with this name already exist on this monitor — rename or delete the duplicates before importing"
                        .to_string(),
                ),
            ));
            continue;
        }
        let key = (spec.monitor.clone(), spec.name.clone());
        let (current_values, existing_slo) =
            if let Some((queued_values, queued_row)) = pending_slos.get(&key) {
                (Some(*queued_values), queued_row.clone())
            } else {
                let row = slo_by_key.get(&(monitor.id, spec.name.clone())).cloned();
                let values = row
                    .as_ref()
                    .map(|r| (r.target_pct, r.window_days, r.burn_rate_threshold));
                (values, row)
            };
        match current_values {
            None => {
                slos_created += 1;
                let row = if dry_run {
                    None
                } else {
                    Some(
                        sqlx::query_as::<_, SloRow>(
                            "INSERT INTO slo_targets (org_id, monitor_id, name, target_pct, \
                             window_days, burn_rate_threshold) VALUES ($1, $2, $3, $4, $5, $6) \
                             RETURNING id, org_id, monitor_id, name, target_pct, window_days, burn_rate_threshold",
                        )
                        .bind(org_id)
                        .bind(monitor.id)
                        .bind(&spec.name)
                        .bind(spec.target_pct)
                        .bind(spec.window_days)
                        .bind(spec.burn_rate_threshold)
                        .fetch_one(&mut *tx)
                        .await
                        .map_err(|err| {
                            eprintln!("DEBUG slo insert failed: {err}");
                            ApiError::Internal
                        })?,
                    )
                };
                pending_slos.insert(key, (new_values, row));
                items.push(import_item("slo", &spec.name, "create", None));
            }
            Some(current) if current != new_values => {
                slos_updated += 1;
                let row = existing_slo.clone();
                if let Some(row) = &row {
                    if !dry_run {
                        sqlx::query(
                            "UPDATE slo_targets SET target_pct = $1, window_days = $2, \
                             burn_rate_threshold = $3 WHERE org_id = $4 AND id = $5",
                        )
                        .bind(spec.target_pct)
                        .bind(spec.window_days)
                        .bind(spec.burn_rate_threshold)
                        .bind(org_id)
                        .bind(row.id)
                        .execute(&mut *tx)
                        .await
                        .map_err(|_| ApiError::Internal)?;
                    }
                }
                pending_slos.insert(key, (new_values, row));
                items.push(import_item("slo", &spec.name, "update", None));
            }
            _ => {
                pending_slos.insert(key, (new_values, existing_slo));
                items.push(import_item("slo", &spec.name, "unchanged", None));
            }
        }
    }

    let mut snapshot_id: Option<i32> = None;
    if !dry_run {
        let payload = json!({
            "version": EXPORT_VERSION,
            "monitors": monitor_specs.iter().map(|s| Value::Object(s.dump.clone())).collect::<Vec<_>>(),
            "slos": slo_specs.iter().map(|s| Value::Object(s.dump.clone())).collect::<Vec<_>>(),
        });
        let inserted_id: i32 = sqlx::query_scalar(
            "INSERT INTO config_snapshots (org_id, name, format, payload_json, \
             monitors_count, slos_count, created_by_id) \
             VALUES ($1, $2, 'json', $3, $4, $5, $6) RETURNING id",
        )
        .bind(org_id)
        .bind(&name)
        .bind(serde_json::to_string(&payload).unwrap_or_default())
        .bind(monitor_specs.len() as i32)
        .bind(slo_specs.len() as i32)
        .bind(actor)
        .fetch_one(&mut *tx)
        .await
        .map_err(|err| {
            eprintln!("DEBUG snapshot insert failed: {err}");
            ApiError::Internal
        })?;
        snapshot_id = Some(inserted_id);
        record_audit(
            &mut *tx,
            org_id,
            "config.import",
            "config_snapshot",
            Some(&inserted_id.to_string()),
            actor,
            Some(&json!({
                "name": name,
                "monitors": monitor_specs.len(),
                "slos": slo_specs.len(),
                "created": monitors_created + slos_created,
                "updated": monitors_updated + slos_updated,
                "errors": items.iter().filter(|i| i.get("action").and_then(Value::as_str) == Some("error")).count(),
            })),
            ip.as_deref(),
        )
        .await
        .map_err(|err| {
            eprintln!("DEBUG import record_audit failed: {err:?}");
            err
        })?;
        if let Err(err) = tx.commit().await {
            eprintln!("DEBUG import commit failed: {err}");
            if is_unique_violation(&err) {
                return Err(ApiError::conflict(REVISION_CONFLICT_DETAIL));
            }
            return Err(ApiError::Internal);
        }
    } else {
        let _ = tx.rollback().await;
    }

    let mut out = Map::new();
    out.insert("dry_run".into(), Value::Bool(dry_run));
    out.insert(
        "snapshot_id".into(),
        snapshot_id.map_or(Value::Null, |n| Value::Number(n.into())),
    );
    out.insert(
        "monitors_created".into(),
        Value::Number(monitors_created.into()),
    );
    out.insert(
        "monitors_updated".into(),
        Value::Number(monitors_updated.into()),
    );
    out.insert("slos_created".into(), Value::Number(slos_created.into()));
    out.insert("slos_updated".into(), Value::Number(slos_updated.into()));
    out.insert("items".into(), Value::Array(items));
    Ok(Json(Value::Object(out)))
}

#[utoipa::path(
    get,
    path = "/api/v1/config/snapshots",
    operation_id = "list_config_snapshots",
    responses(
        (status = 200, description = "Config snapshots", body = Value),
        (status = 401, description = "Unauthenticated"),
    ),
    security(("BearerAuth" = [])),
)]
pub async fn list_config_snapshots(
    State(state): State<Arc<AppState>>,
    membership_ext: CurrentMembership,
    Query(params): Query<HashMap<String, String>>,
) -> Result<Json<Value>, ApiError> {
    let pool = state.require_pool()?;
    let org_id = membership_ext.membership.org_id;
    let limit = query_int(&params, "limit", 50, 1, 200)?;
    let offset = query_int(&params, "offset", 0, 0, i32::MAX)?;
    let total: i64 = sqlx::query_scalar("SELECT COUNT(*) FROM config_snapshots WHERE org_id = $1")
        .bind(org_id)
        .fetch_one(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
    let rows: Vec<ConfigSnapshotRead> = sqlx::query_as::<_, _>(sqlx::AssertSqlSafe(format!(
        "SELECT {SNAPSHOT_COLUMNS} FROM config_snapshots WHERE org_id = $1 \
         ORDER BY created_at DESC, id DESC LIMIT $2 OFFSET $3"
    )))
    .bind(org_id)
    .bind(limit)
    .bind(offset)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let reveal = reveal_for(&membership_ext);
    let mut items = Vec::with_capacity(rows.len());
    for mut row in rows {
        if !reveal {
            row.payload_json = mask_snapshot_payload(&row.payload_json);
        }
        items.push(serde_json::to_value(&row).unwrap_or(Value::Null));
    }
    let mut out = Map::new();
    out.insert("items".into(), Value::Array(items));
    out.insert("total".into(), Value::Number(total.into()));
    out.insert("limit".into(), Value::Number(limit.into()));
    out.insert("offset".into(), Value::Number(offset.into()));
    Ok(Json(Value::Object(out)))
}
