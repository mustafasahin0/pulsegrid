//! Port of `backend/app/core/remediation.py` — auto-remediation webhook
//! actions fired when incidents open.
//!
//! Port notes:
//! * The Python executor runs against an `AsyncSession` and commits
//!   between phases (reserve, then fire). This port takes a `PgPool`
//!   and commits each phase as its own statement, matching the
//!   observable behaviour: a committed `pending` reservation exists
//!   before the outbound call, and a unique violation on the partial
//!   index `uq_remediation_runs_one_pending_per_action` loses the race.
//! * The outbound call re-pins every redirect hop through
//!   `core::ssrf::pin_http_url` and strips credential headers on
//!   cross-origin hops (issue #256 posture in the worker's
//!   `_ssrf_guarded_request`). Python's `_fire_action` relied on
//!   httpx's default redirect following after pinning only the first
//!   URL; re-pinning is strictly safer and preserves the final-status
//!   semantics. At most 10 hops, mirroring `_MAX_REDIRECTS`.
//! * All error strings stored on a run are URL-stripped via
//!   `core::redact::strip_urls` (issues #89/#261): a run's `error` is
//!   returned to every org member. Logs name actions by id only.

use crate::core::redact::strip_urls;
use crate::core::ssrf::{pin_http_url, SsrfBlocked, SsrfConfig};
use crate::error::ApiError;
use chrono::{DateTime, Utc};
use std::collections::BTreeMap;
use std::net::{IpAddr, SocketAddr};
use std::time::{Duration, Instant};
use tracing::{info, warn};

/// The only trigger fired today — actions carry it as a string column.
pub const REMEDIATION_TRIGGER: &str = "incident_opened";
/// The only action type today: an outbound HTTP request.
pub const REMEDIATION_ACTION_TYPE: &str = "webhook";

/// Run statuses. `pending` rows are reservations made before the
/// outbound call is sent (issue #164); `skipped` rows record cooldown
/// blocks and in-flight collisions (no HTTP call).
pub const RUN_PENDING: &str = "pending";
pub const RUN_SUCCESS: &str = "success";
pub const RUN_FAILED: &str = "failed";
pub const RUN_SKIPPED: &str = "skipped";

/// Issue #164: how long a `pending` reservation may stay unclaimed
/// before it is treated as a crashed fire and expired.
pub const RESERVATION_TTL_SECONDS: i64 = 120;

const MAX_REDIRECTS: usize = 10;
const FIRE_TIMEOUT: Duration = Duration::from_secs(10);

/// A `RemediationAction` row projected to the fields the executor needs.
#[derive(Debug, Clone, PartialEq)]
pub struct RemediationActionData {
    pub id: i32,
    pub org_id: i32,
    pub name: String,
    pub monitor_id: Option<i32>,
    pub trigger: String,
    pub action_type: String,
    pub url: String,
    pub method: String,
    pub headers: BTreeMap<String, String>,
    pub body_template: Option<String>,
    pub cooldown_seconds: i32,
    pub enabled: bool,
}

/// A `RemediationRun` row projected to the fields the executor returns.
#[derive(Debug, Clone, PartialEq)]
pub struct RemediationRunRecord {
    pub id: i32,
    pub action_id: i32,
    pub incident_id: Option<i32>,
    pub status: String,
    pub response_code: Option<i32>,
    pub duration_ms: Option<i32>,
    pub error: Option<String>,
    pub created_at: DateTime<Utc>,
}

/// Substitute `{{monitor.name}}` / `{{incident.id}}` in a template.
/// Unknown placeholders are left untouched; a missing monitor name
/// renders as the empty string and a missing incident id as `"0"`.
pub fn render_remediation_template(
    template: &str,
    monitor_name: Option<&str>,
    incident_id: Option<i32>,
) -> String {
    let monitor_value = monitor_name.unwrap_or("");
    let incident_value = incident_id.map_or_else(|| "0".to_string(), |id| id.to_string());
    let mut out = String::with_capacity(template.len());
    let mut rest = template;
    while let Some(open) = rest.find("{{") {
        out.push_str(&rest[..open]);
        let after = &rest[open + 2..];
        match parse_template_var(after) {
            Some((key, consumed)) => {
                out.push_str(if key == "monitor.name" {
                    monitor_value
                } else {
                    &incident_value
                });
                rest = &after[consumed..];
            }
            None => {
                out.push_str("{{");
                rest = after;
            }
        }
    }
    out.push_str(rest);
    out
}

/// If `after` starts with `\s*(monitor\.name|incident\.id)\s*}}`, return
/// the key and the number of bytes consumed (including the closing
/// braces); otherwise `None`.
fn parse_template_var(after: &str) -> Option<(&'static str, usize)> {
    let trimmed = after.trim_start_matches(|c: char| c.is_whitespace());
    let (key, tail) = trimmed
        .strip_prefix("monitor.name")
        .map(|t| ("monitor.name", t))
        .or_else(|| {
            trimmed
                .strip_prefix("incident.id")
                .map(|t| ("incident.id", t))
        })?;
    let tail = tail.trim_start_matches(|c: char| c.is_whitespace());
    tail.strip_prefix("}}").map(|rest| {
        // Bytes consumed = total length minus the remaining tail.
        (key, after.len() - rest.len())
    })
}

fn is_unique_violation(err: &sqlx::Error) -> bool {
    matches!(err, sqlx::Error::Database(db_err) if db_err.code().as_deref() == Some("23505"))
}

async fn insert_run(
    pool: &sqlx::PgPool,
    action_id: i32,
    incident_id: Option<i32>,
    status: Option<&str>,
    error: Option<String>,
) -> Result<RemediationRunRecord, ApiError> {
    let row: (i32, DateTime<Utc>) = sqlx::query_as(
        "INSERT INTO remediation_runs (action_id, incident_id, status, error) \
         VALUES ($1, $2, $3, $4) RETURNING id, created_at",
    )
    .bind(action_id)
    .bind(incident_id)
    .bind(status)
    .bind(error)
    .fetch_one(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(RemediationRunRecord {
        id: row.0,
        action_id,
        incident_id,
        status: status.unwrap_or_default().to_string(),
        response_code: None,
        duration_ms: None,
        error: None,
        created_at: row.1,
    })
}

async fn update_run_outcome(
    pool: &sqlx::PgPool,
    run_id: i32,
    status: &str,
    response_code: Option<i32>,
    duration_ms: i32,
    error: Option<String>,
) -> Result<(), ApiError> {
    sqlx::query(
        "UPDATE remediation_runs \
         SET status = $2, response_code = $3, duration_ms = $4, error = $5 \
         WHERE id = $1",
    )
    .bind(run_id)
    .bind(status)
    .bind(response_code)
    .bind(duration_ms)
    .bind(error)
    .execute(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(())
}

/// The most recent real attempt (success/failed) of an action.
/// `skipped` runs never count: a cooldown block must not extend the
/// cooldown window it is measured against.
pub async fn last_attempt(
    pool: &sqlx::PgPool,
    action_id: i32,
) -> Result<Option<RemediationRunRecord>, ApiError> {
    type RunRow = (
        i32,
        Option<i32>,
        String,
        Option<i32>,
        Option<i32>,
        Option<String>,
        DateTime<Utc>,
    );
    let row: Option<RunRow> = sqlx::query_as(
        "SELECT id, incident_id, status, response_code, duration_ms, error, created_at \
         FROM remediation_runs \
         WHERE action_id = $1 AND status IN ('success', 'failed') \
         ORDER BY id DESC LIMIT 1",
    )
    .bind(action_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(row.map(|r| RemediationRunRecord {
        id: r.0,
        action_id,
        incident_id: r.1,
        status: r.2,
        response_code: r.3,
        duration_ms: r.4,
        error: r.5,
        created_at: r.6,
    }))
}

/// Delete `pending` rows older than the TTL (crashed fires). Deleting —
/// rather than marking `failed` — keeps the stale row out of
/// `last_attempt`: marking it failed would feed the cooldown check a
/// phantom attempt and suppress the next real fire.
pub async fn expire_stale_reservations(
    pool: &sqlx::PgPool,
    action_id: i32,
    now: DateTime<Utc>,
) -> Result<u64, ApiError> {
    let cutoff = now - chrono::Duration::seconds(RESERVATION_TTL_SECONDS);
    let result = sqlx::query(
        "DELETE FROM remediation_runs \
         WHERE action_id = $1 AND status = 'pending' AND created_at < $2",
    )
    .bind(action_id)
    .bind(cutoff)
    .execute(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    if result.rows_affected() > 0 {
        warn!(
            "expired {} stale remediation reservation(s) (action id {})",
            result.rows_affected(),
            action_id
        );
    }
    Ok(result.rows_affected())
}

/// Commit a `pending` reservation for one fire, or return `None` when a
/// concurrent reserve won the partial-unique-index race.
pub async fn reserve_attempt(
    pool: &sqlx::PgPool,
    action: &RemediationActionData,
    incident_id: Option<i32>,
    now: DateTime<Utc>,
) -> Result<Option<RemediationRunRecord>, ApiError> {
    expire_stale_reservations(pool, action.id, now).await?;
    match sqlx::query_as::<_, (i32, DateTime<Utc>)>(
        "INSERT INTO remediation_runs (action_id, incident_id, status) \
         VALUES ($1, $2, 'pending') RETURNING id, created_at",
    )
    .bind(action.id)
    .bind(incident_id)
    .fetch_one(pool)
    .await
    {
        Ok(row) => Ok(Some(RemediationRunRecord {
            id: row.0,
            action_id: action.id,
            incident_id,
            status: RUN_PENDING.to_string(),
            response_code: None,
            duration_ms: None,
            error: None,
            created_at: row.1,
        })),
        Err(err) if is_unique_violation(&err) => Ok(None),
        Err(_) => Err(ApiError::Internal),
    }
}

/// Send one action's outbound call and record the outcome on `run`.
/// The run row is expected to already exist (inserted by the caller);
/// its outcome fields are updated before returning.
async fn fire_on_row(
    pool: &sqlx::PgPool,
    ssrf: &SsrfConfig,
    action: &RemediationActionData,
    run: &RemediationRunRecord,
    monitor_name: Option<&str>,
) -> Result<RemediationRunRecord, ApiError> {
    let body: Option<String> = action
        .body_template
        .as_deref()
        .filter(|template| !template.is_empty())
        .map(|template| render_remediation_template(template, monitor_name, run.incident_id));

    let mut headers: BTreeMap<String, String> = BTreeMap::new();
    if body.is_some() {
        headers.insert("Content-Type".to_string(), "application/json".to_string());
    }
    headers.extend(action.headers.iter().map(|(k, v)| (k.clone(), v.clone())));

    let started = Instant::now();
    let outcome = fire_request(ssrf, action, body.as_deref(), &headers).await;
    let duration_ms = i32::try_from(started.elapsed().as_millis()).unwrap_or(i32::MAX);

    let (status, response_code, error) = match outcome {
        Ok(code) => {
            if (200..300).contains(&code) {
                (RUN_SUCCESS, Some(code), None)
            } else {
                (RUN_FAILED, Some(code), Some(format!("HTTP {code}")))
            }
        }
        Err(FireFailure::Ssrf(blocked)) => (
            RUN_FAILED,
            None,
            Some(format!("SSRFBlocked: {}", strip_urls(&blocked.to_string()))),
        ),
        Err(FireFailure::Transport(message)) => (RUN_FAILED, None, Some(strip_urls(&message))),
    };
    update_run_outcome(
        pool,
        run.id,
        status,
        response_code,
        duration_ms,
        error.clone(),
    )
    .await?;
    let record = RemediationRunRecord {
        status: status.to_string(),
        response_code,
        duration_ms: Some(duration_ms),
        error,
        ..run.clone()
    };
    if record.status == RUN_SUCCESS {
        // Name the action by its id, never its URL — an action URL
        // carries whatever credential the target system needs.
        info!(
            "remediation action (id {}) -> {} in {}ms",
            action.id,
            record.response_code.unwrap_or_default(),
            duration_ms
        );
    } else {
        warn!(
            "remediation action (id {}) failed: {}",
            action.id,
            record.error.as_deref().unwrap_or("unknown error")
        );
    }
    Ok(record)
}

enum FireFailure {
    Ssrf(SsrfBlocked),
    Transport(String),
}

/// One pinned, redirect-following fire. Each hop is re-pinned through
/// `pin_http_url`; credential headers are stripped when the redirect
/// crosses origins (issue #256 posture).
async fn fire_request(
    ssrf: &SsrfConfig,
    action: &RemediationActionData,
    body: Option<&str>,
    headers: &BTreeMap<String, String>,
) -> Result<i32, FireFailure> {
    let mut current_url = action.url.clone();
    let mut method = parse_method(&action.method);
    let mut current_headers: Vec<(String, String)> = headers
        .iter()
        .map(|(k, v)| (k.clone(), v.clone()))
        .collect();
    let mut current_body: Option<String> = body.map(str::to_string);
    for hop in 0..=MAX_REDIRECTS {
        let (request_url, client) = build_pinned_client(ssrf, &current_url).await?;
        let mut req = client.request(method.clone(), &request_url);
        for (name, value) in &current_headers {
            req = req.header(name.as_str(), value.as_str());
        }
        if let Some(payload) = &current_body {
            req = req.body(payload.clone());
        }
        let resp = req
            .send()
            .await
            .map_err(|err| FireFailure::Transport(transport_message(&err)))?;
        let status = resp.status().as_u16();
        if !(300..400).contains(&status) || hop == MAX_REDIRECTS {
            return Ok(i32::from(status));
        }
        let Some(location) = resp.headers().get("location").and_then(|v| v.to_str().ok()) else {
            return Ok(i32::from(status));
        };
        let next_url = resolve_redirect(&current_url, location)
            .ok_or_else(|| FireFailure::Transport("RedirectError: invalid redirect URL".into()))?;
        if method != reqwest::Method::GET
            && method != reqwest::Method::HEAD
            && (301..=303).contains(&status)
        {
            method = reqwest::Method::GET;
            current_body = None;
        }
        if origin_key(&current_url) != origin_key(&next_url) {
            current_headers.retain(|(name, _)| !is_credential_header(name));
        }
        current_url = next_url;
    }
    // Unreachable: the loop always returns on the last hop.
    Ok(0)
}

/// Build a no-redirect client for `url` with the URL pinned to a
/// validated IP (via `reqwest` `resolve` when a host header is needed,
/// so Host/SNI stay the original host).
async fn build_pinned_client(
    ssrf: &SsrfConfig,
    url: &str,
) -> Result<(String, reqwest::Client), FireFailure> {
    let (pinned_url, host_header, sni) =
        pin_http_url(ssrf, url).await.map_err(FireFailure::Ssrf)?;
    let mut builder = reqwest::Client::builder()
        .timeout(FIRE_TIMEOUT)
        .redirect(reqwest::redirect::Policy::none());
    let request_url = match host_header {
        Some(header) => {
            let pinned = url::Url::parse(&pinned_url)
                .map_err(|_| FireFailure::Transport("RequestError: malformed pinned URL".into()))?;
            let (Some(ip), Some(port)) = (
                pinned.host_str().and_then(|h| h.parse::<IpAddr>().ok()),
                pinned.port_or_known_default(),
            ) else {
                return Err(FireFailure::Transport(
                    "RequestError: malformed pinned URL".into(),
                ));
            };
            let original_host = sni.unwrap_or_else(|| host_from_header(&header));
            let mut restored = pinned.clone();
            restored
                .set_host(Some(original_host.as_str()))
                .map_err(|_| FireFailure::Transport("RequestError: malformed pinned URL".into()))?;
            builder = builder.resolve(&original_host, SocketAddr::new(ip, port));
            restored.to_string()
        }
        None => pinned_url,
    };
    let client = builder
        .build()
        .map_err(|_| FireFailure::Transport("RequestError: client build failed".into()))?;
    Ok((request_url, client))
}

fn host_from_header(header: &str) -> String {
    // Host header is `host` or `host:port` (bracketed IPv6 when needed).
    if let Some(stripped) = header.strip_prefix('[') {
        return stripped.split(']').next().unwrap_or(stripped).to_string();
    }
    header
        .rsplit_once(':')
        .filter(|(_, port)| !port.is_empty() && port.chars().all(|c| c.is_ascii_digit()))
        .map(|(host, _)| host.to_string())
        .unwrap_or_else(|| header.to_string())
}

fn parse_method(raw: &str) -> reqwest::Method {
    match raw.trim().to_ascii_uppercase().as_str() {
        "GET" => reqwest::Method::GET,
        "POST" => reqwest::Method::POST,
        "PUT" => reqwest::Method::PUT,
        "PATCH" => reqwest::Method::PATCH,
        "DELETE" => reqwest::Method::DELETE,
        "HEAD" => reqwest::Method::HEAD,
        _ => reqwest::Method::POST,
    }
}

fn resolve_redirect(current_url: &str, location: &str) -> Option<String> {
    let base = url::Url::parse(current_url).ok()?;
    let next = base.join(location).ok()?;
    Some(next.to_string())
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

fn is_credential_header(name: &str) -> bool {
    let lower = name.to_ascii_lowercase();
    lower == "authorization"
        || lower == "cookie"
        || lower == "proxy-authorization"
        || lower == "x-api-key"
        || lower.ends_with("-token")
        || lower.contains("secret")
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

/// Fire one action and persist the outcome as a `RemediationRun`.
///
/// Manual test-fire path: neither reserves nor honours the cooldown —
/// an operator firing a test expects the hook to run now.
pub async fn execute_remediation_action(
    pool: &sqlx::PgPool,
    ssrf: &SsrfConfig,
    action: &RemediationActionData,
    incident_id: Option<i32>,
    monitor_name: Option<&str>,
) -> Result<RemediationRunRecord, ApiError> {
    let run = insert_run(pool, action.id, incident_id, Some(RUN_PENDING), None).await?;
    fire_on_row(pool, ssrf, action, &run, monitor_name).await
}

/// Cooldown-check one action, reserve the attempt, then fire it.
/// Actions with no cooldown window fire on every incident and skip
/// the reservation entirely.
pub async fn apply_action(
    pool: &sqlx::PgPool,
    ssrf: &SsrfConfig,
    action: &RemediationActionData,
    incident_id: i32,
    monitor_name: Option<&str>,
) -> Result<RemediationRunRecord, ApiError> {
    let now = Utc::now();
    if action.cooldown_seconds > 0 {
        if let Some(last) = last_attempt(pool, action.id).await? {
            let elapsed = (now - last.created_at).num_seconds();
            if elapsed < i64::from(action.cooldown_seconds) {
                let run = insert_run(
                    pool,
                    action.id,
                    Some(incident_id),
                    Some(RUN_SKIPPED),
                    Some(format!(
                        "cooldown active ({elapsed:.0}s since last attempt, window {}s)",
                        action.cooldown_seconds
                    )),
                )
                .await?;
                info!(
                    "remediation action (id {}, org {}) skipped (cooldown)",
                    action.id, action.org_id
                );
                return Ok(run);
            }
        }
        match reserve_attempt(pool, action, Some(incident_id), now).await? {
            Some(reserved) => fire_on_row(pool, ssrf, action, &reserved, monitor_name).await,
            None => {
                let run = insert_run(
                    pool,
                    action.id,
                    Some(incident_id),
                    Some(RUN_SKIPPED),
                    Some("another attempt of this action is already in flight".to_string()),
                )
                .await?;
                info!(
                    "remediation action (id {}, org {}) skipped (attempt in flight)",
                    action.id, action.org_id
                );
                Ok(run)
            }
        }
    } else {
        execute_remediation_action(pool, ssrf, action, Some(incident_id), monitor_name).await
    }
}

/// Load one action org-scoped by primary key. `None` when the row is
/// gone or belongs to another org — callers must not distinguish the
/// two (no cross-tenant existence oracle).
pub async fn load_org_action_data(
    pool: &sqlx::PgPool,
    org_id: i32,
    action_id: i32,
) -> Result<Option<RemediationActionData>, ApiError> {
    type ActionRow = (
        i32,
        i32,
        String,
        Option<i32>,
        String,
        String,
        String,
        String,
        Option<String>,
        Option<String>,
        i32,
        bool,
    );
    let row: Option<ActionRow> = sqlx::query_as(
        "SELECT id, org_id, name, monitor_id, trigger, action_type, url, \
         method, headers::text, body_template, cooldown_seconds, enabled \
         FROM remediation_actions WHERE id = $1 AND org_id = $2",
    )
    .bind(action_id)
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(row.map(
        |(
            id,
            org_id,
            name,
            monitor_id,
            trigger,
            action_type,
            url,
            method,
            headers_text,
            body_template,
            cooldown,
            enabled,
        )| {
            RemediationActionData {
                id,
                org_id,
                name,
                monitor_id,
                trigger,
                action_type,
                url,
                method,
                // `headers` is nullable (no headers map on create
                // stores NULL); decode NULL as no headers.
                headers: headers_text
                    .as_deref()
                    .map(parse_headers_json)
                    .unwrap_or_default(),
                body_template,
                cooldown_seconds: cooldown,
                enabled,
            }
        },
    ))
}

/// Re-validate a loaded action before firing it. The agent drain calls
/// this after the proposal was made, so a row disabled or re-typed in
/// the meantime never fires. Pure (no I/O) so both the executor-side
/// re-check and the sweep share one definition of "executable".
pub fn validate_action_executable(action: &RemediationActionData) -> Result<(), String> {
    if !action.enabled {
        return Err("remediation action is disabled".to_string());
    }
    if action.trigger != REMEDIATION_TRIGGER {
        return Err("unsupported remediation trigger".to_string());
    }
    if action.action_type != REMEDIATION_ACTION_TYPE {
        return Err("unsupported remediation action type".to_string());
    }
    if action.url.trim().is_empty() {
        return Err("remediation action has no URL".to_string());
    }
    match action.method.trim().to_ascii_uppercase().as_str() {
        "GET" | "POST" | "PUT" | "PATCH" | "DELETE" | "HEAD" => {}
        _ => return Err("unsupported remediation method".to_string()),
    }
    if action.cooldown_seconds < 0 {
        return Err("remediation action has a negative cooldown".to_string());
    }
    Ok(())
}

/// Run every enabled action matching one freshly opened incident.
/// Heartbeat incidents (no monitor) only match org-wide actions.
pub async fn maybe_run_remediation(
    pool: &sqlx::PgPool,
    ssrf: &SsrfConfig,
    org_id: i32,
    incident_id: i32,
) -> Result<Vec<RemediationRunRecord>, ApiError> {
    let incident: Option<(Option<i32>, i32)> =
        sqlx::query_as("SELECT monitor_id, org_id FROM incidents WHERE id = $1")
            .bind(incident_id)
            .fetch_optional(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
    let Some((monitor_id, incident_org_id)) = incident else {
        return Ok(Vec::new());
    };
    if incident_org_id != org_id {
        return Ok(Vec::new());
    }
    let mut monitor_name: Option<String> = None;
    if let Some(mid) = monitor_id {
        monitor_name = sqlx::query_as::<_, (String,)>(
            "SELECT name FROM monitors WHERE id = $1 AND org_id = $2",
        )
        .bind(mid)
        .bind(org_id)
        .fetch_optional(pool)
        .await
        .map_err(|_| ApiError::Internal)?
        .map(|row| row.0);
    }

    type ActionRow = (
        i32,
        String,
        Option<i32>,
        String,
        String,
        String,
        String,
        Option<String>,
        String,
        i32,
        bool,
    );
    let rows: Vec<ActionRow> = sqlx::query_as(
        "SELECT id, name, monitor_id, trigger, action_type, url, method, body_template, \
             headers::text, cooldown_seconds, enabled FROM remediation_actions \
             WHERE org_id = $1 AND enabled IS TRUE \
             AND (monitor_id IS NULL OR monitor_id = $2) ORDER BY id",
    )
    .bind(org_id)
    .bind(monitor_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;

    let mut runs = Vec::new();
    for (
        id,
        name,
        mon_id,
        trigger,
        action_type,
        url,
        method,
        body_template,
        headers_text,
        cooldown,
        enabled,
    ) in rows
    {
        if !enabled {
            continue;
        }
        let headers = parse_headers_json(&headers_text);
        let action = RemediationActionData {
            id,
            org_id,
            name,
            monitor_id: mon_id,
            trigger,
            action_type,
            url,
            method,
            headers,
            body_template,
            cooldown_seconds: cooldown,
            enabled,
        };
        runs.push(apply_action(pool, ssrf, &action, incident_id, monitor_name.as_deref()).await?);
    }
    Ok(runs)
}

/// Parse the stored `headers` JSON text into a `BTreeMap`; corrupt or
/// non-object values fall back to `{}` (mirrors the Python property).
fn parse_headers_json(text: &str) -> BTreeMap<String, String> {
    let Ok(Value::Object(map)) = serde_json::from_str::<Value>(text) else {
        return BTreeMap::new();
    };
    map.into_iter()
        .map(|(key, value)| match value {
            Value::String(text) => (key, text),
            other => (key, other.to_string()),
        })
        .collect()
}

type Value = serde_json::Value;

/// Fire remediation actions for every `incident.opened` in a batch.
/// Best-effort: one failing action never raises into the caller.
pub async fn run_remediation_from_events(
    pool: &sqlx::PgPool,
    ssrf: &SsrfConfig,
    org_id: i32,
    webhook_events: &[(String, serde_json::Value)],
) {
    for (event_name, payload) in webhook_events {
        if event_name != "incident.opened" {
            continue;
        }
        let Some(incident_id) = payload
            .get("incident")
            .and_then(|incident| incident.get("id"))
            .and_then(serde_json::Value::as_i64)
            .and_then(|id| i32::try_from(id).ok())
        else {
            continue;
        };
        if maybe_run_remediation(pool, ssrf, org_id, incident_id)
            .await
            .is_err()
        {
            warn!("remediation failed (org {org_id}, incident {incident_id})");
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn template_substitution() {
        assert_eq!(
            render_remediation_template("{{monitor.name}}:{{incident.id}}", Some("api"), Some(7)),
            "api:7"
        );
        assert_eq!(
            render_remediation_template("{{ monitor.name }} {{ incident.id }}", None, None),
            " 0"
        );
    }

    #[test]
    fn template_unknown_placeholders_untouched() {
        assert_eq!(
            render_remediation_template("{{foo.bar}} {{monitor.name}}", Some("db"), Some(3)),
            "{{foo.bar}} db"
        );
        assert_eq!(
            render_remediation_template("{{monitor.name", Some("db"), Some(3)),
            "{{monitor.name"
        );
        assert_eq!(
            render_remediation_template("{{monitor.namex}}", Some("db"), Some(3)),
            "{{monitor.namex}}"
        );
    }

    #[test]
    fn template_empty_and_plain() {
        assert_eq!(render_remediation_template("", Some("x"), Some(1)), "");
        assert_eq!(
            render_remediation_template("no vars", Some("x"), Some(1)),
            "no vars"
        );
    }

    fn executable_action() -> RemediationActionData {
        RemediationActionData {
            id: 1,
            org_id: 1,
            name: "hook".to_string(),
            monitor_id: Some(3),
            trigger: REMEDIATION_TRIGGER.to_string(),
            action_type: REMEDIATION_ACTION_TYPE.to_string(),
            url: "https://example.com/hook".to_string(),
            method: "POST".to_string(),
            headers: BTreeMap::new(),
            body_template: None,
            cooldown_seconds: 0,
            enabled: true,
        }
    }

    #[test]
    fn validate_accepts_canonical_webhook() {
        assert!(validate_action_executable(&executable_action()).is_ok());
        let mut lower = executable_action();
        lower.method = "get".to_string();
        assert!(validate_action_executable(&lower).is_ok());
    }

    #[test]
    fn validate_rejects_disabled_empty_url_bad_method_negative_cooldown() {
        let mut action = executable_action();
        action.enabled = false;
        assert!(validate_action_executable(&action).is_err());

        let mut action = executable_action();
        action.url = "  ".to_string();
        assert!(validate_action_executable(&action).is_err());

        let mut action = executable_action();
        action.method = "OPTIONS".to_string();
        assert!(validate_action_executable(&action).is_err());

        let mut action = executable_action();
        action.cooldown_seconds = -1;
        assert!(validate_action_executable(&action).is_err());
    }

    #[test]
    fn validate_rejects_wrong_trigger_and_action_type() {
        let mut action = executable_action();
        action.trigger = "incident_resolved".to_string();
        assert!(validate_action_executable(&action).is_err());

        let mut action = executable_action();
        action.action_type = "ssh".to_string();
        assert!(validate_action_executable(&action).is_err());
    }
}
