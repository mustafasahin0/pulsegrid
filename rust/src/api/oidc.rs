//! OIDC SSO: per-org provider administration and the login/link flows,
//! ported from `backend/app/api/v1/oidc.py`.
//!
//! Admin CRUD is owner/admin + human-JWT only; org scoping always comes
//! from the caller's membership, never a client-supplied org id. The
//! authorize/callback/public-listing routes are unauthenticated. The
//! callback resolves the provider from the server-side flow row, never
//! from client input, and never links accounts or creates users:
//! unlinked verified-email matches get a single-use `link_required`
//! challenge, completed only by an authenticated password session
//! through `POST /auth/oidc/link`. Client secrets and PKCE verifiers
//! are Fernet-encrypted at rest; states, nonces, and link tokens are
//! stored as SHA-256 digests. Audit metadata carries only
//! `provider_slug` and closed reason enums — never codes, states,
//! nonces, verifiers, secrets, or claim dumps. Every IdP failure
//! answers 502/401 with a fixed detail string.

use std::collections::HashMap;
use std::net::SocketAddr;
use std::sync::Arc;

use axum::{
    body::Bytes,
    extract::{Extension, Path, Query, State},
    http::{header, HeaderMap, StatusCode},
    Json,
};
use chrono::{DateTime, Duration, Utc};
use serde::Serialize;
use serde_json::{json, Value};
use sqlx::{FromRow, PgPool, Postgres, Transaction};
use utoipa::ToSchema;
use uuid::Uuid;

use crate::api::audit::record_audit;
use crate::api::auth_common::{
    access_token, begin, is_unique_violation, issue_refresh_token, request_client_ip,
};
use crate::api::deps::{require_human, require_role, CurrentMembership, CurrentUser};
use crate::api::validation::{
    as_object, field_present, opt_string, parse_json_body, req_string_len, validation_error,
};
use crate::core::oidc::{
    decrypt_client_secret, decrypt_pkce_verifier, encrypt_client_secret, encrypt_pkce_verifier,
    exchange_code, fetch_discovery, hash_state_token, is_valid_issuer_url, new_link_token,
    new_nonce, new_pkce_verifier, new_state, pkce_challenge, verify_id_token_for_discovery,
    DiscoveryReason, OidcError,
};
use crate::core::redact::is_redacted;
use crate::core::security::{create_mfa_challenge_token, hash_token};
use crate::error::ApiError;
use crate::state::AppState;

const CALLBACK_PATH: &str = "/api/v1/auth/oidc/callback";

fn invalid_idp_response() -> ApiError {
    ApiError::unauthorized_detail("Invalid IdP response")
}

fn idp_unavailable() -> ApiError {
    ApiError::bad_gateway("IdP unavailable")
}

fn provider_not_found() -> ApiError {
    ApiError::not_found("Provider not found")
}

fn slug_conflict() -> ApiError {
    ApiError::conflict("Provider slug already exists")
}

fn invalid_issuer() -> ApiError {
    ApiError::unprocessable("Invalid issuer_url")
}

fn link_gone() -> ApiError {
    ApiError::gone("Link token is expired or already used")
}

fn normalize_account_email(email: &str) -> String {
    email.trim().to_lowercase()
}

/// Ensure `openid` is present (first) in a space-separated scope list.
fn force_openid(scopes: &str) -> String {
    let mut parts: Vec<&str> = scopes.split_whitespace().collect();
    if !parts.contains(&"openid") {
        parts.insert(0, "openid");
    }
    parts.join(" ")
}

fn build_redirect_uri(state: &AppState, headers: &HeaderMap) -> Result<String, ApiError> {
    let base = state.config.public_base_url.trim();
    if !base.is_empty() {
        return Ok(format!(
            "{}/{}",
            base.trim_end_matches('/'),
            CALLBACK_PATH.trim_start_matches('/')
        ));
    }
    if state.config.is_production_like() {
        return Err(ApiError::service_unavailable(
            "OIDC is not configured for this deployment",
        ));
    }
    let Some(host) = headers
        .get(header::HOST)
        .and_then(|v| v.to_str().ok())
        .filter(|h| !h.is_empty())
    else {
        return Err(ApiError::service_unavailable(
            "OIDC is not configured for this deployment",
        ));
    };
    let scheme = headers
        .get("x-forwarded-proto")
        .and_then(|v| v.to_str().ok())
        .filter(|s| matches!(*s, "http" | "https"))
        .unwrap_or("http");
    Ok(format!("{scheme}://{host}{CALLBACK_PATH}"))
}

fn validate_slug(value: &str) -> Result<(), ApiError> {
    let ok = (1..=64).contains(&value.chars().count())
        && value
            .chars()
            .all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '-');
    if ok {
        Ok(())
    } else {
        Err(validation_error(
            vec![json!("body"), json!("slug")],
            "String should match pattern '^[a-z0-9-]{1,64}$'",
            "string_pattern_mismatch",
        ))
    }
}

fn body_field<'a>(body: &'a Value, field: &str) -> Result<Option<&'a Value>, ApiError> {
    let obj = as_object(body)?;
    Ok(obj.get(field))
}

/// Required string, but an explicit `null` is a type error (not "missing")
/// for create payloads where the field is not optional.
fn req_string_non_null(body: &Value, field: &str) -> Result<String, ApiError> {
    let Some(value) = body_field(body, field)? else {
        return Err(validation_error(
            vec![json!("body"), json!(field)],
            "Field required",
            "missing",
        ));
    };
    value.as_str().map(str::to_string).ok_or_else(|| {
        validation_error(
            vec![json!("body"), json!(field)],
            "Input should be a valid string",
            "string_type",
        )
    })
}

fn check_len(
    field: &str,
    value: &str,
    min: Option<usize>,
    max: Option<usize>,
) -> Result<(), ApiError> {
    if let Some(min) = min {
        if value.chars().count() < min {
            return Err(validation_error(
                vec![json!("body"), json!(field)],
                &format!("String should have at least {min} characters"),
                "string_too_short",
            ));
        }
    }
    if let Some(max) = max {
        if value.chars().count() > max {
            return Err(validation_error(
                vec![json!("body"), json!(field)],
                &format!("String should have at most {max} characters"),
                "string_too_long",
            ));
        }
    }
    Ok(())
}

/// Optional string with min and max lengths; omitted or `null` → `None`.
fn opt_string_min_max(
    body: &Value,
    field: &str,
    min: Option<usize>,
    max: Option<usize>,
) -> Result<Option<String>, ApiError> {
    let Some(value) = body_field(body, field)? else {
        return Ok(None);
    };
    if value.is_null() {
        return Ok(None);
    }
    let Some(s) = value.as_str() else {
        return Err(validation_error(
            vec![json!("body"), json!(field)],
            "Input should be a valid string",
            "string_type",
        ));
    };
    check_len(field, s, min, max)?;
    Ok(Some(s.to_string()))
}

fn opt_bool(body: &Value, field: &str) -> Result<Option<bool>, ApiError> {
    let Some(value) = body_field(body, field)? else {
        return Ok(None);
    };
    if value.is_null() {
        return Ok(None);
    }
    value
        .as_bool()
        .ok_or_else(|| {
            validation_error(
                vec![json!("body"), json!(field)],
                "Input should be a valid boolean",
                "bool_type",
            )
        })
        .map(Some)
}

// --- Rows and response shapes ---------------------------------------------------

#[derive(Debug, FromRow)]
struct ProviderRow {
    id: i32,
    org_id: i32,
    slug: String,
    display_name: String,
    issuer_url: String,
    client_id: String,
    client_secret_encrypted: String,
    enabled: bool,
    scopes: String,
    discovery_verified_at: Option<DateTime<Utc>>,
    created_at: DateTime<Utc>,
    updated_at: DateTime<Utc>,
}

const PROVIDER_BY_ID: &str = "SELECT id, org_id, slug, display_name, issuer_url, client_id, \
     client_secret_encrypted, enabled, scopes, discovery_verified_at, \
     created_at, updated_at FROM oidc_providers WHERE id = $1";
const PROVIDER_BY_ORG_ID: &str = "SELECT id, org_id, slug, display_name, issuer_url, client_id, \
     client_secret_encrypted, enabled, scopes, discovery_verified_at, \
     created_at, updated_at FROM oidc_providers WHERE id = $1 AND org_id = $2";

#[derive(Debug, Serialize, ToSchema)]
pub struct OidcProviderRead {
    pub id: i32,
    pub org_id: i32,
    pub slug: String,
    pub display_name: String,
    pub issuer_url: String,
    pub client_id: String,
    pub enabled: bool,
    pub scopes: String,
    pub has_client_secret: bool,
    pub discovery_verified_at: Option<DateTime<Utc>>,
    pub created_at: DateTime<Utc>,
    pub updated_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct OidcProviderCreateResponse {
    #[serde(flatten)]
    pub read: OidcProviderRead,
    /// Shown exactly once, on create. Never exposed on reads.
    pub client_secret: String,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct OidcProviderListResponse {
    pub items: Vec<OidcProviderRead>,
    pub total: i64,
    pub limit: i64,
    pub offset: i64,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct OidcProviderTestResult {
    pub ok: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub issuer: Option<String>,
    #[serde(default)]
    pub authorization_endpoint_present: bool,
    #[serde(default)]
    pub token_endpoint_present: bool,
    #[serde(default)]
    pub jwks_uri_present: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub discovery_verified_at: Option<DateTime<Utc>>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub error: Option<String>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct OidcPublicProvider {
    pub org_slug: String,
    pub provider_slug: String,
    pub display_name: String,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct OidcAuthenticatedResponse {
    pub status: String,
    pub access_token: String,
    pub refresh_token: String,
    pub token_type: String,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct OidcLinkRequiredResponse {
    pub status: String,
    pub link_token: String,
    pub expires_in: i64,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct OidcLoginChallengeResponse {
    pub status: String,
    pub challenge_token: String,
    pub expires_in: i64,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct OidcLinkResponse {
    pub status: String,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct OidcLinkRead {
    pub provider_id: i32,
    pub provider_slug: String,
    pub display_name: String,
    pub issuer: String,
    pub linked_at: DateTime<Utc>,
}

fn provider_read(row: &ProviderRow) -> OidcProviderRead {
    OidcProviderRead {
        id: row.id,
        org_id: row.org_id,
        slug: row.slug.clone(),
        display_name: row.display_name.clone(),
        issuer_url: row.issuer_url.clone(),
        client_id: row.client_id.clone(),
        enabled: row.enabled,
        scopes: row.scopes.clone(),
        has_client_secret: !row.client_secret_encrypted.is_empty(),
        discovery_verified_at: row.discovery_verified_at,
        created_at: row.created_at,
        updated_at: row.updated_at,
    }
}

fn peer_addr(
    peer: &Option<Extension<axum::extract::ConnectInfo<SocketAddr>>>,
) -> Option<SocketAddr> {
    peer.as_ref().map(|Extension(info)| info.0)
}

fn human_actor(membership: &crate::api::deps::MembershipInfo) -> Result<i32, ApiError> {
    membership.user_id.ok_or_else(ApiError::unauthorized)
}

#[allow(clippy::too_many_arguments)]
async fn audit_provider<'a, E>(
    executor: E,
    state: &AppState,
    headers: &HeaderMap,
    peer: Option<SocketAddr>,
    org_id: i32,
    action: &str,
    provider: &ProviderRow,
    actor_user_id: Option<i32>,
    metadata: Option<&Value>,
) -> Result<(), ApiError>
where
    E: sqlx::Executor<'a, Database = Postgres>,
{
    let default_metadata = json!({ "provider_slug": provider.slug });
    let metadata: &Value = metadata.unwrap_or(&default_metadata);
    record_audit(
        executor,
        org_id,
        action,
        "oidc_provider",
        Some(&provider.id.to_string()),
        actor_user_id,
        Some(metadata),
        request_client_ip(headers, peer, &state.config.trusted_proxy_hosts).as_deref(),
    )
    .await
}

async fn fetch_org_provider(
    pool: &PgPool,
    org_id: i32,
    provider_id: i32,
) -> Result<ProviderRow, ApiError> {
    sqlx::query_as::<_, ProviderRow>(PROVIDER_BY_ORG_ID)
        .bind(provider_id)
        .bind(org_id)
        .fetch_optional(pool)
        .await
        .map_err(|_| ApiError::Internal)?
        .ok_or_else(provider_not_found)
}

fn admin_guard(
    membership: &crate::api::deps::MembershipInfo,
    principal: &crate::api::deps::Principal,
) -> Result<(), ApiError> {
    require_role(membership, &["owner", "admin"])?;
    require_human(principal)
}

fn parse_query_int(
    params: &HashMap<String, String>,
    field: &str,
    default: i64,
) -> Result<i64, ApiError> {
    let Some(raw) = params.get(field) else {
        return Ok(default);
    };
    raw.parse::<i64>().map_err(|_| {
        validation_error(
            vec![json!("query"), json!(field)],
            "Input should be a valid integer",
            "int_parsing",
        )
    })
}

fn query_range_error(field: &str, msg: &str, typ: &str) -> ApiError {
    validation_error(vec![json!("query"), json!(field)], msg, typ)
}

// --- Admin provider CRUD ---------------------------------------------------------

#[utoipa::path(
    get,
    path = "/api/v1/oidc-providers",
    operation_id = "list_oidc_providers",
    params(
        ("limit" = Option<i64>, Query, description = "Page size (1-200, default 50)"),
        ("offset" = Option<i64>, Query, description = "Row offset (default 0)"),
    ),
    responses(
        (status = 200, description = "Provider page", body = OidcProviderListResponse),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires role: owner, admin"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn list_providers(
    State(state): State<Arc<AppState>>,
    Query(params): Query<HashMap<String, String>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
) -> Result<Json<OidcProviderListResponse>, ApiError> {
    admin_guard(&membership, &principal)?;
    let pool = state.require_pool()?;
    let limit = parse_query_int(&params, "limit", 50)?;
    if limit < 1 {
        return Err(query_range_error(
            "limit",
            "Input should be greater than or equal to 1",
            "greater_than_equal",
        ));
    }
    if limit > 200 {
        return Err(query_range_error(
            "limit",
            "Input should be less than or equal to 200",
            "less_than_equal",
        ));
    }
    let offset = parse_query_int(&params, "offset", 0)?;
    if offset < 0 {
        return Err(query_range_error(
            "offset",
            "Input should be greater than or equal to 0",
            "greater_than_equal",
        ));
    }
    let total: i64 = sqlx::query_scalar("SELECT COUNT(*) FROM oidc_providers WHERE org_id = $1")
        .bind(membership.org_id)
        .fetch_one(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
    let rows = sqlx::query_as::<_, ProviderRow>(
        "SELECT id, org_id, slug, display_name, issuer_url, client_id, \
         client_secret_encrypted, enabled, scopes, discovery_verified_at, \
         created_at, updated_at FROM oidc_providers \
         WHERE org_id = $1 ORDER BY id LIMIT $2 OFFSET $3",
    )
    .bind(membership.org_id)
    .bind(limit)
    .bind(offset)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(OidcProviderListResponse {
        items: rows.iter().map(provider_read).collect(),
        total,
        limit,
        offset,
    }))
}

#[utoipa::path(
    post,
    path = "/api/v1/oidc-providers",
    operation_id = "create_oidc_provider",
    request_body(content = serde_json::Value, description = "OidcProviderCreate"),
    responses(
        (status = 201, description = "Created provider (client secret shown once)", body = OidcProviderCreateResponse),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 409, description = "Provider slug already exists"),
        (status = 422, description = "Validation error"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn create_provider(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    peer: Option<Extension<axum::extract::ConnectInfo<SocketAddr>>>,
    body_bytes: Bytes,
) -> Result<(StatusCode, Json<OidcProviderCreateResponse>), ApiError> {
    admin_guard(&membership, &principal)?;
    let actor = human_actor(&membership)?;
    let body = parse_json_body(&body_bytes)?;
    let slug = req_string_len(&body, "slug", 1, 64)?;
    validate_slug(&slug)?;
    let display_name = req_string_len(&body, "display_name", 1, 120)?;
    let issuer_url = req_string_len(&body, "issuer_url", 1, 2048)?;
    let client_id = req_string_len(&body, "client_id", 1, 255)?;
    let client_secret = req_string_non_null(&body, "client_secret")?;
    check_len("client_secret", &client_secret, Some(1), None)?;
    let scopes = match opt_string(&body, "scopes", Some(255))? {
        Some(s) => s,
        None if field_present(&body, "scopes") => {
            // Explicit null: Python rejects (field is not Optional).
            return Err(validation_error(
                vec![json!("body"), json!("scopes")],
                "Input should be a valid string",
                "string_type",
            ));
        }
        None => "openid email profile".to_string(),
    };
    if !is_valid_issuer_url(&state.config, &issuer_url) {
        return Err(invalid_issuer());
    }
    let pool = state.require_pool()?;
    let duplicate: Option<i32> =
        sqlx::query_scalar("SELECT id FROM oidc_providers WHERE org_id = $1 AND slug = $2")
            .bind(membership.org_id)
            .bind(&slug)
            .fetch_optional(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
    if duplicate.is_some() {
        return Err(slug_conflict());
    }
    let encrypted = encrypt_client_secret(&state.config, &client_secret)
        .map_err(|_| ApiError::service_unavailable("OIDC is temporarily unavailable"))?;
    let scopes = force_openid(&scopes);
    let mut tx = begin(pool).await?;
    let insert = sqlx::query_as::<_, ProviderRow>(
        "INSERT INTO oidc_providers (org_id, slug, display_name, issuer_url, client_id, \
         client_secret_encrypted, scopes) VALUES ($1, $2, $3, $4, $5, $6, $7) \
         RETURNING id, org_id, slug, display_name, issuer_url, client_id, \
         client_secret_encrypted, enabled, scopes, discovery_verified_at, \
         created_at, updated_at",
    )
    .bind(membership.org_id)
    .bind(&slug)
    .bind(&display_name)
    .bind(&issuer_url)
    .bind(&client_id)
    .bind(&encrypted)
    .bind(&scopes)
    .fetch_one(&mut *tx)
    .await;
    let row = match insert {
        Ok(row) => row,
        Err(err) => {
            let _ = tx.rollback().await;
            if is_unique_violation(&err) {
                return Err(slug_conflict());
            }
            return Err(ApiError::Internal);
        }
    };
    audit_provider(
        &mut *tx,
        &state,
        &headers,
        peer_addr(&peer),
        membership.org_id,
        "oidc.provider.create",
        &row,
        Some(actor),
        None,
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok((
        StatusCode::CREATED,
        Json(OidcProviderCreateResponse {
            read: provider_read(&row),
            client_secret,
        }),
    ))
}

#[utoipa::path(
    get,
    path = "/api/v1/oidc-providers/{provider_id}",
    operation_id = "get_oidc_provider",
    responses(
        (status = 200, description = "Provider", body = OidcProviderRead),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 404, description = "Provider not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn get_provider(
    State(state): State<Arc<AppState>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    Path(provider_id): Path<i32>,
) -> Result<Json<OidcProviderRead>, ApiError> {
    admin_guard(&membership, &principal)?;
    let pool = state.require_pool()?;
    Ok(Json(provider_read(
        &fetch_org_provider(pool, membership.org_id, provider_id).await?,
    )))
}

#[utoipa::path(
    patch,
    path = "/api/v1/oidc-providers/{provider_id}",
    operation_id = "update_oidc_provider",
    request_body(content = serde_json::Value, description = "OidcProviderUpdate"),
    responses(
        (status = 200, description = "Updated provider", body = OidcProviderRead),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 404, description = "Provider not found"),
        (status = 422, description = "Validation error"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn update_provider(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    peer: Option<Extension<axum::extract::ConnectInfo<SocketAddr>>>,
    Path(provider_id): Path<i32>,
    body_bytes: Bytes,
) -> Result<Json<OidcProviderRead>, ApiError> {
    admin_guard(&membership, &principal)?;
    let actor = human_actor(&membership)?;
    let pool = state.require_pool()?;
    let body = parse_json_body(&body_bytes)?;
    let mut row = fetch_org_provider(pool, membership.org_id, provider_id).await?;
    let mut rotated = false;
    if let Some(issuer_url) = opt_string_min_max(&body, "issuer_url", Some(1), Some(2048))? {
        if !is_valid_issuer_url(&state.config, &issuer_url) {
            return Err(invalid_issuer());
        }
        row.issuer_url = issuer_url;
    }
    if let Some(display_name) = opt_string_min_max(&body, "display_name", Some(1), Some(120))? {
        row.display_name = display_name;
    }
    if let Some(client_id) = opt_string_min_max(&body, "client_id", Some(1), Some(255))? {
        row.client_id = client_id;
    }
    if let Some(scopes) = opt_string(&body, "scopes", Some(255))? {
        row.scopes = force_openid(&scopes);
    }
    if let Some(enabled) = opt_bool(&body, "enabled")? {
        row.enabled = enabled;
    }
    if field_present(&body, "client_secret") {
        if let Some(secret) = opt_string_min_max(&body, "client_secret", Some(1), None)? {
            if is_redacted(&secret) {
                return Err(ApiError::unprocessable(
                    "client_secret may not be the masked placeholder",
                ));
            }
            row.client_secret_encrypted = encrypt_client_secret(&state.config, &secret)
                .map_err(|_| ApiError::service_unavailable("OIDC is temporarily unavailable"))?;
            rotated = true;
        }
    }
    let mut tx = begin(pool).await?;
    let now = Utc::now();
    let updated = sqlx::query_as::<_, ProviderRow>(
        "UPDATE oidc_providers SET display_name = $3, issuer_url = $4, client_id = $5, \
         scopes = $6, enabled = $7, client_secret_encrypted = $8, updated_at = $9 \
         WHERE id = $1 AND org_id = $2 \
         RETURNING id, org_id, slug, display_name, issuer_url, client_id, \
         client_secret_encrypted, enabled, scopes, discovery_verified_at, \
         created_at, updated_at",
    )
    .bind(provider_id)
    .bind(membership.org_id)
    .bind(&row.display_name)
    .bind(&row.issuer_url)
    .bind(&row.client_id)
    .bind(&row.scopes)
    .bind(row.enabled)
    .bind(&row.client_secret_encrypted)
    .bind(now)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    audit_provider(
        &mut *tx,
        &state,
        &headers,
        peer_addr(&peer),
        membership.org_id,
        "oidc.provider.update",
        &updated,
        Some(actor),
        Some(&json!({ "provider_slug": updated.slug, "rotated": rotated })),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(provider_read(&updated)))
}

#[utoipa::path(
    delete,
    path = "/api/v1/oidc-providers/{provider_id}",
    operation_id = "delete_oidc_provider",
    responses(
        (status = 204, description = "Deleted"),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 404, description = "Provider not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn delete_provider(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    peer: Option<Extension<axum::extract::ConnectInfo<SocketAddr>>>,
    Path(provider_id): Path<i32>,
) -> Result<StatusCode, ApiError> {
    admin_guard(&membership, &principal)?;
    let actor = human_actor(&membership)?;
    let pool = state.require_pool()?;
    let row = fetch_org_provider(pool, membership.org_id, provider_id).await?;
    let mut tx = begin(pool).await?;
    audit_provider(
        &mut *tx,
        &state,
        &headers,
        peer_addr(&peer),
        membership.org_id,
        "oidc.provider.delete",
        &row,
        Some(actor),
        None,
    )
    .await?;
    sqlx::query("DELETE FROM oidc_providers WHERE id = $1 AND org_id = $2")
        .bind(provider_id)
        .bind(membership.org_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

#[utoipa::path(
    post,
    path = "/api/v1/oidc-providers/{provider_id}/test",
    operation_id = "test_oidc_provider",
    responses(
        (status = 200, description = "Discovery test result", body = OidcProviderTestResult),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 404, description = "Provider not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn test_provider(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    peer: Option<Extension<axum::extract::ConnectInfo<SocketAddr>>>,
    Path(provider_id): Path<i32>,
) -> Result<Json<OidcProviderTestResult>, ApiError> {
    admin_guard(&membership, &principal)?;
    let actor = human_actor(&membership)?;
    let pool = state.require_pool()?;
    let row = fetch_org_provider(pool, membership.org_id, provider_id).await?;
    let discovery = fetch_discovery(&state.config, &row.issuer_url, true).await;
    let mut tx = begin(pool).await?;
    let Ok(discovery) = discovery else {
        let error = match &discovery {
            Err(OidcError::Discovery(reason)) => reason.as_str().to_string(),
            _ => DiscoveryReason::Unreachable.as_str().to_string(),
        };
        audit_provider(
            &mut *tx,
            &state,
            &headers,
            peer_addr(&peer),
            membership.org_id,
            "oidc.provider.test",
            &row,
            Some(actor),
            Some(&json!({ "provider_slug": row.slug, "ok": false })),
        )
        .await?;
        tx.commit().await.map_err(|_| ApiError::Internal)?;
        return Ok(Json(OidcProviderTestResult {
            ok: false,
            issuer: None,
            authorization_endpoint_present: false,
            token_endpoint_present: false,
            jwks_uri_present: false,
            discovery_verified_at: None,
            error: Some(error),
        }));
    };
    let now = Utc::now();
    sqlx::query("UPDATE oidc_providers SET discovery_verified_at = $2, updated_at = $2 WHERE id = $1 AND org_id = $3")
        .bind(provider_id)
        .bind(now)
        .bind(membership.org_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    audit_provider(
        &mut *tx,
        &state,
        &headers,
        peer_addr(&peer),
        membership.org_id,
        "oidc.provider.test",
        &row,
        Some(actor),
        Some(&json!({ "provider_slug": row.slug, "ok": true })),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(OidcProviderTestResult {
        ok: true,
        issuer: Some(discovery.issuer),
        authorization_endpoint_present: !discovery.authorization_endpoint.is_empty(),
        token_endpoint_present: !discovery.token_endpoint.is_empty(),
        jwks_uri_present: !discovery.jwks_uri.is_empty(),
        discovery_verified_at: Some(now),
        error: None,
    }))
}

// --- Public listing + authorize ---------------------------------------------------

#[utoipa::path(
    get,
    path = "/api/v1/auth/oidc/providers",
    operation_id = "list_public_oidc_providers",
    params(
        ("org_slug" = String, Query, description = "Organization slug"),
    ),
    responses(
        (status = 200, description = "Enabled providers for the org", body = Vec<OidcPublicProvider>),
        (status = 404, description = "Organization not found"),
        (status = 422, description = "Validation error"),
    ),
)]
pub async fn list_public_providers(
    State(state): State<Arc<AppState>>,
    Query(params): Query<HashMap<String, String>>,
) -> Result<Json<Vec<OidcPublicProvider>>, ApiError> {
    let Some(org_slug) = params.get("org_slug") else {
        return Err(validation_error(
            vec![json!("query"), json!("org_slug")],
            "Field required",
            "missing",
        ));
    };
    if org_slug.is_empty() {
        return Err(validation_error(
            vec![json!("query"), json!("org_slug")],
            "String should have at least 1 character",
            "string_too_short",
        ));
    }
    let org_slug = org_slug.as_str();
    let pool = state.require_pool()?;
    let org_id: Option<i32> = sqlx::query_scalar("SELECT id FROM organizations WHERE slug = $1")
        .bind(org_slug)
        .fetch_optional(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
    let Some(org_id) = org_id else {
        return Err(ApiError::not_found("Organization not found"));
    };
    let rows = sqlx::query_as::<_, (String, String)>(
        "SELECT slug, display_name FROM oidc_providers \
         WHERE org_id = $1 AND enabled ORDER BY id",
    )
    .bind(org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(
        rows.into_iter()
            .map(|(provider_slug, display_name)| OidcPublicProvider {
                org_slug: org_slug.to_string(),
                provider_slug,
                display_name,
            })
            .collect(),
    ))
}

#[utoipa::path(
    get,
    path = "/api/v1/auth/oidc/{org_slug}/{provider_slug}/authorize",
    operation_id = "authorize_oidc",
    responses(
        (status = 302, description = "Redirect to the IdP authorization endpoint"),
        (status = 404, description = "Provider not found"),
        (status = 502, description = "IdP unavailable"),
        (status = 503, description = "OIDC is not configured for this deployment"),
    ),
)]
pub async fn authorize(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    Path((org_slug, provider_slug)): Path<(String, String)>,
) -> Result<axum::response::Response, ApiError> {
    let pool = state.require_pool()?;
    let provider = sqlx::query_as::<_, ProviderRow>(
        "SELECT p.id, p.org_id, p.slug, p.display_name, p.issuer_url, p.client_id, \
         p.client_secret_encrypted, p.enabled, p.scopes, p.discovery_verified_at, \
         p.created_at, p.updated_at FROM oidc_providers p \
         JOIN organizations o ON o.id = p.org_id \
         WHERE o.slug = $1 AND p.slug = $2 AND p.enabled",
    )
    .bind(&org_slug)
    .bind(&provider_slug)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    // Identical for unknown org, unknown provider, and disabled: no oracle.
    let Some(provider) = provider else {
        return Err(provider_not_found());
    };
    let discovery = match fetch_discovery(&state.config, &provider.issuer_url, false).await {
        Ok(doc) => doc,
        Err(_) => {
            let mut tx = begin(pool).await?;
            audit_provider(
                &mut *tx,
                &state,
                &headers,
                None,
                provider.org_id,
                "oidc.login_failed",
                &provider,
                None,
                Some(&json!({
                    "provider_slug": provider.slug,
                    "reason": "discovery",
                })),
            )
            .await?;
            tx.commit().await.map_err(|_| ApiError::Internal)?;
            return Err(idp_unavailable());
        }
    };
    let redirect_uri = build_redirect_uri(&state, &headers)?;
    let flow_expire = Duration::minutes(state.config.oidc_flow_expire_minutes);
    let state_token = new_state();
    let nonce = new_nonce();
    let verifier = new_pkce_verifier();
    let encrypted_verifier = encrypt_pkce_verifier(&state.config, &verifier)
        .map_err(|_| ApiError::service_unavailable("OIDC is temporarily unavailable"))?;
    let mut tx = begin(pool).await?;
    sqlx::query(
        "INSERT INTO oidc_login_flows \
         (provider_id, purpose, state_hash, code_verifier_encrypted, nonce_hash, expires_at) \
         VALUES ($1, 'login', $2, $3, $4, $5)",
    )
    .bind(provider.id)
    .bind(hash_state_token(&state_token))
    .bind(&encrypted_verifier)
    .bind(hash_state_token(&nonce))
    .bind(Utc::now() + flow_expire)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    let mut url =
        url::Url::parse(&discovery.authorization_endpoint).map_err(|_| ApiError::Internal)?;
    {
        let mut pairs = url.query_pairs_mut();
        pairs
            .append_pair("response_type", "code")
            .append_pair("client_id", &provider.client_id)
            .append_pair("redirect_uri", &redirect_uri)
            .append_pair("scope", &force_openid(&provider.scopes))
            .append_pair("state", &state_token)
            .append_pair("code_challenge", &pkce_challenge(&verifier))
            .append_pair("code_challenge_method", "S256")
            .append_pair("nonce", &nonce);
    }
    let mut response = axum::response::Response::new(axum::body::Body::empty());
    *response.status_mut() = StatusCode::FOUND;
    response.headers_mut().insert(
        header::LOCATION,
        url.as_str().parse().map_err(|_| ApiError::Internal)?,
    );
    Ok(response)
}

// --- Callback -----------------------------------------------------------------------

#[derive(Debug, FromRow)]
struct FlowRow {
    id: i32,
    provider_id: i32,
    code_verifier_encrypted: String,
    nonce_hash: String,
    failed_attempts: i32,
}

#[derive(Debug, FromRow)]
struct PendingLinkRow {
    provider_id: i32,
    subject: String,
    issuer: String,
    email: String,
}

/// Audit a login failure and bump the (already spent) flow, then return
/// the fixed-string HTTP error. Metadata is the closed reason enum only.
#[allow(clippy::too_many_arguments)]
async fn fail_login(
    mut tx: Transaction<'_, Postgres>,
    state: &AppState,
    headers: &HeaderMap,
    peer: Option<SocketAddr>,
    provider: &ProviderRow,
    flow: &FlowRow,
    reason: &str,
    error: ApiError,
) -> ApiError {
    let bump = sqlx::query("UPDATE oidc_login_flows SET failed_attempts = $2 WHERE id = $1")
        .bind(flow.id)
        .bind(flow.failed_attempts + 1)
        .execute(&mut *tx)
        .await;
    if bump.is_err() {
        let _ = tx.rollback().await;
        return ApiError::Internal;
    }
    let _ = audit_provider(
        &mut *tx,
        state,
        headers,
        peer,
        provider.org_id,
        "oidc.login_failed",
        provider,
        None,
        Some(&json!({ "provider_slug": provider.slug, "reason": reason })),
    )
    .await;
    let _ = tx.commit().await;
    error
}

async fn sign_in_linked(
    mut tx: Transaction<'_, Postgres>,
    state: &AppState,
    headers: &HeaderMap,
    peer: Option<SocketAddr>,
    provider: &ProviderRow,
    user_id: i32,
) -> Result<Value, ApiError> {
    let confirmed: Option<Option<DateTime<Utc>>> =
        sqlx::query_scalar("SELECT confirmed_at FROM user_totp_secrets WHERE user_id = $1")
            .bind(user_id)
            .fetch_optional(&mut *tx)
            .await
            .map_err(|_| ApiError::Internal)?;
    if let Some(Some(_confirmed_at)) = confirmed {
        let jti = Uuid::new_v4().to_string();
        sqlx::query(
            "INSERT INTO mfa_login_challenges (user_id, jti, expires_at) VALUES ($1, $2, $3)",
        )
        .bind(user_id)
        .bind(&jti)
        .bind(Utc::now() + Duration::minutes(state.config.mfa_challenge_expire_minutes))
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
        tx.commit().await.map_err(|_| ApiError::Internal)?;
        let (challenge_token, _) = create_mfa_challenge_token(
            state
                .config
                .secret_key
                .as_deref()
                .ok_or(ApiError::Internal)?,
            user_id as i64,
            &jti,
            state.config.mfa_challenge_expire_minutes,
        )
        .map_err(|_| ApiError::Internal)?;
        return Ok(json!({
            "status": "login_challenge",
            "challenge_token": challenge_token,
            "expires_in": state.config.mfa_challenge_expire_minutes * 60,
        }));
    }
    let refresh_token =
        issue_refresh_token(&mut tx, state, user_id, &Uuid::new_v4().to_string()).await?;
    let _ = audit_provider(
        &mut *tx,
        state,
        headers,
        peer,
        provider.org_id,
        "oidc.login_success",
        provider,
        Some(user_id),
        None,
    )
    .await;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(json!({
        "status": "authenticated",
        "access_token": access_token(state, user_id)?,
        "refresh_token": refresh_token,
        "token_type": "bearer",
    }))
}

#[utoipa::path(
    post,
    path = "/api/v1/auth/oidc/callback",
    operation_id = "oidc_callback",
    request_body(content = serde_json::Value, description = "OidcCallbackRequest"),
    responses(
        (status = 200, description = "Callback outcome, discriminated by `status`", body = Value),
        (status = 401, description = "Invalid IdP response"),
        (status = 403, description = "User is not a member of this organization"),
        (status = 502, description = "IdP unavailable"),
        (status = 503, description = "OIDC is not configured for this deployment"),
    ),
)]
pub async fn callback(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    peer: Option<Extension<axum::extract::ConnectInfo<SocketAddr>>>,
    body_bytes: Bytes,
) -> Result<Json<Value>, ApiError> {
    let body = parse_json_body(&body_bytes)?;
    let code = req_string_len(&body, "code", 1, usize::MAX)?;
    let state_token = req_string_len(&body, "state", 1, usize::MAX)?;
    let pool = state.require_pool()?;
    let now = Utc::now();
    let mut tx = begin(pool).await?;
    let spent = sqlx::query(
        "UPDATE oidc_login_flows SET consumed_at = $2 \
         WHERE state_hash = $1 AND consumed_at IS NULL AND expires_at > $2",
    )
    .bind(hash_state_token(&state_token))
    .bind(now)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    if spent.rows_affected() != 1 {
        let _ = tx.rollback().await;
        return Err(invalid_idp_response());
    }
    let Some(flow) = sqlx::query_as::<_, FlowRow>(
        "SELECT id, provider_id, code_verifier_encrypted, nonce_hash, failed_attempts \
         FROM oidc_login_flows WHERE state_hash = $1",
    )
    .bind(hash_state_token(&state_token))
    .fetch_optional(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?
    else {
        let _ = tx.rollback().await;
        return Err(invalid_idp_response());
    };
    let provider = sqlx::query_as::<_, ProviderRow>(PROVIDER_BY_ID)
        .bind(flow.provider_id)
        .fetch_optional(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    let Some(provider) = provider else {
        let _ = tx.rollback().await;
        return Err(invalid_idp_response());
    };
    if !provider.enabled {
        return Err(fail_login(
            tx,
            &state,
            &headers,
            peer_addr(&peer),
            &provider,
            &flow,
            "disabled",
            invalid_idp_response(),
        )
        .await);
    }
    let discovery = match fetch_discovery(&state.config, &provider.issuer_url, false).await {
        Ok(doc) => doc,
        Err(_) => {
            return Err(fail_login(
                tx,
                &state,
                &headers,
                peer_addr(&peer),
                &provider,
                &flow,
                "discovery",
                idp_unavailable(),
            )
            .await);
        }
    };
    let code_verifier = match decrypt_pkce_verifier(&state.config, &flow.code_verifier_encrypted) {
        Ok(v) => v,
        Err(_) => {
            let _ = tx.rollback().await;
            return Err(ApiError::service_unavailable("IdP unavailable"));
        }
    };
    let redirect_uri = match build_redirect_uri(&state, &headers) {
        Ok(uri) => uri,
        Err(e) => {
            let _ = tx.rollback().await;
            return Err(e);
        }
    };
    let client_secret =
        match decrypt_client_secret(&state.config, &provider.client_secret_encrypted) {
            Ok(s) => s,
            Err(_) => {
                let _ = tx.rollback().await;
                return Err(ApiError::service_unavailable("IdP unavailable"));
            }
        };
    let id_token = match exchange_code(
        &state.config,
        &discovery,
        &code,
        &code_verifier,
        &redirect_uri,
        &provider.client_id,
        &client_secret,
    )
    .await
    {
        Ok(token) => token,
        Err(_) => {
            return Err(fail_login(
                tx,
                &state,
                &headers,
                peer_addr(&peer),
                &provider,
                &flow,
                "token_exchange",
                idp_unavailable(),
            )
            .await);
        }
    };
    let claims = match verify_id_token_for_discovery(
        &state.config,
        &id_token,
        &discovery,
        &provider.client_id,
        &discovery.issuer,
        &flow.nonce_hash,
    )
    .await
    {
        Ok(claims) => claims,
        Err(_) => {
            return Err(fail_login(
                tx,
                &state,
                &headers,
                peer_addr(&peer),
                &provider,
                &flow,
                "id_token_invalid",
                invalid_idp_response(),
            )
            .await);
        }
    };
    let Some(subject) = claims
        .get("sub")
        .and_then(Value::as_str)
        .filter(|s| !s.is_empty())
        .map(str::to_string)
    else {
        return Err(fail_login(
            tx,
            &state,
            &headers,
            peer_addr(&peer),
            &provider,
            &flow,
            "id_token_invalid",
            invalid_idp_response(),
        )
        .await);
    };
    let identity: Option<(i32,)> = sqlx::query_as(
        "SELECT user_id FROM user_oidc_identities WHERE provider_id = $1 AND subject = $2",
    )
    .bind(provider.id)
    .bind(&subject)
    .fetch_optional(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    if let Some((linked_user_id,)) = identity {
        let user_exists: Option<i32> = sqlx::query_scalar("SELECT id FROM users WHERE id = $1")
            .bind(linked_user_id)
            .fetch_optional(&mut *tx)
            .await
            .map_err(|_| ApiError::Internal)?;
        let Some(_) = user_exists else {
            let _ = tx.rollback().await;
            return Err(invalid_idp_response());
        };
        let membership: Option<i32> =
            sqlx::query_scalar("SELECT id FROM memberships WHERE user_id = $1 AND org_id = $2")
                .bind(linked_user_id)
                .bind(provider.org_id)
                .fetch_optional(&mut *tx)
                .await
                .map_err(|_| ApiError::Internal)?;
        if membership.is_none() {
            let _ = tx.rollback().await;
            return Err(ApiError::forbidden(
                "User is not a member of this organization",
            ));
        }
        return Ok(Json(
            sign_in_linked(
                tx,
                &state,
                &headers,
                peer_addr(&peer),
                &provider,
                linked_user_id,
            )
            .await?,
        ));
    }
    let email = claims
        .get("email")
        .and_then(Value::as_str)
        .map(normalize_account_email)
        .filter(|e| !e.is_empty());
    if claims.get("email_verified") != Some(&Value::Bool(true)) || email.is_none() {
        fail_login(
            tx,
            &state,
            &headers,
            peer_addr(&peer),
            &provider,
            &flow,
            "unverified_email",
            invalid_idp_response(),
        )
        .await;
        return Ok(Json(json!({ "status": "unverified_email" })));
    }
    let email = email.unwrap();
    let user_id: Option<i32> =
        sqlx::query_scalar("SELECT id FROM users WHERE lower(email) = $1 ORDER BY id LIMIT 1")
            .bind(&email)
            .fetch_optional(&mut *tx)
            .await
            .map_err(|_| ApiError::Internal)?;
    if user_id.is_none() {
        fail_login(
            tx,
            &state,
            &headers,
            peer_addr(&peer),
            &provider,
            &flow,
            "no_account",
            invalid_idp_response(),
        )
        .await;
        return Ok(Json(json!({ "status": "no_account" })));
    }
    let expires_in = (state.config.oidc_flow_expire_minutes * 60).max(1);
    let link_token = new_link_token();
    let full_name = claims
        .get("name")
        .and_then(Value::as_str)
        .unwrap_or("")
        .to_string();
    sqlx::query(
        "INSERT INTO oidc_pending_links \
         (provider_id, token_hash, subject, issuer, email, full_name, expires_at) \
         VALUES ($1, $2, $3, $4, $5, $6, $7)",
    )
    .bind(provider.id)
    .bind(hash_token(&link_token))
    .bind(&subject)
    .bind(&discovery.issuer)
    .bind(&email)
    .bind(&full_name)
    .bind(Utc::now() + Duration::seconds(expires_in))
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(json!({
        "status": "link_required",
        "link_token": link_token,
        "expires_in": expires_in,
    })))
}

// --- Linking -----------------------------------------------------------------------

#[utoipa::path(
    post,
    path = "/api/v1/auth/oidc/link",
    operation_id = "link_oidc_identity",
    request_body(content = serde_json::Value, description = "OidcLinkRequest"),
    responses(
        (status = 200, description = "Identity linked", body = OidcLinkResponse),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Link challenge is bound to a different email"),
        (status = 409, description = "Identity is already linked"),
        (status = 410, description = "Link token is expired or already used"),
        (status = 422, description = "Validation error"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn link_identity(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    CurrentUser(principal): CurrentUser,
    peer: Option<Extension<axum::extract::ConnectInfo<SocketAddr>>>,
    body_bytes: Bytes,
) -> Result<Json<OidcLinkResponse>, ApiError> {
    require_human(&principal)?;
    let Some(user) = principal.human_user().cloned() else {
        return Err(ApiError::unauthorized());
    };
    let body = parse_json_body(&body_bytes)?;
    let link_token = req_string_len(&body, "link_token", 1, usize::MAX)?;
    let pool = state.require_pool()?;
    let mut tx = begin(pool).await?;
    let spent = sqlx::query(
        "UPDATE oidc_pending_links SET consumed_at = $2 \
         WHERE token_hash = $1 AND consumed_at IS NULL AND expires_at > $2",
    )
    .bind(hash_token(&link_token))
    .bind(Utc::now())
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    if spent.rows_affected() != 1 {
        let _ = tx.rollback().await;
        return Err(link_gone());
    }
    let Some(pending) = sqlx::query_as::<_, PendingLinkRow>(
        "SELECT provider_id, subject, issuer, email FROM oidc_pending_links \
         WHERE token_hash = $1",
    )
    .bind(hash_token(&link_token))
    .fetch_optional(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?
    else {
        let _ = tx.rollback().await;
        return Err(link_gone());
    };
    if normalize_account_email(&user.email) != pending.email {
        let _ = tx.rollback().await;
        return Err(ApiError::forbidden(
            "Link challenge is bound to a different email",
        ));
    }
    let Some(provider) = sqlx::query_as::<_, ProviderRow>(PROVIDER_BY_ID)
        .bind(pending.provider_id)
        .fetch_optional(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?
    else {
        let _ = tx.rollback().await;
        return Err(link_gone());
    };
    let existing: Option<i32> = sqlx::query_scalar(
        "SELECT id FROM user_oidc_identities \
         WHERE (user_id = $1 AND provider_id = $2) OR (provider_id = $2 AND subject = $3) \
         LIMIT 1",
    )
    .bind(user.id)
    .bind(provider.id)
    .bind(&pending.subject)
    .fetch_optional(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    if existing.is_some() {
        let _ = tx.rollback().await;
        return Err(ApiError::conflict("Identity is already linked"));
    }
    let membership: Option<i32> =
        sqlx::query_scalar("SELECT id FROM memberships WHERE user_id = $1 AND org_id = $2")
            .bind(user.id)
            .bind(provider.org_id)
            .fetch_optional(&mut *tx)
            .await
            .map_err(|_| ApiError::Internal)?;
    if membership.is_none() {
        let _ = tx.rollback().await;
        return Err(ApiError::conflict(
            "User is not a member of this organization",
        ));
    }
    sqlx::query(
        "INSERT INTO user_oidc_identities (user_id, provider_id, issuer, subject, email_at_link) \
         VALUES ($1, $2, $3, $4, $5)",
    )
    .bind(user.id)
    .bind(provider.id)
    .bind(&pending.issuer)
    .bind(&pending.subject)
    .bind(&pending.email)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    audit_provider(
        &mut *tx,
        &state,
        &headers,
        peer_addr(&peer),
        provider.org_id,
        "oidc.link",
        &provider,
        Some(user.id),
        None,
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(OidcLinkResponse {
        status: "linked".into(),
    }))
}

#[utoipa::path(
    delete,
    path = "/api/v1/auth/oidc/link/{provider_id}",
    operation_id = "unlink_oidc_identity",
    responses(
        (status = 204, description = "Unlinked"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Identity not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn unlink_identity(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    CurrentUser(principal): CurrentUser,
    peer: Option<Extension<axum::extract::ConnectInfo<SocketAddr>>>,
    Path(provider_id): Path<i32>,
) -> Result<StatusCode, ApiError> {
    require_human(&principal)?;
    let Some(user) = principal.human_user().cloned() else {
        return Err(ApiError::unauthorized());
    };
    let pool = state.require_pool()?;
    let mut tx = begin(pool).await?;
    let deleted =
        sqlx::query("DELETE FROM user_oidc_identities WHERE user_id = $1 AND provider_id = $2")
            .bind(user.id)
            .bind(provider_id)
            .execute(&mut *tx)
            .await
            .map_err(|_| ApiError::Internal)?;
    if deleted.rows_affected() != 1 {
        let _ = tx.rollback().await;
        return Err(ApiError::not_found("Identity not found"));
    }
    if let Some(provider) = sqlx::query_as::<_, ProviderRow>(PROVIDER_BY_ID)
        .bind(provider_id)
        .fetch_optional(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?
    {
        audit_provider(
            &mut *tx,
            &state,
            &headers,
            peer_addr(&peer),
            provider.org_id,
            "oidc.unlink",
            &provider,
            Some(user.id),
            None,
        )
        .await?;
    }
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

#[utoipa::path(
    get,
    path = "/api/v1/auth/oidc/links",
    operation_id = "list_my_oidc_links",
    responses(
        (status = 200, description = "Linked identities", body = Vec<OidcLinkRead>),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn list_my_links(
    State(state): State<Arc<AppState>>,
    CurrentUser(principal): CurrentUser,
) -> Result<Json<Vec<OidcLinkRead>>, ApiError> {
    require_human(&principal)?;
    let Some(user) = principal.human_user().cloned() else {
        return Err(ApiError::unauthorized());
    };
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, (i32, String, String, String, DateTime<Utc>)>(
        "SELECT p.id, p.slug, p.display_name, i.issuer, i.created_at \
         FROM user_oidc_identities i \
         JOIN oidc_providers p ON p.id = i.provider_id \
         WHERE i.user_id = $1 ORDER BY i.id",
    )
    .bind(user.id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(
        rows.into_iter()
            .map(
                |(provider_id, provider_slug, display_name, issuer, linked_at)| OidcLinkRead {
                    provider_id,
                    provider_slug,
                    display_name,
                    issuer,
                    linked_at,
                },
            )
            .collect(),
    ))
}
