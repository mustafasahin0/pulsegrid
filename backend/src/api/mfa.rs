//! TOTP MFA: enrollment, login-challenge verification, and step-up
//! management, ported from `backend/app/api/v1/mfa.py`.
//!
//! MFA is personal to the `User` — every handler derives the user from
//! the JWT and no route accepts a `user_id` parameter, so there is no
//! IDOR surface. Secrets are Fernet-encrypted at rest and returned
//! exactly once (at enroll); backup codes are stored only as SHA-256
//! digests and are single-use. Codes and secrets never appear in audit
//! metadata or logs. All failure paths on `/verify` and step-up share a
//! generic 401 `Invalid code` so the response never leaks whether the
//! code, the challenge, the attempt cap, or the account's MFA state was
//! the problem.

use std::net::SocketAddr;
use std::sync::Arc;

use axum::{
    body::Bytes,
    extract::{Extension, State},
    http::HeaderMap,
    Json,
};
use chrono::{DateTime, Utc};
use serde::Serialize;
use serde_json::{json, Value};
use sqlx::{FromRow, PgPool, Postgres, Transaction};
use utoipa::ToSchema;
use uuid::Uuid;

use crate::api::audit::record_audit;
use crate::api::auth::TokenPair;
use crate::api::auth_common::{
    access_token, begin, is_unique_violation, issue_refresh_token, request_client_ip,
};
use crate::api::deps::{CurrentUser, UserRow};
use crate::api::validation::{parse_json_body, req_string, req_string_len, validation_error};
use crate::core::security::{decode_token, verify_password};
use crate::core::totp::{
    build_otpauth_uri, decrypt_secret, encrypt_secret, generate_backup_codes, generate_secret,
    hash_backup_code, normalize_backup_code, verify_totp, MAX_CHALLENGE_ATTEMPTS,
    MAX_CONFIRM_ATTEMPTS,
};
use crate::error::ApiError;
use crate::state::AppState;

fn invalid_code() -> ApiError {
    ApiError::unauthorized_detail("Invalid code")
}

fn unavailable() -> ApiError {
    ApiError::service_unavailable("MFA is temporarily unavailable")
}

fn already_enabled() -> ApiError {
    ApiError::conflict("MFA is already enabled")
}

#[derive(Debug, FromRow)]
struct UserWithPassword {
    id: i32,
    email: String,
    hashed_password: String,
}

#[derive(Debug, FromRow)]
struct SecretRow {
    id: i32,
    user_id: i32,
    secret_encrypted: String,
    confirmed_at: Option<DateTime<Utc>>,
    last_verified_step: Option<i64>,
    failed_attempts: i32,
}

#[derive(Debug, FromRow)]
struct ChallengeRow {
    id: i32,
    user_id: i32,
    expires_at: DateTime<Utc>,
    consumed_at: Option<DateTime<Utc>>,
    failed_attempts: i32,
}

async fn get_secret_row(pool: &PgPool, user_id: i32) -> Result<Option<SecretRow>, ApiError> {
    sqlx::query_as::<_, SecretRow>(
        "SELECT id, user_id, secret_encrypted, confirmed_at, last_verified_step, failed_attempts \
         FROM user_totp_secrets WHERE user_id = $1",
    )
    .bind(user_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)
}

async fn get_secret_row_tx(
    tx: &mut Transaction<'_, Postgres>,
    user_id: i32,
) -> Result<Option<SecretRow>, ApiError> {
    sqlx::query_as::<_, SecretRow>(
        "SELECT id, user_id, secret_encrypted, confirmed_at, last_verified_step, failed_attempts \
         FROM user_totp_secrets WHERE user_id = $1",
    )
    .bind(user_id)
    .fetch_optional(&mut **tx)
    .await
    .map_err(|_| ApiError::Internal)
}

fn is_confirmed(row: &Option<SecretRow>) -> bool {
    row.as_ref().is_some_and(|r| r.confirmed_at.is_some())
}

/// Audit attribution only: the user's first membership's org, or no
/// audit row at all when the user has none (Python's `_audit`).
async fn audit_first_org(
    executor: &mut Transaction<'_, Postgres>,
    state: &AppState,
    user: &UserRow,
    headers: &HeaderMap,
    peer: Option<SocketAddr>,
    action: &str,
    metadata: Option<&Value>,
) -> Result<(), ApiError> {
    let org_id: Option<i32> =
        sqlx::query_scalar("SELECT org_id FROM memberships WHERE user_id = $1 ORDER BY id LIMIT 1")
            .bind(user.id)
            .fetch_optional(&mut **executor)
            .await
            .map_err(|_| ApiError::Internal)?;
    let Some(org_id) = org_id else {
        return Ok(());
    };
    record_audit(
        &mut **executor,
        org_id,
        action,
        "user",
        Some(&user.id.to_string()),
        Some(user.id),
        metadata,
        request_client_ip(headers, peer, &state.config.trusted_proxy_hosts).as_deref(),
    )
    .await
}

/// Insert digests for 10 fresh backup codes; return the plaintexts
/// (show once).
async fn issue_backup_codes(
    tx: &mut Transaction<'_, Postgres>,
    user_id: i32,
) -> Result<Vec<String>, ApiError> {
    let codes = generate_backup_codes(10);
    for code in &codes {
        sqlx::query("INSERT INTO user_mfa_backup_codes (user_id, code_hash) VALUES ($1, $2)")
            .bind(user_id)
            .bind(hash_backup_code(&normalize_backup_code(code)))
            .execute(&mut **tx)
            .await
            .map_err(|_| ApiError::Internal)?;
    }
    Ok(codes)
}

/// Atomically spend an unused backup code. True iff this caller won.
async fn spend_backup_code(
    tx: &mut Transaction<'_, Postgres>,
    user_id: i32,
    code: &str,
) -> Result<bool, ApiError> {
    let digest = hash_backup_code(&normalize_backup_code(code));
    let id: Option<i32> = sqlx::query_scalar(
        "SELECT id FROM user_mfa_backup_codes \
         WHERE user_id = $1 AND code_hash = $2 AND used_at IS NULL",
    )
    .bind(user_id)
    .bind(&digest)
    .fetch_optional(&mut **tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    let Some(id) = id else {
        return Ok(false);
    };
    let result = sqlx::query(
        "UPDATE user_mfa_backup_codes SET used_at = now() WHERE id = $1 AND used_at IS NULL",
    )
    .bind(id)
    .execute(&mut **tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(result.rows_affected() == 1)
}

enum FactorMethod {
    Totp,
    BackupCode,
}

impl FactorMethod {
    fn slug(&self) -> &'static str {
        match self {
            Self::Totp => "totp",
            Self::BackupCode => "backup_code",
        }
    }
}

/// Verify a TOTP or backup code for a confirmed enrollment, persisting
/// the replay guard / spending the backup code. Returns `None` on
/// failure; a decrypt failure returns `Err` so callers fail closed
/// (503) instead of reporting an invalid code.
async fn verify_factor(
    state: &AppState,
    tx: &mut Transaction<'_, Postgres>,
    row: &SecretRow,
    code: &str,
) -> Result<Option<FactorMethod>, ApiError> {
    let secret = decrypt_secret(&state.config, &row.secret_encrypted).map_err(|_| {
        // Roll back before reporting: the session must not carry a
        // half-applied mutation into the 503.
        ApiError::ServiceUnavailable("MFA is temporarily unavailable".into())
    })?;
    if let Some(step) = verify_totp(&secret, code, row.last_verified_step) {
        sqlx::query("UPDATE user_totp_secrets SET last_verified_step = $1 WHERE id = $2")
            .bind(step)
            .bind(row.id)
            .execute(&mut **tx)
            .await
            .map_err(|_| ApiError::Internal)?;
        return Ok(Some(FactorMethod::Totp));
    }
    if spend_backup_code(tx, row.user_id, code).await? {
        return Ok(Some(FactorMethod::BackupCode));
    }
    Ok(None)
}

fn human_user(principal: &crate::api::deps::Principal) -> Result<UserRow, ApiError> {
    crate::api::deps::require_human(principal)?;
    principal
        .human_user()
        .cloned()
        .ok_or_else(ApiError::unauthorized)
}

// --- Login challenge verification (unauthenticated) --------------------------

#[utoipa::path(
    post,
    path = "/api/v1/auth/mfa/verify",
    operation_id = "mfa_verify",
    request_body(content = serde_json::Value, description = "MfaVerifyRequest"),
    responses(
        (status = 200, description = "Token pair", body = TokenPair),
        (status = 401, description = "Invalid code"),
        (status = 503, description = "MFA is temporarily unavailable"),
    ),
)]
pub async fn verify(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    peer: Option<Extension<axum::extract::ConnectInfo<SocketAddr>>>,
    body_bytes: Bytes,
) -> Result<Json<TokenPair>, ApiError> {
    let body = parse_json_body(&body_bytes)?;
    let challenge_token = req_string(&body, "challenge_token")?;
    let code = req_string_len(&body, "code", 4, 32)?;
    let secret = state
        .config
        .secret_key
        .as_deref()
        .ok_or(ApiError::Internal)?;
    let claims = decode_token(secret, &challenge_token).map_err(|_| invalid_code())?;
    if claims.kind != "mfa_challenge" {
        return Err(invalid_code());
    }
    let Ok(user_id) = claims.sub.parse::<i32>() else {
        return Err(invalid_code());
    };
    let Some(jti) = claims.jti.as_deref().filter(|j| !j.is_empty()) else {
        return Err(invalid_code());
    };
    let pool = state.require_pool()?;
    let challenge = sqlx::query_as::<_, ChallengeRow>(
        "SELECT id, user_id, expires_at, consumed_at, failed_attempts \
         FROM mfa_login_challenges WHERE jti = $1",
    )
    .bind(jti)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let Some(challenge) = challenge else {
        return Err(invalid_code());
    };
    let now = Utc::now();
    if challenge.user_id != user_id
        || challenge.consumed_at.is_some()
        || challenge.expires_at <= now
        || challenge.failed_attempts >= MAX_CHALLENGE_ATTEMPTS
    {
        return Err(invalid_code());
    }
    let user: Option<UserWithPassword> =
        sqlx::query_as("SELECT id, email, hashed_password FROM users WHERE id = $1")
            .bind(user_id)
            .fetch_optional(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
    let secret_row = get_secret_row(pool, user_id).await?;
    let mut tx = begin(pool).await?;
    let mut method: Option<FactorMethod> = None;
    if let (Some(user), Some(row)) = (&user, &secret_row) {
        let _ = user;
        if row.confirmed_at.is_some() {
            match verify_factor(&state, &mut tx, row, &code).await {
                Ok(found) => method = found,
                Err(err) => {
                    let _ = tx.rollback().await;
                    return Err(err);
                }
            }
        }
    }
    if method.is_none() {
        // Atomic increment + cap consume: concurrent bad attempts must
        // each count, and a challenge consumed meanwhile accepts no more.
        let bump = sqlx::query(
            "UPDATE mfa_login_challenges SET failed_attempts = failed_attempts + 1, consumed_at = CASE WHEN failed_attempts + 1 >= $1 THEN now() ELSE consumed_at END WHERE id = $2 AND consumed_at IS NULL",
        )
        .bind(MAX_CHALLENGE_ATTEMPTS)
        .bind(challenge.id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
        if bump.rows_affected() != 1 {
            let _ = tx.rollback().await;
            return Err(invalid_code());
        }
        if let Some(user) = &user {
            let audit_user = UserRow {
                id: user.id,
                email: user.email.clone(),
                full_name: String::new(),
            };
            let _ = audit_first_org(
                &mut tx,
                &state,
                &audit_user,
                &headers,
                peer.as_ref().map(|Extension(info)| info.0),
                "mfa.login_failed",
                Some(&json!({"method": "unknown"})),
            )
            .await;
        }
        // The attempt increment must survive the 401.
        tx.commit().await.map_err(|_| ApiError::Internal)?;
        return Err(invalid_code());
    }
    let user = user.ok_or_else(invalid_code)?;
    // Atomic consume: the pre-transaction read lets two concurrent
    // requests with valid codes both pass, so only the first to mark
    // `consumed_at` may issue a session. A loser rolls back (including
    // any `last_verified_step` update) and gets the generic 401.
    let consumed = sqlx::query(
        "UPDATE mfa_login_challenges SET consumed_at = now() WHERE id = $1 AND consumed_at IS NULL",
    )
    .bind(challenge.id)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    if consumed.rows_affected() != 1 {
        let _ = tx.rollback().await;
        return Err(invalid_code());
    }
    let audit_user = UserRow {
        id: user.id,
        email: user.email.clone(),
        full_name: String::new(),
    };
    let _ = audit_first_org(
        &mut tx,
        &state,
        &audit_user,
        &headers,
        peer.as_ref().map(|Extension(info)| info.0),
        "mfa.login_verified",
        Some(&json!({"method": method.as_ref().unwrap().slug()})),
    )
    .await;
    let refresh_token =
        issue_refresh_token(&mut tx, &state, user.id, &Uuid::new_v4().to_string()).await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(TokenPair {
        access_token: access_token(&state, user.id)?,
        refresh_token,
        token_type: "bearer".into(),
    }))
}

// --- Enrollment (authenticated, human-only) ----------------------------------

#[derive(Debug, Serialize, ToSchema)]
pub struct MfaEnrollResponse {
    pub secret: String,
    pub otpauth_uri: String,
}

#[utoipa::path(
    post,
    path = "/api/v1/auth/mfa/enroll",
    operation_id = "mfa_enroll",
    responses(
        (status = 200, description = "New pending enrollment", body = MfaEnrollResponse),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "API keys cannot access this endpoint"),
        (status = 409, description = "MFA is already enabled"),
    ),
)]
pub async fn enroll(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    CurrentUser(principal): CurrentUser,
    peer: Option<Extension<axum::extract::ConnectInfo<SocketAddr>>>,
) -> Result<Json<MfaEnrollResponse>, ApiError> {
    let user = human_user(&principal)?;
    let pool = state.require_pool()?;
    let existing = get_secret_row(pool, user.id).await?;
    if is_confirmed(&existing) {
        return Err(already_enabled());
    }
    let secret = generate_secret();
    let encrypted = encrypt_secret(&state.config, &secret).map_err(|_| unavailable())?;
    let mut tx = begin(pool).await?;
    if let Some(row) = &existing {
        // Abandoned pending enrollment: replace it, resetting the cap.
        sqlx::query("DELETE FROM user_totp_secrets WHERE id = $1")
            .bind(row.id)
            .execute(&mut *tx)
            .await
            .map_err(|_| ApiError::Internal)?;
    }
    let insert =
        sqlx::query("INSERT INTO user_totp_secrets (user_id, secret_encrypted) VALUES ($1, $2)")
            .bind(user.id)
            .bind(&encrypted)
            .execute(&mut *tx)
            .await;
    if let Err(err) = insert {
        let _ = tx.rollback().await;
        if is_unique_violation(&err) {
            return Err(already_enabled());
        }
        return Err(ApiError::Internal);
    }
    let _ = audit_first_org(
        &mut tx,
        &state,
        &user,
        &headers,
        peer.as_ref().map(|Extension(info)| info.0),
        "mfa.enrollment_started",
        None,
    )
    .await;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(MfaEnrollResponse {
        otpauth_uri: build_otpauth_uri(&secret, &user.email),
        secret,
    }))
}

#[derive(Debug, Serialize, ToSchema)]
pub struct MfaConfirmResponse {
    pub mfa_enabled: bool,
    pub backup_codes: Vec<String>,
}

#[utoipa::path(
    post,
    path = "/api/v1/auth/mfa/confirm",
    operation_id = "mfa_confirm",
    request_body(content = serde_json::Value, description = "MfaConfirmRequest"),
    responses(
        (status = 200, description = "MFA enabled", body = MfaConfirmResponse),
        (status = 401, description = "Invalid code"),
        (status = 409, description = "No pending enrollment or MFA already enabled"),
    ),
)]
pub async fn confirm(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    CurrentUser(principal): CurrentUser,
    peer: Option<Extension<axum::extract::ConnectInfo<SocketAddr>>>,
    body_bytes: Bytes,
) -> Result<Json<MfaConfirmResponse>, ApiError> {
    let user = human_user(&principal)?;
    let body = parse_json_body(&body_bytes)?;
    let code = req_string(&body, "code")?;
    if code.len() != 6 || !code.bytes().all(|b| b.is_ascii_digit()) {
        return Err(validation_error(
            vec![json!("body"), json!("code")],
            "String should match pattern '^\\d{6}$'",
            "string_pattern_mismatch",
        ));
    }
    let pool = state.require_pool()?;
    let row = get_secret_row(pool, user.id)
        .await?
        .ok_or_else(|| ApiError::conflict("No pending MFA enrollment"))?;
    if row.confirmed_at.is_some() {
        return Err(already_enabled());
    }
    let mut tx = begin(pool).await?;
    if row.failed_attempts >= MAX_CONFIRM_ATTEMPTS {
        sqlx::query("DELETE FROM user_totp_secrets WHERE id = $1")
            .bind(row.id)
            .execute(&mut *tx)
            .await
            .map_err(|_| ApiError::Internal)?;
        tx.commit().await.map_err(|_| ApiError::Internal)?;
        return Err(invalid_code());
    }
    let secret = match decrypt_secret(&state.config, &row.secret_encrypted) {
        Ok(s) => s,
        Err(_) => {
            let _ = tx.rollback().await;
            return Err(unavailable());
        }
    };
    if let Some(step) = verify_totp(&secret, &code, row.last_verified_step) {
        sqlx::query(
            "UPDATE user_totp_secrets SET confirmed_at = now(), last_verified_step = $1, failed_attempts = 0 WHERE id = $2",
        )
        .bind(step)
        .bind(row.id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
        let codes = issue_backup_codes(&mut tx, user.id).await?;
        let _ = audit_first_org(
            &mut tx,
            &state,
            &user,
            &headers,
            peer.as_ref().map(|Extension(info)| info.0),
            "mfa.enrolled",
            None,
        )
        .await;
        tx.commit().await.map_err(|_| ApiError::Internal)?;
        return Ok(Json(MfaConfirmResponse {
            mfa_enabled: true,
            backup_codes: codes,
        }));
    }
    sqlx::query("UPDATE user_totp_secrets SET failed_attempts = $1 WHERE id = $2")
        .bind(row.failed_attempts + 1)
        .bind(row.id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Err(invalid_code())
}

#[derive(Debug, Serialize, ToSchema)]
pub struct MfaStatusResponse {
    pub mfa_enabled: bool,
    pub confirmed_at: Option<DateTime<Utc>>,
    pub backup_codes_remaining: i64,
}

#[utoipa::path(
    get,
    path = "/api/v1/auth/mfa/status",
    operation_id = "mfa_status",
    responses(
        (status = 200, description = "MFA status", body = MfaStatusResponse),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "API keys cannot access this endpoint"),
    ),
)]
pub async fn status(
    State(state): State<Arc<AppState>>,
    CurrentUser(principal): CurrentUser,
) -> Result<Json<MfaStatusResponse>, ApiError> {
    let user = human_user(&principal)?;
    let pool = state.require_pool()?;
    let row = get_secret_row(pool, user.id).await?;
    let remaining: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM user_mfa_backup_codes WHERE user_id = $1 AND used_at IS NULL",
    )
    .bind(user.id)
    .fetch_one(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(MfaStatusResponse {
        mfa_enabled: is_confirmed(&row),
        confirmed_at: row.and_then(|r| r.confirmed_at),
        backup_codes_remaining: remaining,
    }))
}

// --- Step-up management (authenticated, human-only) --------------------------

#[derive(Debug, Serialize, ToSchema)]
pub struct MfaBackupCodesResponse {
    pub backup_codes: Vec<String>,
}

fn validate_step_up(body: &Value) -> Result<(String, String), ApiError> {
    let password = req_string(body, "password")?;
    let code = req_string_len(body, "code", 4, 32)?;
    Ok((password, code))
}

/// Password + current factor. Any failure is a generic 401.
async fn require_step_up(
    state: &AppState,
    tx: &mut Transaction<'_, Postgres>,
    user: &UserWithPassword,
    password: &str,
    code: &str,
) -> Result<SecretRow, ApiError> {
    let row = get_secret_row_tx(tx, user.id)
        .await?
        .ok_or_else(|| ApiError::conflict("MFA is not enabled"))?;
    if row.confirmed_at.is_none() {
        return Err(ApiError::conflict("MFA is not enabled"));
    }
    if !verify_password(password, &user.hashed_password) {
        return Err(invalid_code());
    }
    let method = verify_factor(state, tx, &row, code).await?;
    if method.is_none() {
        return Err(invalid_code());
    }
    Ok(row)
}

async fn load_user_with_password(
    pool: &PgPool,
    user_id: i32,
) -> Result<UserWithPassword, ApiError> {
    sqlx::query_as("SELECT id, email, hashed_password FROM users WHERE id = $1")
        .bind(user_id)
        .fetch_optional(pool)
        .await
        .map_err(|_| ApiError::Internal)?
        .ok_or_else(ApiError::unauthorized)
}

#[utoipa::path(
    post,
    path = "/api/v1/auth/mfa/disable",
    operation_id = "mfa_disable",
    request_body(content = serde_json::Value, description = "MfaStepUpRequest"),
    responses(
        (status = 200, description = "MFA disabled", body = serde_json::Value),
        (status = 401, description = "Invalid code"),
        (status = 409, description = "MFA is not enabled"),
    ),
)]
pub async fn disable(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    CurrentUser(principal): CurrentUser,
    peer: Option<Extension<axum::extract::ConnectInfo<SocketAddr>>>,
    body_bytes: Bytes,
) -> Result<Json<Value>, ApiError> {
    let user = human_user(&principal)?;
    let body = parse_json_body(&body_bytes)?;
    let (password, code) = validate_step_up(&body)?;
    let pool = state.require_pool()?;
    let db_user = load_user_with_password(pool, user.id).await?;
    let mut tx = begin(pool).await?;
    let row = match require_step_up(&state, &mut tx, &db_user, &password, &code).await {
        Ok(row) => row,
        Err(err) => {
            // verify_factor may have staged a backup-code spend; a
            // failed step-up must not persist any of it.
            let _ = tx.rollback().await;
            return Err(err);
        }
    };
    sqlx::query("DELETE FROM user_totp_secrets WHERE id = $1")
        .bind(row.id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    sqlx::query("DELETE FROM user_mfa_backup_codes WHERE user_id = $1")
        .bind(user.id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    let _ = audit_first_org(
        &mut tx,
        &state,
        &user,
        &headers,
        peer.as_ref().map(|Extension(info)| info.0),
        "mfa.disabled",
        None,
    )
    .await;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(json!({"mfa_enabled": false})))
}

#[utoipa::path(
    post,
    path = "/api/v1/auth/mfa/backup-codes/regenerate",
    operation_id = "mfa_regenerate_backup_codes",
    request_body(content = serde_json::Value, description = "MfaStepUpRequest"),
    responses(
        (status = 200, description = "Fresh backup codes", body = MfaBackupCodesResponse),
        (status = 401, description = "Invalid code"),
        (status = 409, description = "MFA is not enabled"),
    ),
)]
pub async fn regenerate_backup_codes(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    CurrentUser(principal): CurrentUser,
    peer: Option<Extension<axum::extract::ConnectInfo<SocketAddr>>>,
    body_bytes: Bytes,
) -> Result<Json<MfaBackupCodesResponse>, ApiError> {
    let user = human_user(&principal)?;
    let body = parse_json_body(&body_bytes)?;
    let (password, code) = validate_step_up(&body)?;
    let pool = state.require_pool()?;
    let db_user = load_user_with_password(pool, user.id).await?;
    let mut tx = begin(pool).await?;
    if let Err(err) = require_step_up(&state, &mut tx, &db_user, &password, &code).await {
        let _ = tx.rollback().await;
        return Err(err);
    }
    sqlx::query("DELETE FROM user_mfa_backup_codes WHERE user_id = $1")
        .bind(user.id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    let codes = issue_backup_codes(&mut tx, user.id).await?;
    let _ = audit_first_org(
        &mut tx,
        &state,
        &user,
        &headers,
        peer.as_ref().map(|Extension(info)| info.0),
        "mfa.backup_codes_regenerated",
        None,
    )
    .await;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(MfaBackupCodesResponse {
        backup_codes: codes,
    }))
}
