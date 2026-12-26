//! Authentication and org-scoping extractors, ported from
//! `backend/app/api/deps.py`.
//!
//! Resolution order mirrors Python: `X-API-Key` takes precedence over a
//! `Bearer` JWT. API keys are a distinct principal (never a human user):
//! they act only on their own org, `X-Org-Slug` is ignored for them,
//! unsafe methods require the `write` scope, and the synthetic role is
//! `admin` for write-scoped keys, else `member`. Human JWTs must be
//! `type == "access"` and resolve to an existing user. Membership
//! resolution is org-scoped on every query — no lookup by primary key
//! alone.

use std::sync::Arc;

use axum::{
    body::Bytes,
    extract::{FromRef, FromRequestParts, State},
    http::{header, request::Parts, HeaderMap, Method, Uri},
};
use chrono::{DateTime, Utc};
use sqlx::FromRow;

use crate::core::security::{decode_token, hash_token};
use crate::error::ApiError;
use crate::state::AppState;

pub const ORG_SLUG_HEADER: &str = "X-Org-Slug";

/// Methods that do not mutate state; API keys with only the `read`
/// scope may use them (Python's `SAFE_METHODS`).
pub const SAFE_METHODS: &[Method] = &[Method::GET, Method::HEAD, Method::OPTIONS];

#[derive(Debug, Clone, FromRow)]
pub struct UserRow {
    pub id: i32,
    pub email: String,
    pub full_name: String,
}

#[derive(Debug, Clone, FromRow)]
pub struct ApiKeyRow {
    pub id: i32,
    pub org_id: i32,
    pub scopes_json: String,
}

#[derive(Debug, Clone, FromRow)]
pub struct OrgRow {
    pub id: i32,
    pub name: String,
    pub slug: String,
    pub plan: String,
    pub max_monitors: i32,
    pub brand_color: Option<String>,
    pub logo_url: Option<String>,
    pub announcement_banner: Option<String>,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Clone, FromRow)]
struct MembershipRow {
    pub org_id: i32,
    pub user_id: i32,
    pub role: String,
}

/// Who authenticated the request.
#[derive(Debug, Clone)]
pub enum Principal {
    Human(UserRow),
    ApiKey(ApiKeyRow),
}

impl Principal {
    pub fn is_api_key(&self) -> bool {
        matches!(self, Self::ApiKey(_))
    }

    pub fn human_user(&self) -> Option<&UserRow> {
        match self {
            Self::Human(user) => Some(user),
            Self::ApiKey(_) => None,
        }
    }
}

/// Normalized API-key scopes, mirroring `ApiKey.scopes` in
/// `models.py`: unknown values dropped, `write` implies `read`,
/// empty/corrupt values fail closed to read-only.
pub fn api_key_scopes(key: &ApiKeyRow) -> Vec<&'static str> {
    let mut granted: Vec<&'static str> = Vec::new();
    if let Ok(serde_json::Value::Array(parsed)) =
        serde_json::from_str::<serde_json::Value>(&key.scopes_json)
    {
        for item in parsed {
            if let Some(s) = item.as_str() {
                match s {
                    "read" => granted.push("read"),
                    "write" => granted.push("write"),
                    _ => {}
                }
            }
        }
    }
    if granted.contains(&"write") && !granted.contains(&"read") {
        granted.push("read");
    }
    if granted.is_empty() {
        granted.push("read");
    }
    // Canonical order: read, then write.
    let mut ordered: Vec<&'static str> = Vec::new();
    if granted.contains(&"read") {
        ordered.push("read");
    }
    if granted.contains(&"write") {
        ordered.push("write");
    }
    ordered
}

fn bearer_token(headers: &HeaderMap) -> Option<String> {
    let raw = headers.get(header::AUTHORIZATION)?.to_str().ok()?;
    let (scheme, token) = raw.split_once(' ')?;
    if scheme.eq_ignore_ascii_case("Bearer") && !token.trim().is_empty() {
        Some(token.to_string())
    } else {
        None
    }
}

async fn resolve_api_key(state: &AppState, raw_key: &str) -> Result<ApiKeyRow, ApiError> {
    let pool = state.require_pool()?;
    let key = sqlx::query_as::<_, ApiKeyRow>(
        "SELECT id, org_id, scopes_json FROM api_keys WHERE hashed_key = $1",
    )
    .bind(hash_token(raw_key))
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(ApiError::unauthorized)?;
    // Best-effort usage tracking; never block the request on it.
    let _ = sqlx::query("UPDATE api_keys SET last_used_at = now() WHERE id = $1")
        .bind(key.id)
        .execute(pool)
        .await;
    Ok(key)
}

async fn user_for_jwt(state: &AppState, token: &str) -> Result<UserRow, ApiError> {
    let Some(secret) = &state.config.secret_key else {
        return Err(ApiError::unauthorized());
    };
    let claims = decode_token(secret, token).map_err(|_| ApiError::unauthorized())?;
    if claims.kind != "access" {
        return Err(ApiError::unauthorized());
    }
    let Ok(user_id) = claims.sub.parse::<i32>() else {
        return Err(ApiError::unauthorized());
    };
    let pool = state.require_pool()?;
    sqlx::query_as::<_, UserRow>("SELECT id, email, full_name FROM users WHERE id = $1")
        .bind(user_id)
        .fetch_optional(pool)
        .await
        .map_err(|_| ApiError::Internal)?
        .ok_or_else(ApiError::unauthorized)
}

async fn resolve_principal(state: &AppState, headers: &HeaderMap) -> Result<Principal, ApiError> {
    if let Some(raw_key) = headers
        .get("X-API-Key")
        .and_then(|v| v.to_str().ok())
        .filter(|v| !v.is_empty())
    {
        return Ok(Principal::ApiKey(resolve_api_key(state, raw_key).await?));
    }
    match bearer_token(headers) {
        Some(token) => Ok(Principal::Human(user_for_jwt(state, &token).await?)),
        None => Err(ApiError::unauthorized()),
    }
}

/// Extractor resolving the current principal (API key or human JWT).
#[derive(Debug, Clone)]
pub struct CurrentUser(pub Principal);

impl<S> FromRequestParts<S> for CurrentUser
where
    S: Send + Sync,
    Arc<AppState>: FromRef<S>,
{
    type Rejection = ApiError;

    async fn from_request_parts(parts: &mut Parts, state: &S) -> Result<Self, Self::Rejection> {
        let State(state) = State::<Arc<AppState>>::from_request_parts(parts, state)
            .await
            .map_err(|_| ApiError::Internal)?;
        let principal = resolve_principal(&state, &parts.headers).await?;
        Ok(Self(principal))
    }
}

/// The caller's org context, resolved from the principal plus, for
/// humans, the optional `X-Org-Slug` header.
#[derive(Debug, Clone)]
pub struct MembershipInfo {
    pub org_id: i32,
    pub role: String,
    pub user_id: Option<i32>,
}

/// Extractor resolving the current org membership. API-key callers get
/// a synthetic membership on their own org; humans get their first
/// membership (by id) or the one selected by `X-Org-Slug`.
#[derive(Debug, Clone)]
pub struct CurrentMembership {
    pub principal: Principal,
    pub membership: MembershipInfo,
}

impl<S> FromRequestParts<S> for CurrentMembership
where
    S: Send + Sync,
    Arc<AppState>: FromRef<S>,
{
    type Rejection = ApiError;

    async fn from_request_parts(parts: &mut Parts, state: &S) -> Result<Self, Self::Rejection> {
        let State(state) = State::<Arc<AppState>>::from_request_parts(parts, state)
            .await
            .map_err(|_| ApiError::Internal)?;
        let method = parts.method.clone();
        let principal = resolve_principal(&state, &parts.headers).await?;

        let membership = match &principal {
            Principal::ApiKey(key) => {
                let scopes = api_key_scopes(key);
                if !SAFE_METHODS.contains(&method) && !scopes.contains(&"write") {
                    return Err(ApiError::forbidden(
                        "This API key is read-only; the 'write' scope is required for mutations",
                    ));
                }
                MembershipInfo {
                    org_id: key.org_id,
                    role: if scopes.contains(&"write") {
                        "admin".to_string()
                    } else {
                        "member".to_string()
                    },
                    user_id: None,
                }
            }
            Principal::Human(user) => {
                let pool = state.require_pool()?;
                let slug = parts
                    .headers
                    .get(ORG_SLUG_HEADER)
                    .and_then(|v| v.to_str().ok())
                    .map(str::trim)
                    .unwrap_or_default()
                    .to_string();
                if !slug.is_empty() {
                    let row = sqlx::query_as::<_, MembershipRow>(
                        "SELECT m.org_id, m.user_id, m.role \
                         FROM memberships m \
                         JOIN organizations o ON o.id = m.org_id \
                         WHERE m.user_id = $1 AND o.slug = $2",
                    )
                    .bind(user.id)
                    .bind(&slug)
                    .fetch_optional(pool)
                    .await
                    .map_err(|_| ApiError::Internal)?;
                    match row {
                        Some(row) => MembershipInfo {
                            org_id: row.org_id,
                            role: row.role,
                            user_id: Some(row.user_id),
                        },
                        // Same response for unknown and non-member
                        // slugs: no oracle for which orgs exist.
                        None => {
                            return Err(ApiError::forbidden(format!(
                                "You are not a member of organization '{slug}'"
                            )));
                        }
                    }
                } else {
                    let row = sqlx::query_as::<_, MembershipRow>(
                        "SELECT org_id, user_id, role FROM memberships \
                         WHERE user_id = $1 ORDER BY id LIMIT 1",
                    )
                    .bind(user.id)
                    .fetch_optional(pool)
                    .await
                    .map_err(|_| ApiError::Internal)?
                    .ok_or_else(|| ApiError::bad_request("User has no organization membership"))?;
                    MembershipInfo {
                        org_id: row.org_id,
                        role: row.role,
                        user_id: Some(row.user_id),
                    }
                }
            }
        };
        Ok(Self {
            principal,
            membership,
        })
    }
}

/// Reject API-key principals (403), mirroring `require_human_principal`.
pub fn require_human(principal: &Principal) -> Result<(), ApiError> {
    if principal.is_api_key() {
        return Err(ApiError::forbidden(
            "API keys cannot access this endpoint; a signed-in user is required",
        ));
    }
    Ok(())
}

/// Allow only members whose role is in `roles`, mirroring
/// `require_role` (403 `Requires role: ...`).
pub fn require_role(membership: &MembershipInfo, roles: &[&str]) -> Result<(), ApiError> {
    if roles.contains(&membership.role.as_str()) {
        Ok(())
    } else {
        Err(ApiError::forbidden(format!(
            "Requires role: {}",
            roles.join(", ")
        )))
    }
}

/// A `probe_agents` row, as resolved by agent authentication.
#[derive(Debug, Clone, FromRow)]
pub struct ProbeAgentRow {
    pub id: i32,
    pub org_id: i32,
    pub name: String,
    pub token_prefix: String,
    pub hashed_token: String,
    pub auth_mode: String,
    pub key_id: Option<String>,
    pub signing_secret_encrypted: Option<String>,
    pub signing_secret_prefix: Option<String>,
    pub previous_key_id: Option<String>,
    pub previous_signing_secret_encrypted: Option<String>,
    pub previous_key_expires_at: Option<DateTime<Utc>>,
    pub enrollment_token_hash: Option<String>,
    pub enrollment_expires_at: Option<DateTime<Utc>>,
    pub enrollment_used_at: Option<DateTime<Utc>>,
    pub is_active: bool,
    pub last_seen_at: Option<DateTime<Utc>>,
    pub created_by_user_id: Option<i32>,
    pub created_at: DateTime<Utc>,
}

pub const PROBE_AGENT_COLUMNS: &str = "id, org_id, name, token_prefix, hashed_token, \
    auth_mode, key_id, signing_secret_encrypted, signing_secret_prefix, previous_key_id, \
    previous_signing_secret_encrypted, previous_key_expires_at, enrollment_token_hash, \
    enrollment_expires_at, enrollment_used_at, is_active, last_seen_at, \
    created_by_user_id, created_at";

impl ProbeAgentRow {
    /// `is_online` mirrors the Python model property: active and seen
    /// within the last 120 seconds.
    pub fn is_online(&self) -> bool {
        self.is_active
            && self
                .last_seen_at
                .is_some_and(|seen| (Utc::now() - seen).num_seconds().abs() <= 120)
    }
}

/// Signing headers for signed probe agents. Any one present selects
/// the signed path — an incomplete signing header set is a 401, never
/// a fall-back (Python `_SIGNING_HEADERS`).
const SIGNING_HEADERS: [&str; 5] = [
    "x-agent-id",
    "x-agent-key-id",
    "x-agent-timestamp",
    "x-agent-nonce",
    "x-agent-signature",
];

const MIN_NONCE_LENGTH: usize = 22;

fn signing_header<'a>(headers: &'a HeaderMap, name: &str) -> Option<&'a str> {
    headers
        .get(name)
        .and_then(|value| value.to_str().ok())
        .filter(|value| !value.is_empty())
}

async fn stamp_agent_last_seen(pool: &sqlx::PgPool, agent_id: i32) {
    // Best-effort: never block the request on a presence stamp.
    let _ = sqlx::query("UPDATE probe_agents SET last_seen_at = now() WHERE id = $1")
        .bind(agent_id)
        .execute(pool)
        .await;
}

async fn verify_signed_agent(
    state: &AppState,
    headers: &HeaderMap,
    method: &Method,
    uri: &Uri,
    body: &Bytes,
) -> Result<ProbeAgentRow, ApiError> {
    // Verification order mirrors Python: parse headers, resolve a
    // signed+active agent, select the secret by key id, check the
    // timestamp window, verify the signature, and only *then* record
    // the nonce (so an attacker without the secret cannot burn
    // nonces). Replay -> 409; every other failure -> 401.
    let agent_id_header =
        signing_header(headers, "x-agent-id").ok_or_else(ApiError::unauthorized)?;
    let key_id = signing_header(headers, "x-agent-key-id").ok_or_else(ApiError::unauthorized)?;
    let timestamp_header =
        signing_header(headers, "x-agent-timestamp").ok_or_else(ApiError::unauthorized)?;
    let nonce = signing_header(headers, "x-agent-nonce").ok_or_else(ApiError::unauthorized)?;
    let signature =
        signing_header(headers, "x-agent-signature").ok_or_else(ApiError::unauthorized)?;
    let agent_id = agent_id_header
        .parse::<i32>()
        .map_err(|_| ApiError::unauthorized())?;
    let timestamp = timestamp_header
        .parse::<i64>()
        .map_err(|_| ApiError::unauthorized())?;
    if agent_id <= 0 || nonce.chars().count() < MIN_NONCE_LENGTH {
        return Err(ApiError::unauthorized());
    }
    let pool = state.require_pool()?;
    let agent = sqlx::query_as::<_, ProbeAgentRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {PROBE_AGENT_COLUMNS} FROM probe_agents WHERE id = $1"
    )))
    .bind(agent_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(ApiError::unauthorized)?;
    if !agent.is_active || agent.auth_mode != "signed" {
        return Err(ApiError::unauthorized());
    }
    let now = Utc::now();
    let ciphertext: Option<String> = if Some(key_id) == agent.key_id.as_deref() {
        agent.signing_secret_encrypted.clone()
    } else if Some(key_id) == agent.previous_key_id.as_deref()
        && agent.previous_key_id.is_some()
        && agent.previous_signing_secret_encrypted.is_some()
        && agent
            .previous_key_expires_at
            .is_some_and(|expires_at| now < expires_at)
    {
        agent.previous_signing_secret_encrypted.clone()
    } else {
        None
    };
    let Some(ciphertext) = ciphertext.filter(|value| !value.is_empty()) else {
        return Err(ApiError::unauthorized());
    };
    let secret = crate::core::agent_signing::decrypt_signing_secret(&state.config, &ciphertext)
        .map_err(|_| ApiError::unauthorized())?;
    let skew = state.config.probe_agent_signature_max_skew_seconds;
    if (now.timestamp() - timestamp).unsigned_abs() as i64 > skew {
        return Err(ApiError::unauthorized());
    }
    let target = match uri.query() {
        Some(query) => format!("{}?{query}", uri.path()),
        None => uri.path().to_string(),
    };
    let canonical = crate::core::agent_signing::canonical_request_string(
        method.as_str(),
        &target,
        timestamp_header,
        nonce,
        body,
    );
    if !crate::core::agent_signing::verify_request_signature(&secret, &canonical, signature) {
        return Err(ApiError::unauthorized());
    }
    // Only after the signature verifies: record the nonce and commit
    // so replay protection survives even if the handler later rejects
    // (404/422/409 ingest outcomes); the unique constraint is the
    // race-safe guard.
    let expires_at = DateTime::from_timestamp(timestamp + skew + 60, 0).unwrap_or_else(Utc::now);
    let mut tx = pool.begin().await.map_err(|_| ApiError::Internal)?;
    sqlx::query("DELETE FROM probe_agent_nonces WHERE agent_id = $1 AND expires_at < $2")
        .bind(agent.id)
        .bind(now)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    let insert = sqlx::query(
        "INSERT INTO probe_agent_nonces (agent_id, nonce_hash, expires_at) VALUES ($1, $2, $3)",
    )
    .bind(agent.id)
    .bind(crate::core::agent_signing::hash_nonce(nonce))
    .bind(expires_at)
    .execute(&mut *tx)
    .await;
    if let Err(err) = insert {
        let _ = tx.rollback().await;
        if matches!(err, sqlx::Error::Database(db_err) if db_err.is_unique_violation()) {
            return Err(ApiError::conflict(
                "Duplicate nonce: this signed request was already received",
            ));
        }
        return Err(ApiError::Internal);
    }
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    stamp_agent_last_seen(pool, agent.id).await;
    Ok(agent)
}

/// Resolve an agent credential to its probe agent (Python
/// `get_current_probe_agent`). Signed requests (any `X-Agent-*`
/// signing header) verify via HMAC over the raw request; incomplete
/// signing headers are a 401, never a fall-back. Otherwise the legacy
/// `X-Agent-Token` SHA-256 hash lookup applies — a signed agent's
/// vestigial token is rejected (401).
///
/// Handler-called (not an extractor) because signed verification needs
/// the raw body bytes, which `FromRequestParts` cannot see.
pub async fn authenticate_probe_agent(
    state: &AppState,
    headers: &HeaderMap,
    method: &Method,
    uri: &Uri,
    body: &Bytes,
) -> Result<ProbeAgentRow, ApiError> {
    // Presence (even empty) selects the signed path — Python checks
    // `request.headers.get(name)`, so an empty signing header is an
    // incomplete signed request (401), never a legacy fall-back.
    if SIGNING_HEADERS
        .iter()
        .any(|name| headers.get(*name).is_some())
    {
        return verify_signed_agent(state, headers, method, uri, body).await;
    }
    let Some(token) = signing_header(headers, "X-Agent-Token") else {
        return Err(ApiError::unauthorized());
    };
    let pool = state.require_pool()?;
    let agent = sqlx::query_as::<_, ProbeAgentRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {PROBE_AGENT_COLUMNS} FROM probe_agents WHERE hashed_token = $1"
    )))
    .bind(hash_token(token))
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(ApiError::unauthorized)?;
    if !agent.is_active || agent.auth_mode == "signed" {
        return Err(ApiError::unauthorized());
    }
    stamp_agent_last_seen(pool, agent.id).await;
    Ok(agent)
}

/// Fetch an organization by id, 404 `Organization not found` on a miss
/// (mirrors `get_current_org`).
pub async fn fetch_org(state: &AppState, org_id: i32) -> Result<OrgRow, ApiError> {
    let pool = state.require_pool()?;
    sqlx::query_as::<_, OrgRow>(
        "SELECT id, name, slug, plan, max_monitors, brand_color, logo_url, \
         announcement_banner, created_at FROM organizations WHERE id = $1",
    )
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Organization not found"))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn key_with_scopes(scopes_json: &str) -> ApiKeyRow {
        ApiKeyRow {
            id: 1,
            org_id: 7,
            scopes_json: scopes_json.to_string(),
        }
    }

    #[test]
    fn scopes_normalization_matches_python() {
        assert_eq!(
            api_key_scopes(&key_with_scopes(r#"["read"]"#)),
            vec!["read"]
        );
        assert_eq!(
            api_key_scopes(&key_with_scopes(r#"["write"]"#)),
            vec!["read", "write"]
        );
        assert_eq!(
            api_key_scopes(&key_with_scopes(r#"["write","read"]"#)),
            vec!["read", "write"]
        );
        assert_eq!(
            api_key_scopes(&key_with_scopes(r#"["bogus"]"#)),
            vec!["read"]
        );
        assert_eq!(api_key_scopes(&key_with_scopes("[]")), vec!["read"]);
        assert_eq!(api_key_scopes(&key_with_scopes("not json")), vec!["read"]);
    }

    #[test]
    fn bearer_parsing() {
        let mut headers = HeaderMap::new();
        assert!(bearer_token(&headers).is_none());
        headers.insert(header::AUTHORIZATION, "Bearer abc123".parse().unwrap());
        assert_eq!(bearer_token(&headers).as_deref(), Some("abc123"));
        headers.insert(header::AUTHORIZATION, "bearer abc123".parse().unwrap());
        assert_eq!(bearer_token(&headers).as_deref(), Some("abc123"));
        headers.insert(header::AUTHORIZATION, "Basic abc123".parse().unwrap());
        assert!(bearer_token(&headers).is_none());
        headers.insert(header::AUTHORIZATION, "Bearer ".parse().unwrap());
        assert!(bearer_token(&headers).is_none());
    }

    #[test]
    fn require_human_and_role() {
        let human = Principal::Human(UserRow {
            id: 1,
            email: "a@example.com".into(),
            full_name: String::new(),
        });
        assert!(require_human(&human).is_ok());
        let key = Principal::ApiKey(key_with_scopes(r#"["write"]"#));
        assert!(require_human(&key).is_err());
        let membership = MembershipInfo {
            org_id: 7,
            role: "member".into(),
            user_id: Some(1),
        };
        assert!(require_role(&membership, &["owner", "admin"]).is_err());
        assert!(require_role(&membership, &["member"]).is_ok());
    }
}
