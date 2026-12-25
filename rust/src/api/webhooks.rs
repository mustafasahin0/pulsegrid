//! Webhook endpoint CRUD, signed test delivery & delivery log (V5.3),
//! ported from `backend/app/api/v1/webhooks.py`.
//!
//! Outbound requests are signed with `X-PulseGrid-Signature:
//! sha256=<hmac_hex>` (HMAC-SHA256 over the JSON payload bytes using the
//! endpoint secret) and carry `X-PulseGrid-Event: <event_type>`. Every
//! delivery attempt — automatic or manual test fire — is logged as a
//! `webhook_deliveries` row visible via `GET /{id}/deliveries`.
//!
//! Issue #124: the endpoint `url` is itself a capability secret — a
//! Slack/Discord/Teams incoming-webhook URL authorises posting to that
//! channel by possession alone. The member-facing reads mask the URL with
//! the shared `REDACTED_VALUE` for everyone but a *human* writer role
//! (`can_reveal_credentials`); the mask is response-only and never written
//! back, so signed delivery keeps working with the real URL. A masked
//! value submitted back as the URL is refused with 422 regardless of the
//! SSRF opt-in, so a read-modify-write PATCH can never destroy the URL.
//! The URL is also never recorded in audit metadata (#261).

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
use serde_json::{json, Value};
use sqlx::PgPool;
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::deps::{fetch_org, require_human, require_role, CurrentMembership};
use crate::api::validation::{
    as_object, field_present, opt_bool, opt_int_range, opt_string_len, parse_json_body,
    range_violation, reject_explicit_nulls, req_string_len, validation_error,
};
use crate::core::delivery::{deliver_webhook, hook_events, WebhookDeliveryRow, WebhookEndpointRow};
use crate::core::redact::{can_reveal_credentials, REDACTED_VALUE};
use crate::core::security::new_token_urlsafe32;
use crate::core::ssrf::{validate_http_url, SystemResolver};
use crate::error::ApiError;
use crate::state::AppState;

/// Event types an endpoint can subscribe to (V5.3).
const WEBHOOK_EVENT_TYPES: [&str; 5] = [
    "incident.opened",
    "incident.resolved",
    "heartbeat.missed",
    "check.status_changed",
    "webhook.test",
];

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct WebhookRead {
    pub id: i32,
    pub org_id: i32,
    pub url: String,
    pub name: Option<String>,
    pub secret_hint: String,
    /// Null means "all events" (legacy endpoint or explicit unsubscribe-all).
    pub events: Option<Vec<String>>,
    pub is_active: bool,
    pub max_attempts: i32,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct WebhookSecret {
    pub secret: String,
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct WebhookDeliveryRead {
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
    pub next_attempt_at: Option<DateTime<Utc>>,
    pub group_id: Option<String>,
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct WebhookTestResult {
    pub delivered: bool,
    pub status_code: Option<i32>,
    pub error: Option<String>,
}

fn loc(field: &str) -> Vec<Value> {
    vec![json!("body"), json!(field)]
}

fn secret_hint(secret: &str) -> String {
    format!("{}…", secret.chars().take(8).collect::<String>())
}

fn to_read(hook: &WebhookEndpointRow, reveal_secrets: bool) -> WebhookRead {
    WebhookRead {
        id: hook.id,
        org_id: hook.org_id,
        url: if reveal_secrets {
            hook.url.clone()
        } else {
            REDACTED_VALUE.to_string()
        },
        name: hook.name.clone(),
        secret_hint: secret_hint(&hook.secret),
        events: hook_events(hook),
        is_active: hook.is_active,
        max_attempts: hook.max_attempts,
        created_at: hook.created_at,
    }
}

fn to_delivery_read(row: &WebhookDeliveryRow) -> WebhookDeliveryRead {
    WebhookDeliveryRead {
        id: row.id,
        endpoint_id: row.endpoint_id,
        event_type: row.event_type.clone(),
        payload_json: row.payload_json.clone(),
        response_status: row.response_status,
        duration_ms: row.duration_ms,
        success: row.success,
        error_message: row.error_message.clone(),
        delivered_at: row.delivered_at,
        attempt: row.attempt,
        status: row.status.clone(),
        next_attempt_at: row.next_attempt_at,
        group_id: row.group_id.clone(),
    }
}

/// Refuse a masked value submitted back as the endpoint URL (issue #124).
fn reject_masked_url(value: Option<&str>) -> Result<(), ApiError> {
    if value == Some(REDACTED_VALUE) {
        Err(ApiError::unprocessable(
            "url cannot be set to a redacted value",
        ))
    } else {
        Ok(())
    }
}

async fn get_org_webhook(
    pool: &PgPool,
    org_id: i32,
    webhook_id: i32,
) -> Result<WebhookEndpointRow, ApiError> {
    let hook = sqlx::query_as::<_, WebhookEndpointRow>(
        "SELECT * FROM webhook_endpoints WHERE id = $1 AND org_id = $2",
    )
    .bind(webhook_id)
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    hook.ok_or_else(|| ApiError::not_found("Webhook not found"))
}

/// Validate an `events` value (present key; null → None = all events).
/// Returns the validated list, or `None` for an explicit null.
fn parse_events(value: &Value) -> Result<Option<Vec<String>>, ApiError> {
    if value.is_null() {
        return Ok(None);
    }
    let Some(items) = value.as_array() else {
        return Err(validation_error(
            loc("events"),
            "Input should be a valid list",
            "list_type",
        ));
    };
    let mut events = Vec::with_capacity(items.len());
    for item in items {
        let Some(event) = item.as_str() else {
            return Err(validation_error(
                loc("events"),
                "Input should be a valid string",
                "string_type",
            ));
        };
        events.push(event.to_string());
    }
    let mut unknown: Vec<&str> = events
        .iter()
        .map(String::as_str)
        .filter(|e| !WEBHOOK_EVENT_TYPES.contains(e))
        .collect();
    unknown.sort_unstable();
    unknown.dedup();
    if !unknown.is_empty() {
        return Err(range_violation(&format!(
            "unknown webhook event types: {}",
            unknown.join(", ")
        )));
    }
    Ok(Some(events))
}

fn ssrf_check(state: &AppState, url: &str) -> Result<(), ApiError> {
    validate_http_url(&state.config.ssrf, &SystemResolver, url)
        .map_err(|err| ApiError::unprocessable(err.to_string()))
}

fn events_json(events: &Option<Vec<String>>) -> Option<String> {
    events
        .as_ref()
        .and_then(|items| serde_json::to_string(items).ok())
}

#[utoipa::path(
    get,
    path = "/api/v1/webhooks",
    operation_id = "list_webhooks",
    responses(
        (status = 200, description = "Webhooks for the current org", body = Vec<WebhookRead>),
        (status = 401, description = "Unauthorized"),
    ),
    security(("BearerAuth" = [])),
)]
pub async fn list_webhooks(
    State(state): State<Arc<AppState>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
) -> Result<Json<Vec<WebhookRead>>, ApiError> {
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, WebhookEndpointRow>(
        "SELECT * FROM webhook_endpoints WHERE org_id = $1 ORDER BY id",
    )
    .bind(membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let reveal = can_reveal_credentials(
        Some(&membership.role),
        principal.is_api_key(),
    );
    Ok(Json(rows.iter().map(|h| to_read(h, reveal)).collect()))
}

#[utoipa::path(
    post,
    path = "/api/v1/webhooks",
    operation_id = "create_webhook",
    request_body(content = serde_json::Value, description = "WebhookCreateRequest"),
    responses(
        (status = 201, description = "Created webhook", body = WebhookRead),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 422, description = "Validation error"),
    ),
)]
pub async fn create_webhook(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    peer: Option<Extension<ConnectInfo<SocketAddr>>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    body_bytes: Bytes,
) -> Result<(StatusCode, Json<WebhookRead>), ApiError> {
    require_role(&membership, &["owner", "admin"])?;
    let body = parse_json_body(&body_bytes)?;
    let obj = as_object(&body)?;
    let url = req_string_len(&body, "url", 8, 2048)?;
    ssrf_check(&state, &url)?;
    reject_masked_url(Some(&url))?;
    let secret = match opt_string_len(&body, "secret", None, Some(128))? {
        Some(value) if !value.is_empty() => value,
        _ => format!("whsec_{}", new_token_urlsafe32()),
    };
    let name = opt_string_len(&body, "name", None, Some(120))?;
    let events = if field_present(&body, "events") {
        parse_events(obj.get("events").unwrap_or(&Value::Null))?
    } else {
        None
    };
    let is_active = opt_bool(&body, "is_active")?.unwrap_or(true);
    let max_attempts = if field_present(&body, "max_attempts") && obj.get("max_attempts").is_some_and(Value::is_null) {
        return Err(validation_error(
            loc("max_attempts"),
            "Input should be a valid integer",
            "int_type",
        ));
    } else {
        opt_int_range(&body, "max_attempts", Some(1), Some(10))?
            .unwrap_or(5)
    };

    let pool = state.require_pool()?;
    let mut tx = begin(pool).await?;
    let hook = sqlx::query_as::<_, WebhookEndpointRow>(
        "INSERT INTO webhook_endpoints \
         (org_id, url, name, secret, events_json, is_active, max_attempts) \
         VALUES ($1, $2, $3, $4, $5, $6, $7) RETURNING *",
    )
    .bind(membership.org_id)
    .bind(&url)
    .bind(&name)
    .bind(&secret)
    .bind(events_json(&events))
    .bind(is_active)
    .bind(max_attempts)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    let ip = request_client_ip(
        &headers,
        peer.map(|ext| ext.0 .0),
        &state.config.trusted_proxy_hosts,
    );
    // Issue #261: the URL is a capability secret and never audited.
    record_audit(
        &mut *tx,
        membership.org_id,
        "webhook.create",
        "webhook",
        Some(&hook.id.to_string()),
        actor_id(&principal),
        Some(&json!({ "events": events })),
        ip.as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    // Capture moment: the URL the caller's own request just submitted.
    Ok((StatusCode::CREATED, Json(to_read(&hook, true))))
}

#[utoipa::path(
    patch,
    path = "/api/v1/webhooks/{webhook_id}",
    operation_id = "update_webhook",
    request_body(content = serde_json::Value, description = "WebhookPatchRequest"),
    responses(
        (status = 200, description = "Updated webhook", body = WebhookRead),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 404, description = "Webhook not found"),
        (status = 422, description = "Validation error"),
    ),
    params(
        ("webhook_id" = i32, Path, description = "Webhook id"),
    ),
)]
pub async fn update_webhook(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    peer: Option<Extension<ConnectInfo<SocketAddr>>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    Path(webhook_id): Path<i32>,
    body_bytes: Bytes,
) -> Result<Json<WebhookRead>, ApiError> {
    require_role(&membership, &["owner", "admin"])?;
    let body = parse_json_body(&body_bytes)?;
    let obj = as_object(&body)?;
    reject_explicit_nulls(&body, &["url", "is_active"])?;

    // Schema-level validation first, mirroring the Python model validators.
    let url_update = if field_present(&body, "url") {
        let url = opt_string_len(&body, "url", Some(8), Some(2048))?
            .ok_or_else(|| validation_error(loc("url"), "Field required", "missing"))?;
        ssrf_check(&state, &url)?;
        reject_masked_url(Some(&url))?;
        Some(url)
    } else {
        None
    };
    let name_update = if field_present(&body, "name") {
        opt_string_len(&body, "name", None, Some(120))?
    } else {
        None
    };
    let events_update = if field_present(&body, "events") {
        Some(parse_events(obj.get("events").unwrap_or(&Value::Null))?)
    } else {
        None
    };
    let is_active_update = if field_present(&body, "is_active") {
        Some(opt_bool(&body, "is_active")?.ok_or_else(|| {
            validation_error(loc("is_active"), "Field required", "missing")
        })?)
    } else {
        None
    };
    let max_attempts_update = if field_present(&body, "max_attempts") {
        // An explicit null means "leave unchanged" and is not a change.
        if obj.get("max_attempts").is_some_and(Value::is_null) {
            None
        } else {
            Some(opt_int_range(&body, "max_attempts", Some(1), Some(10))?
                .ok_or_else(|| validation_error(loc("max_attempts"), "Field required", "missing"))?)
        }
    } else {
        None
    };

    // Changed field names: present fields after the max_attempts-null
    // pop, before the events wholesale replacement counts as a change.
    let mut changed: Vec<&str> = Vec::new();
    if field_present(&body, "url") {
        changed.push("url");
    }
    if field_present(&body, "name") {
        changed.push("name");
    }
    if field_present(&body, "events") {
        changed.push("events");
    }
    if field_present(&body, "is_active") {
        changed.push("is_active");
    }
    if field_present(&body, "max_attempts")
        && !obj.get("max_attempts").is_some_and(Value::is_null)
    {
        changed.push("max_attempts");
    }
    changed.sort_unstable();

    let pool = state.require_pool()?;
    let mut hook = get_org_webhook(pool, membership.org_id, webhook_id).await?;
    if let Some(url) = url_update {
        hook.url = url;
    }
    if field_present(&body, "name") {
        hook.name = name_update;
    }
    if let Some(events) = events_update {
        hook.events_json = events_json(&events);
    }
    if let Some(is_active) = is_active_update {
        hook.is_active = is_active;
    }
    if let Some(max_attempts) = max_attempts_update {
        hook.max_attempts = max_attempts as i32;
    }

    let ip = request_client_ip(
        &headers,
        peer.map(|ext| ext.0 .0),
        &state.config.trusted_proxy_hosts,
    );
    let mut tx = begin(pool).await?;
    sqlx::query(
        "UPDATE webhook_endpoints \
         SET url = $1, name = $2, events_json = $3, is_active = $4, max_attempts = $5 \
         WHERE id = $6 AND org_id = $7",
    )
    .bind(&hook.url)
    .bind(&hook.name)
    .bind(&hook.events_json)
    .bind(hook.is_active)
    .bind(hook.max_attempts)
    .bind(hook.id)
    .bind(membership.org_id)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        membership.org_id,
        "webhook.update",
        "webhook",
        Some(&hook.id.to_string()),
        actor_id(&principal),
        Some(&json!({ "name": hook.name, "changed": changed })),
        ip.as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    // A PATCH need not carry a url, so only a human writer role sees a
    // pre-existing URL echoed back.
    let reveal = can_reveal_credentials(
        Some(&membership.role),
        principal.is_api_key(),
    );
    Ok(Json(to_read(&hook, reveal)))
}

#[utoipa::path(
    delete,
    path = "/api/v1/webhooks/{webhook_id}",
    operation_id = "delete_webhook",
    responses(
        (status = 204, description = "Webhook deleted"),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 404, description = "Webhook not found"),
    ),
    params(
        ("webhook_id" = i32, Path, description = "Webhook id"),
    ),
)]
pub async fn delete_webhook(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    peer: Option<Extension<ConnectInfo<SocketAddr>>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    Path(webhook_id): Path<i32>,
) -> Result<StatusCode, ApiError> {
    require_role(&membership, &["owner", "admin"])?;
    let pool = state.require_pool()?;
    let hook = get_org_webhook(pool, membership.org_id, webhook_id).await?;
    let ip = request_client_ip(
        &headers,
        peer.map(|ext| ext.0 .0),
        &state.config.trusted_proxy_hosts,
    );
    let mut tx = begin(pool).await?;
    record_audit(
        &mut *tx,
        membership.org_id,
        "webhook.delete",
        "webhook",
        Some(&hook.id.to_string()),
        actor_id(&principal),
        Some(&json!({ "name": hook.name })),
        ip.as_deref(),
    )
    .await?;
    sqlx::query("DELETE FROM webhook_endpoints WHERE id = $1 AND org_id = $2")
        .bind(hook.id)
        .bind(membership.org_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

#[utoipa::path(
    get,
    path = "/api/v1/webhooks/{webhook_id}/secret",
    operation_id = "reveal_webhook_secret",
    responses(
        (status = 200, description = "Full signing secret", body = WebhookSecret),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires role: owner, admin, or human principal"),
        (status = 404, description = "Webhook not found"),
    ),
    params(
        ("webhook_id" = i32, Path, description = "Webhook id"),
    ),
)]
pub async fn reveal_secret(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    peer: Option<Extension<ConnectInfo<SocketAddr>>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    Path(webhook_id): Path<i32>,
) -> Result<Json<WebhookSecret>, ApiError> {
    require_role(&membership, &["owner", "admin"])?;
    require_human(&principal)?;
    let pool = state.require_pool()?;
    let hook = get_org_webhook(pool, membership.org_id, webhook_id).await?;
    let ip = request_client_ip(
        &headers,
        peer.map(|ext| ext.0 .0),
        &state.config.trusted_proxy_hosts,
    );
    let mut tx = begin(pool).await?;
    record_audit(
        &mut *tx,
        membership.org_id,
        "webhook.secret.reveal",
        "webhook",
        Some(&hook.id.to_string()),
        actor_id(&principal),
        // The secret value itself is never written to the audit log.
        Some(&json!({ "name": hook.name })),
        ip.as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(WebhookSecret {
        secret: hook.secret,
    }))
}

#[derive(Debug, Deserialize)]
pub struct DeliveryListQuery {
    pub limit: Option<i64>,
    pub status: Option<String>,
}

#[utoipa::path(
    get,
    path = "/api/v1/webhooks/{webhook_id}/deliveries",
    operation_id = "list_webhook_deliveries",
    responses(
        (status = 200, description = "Delivery attempts for the webhook", body = Vec<WebhookDeliveryRead>),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Webhook not found"),
    ),
    params(
        ("webhook_id" = i32, Path, description = "Webhook id"),
    ),
)]
pub async fn list_deliveries(
    State(state): State<Arc<AppState>>,
    CurrentMembership { membership, .. }: CurrentMembership,
    Path(webhook_id): Path<i32>,
    Query(query): Query<DeliveryListQuery>,
) -> Result<Json<Vec<WebhookDeliveryRead>>, ApiError> {
    let limit = query.limit.unwrap_or(50);
    if !(1..=200).contains(&limit) {
        return Err(validation_error(
            vec![json!("query"), json!("limit")],
            "Input should be greater than or equal to 1 and less than or equal to 200",
            "less_than_equal",
        ));
    }
    let pool = state.require_pool()?;
    get_org_webhook(pool, membership.org_id, webhook_id).await?;
    let rows = match &query.status {
        Some(status) => {
            sqlx::query_as::<_, WebhookDeliveryRow>(
                "SELECT * FROM webhook_deliveries \
                 WHERE endpoint_id = $1 AND status = $2 ORDER BY id DESC LIMIT $3",
            )
            .bind(webhook_id)
            .bind(status)
            .bind(limit)
            .fetch_all(pool)
            .await
            .map_err(|_| ApiError::Internal)?
        }
        None => {
            sqlx::query_as::<_, WebhookDeliveryRow>(
                "SELECT * FROM webhook_deliveries \
                 WHERE endpoint_id = $1 ORDER BY id DESC LIMIT $2",
            )
            .bind(webhook_id)
            .bind(limit)
            .fetch_all(pool)
            .await
            .map_err(|_| ApiError::Internal)?
        }
    };
    Ok(Json(rows.iter().map(to_delivery_read).collect()))
}

#[utoipa::path(
    post,
    path = "/api/v1/webhooks/{webhook_id}/deliveries/{delivery_id}/replay",
    operation_id = "retry_webhook_delivery",
    responses(
        (status = 200, description = "Replayed delivery attempt", body = WebhookDeliveryRead),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 404, description = "Webhook or delivery not found"),
        (status = 409, description = "Delivery cannot be replayed"),
    ),
    params(
        ("webhook_id" = i32, Path, description = "Webhook id"),
        ("delivery_id" = i32, Path, description = "Delivery id"),
    ),
)]
pub async fn retry_delivery(
    State(state): State<Arc<AppState>>,
    CurrentMembership { membership, .. }: CurrentMembership,
    Path((webhook_id, delivery_id)): Path<(i32, i32)>,
) -> Result<Json<WebhookDeliveryRead>, ApiError> {
    require_role(&membership, &["owner", "admin"])?;
    let pool = state.require_pool()?;
    let hook = get_org_webhook(pool, membership.org_id, webhook_id).await?;
    let delivery = sqlx::query_as::<_, WebhookDeliveryRow>(
        "SELECT * FROM webhook_deliveries WHERE id = $1",
    )
    .bind(delivery_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let Some(delivery) = delivery else {
        return Err(ApiError::not_found("Delivery not found"));
    };
    if delivery.endpoint_id != hook.id {
        return Err(ApiError::not_found("Delivery not found"));
    }
    let effective_status = match &delivery.status {
        Some(status) => status.clone(),
        None => {
            if delivery.success {
                "delivered".to_string()
            } else {
                "failed".to_string()
            }
        }
    };
    if !["failed", "dead"].contains(&effective_status.as_str()) {
        return Err(ApiError::conflict(format!(
            "Delivery in status '{effective_status}' cannot be replayed"
        )));
    }
    let current = delivery.attempt.max(1);
    let mut max_attempt: Option<i32> = None;
    if let Some(group_id) = &delivery.group_id {
        max_attempt = sqlx::query_scalar::<_, Option<i32>>(
            "SELECT MAX(attempt) FROM webhook_deliveries \
             WHERE endpoint_id = $1 AND group_id = $2",
        )
        .bind(hook.id)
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
    let replayed = deliver_webhook(
        pool,
        &state.config,
        &hook,
        &delivery.event_type,
        &delivery.payload_json,
        next_attempt,
        delivery.group_id.as_deref(),
        true,
    )
    .await?;
    Ok(Json(to_delivery_read(&replayed)))
}

#[utoipa::path(
    post,
    path = "/api/v1/webhooks/{webhook_id}/test",
    operation_id = "test_webhook",
    responses(
        (status = 200, description = "Test delivery result", body = WebhookTestResult),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 404, description = "Webhook not found"),
    ),
    params(
        ("webhook_id" = i32, Path, description = "Webhook id"),
    ),
)]
pub async fn test_webhook(
    State(state): State<Arc<AppState>>,
    CurrentMembership { membership, .. }: CurrentMembership,
    Path(webhook_id): Path<i32>,
) -> Result<Json<WebhookTestResult>, ApiError> {
    require_role(&membership, &["owner", "admin"])?;
    let pool = state.require_pool()?;
    let hook = get_org_webhook(pool, membership.org_id, webhook_id).await?;
    let org = fetch_org(&state, membership.org_id).await?;
    let payload = json!({
        "event": "webhook.test",
        "org": org.slug,
        "sent_at": Utc::now().to_rfc3339(),
        "message": "PulseGrid test delivery",
    });
    // An explicit test fire always delivers — even to endpoints whose
    // subscription list excludes webhook.test — single attempt, no
    // retry scheduling, so the synchronous result stays truthful.
    let delivery = deliver_webhook(
        pool,
        &state.config,
        &hook,
        "webhook.test",
        &serde_json::to_string(&payload).unwrap_or_default(),
        1,
        None,
        false,
    )
    .await?;
    Ok(Json(WebhookTestResult {
        delivered: delivery.success,
        status_code: delivery.response_status,
        error: delivery.error_message,
    }))
}
