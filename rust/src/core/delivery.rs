//! Outbound delivery: the shared retry helpers from
//! `backend/app/core/delivery.py` plus the worker delivery machinery
//! (`deliver_webhook`, `deliver_alert_notification`,
//! `build_slack_payload`, `channel_active_now`, …) ported to Rust.
//!
//! Invariants mirrored from Python:
//! * every webhook/alert attempt writes exactly one ledger row, and
//!   `success` stays in sync with `status == "delivered"`;
//! * webhook signatures cover the exact body bytes sent
//!   (`X-PulseGrid-Signature: sha256=<hex>`);
//! * SSRF-blocked webhook attempts are terminal `dead` and the stored
//!   error is URL-stripped; alert-channel sends return `None` on any
//!   transport/SSRF failure (never a logged URL);
//! * alert-channel stored payloads are sanitized: credentials and
//!   webhook URLs are re-read from the channel row on every attempt
//!   and never reach `payload_json` or error messages;
//! * SSRF pinning at connect time for every outbound POST (the save-time
//!   `validate_http_url` port lives with the API validators);
//! * redirects are never followed (Python `httpx` clients do not
//!   follow them by default either).

use std::net::{IpAddr, SocketAddr};
use std::str::FromStr;
use std::time::{Duration, Instant};

use chrono::{DateTime, Datelike, Timelike, Utc};
use chrono_tz::Tz;
use hmac::{Hmac, KeyInit, Mac};
use serde_json::{json, Map, Value};
use sha2::Sha256;
use sqlx::PgPool;
use tracing::{info, warn};
use url::Url;
use uuid::Uuid;

use crate::config::Config;
use crate::core::redact::strip_urls;
use crate::core::ssrf::{pin_http_url, SsrfBlocked};
use crate::error::ApiError;

// --- Row shapes -------------------------------------------------------------

#[derive(Debug, Clone, sqlx::FromRow)]
pub struct WebhookEndpointRow {
    pub id: i32,
    pub org_id: i32,
    pub name: Option<String>,
    pub url: String,
    pub secret: String,
    pub events_json: Option<String>,
    pub max_attempts: i32,
    pub is_active: bool,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Clone, sqlx::FromRow)]
pub struct WebhookDeliveryRow {
    pub id: i32,
    pub endpoint_id: i32,
    pub event_type: String,
    pub payload_json: String,
    pub response_status: Option<i32>,
    pub duration_ms: Option<i32>,
    pub success: bool,
    pub error_message: Option<String>,
    pub delivered_at: DateTime<Utc>,
    pub attempt: i32,
    pub status: Option<String>,
    pub group_id: Option<String>,
    pub next_attempt_at: Option<DateTime<Utc>>,
}

#[derive(Debug, Clone, sqlx::FromRow)]
pub struct AlertChannelRow {
    pub id: i32,
    pub org_id: i32,
    #[sqlx(rename = "type")]
    pub channel_type: String,
    pub config_json: String,
    pub secrets_json: Option<String>,
    pub active_hours_json: Option<String>,
    pub is_active: bool,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Clone, sqlx::FromRow)]
pub struct NotificationDeliveryRow {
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

#[derive(Debug, Clone, sqlx::FromRow)]
pub struct PushSubscriptionRow {
    pub id: i32,
    pub org_id: i32,
    pub user_id: i32,
    pub endpoint: String,
    pub p256dh: String,
    pub auth_encrypted: String,
    pub created_at: DateTime<Utc>,
    pub last_used_at: Option<DateTime<Utc>>,
}

// --- Shared retry helpers (backend/app/core/delivery.py) --------------------

pub const BACKOFF_BASE_SECONDS: i64 = 30;
pub const BACKOFF_CAP_SECONDS: i64 = 3600;

/// Exponential backoff after attempt *attempt* (1-based), capped.
pub fn compute_backoff_seconds(attempt: i32) -> i64 {
    let exponent = attempt.max(1) - 1;
    // Saturating: huge attempts must cap at 3600, not overflow
    // (Python's `min(cap, base * 2**exp)` is unbounded-precision).
    let scaled = BACKOFF_BASE_SECONDS.saturating_mul(2i64.saturating_pow(exponent as u32));
    scaled.min(BACKOFF_CAP_SECONDS)
}

/// Transport errors (`None`), HTTP 429 and 5xx are retryable.
pub fn is_retryable(status: Option<u16>) -> bool {
    match status {
        None => true,
        Some(429) => true,
        Some(s) if (500..600).contains(&s) => true,
        Some(_) => false,
    }
}

fn next_attempt_at(attempt: i32) -> DateTime<Utc> {
    Utc::now() + chrono::Duration::seconds(compute_backoff_seconds(attempt))
}

// --- Python value helpers ----------------------------------------------------

/// Python `str()` parity for JSON values.
fn py_str(value: &Value) -> String {
    match value {
        Value::String(s) => s.clone(),
        Value::Bool(b) => b.to_string(),
        Value::Number(n) => n.to_string(),
        Value::Null => "None".to_string(),
        other => serde_json::to_string(other).unwrap_or_default(),
    }
}

/// Python `str(obj.get(key, default))`: the default only when the key
/// is absent; a present `null` renders as `"None"`.
fn py_get_str(obj: &Map<String, Value>, key: &str, default: &str) -> String {
    match obj.get(key) {
        Some(v) => py_str(v),
        None => default.to_string(),
    }
}

/// Python `str(obj.get(key) or "")`: falsy values (null, false, 0,
/// "", [], {}) become `""`.
fn py_str_or_empty(value: Option<&Value>) -> String {
    let Some(v) = value else {
        return String::new();
    };
    let falsy = match v {
        Value::Null | Value::Bool(false) => true,
        Value::Bool(true) => false,
        Value::String(s) => s.is_empty(),
        Value::Array(a) => a.is_empty(),
        Value::Object(o) => o.is_empty(),
        Value::Number(n) => n.as_f64().is_some_and(|f| f == 0.0),
    };
    if falsy {
        String::new()
    } else {
        py_str(v)
    }
}

fn as_object(value: &Value) -> Option<&Map<String, Value>> {
    value.as_object()
}

/// `True` when the value is a JSON integer (Python `isinstance(x, int)`
/// excluding `bool` — serde_json keeps booleans distinct).
fn as_int(value: &Value) -> Option<i64> {
    value.as_i64()
}

fn non_empty_str(value: Option<&Value>) -> Option<&str> {
    value.and_then(Value::as_str).filter(|s| !s.is_empty())
}

/// First `severity: <word>` capture in *text*, else `"warning"`.
fn extract_severity(text: &str) -> String {
    let Some(idx) = text.find("severity:") else {
        return "warning".to_string();
    };
    let rest = text[idx + "severity:".len()..].trim_start();
    let word: String = rest
        .chars()
        .take_while(|c| c.is_ascii_alphanumeric() || *c == '_')
        .collect();
    if word.is_empty() {
        "warning".to_string()
    } else {
        word
    }
}

/// First `monitor: ` / `heartbeat: ` capture (up to `,` or `)`),
/// trimmed; empty when absent.
fn extract_monitor(text: &str) -> String {
    for marker in ["monitor: ", "heartbeat: "] {
        if let Some(idx) = text.find(marker) {
            let rest = &text[idx + marker.len()..];
            let end = rest.find([',', ')']).unwrap_or(rest.len());
            return rest[..end].trim().to_string();
        }
    }
    String::new()
}

// --- Pinned outbound POSTs ---------------------------------------------------

/// Alert-channel POST outcome: HTTP status, or `None` on transport /
/// SSRF failure (Python `int | None`).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum PostOutcome {
    Status(u16),
    None,
}

enum PinnedFailure {
    Ssrf(SsrfBlocked),
    /// URL-stripped, type-prefixed message (never contains the URL).
    Transport(String),
}

fn transport_message(err: &reqwest::Error) -> String {
    let kind = if err.is_timeout() {
        "Timeout"
    } else if err.is_connect() {
        "ConnectError"
    } else {
        "RequestError"
    };
    format!("{kind}: {}", strip_urls(&err.to_string()))
}

fn host_from_header(host_header: &str) -> String {
    let bare = host_header.strip_prefix('[').map_or(host_header, |rest| {
        rest.split_once(']').map_or(rest, |(h, _)| h)
    });
    if host_header.starts_with('[') {
        bare.to_string()
    } else {
        bare.rsplit_once(':')
            .map_or(bare.to_string(), |(h, _)| h.to_string())
    }
}

/// One pinned, redirect-free POST. Returns the HTTP status only; the
/// body is discarded (delivery senders only need the status, mirroring
/// Python's `_post_json_alert*` helpers).
async fn pinned_post(
    config: &Config,
    url: &str,
    headers: &[(&str, &str)],
    body: Vec<u8>,
    content_type: &str,
    _label: &str,
) -> Result<u16, PinnedFailure> {
    let (pinned_url, host_header, sni) = pin_http_url(&config.ssrf, url)
        .await
        .map_err(PinnedFailure::Ssrf)?;
    let mut builder = reqwest::Client::builder()
        .timeout(Duration::from_secs(10))
        .redirect(reqwest::redirect::Policy::none());
    let request_url = match host_header {
        Some(header) => {
            let pinned = Url::parse(&pinned_url).map_err(|_| {
                PinnedFailure::Transport("RequestError: malformed pinned URL".to_string())
            })?;
            let ip: IpAddr = pinned
                .host_str()
                .and_then(|h| h.parse().ok())
                .ok_or_else(|| {
                    PinnedFailure::Transport("RequestError: malformed pinned URL".to_string())
                })?;
            let port = pinned.port_or_known_default().ok_or_else(|| {
                PinnedFailure::Transport("RequestError: malformed pinned URL".to_string())
            })?;
            // Rebuild with the original host so reqwest derives Host
            // and TLS SNI from it, while `resolve` dials the pinned IP.
            let original_host = sni.unwrap_or_else(|| host_from_header(header.as_str()));
            let mut restored = pinned.clone();
            restored
                .set_host(Some(original_host.as_str()))
                .map_err(|_| {
                    PinnedFailure::Transport("RequestError: malformed pinned URL".to_string())
                })?;
            builder = builder.resolve(&original_host, SocketAddr::new(ip, port));
            restored.to_string()
        }
        None => pinned_url,
    };
    let client = builder
        .build()
        .map_err(|_| PinnedFailure::Transport("RequestError: client build failed".to_string()))?;
    let mut req = client
        .request(reqwest::Method::POST, &request_url)
        .header("Content-Type", content_type)
        .body(body);
    for (name, value) in headers {
        req = req.header(*name, *value);
    }
    let resp = req
        .send()
        .await
        .map_err(|e| PinnedFailure::Transport(transport_message(&e)))?;
    Ok(resp.status().as_u16())
}

fn map_outcome(label: &str, result: Result<u16, PinnedFailure>) -> PostOutcome {
    match result {
        Ok(code) => PostOutcome::Status(code),
        Err(PinnedFailure::Ssrf(_)) => {
            warn!("alert {label} blocked by SSRF guard");
            PostOutcome::None
        }
        Err(PinnedFailure::Transport(_)) => {
            warn!("alert {label} failed (transport error)");
            PostOutcome::None
        }
    }
}

pub async fn post_json_pinned(
    config: &Config,
    url: &str,
    headers: &[(&str, &str)],
    payload: &Value,
    label: &str,
) -> PostOutcome {
    let body = serde_json::to_string(payload).unwrap_or_default();
    map_outcome(
        label,
        pinned_post(
            config,
            url,
            headers,
            body.into_bytes(),
            "application/json",
            label,
        )
        .await,
    )
}

/// Pinned JSON POST outcome keeping the SSRF/transport distinction that
/// `PostOutcome` collapses. The subscriber-webhook sweep needs it: an
/// SSRF-blocked endpoint is terminal (retrying would re-aim at the
/// blocked target), while a transport error is retryable. Messages are
/// URL-stripped, mirroring Python's `deliver_subscriber_webhooks`.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum PinnedPostOutcome {
    Status(u16),
    SsrfBlocked(String),
    Transport(String),
}

pub async fn post_json_pinned_detailed(
    config: &Config,
    url: &str,
    headers: &[(&str, &str)],
    payload: &Value,
    label: &str,
) -> PinnedPostOutcome {
    let body = serde_json::to_string(payload).unwrap_or_default();
    match pinned_post(
        config,
        url,
        headers,
        body.into_bytes(),
        "application/json",
        label,
    )
    .await
    {
        Ok(code) => PinnedPostOutcome::Status(code),
        Err(PinnedFailure::Ssrf(err)) => {
            PinnedPostOutcome::SsrfBlocked(format!("SSRFBlocked: {}", strip_urls(&err.to_string())))
        }
        Err(PinnedFailure::Transport(msg)) => PinnedPostOutcome::Transport(msg),
    }
}

/// Binary POST (Web Push). `headers` are caller-supplied (Content-
/// Encoding, TTL, Urgency, Authorization); the caller sets the
/// content type implicitly through `Content-Encoding` — Python's
/// `_post_binary_alert_with_headers` sends no Content-Type either.
pub async fn post_binary_pinned(
    config: &Config,
    url: &str,
    headers: &[(&str, &str)],
    body: &[u8],
    label: &str,
) -> PostOutcome {
    map_outcome(
        label,
        pinned_post(config, url, headers, body.to_vec(), "", label).await,
    )
}

pub async fn post_form_pinned(
    config: &Config,
    url: &str,
    headers: &[(&str, &str)],
    form: &[(String, String)],
    basic_auth: Option<(&str, &str)>,
    label: &str,
) -> PostOutcome {
    // Serialize before the first await: `form_urlencoded::Serializer`
    // is not `Send`, and handlers must stay `Send` futures.
    let encoded_form: String = {
        let mut serializer = url::form_urlencoded::Serializer::new(String::new());
        for (key, value) in form {
            serializer.append_pair(key, value);
        }
        serializer.finish()
    };
    // Build the request with basic auth via a one-off pinned call.
    let (pinned_url, host_header, sni) = match pin_http_url(&config.ssrf, url).await {
        Ok(v) => v,
        Err(_) => {
            warn!("alert {label} blocked by SSRF guard");
            return PostOutcome::None;
        }
    };
    let mut builder = reqwest::Client::builder()
        .timeout(Duration::from_secs(10))
        .redirect(reqwest::redirect::Policy::none());
    let request_url = match host_header {
        Some(header) => {
            let Ok(pinned) = Url::parse(&pinned_url) else {
                warn!("alert {label} failed (transport error)");
                return PostOutcome::None;
            };
            let (Some(ip), Some(port)) = (
                pinned.host_str().and_then(|h| h.parse::<IpAddr>().ok()),
                pinned.port_or_known_default(),
            ) else {
                warn!("alert {label} failed (transport error)");
                return PostOutcome::None;
            };
            let original_host = sni.unwrap_or_else(|| host_from_header(header.as_str()));
            let mut restored = pinned.clone();
            if restored.set_host(Some(original_host.as_str())).is_err() {
                warn!("alert {label} failed (transport error)");
                return PostOutcome::None;
            }
            builder = builder.resolve(&original_host, SocketAddr::new(ip, port));
            restored.to_string()
        }
        None => pinned_url,
    };
    let Ok(client) = builder.build() else {
        warn!("alert {label} failed (transport error)");
        return PostOutcome::None;
    };
    let mut req = client
        .request(reqwest::Method::POST, &request_url)
        .header("Content-Type", "application/x-www-form-urlencoded")
        .body(encoded_form);
    for (name, value) in headers {
        req = req.header(*name, *value);
    }
    if let Some((user, pass)) = basic_auth {
        req = req.basic_auth(user, Some(pass));
    }
    match req.send().await {
        Ok(resp) => PostOutcome::Status(resp.status().as_u16()),
        Err(_) => {
            warn!("alert {label} failed (transport error)");
            PostOutcome::None
        }
    }
}

// --- Payload shaping ---------------------------------------------------------

pub fn build_slack_payload(event_name: &str, payload: &Value) -> Value {
    let incident = as_object(payload)
        .and_then(|o| o.get("incident"))
        .and_then(as_object);
    let monitor = incident.and_then(|i| i.get("monitor")).and_then(as_object);
    let heartbeat = incident
        .and_then(|i| i.get("heartbeat"))
        .and_then(as_object);
    let verb = if event_name == "incident.opened" {
        "OPENED"
    } else {
        "RESOLVED"
    };
    let target = if let Some(m) = monitor.and_then(|m| non_empty_str(m.get("name"))) {
        format!("monitor: {m}")
    } else if let Some(h) = heartbeat.and_then(|h| non_empty_str(h.get("name"))) {
        format!("heartbeat: {h}")
    } else {
        "monitor: ?".to_string()
    };
    let (title, severity) = match incident {
        Some(i) => (py_get_str(i, "title", "?"), py_get_str(i, "severity", "?")),
        None => ("?".to_string(), "?".to_string()),
    };
    json!({
        "text": format!("[PulseGrid] Incident {verb}: {title} (severity: {severity}, {target})")
    })
}

pub fn alert_subject_and_body(event_name: &str, payload: &Value) -> (String, String) {
    let incident = as_object(payload)
        .and_then(|o| o.get("incident"))
        .and_then(as_object);
    let verb = if event_name == "incident.opened" {
        "OPENED"
    } else {
        "RESOLVED"
    };
    let (title, severity) = match incident {
        Some(i) => (py_get_str(i, "title", "?"), py_get_str(i, "severity", "?")),
        None => ("?".to_string(), "?".to_string()),
    };
    (
        format!("[PulseGrid] Incident {verb}: {title} ({severity})"),
        build_slack_payload(event_name, payload)["text"]
            .as_str()
            .unwrap_or_default()
            .to_string(),
    )
}

/// `WebhookEndpoint.events` property: `events_json` NULL, unparseable,
/// or non-list means "all events".
pub fn hook_events(hook: &WebhookEndpointRow) -> Option<Vec<String>> {
    let raw = hook.events_json.as_deref()?;
    let parsed: Value = serde_json::from_str(raw).ok()?;
    let arr = parsed.as_array()?;
    Some(
        arr.iter()
            .filter_map(Value::as_str)
            .map(str::to_string)
            .collect(),
    )
}

pub fn hook_subscribed(hook: &WebhookEndpointRow, event: &str) -> bool {
    match hook_events(hook) {
        None => true,
        Some(events) => events.iter().any(|e| e == event),
    }
}

// --- Webhook delivery ---------------------------------------------------------

fn sign_payload(secret: &str, body: &str) -> String {
    let mut mac = Hmac::<Sha256>::new_from_slice(secret.as_bytes()).expect("HMAC key");
    mac.update(body.as_bytes());
    hex_encode(mac.finalize().into_bytes().as_ref())
}

fn hex_encode(data: &[u8]) -> String {
    let mut out = String::with_capacity(data.len() * 2);
    for byte in data {
        out.push_str(&format!("{byte:02x}"));
    }
    out
}

/// POST one HMAC-signed event to one endpoint and ledger it. *body*
/// is sent verbatim (replay passes the stored `payload_json` so the
/// recomputed signature covers identical bytes); callers serialise
/// dict payloads compactly first.
#[allow(clippy::too_many_arguments)]
pub async fn deliver_webhook(
    pool: &PgPool,
    config: &Config,
    hook: &WebhookEndpointRow,
    event: &str,
    body: &str,
    attempt: i32,
    group_id: Option<&str>,
    schedule_retry: bool,
) -> Result<WebhookDeliveryRow, ApiError> {
    let signature = sign_payload(&hook.secret, body);
    let attempt = attempt.max(1);
    let max_attempts = hook.max_attempts.max(1);
    let started = Instant::now();
    let headers: [(&str, &str); 3] = [
        ("Content-Type", "application/json"),
        ("X-PulseGrid-Event", event),
        ("X-PulseGrid-Signature", &format!("sha256={signature}")),
    ];
    let (response_status, error_message, ssrf_blocked) = match pinned_post(
        config,
        &hook.url,
        &headers,
        body.as_bytes().to_vec(),
        "application/json",
        "webhook",
    )
    .await
    {
        Ok(code) => {
            if (200..300).contains(&code) {
                info!("webhook {} -> {} ({code})", hook.id, event);
                (Some(code as i32), None, false)
            } else {
                warn!("webhook {} rejected {} ({code})", hook.id, event);
                (Some(code as i32), Some(format!("HTTP {code}")), false)
            }
        }
        Err(PinnedFailure::Ssrf(err)) => (
            None,
            Some(format!("SSRFBlocked: {}", strip_urls(&err.to_string()))),
            true,
        ),
        Err(PinnedFailure::Transport(msg)) => (None, Some(msg), false),
    };
    let duration_ms = i32::try_from(started.elapsed().as_millis()).unwrap_or(i32::MAX);
    let status = if response_status.is_some_and(|s| (200..300).contains(&s)) {
        "delivered".to_string()
    } else if ssrf_blocked {
        "dead".to_string()
    } else if is_retryable(response_status.map(|s| s as u16))
        && attempt < max_attempts
        && schedule_retry
    {
        "retry_scheduled".to_string()
    } else if is_retryable(response_status.map(|s| s as u16)) && attempt >= max_attempts {
        "dead".to_string()
    } else {
        "failed".to_string()
    };
    let next = if status == "retry_scheduled" {
        Some(next_attempt_at(attempt))
    } else {
        None
    };
    let group_id = group_id
        .map(str::to_string)
        .unwrap_or_else(|| Uuid::new_v4().to_string());
    sqlx::query_as::<_, WebhookDeliveryRow>(
        "INSERT INTO webhook_deliveries \
         (endpoint_id, event_type, payload_json, response_status, duration_ms, \
          success, error_message, attempt, status, group_id, next_attempt_at) \
         VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11) RETURNING *",
    )
    .bind(hook.id)
    .bind(event)
    .bind(body)
    .bind(response_status)
    .bind(duration_ms)
    .bind(status == "delivered")
    .bind(error_message)
    .bind(attempt)
    .bind(&status)
    .bind(&group_id)
    .bind(next)
    .fetch_one(pool)
    .await
    .map_err(|_| ApiError::Internal)
}

// --- Channel delivery -----------------------------------------------------------

pub const NOTIFICATION_MAX_ATTEMPTS: i32 = 4;

fn parse_channel_config(channel: &AlertChannelRow) -> Option<Map<String, Value>> {
    match serde_json::from_str::<Value>(&channel.config_json) {
        Ok(Value::Object(map)) => Some(map),
        _ => {
            warn!(
                "alert channel {} has invalid config_json — skipped",
                channel.id
            );
            None
        }
    }
}

fn parse_window_minutes(raw: Option<&Value>) -> Option<i32> {
    let text = raw.and_then(Value::as_str)?;
    let mut parts = text.split(':');
    let hour: i32 = parts.next()?.parse().ok()?;
    let minute: i32 = parts.next()?.parse().ok()?;
    if parts.next().is_some() || !(0..=23).contains(&hour) || !(0..=59).contains(&minute) {
        return None;
    }
    Some(hour * 60 + minute)
}

/// True when *channel* may receive a **new** notification at *now*
/// (V15.3). No/invalid schedule fails open.
pub fn channel_active_now(channel: &AlertChannelRow, now: Option<DateTime<Utc>>) -> bool {
    let Some(raw) = channel
        .active_hours_json
        .as_deref()
        .filter(|s| !s.is_empty())
    else {
        return true;
    };
    let Ok(parsed) = serde_json::from_str::<Value>(raw) else {
        warn!(
            "alert channel {} has invalid active_hours_json — treating as always active",
            channel.id
        );
        return true;
    };
    let Some(windows) = parsed.as_array().filter(|a| !a.is_empty()) else {
        return true;
    };
    let moment = now.unwrap_or_else(Utc::now);
    let mut valid_windows = 0;
    for window in windows {
        let Some(window) = as_object(window) else {
            continue;
        };
        let days_ok = window
            .get("days")
            .and_then(Value::as_array)
            .is_some_and(|days| {
                !days.is_empty()
                    && days
                        .iter()
                        .all(|d| matches!(as_int(d), Some(v) if (0..=6).contains(&v)))
            });
        let (Some(start), Some(end)) = (
            parse_window_minutes(window.get("start")),
            parse_window_minutes(window.get("end")),
        ) else {
            continue;
        };
        let Some(tz_name) = non_empty_str(window.get("timezone")) else {
            continue;
        };
        let Ok(tz) = Tz::from_str(tz_name) else {
            continue;
        };
        if !days_ok {
            continue;
        }
        valid_windows += 1;
        let local = moment.with_timezone(&tz);
        let local_day = local.weekday().num_days_from_monday() as i32;
        let local_minutes = local.hour() as i32 * 60 + local.minute() as i32;
        let days: Vec<i32> = window["days"]
            .as_array()
            .unwrap()
            .iter()
            .filter_map(as_int)
            .map(|v| v as i32)
            .collect();
        if end > start {
            if days.contains(&local_day) && start <= local_minutes && local_minutes < end {
                return true;
            }
        } else if (days.contains(&local_day) && local_minutes >= start)
            || (days.contains(&((local_day - 1).rem_euclid(7))) && local_minutes < end)
        {
            return true;
        }
    }
    // Zero usable windows = malformed data → fail open.
    valid_windows == 0
}

/// Ledger one alert attempt and return its row. Mirrors Python
/// `_write_delivery_row`: the stored payload is the sanitized retry
/// payload; secrets and URLs never reach it.
#[allow(clippy::too_many_arguments)]
async fn write_delivery_row(
    pool: &PgPool,
    channel: &AlertChannelRow,
    event_type: &str,
    incident_id: Option<i32>,
    attempt: i32,
    group_id: Option<&str>,
    schedule_retry: bool,
    response_status: Option<i32>,
    success: bool,
    retryable: bool,
    error_message: Option<&str>,
    stored_payload: &Value,
) -> Result<NotificationDeliveryRow, ApiError> {
    let status = if success {
        "delivered"
    } else if retryable && attempt < NOTIFICATION_MAX_ATTEMPTS && schedule_retry {
        "retry_scheduled"
    } else if retryable && attempt >= NOTIFICATION_MAX_ATTEMPTS {
        "dead"
    } else {
        "failed"
    };
    let next = if status == "retry_scheduled" {
        Some(next_attempt_at(attempt))
    } else {
        None
    };
    let group_id = group_id
        .map(str::to_string)
        .unwrap_or_else(|| Uuid::new_v4().to_string());
    let row = sqlx::query_as::<_, NotificationDeliveryRow>(
        "INSERT INTO notification_deliveries \
         (org_id, channel_id, incident_id, channel_type, event_type, status, \
          attempt, group_id, next_attempt_at, error_message, response_status, \
          payload_json) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12) \
         RETURNING *",
    )
    .bind(channel.org_id)
    .bind(channel.id)
    .bind(incident_id)
    .bind(&channel.channel_type)
    .bind(event_type)
    .bind(status)
    .bind(attempt)
    .bind(&group_id)
    .bind(next)
    .bind(if success { None } else { error_message })
    .bind(response_status)
    .bind(serde_json::to_string(stored_payload).unwrap_or_default())
    .fetch_one(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    if success {
        info!(
            "alert notification channel {} ({}) {} -> {status}",
            channel.id, channel.channel_type, event_type
        );
    } else {
        warn!(
            "alert notification channel {} ({}) {} -> {status}",
            channel.id, channel.channel_type, event_type
        );
    }
    Ok(row)
}

/// Shared outcome mapping for senders returning `PostOutcome`.
fn outcome_from_post(
    outcome: PostOutcome,
    _label: &str,
) -> (Option<i32>, bool, bool, Option<String>) {
    match outcome {
        PostOutcome::Status(code) => {
            let success = (200..300).contains(&code);
            (
                Some(code as i32),
                success,
                is_retryable(Some(code)),
                if success {
                    None
                } else {
                    Some(format!("HTTP {code}"))
                },
            )
        }
        PostOutcome::None => (None, false, true, Some("transport error".to_string())),
    }
}

/// Percent-encode every byte except unreserved `A-Za-z0-9-._~`
/// (Python `quote(value, safe='')`).
fn quote_safe(value: &str) -> String {
    let mut out = String::new();
    for byte in value.bytes() {
        match byte {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'.' | b'_' | b'~' => {
                out.push(byte as char)
            }
            _ => out.push_str(&format!("%{byte:02X}")),
        }
    }
    out
}

const SMS_DEFAULT_BODY_TEMPLATE: &str = "{monitor_name} is {severity}: {text}";
const SMS_BODY_MAX_LENGTH: usize = 1600;

fn render_sms_body(
    template: Option<&str>,
    text: &str,
    severity: &str,
    monitor_name: &str,
) -> String {
    let template = template.unwrap_or(SMS_DEFAULT_BODY_TEMPLATE);
    let rendered = template
        .replace("{text}", text)
        .replace("{severity}", severity)
        .replace("{monitor_name}", monitor_name);
    if rendered.len() > SMS_BODY_MAX_LENGTH {
        // Python truncates on characters; approximate on bytes at a
        // char boundary (templates/text are overwhelmingly ASCII).
        let mut end = SMS_BODY_MAX_LENGTH - 1;
        while end > 0 && !rendered.is_char_boundary(end) {
            end -= 1;
        }
        format!("{}…", &rendered[..end])
    } else {
        rendered
    }
}

fn sanitize_header_value(value: &str) -> String {
    value
        .chars()
        .map(|c| {
            if c.is_control() || c == '\u{85}' || c == '\u{2028}' || c == '\u{2029}' {
                ' '
            } else {
                c
            }
        })
        .collect()
}

fn sanitize_recipient(addr: &str) -> String {
    addr.chars()
        .filter(|c| !c.is_control() && *c != '\u{85}' && *c != '\u{2028}' && *c != '\u{2029}')
        .collect::<String>()
        .trim()
        .to_string()
}

/// Plain SMTP send, run on a blocking thread. Only used when
/// `smtp_port == 25` — Python always uses STARTTLS, which needs a
/// TLS crate this service does not link; port 25 is the only
/// TLS-free configuration, and every other port fails closed.
fn send_smtp_plain_host(
    host: &str,
    port: u16,
    from: &str,
    to_addrs: &[String],
    subject: &str,
    body: &str,
) -> bool {
    use std::io::{BufRead, BufReader, Write};
    use std::net::TcpStream;

    let Ok(stream) = TcpStream::connect((host, port)) else {
        return false;
    };
    let Ok(cloned) = stream.try_clone() else {
        return false;
    };
    let (mut writer, mut reader) = (stream, BufReader::new(cloned));
    let read_line = |reader: &mut BufReader<TcpStream>| -> bool {
        let mut line = String::new();
        matches!(reader.read_line(&mut line), Ok(0..=3))
    };
    if !read_line(&mut reader) {
        return false;
    }
    let step = |writer: &mut TcpStream, cmd: &str, reader: &mut BufReader<TcpStream>| -> bool {
        if writer.write_all(cmd.as_bytes()).is_err() {
            return false;
        }
        read_line(reader)
    };
    if !step(&mut writer, "EHLO pulsegrid\r\n", &mut reader) {
        return false;
    }
    if !step(
        &mut writer,
        &format!("MAIL FROM: <{from}>\r\n"),
        &mut reader,
    ) {
        return false;
    }
    for addr in to_addrs {
        if !step(&mut writer, &format!("RCPT TO: <{addr}>\r\n"), &mut reader) {
            return false;
        }
    }
    if !step(&mut writer, "DATA\r\n", &mut reader) {
        return false;
    }
    let mut message = String::new();
    message.push_str(&format!("From: {from}\r\n"));
    message.push_str(&format!("To: {}\r\n", to_addrs.join(", ")));
    message.push_str(&format!("Subject: {}\r\n", sanitize_header_value(subject)));
    message.push_str("\r\n");
    // Dot-stuff leading dots and normalize line endings.
    for line in body.lines() {
        if line.starts_with('.') {
            message.push('.');
        }
        message.push_str(line);
        message.push_str("\r\n");
    }
    message.push_str(".\r\n");
    if writer.write_all(message.as_bytes()).is_err() {
        return false;
    }
    let _ = read_line(&mut reader);
    let _ = writer.write_all(b"QUIT\r\n");
    true
}

/// Email alert with a log-only dev fallback when SMTP is unconfigured
/// (Python `send_email_alert`). No SMTP host → delivered; port 25 →
/// plain SMTP; any other port fails closed (STARTTLS unavailable).
pub async fn send_email_alert(
    config: &Config,
    to_addrs: &[String],
    subject: &str,
    body: &str,
) -> bool {
    let Some(host) = config.smtp_host.as_deref().filter(|h| !h.trim().is_empty()) else {
        info!(
            "[alert/email dev fallback — SMTP not configured] recipients={}",
            to_addrs.len()
        );
        return true;
    };
    let recipients: Vec<String> = to_addrs
        .iter()
        .map(|a| sanitize_recipient(a))
        .filter(|a| !a.is_empty())
        .collect();
    if recipients.is_empty() {
        warn!("email alert has no usable recipient after sanitizing — not sent");
        return false;
    }
    if config.smtp_port != 25 {
        warn!(
            "email alert not sent: STARTTLS (SMTP port {}) unavailable in Rust port",
            config.smtp_port
        );
        return false;
    }
    let host = host.to_string();
    let from = config.smtp_from.clone();
    let subject = subject.to_string();
    let body = body.to_string();
    tokio::task::spawn_blocking(move || {
        send_smtp_plain_host(&host, 25, &from, &recipients, &subject, &body)
    })
    .await
    .unwrap_or(false)
}

#[allow(clippy::too_many_arguments)]
pub async fn deliver_alert_notification(
    pool: &PgPool,
    config: &Config,
    channel: &AlertChannelRow,
    event_type: &str,
    payload: &Value,
    incident_id: Option<i32>,
    attempt: i32,
    group_id: Option<&str>,
    schedule_retry: bool,
    respect_active_hours: bool,
) -> Result<Option<NotificationDeliveryRow>, ApiError> {
    let Some(cfg_map) = parse_channel_config(channel) else {
        return Ok(None);
    };
    if respect_active_hours && !channel_active_now(channel, None) {
        info!(
            "alert channel {} outside active hours — skipped",
            channel.id
        );
        return Ok(None);
    }
    let attempt = attempt.max(1);
    let payload_obj = as_object(payload);
    match channel.channel_type.as_str() {
        "slack" => {
            let Some(url) = non_empty_str(cfg_map.get("webhook_url")) else {
                warn!(
                    "alert channel {} has no slack webhook_url — skipped",
                    channel.id
                );
                return Ok(None);
            };
            let outcome = post_json_pinned(config, url, &[], payload, "slack").await;
            let (status, success, retryable, error) = outcome_from_post(outcome, "slack");
            Ok(Some(
                write_delivery_row(
                    pool,
                    channel,
                    event_type,
                    incident_id,
                    attempt,
                    group_id,
                    schedule_retry,
                    status,
                    success,
                    retryable,
                    error.as_deref(),
                    payload,
                )
                .await?,
            ))
        }
        "email" => {
            let to_value = payload_obj
                .and_then(|o| o.get("to"))
                .filter(|v| !v.is_null())
                .or_else(|| cfg_map.get("emails"))
                .filter(|v| !v.is_null());
            let Some(to_arr) = to_value.and_then(Value::as_array).filter(|a| !a.is_empty()) else {
                warn!(
                    "alert channel {} has no email recipients — skipped",
                    channel.id
                );
                return Ok(None);
            };
            let to_addrs: Vec<String> = to_arr.iter().map(py_str).collect();
            let subject = py_str_or_empty(payload_obj.and_then(|o| o.get("subject")));
            let body = py_str_or_empty(payload_obj.and_then(|o| o.get("body")));
            let stored = json!({"to": to_addrs, "subject": subject, "body": body});
            let success = send_email_alert(config, &to_addrs, &subject, &body).await;
            Ok(Some(
                write_delivery_row(
                    pool,
                    channel,
                    event_type,
                    incident_id,
                    attempt,
                    group_id,
                    schedule_retry,
                    None,
                    success,
                    !success,
                    if success {
                        None
                    } else {
                        Some("email delivery failed")
                    },
                    &stored,
                )
                .await?,
            ))
        }
        "telegram" | "discord" | "teams" => {
            let text = py_str_or_empty(payload_obj.and_then(|o| o.get("text")));
            let stored = json!({"text": text});
            let outcome = match channel.channel_type.as_str() {
                "telegram" => {
                    let Some(bot_token) = non_empty_str(cfg_map.get("bot_token")) else {
                        warn!(
                            "alert channel {} has no telegram bot_token/chat_id — skipped",
                            channel.id
                        );
                        return Ok(None);
                    };
                    let Some(chat_id) = cfg_map.get("chat_id") else {
                        warn!(
                            "alert channel {} has no telegram bot_token/chat_id — skipped",
                            channel.id
                        );
                        return Ok(None);
                    };
                    if chat_id.is_boolean()
                        || (chat_id.is_string() && chat_id.as_str().is_none_or(str::is_empty))
                        || !(chat_id.is_string() || chat_id.is_number())
                    {
                        warn!(
                            "alert channel {} has no telegram bot_token/chat_id — skipped",
                            channel.id
                        );
                        return Ok(None);
                    }
                    post_json_pinned(
                        config,
                        &format!("https://api.telegram.org/bot{bot_token}/sendMessage"),
                        &[],
                        &json!({"chat_id": chat_id, "text": text}),
                        "telegram",
                    )
                    .await
                }
                "discord" => {
                    let Some(url) = non_empty_str(cfg_map.get("webhook_url")) else {
                        warn!(
                            "alert channel {} has no discord webhook_url — skipped",
                            channel.id
                        );
                        return Ok(None);
                    };
                    post_json_pinned(config, url, &[], &json!({"content": text}), "discord").await
                }
                _ => {
                    let Some(url) = non_empty_str(cfg_map.get("webhook_url")) else {
                        warn!(
                            "alert channel {} has no teams webhook_url — skipped",
                            channel.id
                        );
                        return Ok(None);
                    };
                    post_json_pinned(config, url, &[], &json!({"text": text}), "teams").await
                }
            };
            let (status, success, retryable, error) =
                outcome_from_post(outcome, channel.channel_type.as_str());
            Ok(Some(
                write_delivery_row(
                    pool,
                    channel,
                    event_type,
                    incident_id,
                    attempt,
                    group_id,
                    schedule_retry,
                    status,
                    success,
                    retryable,
                    error.as_deref(),
                    &stored,
                )
                .await?,
            ))
        }
        "pagerduty" | "opsgenie" => {
            let Some(secrets) = crate::core::channel_secrets::decrypt_stored_secrets(
                config,
                &channel.channel_type,
                channel.secrets_json.as_deref(),
            ) else {
                warn!(
                    "alert channel {} has no decryptable {} secret — skipped",
                    channel.id, channel.channel_type
                );
                return Ok(None);
            };
            let text = py_str_or_empty(payload_obj.and_then(|o| o.get("text")));
            let dedup_key = match payload_obj.and_then(|o| o.get("dedup_key")) {
                Some(Value::String(k)) if !k.is_empty() => k.clone(),
                _ => match incident_id {
                    Some(id) => format!("pulsegrid:{}:{id}", channel.org_id),
                    None => format!("pulsegrid:{}:{}", channel.id, Uuid::new_v4().simple()),
                },
            };
            let stored = json!({"text": text, "dedup_key": dedup_key});
            let event_action = if event_type == "incident.resolved" {
                "resolve"
            } else {
                "trigger"
            };
            let severity = extract_severity(&text);
            let summary = py_str_or_empty(payload_obj.and_then(|o| o.get("summary")));
            let summary = if summary.is_empty() {
                text.clone()
            } else {
                summary
            };
            let outcome = if channel.channel_type == "pagerduty" {
                let Some(Value::String(routing_key)) = secrets.get("routing_key") else {
                    warn!(
                        "alert channel {} has no decryptable pagerduty secret — skipped",
                        channel.id
                    );
                    return Ok(None);
                };
                let source = non_empty_str(cfg_map.get("source")).unwrap_or("PulseGrid");
                let service_id = non_empty_str(cfg_map.get("service_id"));
                let pd_severity = match severity.as_str() {
                    "critical" => "critical",
                    "major" => "error",
                    "minor" => "warning",
                    _ => "warning",
                };
                let mut body = json!({
                    "routing_key": routing_key,
                    "event_action": event_action,
                    "dedup_key": dedup_key,
                    "payload": {
                        "summary": summary,
                        "severity": pd_severity,
                        "source": source,
                        "details": {"text": text},
                    }
                });
                if let Some(service_id) = service_id {
                    body["service"] = json!({"id": service_id});
                }
                post_json_pinned(
                    config,
                    "https://events.pagerduty.com/v2/enqueue",
                    &[],
                    &body,
                    "pagerduty",
                )
                .await
            } else {
                let Some(Value::String(api_key)) = secrets.get("api_key") else {
                    warn!(
                        "alert channel {} has no decryptable opsgenie secret — skipped",
                        channel.id
                    );
                    return Ok(None);
                };
                let region = match cfg_map.get("region").and_then(Value::as_str) {
                    Some("eu") => "api.eu.opsgenie.com",
                    _ => "api.opsgenie.com",
                };
                let priority = match cfg_map.get("priority").and_then(Value::as_str) {
                    Some(p @ ("P1" | "P2" | "P3" | "P4" | "P5")) => p.to_string(),
                    _ => match severity.as_str() {
                        "critical" => "P1".to_string(),
                        "major" => "P2".to_string(),
                        "minor" => "P3".to_string(),
                        _ => "P3".to_string(),
                    },
                };
                let team_id = non_empty_str(cfg_map.get("team_id"));
                if event_action == "resolve" {
                    let url = format!(
                        "https://{region}/v2/alerts/{}/close?identifierType=alias",
                        quote_safe(&dedup_key)
                    );
                    post_json_pinned(
                        config,
                        &url,
                        &[("ApiKey", api_key.as_str())],
                        &json!({}),
                        "opsgenie",
                    )
                    .await
                } else {
                    let mut body = json!({
                        "message": text.chars().take(130).collect::<String>(),
                        "alias": dedup_key,
                        "priority": priority,
                    });
                    if let Some(team_id) = team_id {
                        body["responders"] = json!([{"type": "team", "id": team_id}]);
                    }
                    post_json_pinned(
                        config,
                        &format!("https://{region}/v2/alerts"),
                        &[("ApiKey", api_key.as_str())],
                        &body,
                        "opsgenie",
                    )
                    .await
                }
            };
            let (status, success, retryable, error) =
                outcome_from_post(outcome, channel.channel_type.as_str());
            Ok(Some(
                write_delivery_row(
                    pool,
                    channel,
                    event_type,
                    incident_id,
                    attempt,
                    group_id,
                    schedule_retry,
                    status,
                    success,
                    retryable,
                    error.as_deref(),
                    &stored,
                )
                .await?,
            ))
        }
        "sms" => {
            let Some(secrets) = crate::core::channel_secrets::decrypt_stored_secrets(
                config,
                "sms",
                channel.secrets_json.as_deref(),
            ) else {
                warn!(
                    "alert channel {} has no decryptable sms secret — skipped",
                    channel.id
                );
                return Ok(None);
            };
            let Some(from_number) = non_empty_str(cfg_map.get("from_number")) else {
                warn!(
                    "alert channel {} has no sms from_number/recipients — skipped",
                    channel.id
                );
                return Ok(None);
            };
            let Some(recipients) = cfg_map
                .get("recipients")
                .and_then(Value::as_array)
                .filter(|a| !a.is_empty())
                .filter(|a| {
                    a.iter()
                        .all(|r| matches!(r, Value::String(s) if !s.is_empty()))
                })
            else {
                warn!(
                    "alert channel {} has no sms from_number/recipients — skipped",
                    channel.id
                );
                return Ok(None);
            };
            let text = py_str_or_empty(payload_obj.and_then(|o| o.get("text")));
            let targets: Vec<(i32, String)> = match payload_obj
                .and_then(|o| o.get("recipient_index"))
            {
                None | Some(Value::Null) => recipients
                    .iter()
                    .enumerate()
                    .map(|(i, r)| (i as i32, r.as_str().unwrap_or_default().to_string()))
                    .collect(),
                Some(v) if as_int(v).is_some_and(|i| (0..recipients.len() as i64).contains(&i)) => {
                    let idx = as_int(v).unwrap() as usize;
                    vec![(
                        idx as i32,
                        recipients[idx].as_str().unwrap_or_default().to_string(),
                    )]
                }
                Some(_) => {
                    warn!(
                        "alert channel {} has no sms recipient at stored index — skipped",
                        channel.id
                    );
                    return Ok(None);
                }
            };
            let severity = extract_severity(&text);
            let monitor_name = extract_monitor(&text);
            let template = cfg_map.get("body_template").and_then(Value::as_str);
            let (Some(Value::String(account_sid)), Some(Value::String(auth_token))) =
                (secrets.get("account_sid"), secrets.get("auth_token"))
            else {
                warn!(
                    "alert channel {} has no decryptable sms secret — skipped",
                    channel.id
                );
                return Ok(None);
            };
            let url = format!(
                "https://api.twilio.com/2010-04-01/Accounts/{}/Messages.json",
                quote_safe(account_sid)
            );
            let mut first: Option<NotificationDeliveryRow> = None;
            for (index, recipient) in &targets {
                let body = render_sms_body(template, &text, &severity, &monitor_name);
                let outcome = post_form_pinned(
                    config,
                    &url,
                    &[],
                    &[
                        ("From".to_string(), from_number.to_string()),
                        ("To".to_string(), recipient.clone()),
                        ("Body".to_string(), body),
                    ],
                    Some((account_sid.as_str(), auth_token.as_str())),
                    "sms",
                )
                .await;
                let (status, success, retryable, error) = outcome_from_post(outcome, "sms");
                let row = write_delivery_row(
                    pool,
                    channel,
                    event_type,
                    incident_id,
                    attempt,
                    if targets.len() == 1 { group_id } else { None },
                    schedule_retry,
                    status,
                    success,
                    retryable,
                    error.as_deref(),
                    &json!({"text": text, "recipient_index": index}),
                )
                .await?;
                if first.is_none() {
                    first = Some(row);
                }
            }
            Ok(first)
        }
        "webpush" => {
            if config.vapid_private_key.trim().is_empty() {
                warn!(
                    "alert channel {}: VAPID private key not configured — skipped",
                    channel.id
                );
                return Ok(None);
            }
            let Ok(vapid_key) =
                crate::core::webpush::load_ec_private_key(&config.vapid_private_key)
            else {
                warn!(
                    "alert channel {}: invalid VAPID private key — skipped",
                    channel.id
                );
                return Ok(None);
            };
            let text = py_str_or_empty(payload_obj.and_then(|o| o.get("text")));
            let webpush_payload = match incident_id {
                Some(id) => json!({
                    "title": "PulseGrid",
                    "body": text,
                    "url": format!("/dashboard/incidents?incident={id}"),
                    "tag": format!("pulsegrid-incident-{id}"),
                }),
                None => json!({"title": "PulseGrid", "body": text, "url": "/dashboard"}),
            };
            let targets: Vec<PushSubscriptionRow> =
                match payload_obj.and_then(|o| o.get("subscription_id")) {
                    None | Some(Value::Null) => {
                        let rows = sqlx::query_as::<_, PushSubscriptionRow>(
                        "SELECT * FROM push_subscriptions WHERE org_id = $1 ORDER BY id LIMIT 500",
                    )
                    .bind(channel.org_id)
                    .fetch_all(pool)
                    .await
                    .map_err(|_| ApiError::Internal)?;
                        if rows.len() == 500 {
                            warn!(
                                "alert channel {}: push fan-out capped at 500 subscriptions",
                                channel.id
                            );
                        }
                        if rows.is_empty() {
                            info!(
                                "alert channel {}: no push subscriptions in org — skipped",
                                channel.id
                            );
                            return Ok(None);
                        }
                        rows
                    }
                    Some(v) if as_int(v).is_some() => {
                        let id = as_int(v).unwrap() as i32;
                        let row = sqlx::query_as::<_, PushSubscriptionRow>(
                            "SELECT * FROM push_subscriptions WHERE id = $1 AND org_id = $2",
                        )
                        .bind(id)
                        .bind(channel.org_id)
                        .fetch_optional(pool)
                        .await
                        .map_err(|_| ApiError::Internal)?;
                        let Some(row) = row else {
                            warn!(
                            "alert channel {}: stored push subscription {id} not found — skipped",
                            channel.id
                        );
                            return Ok(None);
                        };
                        vec![row]
                    }
                    Some(_) => return Ok(None),
                };
            let vapid_subject = if config.vapid_subject.trim().is_empty() {
                None
            } else {
                Some(config.vapid_subject.as_str())
            };
            let mut first: Option<NotificationDeliveryRow> = None;
            for subscription in &targets {
                let Ok(auth) = crate::core::channel_secrets::decrypt_channel_secret(
                    config,
                    &subscription.auth_encrypted,
                ) else {
                    warn!(
                        "alert channel {}: push subscription {} has no decryptable auth secret — skipped",
                        channel.id, subscription.id
                    );
                    continue;
                };
                let outcome = match crate::core::webpush::send_webpush_message(
                    config,
                    &subscription.endpoint,
                    &subscription.p256dh,
                    &auth,
                    &vapid_key,
                    vapid_subject,
                    &webpush_payload,
                )
                .await
                {
                    Ok(Some(code)) => PostOutcome::Status(code),
                    Ok(None) => PostOutcome::None,
                    Err(()) => {
                        warn!(
                            "alert channel {}: push subscription {} key material unusable — skipped",
                            channel.id, subscription.id
                        );
                        continue;
                    }
                };
                let (status, success, retryable, error) = outcome_from_post(outcome, "webpush");
                if matches!(status, Some(404) | Some(410)) {
                    let _ = sqlx::query("DELETE FROM push_subscriptions WHERE id = $1")
                        .bind(subscription.id)
                        .execute(pool)
                        .await;
                    info!(
                        "push subscription {} pruned after HTTP {}",
                        subscription.id,
                        status.unwrap()
                    );
                }
                let row = write_delivery_row(
                    pool,
                    channel,
                    event_type,
                    incident_id,
                    attempt,
                    if targets.len() == 1 { group_id } else { None },
                    schedule_retry,
                    status,
                    success,
                    retryable,
                    error.as_deref(),
                    &json!({"text": text, "subscription_id": subscription.id}),
                )
                .await?;
                if success {
                    let _ = sqlx::query(
                        "UPDATE push_subscriptions SET last_used_at = now() WHERE id = $1",
                    )
                    .bind(subscription.id)
                    .execute(pool)
                    .await;
                }
                if first.is_none() {
                    first = Some(row);
                }
            }
            Ok(first)
        }
        other => {
            warn!(
                "alert channel {} has unknown type {other:?} — skipped",
                channel.id
            );
            Ok(None)
        }
    }
}

// --- Dispatch helpers (inbound ingestion) ------------------------------------

/// Fire one event at every active org webhook subscribed to it.
/// Best-effort: failures are logged, never propagated.
pub async fn fire_webhooks(
    pool: &PgPool,
    config: &Config,
    org_id: i32,
    event: &str,
    payload: &Value,
) {
    let hooks = sqlx::query_as::<_, WebhookEndpointRow>(
        "SELECT * FROM webhook_endpoints WHERE org_id = $1 AND is_active ORDER BY id",
    )
    .bind(org_id)
    .fetch_all(pool)
    .await
    .unwrap_or_default();
    for hook in &hooks {
        if !hook_subscribed(hook, event) {
            continue;
        }
        if let Err(err) = deliver_webhook(
            pool,
            config,
            hook,
            event,
            &serde_json::to_string(payload).unwrap_or_default(),
            1,
            None,
            true,
        )
        .await
        {
            warn!("webhook fire failed for endpoint {}: {err}", hook.id);
        }
    }
}

/// Fan one incident event out to every active alert channel of the
/// org. Best-effort per channel. This is the Rust port of the
/// alert-channel half of Python `dispatch_alerts` (silences, routing
/// rules, status subscribers and remediation are Phase 6b).
pub async fn dispatch_alert_channels(
    pool: &PgPool,
    config: &Config,
    org_id: i32,
    event_name: &str,
    payload: &Value,
    incident_id: Option<i32>,
) {
    let channels = sqlx::query_as::<_, AlertChannelRow>(
        "SELECT * FROM alert_channels WHERE org_id = $1 AND is_active ORDER BY id",
    )
    .bind(org_id)
    .fetch_all(pool)
    .await
    .unwrap_or_default();
    for channel in &channels {
        let channel_payload = if channel.channel_type == "email" {
            let (subject, body) = alert_subject_and_body(event_name, payload);
            json!({"subject": subject, "body": body})
        } else {
            build_slack_payload(event_name, payload)
        };
        if let Err(err) = deliver_alert_notification(
            pool,
            config,
            channel,
            event_name,
            &channel_payload,
            incident_id,
            1,
            None,
            true,
            true,
        )
        .await
        {
            warn!("alert channel {} dispatch failed: {err}", channel.id);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use chrono::TimeZone;

    #[test]
    fn backoff_matches_python_schedule() {
        assert_eq!(compute_backoff_seconds(1), 30);
        assert_eq!(compute_backoff_seconds(2), 60);
        assert_eq!(compute_backoff_seconds(3), 120);
        assert_eq!(compute_backoff_seconds(0), 30);
        assert_eq!(compute_backoff_seconds(100), 3600);
    }

    #[test]
    fn retryable_classification() {
        assert!(is_retryable(None));
        assert!(is_retryable(Some(429)));
        assert!(is_retryable(Some(500)));
        assert!(is_retryable(Some(503)));
        assert!(!is_retryable(Some(400)));
        assert!(!is_retryable(Some(404)));
        assert!(!is_retryable(Some(200)));
    }

    #[test]
    fn slack_payload_shapes() {
        let payload = json!({
            "incident": {"title": "DB down", "severity": "critical", "monitor": {"name": "api"}, "heartbeat": {}}
        });
        assert_eq!(
            build_slack_payload("incident.opened", &payload),
            json!({"text": "[PulseGrid] Incident OPENED: DB down (severity: critical, monitor: api)"})
        );
        let (subject, body) = alert_subject_and_body("incident.resolved", &payload);
        assert_eq!(subject, "[PulseGrid] Incident RESOLVED: DB down (critical)");
        assert_eq!(
            body,
            "[PulseGrid] Incident RESOLVED: DB down (severity: critical, monitor: api)"
        );
        let empty = build_slack_payload("incident.opened", &json!({}));
        assert_eq!(
            empty,
            json!({"text": "[PulseGrid] Incident OPENED: ? (severity: ?, monitor: ?)"})
        );
    }

    #[test]
    fn severity_and_monitor_extraction() {
        assert_eq!(
            extract_severity("[PulseGrid] Incident OPENED: x (severity: critical, monitor: api)"),
            "critical"
        );
        assert_eq!(extract_severity("no marker"), "warning");
        assert_eq!(extract_monitor("(severity: critical, monitor: api)"), "api");
        assert_eq!(extract_monitor("heartbeat: cron-job)"), "cron-job");
        assert_eq!(extract_monitor("nothing"), "");
    }

    #[test]
    fn sms_body_rendering_and_cap() {
        assert_eq!(
            render_sms_body(None, "db down", "critical", "api"),
            "api is critical: db down"
        );
        assert_eq!(
            render_sms_body(Some("{severity} {text}"), "down", "major", "x"),
            "major down"
        );
        let long = "x".repeat(2000);
        let rendered = render_sms_body(None, &long, "critical", "api");
        assert!(rendered.ends_with('…'));
        assert!(rendered.chars().count() <= 1600);
    }

    #[test]
    fn header_sanitizers_strip_splitlines_boundaries() {
        assert_eq!(sanitize_header_value("a\r\nb\u{85}c"), "a  b c");
        assert_eq!(sanitize_recipient("  a@b.com\u{2028}  "), "a@b.com");
    }

    #[test]
    fn hmac_signing_matches_known_vector() {
        // RFC 4231 test case 2 (key "Jefe").
        assert_eq!(
            sign_payload("Jefe", "what do ya want for nothing?"),
            "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843"
        );
    }

    #[test]
    fn hook_events_null_means_all() {
        let hook = WebhookEndpointRow {
            id: 1,
            org_id: 1,
            name: None,
            url: "https://example.com/hook".into(),
            secret: "s".into(),
            events_json: None,
            max_attempts: 5,
            is_active: true,
            created_at: Utc::now(),
        };
        assert!(hook_subscribed(&hook, "incident.opened"));
        let mut subscribed = hook.clone();
        subscribed.events_json = Some(r#"["incident.opened"]"#.into());
        assert!(hook_subscribed(&subscribed, "incident.opened"));
        assert!(!hook_subscribed(&subscribed, "incident.resolved"));
    }

    #[test]
    fn active_hours_fail_open_and_window_match() {
        let base = AlertChannelRow {
            id: 1,
            org_id: 1,
            channel_type: "slack".into(),
            config_json: "{}".into(),
            secrets_json: None,
            active_hours_json: None,
            is_active: true,
            created_at: Utc::now(),
        };
        assert!(channel_active_now(&base, None));
        // 2026-12-25 is a Friday (weekday 4). 12:00 UTC inside 09:00-17:00.
        let noon = Utc.with_ymd_and_hms(2026, 12, 25, 12, 0, 0).unwrap();
        let mut scheduled = base.clone();
        scheduled.active_hours_json =
            Some(r#"[{"days":[4],"start":"09:00","end":"17:00","timezone":"UTC"}]"#.into());
        assert!(channel_active_now(&scheduled, Some(noon)));
        let early = Utc.with_ymd_and_hms(2026, 12, 25, 8, 0, 0).unwrap();
        assert!(!channel_active_now(&scheduled, Some(early)));
        // Garbage schedule fails open.
        scheduled.active_hours_json = Some("not json".into());
        assert!(channel_active_now(&scheduled, Some(early)));
    }
}
