//! Browser Web Push subscriptions (RFC 8291 / RFC 8292), ported from
//! `backend/app/api/v1/push_subscriptions.py`.
//!
//! Personal, self-service surface: any signed-in member manages only
//! their own subscriptions, scoped by `user_id` AND `org_id` on every
//! query (a foreign subscription id returns 404). `auth` is
//! Fernet-encrypted at rest and, like `p256dh`, is never returned by
//! any read — the list endpoint exposes only the id, the endpoint
//! *host*, and timestamps. `endpoint` is globally unique:
//! re-subscribing the same endpoint refreshes the caller's row; an
//! endpoint already owned by another user/org is a 409, never a
//! transfer.

use std::sync::Arc;

use axum::{
    body::Bytes,
    extract::{Path, State},
    http::StatusCode,
    Json,
};
use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use utoipa::ToSchema;

use crate::api::deps::{require_human, CurrentMembership};
use crate::api::validation::{opt_string_len, parse_json_body, validation_error};
use crate::core::channel_secrets::encrypt_channel_secret;
use crate::core::delivery::PushSubscriptionRow;
use crate::core::ssrf::{validate_http_url, SystemResolver};
use crate::core::webpush::b64url_decode;
use crate::error::ApiError;
use crate::state::AppState;

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct PushSubscriptionRead {
    pub id: i32,
    pub endpoint_host: String,
    pub created_at: DateTime<Utc>,
    pub last_used_at: Option<DateTime<Utc>>,
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct VapidPublicKey {
    pub public_key: String,
}

fn loc(field: &str) -> Vec<Value> {
    vec![json!("body"), json!(field)]
}

fn endpoint_host(endpoint: &str) -> String {
    url::Url::parse(endpoint)
        .ok()
        .and_then(|url| url.host_str().map(str::to_string))
        .unwrap_or_default()
}

fn to_read(row: &PushSubscriptionRow) -> PushSubscriptionRead {
    PushSubscriptionRead {
        id: row.id,
        endpoint_host: endpoint_host(&row.endpoint),
        created_at: row.created_at,
        last_used_at: row.last_used_at,
    }
}

fn human_user_id(
    principal: &crate::api::deps::Principal,
    membership: &crate::api::deps::MembershipInfo,
) -> Result<i32, ApiError> {
    require_human(principal)?;
    membership
        .user_id
        .ok_or_else(|| ApiError::unauthorized_detail("Authentication required"))
}

#[utoipa::path(
    get,
    path = "/api/v1/push-subscriptions/vapid-public-key",
    operation_id = "vapid_public_key",
    responses(
        (status = 200, description = "VAPID public key", body = VapidPublicKey),
        (status = 401, description = "Unauthorized"),
        (status = 503, description = "Web Push is not configured on this deployment"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn vapid_public_key(
    State(state): State<Arc<AppState>>,
    CurrentMembership { .. }: CurrentMembership,
) -> Result<Json<VapidPublicKey>, ApiError> {
    if !state.config.vapid_public_key.is_empty() {
        return Ok(Json(VapidPublicKey {
            public_key: state.config.vapid_public_key.clone(),
        }));
    }
    if !state.config.is_production_like() {
        return Ok(Json(VapidPublicKey {
            public_key: String::new(),
        }));
    }
    Err(ApiError::service_unavailable(
        "Web Push is not configured on this deployment",
    ))
}

fn validate_endpoint(state: &AppState, endpoint: &str) -> Result<(), ApiError> {
    if !endpoint.starts_with("https://") {
        return Err(ApiError::unprocessable(
            "push subscription endpoint must be an https:// URL",
        ));
    }
    validate_http_url(&state.config.ssrf, &SystemResolver, endpoint)
        .map_err(|err| ApiError::unprocessable(err.to_string()))
}

fn validate_p256dh(value: &str) -> Result<(), ApiError> {
    let point = b64url_decode(value)
        .map_err(|_| ApiError::unprocessable("p256dh must be base64url-encoded"))?;
    if point.len() != 65 || point.first() != Some(&0x04) {
        return Err(ApiError::unprocessable(
            "p256dh must be a 65-byte uncompressed P-256 public key",
        ));
    }
    Ok(())
}

fn validate_auth(value: &str) -> Result<(), ApiError> {
    let secret = b64url_decode(value)
        .map_err(|_| ApiError::unprocessable("auth must be base64url-encoded"))?;
    if secret.len() < 16 {
        return Err(ApiError::unprocessable(
            "auth must base64url-decode to at least 16 bytes",
        ));
    }
    Ok(())
}

#[utoipa::path(
    post,
    path = "/api/v1/push-subscriptions",
    operation_id = "create_push_subscription",
    request_body(content = serde_json::Value, description = "PushSubscriptionCreate"),
    responses(
        (status = 201, description = "Created subscription", body = PushSubscriptionRead),
        (status = 200, description = "Refreshed existing subscription", body = PushSubscriptionRead),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "API keys cannot access this endpoint"),
        (status = 409, description = "subscription already registered"),
        (status = 422, description = "Validation error"),
    ),
)]
pub async fn create_push_subscription(
    State(state): State<Arc<AppState>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    body_bytes: Bytes,
) -> Result<(StatusCode, Json<PushSubscriptionRead>), ApiError> {
    let user_id = human_user_id(&principal, &membership)?;
    let body = parse_json_body(&body_bytes)?;
    let endpoint = opt_string_len(&body, "endpoint", Some(1), Some(2048))?
        .ok_or_else(|| validation_error(loc("endpoint"), "Field required", "missing"))?;
    let p256dh = opt_string_len(&body, "p256dh", Some(1), Some(256))?
        .ok_or_else(|| validation_error(loc("p256dh"), "Field required", "missing"))?;
    let auth = opt_string_len(&body, "auth", Some(1), Some(256))?
        .ok_or_else(|| validation_error(loc("auth"), "Field required", "missing"))?;
    validate_endpoint(&state, &endpoint)?;
    validate_p256dh(&p256dh)?;
    validate_auth(&auth)?;
    let auth_encrypted =
        encrypt_channel_secret(&state.config, &auth).map_err(|_| ApiError::Internal)?;

    let pool = state.require_pool()?;
    let existing = sqlx::query_as::<_, PushSubscriptionRow>(
        "SELECT * FROM push_subscriptions WHERE endpoint = $1",
    )
    .bind(&endpoint)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    if let Some(mut existing) = existing {
        if existing.user_id != user_id || existing.org_id != membership.org_id {
            return Err(ApiError::conflict("subscription already registered"));
        }
        existing.p256dh = p256dh;
        existing.auth_encrypted = auth_encrypted;
        existing.last_used_at = Some(Utc::now());
        sqlx::query(
            "UPDATE push_subscriptions SET p256dh = $1, auth_encrypted = $2, \
             last_used_at = $3 WHERE id = $4",
        )
        .bind(&existing.p256dh)
        .bind(&existing.auth_encrypted)
        .bind(existing.last_used_at)
        .bind(existing.id)
        .execute(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
        return Ok((StatusCode::OK, Json(to_read(&existing))));
    }
    let inserted = sqlx::query_as::<_, PushSubscriptionRow>(
        "INSERT INTO push_subscriptions \
         (org_id, user_id, endpoint, p256dh, auth_encrypted, last_used_at) \
         VALUES ($1, $2, $3, $4, $5, $6) RETURNING *",
    )
    .bind(membership.org_id)
    .bind(user_id)
    .bind(&endpoint)
    .bind(&p256dh)
    .bind(&auth_encrypted)
    .bind(Utc::now())
    .fetch_optional(pool)
    .await;
    match inserted {
        Ok(Some(row)) => Ok((StatusCode::CREATED, Json(to_read(&row)))),
        Ok(None) => Err(ApiError::Internal),
        Err(err) if is_unique_violation(&err) => {
            // A concurrent subscribe won the unique-endpoint race.
            let winner = sqlx::query_as::<_, PushSubscriptionRow>(
                "SELECT * FROM push_subscriptions WHERE endpoint = $1",
            )
            .bind(&endpoint)
            .fetch_optional(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
            match winner {
                Some(mut winner)
                    if winner.user_id == user_id && winner.org_id == membership.org_id =>
                {
                    winner.p256dh = p256dh;
                    winner.auth_encrypted = auth_encrypted;
                    winner.last_used_at = Some(Utc::now());
                    sqlx::query(
                        "UPDATE push_subscriptions SET p256dh = $1, auth_encrypted = $2, \
                         last_used_at = $3 WHERE id = $4",
                    )
                    .bind(&winner.p256dh)
                    .bind(&winner.auth_encrypted)
                    .bind(winner.last_used_at)
                    .bind(winner.id)
                    .execute(pool)
                    .await
                    .map_err(|_| ApiError::Internal)?;
                    Ok((StatusCode::OK, Json(to_read(&winner))))
                }
                _ => Err(ApiError::conflict("subscription already registered")),
            }
        }
        Err(_) => Err(ApiError::Internal),
    }
}

#[utoipa::path(
    get,
    path = "/api/v1/push-subscriptions",
    operation_id = "list_push_subscriptions",
    responses(
        (status = 200, description = "The caller's own subscriptions", body = Vec<PushSubscriptionRead>),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "API keys cannot access this endpoint"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn list_push_subscriptions(
    State(state): State<Arc<AppState>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
) -> Result<Json<Vec<PushSubscriptionRead>>, ApiError> {
    let user_id = human_user_id(&principal, &membership)?;
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, PushSubscriptionRow>(
        "SELECT * FROM push_subscriptions \
         WHERE user_id = $1 AND org_id = $2 ORDER BY id",
    )
    .bind(user_id)
    .bind(membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(rows.iter().map(to_read).collect()))
}

#[utoipa::path(
    delete,
    path = "/api/v1/push-subscriptions/{subscription_id}",
    operation_id = "delete_push_subscription",
    responses(
        (status = 200, description = "Push subscription deleted"),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "API keys cannot access this endpoint"),
        (status = 404, description = "Push subscription not found"),
    ),
    params(
        ("subscription_id" = i32, Path, description = "Subscription id"),
    ),
)]
pub async fn delete_push_subscription(
    State(state): State<Arc<AppState>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    Path(subscription_id): Path<i32>,
) -> Result<StatusCode, ApiError> {
    let user_id = human_user_id(&principal, &membership)?;
    let pool = state.require_pool()?;
    let result = sqlx::query(
        "DELETE FROM push_subscriptions \
         WHERE id = $1 AND user_id = $2 AND org_id = $3",
    )
    .bind(subscription_id)
    .bind(user_id)
    .bind(membership.org_id)
    .execute(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    if result.rows_affected() == 0 {
        return Err(ApiError::not_found("Push subscription not found"));
    }
    Ok(StatusCode::OK)
}

fn is_unique_violation(err: &sqlx::Error) -> bool {
    matches!(err, sqlx::Error::Database(db_err)
        if db_err.code().is_some_and(|code| code == "23505"))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn endpoint_host_parses_url() {
        assert_eq!(
            endpoint_host("https://push.example.com:8443/wp/abc"),
            "push.example.com"
        );
        assert_eq!(endpoint_host("not a url"), "");
    }

    #[test]
    fn p256dh_and_auth_validation() {
        // 65-byte uncompressed point: 0x04 + 64 zero bytes.
        let mut point = vec![0x04u8];
        point.extend(std::iter::repeat_n(0u8, 64));
        assert!(validate_p256dh(&crate::core::webpush::b64url_encode(&point)).is_ok());
        assert!(validate_p256dh("AA").is_err());
        let auth = crate::core::webpush::b64url_encode(&[0u8; 16]);
        assert!(validate_auth(&auth).is_ok());
        assert!(validate_auth(&crate::core::webpush::b64url_encode(&[0u8; 8])).is_err());
    }
}
