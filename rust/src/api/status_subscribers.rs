//! Port of `backend/app/api/v1/status_subscribers.py` (V6.3).
//!
//! Public side (no auth):
//! - `POST /api/v1/public/status/{slug}/subscribe` — subscribe by email or
//!   webhook URL. Email rows start pending (double opt-in, issue #98) and
//!   only a digest of the confirmation token is stored (issue #403);
//!   unsubscribe tokens are likewise stored as SHA-256 digests (issue #418).
//! - `POST /api/v1/public/status/{slug}/unsubscribe/{token}` — deactivate
//!   by digest lookup, consuming any pending confirmation token.
//!
//! Auth side (dashboard): list subscribers, delete (writer-gated), and the
//! broadcast delivery log. `endpoint` is third-party contact data, so
//! member-facing reads mask it with [`crate::core::redact::REDACTED_VALUE`]
//! for everyone but a *human* writer role (issue #97), and the delete audit
//! row records only the non-sensitive `channel` (issue #272).
//!
//! Issue #137's one-row-per-subscriber guarantee is the DB unique
//! constraint on `(org_id, channel, endpoint)`; the INSERT loser re-reads
//! the winner's row and answers through the same
//! [`apply_existing_subscription`] path as the sequential subscribe, so the
//! race path and the fast path cannot drift apart.
//!
//! Email delivery: the Rust service has no SMTP transport/config yet, so
//! [`send_subscription_confirmation`] mirrors Python's `send_email_alert`
//! dev fallback — log the rendered email and report success. The DB state
//! transitions (pending rows, rotated digests) behave identically.

use std::collections::HashMap;
use std::net::SocketAddr;
use std::sync::Arc;

use axum::{
    body::Bytes,
    extract::{ConnectInfo, Path, Query, State},
    http::{HeaderMap, StatusCode},
    Json,
};
use chrono::{DateTime, Utc};
use serde::Serialize;
use serde_json::{json, Value};
use sqlx::{FromRow, PgPool};
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::monitors::{require_writer, ssrf_error};
use crate::api::validation::{as_object, parse_json_body, validation_error};
use crate::core::redact::{can_reveal_credentials, REDACTED_VALUE};
use crate::core::security::{hash_token, new_token_urlsafe32};
use crate::core::ssrf::{validate_http_url, SystemResolver};
use crate::error::ApiError;
use crate::state::AppState;

use super::deps::CurrentMembership;

const SUBSCRIBED_MESSAGE: &str =
    "Subscribed — you'll get status updates when incidents are posted.";
const CONFIRMATION_SENT_MESSAGE: &str =
    "Confirmation sent — follow the link we just emailed to activate status updates.";
const ALREADY_SUBSCRIBED_MESSAGE: &str =
    "This subscriber is already on the list for status updates.";

const SUBSCRIBER_COLUMNS: &str = "id, org_id, channel, endpoint, is_active, created_at";

#[derive(Debug, Clone, FromRow)]
pub(crate) struct OrgLite {
    pub(crate) id: i32,
    pub(crate) name: String,
    pub(crate) slug: String,
}

#[derive(Debug, FromRow, Clone)]
pub(crate) struct SubscriberRow {
    id: i32,
    org_id: i32,
    channel: String,
    endpoint: String,
    is_active: bool,
    created_at: DateTime<Utc>,
}

#[derive(Debug, FromRow)]
struct NotificationRow {
    id: i32,
    subscriber_id: i32,
    incident_id: i32,
    status: String,
    created_at: DateTime<Utc>,
    subscriber_endpoint: String,
    channel: String,
    incident_title: String,
    event_type: Option<String>,
    attempts: Option<i32>,
    next_attempt_at: Option<DateTime<Utc>>,
    last_error: Option<String>,
    delivered_at: Option<DateTime<Utc>>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct SubscribeResponse {
    pub status: String,
    pub message: String,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct UnsubscribeResponse {
    pub status: String,
    pub message: String,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct StatusSubscriberRead {
    pub id: i32,
    pub org_id: i32,
    pub channel: String,
    pub endpoint: String,
    pub is_active: bool,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct SubscriberNotificationRead {
    pub id: i32,
    pub subscriber_id: i32,
    pub incident_id: i32,
    pub status: String,
    pub created_at: DateTime<Utc>,
    pub subscriber_endpoint: String,
    pub channel: String,
    pub incident_title: String,
    pub event_type: String,
    pub attempts: i32,
    pub next_attempt_at: Option<DateTime<Utc>>,
    pub last_error: Option<String>,
    pub delivered_at: Option<DateTime<Utc>>,
}

async fn get_public_org(pool: &PgPool, slug: &str) -> Result<OrgLite, ApiError> {
    sqlx::query_as::<_, OrgLite>("SELECT id, name, slug FROM organizations WHERE slug = $1")
        .bind(slug)
        .fetch_optional(pool)
        .await
        .map_err(|_| ApiError::Internal)?
        .ok_or_else(|| ApiError::NotFound("Status page not found".to_string()))
}

pub(crate) async fn find_subscriber(
    pool: &PgPool,
    org_id: i32,
    channel: &str,
    endpoint: &str,
) -> Result<Option<SubscriberRow>, ApiError> {
    sqlx::query_as::<_, SubscriberRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {SUBSCRIBER_COLUMNS} FROM status_subscribers \
         WHERE org_id = $1 AND channel = $2 AND endpoint = $3"
    )))
    .bind(org_id)
    .bind(channel)
    .bind(endpoint)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)
}

pub(crate) async fn send_subscription_confirmation(
    org: &OrgLite,
    sub: &SubscriberRow,
    confirm_token: &str,
) {
    let confirm_url = format!(
        "/api/v1/status/{}/subscribe/confirm?token={confirm_token}",
        org.slug
    );
    let body = format!(
        "{} was submitted to subscribe to {}'s status updates.\n\n\
         Confirm your subscription: {confirm_url}\n\n\
         You will not receive any emails until you confirm. If you did not \
         submit this address, you can ignore this message — nothing else \
         is needed.",
        sub.endpoint, org.name
    );
    // Log-only delivery, mirroring `send_email_alert`'s unconfigured-SMTP
    // fallback; the pending row and rotated digest are already committed
    // by the caller before this runs.
    tracing::info!(
        target: "pulsegrid.api.status_subscribers",
        "[subscription/email dev fallback — SMTP not configured] to={} subject={} body_len={}",
        sub.endpoint,
        format!("Confirm your status subscription for {}", org.name),
        body.len()
    );
}

/// Settle a subscribe against a row that already exists (issue #98).
/// Returns `(status_code, response)`; the active branch answers 200,
/// the pending-email and webhook-reactivation branches keep 201, matching
/// Python's `Response` mutation.
pub(crate) async fn apply_existing_subscription(
    pool: &PgPool,
    org: &OrgLite,
    existing: &SubscriberRow,
    already_subscribed_message: &str,
) -> Result<(StatusCode, SubscribeResponse), ApiError> {
    if existing.is_active {
        return Ok((
            StatusCode::OK,
            SubscribeResponse {
                status: "already_subscribed".to_string(),
                message: already_subscribed_message.to_string(),
            },
        ));
    }
    if existing.channel == "email" {
        // Rotate to a fresh plaintext, storing only its digest (#403).
        let raw_token = new_token_urlsafe32();
        sqlx::query("UPDATE status_subscribers SET confirm_token = $1 WHERE id = $2")
            .bind(hash_token(&raw_token))
            .bind(existing.id)
            .execute(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
        send_subscription_confirmation(org, existing, &raw_token).await;
        return Ok((
            StatusCode::CREATED,
            SubscribeResponse {
                status: "confirmation_sent".to_string(),
                message: CONFIRMATION_SENT_MESSAGE.to_string(),
            },
        ));
    }
    // Webhook rows reactivate immediately (#98 scopes confirmation to email).
    sqlx::query("UPDATE status_subscribers SET is_active = TRUE WHERE id = $1")
        .bind(existing.id)
        .execute(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
    Ok((
        StatusCode::CREATED,
        SubscribeResponse {
            status: "subscribed".to_string(),
            message: SUBSCRIBED_MESSAGE.to_string(),
        },
    ))
}

fn fail_open_response(channel: &str) -> (StatusCode, SubscribeResponse) {
    if channel == "email" {
        (
            StatusCode::OK,
            SubscribeResponse {
                status: "confirmation_sent".to_string(),
                message: CONFIRMATION_SENT_MESSAGE.to_string(),
            },
        )
    } else {
        (
            StatusCode::OK,
            SubscribeResponse {
                status: "subscribed".to_string(),
                message: SUBSCRIBED_MESSAGE.to_string(),
            },
        )
    }
}

fn is_valid_email_shape(value: &str) -> bool {
    // Python: ^[^@\s]+@[^@\s]+\.[^@\s]+$
    let Some((local, rest)) = value.split_once('@') else {
        return false;
    };
    !local.is_empty()
        && !local.chars().any(|c| c.is_whitespace())
        && !rest.is_empty()
        && !rest.chars().any(|c| c.is_whitespace())
        && !rest.contains('@')
        && rest
            .chars()
            .any(|c| c == '.' && !rest.starts_with('.') && !rest.ends_with('.'))
}

fn parse_subscribe_body(state: &AppState, bytes: &[u8]) -> Result<(String, String), ApiError> {
    let body = parse_json_body(bytes)?;
    let obj = as_object(&body)?;
    let channel = match obj.get("channel") {
        None | Some(Value::Null) => "email".to_string(),
        Some(Value::String(v)) if v == "email" || v == "webhook" => v.clone(),
        Some(Value::String(_v)) => {
            return Err(validation_error(
                vec![json!("body"), json!("channel")],
                "Input should be 'email' or 'webhook'",
                "enum",
            ));
        }
        Some(_) => {
            return Err(validation_error(
                vec![json!("body"), json!("channel")],
                "Input should be a valid string",
                "string_type",
            ));
        }
    };
    let Some(Value::String(raw_endpoint)) = obj.get("endpoint") else {
        return Err(validation_error(
            vec![json!("body"), json!("endpoint")],
            "Field required",
            "missing",
        ));
    };
    let endpoint = raw_endpoint.trim();
    if endpoint.is_empty() {
        return Err(validation_error(
            vec![json!("body"), json!("endpoint")],
            "endpoint is required",
            "value_error",
        ));
    }
    if endpoint.chars().count() > 500 {
        return Err(validation_error(
            vec![json!("body"), json!("endpoint")],
            "String should have at most 500 characters",
            "string_too_long",
        ));
    }
    let endpoint = if channel == "email" {
        if !is_valid_email_shape(endpoint) {
            return Err(validation_error(
                vec![json!("body"), json!("endpoint")],
                "endpoint must be a valid email address",
                "value_error",
            ));
        }
        endpoint.to_ascii_lowercase()
    } else {
        if !endpoint.starts_with("http://") && !endpoint.starts_with("https://") {
            return Err(validation_error(
                vec![json!("body"), json!("endpoint")],
                "webhook endpoint must start with http:// or https://",
                "value_error",
            ));
        }
        // Issue #62 (SSRF): the public subscribe endpoint must not become
        // an unauthenticated SSRF vector into the worker.
        validate_http_url(&state.config.ssrf, &SystemResolver, endpoint).map_err(ssrf_error)?;
        endpoint.to_string()
    };
    Ok((channel, endpoint))
}

#[utoipa::path(
    post,
    path = "/api/v1/public/status/{org_slug}/subscribe",
    operation_id = "public_subscribe",
    params(("org_slug" = String, Path, description = "Status page slug")),
    responses(
        (status = 200, description = "Already subscribed / race-loser settlement", body = SubscribeResponse),
        (status = 201, description = "Subscribed or confirmation sent", body = SubscribeResponse),
        (status = 404, description = "Status page not found"),
    ),
    request_body(content = serde_json::Value, description = "StatusSubscriberSubscribeRequest"),
)]
pub async fn public_subscribe(
    State(state): State<Arc<AppState>>,
    Path(org_slug): Path<String>,
    body: Bytes,
) -> Result<(StatusCode, Json<SubscribeResponse>), ApiError> {
    let pool = state.require_pool()?;
    let org = get_public_org(pool, &org_slug).await?;
    let (channel, endpoint) = parse_subscribe_body(&state, &body)?;

    if let Some(existing) = find_subscriber(pool, org.id, &channel, &endpoint).await? {
        let (code, resp) =
            apply_existing_subscription(pool, &org, &existing, ALREADY_SUBSCRIBED_MESSAGE).await?;
        return Ok((code, Json(resp)));
    }

    let is_email = channel == "email";
    let raw_confirm_token = if is_email {
        Some(new_token_urlsafe32())
    } else {
        None
    };
    let confirm_digest = raw_confirm_token.as_deref().map(hash_token);
    let insert = sqlx::query(
        "INSERT INTO status_subscribers \
         (org_id, channel, endpoint, unsubscribe_token, confirm_token, is_active) \
         VALUES ($1, $2, $3, $4, $5, $6)",
    )
    .bind(org.id)
    .bind(&channel)
    .bind(&endpoint)
    .bind(hash_token(&new_token_urlsafe32()))
    .bind(&confirm_digest)
    .bind(!is_email)
    .execute(pool)
    .await;
    let org_id = org.id;
    if let Err(_err) = insert {
        // Issue #137: the SELECT and INSERT are not atomic. Settle
        // against the winner's row; if no winner row exists this was not
        // the subscriber race and the failure stays a 500.
        match find_subscriber(pool, org_id, &channel, &endpoint).await {
            Ok(Some(winner)) => {
                let (code, resp) =
                    apply_existing_subscription(pool, &org, &winner, ALREADY_SUBSCRIBED_MESSAGE)
                        .await?;
                Ok((code, Json(resp)))
            }
            Ok(None) => Err(ApiError::Internal),
            Err(_) => {
                let (code, resp) = fail_open_response(&channel);
                Ok((code, Json(resp)))
            }
        }
    } else if is_email {
        let sub = SubscriberRow {
            id: 0,
            org_id,
            channel: channel.clone(),
            endpoint: endpoint.clone(),
            is_active: false,
            created_at: Utc::now(),
        };
        if let Some(raw) = raw_confirm_token {
            send_subscription_confirmation(&org, &sub, &raw).await;
        }
        Ok((
            StatusCode::CREATED,
            Json(SubscribeResponse {
                status: "confirmation_sent".to_string(),
                message: CONFIRMATION_SENT_MESSAGE.to_string(),
            }),
        ))
    } else {
        Ok((
            StatusCode::CREATED,
            Json(SubscribeResponse {
                status: "subscribed".to_string(),
                message: SUBSCRIBED_MESSAGE.to_string(),
            }),
        ))
    }
}

#[utoipa::path(
    post,
    path = "/api/v1/public/status/{org_slug}/unsubscribe/{token}",
    operation_id = "public_unsubscribe",
    params(
        ("org_slug" = String, Path, description = "Status page slug"),
        ("token" = String, Path, description = "Unsubscribe token from the incident email"),
    ),
    responses(
        (status = 200, description = "Unsubscribed", body = UnsubscribeResponse),
        (status = 404, description = "Status page or unsubscribe token not found"),
    ),
)]
pub async fn public_unsubscribe(
    State(state): State<Arc<AppState>>,
    Path((org_slug, token)): Path<(String, String)>,
) -> Result<Json<UnsubscribeResponse>, ApiError> {
    let pool = state.require_pool()?;
    let org = get_public_org(pool, &org_slug).await?;
    // Issue #418: the column holds a digest, so hash the link token first.
    let affected = sqlx::query(
        "UPDATE status_subscribers SET is_active = FALSE, confirm_token = NULL \
         WHERE org_id = $1 AND unsubscribe_token = $2",
    )
    .bind(org.id)
    .bind(hash_token(&token))
    .execute(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .rows_affected();
    if affected == 0 {
        return Err(ApiError::NotFound("Invalid unsubscribe token".to_string()));
    }
    Ok(Json(UnsubscribeResponse {
        status: "unsubscribed".to_string(),
        message: "You have been unsubscribed from status updates.".to_string(),
    }))
}

fn reveal_for(membership: &CurrentMembership) -> bool {
    can_reveal_credentials(
        Some(&membership.membership.role),
        membership.principal.is_api_key(),
    )
}

fn subscriber_read(row: &SubscriberRow, reveal_secrets: bool) -> StatusSubscriberRead {
    StatusSubscriberRead {
        id: row.id,
        org_id: row.org_id,
        channel: row.channel.clone(),
        endpoint: if reveal_secrets {
            row.endpoint.clone()
        } else {
            REDACTED_VALUE.to_string()
        },
        is_active: row.is_active,
        created_at: row.created_at,
    }
}

#[utoipa::path(
    get,
    path = "/api/v1/status-subscribers",
    operation_id = "list_subscribers",
    responses(
        (status = 200, description = "The org's subscribers", body = [StatusSubscriberRead]),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn list_subscribers(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<Json<Vec<StatusSubscriberRead>>, ApiError> {
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, SubscriberRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {SUBSCRIBER_COLUMNS} FROM status_subscribers \
         WHERE org_id = $1 ORDER BY created_at DESC, id DESC"
    )))
    .bind(membership.membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let reveal = reveal_for(&membership);
    Ok(Json(
        rows.iter()
            .map(|r| subscriber_read(r, reveal))
            .collect::<Vec<_>>(),
    ))
}

#[utoipa::path(
    delete,
    path = "/api/v1/status-subscribers/{subscriber_id}",
    operation_id = "delete_subscriber",
    params(("subscriber_id" = i32, Path, description = "Subscriber id")),
    responses(
        (status = 204, description = "Subscriber removed"),
        (status = 404, description = "Subscriber not found"),
        (status = 403, description = "Requires role: owner, admin"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn delete_subscriber(
    State(state): State<Arc<AppState>>,
    Path(subscriber_id): Path<i32>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
) -> Result<StatusCode, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let mut tx = begin(pool).await?;
    let row: Option<SubscriberRow> =
        sqlx::query_as::<_, SubscriberRow>(sqlx::AssertSqlSafe(format!(
            "SELECT {SUBSCRIBER_COLUMNS} FROM status_subscribers \
         WHERE id = $1 AND org_id = $2"
        )))
        .bind(subscriber_id)
        .bind(org_id)
        .fetch_optional(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    let Some(row) = row else {
        return Err(ApiError::NotFound("Subscriber not found".to_string()));
    };
    record_audit(
        &mut *tx,
        org_id,
        "status_subscriber.delete",
        "status_subscriber",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        // Issue #272: endpoint deliberately excluded from audit metadata.
        Some(&json!({ "channel": row.channel })),
        request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts).as_deref(),
    )
    .await?;
    sqlx::query("DELETE FROM status_subscribers WHERE id = $1")
        .bind(row.id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

fn query_param_error(field: &str, msg: &str, typ: &str) -> ApiError {
    validation_error(
        vec![serde_json::json!("query"), serde_json::json!(field)],
        msg,
        typ,
    )
}

fn parse_query_int(
    params: &HashMap<String, String>,
    field: &str,
    default: i64,
) -> Result<i64, ApiError> {
    let Some(raw) = params.get(field) else {
        return Ok(default);
    };
    raw.parse::<i64>()
        .map_err(|_| query_param_error(field, "Input should be a valid integer", "int_parsing"))
}

#[utoipa::path(
    get,
    path = "/api/v1/status-subscribers/notifications",
    operation_id = "list_notifications",
    params(
        ("limit" = Option<i64>, Query, description = "Page size (1-200, default 50)"),
    ),
    responses(
        (status = 200, description = "Broadcast delivery log", body = [SubscriberNotificationRead]),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn list_notifications(
    State(state): State<Arc<AppState>>,
    Query(params): Query<HashMap<String, String>>,
    membership: CurrentMembership,
) -> Result<Json<Vec<SubscriberNotificationRead>>, ApiError> {
    let limit = parse_query_int(&params, "limit", 50)?;
    if limit < 1 {
        return Err(query_param_error(
            "limit",
            "Input should be greater than or equal to 1",
            "greater_than_equal",
        ));
    }
    if limit > 200 {
        return Err(query_param_error(
            "limit",
            "Input should be less than or equal to 200",
            "less_than_equal",
        ));
    }
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, NotificationRow>(
        "SELECT n.id, n.subscriber_id, n.incident_id, n.status, n.created_at, \
         s.endpoint AS subscriber_endpoint, s.channel, i.title AS incident_title, \
         n.event_type, n.attempts, n.next_attempt_at, n.last_error, n.delivered_at \
         FROM subscriber_notifications n \
         JOIN status_subscribers s ON s.id = n.subscriber_id \
         JOIN incidents i ON i.id = n.incident_id \
         WHERE s.org_id = $1 ORDER BY n.created_at DESC, n.id DESC LIMIT $2",
    )
    .bind(membership.membership.org_id)
    .bind(limit)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let reveal = reveal_for(&membership);
    Ok(Json(
        rows.into_iter()
            .map(|r| SubscriberNotificationRead {
                id: r.id,
                subscriber_id: r.subscriber_id,
                incident_id: r.incident_id,
                status: r.status,
                created_at: r.created_at,
                subscriber_endpoint: if reveal {
                    r.subscriber_endpoint
                } else {
                    REDACTED_VALUE.to_string()
                },
                channel: r.channel,
                incident_title: r.incident_title,
                event_type: r
                    .event_type
                    .unwrap_or_else(|| "incident.opened".to_string()),
                attempts: r.attempts.unwrap_or(0),
                next_attempt_at: r.next_attempt_at,
                last_error: r.last_error,
                delivered_at: r.delivered_at,
            })
            .collect(),
    ))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn email_shape_matches_python_regex() {
        assert!(is_valid_email_shape("a@b.co"));
        assert!(is_valid_email_shape("a.b+c@sub.example.org"));
        assert!(!is_valid_email_shape("plain"));
        assert!(!is_valid_email_shape("a@b"));
        assert!(!is_valid_email_shape("a@@b.co"));
        assert!(!is_valid_email_shape("a b@c.co"));
        assert!(!is_valid_email_shape("@b.co"));
        assert!(!is_valid_email_shape("a@.co"));
        assert!(!is_valid_email_shape("a@b."));
    }
}
