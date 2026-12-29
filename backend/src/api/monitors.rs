//! Monitor CRUD, bulk actions, check-now, history, stats and metrics,
//! ported from `backend/app/api/v1/monitors.py`.
//!
//! Manual monitor writes are deprecated (R0/R1): session-authenticated
//! POST/PATCH/DELETE on `/api/v1/monitors` and POST `/api/v1/monitors/bulk`
//! return 410 (`monitors_deprecated`). The gate is principal-aware: API-key
//! (machine, write-scoped) callers stay live — Terraform drives the same
//! endpoints with an API key — and copilot confirm uses the shared
//! `*_in_tx` cores directly, bypassing the HTTP gate. Reads, `check-now`,
//! history, stats and metrics are unchanged. R2/R3 (handler removal,
//! table drop) stay deferred until the replacement surfaces land.
//!
//! Parity notes (Phase 3a):
//! - Every query is org-scoped by the caller's `org_id` (no IDOR); write
//!   endpoints require the writer roles (`owner`/`admin`).
//! - Reads mask credential fields (`request_headers_json`, `udp_payload`,
//!   browser fill values) for everyone except human writers, per field on
//!   write responses (issue #227). A masked value round-tripped in a PATCH
//!   means "no change supplied" (#380 / V17) and is never persisted.
//! - Save-time SSRF validation uses the Rust port of `app/core/ssrf.py`
//!   (`validate_http_url` / `validate_tcp_target` / `validate_dns_hostname`),
//!   re-validated against the *effective* row on PATCH, with agent-assigned
//!   monitors exempt (V16.4).
//! - Revision recording (`record_revision`) files version 1 on create and
//!   one revision per effective PATCH; see `crate::api::monitor_revisions`.
//! - `check_now` persists per-region results and returns the worst-region
//!   aggregate (issue #192); incident/alert/webhook/remediation side
//!   effects stay worker-side in Phase 3a.

use std::collections::{HashMap, HashSet};
use std::net::{IpAddr, SocketAddr, TcpStream, ToSocketAddrs, UdpSocket};
use std::sync::Arc;
use std::time::{Duration, Instant};

use axum::{
    body::Bytes,
    extract::{ConnectInfo, Path, Query, State},
    http::{HeaderMap, StatusCode},
    Json,
};
use chrono::{DateTime, Utc};
use serde::Serialize;
use serde_json::{json, Map, Value};
use sqlx::{Executor, FromRow, PgPool, Postgres, QueryBuilder, Transaction};
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, is_unique_violation, request_client_ip};
use crate::api::deps::{
    fetch_org, require_role, CurrentMembership, MembershipInfo, OrgRow, Principal,
};
use crate::api::validation::{
    as_integer, as_object, opt_string, parse_json_body, req_string, req_string_len,
    validation_error,
};
use crate::core::redact::{
    can_reveal_credentials, is_redacted, redact_headers_json, REDACTED_VALUE,
};
use crate::core::ssrf::{
    assess_dns_resolution, pin_http_url, validate_dns_hostname, validate_http_url,
    validate_tcp_target, validated_tcp_ip, SsrfBlocked, SsrfConfig, SystemResolver,
};
use crate::error::ApiError;
use crate::state::AppState;

const WRITER_ROLES: [&str; 2] = ["owner", "admin"];
pub(crate) const METHODS: [&str; 6] = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"];
pub(crate) const MONITOR_TYPES: [&str; 6] = ["http", "tcp", "dns", "grpc", "udp", "browser"];
pub(crate) const DNS_RECORD_TYPES: [&str; 6] = ["A", "AAAA", "CNAME", "MX", "TXT", "NS"];
pub(crate) const VALID_REGIONS: [&str; 3] = ["us-east", "eu-west", "ap-south"];
pub(crate) const DNS_DEFAULT_RECORD_TYPE: &str = "A";
pub(crate) const UDP_PAYLOAD_MASK: &str = "***";
pub(crate) const FILL_VALUE_MASK: &str = "***";
pub(crate) const MAX_BROWSER_STEPS: usize = 10;
pub(crate) const CREDENTIAL_FIELDS: [&str; 3] =
    ["request_headers_json", "udp_payload", "browser_steps"];
pub(crate) const NAME_TAKEN_DETAIL: &str =
    "A monitor with this name already exists in your organization";
pub(crate) const MONITOR_NOT_FOUND: &str = "Monitor not found";

fn body_loc(field: &str) -> Vec<Value> {
    vec![json!("body"), json!(field)]
}

pub(crate) fn query_loc(field: &str) -> Vec<Value> {
    vec![json!("query"), json!(field)]
}

/// FastAPI field-range error, e.g. `ge=30`.
fn range_error(loc: Vec<Value>, msg: &str, typ: &str) -> ApiError {
    validation_error(loc, msg, typ)
}

fn ge_error(loc: Vec<Value>, _field: &str, min: i64) -> ApiError {
    range_error(
        loc,
        &format!("Input should be greater than or equal to {min}"),
        "greater_than_equal",
    )
}

fn le_error(loc: Vec<Value>, _field: &str, max: i64) -> ApiError {
    range_error(
        loc,
        &format!("Input should be less than or equal to {max}"),
        "less_than_equal",
    )
}

fn enum_error(loc: Vec<Value>, _field: &str, allowed: &[&str]) -> ApiError {
    let joined = allowed
        .iter()
        .map(|v| format!("'{v}'"))
        .collect::<Vec<_>>()
        .join(", ");
    validation_error(loc, &format!("Input should be {joined}"), "enum")
}

/// Cross-field / `model_validator` failures surface as a bare 422 detail
/// string in Python (`HTTPException(422, detail=...)`).
pub(crate) fn value_error(msg: impl Into<String>) -> ApiError {
    ApiError::unprocessable(msg.into())
}

/// An SSRF rejection is a bare 422 string detail in Python; the Rust
/// `SsrfBlocked` Display already carries the reason.
pub(crate) fn ssrf_error(err: SsrfBlocked) -> ApiError {
    ApiError::unprocessable(err.to_string())
}

fn missing_int(field: &str) -> ApiError {
    validation_error(body_loc(field), "Field required", "missing")
}

fn wrong_type_int(field: &str) -> ApiError {
    validation_error(
        body_loc(field),
        "Input should be a valid integer",
        "int_type",
    )
}

/// Required integer with optional `ge`/`le` bounds (Pydantic `Field`).
fn req_int(body: &Value, field: &str, ge: Option<i64>, le: Option<i64>) -> Result<i32, ApiError> {
    let obj = as_object(body)?;
    let Some(value) = obj.get(field) else {
        return Err(missing_int(field));
    };
    int_bounded(value, field, ge, le)
}

/// Integer with a Pydantic `Field(default=...)`: omitted -> `default`;
/// present (including explicit `null`) -> bounds-validated.
fn def_int(
    body: &Value,
    field: &str,
    default: i32,
    ge: Option<i64>,
    le: Option<i64>,
) -> Result<i32, ApiError> {
    let obj = as_object(body)?;
    let Some(value) = obj.get(field) else {
        return Ok(default);
    };
    int_bounded(value, field, ge, le)
}

/// Optional integer: omitted/`null` -> `None`; bounds enforced when set.
fn opt_int(
    body: &Value,
    field: &str,
    ge: Option<i64>,
    le: Option<i64>,
) -> Result<Option<i32>, ApiError> {
    let obj = as_object(body)?;
    let Some(value) = obj.get(field) else {
        return Ok(None);
    };
    if value.is_null() {
        return Ok(None);
    }
    int_bounded(value, field, ge, le).map(Some)
}

fn int_bounded(
    value: &Value,
    field: &str,
    ge: Option<i64>,
    le: Option<i64>,
) -> Result<i32, ApiError> {
    let n = as_integer(value, field).map_err(|_| wrong_type_int(field))?;
    if let Some(min) = ge {
        if n < min {
            return Err(ge_error(body_loc(field), field, min));
        }
    }
    if let Some(max) = le {
        if n > max {
            return Err(le_error(body_loc(field), field, max));
        }
    }
    i32::try_from(n).map_err(|_| wrong_type_int(field))
}

fn opt_bool(body: &Value, field: &str) -> Result<Option<bool>, ApiError> {
    let obj = as_object(body)?;
    let Some(value) = obj.get(field) else {
        return Ok(None);
    };
    if value.is_null() {
        return Ok(None);
    }
    value
        .as_bool()
        .ok_or_else(|| {
            validation_error(
                body_loc(field),
                "Input should be a valid boolean",
                "bool_type",
            )
        })
        .map(Some)
}

fn req_enum(
    body: &Value,
    field: &str,
    allowed: &[&str],
    default: &str,
) -> Result<String, ApiError> {
    let obj = as_object(body)?;
    let Some(value) = obj.get(field) else {
        return Ok(default.to_string());
    };
    let Some(s) = value.as_str() else {
        return Err(validation_error(
            body_loc(field),
            "Input should be a valid string",
            "string_type",
        ));
    };
    if !allowed.contains(&s) {
        return Err(enum_error(body_loc(field), field, allowed));
    }
    Ok(s.to_string())
}

/// Parse a query-string integer with FastAPI-style 422s.
pub(crate) fn query_int(
    params: &HashMap<String, String>,
    field: &str,
    default: i32,
    ge: i32,
    le: i32,
) -> Result<i32, ApiError> {
    let Some(raw) = params.get(field) else {
        return Ok(default);
    };
    let n: i32 = raw.parse().map_err(|_| {
        validation_error(
            query_loc(field),
            "Input should be a valid integer",
            "int_type",
        )
    })?;
    if n < ge {
        return Err(ge_error(query_loc(field), field, i64::from(ge)));
    }
    if n > le {
        return Err(le_error(query_loc(field), field, i64::from(le)));
    }
    Ok(n)
}

pub(crate) fn query_opt_int(
    params: &HashMap<String, String>,
    field: &str,
) -> Result<Option<i32>, ApiError> {
    let Some(raw) = params.get(field) else {
        return Ok(None);
    };
    raw.parse().map(Some).map_err(|_| {
        validation_error(
            query_loc(field),
            "Input should be a valid integer",
            "int_type",
        )
    })
}

/// Mirror of `schemas._valid_tcp_target` (strict `host:port`, no brackets).
pub(crate) fn valid_tcp_target(target: &str) -> bool {
    let Some((host, port)) = target.rsplit_once(':') else {
        return false;
    };
    if host.is_empty() || host.chars().any(|c| c.is_whitespace() || c == '/') {
        return false;
    }
    let Ok(port) = port.parse::<u32>() else {
        return false;
    };
    (1..=65535).contains(&port)
}

/// Mirror of `schemas._valid_host_port` (bracketed IPv6 allowed).
pub(crate) fn valid_host_port(target: &str) -> bool {
    let Some((host, port)) = target.rsplit_once(':') else {
        return false;
    };
    if host.is_empty() || host.chars().any(|c| c.is_whitespace() || c == '/') {
        return false;
    }
    if host.starts_with('[') && !host.ends_with(']') {
        return false;
    }
    let Ok(port) = port.parse::<u32>() else {
        return false;
    };
    (1..=65535).contains(&port)
}

/// Mirror of `schemas._valid_grpc_method`: exactly one slash, both sides
/// `[A-Za-z0-9_.\-]+`.
pub(crate) fn valid_grpc_method(method: Option<&str>) -> bool {
    let Some(method) = method else {
        return false;
    };
    let mut parts = method.split('/');
    let (Some(left), Some(right), None) = (parts.next(), parts.next(), parts.next()) else {
        return false;
    };
    let ok = |s: &str| {
        !s.is_empty()
            && s.chars()
                .all(|c| c.is_ascii_alphanumeric() || matches!(c, '_' | '.' | '-'))
    };
    ok(left) && ok(right)
}

/// Mirror of `schemas._valid_dns_hostname`: optional scheme, no port/path/
/// userinfo/whitespace, valid labels, <=253 chars (trailing dot stripped).
pub(crate) fn valid_dns_hostname(target: &str) -> bool {
    let mut host = target;
    if let Some((_, rest)) = host.split_once("://") {
        host = rest;
    }
    host = host.split('/').next().unwrap_or_default();
    host = host.trim_end_matches('.');
    if host.is_empty() || host.len() > 253 || host.chars().any(char::is_whitespace) {
        return false;
    }
    if host.contains(':') || host.contains('@') {
        return false;
    }
    host.split('.').all(|label| {
        !label.is_empty()
            && label.len() <= 63
            && !label.starts_with('-')
            && !label.ends_with('-')
            && label.chars().all(|c| c.is_ascii_alphanumeric() || c == '-')
    })
}

/// Mirror of `schemas._valid_headers_json`.
fn valid_headers_json(raw: Option<&str>) -> bool {
    let Some(raw) = raw else {
        return true;
    };
    if raw.is_empty() {
        return true;
    }
    matches!(serde_json::from_str::<Value>(raw), Ok(Value::Object(map)) if map.values().all(|v| v.is_string()))
}

fn unknown_regions(regions: &[String]) -> Vec<String> {
    regions
        .iter()
        .filter(|r| !VALID_REGIONS.contains(&r.as_str()))
        .cloned()
        .collect()
}

fn region_error(unknown: &[String]) -> ApiError {
    value_error(format!(
        "Unknown region(s): {}. Allowed regions: {}",
        unknown.join(", "),
        VALID_REGIONS.join(", ")
    ))
}

/// Mirror of `schemas._clean_tags` (strip, reject blank/>50, dedupe in order).
fn clean_tags(tags: Vec<String>) -> Result<Vec<String>, ApiError> {
    let mut cleaned: Vec<String> = Vec::new();
    for tag in tags {
        let t = tag.trim().to_string();
        if t.is_empty() {
            return Err(value_error("tags must not contain blank entries"));
        }
        if t.chars().count() > 50 {
            return Err(value_error("each tag must be 50 characters or fewer"));
        }
        if !cleaned.contains(&t) {
            cleaned.push(t);
        }
    }
    Ok(cleaned)
}

/// Parse a JSON string-array column; `None`/corrupt -> `fallback`.
fn parse_string_array(raw: Option<&str>, fallback: Vec<String>) -> Vec<String> {
    let Some(raw) = raw else {
        return fallback;
    };
    match serde_json::from_str::<Value>(raw) {
        Ok(Value::Array(items))
            if !items.is_empty()
                && items
                    .iter()
                    .all(|v| v.as_str().is_some_and(|s| !s.is_empty())) =>
        {
            items
                .into_iter()
                .filter_map(|v| v.as_str().map(str::to_string))
                .collect()
        }
        _ => fallback,
    }
}

pub(crate) fn parse_regions(raw: Option<&str>) -> Vec<String> {
    parse_string_array(raw, vec!["us-east".to_string()])
}

pub(crate) fn parse_tags(raw: Option<&str>) -> Vec<String> {
    parse_string_array(raw, Vec::new())
}

/// Mirror of the `Monitor.browser_steps` property: `None` when unset,
/// `[]` on corrupt/empty, non-object entries dropped.
pub(crate) fn parse_browser_steps(raw: Option<&str>) -> Option<Value> {
    let raw = raw?;
    match serde_json::from_str::<Value>(raw) {
        Ok(Value::Array(items)) => Some(Value::Array(
            items.into_iter().filter(|v| v.is_object()).collect(),
        )),
        _ => Some(Value::Array(Vec::new())),
    }
}

/// Mask fill-step values in a parsed browser-steps array (response-only).
fn mask_browser_steps(steps: &Value) -> Value {
    let Value::Array(items) = steps else {
        return steps.clone();
    };
    Value::Array(
        items
            .iter()
            .map(|step| {
                let mut step = step.clone();
                if let Some(obj) = step.as_object_mut() {
                    if obj.get("action").and_then(Value::as_str) == Some("fill")
                        && obj.contains_key("value")
                    {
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

/// The monitor fields a revision snapshot captures, in Python's
/// `MONITOR_CONFIG_FIELDS` order — everything configurable, nothing the
/// worker stamps at runtime.
pub(crate) const MONITOR_CONFIG_FIELDS: &[&str] = &[
    "name",
    "url",
    "method",
    "interval_seconds",
    "timeout_ms",
    "expected_status",
    "keyword",
    "monitor_type",
    "dns_record_type",
    "dns_expected_value",
    "grpc_method",
    "grpc_use_tls",
    "udp_payload",
    "udp_expected_response",
    "browser_steps",
    "ssl_expiry_warn_days",
    "request_headers_json",
    "request_body",
    "json_path_assertion",
    "degraded_threshold_ms",
    "escalation_policy_id",
    "probe_agent_id",
    "regions",
    "failure_threshold",
    "group_id",
    "tags",
    "is_active",
];

pub(crate) const REVISION_CONFLICT_DETAIL: &str =
    "This monitor was changed at the same time; reload it and try again";

/// The monitor's configurable fields as a JSON-safe snapshot dict.
pub(crate) fn monitor_snapshot(row: &MonitorRow) -> Map<String, Value> {
    let opt_str = |v: &Option<String>| v.clone().map_or(Value::Null, Value::String);
    let opt_int = |v: Option<i32>| v.map_or(Value::Null, |n| Value::Number(n.into()));
    let mut m = Map::new();
    m.insert("name".into(), Value::String(row.name.clone()));
    m.insert("url".into(), Value::String(row.url.clone()));
    m.insert("method".into(), Value::String(row.method.clone()));
    m.insert(
        "interval_seconds".into(),
        Value::Number(row.interval_seconds.into()),
    );
    m.insert("timeout_ms".into(), Value::Number(row.timeout_ms.into()));
    m.insert(
        "expected_status".into(),
        Value::Number(row.expected_status.into()),
    );
    m.insert("keyword".into(), opt_str(&row.keyword));
    m.insert(
        "monitor_type".into(),
        Value::String(row.monitor_type.clone()),
    );
    m.insert(
        "dns_record_type".into(),
        Value::String(row.dns_record_type.clone()),
    );
    m.insert(
        "dns_expected_value".into(),
        opt_str(&row.dns_expected_value),
    );
    m.insert("grpc_method".into(), opt_str(&row.grpc_method));
    m.insert(
        "grpc_use_tls".into(),
        row.grpc_use_tls.map_or(Value::Null, Value::Bool),
    );
    m.insert("udp_payload".into(), opt_str(&row.udp_payload));
    m.insert(
        "udp_expected_response".into(),
        opt_str(&row.udp_expected_response),
    );
    m.insert(
        "browser_steps".into(),
        parse_browser_steps(row.browser_steps_json.as_deref()).unwrap_or(Value::Null),
    );
    m.insert(
        "ssl_expiry_warn_days".into(),
        opt_int(row.ssl_expiry_warn_days),
    );
    m.insert(
        "request_headers_json".into(),
        opt_str(&row.request_headers_json),
    );
    m.insert("request_body".into(), opt_str(&row.request_body));
    m.insert(
        "json_path_assertion".into(),
        opt_str(&row.json_path_assertion),
    );
    m.insert(
        "degraded_threshold_ms".into(),
        opt_int(row.degraded_threshold_ms),
    );
    m.insert(
        "escalation_policy_id".into(),
        opt_int(row.escalation_policy_id),
    );
    m.insert("probe_agent_id".into(), opt_int(row.probe_agent_id));
    m.insert(
        "regions".into(),
        Value::Array(
            parse_regions(row.regions_json.as_deref())
                .into_iter()
                .map(Value::String)
                .collect(),
        ),
    );
    m.insert(
        "failure_threshold".into(),
        Value::Number(row.failure_threshold.into()),
    );
    m.insert("group_id".into(), opt_int(row.group_id));
    m.insert(
        "tags".into(),
        Value::Array(
            parse_tags(row.tags.as_deref())
                .into_iter()
                .map(Value::String)
                .collect(),
        ),
    );
    m.insert("is_active".into(), Value::Bool(row.is_active));
    m
}

/// Config fields whose values differ between two snapshots.
pub(crate) fn changed_fields(
    before: &Map<String, Value>,
    after: &Map<String, Value>,
) -> Vec<&'static str> {
    MONITOR_CONFIG_FIELDS
        .iter()
        .copied()
        .filter(|field| before.get(*field) != after.get(*field))
        .collect()
}

pub(crate) fn update_change_summary(changed: &[&str]) -> String {
    format!("Changed: {}", changed.join(", "))
}

pub(crate) enum RevisionInsertError {
    UniqueViolation,
    Internal,
}

/// Stage the monitor's next revision row (caller commits). Versions are
/// 1-based per monitor; the `uq_monitor_revisions_monitor_version`
/// unique index backstops the unlocked `MAX(version)` read.
pub(crate) async fn record_revision(
    tx: &mut Transaction<'_, Postgres>,
    org_id: i32,
    monitor_id: i32,
    snapshot: &Map<String, Value>,
    changed_by_id: Option<i32>,
    change_summary: &str,
) -> Result<i32, RevisionInsertError> {
    let next_version: i32 = sqlx::query_scalar(
        "SELECT COALESCE(MAX(version), 0) + 1 FROM monitor_revisions WHERE monitor_id = $1",
    )
    .bind(monitor_id)
    .fetch_one(&mut **tx)
    .await
    .map_err(|_| RevisionInsertError::Internal)?;
    let summary: String = change_summary.chars().take(500).collect();
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO monitor_revisions (org_id, monitor_id, version, snapshot,          changed_by_id, change_summary) VALUES ($1, $2, $3, $4, $5, $6) RETURNING version",
    )
    .bind(org_id)
    .bind(monitor_id)
    .bind(next_version)
    .bind(serde_json::to_string(&Value::Object(snapshot.clone())).unwrap_or_default())
    .bind(changed_by_id)
    .bind(&summary)
    .fetch_one(&mut **tx)
    .await
    .map_err(|err| {
        if is_unique_violation(&err) {
            RevisionInsertError::UniqueViolation
        } else {
            RevisionInsertError::Internal
        }
    })
}

/// Parse a `regions`/`tags` JSON body field: must be an array of strings.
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

pub(crate) const MONITOR_COLUMNS: &str = "id, org_id, name, url, method, interval_seconds, \
    timeout_ms, expected_status, keyword, request_headers_json, request_body, \
    json_path_assertion, degraded_threshold_ms, monitor_type, dns_record_type, \
    dns_expected_value, grpc_method, grpc_use_tls, udp_payload, \
    udp_expected_response, browser_steps_json, ssl_expiry_warn_days, \
    escalation_policy_id, probe_agent_id, regions_json, failure_threshold, \
    group_id, tags, is_active, last_status, last_latency_ms, last_checked_at, \
    created_at";

#[derive(Debug, Clone, FromRow)]
pub(crate) struct MonitorRow {
    pub(crate) id: i32,
    pub(crate) org_id: i32,
    pub(crate) name: String,
    pub(crate) url: String,
    pub(crate) method: String,
    pub(crate) interval_seconds: i32,
    pub(crate) timeout_ms: i32,
    pub(crate) expected_status: i32,
    pub(crate) keyword: Option<String>,
    pub(crate) request_headers_json: Option<String>,
    pub(crate) request_body: Option<String>,
    pub(crate) json_path_assertion: Option<String>,
    pub(crate) degraded_threshold_ms: Option<i32>,
    pub(crate) monitor_type: String,
    pub(crate) dns_record_type: String,
    pub(crate) dns_expected_value: Option<String>,
    pub(crate) grpc_method: Option<String>,
    pub(crate) grpc_use_tls: Option<bool>,
    pub(crate) udp_payload: Option<String>,
    pub(crate) udp_expected_response: Option<String>,
    pub(crate) browser_steps_json: Option<String>,
    pub(crate) ssl_expiry_warn_days: Option<i32>,
    pub(crate) escalation_policy_id: Option<i32>,
    pub(crate) probe_agent_id: Option<i32>,
    pub(crate) regions_json: Option<String>,
    pub(crate) failure_threshold: i32,
    pub(crate) group_id: Option<i32>,
    pub(crate) tags: Option<String>,
    pub(crate) is_active: bool,
    pub(crate) last_status: Option<String>,
    pub(crate) last_latency_ms: Option<i32>,
    pub(crate) last_checked_at: Option<DateTime<Utc>>,
    pub(crate) created_at: DateTime<Utc>,
}

/// Response-only extras stamped by `_attach_monitor_read_extras`.
#[derive(Clone)]
pub(crate) struct MonitorExtras {
    pub(crate) ssl_expiry_days: Option<i32>,
    pub(crate) probe_agent_name: Option<String>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct MonitorRead {
    pub id: i32,
    pub org_id: i32,
    pub name: String,
    pub url: String,
    pub method: String,
    pub interval_seconds: i32,
    pub timeout_ms: i32,
    pub expected_status: i32,
    pub keyword: Option<String>,
    pub monitor_type: String,
    pub dns_record_type: String,
    pub dns_expected_value: Option<String>,
    pub grpc_method: Option<String>,
    pub grpc_use_tls: Option<bool>,
    pub udp_payload: Option<String>,
    pub udp_expected_response: Option<String>,
    pub browser_steps: Option<Value>,
    pub ssl_expiry_warn_days: Option<i32>,
    pub request_headers_json: Option<String>,
    pub request_body: Option<String>,
    pub json_path_assertion: Option<String>,
    pub degraded_threshold_ms: Option<i32>,
    pub escalation_policy_id: Option<i32>,
    pub probe_agent_id: Option<i32>,
    pub regions: Vec<String>,
    pub failure_threshold: i32,
    pub group_id: Option<i32>,
    pub tags: Vec<String>,
    pub is_active: bool,
    pub last_status: Option<String>,
    pub last_latency_ms: Option<i32>,
    pub last_checked_at: Option<DateTime<Utc>>,
    pub created_at: DateTime<Utc>,
    pub ssl_expiry_days: Option<i32>,
    pub probe_agent_name: Option<String>,
}

/// Stamp `ssl_expiry_days` (from each monitor's latest check) and
/// `probe_agent_name` onto the response in two org-agnostic queries
/// (ids already belong to the caller's org).
pub(crate) async fn attach_extras(
    pool: &PgPool,
    rows: &[MonitorRow],
) -> Result<Vec<MonitorExtras>, ApiError> {
    let mut extras: Vec<MonitorExtras> = vec![
        MonitorExtras {
            ssl_expiry_days: None,
            probe_agent_name: None
        };
        rows.len()
    ];
    if rows.is_empty() {
        return Ok(extras);
    }
    let ids: Vec<i32> = rows.iter().map(|r| r.id).collect();
    let latest = sqlx::query_as::<_, (i32, Option<i32>)>(
        "SELECT cr.monitor_id, cr.ssl_expiry_days \
         FROM check_results cr \
         JOIN (SELECT MAX(id) AS id FROM check_results \
               WHERE monitor_id = ANY($1) GROUP BY monitor_id) latest \
           ON latest.id = cr.id",
    )
    .bind(&ids)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let by_id: HashMap<i32, Option<i32>> = latest.into_iter().collect();
    for (row, extra) in rows.iter().zip(extras.iter_mut()) {
        extra.ssl_expiry_days = by_id.get(&row.id).copied().flatten();
    }
    let agent_ids: Vec<i32> = rows
        .iter()
        .filter_map(|r| r.probe_agent_id)
        .collect::<HashSet<_>>()
        .into_iter()
        .collect();
    if !agent_ids.is_empty() {
        let names = sqlx::query_as::<_, (i32, String)>(
            "SELECT id, name FROM probe_agents WHERE id = ANY($1)",
        )
        .bind(&agent_ids)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
        let by_id: HashMap<i32, String> = names.into_iter().collect();
        for (row, extra) in rows.iter().zip(extras.iter_mut()) {
            extra.probe_agent_name = row.probe_agent_id.and_then(|id| by_id.get(&id).cloned());
        }
    }
    Ok(extras)
}

pub(crate) fn monitor_read(
    row: &MonitorRow,
    extras: &MonitorExtras,
    reveal: &[&str],
) -> MonitorRead {
    let mut read = MonitorRead {
        id: row.id,
        org_id: row.org_id,
        name: row.name.clone(),
        url: row.url.clone(),
        method: row.method.clone(),
        interval_seconds: row.interval_seconds,
        timeout_ms: row.timeout_ms,
        expected_status: row.expected_status,
        keyword: row.keyword.clone(),
        monitor_type: row.monitor_type.clone(),
        dns_record_type: row.dns_record_type.clone(),
        dns_expected_value: row.dns_expected_value.clone(),
        grpc_method: row.grpc_method.clone(),
        grpc_use_tls: row.grpc_use_tls,
        udp_payload: row.udp_payload.clone(),
        udp_expected_response: row.udp_expected_response.clone(),
        browser_steps: parse_browser_steps(row.browser_steps_json.as_deref()),
        ssl_expiry_warn_days: row.ssl_expiry_warn_days,
        request_headers_json: row.request_headers_json.clone(),
        request_body: row.request_body.clone(),
        json_path_assertion: row.json_path_assertion.clone(),
        degraded_threshold_ms: row.degraded_threshold_ms,
        escalation_policy_id: row.escalation_policy_id,
        probe_agent_id: row.probe_agent_id,
        regions: parse_regions(row.regions_json.as_deref()),
        failure_threshold: row.failure_threshold,
        group_id: row.group_id,
        tags: parse_tags(row.tags.as_deref()),
        is_active: row.is_active,
        last_status: row.last_status.clone(),
        last_latency_ms: row.last_latency_ms,
        last_checked_at: row.last_checked_at,
        created_at: row.created_at,
        ssl_expiry_days: extras.ssl_expiry_days,
        probe_agent_name: extras.probe_agent_name.clone(),
    };
    // Masking is response-only; the stored row is never rewritten.
    if !reveal.contains(&"request_headers_json") {
        read.request_headers_json = redact_headers_json(row.request_headers_json.as_deref());
    }
    if !reveal.contains(&"udp_payload") && read.udp_payload.is_some() {
        read.udp_payload = Some(UDP_PAYLOAD_MASK.to_string());
    }
    if !reveal.contains(&"browser_steps") {
        if let Some(steps) = &read.browser_steps {
            read.browser_steps = Some(mask_browser_steps(steps));
        }
    }
    read
}

/// Reads: all credential fields revealed iff the principal may see them.
fn read_reveal(principal: &Principal, membership: &MembershipInfo) -> Vec<&'static str> {
    if can_reveal_credentials(Some(&membership.role), principal.is_api_key()) {
        CREDENTIAL_FIELDS.to_vec()
    } else {
        Vec::new()
    }
}

/// Write responses (#227): only fields the request actually carried,
/// and only for principals allowed to reveal credentials.
pub(crate) fn write_reveal(
    principal: &Principal,
    membership: &MembershipInfo,
    submitted: &HashSet<String>,
) -> Vec<&'static str> {
    if !can_reveal_credentials(Some(&membership.role), principal.is_api_key()) {
        return Vec::new();
    }
    CREDENTIAL_FIELDS
        .iter()
        .copied()
        .filter(|field| submitted.contains(*field))
        .collect()
}

/// Org-scoped monitor lookup; 404 on missing or cross-tenant rows.
pub(crate) async fn get_org_monitor(
    pool: &PgPool,
    org_id: i32,
    monitor_id: i32,
) -> Result<MonitorRow, ApiError> {
    QueryBuilder::<Postgres>::new("SELECT ")
        .push(MONITOR_COLUMNS)
        .push(" FROM monitors WHERE id = $1 AND org_id = $2")
        .build_query_as::<MonitorRow>()
        .bind(monitor_id)
        .bind(org_id)
        .fetch_optional(pool)
        .await
        .map_err(|_| ApiError::Internal)?
        .ok_or_else(|| ApiError::not_found(MONITOR_NOT_FOUND))
}

pub(crate) async fn monitor_name_taken(
    executor: impl Executor<'_, Database = Postgres>,
    org_id: i32,
    name: &str,
    exclude_id: Option<i32>,
) -> Result<bool, ApiError> {
    let exists: Option<i32> = if let Some(exclude_id) = exclude_id {
        sqlx::query_scalar("SELECT id FROM monitors WHERE org_id = $1 AND name = $2 AND id <> $3")
            .bind(org_id)
            .bind(name)
            .bind(exclude_id)
            .fetch_optional(executor)
            .await
    } else {
        sqlx::query_scalar("SELECT id FROM monitors WHERE org_id = $1 AND name = $2")
            .bind(org_id)
            .bind(name)
            .fetch_optional(executor)
            .await
    }
    .map_err(|_| ApiError::Internal)?;
    Ok(exists.is_some())
}

pub(crate) async fn check_escalation_policy(
    executor: impl Executor<'_, Database = Postgres>,
    org_id: i32,
    policy_id: i32,
) -> Result<(), ApiError> {
    let exists: Option<i32> =
        sqlx::query_scalar("SELECT id FROM escalation_policies WHERE id = $1 AND org_id = $2")
            .bind(policy_id)
            .bind(org_id)
            .fetch_optional(executor)
            .await
            .map_err(|_| ApiError::Internal)?;
    if exists.is_none() {
        return Err(ApiError::bad_request("Escalation policy not found"));
    }
    Ok(())
}

pub(crate) async fn check_monitor_group(
    executor: impl Executor<'_, Database = Postgres>,
    org_id: i32,
    group_id: i32,
) -> Result<(), ApiError> {
    let exists: Option<i32> =
        sqlx::query_scalar("SELECT id FROM monitor_groups WHERE id = $1 AND org_id = $2")
            .bind(group_id)
            .bind(org_id)
            .fetch_optional(executor)
            .await
            .map_err(|_| ApiError::Internal)?;
    if exists.is_none() {
        return Err(ApiError::bad_request("Monitor group not found"));
    }
    Ok(())
}

pub(crate) async fn check_probe_agent(
    executor: impl Executor<'_, Database = Postgres>,
    org_id: i32,
    agent_id: i32,
) -> Result<(), ApiError> {
    let exists: Option<i32> =
        sqlx::query_scalar("SELECT id FROM probe_agents WHERE id = $1 AND org_id = $2")
            .bind(agent_id)
            .bind(org_id)
            .fetch_optional(executor)
            .await
            .map_err(|_| ApiError::Internal)?;
    if exists.is_none() {
        return Err(ApiError::not_found("Probe agent not found"));
    }
    Ok(())
}

fn browser_monitor_cap(plan: &str) -> i32 {
    match plan {
        "pro" => 3,
        "enterprise" => 10,
        _ => 0,
    }
}

async fn check_browser_cap(
    executor: impl Executor<'_, Database = Postgres>,
    org_id: i32,
    plan: &str,
    exclude_id: Option<i32>,
) -> Result<(), ApiError> {
    let cap = browser_monitor_cap(plan);
    let count: i64 = if let Some(exclude_id) = exclude_id {
        sqlx::query_scalar(
            "SELECT COUNT(*) FROM monitors \
             WHERE org_id = $1 AND monitor_type = 'browser' AND id <> $2",
        )
        .bind(org_id)
        .bind(exclude_id)
        .fetch_one(executor)
        .await
    } else {
        sqlx::query_scalar(
            "SELECT COUNT(*) FROM monitors WHERE org_id = $1 AND monitor_type = 'browser'",
        )
        .bind(org_id)
        .fetch_one(executor)
        .await
    }
    .map_err(|_| ApiError::Internal)?;
    if count >= i64::from(cap) {
        return Err(ApiError::bad_request(format!(
            "Browser monitor limit reached for plan (max {cap}). Upgrade your plan to add more."
        )));
    }
    Ok(())
}

async fn lock_org_row(tx: &mut Transaction<'_, Postgres>, org_id: i32) -> Result<(), ApiError> {
    sqlx::query("SELECT id FROM organizations WHERE id = $1 FOR UPDATE")
        .bind(org_id)
        .execute(&mut **tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    Ok(())
}

async fn monitor_count(
    executor: impl Executor<'_, Database = Postgres>,
    org_id: i32,
) -> Result<i64, ApiError> {
    sqlx::query_scalar("SELECT COUNT(*) FROM monitors WHERE org_id = $1")
        .bind(org_id)
        .fetch_one(executor)
        .await
        .map_err(|_| ApiError::Internal)
}

/// Parse a `request_headers_json` document into an object, else `None`
/// (mirror of `_parse_header_document`).
fn parse_header_document(raw: Option<&str>) -> Option<Map<String, Value>> {
    let raw = raw?;
    if raw.is_empty() {
        return None;
    }
    match serde_json::from_str::<Value>(raw) {
        Ok(Value::Object(map)) => Some(map),
        _ => None,
    }
}

fn withheld_header_keys(parsed: &Option<Map<String, Value>>) -> Vec<String> {
    parsed
        .as_ref()
        .map(|map| {
            map.iter()
                .filter(|(_, value)| value.as_str().is_some_and(is_redacted))
                .map(|(key, _)| key.clone())
                .collect()
        })
        .unwrap_or_default()
}

fn reject_masked_headers_on_create(raw: Option<&str>) -> Result<(), ApiError> {
    let withheld = withheld_header_keys(&parse_header_document(raw));
    if withheld.is_empty() {
        return Ok(());
    }
    Err(value_error(format!(
        "request_headers_json contains a masked credential value ({REDACTED_VALUE:?}) for {}. \
         A masked value means 'no change supplied' on update, where the stored value is \
         preserved; a create has no stored value to preserve, so submitting one would \
         send a literal placeholder as the header. Send the real value.",
        withheld.join(", ")
    )))
}

fn reject_masked_udp_payload_on_create(payload: Option<&str>) -> Result<(), ApiError> {
    if payload == Some(UDP_PAYLOAD_MASK) {
        return Err(value_error(format!(
            "udp_payload is the masked placeholder ({UDP_PAYLOAD_MASK:?}). A masked value \
             means 'no change supplied' on update, where the stored value is preserved; \
             a create has no stored value to preserve, so submitting one would send a \
             literal placeholder as the payload. Send the real value."
        )));
    }
    Ok(())
}

/// #380: make a masked header value mean "no change supplied" on PATCH,
/// per value. Mutates `updates`; a no-op patch drops the key entirely.
fn preserve_masked_headers(updates: &mut Map<String, Value>, stored_raw: Option<&str>) {
    let Some(raw) = updates.get("request_headers_json").and_then(Value::as_str) else {
        return;
    };
    let Some(parsed) = parse_header_document(Some(raw)) else {
        return;
    };
    if withheld_header_keys(&Some(parsed.clone())).is_empty() {
        return;
    }
    let stored = parse_header_document(stored_raw).unwrap_or_default();
    let mut preserved = stored.clone();
    for (key, value) in &parsed {
        if !value.as_str().is_some_and(is_redacted) {
            preserved.insert(key.clone(), value.clone());
        }
    }
    if preserved == stored {
        updates.remove("request_headers_json");
    } else if preserved.is_empty() {
        updates.insert("request_headers_json".to_string(), Value::Null);
    } else {
        updates.insert(
            "request_headers_json".to_string(),
            Value::String(serde_json::to_string(&preserved).unwrap_or_default()),
        );
    }
}

fn preserve_masked_udp_payload(updates: &mut Map<String, Value>) {
    if updates.get("udp_payload") == Some(&Value::String(UDP_PAYLOAD_MASK.to_string())) {
        updates.remove("udp_payload");
    }
}

/// Structural + SSRF validation of stored/patch step dicts, mirroring
/// `_validate_browser_step_dicts` (422 string detail).
fn validate_browser_step_dicts(
    steps: &[Value],
    timeout_ms: Option<i32>,
    ssrf: &SsrfConfig,
) -> Result<(), ApiError> {
    if steps.is_empty() {
        return Err(value_error("Browser monitors require at least one step"));
    }
    if steps.len() > MAX_BROWSER_STEPS {
        return Err(value_error(format!(
            "Browser monitors support at most {MAX_BROWSER_STEPS} steps"
        )));
    }
    if steps[0].get("action").and_then(Value::as_str) != Some("goto") {
        return Err(value_error("The first browser step must be a goto step"));
    }
    let resolver = SystemResolver;
    for step in steps {
        let Some(action) = step.get("action").and_then(Value::as_str) else {
            return Err(value_error("Invalid browser step"));
        };
        if action == "goto" {
            let url = step.get("url").and_then(Value::as_str).unwrap_or_default();
            validate_http_url(ssrf, &resolver, url).map_err(ssrf_error)?;
        }
        if action == "fill" && step.get("value").and_then(Value::as_str) == Some(FILL_VALUE_MASK) {
            return Err(value_error(
                "fill step value cannot be \"***\" (the masked placeholder); submit the real value",
            ));
        }
        if let Some(limit) = timeout_ms {
            let step_timeout = step
                .get("timeout_ms")
                .and_then(Value::as_i64)
                .unwrap_or(10_000);
            if step_timeout > i64::from(limit) {
                return Err(value_error(
                    "Each browser step timeout_ms must not exceed the monitor's timeout_ms",
                ));
            }
        }
    }
    Ok(())
}

/// Normalized create input after schema-level validation (clearing
/// conventions + SSRF already applied, mirroring `MonitorCreateRequest`).
pub(crate) struct CreateInput {
    name: String,
    url: String,
    method: String,
    interval_seconds: i32,
    timeout_ms: i32,
    expected_status: i32,
    keyword: Option<String>,
    monitor_type: String,
    dns_record_type: String,
    dns_expected_value: Option<String>,
    grpc_method: Option<String>,
    grpc_use_tls: Option<bool>,
    udp_payload: Option<String>,
    udp_expected_response: Option<String>,
    browser_steps: Option<Value>,
    ssl_expiry_warn_days: Option<i32>,
    request_headers_json: Option<String>,
    request_body: Option<String>,
    json_path_assertion: Option<String>,
    degraded_threshold_ms: Option<i32>,
    escalation_policy_id: Option<i32>,
    probe_agent_id: Option<i32>,
    regions: Vec<String>,
    failure_threshold: i32,
    group_id: Option<i32>,
    tags: Vec<String>,
    is_active: bool,
}

pub(crate) fn parse_create(body: &Value, ssrf: &SsrfConfig) -> Result<CreateInput, ApiError> {
    let name = req_string_len(body, "name", 1, 120)?;
    let url = req_string_len(body, "url", 8, 2048)?;
    let method = req_enum(body, "method", &METHODS, "GET")?;
    let interval_seconds = def_int(body, "interval_seconds", 60, Some(30), Some(86400))?;
    let timeout_ms = def_int(body, "timeout_ms", 10000, Some(100), Some(60000))?;
    let expected_status = def_int(body, "expected_status", 200, Some(100), Some(599))?;
    let keyword = opt_string(body, "keyword", Some(255))?;
    let monitor_type = req_enum(body, "monitor_type", &MONITOR_TYPES, "http")?;
    let mut dns_record_type = req_enum(
        body,
        "dns_record_type",
        &DNS_RECORD_TYPES,
        DNS_DEFAULT_RECORD_TYPE,
    )?;
    let mut dns_expected_value = opt_string(body, "dns_expected_value", Some(255))?;
    let mut grpc_method = opt_string(body, "grpc_method", Some(255))?;
    let mut grpc_use_tls = opt_bool(body, "grpc_use_tls")?;
    let mut udp_payload = opt_string(body, "udp_payload", Some(65536))?;
    let mut udp_expected_response = opt_string(body, "udp_expected_response", Some(255))?;
    let browser_steps_raw = opt_browser_steps(body)?;
    let ssl_expiry_warn_days = opt_int(body, "ssl_expiry_warn_days", Some(0), Some(365))?;
    let request_headers_json = opt_string(body, "request_headers_json", None)?;
    let request_body = opt_string(body, "request_body", None)?;
    let json_path_assertion = opt_string(body, "json_path_assertion", Some(255))?;
    let degraded_threshold_ms = opt_int(body, "degraded_threshold_ms", Some(1), Some(300_000))?;
    let escalation_policy_id = opt_int(body, "escalation_policy_id", None, None)?;
    let probe_agent_id = opt_int(body, "probe_agent_id", None, None)?;
    let failure_threshold = def_int(body, "failure_threshold", 1, Some(1), Some(100))?;
    let group_id = opt_int(body, "group_id", None, None)?;
    let is_active = match as_object(body)?.get("is_active") {
        None => true,
        Some(Value::Null) => {
            return Err(value_error("is_active cannot be null"));
        }
        Some(Value::Bool(b)) => *b,
        Some(_) => {
            return Err(validation_error(
                body_loc("is_active"),
                "Input should be a valid boolean",
                "bool_type",
            ));
        }
    };

    let mut regions = req_string_array(body, "regions", vec!["us-east".to_string()])?;
    let tags = {
        let raw = req_string_array(body, "tags", Vec::new())?;
        clean_tags(raw)?
    };

    let resolver = SystemResolver;
    // Type-specific shape + clearing conventions (schema `_check_tcp_target`).
    match monitor_type.as_str() {
        "tcp" => {
            if !valid_tcp_target(&url) {
                return Err(value_error(
                    "TCP monitors require a host:port target (e.g. db.example.com:5432)",
                ));
            }
        }
        "dns" => {
            if !valid_dns_hostname(&url) {
                return Err(value_error(
                    "DNS monitors require a valid hostname (e.g. example.com — no spaces, port or path)",
                ));
            }
            dns_expected_value = dns_expected_value
                .map(|v| v.trim().to_string())
                .filter(|v| !v.is_empty());
        }
        "grpc" => {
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
        }
        "udp" => {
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
        }
        _ => {
            dns_record_type = DNS_DEFAULT_RECORD_TYPE.to_string();
            dns_expected_value = None;
            grpc_method = None;
            grpc_use_tls = None;
            udp_payload = None;
            udp_expected_response = None;
        }
    }

    let mut browser_steps = None;
    if monitor_type == "browser" {
        let Some(steps) = browser_steps_raw else {
            return Err(value_error("Browser monitors require browser_steps"));
        };
        validate_http_url(ssrf, &resolver, &url).map_err(ssrf_error)?;
        validate_browser_step_dicts(&steps, Some(timeout_ms), ssrf)?;
        if interval_seconds < 60 {
            return Err(value_error(
                "Browser monitors require interval_seconds of at least 60",
            ));
        }
        if regions != ["us-east"] {
            return Err(value_error(
                "Browser monitors run in a single region: [\"us-east\"]",
            ));
        }
        browser_steps = Some(Value::Array(steps));
    }

    // Save-time SSRF for cloud-executed types (V16.4 agent exemption).
    if probe_agent_id.is_none() {
        match monitor_type.as_str() {
            "http" => validate_http_url(ssrf, &resolver, &url).map_err(ssrf_error)?,
            "tcp" | "grpc" | "udp" => {
                validate_tcp_target(ssrf, &resolver, &url).map_err(ssrf_error)?
            }
            _ => {}
        }
    }
    if monitor_type == "dns" {
        validate_dns_hostname(ssrf, &resolver, &url).map_err(ssrf_error)?;
    }
    if !valid_headers_json(request_headers_json.as_deref()) {
        return Err(value_error(
            "request_headers_json must be a JSON object of string headers (e.g. {\"X-API-Key\": \"secret\"})",
        ));
    }
    if matches!(monitor_type.as_str(), "dns" | "grpc" | "udp" | "browser")
        && probe_agent_id.is_some()
    {
        return Err(value_error(format!(
            "{} monitors cannot be assigned to a probe agent (only http/tcp monitors can in V16)",
            monitor_type.to_uppercase()
        )));
    }

    if regions.is_empty() {
        return Err(value_error("regions must contain at least one region"));
    }
    let unknown = unknown_regions(&regions);
    if !unknown.is_empty() {
        return Err(region_error(&unknown));
    }
    regions.dedup();
    // `dedup` collapses only adjacent duplicates; Python dedupes globally
    // preserving first occurrence.
    let mut seen = HashSet::new();
    regions.retain(|r| seen.insert(r.clone()));

    Ok(CreateInput {
        name,
        url,
        method,
        interval_seconds,
        timeout_ms,
        expected_status,
        keyword,
        monitor_type,
        dns_record_type,
        dns_expected_value,
        grpc_method,
        grpc_use_tls,
        udp_payload,
        udp_expected_response,
        browser_steps,
        ssl_expiry_warn_days,
        request_headers_json,
        request_body,
        json_path_assertion,
        degraded_threshold_ms,
        escalation_policy_id,
        probe_agent_id,
        regions,
        failure_threshold,
        group_id,
        tags,
        is_active,
    })
}

fn opt_browser_steps(body: &Value) -> Result<Option<Vec<Value>>, ApiError> {
    let Some(value) = as_object(body)?.get("browser_steps") else {
        return Ok(None);
    };
    if value.is_null() {
        return Ok(None);
    }
    let Value::Array(items) = value else {
        return Err(validation_error(
            body_loc("browser_steps"),
            "Input should be a valid list",
            "list_type",
        ));
    };
    Ok(Some(items.clone()))
}

/// Parse a PATCH body into present-fields-only updates (JSON values),
/// applying field-level constraints and the patch-local validators.
pub(crate) fn parse_update(
    body: &Value,
    ssrf: &SsrfConfig,
) -> Result<Map<String, Value>, ApiError> {
    let obj = as_object(body)?;
    let mut updates: Map<String, Value> = Map::new();

    let non_null_required = [
        "name",
        "url",
        "method",
        "interval_seconds",
        "timeout_ms",
        "expected_status",
        "monitor_type",
        "dns_record_type",
        "is_active",
    ];
    for field in non_null_required {
        if obj.get(field) == Some(&Value::Null) {
            return Err(value_error(format!("{field} cannot be null")));
        }
    }

    if obj.contains_key("name") {
        updates.insert("name".into(), req_string_len(body, "name", 1, 120)?.into());
    }
    if obj.contains_key("url") {
        updates.insert("url".into(), req_string_len(body, "url", 8, 2048)?.into());
    }
    if obj.contains_key("method") {
        updates.insert(
            "method".into(),
            req_enum(body, "method", &METHODS, "GET")?.into(),
        );
    }
    if obj.get("interval_seconds").is_some() {
        updates.insert(
            "interval_seconds".into(),
            req_int(body, "interval_seconds", Some(30), Some(86400))?.into(),
        );
    }
    if obj.get("timeout_ms").is_some() {
        updates.insert(
            "timeout_ms".into(),
            req_int(body, "timeout_ms", Some(100), Some(60000))?.into(),
        );
    }
    if obj.get("expected_status").is_some() {
        updates.insert(
            "expected_status".into(),
            req_int(body, "expected_status", Some(100), Some(599))?.into(),
        );
    }
    if obj.get("keyword").is_some() {
        updates.insert(
            "keyword".into(),
            opt_string(body, "keyword", Some(255))?.into(),
        );
    }
    if obj.get("monitor_type").is_some() {
        updates.insert(
            "monitor_type".into(),
            req_enum(body, "monitor_type", &MONITOR_TYPES, "http")?.into(),
        );
    }
    if obj.get("dns_record_type").is_some() {
        updates.insert(
            "dns_record_type".into(),
            req_enum(
                body,
                "dns_record_type",
                &DNS_RECORD_TYPES,
                DNS_DEFAULT_RECORD_TYPE,
            )?
            .into(),
        );
    }
    if obj.get("dns_expected_value").is_some() {
        let mut v = opt_string(body, "dns_expected_value", Some(255))?;
        if let Some(s) = &mut v {
            *s = s.trim().to_string();
            if s.is_empty() {
                v = None;
            }
        }
        updates.insert("dns_expected_value".into(), v.into());
    }
    if obj.get("grpc_method").is_some() {
        updates.insert(
            "grpc_method".into(),
            opt_string(body, "grpc_method", Some(255))?.into(),
        );
    }
    if obj.get("grpc_use_tls").is_some() {
        updates.insert(
            "grpc_use_tls".into(),
            opt_bool(body, "grpc_use_tls")?.into(),
        );
    }
    if obj.get("udp_payload").is_some() {
        updates.insert(
            "udp_payload".into(),
            opt_string(body, "udp_payload", Some(65536))?.into(),
        );
    }
    if obj.get("udp_expected_response").is_some() {
        let mut v = opt_string(body, "udp_expected_response", Some(255))?;
        if let Some(s) = &mut v {
            *s = s.trim().to_string();
            if s.is_empty() {
                v = None;
            }
        }
        updates.insert("udp_expected_response".into(), v.into());
    }
    if obj.get("browser_steps").is_some() {
        updates.insert("browser_steps".into(), opt_browser_steps(body)?.into());
    }
    if obj.get("ssl_expiry_warn_days").is_some() {
        updates.insert(
            "ssl_expiry_warn_days".into(),
            opt_int(body, "ssl_expiry_warn_days", Some(0), Some(365))?.into(),
        );
    }
    if obj.get("request_headers_json").is_some() {
        updates.insert(
            "request_headers_json".into(),
            opt_string(body, "request_headers_json", None)?.into(),
        );
    }
    if obj.get("request_body").is_some() {
        updates.insert(
            "request_body".into(),
            opt_string(body, "request_body", None)?.into(),
        );
    }
    if obj.get("json_path_assertion").is_some() {
        updates.insert(
            "json_path_assertion".into(),
            opt_string(body, "json_path_assertion", Some(255))?.into(),
        );
    }
    if obj.get("degraded_threshold_ms").is_some() {
        updates.insert(
            "degraded_threshold_ms".into(),
            opt_int(body, "degraded_threshold_ms", Some(1), Some(300_000))?.into(),
        );
    }
    if obj.get("escalation_policy_id").is_some() {
        updates.insert(
            "escalation_policy_id".into(),
            opt_int(body, "escalation_policy_id", None, None)?.into(),
        );
    }
    if obj.get("probe_agent_id").is_some() {
        updates.insert(
            "probe_agent_id".into(),
            opt_int(body, "probe_agent_id", None, None)?.into(),
        );
    }
    if obj.get("failure_threshold").is_some() {
        if obj.get("failure_threshold") == Some(&Value::Null) {
            return Err(value_error("failure_threshold must be an integer >= 1"));
        }
        updates.insert(
            "failure_threshold".into(),
            req_int(body, "failure_threshold", Some(1), Some(100))?.into(),
        );
    }
    if obj.get("group_id").is_some() {
        updates.insert(
            "group_id".into(),
            opt_int(body, "group_id", None, None)?.into(),
        );
    }
    if obj.get("is_active").is_some() {
        updates.insert("is_active".into(), opt_bool(body, "is_active")?.into());
    }

    // regions: present (incl. null) must be a non-empty, known list.
    if obj.contains_key("regions") {
        let raw = req_string_array(body, "regions", Vec::new())?;
        if raw.is_empty() {
            return Err(value_error("regions must contain at least one region"));
        }
        let unknown = unknown_regions(&raw);
        if !unknown.is_empty() {
            return Err(region_error(&unknown));
        }
        let mut seen = HashSet::new();
        let deduped: Vec<String> = raw.into_iter().filter(|r| seen.insert(r.clone())).collect();
        updates.insert(
            "regions".into(),
            Value::Array(deduped.into_iter().map(Value::String).collect()),
        );
    }
    // tags: explicit null is an error; otherwise cleaned.
    if obj.contains_key("tags") {
        let raw = req_string_array(body, "tags", Vec::new())?;
        updates.insert(
            "tags".into(),
            Value::Array(clean_tags(raw)?.into_iter().map(Value::String).collect()),
        );
    }

    // Patch-local validators (schema `_check_tcp_target`).
    let patch_type = updates.get("monitor_type").and_then(Value::as_str);
    let patch_url = updates.get("url").and_then(Value::as_str);
    let resolver = SystemResolver;
    if patch_type == Some("tcp") {
        if let Some(url) = patch_url {
            if !valid_tcp_target(url) {
                return Err(value_error(
                    "TCP monitors require a host:port target (e.g. db.example.com:5432)",
                ));
            }
        }
    }
    if patch_type == Some("dns") {
        if let Some(url) = patch_url {
            if !valid_dns_hostname(url) {
                return Err(value_error(
                    "DNS monitors require a valid hostname (e.g. example.com — no spaces, port or path)",
                ));
            }
        }
    }
    if patch_type == Some("grpc") {
        if let Some(url) = patch_url {
            if !valid_host_port(url) {
                return Err(value_error(
                    "gRPC monitors require a host:port target (e.g. api.example.com:443)",
                ));
            }
        }
    }
    if patch_type == Some("udp") {
        if let Some(url) = patch_url {
            if !valid_host_port(url) {
                return Err(value_error(
                    "UDP monitors require a host:port target (e.g. dns.example.com:53)",
                ));
            }
        }
    }
    if let Some(method) = updates.get("grpc_method").and_then(Value::as_str) {
        if !valid_grpc_method(Some(method)) {
            return Err(value_error(
                "grpc_method must be in \"Service/Method\" form (e.g. health.v1.Health/Check)",
            ));
        }
    }
    if patch_type == Some("browser") {
        if let Some(url) = patch_url {
            validate_http_url(ssrf, &resolver, url).map_err(ssrf_error)?;
        }
    }
    if let Some(Value::Array(steps)) = updates.get("browser_steps") {
        let timeout = updates
            .get("timeout_ms")
            .and_then(Value::as_i64)
            .map(|n| n as i32);
        validate_browser_step_dicts(steps, timeout, ssrf)?;
    }
    if patch_type == Some("browser") {
        if let Some(Value::Number(n)) = updates.get("interval_seconds") {
            if n.as_i64().is_some_and(|v| v < 60) {
                return Err(value_error(
                    "Browser monitors require interval_seconds of at least 60",
                ));
            }
        }
        if let Some(regions) = updates.get("regions") {
            if regions != &Value::Array(vec![Value::String("us-east".to_string())]) {
                return Err(value_error(
                    "Browser monitors run in a single region: [\"us-east\"]",
                ));
            }
        }
    }
    if patch_type == Some("dns") {
        if let Some(url) = patch_url {
            validate_dns_hostname(ssrf, &resolver, url).map_err(ssrf_error)?;
        }
    }
    // Schema-level SSRF only when the patch explicitly clears the agent
    // assignment; the handler re-validates against the effective row.
    if let Some(url) = patch_url {
        if obj.contains_key("probe_agent_id")
            && obj.get("probe_agent_id").is_some_and(Value::is_null)
        {
            match patch_type {
                Some("http") => validate_http_url(ssrf, &resolver, url).map_err(ssrf_error)?,
                Some("tcp") => validate_tcp_target(ssrf, &resolver, url).map_err(ssrf_error)?,
                None => {
                    if valid_tcp_target(url) && !url.contains("://") {
                        validate_tcp_target(ssrf, &resolver, url).map_err(ssrf_error)?;
                    } else {
                        validate_http_url(ssrf, &resolver, url).map_err(ssrf_error)?;
                    }
                }
                _ => {}
            }
        }
    }

    Ok(updates)
}

pub(crate) fn int_value(value: &Value) -> Option<i32> {
    value.as_i64().and_then(|n| i32::try_from(n).ok())
}

pub(crate) async fn require_writer(membership: &CurrentMembership) -> Result<(), ApiError> {
    require_role(&membership.membership, &WRITER_ROLES)
}

/// 410 for session-authenticated (UI) manual monitor writes. Monitors
/// are now created, edited and retired through the AI copilot;
/// API-key (machine) callers — Terraform — keep full write access
/// through the same handlers. Id-scoped session writes resolve the
/// org-owned monitor first (`get_org_monitor`), so a cross-tenant
/// write still gets 404 rather than leaking existence via a 410
/// ordering difference.
pub(crate) fn monitors_deprecated() -> ApiError {
    ApiError::gone(
        "Manual monitor writes are deprecated: create, edit, and \
         retire monitors through the AI copilot instead. The monitor \
         list, detail, history, stats, and check-now remain available, \
         and API-key clients (Terraform) keep full write access.",
    )
}

#[utoipa::path(
    get,
    path = "/api/v1/monitors",
    operation_id = "list_monitors",
    responses(
        (status = 200, description = "List monitors", body = Vec<MonitorRead>),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn list_monitors(
    State(state): State<Arc<AppState>>,
    Query(params): Query<HashMap<String, String>>,
    membership: CurrentMembership,
) -> Result<Json<Vec<MonitorRead>>, ApiError> {
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let group_id = query_opt_int(&params, "group_id")?;
    let rows: Vec<MonitorRow> = if let Some(group_id) = group_id {
        QueryBuilder::<Postgres>::new("SELECT ")
            .push(MONITOR_COLUMNS)
            .push(" FROM monitors WHERE org_id = $1 AND group_id = $2 ORDER BY id")
            .build_query_as::<MonitorRow>()
            .bind(org_id)
            .bind(group_id)
            .fetch_all(pool)
            .await
            .map_err(|_| ApiError::Internal)?
    } else {
        QueryBuilder::<Postgres>::new("SELECT ")
            .push(MONITOR_COLUMNS)
            .push(" FROM monitors WHERE org_id = $1 ORDER BY id")
            .build_query_as::<MonitorRow>()
            .bind(org_id)
            .fetch_all(pool)
            .await
            .map_err(|_| ApiError::Internal)?
    };
    // Tag filter matches one tag exactly, applied after the fetch
    // (tags live in a JSON string column, mirroring Python).
    let rows: Vec<MonitorRow> = match params.get("tag") {
        Some(tag) => rows
            .into_iter()
            .filter(|row| parse_tags(row.tags.as_deref()).contains(tag))
            .collect(),
        None => rows,
    };
    let extras = attach_extras(pool, &rows).await?;
    let reveal = read_reveal(&membership.principal, &membership.membership);
    Ok(Json(
        rows.iter()
            .zip(extras)
            .map(|(row, extra)| monitor_read(row, &extra, &reveal))
            .collect(),
    ))
}

#[utoipa::path(
    post,
    path = "/api/v1/monitors",
    operation_id = "create_monitor",
    request_body(content = serde_json::Value, description = "Create monitor request"),
    responses(
        (status = 201, description = "Create monitor (API-key callers only)", body = MonitorRead),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires a writer role"),
        (status = 410, description = "Manual monitor creation is deprecated for session callers; use the AI copilot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
/// Create a monitor. Session-authenticated callers get 410 before any
/// body parsing or insert; API-key callers (Terraform) create normally.
pub async fn create_monitor(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    body: Bytes,
) -> Result<(StatusCode, Json<MonitorRead>), ApiError> {
    require_writer(&membership).await?;
    if !membership.principal.is_api_key() {
        return Err(monitors_deprecated());
    }
    let body = parse_json_body(&body)?;
    let input = parse_create(&body, &state.config.ssrf)?;
    let org = fetch_org(&state, membership.membership.org_id).await?;
    let pool = state.require_pool()?;
    let mut tx = begin(pool).await?;
    let row = match insert_monitor_in_tx(
        &mut tx,
        pool,
        &org,
        &input,
        &membership,
        &headers,
        Some(peer),
        &state.config.trusted_proxy_hosts,
    )
    .await
    {
        Ok(row) => row,
        Err(err) => {
            tx.rollback().await.map_err(|_| ApiError::Internal)?;
            return Err(err);
        }
    };
    tx.commit().await.map_err(|_| ApiError::Internal)?;

    let extras = attach_extras(pool, std::slice::from_ref(&row)).await?;
    let submitted: HashSet<String> = as_object(&body)?.keys().cloned().collect();
    let reveal = write_reveal(&membership.principal, &membership.membership, &submitted);
    Ok((
        StatusCode::CREATED,
        Json(monitor_read(&row, &extras[0], &reveal)),
    ))
}

/// Insert one monitor inside an open transaction, applying the exact
/// validation order of the original `create_monitor`: org-row lock,
/// quota, browser cap, duplicate name, policy/group/agent checks,
/// masked-secret guards, insert, staged re-count, audit + revision.
/// The caller owns the transaction: on `Err` it must roll back (the
/// unique-violation fallback reads `pool` outside the transaction),
/// on `Ok` it commits. Copilot confirm uses this so a confirmed draft
/// goes through the identical SSRF (`parse_create`, done by the
/// caller) / quota / duplicate path as a form submission.
#[allow(clippy::too_many_arguments)]
pub(crate) async fn insert_monitor_in_tx(
    tx: &mut Transaction<'_, Postgres>,
    pool: &PgPool,
    org: &OrgRow,
    input: &CreateInput,
    membership: &CurrentMembership,
    headers: &HeaderMap,
    peer: Option<SocketAddr>,
    trusted_proxy_hosts: &[String],
) -> Result<MonitorRow, ApiError> {
    lock_org_row(tx, org.id).await?;
    let count = monitor_count(&mut **tx, org.id).await?;
    if count >= i64::from(org.max_monitors) {
        return Err(ApiError::bad_request(format!(
            "Monitor limit reached for plan (max {}). Upgrade your plan to add more.",
            org.max_monitors
        )));
    }
    if input.monitor_type == "browser" {
        check_browser_cap(&mut **tx, org.id, &org.plan, None).await?;
    }
    if monitor_name_taken(&mut **tx, org.id, &input.name, None).await? {
        return Err(ApiError::conflict(NAME_TAKEN_DETAIL));
    }
    if let Some(policy_id) = input.escalation_policy_id {
        check_escalation_policy(&mut **tx, org.id, policy_id).await?;
    }
    if let Some(group_id) = input.group_id {
        check_monitor_group(&mut **tx, org.id, group_id).await?;
    }
    if let Some(agent_id) = input.probe_agent_id {
        check_probe_agent(&mut **tx, org.id, agent_id).await?;
    }
    reject_masked_headers_on_create(input.request_headers_json.as_deref())?;
    reject_masked_udp_payload_on_create(input.udp_payload.as_deref())?;

    let regions_json = serde_json::to_string(&input.regions).unwrap_or_default();
    let tags_json = serde_json::to_string(&input.tags).unwrap_or_default();
    let browser_steps_json = input
        .browser_steps
        .as_ref()
        .map(|steps| serde_json::to_string(steps).unwrap_or_default());

    let inserted = QueryBuilder::<Postgres>::new(
        "INSERT INTO monitors (org_id, name, url, method, interval_seconds, \
         timeout_ms, expected_status, keyword, request_headers_json, request_body, \
         json_path_assertion, degraded_threshold_ms, monitor_type, dns_record_type, \
         dns_expected_value, grpc_method, grpc_use_tls, udp_payload, \
         udp_expected_response, browser_steps_json, ssl_expiry_warn_days, \
         escalation_policy_id, probe_agent_id, regions_json, failure_threshold, \
         group_id, tags, is_active) \
         VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, \
         $16, $17, $18, $19, $20, $21, $22, $23, $24, $25, $26, $27, $28) RETURNING ",
    )
    .push(MONITOR_COLUMNS)
    .build_query_as::<MonitorRow>()
    .bind(org.id)
    .bind(&input.name)
    .bind(&input.url)
    .bind(&input.method)
    .bind(input.interval_seconds)
    .bind(input.timeout_ms)
    .bind(input.expected_status)
    .bind(&input.keyword)
    .bind(&input.request_headers_json)
    .bind(&input.request_body)
    .bind(&input.json_path_assertion)
    .bind(input.degraded_threshold_ms)
    .bind(&input.monitor_type)
    .bind(&input.dns_record_type)
    .bind(&input.dns_expected_value)
    .bind(&input.grpc_method)
    .bind(input.grpc_use_tls)
    .bind(&input.udp_payload)
    .bind(&input.udp_expected_response)
    .bind(&browser_steps_json)
    .bind(input.ssl_expiry_warn_days)
    .bind(input.escalation_policy_id)
    .bind(input.probe_agent_id)
    .bind(&regions_json)
    .bind(input.failure_threshold)
    .bind(input.group_id)
    .bind(&tags_json)
    .bind(input.is_active)
    .fetch_one(&mut **tx)
    .await;
    let row = match inserted {
        Ok(row) => row,
        Err(err) if is_unique_violation(&err) => {
            if monitor_name_taken(pool, org.id, &input.name, None).await? {
                return Err(ApiError::conflict(NAME_TAKEN_DETAIL));
            }
            return Err(ApiError::Internal);
        }
        Err(_) => return Err(ApiError::Internal),
    };

    // Safety net: re-count now that this monitor is staged (``>`` —
    // filling the last slot is allowed, overflowing it is not).
    let staged = monitor_count(&mut **tx, org.id).await?;
    if staged > i64::from(org.max_monitors) {
        return Err(ApiError::bad_request(format!(
            "Monitor limit reached for plan (max {}). Upgrade your plan to add more.",
            org.max_monitors
        )));
    }

    let ip = request_client_ip(headers, peer, trusted_proxy_hosts);
    record_audit(
        &mut **tx,
        org.id,
        "monitor.create",
        "monitor",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({"name": row.name, "method": row.method})),
        ip.as_deref(),
    )
    .await?;
    // V11.1: version 1 — the initial configuration snapshot.
    record_revision(
        tx,
        org.id,
        row.id,
        &monitor_snapshot(&row),
        actor_id(&membership.principal),
        "Initial configuration",
    )
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(row)
}

#[derive(Debug, Serialize, ToSchema)]
pub struct MonitorBulkResult {
    pub action: String,
    pub affected: i32,
}

#[utoipa::path(
    post,
    path = "/api/v1/monitors/bulk",
    operation_id = "bulk_monitors",
    request_body(content = serde_json::Value, description = "Bulk monitors request"),
    responses(
        (status = 201, description = "Bulk monitors (API-key callers only)", body = MonitorBulkResult),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires a writer role"),
        (status = 410, description = "Manual bulk monitor actions are deprecated for session callers; use the AI copilot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
/// Bulk monitor actions. UI-only surface (the Terraform provider does
/// not call it), so session-authenticated callers get 410 before any
/// body parsing; API-key callers keep full access.
pub async fn bulk_monitors(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    body: Bytes,
) -> Result<Json<MonitorBulkResult>, ApiError> {
    require_writer(&membership).await?;
    if !membership.principal.is_api_key() {
        return Err(monitors_deprecated());
    }
    let body = parse_json_body(&body)?;
    let obj = as_object(&body)?;
    let action = req_string(&body, "action")?;
    if !["pause", "resume", "assign_group", "add_tag", "delete"].contains(&action.as_str()) {
        return Err(enum_error(
            body_loc("action"),
            "action",
            &["pause", "resume", "assign_group", "add_tag", "delete"],
        ));
    }
    let Some(Value::Array(raw_ids)) = obj.get("monitor_ids") else {
        return Err(validation_error(
            body_loc("monitor_ids"),
            "Field required",
            "missing",
        ));
    };
    if raw_ids.is_empty() {
        return Err(validation_error(
            body_loc("monitor_ids"),
            "List should have at least 1 item after deduplication",
            "too_short",
        ));
    }
    let mut ids: Vec<i32> = Vec::new();
    for item in raw_ids {
        let id = int_value(item).ok_or_else(|| {
            validation_error(
                body_loc("monitor_ids"),
                "Input should be a valid integer",
                "int_type",
            )
        })?;
        if !ids.contains(&id) {
            ids.push(id);
        }
    }
    let group_present = obj.contains_key("group_id");
    let group_id = opt_int(&body, "group_id", None, None)?;
    let tags_present = obj.contains_key("tags");
    let tags_value: Option<Vec<String>> = if tags_present {
        let raw = req_string_array(&body, "tags", Vec::new())?;
        Some(clean_tags(raw)?)
    } else {
        None
    };
    if action == "assign_group" && !group_present {
        return Err(value_error(
            "group_id is required for action 'assign_group'",
        ));
    }
    if action == "add_tag" {
        match &tags_value {
            Some(tags) if !tags.is_empty() => {}
            _ => return Err(value_error("tags is required for action 'add_tag'")),
        }
    }

    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let rows = QueryBuilder::<Postgres>::new("SELECT ")
        .push(MONITOR_COLUMNS)
        .push(" FROM monitors WHERE org_id = $1 AND id = ANY($2)")
        .build_query_as::<MonitorRow>()
        .bind(org_id)
        .bind(&ids)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
    if rows.len() != ids.len() {
        return Err(ApiError::not_found(MONITOR_NOT_FOUND));
    }
    if action == "assign_group" {
        if let Some(group_id) = group_id {
            check_monitor_group(pool, org_id, group_id).await?;
        }
    }

    let mut tx = begin(pool).await?;
    match action.as_str() {
        "pause" => {
            sqlx::query("UPDATE monitors SET is_active = FALSE WHERE org_id = $1 AND id = ANY($2)")
                .bind(org_id)
                .bind(&ids)
                .execute(&mut *tx)
                .await
                .map_err(|_| ApiError::Internal)?;
        }
        "resume" => {
            sqlx::query("UPDATE monitors SET is_active = TRUE WHERE org_id = $1 AND id = ANY($2)")
                .bind(org_id)
                .bind(&ids)
                .execute(&mut *tx)
                .await
                .map_err(|_| ApiError::Internal)?;
        }
        "assign_group" => {
            sqlx::query("UPDATE monitors SET group_id = $3 WHERE org_id = $1 AND id = ANY($2)")
                .bind(org_id)
                .bind(&ids)
                .bind(group_id)
                .execute(&mut *tx)
                .await
                .map_err(|_| ApiError::Internal)?;
        }
        "add_tag" => {
            let new_tags = tags_value.clone().unwrap_or_default();
            for row in &rows {
                let mut merged = parse_tags(row.tags.as_deref());
                for tag in &new_tags {
                    if !merged.contains(tag) {
                        merged.push(tag.clone());
                    }
                }
                sqlx::query("UPDATE monitors SET tags = $3 WHERE id = $1 AND org_id = $2")
                    .bind(row.id)
                    .bind(org_id)
                    .bind(serde_json::to_string(&merged).unwrap_or_default())
                    .execute(&mut *tx)
                    .await
                    .map_err(|_| ApiError::Internal)?;
            }
        }
        "delete" => {
            sqlx::query("DELETE FROM monitors WHERE org_id = $1 AND id = ANY($2)")
                .bind(org_id)
                .bind(&ids)
                .execute(&mut *tx)
                .await
                .map_err(|_| ApiError::Internal)?;
        }
        _ => unreachable!("action validated above"),
    }

    let mut metadata = json!({
        "action": action,
        "count": rows.len(),
        "monitor_ids": ids,
    });
    if action == "assign_group" {
        metadata["group_id"] = group_id.into();
    } else if action == "add_tag" {
        metadata["tags"] = Value::Array(
            tags_value
                .unwrap_or_default()
                .into_iter()
                .map(Value::String)
                .collect(),
        );
    }
    let ip = request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts);
    record_audit(
        &mut *tx,
        org_id,
        "monitor.bulk",
        "monitor",
        None,
        actor_id(&membership.principal),
        Some(&metadata),
        ip.as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(MonitorBulkResult {
        action,
        affected: rows.len() as i32,
    }))
}

#[utoipa::path(
    get,
    path = "/api/v1/monitors/{monitor_id}",
    operation_id = "get_monitor",
    params(
        ("monitor_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Get monitor", body = MonitorRead),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn get_monitor(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(monitor_id): Path<i32>,
) -> Result<Json<MonitorRead>, ApiError> {
    let pool = state.require_pool()?;
    let row = get_org_monitor(pool, membership.membership.org_id, monitor_id).await?;
    let extras = attach_extras(pool, std::slice::from_ref(&row)).await?;
    let reveal = read_reveal(&membership.principal, &membership.membership);
    Ok(Json(monitor_read(&row, &extras[0], &reveal)))
}

/// Shared PATCH core for the form handler and the copilot `update_monitor`
/// intent: effective-row validation, pre-write checks, the `QueryBuilder`
/// UPDATE, and a revision staged only when `changed_fields` is non-empty.
/// Runs inside the caller's transaction; the caller commits or rolls back.
/// A `NotFound(MONITOR_NOT_FOUND)` result means the row vanished (or was
/// never the caller's) inside the transaction — callers map it as they see
/// fit (the form handler propagates it as 404; the copilot path turns it
/// into a 422 `target_not_found`).
#[allow(clippy::too_many_arguments)]
pub(crate) async fn update_monitor_in_tx(
    tx: &mut Transaction<'_, Postgres>,
    pool: &PgPool,
    ssrf: &SsrfConfig,
    org_id: i32,
    actor: Option<i32>,
    row: MonitorRow,
    mut updates: Map<String, Value>,
) -> Result<MonitorRow, ApiError> {
    let monitor_id = row.id;

    // Effective-row validation (patch over stored values), mirroring
    // Python's `update_monitor` — the patch alone cannot see a type/url
    // switch that leaves the other field untouched.
    let effective_type = updates
        .get("monitor_type")
        .and_then(Value::as_str)
        .unwrap_or(&row.monitor_type)
        .to_string();
    let effective_url = updates
        .get("url")
        .and_then(Value::as_str)
        .unwrap_or(&row.url)
        .to_string();
    if effective_type == "dns" {
        if !valid_dns_hostname(&effective_url) {
            return Err(value_error(
                "DNS monitors require a valid hostname (e.g. example.com — no spaces, port or path)",
            ));
        }
    } else {
        updates.insert(
            "dns_record_type".into(),
            Value::String(DNS_DEFAULT_RECORD_TYPE.into()),
        );
        updates.insert("dns_expected_value".into(), Value::Null);
    }
    if effective_type == "tcp" && !valid_tcp_target(&effective_url) {
        return Err(value_error(
            "TCP monitors require a host:port target (e.g. db.example.com:5432)",
        ));
    }
    if effective_type == "grpc" {
        if !valid_host_port(&effective_url) {
            return Err(value_error(
                "gRPC monitors require a host:port target (e.g. api.example.com:443)",
            ));
        }
        let effective_method = match updates.get("grpc_method") {
            Some(value) => value.as_str(),
            None => row.grpc_method.as_deref(),
        };
        if !valid_grpc_method(effective_method) {
            return Err(value_error(
                "gRPC monitors require a grpc_method in \"Service/Method\" form (e.g. health.v1.Health/Check)",
            ));
        }
        updates.insert("udp_payload".into(), Value::Null);
        updates.insert("udp_expected_response".into(), Value::Null);
    } else if effective_type == "udp" {
        if !valid_host_port(&effective_url) {
            return Err(value_error(
                "UDP monitors require a host:port target (e.g. dns.example.com:53)",
            ));
        }
        updates.insert("grpc_method".into(), Value::Null);
        updates.insert("grpc_use_tls".into(), Value::Null);
    } else {
        updates.insert("grpc_method".into(), Value::Null);
        updates.insert("grpc_use_tls".into(), Value::Null);
        updates.insert("udp_payload".into(), Value::Null);
        updates.insert("udp_expected_response".into(), Value::Null);
    }
    if effective_type == "browser" {
        let effective_steps: Option<Value> = match updates.get("browser_steps") {
            Some(Value::Array(items)) => Some(Value::Array(items.clone())),
            Some(_) => None,
            None => parse_browser_steps(row.browser_steps_json.as_deref()),
        };
        let Some(Value::Array(steps)) = effective_steps else {
            return Err(value_error("Browser monitors require at least one step"));
        };
        let effective_timeout = updates
            .get("timeout_ms")
            .and_then(Value::as_i64)
            .map(|n| n as i32)
            .unwrap_or(row.timeout_ms);
        validate_browser_step_dicts(&steps, Some(effective_timeout), ssrf)?;
        let effective_interval = updates
            .get("interval_seconds")
            .and_then(Value::as_i64)
            .map(|n| n as i32)
            .unwrap_or(row.interval_seconds);
        if effective_interval < 60 {
            return Err(value_error(
                "Browser monitors require an interval of at least 60 seconds",
            ));
        }
        let effective_regions: Vec<String> = match updates.get("regions") {
            Some(Value::Array(items)) => items
                .iter()
                .filter_map(Value::as_str)
                .map(str::to_string)
                .collect(),
            _ => parse_regions(row.regions_json.as_deref()),
        };
        if effective_regions != ["us-east"] {
            return Err(value_error(
                "Browser monitors currently run only in \"us-east\"",
            ));
        }
    } else {
        updates.insert("browser_steps".into(), Value::Null);
    }
    if effective_type == "browser" && row.monitor_type != "browser" {
        let plan: String = sqlx::query_scalar("SELECT plan FROM organizations WHERE id = $1")
            .bind(org_id)
            .fetch_one(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
        let mut cap_tx = begin(pool).await?;
        lock_org_row(&mut cap_tx, org_id).await?;
        check_browser_cap(&mut *cap_tx, org_id, &plan, Some(row.id)).await?;
        cap_tx.rollback().await.map_err(|_| ApiError::Internal)?;
    }
    let effective_agent_id: Option<i32> = match updates.get("probe_agent_id") {
        Some(value) => int_value(value),
        None => row.probe_agent_id,
    };
    if matches!(effective_type.as_str(), "dns" | "grpc" | "udp" | "browser")
        && effective_agent_id.is_some()
    {
        return Err(value_error(format!(
            "{} monitors cannot be assigned to a probe agent (only http/tcp monitors can in V16)",
            effective_type.to_uppercase()
        )));
    }
    if let Some(value) = updates.get("probe_agent_id") {
        if let Some(agent_id) = int_value(value) {
            check_probe_agent(pool, org_id, agent_id).await?;
        }
    }
    if effective_agent_id.is_none()
        && (updates.contains_key("url") || updates.contains_key("probe_agent_id"))
    {
        let resolver = SystemResolver;
        let result = match effective_type.as_str() {
            "http" | "browser" => validate_http_url(ssrf, &resolver, &effective_url),
            "tcp" | "grpc" | "udp" => validate_tcp_target(ssrf, &resolver, &effective_url),
            "dns" => validate_dns_hostname(ssrf, &resolver, &effective_url),
            _ => Ok(()),
        };
        result.map_err(ssrf_error)?;
    }
    if let Some(value) = updates.get("escalation_policy_id") {
        if let Some(policy_id) = int_value(value) {
            check_escalation_policy(pool, org_id, policy_id).await?;
        }
    }
    if let Some(value) = updates.get("group_id") {
        if let Some(group_id) = int_value(value) {
            check_monitor_group(pool, org_id, group_id).await?;
        }
    }
    let name_contested = updates
        .get("name")
        .and_then(Value::as_str)
        .is_some_and(|name| name != row.name);
    if name_contested {
        let new_name = updates["name"].as_str().unwrap_or_default();
        if monitor_name_taken(pool, org_id, new_name, Some(row.id)).await? {
            return Err(ApiError::conflict(NAME_TAKEN_DETAIL));
        }
    }
    preserve_masked_headers(&mut updates, row.request_headers_json.as_deref());
    preserve_masked_udp_payload(&mut updates);

    let mut qb = QueryBuilder::<Postgres>::new("UPDATE monitors SET ");
    let mut first = true;
    for (field, column, kind) in UPDATE_COLUMNS {
        let Some(value) = updates.get(*field) else {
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
    let updated = qb
        .build_query_as::<MonitorRow>()
        .fetch_optional(&mut **tx)
        .await
        .map_err(|err| {
            if is_unique_violation(&err) {
                ApiError::conflict(NAME_TAKEN_DETAIL)
            } else {
                ApiError::Internal
            }
        })?;
    let Some(updated) = updated else {
        return Err(ApiError::not_found(MONITOR_NOT_FOUND));
    };
    let before = monitor_snapshot(&row);
    let after = monitor_snapshot(&updated);
    let changed = changed_fields(&before, &after);
    if !changed.is_empty() {
        let summary = update_change_summary(&changed);
        match record_revision(&mut *tx, org_id, monitor_id, &after, actor, &summary).await {
            Ok(_) => {}
            Err(RevisionInsertError::UniqueViolation) => {
                if name_contested
                    && monitor_name_taken(
                        pool,
                        org_id,
                        updates["name"].as_str().unwrap_or_default(),
                        Some(row.id),
                    )
                    .await?
                {
                    return Err(ApiError::conflict(NAME_TAKEN_DETAIL));
                }
                return Err(ApiError::conflict(REVISION_CONFLICT_DETAIL));
            }
            Err(RevisionInsertError::Internal) => return Err(ApiError::Internal),
        }
    }
    Ok(updated)
}

#[utoipa::path(
    patch,
    path = "/api/v1/monitors/{monitor_id}",
    operation_id = "update_monitor",
    params(
        ("monitor_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Update monitor request"),
    responses(
        (status = 200, description = "Update monitor (API-key callers only)", body = MonitorRead),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Resource not found"),
        (status = 410, description = "Manual monitor edits are deprecated for session callers; use the AI copilot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn update_monitor(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(monitor_id): Path<i32>,
    body: Bytes,
) -> Result<Json<MonitorRead>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let row = get_org_monitor(pool, org_id, monitor_id).await?;
    // 404-first above, then refuse session writes: no body parsing,
    // update, or audit row follows on the 410 path.
    if !membership.principal.is_api_key() {
        return Err(monitors_deprecated());
    }
    let body = parse_json_body(&body)?;
    let updates = parse_update(&body, &state.config.ssrf)?;
    let mut tx = begin(pool).await?;
    let updated = match update_monitor_in_tx(
        &mut tx,
        pool,
        &state.config.ssrf,
        org_id,
        actor_id(&membership.principal),
        row,
        updates,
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
    let submitted: HashSet<String> = as_object(&body)?.keys().cloned().collect();
    let reveal = write_reveal(&membership.principal, &membership.membership, &submitted);
    Ok(Json(monitor_read(&updated, &extras[0], &reveal)))
}

/// Columns writable via PATCH, with their bind kind. Each entry is
/// (API field name, SQL column, bind kind): the JSON-text columns store
/// serialized JSON, and `regions`/`browser_steps` are the API names of
/// `regions_json`/`browser_steps_json` (the `tags` column is literally
/// named `tags`).
pub(crate) const UPDATE_COLUMNS: &[(&str, &str, UpdateKind)] = &[
    ("name", "name", UpdateKind::Text),
    ("url", "url", UpdateKind::Text),
    ("method", "method", UpdateKind::Text),
    ("interval_seconds", "interval_seconds", UpdateKind::Int),
    ("timeout_ms", "timeout_ms", UpdateKind::Int),
    ("expected_status", "expected_status", UpdateKind::Int),
    ("keyword", "keyword", UpdateKind::Text),
    ("monitor_type", "monitor_type", UpdateKind::Text),
    ("dns_record_type", "dns_record_type", UpdateKind::Text),
    ("dns_expected_value", "dns_expected_value", UpdateKind::Text),
    ("grpc_method", "grpc_method", UpdateKind::Text),
    ("grpc_use_tls", "grpc_use_tls", UpdateKind::Bool),
    ("udp_payload", "udp_payload", UpdateKind::Text),
    (
        "udp_expected_response",
        "udp_expected_response",
        UpdateKind::Text,
    ),
    ("browser_steps", "browser_steps_json", UpdateKind::JsonText),
    (
        "ssl_expiry_warn_days",
        "ssl_expiry_warn_days",
        UpdateKind::Int,
    ),
    (
        "request_headers_json",
        "request_headers_json",
        UpdateKind::Text,
    ),
    ("request_body", "request_body", UpdateKind::Text),
    (
        "json_path_assertion",
        "json_path_assertion",
        UpdateKind::Text,
    ),
    (
        "degraded_threshold_ms",
        "degraded_threshold_ms",
        UpdateKind::Int,
    ),
    (
        "escalation_policy_id",
        "escalation_policy_id",
        UpdateKind::Int,
    ),
    ("probe_agent_id", "probe_agent_id", UpdateKind::Int),
    ("failure_threshold", "failure_threshold", UpdateKind::Int),
    ("group_id", "group_id", UpdateKind::Int),
    ("is_active", "is_active", UpdateKind::Bool),
    ("regions", "regions_json", UpdateKind::JsonText),
    ("tags", "tags", UpdateKind::JsonText),
];

#[derive(Clone, Copy)]
pub(crate) enum UpdateKind {
    Text,
    Int,
    Bool,
    JsonText,
}

pub(crate) fn push_update_value(qb: &mut QueryBuilder<Postgres>, kind: UpdateKind, value: &Value) {
    match (kind, value) {
        (UpdateKind::Text, Value::String(text)) => {
            qb.push_bind(text.clone());
        }
        (UpdateKind::Text, _) => {
            qb.push_bind::<Option<String>>(None);
        }
        (UpdateKind::Int, Value::Number(number)) => {
            qb.push_bind(number.as_i64().and_then(|n| i32::try_from(n).ok()));
        }
        (UpdateKind::Int, _) => {
            qb.push_bind::<Option<i32>>(None);
        }
        (UpdateKind::Bool, Value::Bool(flag)) => {
            qb.push_bind(flag);
        }
        (UpdateKind::Bool, _) => {
            qb.push_bind::<Option<bool>>(None);
        }
        (UpdateKind::JsonText, Value::Array(items)) => {
            qb.push_bind(serde_json::to_string(&Value::Array(items.clone())).ok());
        }
        (UpdateKind::JsonText, _) => {
            qb.push_bind::<Option<String>>(None);
        }
    }
}

#[utoipa::path(
    delete,
    path = "/api/v1/monitors/{monitor_id}",
    operation_id = "delete_monitor",
    params(
        ("monitor_id" = i32, Path),
    ),
    responses(
        (status = 204, description = "Delete monitor (API-key callers only)"),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Resource not found"),
        (status = 410, description = "Manual monitor deletion is deprecated for session callers; use the AI copilot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn delete_monitor(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(monitor_id): Path<i32>,
) -> Result<StatusCode, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let row = get_org_monitor(pool, org_id, monitor_id).await?;
    // 404-first above, then refuse session writes: no transaction,
    // delete, or audit row follows on the 410 path.
    if !membership.principal.is_api_key() {
        return Err(monitors_deprecated());
    }
    let mut tx = begin(pool).await?;
    let ip = request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts);
    if let Err(err) = delete_monitor_in_tx(
        &mut tx,
        org_id,
        actor_id(&membership.principal),
        &row,
        ip.as_deref(),
    )
    .await
    {
        let _ = tx.rollback().await;
        return Err(err);
    }
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

/// Shared delete core for the form handler and the copilot
/// `delete_monitor` intent: audit row, then the org-scoped DELETE.
/// Child rows (check_results, browser_runs, incidents) fall through the
/// DB's `ON DELETE CASCADE`. Runs inside the caller's transaction.
pub(crate) async fn delete_monitor_in_tx(
    tx: &mut Transaction<'_, Postgres>,
    org_id: i32,
    actor: Option<i32>,
    row: &MonitorRow,
    ip: Option<&str>,
) -> Result<(), ApiError> {
    record_audit(
        &mut **tx,
        org_id,
        "monitor.delete",
        "monitor",
        Some(&row.id.to_string()),
        actor,
        Some(&json!({"name": row.name})),
        ip,
    )
    .await?;
    sqlx::query("DELETE FROM monitors WHERE id = $1 AND org_id = $2")
        .bind(row.id)
        .bind(org_id)
        .execute(&mut **tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    Ok(())
}

#[derive(Debug, FromRow, Serialize, ToSchema)]
pub struct CheckResultRead {
    pub id: i32,
    pub monitor_id: i32,
    pub status: String,
    pub region: String,
    pub latency_ms: Option<i32>,
    pub status_code: Option<i32>,
    pub error_message: Option<String>,
    pub assertion_error: Option<String>,
    pub ssl_expiry_days: Option<i32>,
    pub checked_at: DateTime<Utc>,
}

/// One probed region, before persistence.
struct ProbeOutcome {
    status: &'static str,
    latency_ms: Option<i32>,
    status_code: Option<i32>,
    error_message: Option<String>,
    assertion_error: Option<String>,
    ssl_expiry_days: Option<i32>,
}

fn outcome_down(latency_ms: Option<i32>, error: impl Into<String>) -> ProbeOutcome {
    ProbeOutcome {
        status: "down",
        latency_ms,
        status_code: None,
        error_message: Some(error.into()),
        assertion_error: None,
        ssl_expiry_days: None,
    }
}

fn elapsed_ms(started: Instant) -> i32 {
    i32::try_from(started.elapsed().as_millis()).unwrap_or(i32::MAX)
}

const MAX_HTTP_BODY_BYTES: usize = 1 << 20; // 1 MiB, mirrors worker MAX_HTTP_BODY_BYTES
const MAX_REDIRECTS: usize = 10;
const REDIRECT_STATUSES: [u16; 5] = [301, 302, 303, 307, 308];
const SENSITIVE_REDIRECT_HEADERS: [&str; 4] = [
    "authorization",
    "cookie",
    "proxy-authorization",
    "x-api-key",
];

/// Mirror of `worker.evaluate_json_assertion`: dot-notation
/// `path=value` against a JSON body. Returns `Some(error)` on failure,
/// `None` when the assertion passes.
fn evaluate_json_assertion(body: &str, assertion: &str) -> Option<String> {
    let Some((raw_path, raw_expected)) = assertion.split_once('=') else {
        return Some(format!(
            "Invalid assertion '{assertion}' (expected path=value, e.g. status=ok or data.healthy=true)"
        ));
    };
    let path = raw_path.trim();
    let expected = raw_expected.trim();
    if path.is_empty() {
        return Some(format!("Invalid assertion '{assertion}' (empty path)"));
    }
    let data: Value = match serde_json::from_str(body) {
        Ok(value) => value,
        Err(_) => {
            return Some(format!(
                "Assertion '{assertion}' failed: response body is not valid JSON"
            ))
        }
    };
    let mut current: &Value = &data;
    for segment in path.split('.') {
        match current {
            Value::Object(map) if map.contains_key(segment) => {
                current = map.get(segment).expect("key checked above");
            }
            Value::Array(items)
                if segment.chars().all(|c| c.is_ascii_digit())
                    && segment.parse::<usize>().is_ok_and(|idx| idx < items.len()) =>
            {
                current = &items[segment.parse::<usize>().expect("digit checked above")];
            }
            _ => {
                return Some(format!(
                    "Assertion '{assertion}' failed: path '{path}' not found in response"
                ))
            }
        }
    }
    let actual_str = match current {
        Value::Bool(true) => "true".to_string(),
        Value::Bool(false) => "false".to_string(),
        Value::Object(_) | Value::Array(_) => serde_json::to_string(current).unwrap_or_default(),
        Value::Null => "None".to_string(),
        Value::String(text) => text.clone(),
        Value::Number(number) => number.to_string(),
    };
    if actual_str != expected {
        return Some(format!(
            "Assertion '{assertion}' failed: got '{actual_str}'"
        ));
    }
    None
}

fn dns_hostname(url: &str) -> Option<String> {
    // Mirror of `worker._dns_hostname`: bare hostname, or a URL with only a
    // hostname (no path/query/fragment/userinfo/port).
    let raw = url.trim();
    if raw.is_empty() || raw.chars().any(|c| c.is_whitespace()) {
        return None;
    }
    let host = if raw.contains("://") {
        let parsed = url::Url::parse(raw).ok()?;
        if !parsed.path().is_empty() && parsed.path() != "/" {
            return None;
        }
        if !parsed.query().is_none() || !parsed.fragment().is_none() {
            return None;
        }
        if !parsed.username().is_empty() || !parsed.password().is_none() {
            return None;
        }
        if parsed.port().is_some() {
            return None;
        }
        parsed.host_str()?.to_string()
    } else {
        if raw.chars().any(|c| "/?#@:[]\\".contains(c)) {
            return None;
        }
        raw.to_string()
    };
    let host = host.strip_suffix('.').unwrap_or(&host).to_string();
    if host.is_empty() {
        None
    } else {
        Some(host)
    }
}

async fn probe_http(row: &MonitorRow, ssrf: &SsrfConfig) -> ProbeOutcome {
    let started = Instant::now();
    let timeout = Duration::from_millis(row.timeout_ms.max(100) as u64);
    let mut current_headers: Vec<(String, String)> = Vec::new();
    if let Some(document) = parse_header_document(row.request_headers_json.as_deref()) {
        for (key, value) in &document {
            if let Some(text) = value.as_str() {
                current_headers.push((key.clone(), text.to_string()));
            }
        }
    }
    let mut current_url = row.url.clone();
    let mut current_method = row.method.clone();
    let mut current_content: Option<String> = row.request_body.clone();
    for hop in 0..=MAX_REDIRECTS {
        // Connect-time SSRF pinning per hop (issue #62): resolve and
        // validate the current target, then dial the validated IP via
        // `ClientBuilder::resolve` so the original Host/SNI survive.
        // A redirect to a non-public target fails here, never follows.
        let (pinned_url, host_header, _sni) = match pin_http_url(ssrf, &current_url).await {
            Ok(pinned) => pinned,
            Err(err) => {
                return outcome_down(Some(elapsed_ms(started)), format!("SSRFBlocked: {err}"))
            }
        };
        let mut builder = reqwest::Client::builder()
            .timeout(timeout)
            .no_proxy()
            .redirect(reqwest::redirect::Policy::none());
        let pinned = host_header.is_some();
        if pinned {
            let Ok(parsed_pinned) = url::Url::parse(&pinned_url) else {
                return outcome_down(Some(elapsed_ms(started)), "SSRFBlocked: invalid pinned URL");
            };
            let Some(pinned_ip) = parsed_pinned
                .host_str()
                .and_then(|text| text.parse::<IpAddr>().ok())
            else {
                return outcome_down(
                    Some(elapsed_ms(started)),
                    "SSRFBlocked: pinned target is not an IP address",
                );
            };
            let Ok(parsed_current) = url::Url::parse(&current_url) else {
                return outcome_down(
                    Some(elapsed_ms(started)),
                    "SSRFBlocked: invalid monitor URL",
                );
            };
            let Some(domain) = parsed_current.host_str() else {
                return outcome_down(
                    Some(elapsed_ms(started)),
                    "SSRFBlocked: monitor URL has no host",
                );
            };
            let Some(port) = parsed_current.port_or_known_default() else {
                return outcome_down(
                    Some(elapsed_ms(started)),
                    "SSRFBlocked: monitor URL has no port",
                );
            };
            builder = builder.resolve(domain, SocketAddr::new(pinned_ip, port));
        }
        let client = match builder.build() {
            Ok(client) => client,
            Err(err) => return outcome_down(None, format!("HTTP client error: {err}")),
        };
        let mut request = client.request(
            reqwest::Method::from_bytes(current_method.as_bytes()).unwrap_or(reqwest::Method::GET),
            &current_url,
        );
        for (key, value) in &current_headers {
            request = request.header(key, value);
        }
        if let Some(body) = &current_content {
            request = request.body(body.clone());
        }
        let mut response = match request.send().await {
            Ok(response) => response,
            Err(err) => {
                return outcome_down(Some(elapsed_ms(started)), format!("RequestError: {err}"))
            }
        };
        let status_code = response.status().as_u16() as i32;
        let location = response
            .headers()
            .get("location")
            .and_then(|value| value.to_str().ok())
            .map(str::to_string);
        if REDIRECT_STATUSES.contains(&(status_code as u16)) && hop < MAX_REDIRECTS {
            if let Some(next_location) = location {
                // Redirect hop: close without reading the body, rewrite
                // method/body per 303 / 301-302-POST, strip sensitive
                // headers on cross-host or https->http hops, then loop so
                // the next URL is pinned and validated in turn.
                let hop_status = status_code as u16;
                let next_url = match url::Url::parse(&current_url)
                    .ok()
                    .and_then(|base| base.join(&next_location).ok())
                {
                    Some(next_url) => next_url.to_string(),
                    None => {
                        return ProbeOutcome {
                            status: "down",
                            latency_ms: Some(elapsed_ms(started)),
                            status_code: Some(status_code),
                            error_message: Some(format!(
                                "Redirect target '{next_location}' is not a valid URL"
                            )),
                            assertion_error: None,
                            ssl_expiry_days: None,
                        }
                    }
                };
                let upper = current_method.to_ascii_uppercase();
                if (hop_status == 303 && upper != "HEAD")
                    || ((hop_status == 301 || hop_status == 302) && upper == "POST")
                {
                    current_method = "GET".to_string();
                    current_content = None;
                    current_headers.retain(|(key, _)| {
                        !matches!(
                            key.to_ascii_lowercase().as_str(),
                            "content-length" | "content-type"
                        )
                    });
                }
                let (Some(current_parsed), Some(next_parsed)) = (
                    url::Url::parse(&current_url).ok(),
                    url::Url::parse(&next_url).ok(),
                ) else {
                    return outcome_down(Some(elapsed_ms(started)), "Invalid redirect target");
                };
                let cross_host = !current_parsed
                    .host_str()
                    .unwrap_or_default()
                    .eq_ignore_ascii_case(next_parsed.host_str().unwrap_or_default());
                let downgrade =
                    current_parsed.scheme() == "https" && next_parsed.scheme() == "http";
                if cross_host || downgrade {
                    current_headers.retain(|(key, _)| {
                        !SENSITIVE_REDIRECT_HEADERS.contains(&key.to_ascii_lowercase().as_str())
                    });
                }
                current_url = next_url;
                continue;
            }
        }
        // Final response: bounded body read (1 MiB cap + deadline).
        let mut buf: Vec<u8> = Vec::new();
        let mut body_error: Option<String> = None;
        loop {
            if started.elapsed() > timeout {
                body_error = Some(format!(
                    "BodyReadTimeoutError: response body read exceeded the {}s deadline",
                    timeout.as_secs_f64()
                ));
                break;
            }
            match response.chunk().await {
                Ok(Some(chunk)) => {
                    if buf.len() + chunk.len() > MAX_HTTP_BODY_BYTES {
                        body_error = Some(format!(
                            "BodyTooLargeError: response body exceeded the {MAX_HTTP_BODY_BYTES}-byte cap"
                        ));
                        break;
                    }
                    buf.extend_from_slice(&chunk);
                }
                Ok(None) => break,
                Err(err) => {
                    body_error = Some(format!("RequestError: {err}"));
                    break;
                }
            }
        }
        let latency_ms = elapsed_ms(started);
        if let Some(message) = body_error {
            return ProbeOutcome {
                status: "down",
                latency_ms: Some(latency_ms),
                status_code: Some(status_code),
                error_message: Some(message),
                assertion_error: None,
                ssl_expiry_days: None,
            };
        }
        let body_text = String::from_utf8_lossy(&buf).into_owned();
        let mut ok = status_code == row.expected_status;
        let mut error: Option<String> = None;
        let mut assertion_error: Option<String> = None;
        if !ok {
            error = Some(format!(
                "Expected status {}, got {status_code}",
                row.expected_status
            ));
        } else if let Some(keyword) = &row.keyword {
            if !keyword.is_empty() && !body_text.contains(keyword.as_str()) {
                ok = false;
                error = Some(format!("Keyword '{keyword}' not found in response body"));
            }
        } else if let Some(assertion) = &row.json_path_assertion {
            if let Some(assertion_error_text) = evaluate_json_assertion(&body_text, assertion) {
                ok = false;
                assertion_error = Some(assertion_error_text.clone());
                error = Some(assertion_error_text);
            }
        }
        // TLS-expiry probing and gRPC unary calls stay worker-side in
        // Phase 3a; a latency breach degrades an otherwise passing
        // check, mirroring `_http_check`.
        return if ok {
            if let Some(threshold) = row.degraded_threshold_ms {
                if latency_ms > threshold {
                    return ProbeOutcome {
                        status: "degraded",
                        latency_ms: Some(latency_ms),
                        status_code: Some(status_code),
                        error_message: None,
                        assertion_error: None,
                        ssl_expiry_days: None,
                    };
                }
            }
            ProbeOutcome {
                status: "up",
                latency_ms: Some(latency_ms),
                status_code: Some(status_code),
                error_message: None,
                assertion_error: None,
                ssl_expiry_days: None,
            }
        } else {
            ProbeOutcome {
                status: "down",
                latency_ms: Some(latency_ms),
                status_code: Some(status_code),
                error_message: error,
                assertion_error,
                ssl_expiry_days: None,
            }
        };
    }
    outcome_down(
        Some(elapsed_ms(started)),
        format!("Exceeded {MAX_REDIRECTS} redirects"),
    )
}

fn parse_host_port(target: &str) -> Option<(String, u16)> {
    // Mirror of `worker._parse_host_port` / `rpartition(':')` parsing.
    let (host, port_str) = target.rsplit_once(':')?;
    if host.is_empty() {
        return None;
    }
    let port: u16 = port_str.parse().ok()?;
    if !(1..=65535).contains(&port) {
        return None;
    }
    Some((host.to_string(), port))
}

async fn probe_tcp(row: &MonitorRow, ssrf: &SsrfConfig) -> ProbeOutcome {
    let started = Instant::now();
    let timeout = Duration::from_millis(row.timeout_ms.max(100) as u64);
    let Some((host, port)) = parse_host_port(&row.url) else {
        return outcome_down(
            None,
            format!("Invalid TCP target '{}' (expected host:port)", row.url),
        );
    };
    let pinned = match validated_tcp_ip(ssrf, &host, port).await {
        Ok(pinned) => pinned,
        Err(err) => {
            return outcome_down(None, format!("SSRFBlocked: {err}"));
        }
    };
    let Ok(pinned_addr) = pinned.parse::<IpAddr>().map(|ip| SocketAddr::new(ip, port)) else {
        return outcome_down(None, "SSRFBlocked: invalid pinned address".to_string());
    };
    let result = tokio::task::spawn_blocking(move || -> Result<(), String> {
        TcpStream::connect_timeout(&pinned_addr, timeout)
            .map(|_| ())
            .map_err(|err| err.to_string())
    })
    .await;
    match result {
        Ok(Ok(())) => ProbeOutcome {
            status: "up",
            latency_ms: Some(elapsed_ms(started)),
            status_code: None,
            error_message: None,
            assertion_error: None,
            ssl_expiry_days: None,
        },
        Ok(Err(message)) => outcome_down(Some(elapsed_ms(started)), message),
        Err(_) => outcome_down(Some(elapsed_ms(started)), "TCP probe task failed"),
    }
}

async fn probe_dns(row: &MonitorRow, ssrf: &SsrfConfig) -> ProbeOutcome {
    let started = Instant::now();
    let Some(hostname) = dns_hostname(&row.url) else {
        return outcome_down(
            None,
            format!(
                "Invalid DNS target '{}' (expected a hostname, e.g. example.com)",
                row.url
            ),
        );
    };
    let record_type = row.dns_record_type.to_ascii_uppercase();
    if !matches!(record_type.as_str(), "A" | "AAAA") {
        return outcome_down(
            None,
            format!(
                "DNS record type {record_type} is not supported by check-now (A and AAAA only)"
            ),
        );
    }
    let host_for_resolve = hostname.clone();
    let resolved = tokio::task::spawn_blocking(move || -> Result<Vec<String>, String> {
        (host_for_resolve.as_str(), 0u16)
            .to_socket_addrs()
            .map_err(|err| err.to_string())
            .map(|addrs| addrs.map(|addr| addr.ip().to_string()).collect::<Vec<_>>())
    })
    .await;
    let latency_ms = elapsed_ms(started);
    let answers = match resolved {
        Ok(Ok(answers)) if !answers.is_empty() => answers,
        _ => {
            return outcome_down(
                Some(latency_ms),
                format!("DNS lookup failed for {hostname} ({record_type})"),
            )
        }
    };
    if let Err(err) = assess_dns_resolution(ssrf, &hostname, &record_type, &answers) {
        return outcome_down(Some(latency_ms), format!("SSRFBlocked: {err}"));
    }
    if let Some(expected) = &row.dns_expected_value {
        let expected = expected.trim();
        if !expected.is_empty()
            && !answers.iter().any(|answer| {
                answer
                    .to_ascii_lowercase()
                    .contains(&expected.to_ascii_lowercase())
            })
        {
            let shown = answers
                .iter()
                .take(5)
                .cloned()
                .collect::<Vec<_>>()
                .join(", ");
            let shown = if shown.chars().count() > 250 {
                let truncated: String = shown.chars().take(247).collect();
                format!("{truncated}…")
            } else {
                shown
            };
            return ProbeOutcome {
                status: "down",
                latency_ms: Some(latency_ms),
                status_code: None,
                error_message: Some(format!(
                    "DNS {record_type} answer for {hostname} did not contain expected value '{expected}' (answers: {shown})"
                )),
                assertion_error: None,
                ssl_expiry_days: None,
            };
        }
    }
    if let Some(threshold) = row.degraded_threshold_ms {
        if latency_ms > threshold {
            return ProbeOutcome {
                status: "degraded",
                latency_ms: Some(latency_ms),
                status_code: None,
                error_message: None,
                assertion_error: None,
                ssl_expiry_days: None,
            };
        }
    }
    ProbeOutcome {
        status: "up",
        latency_ms: Some(latency_ms),
        status_code: None,
        error_message: None,
        assertion_error: None,
        ssl_expiry_days: None,
    }
}

async fn probe_udp(row: &MonitorRow, ssrf: &SsrfConfig) -> ProbeOutcome {
    let started = Instant::now();
    let Some((host, port)) = parse_host_port(&row.url) else {
        return outcome_down(
            None,
            format!("Invalid UDP target '{}' (expected host:port)", row.url),
        );
    };
    let pinned = match validated_tcp_ip(ssrf, &host, port).await {
        Ok(pinned) => pinned,
        Err(err) => {
            return outcome_down(None, format!("SSRFBlocked: {err}"));
        }
    };
    let payload = row.udp_payload.clone().unwrap_or_default();
    let expected = row.udp_expected_response.clone();
    let timeout = Duration::from_millis(row.timeout_ms.max(100) as u64);
    let Ok(pinned_addr) = pinned.parse::<IpAddr>().map(|ip| SocketAddr::new(ip, port)) else {
        return outcome_down(None, "SSRFBlocked: invalid pinned address".to_string());
    };
    let result = tokio::task::spawn_blocking(move || -> Result<String, String> {
        let socket = UdpSocket::bind("0.0.0.0:0").map_err(|err| err.to_string())?;
        socket
            .set_read_timeout(Some(timeout))
            .map_err(|err| err.to_string())?;
        socket
            .set_write_timeout(Some(timeout))
            .map_err(|err| err.to_string())?;
        socket
            .send_to(payload.as_bytes(), pinned_addr)
            .map_err(|err| err.to_string())?;
        let mut buffer = [0u8; 4096];
        let (count, _) = socket
            .recv_from(&mut buffer)
            .map_err(|err| err.to_string())?;
        Ok(String::from_utf8_lossy(&buffer[..count]).into_owned())
    })
    .await;
    let latency_ms = elapsed_ms(started);
    match result {
        Ok(Ok(response)) => {
            if let Some(expected) = &expected {
                let expected = expected.trim();
                if !expected.is_empty() && !response.contains(expected) {
                    let mismatch =
                        format!("UDP response did not contain expected value '{expected}'");
                    return ProbeOutcome {
                        status: "down",
                        latency_ms: Some(latency_ms),
                        status_code: None,
                        error_message: Some(mismatch.clone()),
                        assertion_error: Some(mismatch),
                        ssl_expiry_days: None,
                    };
                }
            }
            if let Some(threshold) = row.degraded_threshold_ms {
                if latency_ms > threshold {
                    return ProbeOutcome {
                        status: "degraded",
                        latency_ms: Some(latency_ms),
                        status_code: None,
                        error_message: None,
                        assertion_error: None,
                        ssl_expiry_days: None,
                    };
                }
            }
            ProbeOutcome {
                status: "up",
                latency_ms: Some(latency_ms),
                status_code: None,
                error_message: None,
                assertion_error: None,
                ssl_expiry_days: None,
            }
        }
        Ok(Err(message)) => outcome_down(Some(latency_ms), message),
        Err(_) => outcome_down(Some(latency_ms), "UDP probe task failed"),
    }
}

#[utoipa::path(
    post,
    path = "/api/v1/monitors/{monitor_id}/check-now",
    operation_id = "check_now",
    params(
        ("monitor_id" = i32, Path),
    ),
    responses(
        (status = 201, description = "Check now", body = CheckResultRead),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn check_now(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(monitor_id): Path<i32>,
) -> Result<Json<CheckResultRead>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let row = get_org_monitor(pool, membership.membership.org_id, monitor_id).await?;
    if row.probe_agent_id.is_some() {
        return Err(value_error(
            "Monitor is assigned to a probe agent and is executed by it; cloud check-now is unavailable for assigned monitors (the agent polls and posts results)",
        ));
    }
    let regions = parse_regions(row.regions_json.as_deref());
    let cycle_time = Utc::now();
    // Probe every region before opening a transaction: probes can take
    // up to `timeout_ms` each and must not hold a pooled connection.
    let mut outcomes: Vec<(String, ProbeOutcome)> = Vec::new();
    for region in &regions {
        let outcome = match row.monitor_type.as_str() {
            "tcp" => probe_tcp(&row, &state.config.ssrf).await,
            "dns" => probe_dns(&row, &state.config.ssrf).await,
            "udp" => probe_udp(&row, &state.config.ssrf).await,
            "browser" => outcome_down(
                None,
                "Browser checks require the browser service and are not available via check-now in Phase 3a",
            ),
            // http, grpc (connect-only liveness), and any legacy type.
            _ => {
                if row.monitor_type == "grpc" {
                    probe_tcp(&row, &state.config.ssrf).await
                } else {
                    probe_http(&row, &state.config.ssrf).await
                }
            }
        };
        outcomes.push((region.clone(), outcome));
    }
    let mut persisted: Vec<CheckResultRead> = Vec::new();
    {
        let mut tx = begin(pool).await?;
        for (region, outcome) in &outcomes {
            let inserted = sqlx::query_as::<_, CheckResultRead>(
                "INSERT INTO check_results (monitor_id, status, region, latency_ms, \
                 status_code, error_message, assertion_error, ssl_expiry_days, \
                 checked_at) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9) \
                 RETURNING id, monitor_id, status, region, latency_ms, status_code, \
                 error_message, assertion_error, ssl_expiry_days, checked_at",
            )
            .bind(monitor_id)
            .bind(outcome.status)
            .bind(region)
            .bind(outcome.latency_ms)
            .bind(outcome.status_code)
            .bind(&outcome.error_message)
            .bind(&outcome.assertion_error)
            .bind(outcome.ssl_expiry_days)
            .bind(cycle_time)
            .fetch_one(&mut *tx)
            .await
            .map_err(|_| ApiError::Internal)?;
            persisted.push(inserted);
        }
        // Worst-region aggregate drives the monitor's headline state.
        // Incident/alert/webhook/remediation side effects stay
        // worker-side in Phase 3a.
        if let Some(worst) = worst_result(&persisted) {
            sqlx::query(
                "UPDATE monitors SET last_status = $2, last_latency_ms = $3, \
                 last_checked_at = $4 WHERE id = $1 AND org_id = $5",
            )
            .bind(monitor_id)
            .bind(&worst.status)
            .bind(worst.latency_ms)
            .bind(worst.checked_at)
            .bind(membership.membership.org_id)
            .execute(&mut *tx)
            .await
            .map_err(|_| ApiError::Internal)?;
        }
        tx.commit().await.map_err(|_| ApiError::Internal)?;
    }
    let aggregate = aggregate_results(&persisted);
    Ok(Json(aggregate))
}

fn status_rank(result: &CheckResultRead) -> i32 {
    match result.status.as_str() {
        "down" => 2,
        "degraded" => 1,
        _ => 0,
    }
}

/// First maximal element by rank — Python `max(..., key=...)` keeps the
/// first on ties. Fold with a strict `>` so a later result only replaces
/// the current best when it is strictly worse; ties keep the first.
fn worst_result(results: &[CheckResultRead]) -> Option<&CheckResultRead> {
    let mut best: Option<&CheckResultRead> = None;
    for result in results {
        if best.is_none_or(|current| status_rank(result) > status_rank(current)) {
            best = Some(result);
        }
    }
    best
}

fn aggregate_results(results: &[CheckResultRead]) -> CheckResultRead {
    let worst = worst_result(results).expect("at least one region result");
    let latency_ms = results.iter().filter_map(|r| r.latency_ms).max();
    let ssl_expiry_days = results.iter().filter_map(|r| r.ssl_expiry_days).min();
    CheckResultRead {
        id: worst.id,
        monitor_id: worst.monitor_id,
        status: worst.status.clone(),
        region: worst.region.clone(),
        latency_ms,
        status_code: worst.status_code,
        error_message: worst.error_message.clone(),
        assertion_error: worst.assertion_error.clone(),
        ssl_expiry_days,
        checked_at: results
            .iter()
            .map(|r| r.checked_at)
            .max()
            .unwrap_or(worst.checked_at),
    }
}

#[utoipa::path(
    get,
    path = "/api/v1/monitors/{monitor_id}/history",
    operation_id = "monitor_history",
    params(
        ("monitor_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Monitor history", body = Vec<CheckResultRead>),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn monitor_history(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(monitor_id): Path<i32>,
    Query(params): Query<HashMap<String, String>>,
) -> Result<Json<Vec<CheckResultRead>>, ApiError> {
    let pool = state.require_pool()?;
    get_org_monitor(pool, membership.membership.org_id, monitor_id).await?;
    let limit = query_int(&params, "limit", 100, 1, 1000)?;
    let rows = sqlx::query_as::<_, CheckResultRead>(
        "SELECT id, monitor_id, status, region, latency_ms, status_code, \
         error_message, assertion_error, ssl_expiry_days, checked_at \
         FROM check_results WHERE monitor_id = $1 ORDER BY checked_at DESC LIMIT $2",
    )
    .bind(monitor_id)
    .bind(limit)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(rows))
}

#[derive(Debug, Serialize, ToSchema)]
pub struct MonitorStats {
    pub monitor_id: i32,
    pub window_hours: i32,
    pub total_checks: i64,
    pub up_checks: i64,
    pub down_checks: i64,
    pub degraded_checks: i64,
    pub uptime_percent: f64,
    pub avg_latency_ms: Option<f64>,
    pub last_status: Option<String>,
}

#[utoipa::path(
    get,
    path = "/api/v1/monitors/{monitor_id}/stats",
    operation_id = "monitor_stats",
    params(
        ("monitor_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Monitor stats", body = MonitorStats),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn monitor_stats(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(monitor_id): Path<i32>,
) -> Result<Json<MonitorStats>, ApiError> {
    let pool = state.require_pool()?;
    let monitor = get_org_monitor(pool, membership.membership.org_id, monitor_id).await?;
    let since = Utc::now() - Duration::from_secs(24 * 60 * 60);
    let rows = sqlx::query_as::<_, (String, i64, Option<f64>, i64)>(
        "SELECT status, COUNT(*), AVG(latency_ms)::double precision, COUNT(latency_ms) \
         FROM check_results WHERE monitor_id = $1 AND checked_at >= $2 GROUP BY status",
    )
    .bind(monitor_id)
    .bind(since)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let mut up = 0i64;
    let mut down = 0i64;
    let mut degraded = 0i64;
    let mut weighted: Vec<(f64, i64)> = Vec::new();
    for (status, count, avg, latency_count) in &rows {
        match status.as_str() {
            "up" => up += count,
            "down" => down += count,
            "degraded" => degraded += count,
            _ => {}
        }
        if let Some(avg) = avg {
            if *latency_count > 0 {
                weighted.push((*avg, *latency_count));
            }
        }
    }
    let total = up + down + degraded;
    let avg_latency_ms = if weighted.is_empty() {
        None
    } else {
        let weighted_sum: f64 = weighted.iter().map(|(avg, n)| avg * *n as f64).sum();
        let weight_total: i64 = weighted.iter().map(|(_, n)| n).sum();
        Some((weighted_sum / weight_total as f64 * 100.0).round() / 100.0)
    };
    let uptime_percent = if total > 0 {
        (100.0 * (up + degraded) as f64 / total as f64 * 100.0).round() / 100.0
    } else {
        100.0
    };
    Ok(Json(MonitorStats {
        monitor_id,
        window_hours: 24,
        total_checks: total,
        up_checks: up,
        down_checks: down,
        degraded_checks: degraded,
        uptime_percent,
        avg_latency_ms,
        last_status: monitor.last_status,
    }))
}

#[derive(Debug, Serialize, ToSchema)]
pub struct LatencyMetrics {
    pub p50_ms: Option<f64>,
    pub p95_ms: Option<f64>,
    pub p99_ms: Option<f64>,
    pub avg_ms: Option<f64>,
    pub uptime_pct: Option<f64>,
    pub total_checks: i64,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct MonitorMetrics {
    pub monitor_id: i32,
    pub days: i32,
    pub generated_at: DateTime<Utc>,
    pub overall: LatencyMetrics,
    pub regions: std::collections::BTreeMap<String, LatencyMetrics>,
}

fn percentile(values: &[f64], q: f64) -> Option<f64> {
    if values.is_empty() {
        return None;
    }
    let mut ordered = values.to_vec();
    ordered.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    let n = ordered.len();
    let rank = ((q / 100.0 * n as f64).ceil() as i64).clamp(1, n as i64) as usize;
    Some(ordered[rank - 1])
}

fn metrics_for(rows: &[(String, String, Option<i32>)]) -> LatencyMetrics {
    let total = rows.len() as i64;
    let available = rows
        .iter()
        .filter(|(_, status, _)| status == "up" || status == "degraded")
        .count();
    let latencies: Vec<f64> = rows
        .iter()
        .filter_map(|(_, _, latency)| latency.map(|value| value as f64))
        .collect();
    LatencyMetrics {
        p50_ms: percentile(&latencies, 50.0),
        p95_ms: percentile(&latencies, 95.0),
        p99_ms: percentile(&latencies, 99.0),
        avg_ms: if latencies.is_empty() {
            None
        } else {
            Some((latencies.iter().sum::<f64>() / latencies.len() as f64 * 100.0).round() / 100.0)
        },
        uptime_pct: if total > 0 {
            Some((100.0 * available as f64 / total as f64 * 100.0).round() / 100.0)
        } else {
            None
        },
        total_checks: total,
    }
}

#[utoipa::path(
    get,
    path = "/api/v1/monitors/{monitor_id}/metrics",
    operation_id = "monitor_metrics",
    params(
        ("monitor_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Monitor metrics", body = MonitorMetrics),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn monitor_metrics(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(monitor_id): Path<i32>,
    Query(params): Query<HashMap<String, String>>,
) -> Result<Json<MonitorMetrics>, ApiError> {
    let pool = state.require_pool()?;
    get_org_monitor(pool, membership.membership.org_id, monitor_id).await?;
    let days = query_int(&params, "days", 7, 1, 90)?;
    let since = Utc::now() - Duration::from_secs(days as u64 * 24 * 60 * 60);
    let rows = sqlx::query_as::<_, (Option<String>, String, Option<i32>)>(
        "SELECT region, status, latency_ms FROM check_results \
         WHERE monitor_id = $1 AND checked_at >= $2",
    )
    .bind(monitor_id)
    .bind(since)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let pooled: Vec<(String, String, Option<i32>)> = rows
        .iter()
        .map(|(region, status, latency)| {
            (
                region.clone().unwrap_or_else(|| "us-east".to_string()),
                status.clone(),
                *latency,
            )
        })
        .collect();
    let mut by_region: std::collections::BTreeMap<String, Vec<(String, String, Option<i32>)>> =
        std::collections::BTreeMap::new();
    for row in &pooled {
        by_region
            .entry(row.0.clone())
            .or_default()
            .push(row.clone());
    }
    Ok(Json(MonitorMetrics {
        monitor_id,
        days,
        generated_at: Utc::now(),
        overall: metrics_for(&pooled),
        regions: by_region
            .into_iter()
            .map(|(region, region_rows)| (region, metrics_for(&region_rows)))
            .collect(),
    }))
}

#[cfg(test)]
mod probe_tests {
    use super::{
        aggregate_results, dns_hostname, evaluate_json_assertion, parse_host_port, CheckResultRead,
    };

    #[test]
    fn json_assertion_dot_paths_and_lists() {
        assert!(
            evaluate_json_assertion(r#"{"data":{"healthy":true}}"#, "data.healthy=true").is_none()
        );
        assert!(
            evaluate_json_assertion(r#"{"items":[{"status":"ok"}]}"#, "items.0.status=ok")
                .is_none()
        );
        assert_eq!(
            evaluate_json_assertion(r#"{"status":"down"}"#, "status=ok").as_deref(),
            Some("Assertion 'status=ok' failed: got 'down'")
        );
        assert_eq!(
            evaluate_json_assertion(r#"{"status":"up"}"#, "missing=up").as_deref(),
            Some("Assertion 'missing=up' failed: path 'missing' not found in response")
        );
        assert!(evaluate_json_assertion("not json", "status=ok").is_some());
        assert!(evaluate_json_assertion(r#"{}"#, "noequals").is_some());
    }

    #[test]
    fn dns_hostname_rejects_url_dressing() {
        assert_eq!(dns_hostname("example.com").as_deref(), Some("example.com"));
        assert_eq!(dns_hostname("example.com.").as_deref(), Some("example.com"));
        assert_eq!(
            dns_hostname("https://example.com").as_deref(),
            Some("example.com")
        );
        assert!(dns_hostname("https://example.com/path").is_none());
        assert!(dns_hostname("example.com:53").is_none());
        assert!(dns_hostname("exa mple.com").is_none());
    }

    #[test]
    fn host_port_parsing() {
        assert_eq!(
            parse_host_port("example.com:443"),
            Some(("example.com".to_string(), 443))
        );
        assert_eq!(
            parse_host_port("[::1]:5432"),
            Some(("[::1]".to_string(), 5432))
        );
        assert!(parse_host_port("example.com").is_none());
        assert!(parse_host_port("example.com:0").is_none());
        assert!(parse_host_port(":80").is_none());
    }

    fn check_result(
        id: i32,
        region: &str,
        status: &str,
        latency: i32,
        ssl: i32,
        checked_at_secs: i64,
    ) -> CheckResultRead {
        CheckResultRead {
            id,
            monitor_id: 7,
            status: status.to_string(),
            region: region.to_string(),
            latency_ms: Some(latency),
            status_code: Some(200),
            error_message: None,
            assertion_error: None,
            ssl_expiry_days: Some(ssl),
            checked_at: chrono::DateTime::from_timestamp(checked_at_secs, 0).unwrap(),
        }
    }

    #[test]
    fn aggregate_ties_resolve_to_first_region() {
        // Two degraded regions tie for worst; Python `max()` keeps the
        // first (eu-west). Latency is the global max, ssl the global min,
        // checked_at the global max.
        let results = vec![
            check_result(1, "eu-west", "degraded", 120, 30, 100),
            check_result(2, "us-east", "degraded", 999, 5, 200),
            check_result(3, "ap-south", "up", 50, 90, 300),
        ];
        let aggregate = aggregate_results(&results);
        assert_eq!(aggregate.region, "eu-west");
        assert_eq!(aggregate.id, 1);
        assert_eq!(aggregate.status, "degraded");
        assert_eq!(aggregate.latency_ms, Some(999));
        assert_eq!(aggregate.ssl_expiry_days, Some(5));
        assert_eq!(
            aggregate.checked_at,
            chrono::DateTime::from_timestamp(300, 0).unwrap()
        );
        // A strictly worse later result still wins.
        let results = vec![
            check_result(1, "eu-west", "degraded", 120, 30, 100),
            check_result(2, "us-east", "down", 999, 5, 200),
        ];
        assert_eq!(aggregate_results(&results).region, "us-east");
    }
}
