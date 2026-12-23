//! Auth & identity write endpoints, ported from
//! `backend/app/api/v1/auth.py`: register, login (with the confirmed-TOTP
//! challenge branch), single-use refresh rotation, and accept-invite.
//!
//! Refresh tokens are single-use: every issuance records a
//! `refresh_tokens` row keyed by the JWT `jti`; exchanging one spends
//! that row and mints its replacement inside the same `family_id`
//! chain. A spent or revoked row means replay — the whole family is
//! revoked. Invite tokens are stored as SHA-256 digests and only the
//! digest is looked up. Seat sync after invite accept is omitted: it is
//! a Stripe side effect Python already no-ops when Stripe is
//! unconfigured, and Rust has no Stripe client.

use std::net::SocketAddr;
use std::sync::Arc;

use axum::{
    body::Bytes,
    extract::{ConnectInfo, Extension, State},
    http::{HeaderMap, StatusCode},
    Json,
};
use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use serde_json::json;
use sqlx::{FromRow, PgPool, Postgres, Transaction};
use utoipa::ToSchema;
use uuid::Uuid;

use crate::api::audit::record_audit;
use crate::api::auth_common::{
    access_token, begin, is_unique_violation, issue_refresh_token, optional_human_user,
    request_client_ip, require_secret, revoke_family, slugify, unique_slug,
};
use crate::api::validation::{
    opt_password, opt_string, parse_json_body, req_email, req_password, req_string,
};
use crate::core::security::{
    create_mfa_challenge_token, decode_token, hash_password, hash_token, verify_password,
};
use crate::error::ApiError;
use crate::state::AppState;

const REGISTER_MAX_ATTEMPTS: usize = 10;

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct TokenPair {
    pub access_token: String,
    pub refresh_token: String,
    #[serde(default = "default_token_type")]
    pub token_type: String,
}

fn default_token_type() -> String {
    "bearer".to_string()
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct LoginChallengeResponse {
    #[serde(default = "default_mfa_required")]
    pub mfa_required: bool,
    pub challenge_token: String,
    pub expires_in: i64,
}

fn default_mfa_required() -> bool {
    true
}

/// Login response: `TokenPair` or `LoginChallengeResponse`, mirroring
/// the Python union — challenge responses carry `mfa_required: true`.
#[derive(Debug, Serialize, ToSchema)]
#[serde(untagged)]
pub enum LoginResponse {
    Challenge(LoginChallengeResponse),
    Tokens(TokenPair),
}

#[derive(Debug, FromRow)]
struct UserCandidate {
    id: i32,
    hashed_password: String,
}

#[derive(Debug, FromRow)]
struct RefreshRow {
    id: i32,
    user_id: i32,
    family_id: String,
    revoked_at: Option<DateTime<Utc>>,
}

#[derive(Debug, FromRow)]
struct InviteRow {
    id: i32,
    org_id: i32,
    email: String,
    role: String,
    expires_at: DateTime<Utc>,
    accepted_at: Option<DateTime<Utc>>,
    superseded_at: Option<DateTime<Utc>>,
}

fn invalid_refresh() -> ApiError {
    ApiError::unauthorized_detail("Invalid refresh token")
}

#[utoipa::path(
    post,
    path = "/api/v1/auth/register",
    operation_id = "register",
    request_body(content = serde_json::Value, description = "RegisterRequest"),
    responses(
        (status = 201, description = "Token pair", body = TokenPair),
        (status = 409, description = "Email already registered or slug allocation exhausted"),
        (status = 422, description = "Validation error"),
    ),
)]
pub async fn register(
    State(state): State<Arc<AppState>>,
    body_bytes: Bytes,
) -> Result<(StatusCode, Json<TokenPair>), ApiError> {
    let body = parse_json_body(&body_bytes)?;
    let email = req_email(&body, "email")?;
    let password = req_password(&body, "password")?;
    let full_name = opt_string(&body, "full_name", Some(120))?
        .unwrap_or_default()
        .trim()
        .to_string();
    let org_name_raw = opt_string(&body, "org_name", Some(120))?;
    let name_parts: Vec<&str> = full_name.split_whitespace().collect();
    let org_name = match org_name_raw.as_deref().map(str::trim) {
        Some(value) if !value.is_empty() => value.to_string(),
        _ => {
            if let Some(first) = name_parts.first() {
                format!("{first}'s Workspace")
            } else {
                format!("{} Workspace", email.split('@').next().unwrap_or_default())
            }
        }
    };
    let base_slug = slugify(&org_name);
    let hashed_password = hash_password(&password).map_err(|_| ApiError::Internal)?;
    let pool = state.require_pool()?;

    for attempt in 0..REGISTER_MAX_ATTEMPTS {
        let existing: Option<i32> =
            sqlx::query_scalar("SELECT id FROM users WHERE lower(email) = $1 LIMIT 1")
                .bind(&email)
                .fetch_optional(pool)
                .await
                .map_err(|_| ApiError::Internal)?;
        if existing.is_some() {
            return Err(ApiError::conflict("Email already registered"));
        }
        let attempted_slug = unique_slug(pool, &base_slug).await?;
        let mut tx = begin(pool).await?;
        let user_id = match insert_user(&mut tx, &email, &hashed_password, &full_name).await {
            Ok(id) => id,
            Err(err) if is_unique_violation(&err) => {
                drop(tx);
                return Err(register_conflict(pool, &email).await);
            }
            Err(_) => return Err(ApiError::Internal),
        };
        let org_id = match insert_org(&mut tx, &org_name, &attempted_slug).await {
            Ok(id) => id,
            Err(err) if is_unique_violation(&err) => {
                drop(tx);
                // Slug loser: retry with a fresh slug (bounded); an email
                // race is classified the same way as a sequential duplicate.
                let raced_user: Option<i32> =
                    sqlx::query_scalar("SELECT id FROM users WHERE lower(email) = $1 LIMIT 1")
                        .bind(&email)
                        .fetch_optional(pool)
                        .await
                        .map_err(|_| ApiError::Internal)?;
                if raced_user.is_some() {
                    return Err(ApiError::conflict("Email already registered"));
                }
                let slug_taken: bool = sqlx::query_scalar(
                    "SELECT EXISTS(SELECT 1 FROM organizations WHERE slug = $1)",
                )
                .bind(&attempted_slug)
                .fetch_one(pool)
                .await
                .map_err(|_| ApiError::Internal)?;
                if slug_taken && attempt + 1 < REGISTER_MAX_ATTEMPTS {
                    continue;
                }
                return Err(if slug_taken {
                    ApiError::conflict("Could not allocate a unique organization slug")
                } else {
                    ApiError::Internal
                });
            }
            Err(_) => return Err(ApiError::Internal),
        };
        if sqlx::query("INSERT INTO memberships (user_id, org_id, role) VALUES ($1, $2, 'owner')")
            .bind(user_id)
            .bind(org_id)
            .execute(&mut *tx)
            .await
            .is_err()
        {
            return Err(ApiError::Internal);
        }
        let refresh_token =
            issue_refresh_token(&mut tx, &state, user_id, &Uuid::new_v4().to_string()).await?;
        tx.commit().await.map_err(|_| ApiError::Internal)?;
        return Ok((
            StatusCode::CREATED,
            Json(TokenPair {
                access_token: access_token(&state, user_id)?,
                refresh_token,
                token_type: "bearer".into(),
            }),
        ));
    }
    Err(ApiError::conflict(
        "Could not allocate a unique organization slug",
    ))
}

async fn insert_user(
    tx: &mut Transaction<'_, Postgres>,
    email: &str,
    hashed_password: &str,
    full_name: &str,
) -> Result<i32, sqlx::Error> {
    sqlx::query_scalar(
        "INSERT INTO users (email, hashed_password, full_name) VALUES ($1, $2, $3) RETURNING id",
    )
    .bind(email)
    .bind(hashed_password)
    .bind(full_name)
    .fetch_one(&mut **tx)
    .await
}

async fn insert_org(
    tx: &mut Transaction<'_, Postgres>,
    name: &str,
    slug: &str,
) -> Result<i32, sqlx::Error> {
    sqlx::query_scalar(
        "INSERT INTO organizations (name, slug, plan, max_monitors) \
         VALUES ($1, $2, 'free', 3) RETURNING id",
    )
    .bind(name)
    .bind(slug)
    .fetch_one(&mut **tx)
    .await
}

async fn register_conflict(pool: &PgPool, email: &str) -> ApiError {
    let raced: Option<i32> =
        sqlx::query_scalar("SELECT id FROM users WHERE lower(email) = $1 LIMIT 1")
            .bind(email)
            .fetch_optional(pool)
            .await
            .ok()
            .flatten();
    if raced.is_some() {
        ApiError::conflict("Email already registered")
    } else {
        ApiError::Internal
    }
}

#[utoipa::path(
    post,
    path = "/api/v1/auth/login",
    operation_id = "login",
    request_body(content = serde_json::Value, description = "LoginRequest"),
    responses(
        (status = 200, description = "Token pair or MFA challenge", body = LoginResponse),
        (status = 401, description = "Invalid email or password"),
        (status = 422, description = "Validation error"),
    ),
)]
pub async fn login(
    State(state): State<Arc<AppState>>,
    body_bytes: Bytes,
) -> Result<Json<LoginResponse>, ApiError> {
    let body = parse_json_body(&body_bytes)?;
    let email = req_email(&body, "email")?;
    let password = req_string(&body, "password")?;
    let pool = state.require_pool()?;
    // Case-insensitive lookup, ordered by id; the supplied password
    // decides among case-variant duplicates (#88).
    let candidates = sqlx::query_as::<_, UserCandidate>(
        "SELECT id, hashed_password FROM users WHERE lower(email) = $1 ORDER BY id",
    )
    .bind(&email)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let Some(user) = candidates
        .into_iter()
        .find(|c| verify_password(&password, &c.hashed_password))
    else {
        return Err(ApiError::unauthorized_detail("Invalid email or password"));
    };
    // Confirmed TOTP gates the login on a second factor — only after the
    // password check, so a wrong password never reveals MFA state. A
    // pending, unconfirmed enrollment does not gate anything.
    let confirmed: Option<DateTime<Utc>> =
        sqlx::query_scalar("SELECT confirmed_at FROM user_totp_secrets WHERE user_id = $1")
            .bind(user.id)
            .fetch_optional(pool)
            .await
            .map_err(|_| ApiError::Internal)?
            .flatten();
    if confirmed.is_some() {
        let secret = require_secret(&state)?;
        let jti = Uuid::new_v4().to_string();
        let expires_at =
            Utc::now() + chrono::Duration::minutes(state.config.mfa_challenge_expire_minutes);
        let (challenge_token, _) = create_mfa_challenge_token(
            secret,
            user.id as i64,
            &jti,
            state.config.mfa_challenge_expire_minutes,
        )
        .map_err(|_| ApiError::Internal)?;
        let mut tx = begin(pool).await?;
        sqlx::query(
            "INSERT INTO mfa_login_challenges (user_id, jti, expires_at) VALUES ($1, $2, $3)",
        )
        .bind(user.id)
        .bind(&jti)
        .bind(expires_at)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
        tx.commit().await.map_err(|_| ApiError::Internal)?;
        return Ok(Json(LoginResponse::Challenge(LoginChallengeResponse {
            mfa_required: true,
            challenge_token,
            expires_in: state.config.mfa_challenge_expire_minutes * 60,
        })));
    }
    let mut tx = begin(pool).await?;
    let refresh_token =
        issue_refresh_token(&mut tx, &state, user.id, &Uuid::new_v4().to_string()).await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(LoginResponse::Tokens(TokenPair {
        access_token: access_token(&state, user.id)?,
        refresh_token,
        token_type: "bearer".into(),
    })))
}

#[utoipa::path(
    post,
    path = "/api/v1/auth/refresh",
    operation_id = "refresh",
    request_body(content = serde_json::Value, description = "RefreshRequest"),
    responses(
        (status = 200, description = "New token pair", body = TokenPair),
        (status = 401, description = "Invalid, revoked, or replayed refresh token"),
        (status = 422, description = "Validation error"),
    ),
)]
pub async fn refresh(
    State(state): State<Arc<AppState>>,
    body_bytes: Bytes,
) -> Result<Json<TokenPair>, ApiError> {
    let body = parse_json_body(&body_bytes)?;
    let token = req_string(&body, "refresh_token")?;
    let secret = require_secret(&state)?;
    let claims = decode_token(secret, &token).map_err(|_| invalid_refresh())?;
    if claims.kind != "refresh" {
        return Err(invalid_refresh());
    }
    let Ok(user_id) = claims.sub.parse::<i32>() else {
        return Err(invalid_refresh());
    };
    let Some(jti) = claims.jti.filter(|j| !j.is_empty()) else {
        // No jti: no rotation record can ever be spent — retire tokens
        // minted before rotation state existed.
        return Err(invalid_refresh());
    };
    let pool = state.require_pool()?;
    let user_exists: Option<i32> = sqlx::query_scalar("SELECT id FROM users WHERE id = $1")
        .bind(user_id)
        .fetch_optional(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
    if user_exists.is_none() {
        return Err(invalid_refresh());
    }
    let Some(row) = sqlx::query_as::<_, RefreshRow>(
        "SELECT id, user_id, family_id, revoked_at \
         FROM refresh_tokens WHERE jti = $1",
    )
    .bind(&jti)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    else {
        return Err(invalid_refresh());
    };
    if row.user_id != user_id {
        return Err(invalid_refresh());
    }
    if row.revoked_at.is_some() {
        return Err(ApiError::unauthorized_detail(
            "Refresh token has been revoked",
        ));
    }
    let mut tx = begin(pool).await?;
    let spent = sqlx::query(
        "UPDATE refresh_tokens SET consumed_at = now() WHERE id = $1 AND consumed_at IS NULL",
    )
    .bind(row.id)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    if spent.rows_affected() != 1 {
        // Replay: kill the whole lineage, including the newest token.
        revoke_family(&mut tx, &row.family_id).await?;
        tx.commit().await.map_err(|_| ApiError::Internal)?;
        return Err(ApiError::unauthorized_detail(
            "Refresh token was already used; session revoked",
        ));
    }
    let refresh_token = issue_refresh_token(&mut tx, &state, user_id, &row.family_id).await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(TokenPair {
        access_token: access_token(&state, user_id)?,
        refresh_token,
        token_type: "bearer".into(),
    }))
}

fn invite_not_found() -> ApiError {
    ApiError::not_found("Invite not found")
}

async fn reload_invite(pool: &PgPool, invite_id: i32) -> Option<InviteRow> {
    sqlx::query_as::<_, InviteRow>(
        "SELECT id, org_id, email, role, expires_at, accepted_at, superseded_at \
         FROM org_invites WHERE id = $1",
    )
    .bind(invite_id)
    .fetch_optional(pool)
    .await
    .ok()
    .flatten()
}

#[utoipa::path(
    post,
    path = "/api/v1/auth/accept-invite",
    operation_id = "accept_invite",
    request_body(content = serde_json::Value, description = "AcceptInviteRequest"),
    responses(
        (status = 200, description = "Token pair", body = TokenPair),
        (status = 403, description = "Invite sent to a different email address"),
        (status = 404, description = "Invite not found"),
        (status = 409, description = "Email already registered"),
        (status = 410, description = "Invite already accepted, superseded, or expired"),
        (status = 422, description = "Validation error"),
    ),
)]
pub async fn accept_invite(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    peer: Option<Extension<ConnectInfo<SocketAddr>>>,
    body_bytes: Bytes,
) -> Result<Json<TokenPair>, ApiError> {
    let peer = peer.map(|ext| ext.0 .0);
    let body = parse_json_body(&body_bytes)?;
    let token = req_string(&body, "token")?;
    let password = opt_password(&body, "password")?;
    let name = opt_string(&body, "name", Some(120))?.unwrap_or_default();
    let pool = state.require_pool()?;
    let Some(invite) = sqlx::query_as::<_, InviteRow>(
        "SELECT id, org_id, email, role, expires_at, accepted_at, superseded_at \
         FROM org_invites WHERE token = $1",
    )
    .bind(hash_token(&token))
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    else {
        return Err(invite_not_found());
    };
    if invite.accepted_at.is_some() {
        return Err(ApiError::gone("Invite already accepted"));
    }
    if invite.superseded_at.is_some() {
        return Err(ApiError::gone(
            "Invite has been superseded by a newer invite",
        ));
    }
    if invite.expires_at < Utc::now() {
        return Err(ApiError::gone("Invite has expired"));
    }

    let user_id = match optional_human_user(&state, &headers).await {
        Some(user) => {
            if !user.email.eq_ignore_ascii_case(&invite.email) {
                return Err(ApiError::forbidden(
                    "This invite was sent to a different email address",
                ));
            }
            user.id
        }
        None => {
            let Some(password) = password else {
                return Err(ApiError::unauthorized_detail(
                    "Provide a password to create an account, or sign in and retry \
                     to join an existing account",
                ));
            };
            let invited_email = invite.email.trim().to_lowercase();
            let existing: Option<i32> =
                sqlx::query_scalar("SELECT id FROM users WHERE lower(email) = $1 LIMIT 1")
                    .bind(&invited_email)
                    .fetch_optional(pool)
                    .await
                    .map_err(|_| ApiError::Internal)?;
            if existing.is_some() {
                return Err(ApiError::conflict(
                    "Email already registered — sign in, then accept the invite",
                ));
            }
            let hashed_password = hash_password(&password).map_err(|_| ApiError::Internal)?;
            let mut tx = begin(pool).await?;
            let user_id = match insert_user(&mut tx, &invited_email, &hashed_password, &name).await
            {
                Ok(id) => id,
                Err(err) if is_unique_violation(&err) => {
                    drop(tx);
                    if let Some(fresh) = reload_invite(pool, invite.id).await {
                        if fresh.accepted_at.is_some() {
                            return Err(ApiError::gone("Invite already accepted"));
                        }
                    }
                    let raced: Option<i32> =
                        sqlx::query_scalar("SELECT id FROM users WHERE lower(email) = $1 LIMIT 1")
                            .bind(&invited_email)
                            .fetch_optional(pool)
                            .await
                            .map_err(|_| ApiError::Internal)?;
                    if raced.is_some() {
                        return Err(ApiError::conflict(
                            "Email already registered — sign in, then accept the invite",
                        ));
                    }
                    return Err(ApiError::Internal);
                }
                Err(_) => return Err(ApiError::Internal),
            };
            return join_and_issue(&state, tx, invite, user_id, &headers, peer).await;
        }
    };

    let tx = begin(pool).await?;
    join_and_issue(&state, tx, invite, user_id, &headers, peer).await
}

async fn join_and_issue(
    state: &AppState,
    mut tx: Transaction<'_, Postgres>,
    invite: InviteRow,
    user_id: i32,
    headers: &HeaderMap,
    peer: Option<SocketAddr>,
) -> Result<Json<TokenPair>, ApiError> {
    let already: Option<i32> =
        sqlx::query_scalar("SELECT id FROM memberships WHERE user_id = $1 AND org_id = $2")
            .bind(user_id)
            .bind(invite.org_id)
            .fetch_optional(&mut *tx)
            .await
            .map_err(|_| ApiError::Internal)?;
    if already.is_none() {
        if let Err(err) =
            sqlx::query("INSERT INTO memberships (user_id, org_id, role) VALUES ($1, $2, $3)")
                .bind(user_id)
                .bind(invite.org_id)
                .bind(&invite.role)
                .execute(&mut *tx)
                .await
        {
            if is_unique_violation(&err) {
                // A concurrent accept committed first; settle on the 410 a
                // sequential second accept would get. The transaction is
                // dropped (rolled back) by the caller path.
                let fresh = reload_invite(state.require_pool()?, invite.id).await;
                if fresh.is_some_and(|f| f.accepted_at.is_some()) {
                    return Err(ApiError::gone("Invite already accepted"));
                }
            }
            return Err(ApiError::Internal);
        }
    }
    let ip = request_client_ip(headers, peer, &state.config.trusted_proxy_hosts);
    record_audit(
        &mut *tx,
        invite.org_id,
        "invite.accept",
        "invite",
        Some(&invite.id.to_string()),
        Some(user_id),
        Some(&json!({"email": invite.email, "role": invite.role})),
        ip.as_deref(),
    )
    .await?;
    sqlx::query("UPDATE org_invites SET accepted_at = now() WHERE id = $1")
        .bind(invite.id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    let refresh_token =
        issue_refresh_token(&mut tx, state, user_id, &Uuid::new_v4().to_string()).await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(TokenPair {
        access_token: access_token(state, user_id)?,
        refresh_token,
        token_type: "bearer".into(),
    }))
}
