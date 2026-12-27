//! Alert-channel CRUD, notification-delivery ledger, manual retry and
//! test fire — ported from `backend/app/api/v1/alert_channels.py`.
//!
//! PagerDuty/Opsgenie/SMS bearer credentials are Fernet-encrypted into
//! `secrets_json` via `core::channel_secrets`; `config_json` keeps only
//! public fields. Member-facing reads mask `webhook_url`/`bot_token`
//! (issue #69/#371); a masked value submitted back in a PATCH is refused
//! with 422 so a read-modify-write round-trip can never destroy a stored
//! credential. Channel configs are validated per type exactly as
//! `validate_alert_channel_config` in `backend/app/schemas.py` does,
//! including SSRF validation of native webhook URLs (issue #62).

use std::net::SocketAddr;
use std::sync::Arc;

use axum::{
    body::Bytes,
    extract::{ConnectInfo, Extension, Path, Query, State},
    http::{HeaderMap, StatusCode},
    Json,
};
use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use serde_json::{json, Map, Value};
use sqlx::PgPool;
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::deps::{require_role, CurrentMembership};
use crate::api::validation::{
    as_object, field_present, opt_bool, parse_json_body, reject_explicit_nulls, validation_error,
};
use crate::core::channel_secrets::{
    decrypt_stored_secrets, encrypt_secrets, merge_patch_secrets, secret_keys_for,
    split_channel_config,
};
use crate::core::delivery::{
    build_slack_payload, deliver_alert_notification, AlertChannelRow, NotificationDeliveryRow,
};
use crate::core::redact::{can_reveal_credentials, REDACTED_VALUE};
use crate::core::ssrf::{validate_http_url, SystemResolver};
use crate::error::ApiError;
use crate::state::AppState;

const SECRET_CONFIG_KEYS: [&str; 2] = ["webhook_url", "bot_token"];
const WRITER_ROLES: [&str; 2] = ["owner", "admin"];
const ALERT_CHANNEL_TYPES: [&str; 9] = [
    "slack",
    "email",
    "telegram",
    "discord",
    "teams",
    "pagerduty",
    "opsgenie",
    "sms",
    "webpush",
];

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct AlertChannelRead {
    pub id: i32,
    pub org_id: i32,
    #[serde(rename = "type")]
    pub channel_type: String,
    pub config: Map<String, Value>,
    pub active_hours: Option<Value>,
    pub is_active: bool,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct NotificationDeliveryRead {
    pub id: i32,
    pub org_id: i32,
    pub channel_id: Option<i32>,
    pub incident_id: Option<i32>,
    pub channel_type: String,
    pub event_type: String,
    pub status: String,
    pub attempt: i32,
    pub group_id: Option<String>,
    pub next_attempt_at: Option<DateTime<Utc>>,
    pub error_message: Option<String>,
    pub response_status: Option<i32>,
    pub payload_json: String,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct AlertChannelTestResult {
    pub delivered: bool,
    pub status_code: Option<i32>,
    pub error: Option<String>,
}

fn loc(field: &str) -> Vec<Value> {
    vec![json!("body"), json!(field)]
}

fn parse_config_json(raw: &str) -> Map<String, Value> {
    serde_json::from_str::<Value>(raw)
        .ok()
        .and_then(|v| match v {
            Value::Object(map) => Some(map),
            _ => None,
        })
        .unwrap_or_default()
}

/// Parse `active_hours_json` the way the Python model property does:
/// unparseable, empty, or non-list values read as "always active".
fn parse_active_hours(raw: &Option<String>) -> Option<Value> {
    let Some(text) = raw else {
        return None;
    };
    match serde_json::from_str::<Value>(text) {
        Ok(Value::Array(items)) if !items.is_empty() => Some(Value::Array(items)),
        _ => None,
    }
}

fn to_read(channel: &AlertChannelRow, reveal_secrets: bool) -> AlertChannelRead {
    let mut config = parse_config_json(&channel.config_json);
    if !reveal_secrets {
        for key in SECRET_CONFIG_KEYS {
            if let Some(Value::String(value)) = config.get_mut(key) {
                if !value.is_empty() {
                    *value = REDACTED_VALUE.to_string();
                }
            }
        }
    }
    AlertChannelRead {
        id: channel.id,
        org_id: channel.org_id,
        channel_type: channel.channel_type.clone(),
        config,
        active_hours: parse_active_hours(&channel.active_hours_json),
        is_active: channel.is_active,
        created_at: channel.created_at,
    }
}

fn to_delivery_read(row: &NotificationDeliveryRow) -> NotificationDeliveryRead {
    NotificationDeliveryRead {
        id: row.id,
        org_id: row.org_id,
        channel_id: row.channel_id,
        incident_id: row.incident_id,
        channel_type: row.channel_type.clone(),
        event_type: row.event_type.clone(),
        status: row.status.clone(),
        attempt: row.attempt,
        group_id: row.group_id.clone(),
        next_attempt_at: row.next_attempt_at,
        error_message: row.error_message.clone(),
        response_status: row.response_status,
        payload_json: row.payload_json.clone(),
        created_at: row.created_at,
    }
}

async fn get_org_channel(
    pool: &PgPool,
    org_id: i32,
    channel_id: i32,
) -> Result<AlertChannelRow, ApiError> {
    let channel = sqlx::query_as::<_, AlertChannelRow>(
        "SELECT * FROM alert_channels WHERE id = $1 AND org_id = $2",
    )
    .bind(channel_id)
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    channel.ok_or_else(|| ApiError::not_found("Alert channel not found"))
}

fn reject_masked_config(
    config: &Map<String, Value>,
    channel_type: Option<&str>,
) -> Result<(), ApiError> {
    let mut keys: Vec<&str> = SECRET_CONFIG_KEYS.to_vec();
    if let Some(keys_for_type) = channel_type.and_then(secret_keys_for) {
        keys.extend_from_slice(keys_for_type);
    }
    let masked: Vec<&str> = keys
        .iter()
        .copied()
        .filter(
            |key| matches!(config.get(*key), Some(Value::String(value)) if value == REDACTED_VALUE),
        )
        .collect();
    if !masked.is_empty() {
        return Err(ApiError::unprocessable(format!(
            "{} cannot be set to a redacted value",
            masked
                .iter()
                .map(|key| format!("config.{key}"))
                .collect::<Vec<_>>()
                .join(", ")
        )));
    }
    Ok(())
}

fn ssrf_check(state: &AppState, url: &str) -> Result<(), ApiError> {
    validate_http_url(&state.config.ssrf, &SystemResolver, url)
        .map_err(|err| ApiError::unprocessable(err.to_string()))
}

fn unprocessable(msg: impl Into<String>) -> ApiError {
    ApiError::unprocessable(msg.into())
}

fn check_webhook_url(label: &str, config: &Map<String, Value>) -> Result<String, ApiError> {
    match config.get("webhook_url") {
        Some(Value::String(url)) if url.starts_with("https://") => Ok(url.clone()),
        _ => Err(unprocessable(format!(
            "{label} channels require config.webhook_url (an https:// incoming-webhook URL)"
        ))),
    }
}

fn check_bearer_secret(
    label: &str,
    value: Option<&Value>,
    key: &str,
    min_length: usize,
) -> Result<(), ApiError> {
    let ok = matches!(value, Some(Value::String(s))
        if !s.is_empty() && s.len() >= min_length && s.len() <= 256 && !s.chars().any(char::is_whitespace));
    if !ok {
        return Err(unprocessable(format!(
            "{label} channels require config.{key} (a {min_length}–256 character string without whitespace)"
        )));
    }
    Ok(())
}

fn check_optional_text(
    label: &str,
    value: Option<&Value>,
    key: &str,
    max_length: usize,
) -> Result<(), ApiError> {
    if let Some(value) = value {
        if !matches!(value, Value::String(s) if !s.is_empty() && s.len() <= max_length) {
            return Err(unprocessable(format!(
                "{label} channel config.{key} must be a non-empty string of at most {max_length} characters"
            )));
        }
    }
    Ok(())
}

fn is_e164(value: &str) -> bool {
    // ^\+[1-9]\d{7,14}$ — 8 to 15 digits total after the leading '+'.
    let digits = value.strip_prefix('+').unwrap_or("");
    digits.len() >= 8
        && digits.len() <= 15
        && digits
            .bytes()
            .next()
            .is_some_and(|b| b.is_ascii_digit() && b != b'0')
        && digits.bytes().all(|b| b.is_ascii_digit())
}

fn validate_sms_config(config: &Map<String, Value>) -> Result<Map<String, Value>, ApiError> {
    check_bearer_secret("SMS", config.get("account_sid"), "account_sid", 8)?;
    check_bearer_secret("SMS", config.get("auth_token"), "auth_token", 8)?;
    match config.get("from_number") {
        Some(Value::String(number)) if is_e164(number) => {}
        _ => {
            return Err(unprocessable(
                "SMS channels require config.from_number (an E.164 number, e.g. +15551234567)",
            ));
        }
    }
    let recipients = match config.get("recipients") {
        Some(Value::Array(items))
            if !items.is_empty()
                && items.len() <= 20
                && items
                    .iter()
                    .all(|r| matches!(r, Value::String(s) if is_e164(s))) =>
        {
            items.clone()
        }
        _ => {
            return Err(unprocessable(
                "SMS channels require config.recipients (a non-empty list of at most 20 E.164 numbers, e.g. +15551234567)",
            ));
        }
    };
    if config.get("consent_confirmed") != Some(&Value::Bool(true)) {
        return Err(unprocessable(
            "SMS channels require config.consent_confirmed to be true (every recipient has consented to incident SMS alerts)",
        ));
    }
    if let Some(template_value) = config.get("body_template") {
        let Some(template) = template_value.as_str() else {
            return Err(unprocessable(
                "SMS channel config.body_template must be a non-empty string of at most 500 characters",
            ));
        };
        if template.is_empty() || template.len() > 500 {
            return Err(unprocessable(
                "SMS channel config.body_template must be a non-empty string of at most 500 characters",
            ));
        }
        // Scan `{...}` placeholders; anything else is a stray brace.
        let mut rest = String::new();
        let mut chars = template.chars().peekable();
        while let Some(c) = chars.next() {
            if c == '{' {
                let mut token = String::new();
                let mut closed = false;
                for next in chars.by_ref() {
                    if next == '}' {
                        closed = true;
                        break;
                    }
                    if next == '{' {
                        break;
                    }
                    token.push(next);
                }
                if closed && matches!(token.as_str(), "text" | "severity" | "monitor_name") {
                    continue;
                }
                if closed {
                    return Err(unprocessable(
                        "SMS channel config.body_template may only use {text}, {severity} and {monitor_name} placeholders",
                    ));
                }
                return Err(unprocessable(
                    "SMS channel config.body_template contains an invalid placeholder",
                ));
            }
            rest.push(c);
        }
        if rest.contains('{') || rest.contains('}') {
            return Err(unprocessable(
                "SMS channel config.body_template contains an invalid placeholder",
            ));
        }
    }
    let mut normalized = config.clone();
    // Deduplicate recipients, first occurrence wins.
    let mut seen = Vec::new();
    let mut deduped = Vec::new();
    for item in recipients {
        if !seen.contains(&item) {
            seen.push(item.clone());
            deduped.push(item);
        }
    }
    normalized.insert("recipients".to_string(), Value::Array(deduped));
    Ok(normalized)
}

/// Port of `validate_alert_channel_config` (schemas.py). Returns the
/// (possibly SMS-normalized) config; SSRF failures surface as 422.
fn validate_alert_channel_config(
    state: &AppState,
    channel_type: &str,
    config: &Map<String, Value>,
) -> Result<Map<String, Value>, ApiError> {
    match channel_type {
        "slack" | "discord" | "teams" => {
            let url = check_webhook_url(channel_type, config)?;
            ssrf_check(state, &url)?;
            Ok(config.clone())
        }
        "telegram" => {
            match config.get("bot_token") {
                Some(Value::String(token)) if !token.trim().is_empty() => {}
                _ => {
                    return Err(unprocessable(
                        "Telegram channels require config.bot_token (the bot token)",
                    ));
                }
            }
            let chat_id_ok = match config.get("chat_id") {
                Some(Value::String(s)) => !s.trim().is_empty(),
                Some(Value::Number(_)) => true,
                _ => false,
            };
            if !chat_id_ok {
                return Err(unprocessable(
                    "Telegram channels require config.chat_id (the target chat id, e.g. -1001234567890 or @channel)",
                ));
            }
            Ok(config.clone())
        }
        "email" => {
            let emails = match config.get("emails") {
                Some(Value::Array(items))
                    if !items.is_empty()
                        && items
                            .iter()
                            .all(|e| matches!(e, Value::String(s) if s.contains('@'))) =>
                {
                    items.clone()
                }
                _ => {
                    return Err(unprocessable(
                        "Email channels require config.emails (a non-empty list of recipient addresses)",
                    ));
                }
            };
            for email in &emails {
                let Some(addr) = email.as_str() else { continue };
                if addr.chars().any(|c| {
                    c.is_whitespace() || c == ',' || (c as u32) < 0x20 || (c as u32) == 0x7f
                }) {
                    return Err(unprocessable(
                        "Email channel recipients must not contain whitespace, commas, or control characters",
                    ));
                }
            }
            Ok(config.clone())
        }
        "pagerduty" => {
            check_bearer_secret("PagerDuty", config.get("routing_key"), "routing_key", 8)?;
            check_optional_text("PagerDuty", config.get("source"), "source", 100)?;
            check_optional_text("PagerDuty", config.get("service_id"), "service_id", 128)?;
            Ok(config.clone())
        }
        "opsgenie" => {
            check_bearer_secret("Opsgenie", config.get("api_key"), "api_key", 8)?;
            if let Some(region) = config.get("region") {
                if !matches!(region, Value::String(r) if r == "us" || r == "eu") {
                    return Err(unprocessable(
                        "Opsgenie channel config.region must be \"us\" or \"eu\"",
                    ));
                }
            }
            if let Some(priority) = config.get("priority") {
                if !matches!(priority, Value::String(p) if ["P1", "P2", "P3", "P4", "P5"].contains(&p.as_str()))
                {
                    return Err(unprocessable(
                        "Opsgenie channel config.priority must be one of P1–P5",
                    ));
                }
            }
            check_optional_text("Opsgenie", config.get("team_id"), "team_id", 128)?;
            Ok(config.clone())
        }
        "sms" => validate_sms_config(config),
        "webpush" => {
            if !config.is_empty() {
                return Err(unprocessable(
                    "Web Push channels take no config — dispatch fans out to the organization's push subscriptions",
                ));
            }
            Ok(Map::new())
        }
        other => Err(unprocessable(format!(
            "Unknown alert channel type {other:?}"
        ))),
    }
}

fn is_hhmm(value: &str) -> bool {
    let bytes = value.as_bytes();
    bytes.len() == 5
        && bytes[2] == b':'
        && bytes[0].is_ascii_digit()
        && bytes[1].is_ascii_digit()
        && bytes[3].is_ascii_digit()
        && bytes[4].is_ascii_digit()
        && value[0..2].parse::<u32>().is_ok_and(|h| h <= 23)
        && value[3..5].parse::<u32>().is_ok_and(|m| m <= 59)
}

/// Port of `validate_active_hours` (schemas.py): returns the normalized
/// window list, or `None` for "always active" (null or empty list).
fn validate_active_hours(value: &Value) -> Result<Option<Value>, ApiError> {
    if value.is_null() {
        return Ok(None);
    }
    let Value::Array(windows) = value else {
        return Err(unprocessable(
            "active_hours must be a list of windows ({\"days\": [0..6], \"start\": \"HH:MM\", \"end\": \"HH:MM\", \"timezone\": \"Area/City\"}) or null",
        ));
    };
    if windows.is_empty() {
        return Ok(None);
    }
    let mut normalized = Vec::with_capacity(windows.len());
    for (i, window) in windows.iter().enumerate() {
        let Value::Object(window) = window else {
            return Err(unprocessable(format!(
                "active_hours[{i}] must be an object"
            )));
        };
        let days = match window.get("days") {
            Some(Value::Array(days))
                if !days.is_empty()
                    && days.iter().all(|d| {
                        d.as_i64().is_some_and(|d| (0..=6).contains(&d))
                            && !matches!(d, Value::Bool(_))
                    }) =>
            {
                days
            }
            _ => {
                return Err(unprocessable(format!(
                    "active_hours[{i}].days must be a non-empty list of weekdays 0 (Monday) to 6 (Sunday)"
                )));
            }
        };
        for key in ["start", "end"] {
            match window.get(key) {
                Some(Value::String(raw)) if is_hhmm(raw) => {}
                _ => {
                    return Err(unprocessable(format!(
                        "active_hours[{i}].{key} must be HH:MM (00:00–23:59)"
                    )));
                }
            }
        }
        let tz_name = match window.get("timezone") {
            Some(Value::String(tz)) if !tz.trim().is_empty() => tz,
            _ => {
                return Err(unprocessable(format!(
                    "active_hours[{i}].timezone is required"
                )));
            }
        };
        if tz_name.parse::<chrono_tz::Tz>().is_err() {
            return Err(unprocessable(format!(
                "active_hours[{i}].timezone {tz_name:?} is not a known time zone"
            )));
        }
        let mut days_sorted: Vec<i64> = days.iter().filter_map(Value::as_i64).collect();
        days_sorted.sort_unstable();
        days_sorted.dedup();
        normalized.push(json!({
            "days": days_sorted,
            "start": window["start"],
            "end": window["end"],
            "timezone": tz_name,
        }));
    }
    Ok(Some(Value::Array(normalized)))
}

fn require_config_object(body: &Value, field: &str) -> Result<Map<String, Value>, ApiError> {
    match body.get(field) {
        Some(Value::Object(map)) => Ok(map.clone()),
        Some(_) => Err(validation_error(
            loc(field),
            "Input should be a valid dictionary",
            "dict_type",
        )),
        None => Err(validation_error(loc(field), "Field required", "missing")),
    }
}

#[utoipa::path(
    get,
    path = "/api/v1/alert-channels",
    operation_id = "list_alert_channels",
    responses(
        (status = 200, description = "Alert channels for the current org", body = Vec<AlertChannelRead>),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn list_alert_channels(
    State(state): State<Arc<AppState>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
) -> Result<Json<Vec<AlertChannelRead>>, ApiError> {
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, AlertChannelRow>(
        "SELECT * FROM alert_channels WHERE org_id = $1 ORDER BY id",
    )
    .bind(membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    // Full credentials only for owner/admin humans; API keys of either
    // scope get masked values (#64).
    let reveal = WRITER_ROLES.contains(&membership.role.as_str()) && !principal.is_api_key();
    Ok(Json(rows.iter().map(|c| to_read(c, reveal)).collect()))
}

#[utoipa::path(
    post,
    path = "/api/v1/alert-channels",
    operation_id = "create_alert_channel",
    request_body(content = serde_json::Value, description = "AlertChannelCreateRequest"),
    responses(
        (status = 201, description = "Created alert channel", body = AlertChannelRead),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 422, description = "Validation error"),
    ),
)]
pub async fn create_alert_channel(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    peer: Option<Extension<ConnectInfo<SocketAddr>>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    body_bytes: Bytes,
) -> Result<(StatusCode, Json<AlertChannelRead>), ApiError> {
    require_role(&membership, &WRITER_ROLES)?;
    let body = parse_json_body(&body_bytes)?;
    as_object(&body)?;
    let channel_type = match body.get("type") {
        Some(Value::String(t)) if ALERT_CHANNEL_TYPES.contains(&t.as_str()) => t.clone(),
        Some(Value::String(t)) => {
            return Err(unprocessable(format!("Unknown alert channel type {t:?}")));
        }
        _ => {
            return Err(validation_error(
                loc("type"),
                "Input should be a valid string",
                "string_type",
            ));
        }
    };
    let mut config = require_config_object(&body, "config")?;
    config = validate_alert_channel_config(&state, &channel_type, &config)?;
    reject_masked_config(&config, Some(&channel_type))?;
    let active_hours = if field_present(&body, "active_hours") {
        validate_active_hours(body.get("active_hours").unwrap_or(&Value::Null))?
    } else {
        None
    };

    let (public_config, secret_config) = split_channel_config(&channel_type, &config);
    let secrets_json =
        encrypt_secrets(&state.config, &secret_config).map_err(|_| ApiError::Internal)?;
    let active_hours_json = active_hours
        .as_ref()
        .and_then(|v| serde_json::to_string(v).ok());

    let pool = state.require_pool()?;
    let mut tx = begin(pool).await?;
    let channel = sqlx::query_as::<_, AlertChannelRow>(
        "INSERT INTO alert_channels \
         (org_id, type, config_json, secrets_json, active_hours_json) \
         VALUES ($1, $2, $3, $4, $5) RETURNING *",
    )
    .bind(membership.org_id)
    .bind(&channel_type)
    .bind(serde_json::to_string(&Value::Object(public_config)).unwrap_or_default())
    .bind(&secrets_json)
    .bind(&active_hours_json)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    let ip = request_client_ip(
        &headers,
        peer.map(|ext| ext.0 .0),
        &state.config.trusted_proxy_hosts,
    );
    record_audit(
        &mut *tx,
        membership.org_id,
        "alert_channel.create",
        "alert_channel",
        Some(&channel.id.to_string()),
        actor_id(&principal),
        Some(&json!({ "type": channel.channel_type })),
        ip.as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    // WriterRole-gated: echo the stored (public) config back; secrets
    // are never returned, not even on creation.
    Ok((StatusCode::CREATED, Json(to_read(&channel, true))))
}

#[derive(Debug, Deserialize)]
pub struct DeliveryListQuery {
    pub limit: Option<i64>,
}

#[utoipa::path(
    get,
    path = "/api/v1/alert-channels/{channel_id}/deliveries",
    operation_id = "list_channel_deliveries",
    responses(
        (status = 200, description = "Notification ledger for one channel", body = Vec<NotificationDeliveryRead>),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Alert channel not found"),
    ),
    params(
        ("channel_id" = i32, Path, description = "Channel id"),
    ),
)]
pub async fn list_channel_deliveries(
    State(state): State<Arc<AppState>>,
    CurrentMembership { membership, .. }: CurrentMembership,
    Path(channel_id): Path<i32>,
    Query(query): Query<DeliveryListQuery>,
) -> Result<Json<Vec<NotificationDeliveryRead>>, ApiError> {
    let limit = query.limit.unwrap_or(50);
    if !(1..=200).contains(&limit) {
        return Err(validation_error(
            vec![json!("query"), json!("limit")],
            "Input should be greater than or equal to 1 and less than or equal to 200",
            "less_than_equal",
        ));
    }
    let pool = state.require_pool()?;
    get_org_channel(pool, membership.org_id, channel_id).await?;
    let rows = sqlx::query_as::<_, NotificationDeliveryRow>(
        "SELECT * FROM notification_deliveries \
         WHERE channel_id = $1 ORDER BY id DESC LIMIT $2",
    )
    .bind(channel_id)
    .bind(limit)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(rows.iter().map(to_delivery_read).collect()))
}

#[utoipa::path(
    post,
    path = "/api/v1/alert-channels/deliveries/{delivery_id}/retry",
    operation_id = "retry_notification_delivery",
    responses(
        (status = 200, description = "Replayed notification attempt", body = NotificationDeliveryRead),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 404, description = "Delivery not found"),
        (status = 409, description = "Delivery cannot be replayed"),
    ),
    params(
        ("delivery_id" = i32, Path, description = "Delivery id"),
    ),
)]
#[axum::debug_handler]
pub async fn retry_notification_delivery(
    State(state): State<Arc<AppState>>,
    CurrentMembership { membership, .. }: CurrentMembership,
    Path(delivery_id): Path<i32>,
) -> Result<Json<NotificationDeliveryRead>, ApiError> {
    require_role(&membership, &WRITER_ROLES)?;
    let pool = state.require_pool()?;
    let delivery = sqlx::query_as::<_, NotificationDeliveryRow>(
        "SELECT * FROM notification_deliveries WHERE id = $1",
    )
    .bind(delivery_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let Some(delivery) = delivery else {
        return Err(ApiError::not_found("Delivery not found"));
    };
    if delivery.org_id != membership.org_id {
        return Err(ApiError::not_found("Delivery not found"));
    }
    if !["failed", "dead"].contains(&delivery.status.as_str()) {
        return Err(ApiError::conflict(format!(
            "Delivery in status '{}' cannot be replayed",
            delivery.status
        )));
    }
    let current = delivery.attempt.max(1);
    let mut max_attempt: Option<i32> = None;
    if let Some(group_id) = &delivery.group_id {
        max_attempt = sqlx::query_scalar::<_, Option<i32>>(
            "SELECT MAX(attempt) FROM notification_deliveries \
             WHERE org_id = $1 AND group_id = $2",
        )
        .bind(membership.org_id)
        .bind(group_id)
        .fetch_one(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
        if let Some(max) = max_attempt {
            if max > current {
                return Err(ApiError::conflict(format!(
                    "Delivery attempt {current} is superseded by attempt {max} \
                     in its group — only the latest attempt may be replayed"
                )));
            }
        }
    }
    let next_attempt = max_attempt.unwrap_or(delivery.attempt).max(1) + 1;
    let group_id = delivery.group_id.clone();

    // Dead-letter helper: insert a fresh `dead` attempt row, no send.
    let dead_letter = async |error_message: &str,
                             channel_id: Option<i32>|
           -> Result<NotificationDeliveryRow, ApiError> {
        let row = sqlx::query_as::<_, NotificationDeliveryRow>(
            "INSERT INTO notification_deliveries \
             (org_id, channel_id, incident_id, channel_type, event_type, \
              status, attempt, group_id, error_message, payload_json) \
             VALUES ($1, $2, $3, $4, $5, 'dead', $6, $7, $8, $9) RETURNING *",
        )
        .bind(delivery.org_id)
        .bind(channel_id)
        .bind(delivery.incident_id)
        .bind(&delivery.channel_type)
        .bind(&delivery.event_type)
        .bind(next_attempt)
        .bind(&group_id)
        .bind(error_message)
        .bind(&delivery.payload_json)
        .fetch_one(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
        Ok(row)
    };

    let Some(channel_id) = delivery.channel_id else {
        return Ok(Json(to_delivery_read(
            &dead_letter("channel deleted", None).await?,
        )));
    };
    let channel = match get_org_channel(pool, membership.org_id, channel_id).await {
        Ok(channel) => channel,
        Err(_) => {
            return Ok(Json(to_delivery_read(
                &dead_letter("channel deleted", None).await?,
            )));
        }
    };
    if !channel.is_active {
        return Ok(Json(to_delivery_read(
            &dead_letter("channel inactive", Some(channel.id)).await?,
        )));
    }
    let stored: Value =
        serde_json::from_str(&delivery.payload_json).unwrap_or(Value::Object(Map::new()));
    let stored = stored.as_object().cloned().unwrap_or_default();
    let result = deliver_alert_notification(
        pool,
        &state.config,
        &channel,
        &delivery.event_type,
        &Value::Object(stored),
        delivery.incident_id,
        next_attempt,
        group_id.as_deref(),
        true,
        false,
    )
    .await?;
    match result {
        Some(row) => Ok(Json(to_delivery_read(&row))),
        None => Ok(Json(to_delivery_read(
            &dead_letter("channel configuration invalid", Some(channel.id)).await?,
        ))),
    }
}

#[utoipa::path(
    post,
    path = "/api/v1/alert-channels/{channel_id}/test",
    operation_id = "test_alert_channel",
    responses(
        (status = 200, description = "Test delivery result", body = AlertChannelTestResult),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 404, description = "Alert channel not found"),
        (status = 422, description = "Test alerts are available for PagerDuty, Opsgenie, SMS and Web Push channels only"),
    ),
    params(
        ("channel_id" = i32, Path, description = "Channel id"),
    ),
)]
#[axum::debug_handler]
pub async fn test_alert_channel(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    peer: Option<Extension<ConnectInfo<SocketAddr>>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    Path(channel_id): Path<i32>,
) -> Result<Json<AlertChannelTestResult>, ApiError> {
    require_role(&membership, &WRITER_ROLES)?;
    let pool = state.require_pool()?;
    let channel = get_org_channel(pool, membership.org_id, channel_id).await?;
    if !["pagerduty", "opsgenie", "sms", "webpush"].contains(&channel.channel_type.as_str()) {
        return Err(unprocessable(
            "Test alerts are available for PagerDuty, Opsgenie, SMS and Web Push channels only",
        ));
    }
    let payload = json!({
        "incident": {
            "title": "PulseGrid test alert",
            "severity": "critical",
            "monitor": {},
        }
    });
    let delivery = deliver_alert_notification(
        pool,
        &state.config,
        &channel,
        "alert_channel.test",
        &build_slack_payload("incident.opened", &payload),
        None,
        1,
        None,
        false,
        false,
    )
    .await?;
    let ip = request_client_ip(
        &headers,
        peer.map(|ext| ext.0 .0),
        &state.config.trusted_proxy_hosts,
    );
    let mut tx = begin(pool).await?;
    record_audit(
        &mut *tx,
        membership.org_id,
        "alert_channel.test",
        "alert_channel",
        Some(&channel.id.to_string()),
        actor_id(&principal),
        Some(&json!({ "type": channel.channel_type })),
        ip.as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    match delivery {
        Some(row) => Ok(Json(AlertChannelTestResult {
            delivered: row.status == "delivered",
            status_code: row.response_status,
            error: if row.status == "delivered" {
                None
            } else {
                row.error_message
            },
        })),
        None => {
            if channel.channel_type == "webpush" {
                let count: i64 =
                    sqlx::query_scalar("SELECT COUNT(*) FROM push_subscriptions WHERE org_id = $1")
                        .bind(membership.org_id)
                        .fetch_one(pool)
                        .await
                        .map_err(|_| ApiError::Internal)?;
                if count == 0 {
                    return Ok(Json(AlertChannelTestResult {
                        delivered: false,
                        status_code: None,
                        error: Some("no push subscriptions".to_string()),
                    }));
                }
            }
            Ok(Json(AlertChannelTestResult {
                delivered: false,
                status_code: None,
                error: Some("channel configuration invalid".to_string()),
            }))
        }
    }
}

#[utoipa::path(
    patch,
    path = "/api/v1/alert-channels/{channel_id}",
    operation_id = "update_alert_channel",
    request_body(content = serde_json::Value, description = "AlertChannelPatchRequest"),
    responses(
        (status = 200, description = "Updated alert channel", body = AlertChannelRead),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 404, description = "Alert channel not found"),
        (status = 422, description = "Validation error"),
    ),
    params(
        ("channel_id" = i32, Path, description = "Channel id"),
    ),
)]
pub async fn update_alert_channel(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    peer: Option<Extension<ConnectInfo<SocketAddr>>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    Path(channel_id): Path<i32>,
    body_bytes: Bytes,
) -> Result<Json<AlertChannelRead>, ApiError> {
    require_role(&membership, &WRITER_ROLES)?;
    let body = parse_json_body(&body_bytes)?;
    as_object(&body)?;
    reject_explicit_nulls(&body, &["is_active"])?;

    // Changed field names, captured before the config handling below.
    let mut changed: Vec<&str> = Vec::new();
    for field in ["is_active", "config", "active_hours"] {
        if field_present(&body, field) {
            changed.push(field);
        }
    }
    changed.sort_unstable();

    let is_active_update = if field_present(&body, "is_active") {
        Some(
            opt_bool(&body, "is_active")?
                .ok_or_else(|| validation_error(loc("is_active"), "Field required", "missing"))?,
        )
    } else {
        None
    };
    let active_hours_update = if field_present(&body, "active_hours") {
        Some(validate_active_hours(
            body.get("active_hours").unwrap_or(&Value::Null),
        )?)
    } else {
        None
    };

    let pool = state.require_pool()?;
    let mut channel = get_org_channel(pool, membership.org_id, channel_id).await?;

    if field_present(&body, "config") {
        let incoming = require_config_object(&body, "config")?;
        reject_masked_config(&incoming, Some(&channel.channel_type))?;
        // Validate the merged view (incoming + preserved stored secrets)
        // so a rotation that omits a secret still validates.
        let mut validation_config = incoming.clone();
        if secret_keys_for(&channel.channel_type).is_some() {
            if let Some(preserved) = decrypt_stored_secrets(
                &state.config,
                &channel.channel_type,
                channel.secrets_json.as_deref(),
            ) {
                for (key, value) in preserved {
                    validation_config.entry(key).or_insert(value);
                }
            }
        }
        // The validated (merged, SMS-normalized) form feeds
        // merge_patch_secrets, which re-encrypts only submitted
        // plaintext and preserves ciphertext for absent secret keys.
        let validated =
            validate_alert_channel_config(&state, &channel.channel_type, &validation_config)?;
        if secret_keys_for(&channel.channel_type).is_some() {
            let (public_config, secrets_json) = merge_patch_secrets(
                &state.config,
                &channel.channel_type,
                channel.secrets_json.as_deref(),
                &validated,
            )
            .map_err(|_| ApiError::Internal)?;
            channel.config_json =
                serde_json::to_string(&Value::Object(public_config)).unwrap_or_default();
            channel.secrets_json = secrets_json;
        } else {
            channel.config_json =
                serde_json::to_string(&Value::Object(validated)).unwrap_or_default();
        }
    }
    if let Some(is_active) = is_active_update {
        channel.is_active = is_active;
    }
    if let Some(active_hours) = active_hours_update {
        channel.active_hours_json = active_hours
            .as_ref()
            .and_then(|v| serde_json::to_string(v).ok());
    }

    let ip = request_client_ip(
        &headers,
        peer.map(|ext| ext.0 .0),
        &state.config.trusted_proxy_hosts,
    );
    let mut tx = begin(pool).await?;
    sqlx::query(
        "UPDATE alert_channels \
         SET config_json = $1, secrets_json = $2, active_hours_json = $3, is_active = $4 \
         WHERE id = $5 AND org_id = $6",
    )
    .bind(&channel.config_json)
    .bind(&channel.secrets_json)
    .bind(&channel.active_hours_json)
    .bind(channel.is_active)
    .bind(channel.id)
    .bind(membership.org_id)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        membership.org_id,
        "alert_channel.update",
        "alert_channel",
        Some(&channel.id.to_string()),
        actor_id(&principal),
        Some(&json!({ "type": channel.channel_type, "changed": changed })),
        ip.as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    // A PATCH need not carry a config, so only a human writer role
    // sees a pre-existing config echoed back.
    let reveal = can_reveal_credentials(Some(&membership.role), principal.is_api_key());
    Ok(Json(to_read(&channel, reveal)))
}

#[utoipa::path(
    delete,
    path = "/api/v1/alert-channels/{channel_id}",
    operation_id = "delete_alert_channel",
    responses(
        (status = 204, description = "Alert channel deleted"),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 404, description = "Alert channel not found"),
    ),
    params(
        ("channel_id" = i32, Path, description = "Channel id"),
    ),
)]
pub async fn delete_alert_channel(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    peer: Option<Extension<ConnectInfo<SocketAddr>>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    Path(channel_id): Path<i32>,
) -> Result<StatusCode, ApiError> {
    require_role(&membership, &WRITER_ROLES)?;
    let pool = state.require_pool()?;
    let channel = get_org_channel(pool, membership.org_id, channel_id).await?;
    let ip = request_client_ip(
        &headers,
        peer.map(|ext| ext.0 .0),
        &state.config.trusted_proxy_hosts,
    );
    let mut tx = begin(pool).await?;
    record_audit(
        &mut *tx,
        membership.org_id,
        "alert_channel.delete",
        "alert_channel",
        Some(&channel.id.to_string()),
        actor_id(&principal),
        Some(&json!({ "type": channel.channel_type })),
        ip.as_deref(),
    )
    .await?;
    sqlx::query("DELETE FROM alert_channels WHERE id = $1 AND org_id = $2")
        .bind(channel.id)
        .bind(membership.org_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::config::Config;

    fn test_config() -> Config {
        Config::default()
    }

    fn map(pairs: &[(&str, Value)]) -> Map<String, Value> {
        pairs
            .iter()
            .map(|(k, v)| (k.to_string(), v.clone()))
            .collect()
    }

    #[test]
    fn sms_validation_normalizes_recipients() {
        let config = map(&[
            ("account_sid", json!("AC12345678")),
            ("auth_token", json!("token-12345")),
            ("from_number", json!("+15551234567")),
            (
                "recipients",
                json!(["+15550001111", "+15550002222", "+15550001111"]),
            ),
            ("consent_confirmed", json!(true)),
        ]);
        let validated = validate_sms_config(&config).unwrap();
        assert_eq!(
            validated["recipients"],
            json!(["+15550001111", "+15550002222"])
        );
    }

    #[test]
    fn sms_template_rejects_unknown_placeholders() {
        let mut config = map(&[
            ("account_sid", json!("AC12345678")),
            ("auth_token", json!("token-12345")),
            ("from_number", json!("+15551234567")),
            ("recipients", json!(["+15550001111"])),
            ("consent_confirmed", json!(true)),
            ("body_template", json!("{monitor_name} down: {details}")),
        ]);
        assert!(validate_sms_config(&config).is_err());
        config.insert(
            "body_template".to_string(),
            json!("{monitor_name} is {severity}: {text}"),
        );
        assert!(validate_sms_config(&config).is_ok());
    }

    #[test]
    fn active_hours_normalize_and_reject_bad_windows() {
        let ok = validate_active_hours(&json!([
            {"days": [2, 0, 0], "start": "09:30", "end": "17:00", "timezone": "Europe/Istanbul"}
        ]))
        .unwrap();
        assert_eq!(ok.unwrap()[0]["days"], json!([0, 2]));
        assert!(validate_active_hours(&json!(null)).unwrap().is_none());
        assert!(validate_active_hours(&json!([])).unwrap().is_none());
        assert!(validate_active_hours(&json!([
            {"days": [7], "start": "09:00", "end": "17:00", "timezone": "UTC"}
        ]))
        .is_err());
        assert!(validate_active_hours(&json!([
            {"days": [0], "start": "24:00", "end": "17:00", "timezone": "UTC"}
        ]))
        .is_err());
        assert!(validate_active_hours(&json!([
            {"days": [0], "start": "09:00", "end": "17:00", "timezone": "Mars/Olympus"}
        ]))
        .is_err());
    }

    #[test]
    fn channel_config_rejects_unknown_types_and_bad_email() {
        let state_config = test_config();
        let state = Arc::new(crate::state::AppState::new(state_config, None));
        assert!(validate_alert_channel_config(
            &state,
            "pagerduty",
            &map(&[("routing_key", json!("pd-key-123"))])
        )
        .is_ok());
        assert!(validate_alert_channel_config(
            &state,
            "email",
            &map(&[("emails", json!(["a@example.com, b@example.com"]))])
        )
        .is_err());
        assert!(validate_alert_channel_config(&state, "unknown", &Map::new()).is_err());
    }

    #[test]
    fn masked_config_detection() {
        let config = map(&[("webhook_url", json!(REDACTED_VALUE))]);
        assert!(reject_masked_config(&config, Some("slack")).is_err());
        assert!(reject_masked_config(&config, None).is_err());
        let clean = map(&[("webhook_url", json!("https://hooks.example.com/x"))]);
        assert!(reject_masked_config(&clean, Some("slack")).is_ok());
    }
}
