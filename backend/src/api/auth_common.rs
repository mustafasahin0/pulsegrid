//! Shared helpers for the auth/identity write handlers, ported from
//! `backend/app/api/v1/auth.py` and `backend/app/core/security.py`:
//! refresh-token issuance and family revocation, slug allocation, and
//! request client-IP resolution for audit rows.

use std::net::SocketAddr;

use axum::http::{header, HeaderMap};
use sqlx::{PgPool, Postgres, Transaction};
use uuid::Uuid;

use crate::api::deps::{Principal, UserRow};
use crate::core::ratelimit::resolve_client_ip;
use crate::core::security::{create_access_token, create_refresh_token};
use crate::error::ApiError;
use crate::state::AppState;

/// `SECRET_KEY` or a 500 — token issuance without a configured secret is
/// a degraded deployment, mirroring Python refusing to boot production
/// without one.
pub fn require_secret(state: &AppState) -> Result<&str, ApiError> {
    state.config.secret_key.as_deref().ok_or(ApiError::Internal)
}

pub fn access_token(state: &AppState, user_id: i32) -> Result<String, ApiError> {
    let secret = require_secret(state)?;
    create_access_token(
        secret,
        user_id as i64,
        state.config.access_token_expire_minutes,
    )
    .map_err(|_| ApiError::Internal)
}

/// Mint a refresh token in `family_id` and stage its row on `tx`
/// (caller owns the transaction, mirroring `_issue_refresh_token`).
/// Returns the plaintext token; only the `jti` is stored.
pub async fn issue_refresh_token(
    tx: &mut Transaction<'_, Postgres>,
    state: &AppState,
    user_id: i32,
    family_id: &str,
) -> Result<String, ApiError> {
    let secret = require_secret(state)?;
    let jti = Uuid::new_v4().to_string();
    let (token, expires_at) = create_refresh_token(
        secret,
        user_id as i64,
        &jti,
        state.config.refresh_token_expire_days,
    )
    .map_err(|_| ApiError::Internal)?;
    sqlx::query(
        "INSERT INTO refresh_tokens (user_id, jti, family_id, expires_at) VALUES ($1, $2, $3, $4)",
    )
    .bind(user_id)
    .bind(&jti)
    .bind(family_id)
    .bind(expires_at)
    .execute(&mut **tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(token)
}

/// Revoke every not-yet-revoked token in `family_id` (reuse detection).
pub async fn revoke_family(
    tx: &mut Transaction<'_, Postgres>,
    family_id: &str,
) -> Result<(), ApiError> {
    sqlx::query(
        "UPDATE refresh_tokens SET revoked_at = now() \
         WHERE family_id = $1 AND revoked_at IS NULL",
    )
    .bind(family_id)
    .execute(&mut **tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(())
}

pub fn is_unique_violation(err: &sqlx::Error) -> bool {
    matches!(err, sqlx::Error::Database(db_err) if db_err.code().as_deref() == Some("23505"))
}

/// Port of `_slugify`: lowercase, non-alphanumeric runs collapse to a
/// single `-`, edge dashes trimmed, empty falls back to `"org"`.
pub fn slugify(name: &str) -> String {
    let mut out = String::new();
    let mut pending_dash = false;
    for ch in name.chars() {
        if ch.is_ascii_alphanumeric() {
            if pending_dash && !out.is_empty() {
                out.push('-');
            }
            pending_dash = false;
            out.push(ch.to_ascii_lowercase());
        } else {
            pending_dash = true;
        }
    }
    if out.is_empty() {
        "org".to_string()
    } else {
        out
    }
}

/// Port of `_unique_slug`: first free slug among `base`, `base-2`, ...
pub async fn unique_slug<'a, E>(executor: E, base: &str) -> Result<String, ApiError>
where
    E: sqlx::Executor<'a, Database = Postgres> + Copy,
{
    let mut candidate = base.to_string();
    let mut suffix = 1u32;
    loop {
        let taken: Option<String> =
            sqlx::query_scalar("SELECT slug FROM organizations WHERE slug = $1")
                .bind(&candidate)
                .fetch_optional(executor)
                .await
                .map_err(|_| ApiError::Internal)?;
        if taken.is_none() {
            return Ok(candidate);
        }
        suffix += 1;
        candidate = format!("{base}-{suffix}");
    }
}

/// Trusted-proxy-aware client IP for audit rows (None when the peer is
/// unknown, mirroring `client_ip` in `audit.py`). Callers pass the peer
/// resolved from the request's `ConnectInfo` (None when the router is
/// driven without a socket, e.g. in tests).
pub fn request_client_ip(
    headers: &HeaderMap,
    peer: Option<SocketAddr>,
    trusted: &[String],
) -> Option<String> {
    let forwarded = headers.get("x-forwarded-for").and_then(|v| v.to_str().ok());
    let ip = resolve_client_ip(peer.map(|addr| addr.ip()), forwarded, trusted);
    if ip == "unknown" {
        None
    } else {
        Some(ip)
    }
}

/// Audit actor: the human user id, or None for API-key principals.
pub fn actor_id(principal: &Principal) -> Option<i32> {
    principal.human_user().map(|u| u.id)
}

/// Begin a transaction on the pool, 500 when degraded.
pub async fn begin(pool: &PgPool) -> Result<Transaction<'_, Postgres>, ApiError> {
    pool.begin().await.map_err(|_| ApiError::Internal)
}

/// Optional Bearer resolution for `POST /auth/accept-invite`: any
/// failure (missing token, bad signature, wrong type, unknown user)
/// yields `None`, mirroring `get_current_user_optional`.
pub async fn optional_human_user(state: &AppState, headers: &HeaderMap) -> Option<UserRow> {
    let raw = headers.get(header::AUTHORIZATION)?.to_str().ok()?;
    let (scheme, token) = raw.split_once(' ')?;
    if !scheme.eq_ignore_ascii_case("Bearer") || token.trim().is_empty() {
        return None;
    }
    let secret = state.config.secret_key.as_deref()?;
    let claims = crate::core::security::decode_token(secret, token).ok()?;
    if claims.kind != "access" {
        return None;
    }
    let user_id: i32 = claims.sub.parse().ok()?;
    let pool = state.require_pool().ok()?;
    sqlx::query_as::<_, UserRow>("SELECT id, email, full_name FROM users WHERE id = $1")
        .bind(user_id)
        .fetch_optional(pool)
        .await
        .ok()
        .flatten()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn slugify_matches_python() {
        assert_eq!(slugify("Ada's Workspace"), "ada-s-workspace");
        assert_eq!(slugify("  Hello   World! "), "hello-world");
        assert_eq!(slugify("!!!"), "org");
        assert_eq!(slugify(""), "org");
    }
}
