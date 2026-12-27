//! Per-org AI settings (M1, AI platform core).
//!
//! One row per org in `ai_settings`: feature toggles, model / base URL
//! overrides, the autonomy level (D2: `low_risk_auto` default; enforcement
//! lands in M3), and a BYOK LLM key.
//!
//! Security invariants:
//! - Every query is scoped by the authenticated membership's `org_id`
//!   (no IDOR); reads work for any membership, writes require a human
//!   owner/admin.
//! - BYOK keys are hashed at rest (`core::security::hash_token`, SHA-256
//!   hex) and are never returned by any endpoint — GET/PATCH responses
//!   carry only `has_byok_key`. A masked placeholder round-tripped in a
//!   PATCH never clobbers the stored hash.
//! - `base_url` is validated with the SSRF guard at save time; LLM calls
//!   themselves always go through the SSRF-pinned fetch path in
//!   `core::llm` (M1 stores settings; BYOK dispatch is deferred).
//! - Audit metadata never contains secrets.

use std::net::SocketAddr;
use std::sync::Arc;

use axum::{
    body::Bytes,
    extract::{ConnectInfo, State},
    http::HeaderMap,
    Json,
};
use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use sqlx::FromRow;
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::deps::{require_human, require_role, CurrentMembership};
use crate::api::validation::{
    as_object, field_present, opt_bool, opt_enum, opt_string_len, parse_json_body,
    reject_explicit_nulls, validation_error,
};
use crate::core::security::hash_token;
use crate::core::ssrf::{validate_http_url, SystemResolver};
use crate::error::ApiError;
use crate::state::AppState;

pub const DEFAULT_AI_MODEL: &str = "gpt-4o-mini";
pub const DEFAULT_AUTONOMY: &str = "low_risk_auto";
/// Autonomy levels accepted by the API. `full_auto` is refused until a
/// later milestone (Phase 1 is M0–M4 only, decision D6).
pub const AUTONOMY_LEVELS: [&str; 2] = ["always_approve", "low_risk_auto"];
/// Masked placeholders a UI may round-trip for a stored BYOK key; PATCH
/// must never treat these as a new key.
const MASKED_KEY_PLACEHOLDERS: [&str; 3] = ["********", "••••••••", ""];

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct AiSettingsRead {
    pub org_id: i32,
    pub enabled: bool,
    pub ai_first_ui: bool,
    pub model: String,
    pub base_url: Option<String>,
    pub has_byok_key: bool,
    /// Whether any LLM credential exists for this org: platform key
    /// (`AGENT_LLM_*`) or a stored BYOK key.
    pub configured: bool,
    pub platform_configured: bool,
    /// Global operator kill switch (`AI_FIRST_UI_ENABLED`).
    pub ai_first_ui_global: bool,
    pub autonomy: String,
    pub created_at: Option<DateTime<Utc>>,
    pub updated_at: Option<DateTime<Utc>>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct AiByokStatus {
    pub has_byok_key: bool,
    /// Whether the key was just set by this request.
    pub byok_set: bool,
}

#[derive(Debug, Clone, FromRow)]
struct AiSettingsRow {
    org_id: i32,
    enabled: bool,
    ai_first_ui: bool,
    model: String,
    base_url: Option<String>,
    api_key_hash: Option<String>,
    autonomy: String,
    created_at: DateTime<Utc>,
    updated_at: DateTime<Utc>,
}

fn loc(field: &str) -> Vec<Value> {
    vec![json!("body"), json!(field)]
}

fn to_read(state: &AppState, row: Option<AiSettingsRow>) -> AiSettingsRead {
    let platform_configured = state.config.agent_llm_configured();
    match row {
        Some(row) => {
            let has_byok_key = row.api_key_hash.is_some_and(|h| !h.trim().is_empty());
            AiSettingsRead {
                org_id: row.org_id,
                enabled: row.enabled,
                ai_first_ui: row.ai_first_ui,
                model: row.model,
                base_url: row.base_url,
                has_byok_key,
                configured: state.config.agent_llm_configured_for_org(has_byok_key),
                platform_configured,
                ai_first_ui_global: state.config.ai_first_ui_enabled,
                autonomy: row.autonomy,
                created_at: Some(row.created_at),
                updated_at: Some(row.updated_at),
            }
        }
        None => AiSettingsRead {
            org_id: 0, // replaced by caller
            enabled: false,
            ai_first_ui: false,
            model: DEFAULT_AI_MODEL.to_string(),
            base_url: None,
            has_byok_key: false,
            configured: platform_configured,
            platform_configured,
            ai_first_ui_global: state.config.ai_first_ui_enabled,
            autonomy: DEFAULT_AUTONOMY.to_string(),
            created_at: None,
            updated_at: None,
        },
    }
}

async fn fetch_settings(
    pool: &sqlx::PgPool,
    org_id: i32,
) -> Result<Option<AiSettingsRow>, ApiError> {
    sqlx::query_as::<_, AiSettingsRow>(
        "SELECT org_id, enabled, ai_first_ui, model, base_url, api_key_hash, autonomy, \
         created_at, updated_at FROM ai_settings WHERE org_id = $1",
    )
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)
}

fn require_admin(
    principal: &crate::api::deps::Principal,
    membership: &crate::api::deps::MembershipInfo,
) -> Result<(), ApiError> {
    require_human(principal)?;
    require_role(membership, &["owner", "admin"])
}

#[utoipa::path(
    get,
    path = "/api/v1/ai-settings",
    operation_id = "get_ai_settings",
    responses(
        (status = 200, description = "AI settings for the current org", body = AiSettingsRead),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn get_ai_settings(
    State(state): State<Arc<AppState>>,
    CurrentMembership { membership, .. }: CurrentMembership,
) -> Result<Json<AiSettingsRead>, ApiError> {
    let pool = state.require_pool()?;
    let mut read = to_read(&state, fetch_settings(pool, membership.org_id).await?);
    read.org_id = membership.org_id;
    Ok(Json(read))
}

#[utoipa::path(
    patch,
    path = "/api/v1/ai-settings",
    operation_id = "update_ai_settings",
    request_body(content = Value, description = "Partial AI settings update"),
    responses(
        (status = 200, description = "Updated AI settings", body = AiSettingsRead),
        (status = 403, description = "Requires human owner/admin"),
        (status = 422, description = "Validation error"),
    ),
    security(("bearer_auth" = [])),
)]
pub async fn update_ai_settings(
    State(state): State<Arc<AppState>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    headers: HeaderMap,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    bytes: Bytes,
) -> Result<Json<AiSettingsRead>, ApiError> {
    require_admin(&principal, &membership)?;
    let pool = state.require_pool()?;
    let body = parse_json_body(&bytes)?;
    as_object(&body)?;
    reject_explicit_nulls(
        &body,
        &["enabled", "ai_first_ui", "model", "base_url", "autonomy"],
    )?;
    let enabled = opt_bool(&body, "enabled")?;
    let ai_first_ui = opt_bool(&body, "ai_first_ui")?;
    let model = opt_string_len(&body, "model", None, Some(128))?;
    let base_url = opt_string_len(&body, "base_url", None, Some(2048))?;
    let autonomy = opt_enum(&body, "autonomy", &AUTONOMY_LEVELS)?;
    if let Some(Value::String(v)) = body.get("api_key") {
        if !MASKED_KEY_PLACEHOLDERS.contains(&v.as_str()) && v.len() > 1024 {
            return Err(validation_error(
                loc("api_key"),
                "api_key must be at most 1024 characters",
                "value_error",
            ));
        }
    } else if field_present(&body, "api_key") {
        return Err(validation_error(
            loc("api_key"),
            "api_key must be a string",
            "type_error",
        ));
    }
    // Save-time SSRF guard on the operator-supplied base URL. An empty
    // string clears the override; DNS failure is fail-open here (the
    // pinned fetch at call time is authoritative), matching monitors.
    if let Some(url) = base_url.as_deref() {
        if !url.trim().is_empty() {
            validate_http_url(&state.config.ssrf, &SystemResolver, url).map_err(|e| {
                validation_error(
                    loc("base_url"),
                    &format!("base_url rejected: {e}"),
                    "value_error",
                )
            })?;
        }
    }

    let org_id = membership.org_id;
    let existing = fetch_settings(pool, org_id).await?;
    let current = existing.clone().unwrap_or(AiSettingsRow {
        org_id,
        enabled: false,
        ai_first_ui: false,
        model: DEFAULT_AI_MODEL.to_string(),
        base_url: None,
        api_key_hash: None,
        autonomy: DEFAULT_AUTONOMY.to_string(),
        created_at: Utc::now(),
        updated_at: Utc::now(),
    });
    let new_enabled = enabled.unwrap_or(current.enabled);
    let new_ai_first_ui = ai_first_ui.unwrap_or(current.ai_first_ui);
    let new_model = model.unwrap_or(current.model);
    let new_base_url = match base_url {
        Some(v) if v.trim().is_empty() => None,
        Some(v) => Some(v),
        None => current.base_url.clone(),
    };
    let new_autonomy = autonomy.unwrap_or(current.autonomy);
    // Masked placeholders, empty, and whitespace-only values never clobber
    // a stored hash (same rule as the dedicated POST /byok path).
    let new_hash = match body.get("api_key").and_then(Value::as_str) {
        Some(v) if !MASKED_KEY_PLACEHOLDERS.contains(&v) && !v.trim().is_empty() => {
            Some(hash_token(v))
        }
        _ => current.api_key_hash.clone(),
    };

    let mut tx = begin(pool).await?;
    sqlx::query(
        "INSERT INTO ai_settings \
         (org_id, enabled, ai_first_ui, model, base_url, api_key_hash, autonomy, created_at, updated_at) \
         VALUES ($1, $2, $3, $4, $5, $6, $7, now(), now()) \
         ON CONFLICT (org_id) DO UPDATE SET \
           enabled = EXCLUDED.enabled, ai_first_ui = EXCLUDED.ai_first_ui, \
           model = EXCLUDED.model, base_url = EXCLUDED.base_url, \
           api_key_hash = EXCLUDED.api_key_hash, autonomy = EXCLUDED.autonomy, \
           updated_at = now()",
    )
    .bind(org_id)
    .bind(new_enabled)
    .bind(new_ai_first_ui)
    .bind(&new_model)
    .bind(&new_base_url)
    .bind(&new_hash)
    .bind(&new_autonomy)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    // Audit metadata: flags only — never the key, model URL secrets, etc.
    let _ = record_audit(
        &mut *tx,
        org_id,
        "ai_settings.update",
        "ai_settings",
        Some(&org_id.to_string()),
        actor_id(&principal),
        Some(&json!({
            "enabled": new_enabled,
            "ai_first_ui": new_ai_first_ui,
            "model": new_model,
            "autonomy": new_autonomy,
            "has_byok_key": new_hash.is_some(),
            "base_url_set": new_base_url.is_some(),
        })),
        request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts).as_deref(),
    )
    .await;
    tx.commit().await.map_err(|_| ApiError::Internal)?;

    let mut read = to_read(&state, fetch_settings(pool, org_id).await?);
    read.org_id = org_id;
    Ok(Json(read))
}

#[utoipa::path(
    post,
    path = "/api/v1/ai-settings/byok",
    operation_id = "set_ai_byok_key",
    request_body(content = Value, description = "BYOK API key (stored hash-only, never returned again)"),
    responses(
        (status = 200, description = "BYOK key stored", body = AiByokStatus),
        (status = 403, description = "Requires human owner/admin"),
        (status = 422, description = "Validation error"),
    ),
    security(("bearer_auth" = [])),
)]
pub async fn set_ai_byok_key(
    State(state): State<Arc<AppState>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    headers: HeaderMap,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    bytes: Bytes,
) -> Result<Json<AiByokStatus>, ApiError> {
    require_admin(&principal, &membership)?;
    let pool = state.require_pool()?;
    let body = parse_json_body(&bytes)?;
    as_object(&body)?;
    let key = match body.get("api_key") {
        Some(Value::String(v)) if !v.trim().is_empty() && v.len() <= 1024 => v.clone(),
        Some(Value::String(_)) => {
            return Err(validation_error(
                loc("api_key"),
                "api_key must not be empty",
                "value_error",
            ))
        }
        _ => {
            return Err(validation_error(
                loc("api_key"),
                "api_key is required",
                "missing",
            ))
        }
    };
    let org_id = membership.org_id;
    let hash = hash_token(&key);
    let mut tx = begin(pool).await?;
    sqlx::query(
        "INSERT INTO ai_settings \
         (org_id, enabled, ai_first_ui, model, base_url, api_key_hash, autonomy, created_at, updated_at) \
         VALUES ($1, false, false, $2, NULL, $3, $4, now(), now()) \
         ON CONFLICT (org_id) DO UPDATE SET api_key_hash = EXCLUDED.api_key_hash, updated_at = now()",
    )
    .bind(org_id)
    .bind(DEFAULT_AI_MODEL)
    .bind(&hash)
    .bind(DEFAULT_AUTONOMY)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    let _ = record_audit(
        &mut *tx,
        org_id,
        "ai_settings.byok_set",
        "ai_settings",
        Some(&org_id.to_string()),
        actor_id(&principal),
        Some(&json!({ "has_byok_key": true })),
        request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts).as_deref(),
    )
    .await;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(AiByokStatus {
        has_byok_key: true,
        byok_set: true,
    }))
}

#[utoipa::path(
    delete,
    path = "/api/v1/ai-settings/byok",
    operation_id = "clear_ai_byok_key",
    responses(
        (status = 200, description = "BYOK key cleared", body = AiByokStatus),
        (status = 403, description = "Requires human owner/admin"),
    ),
    security(("bearer_auth" = [])),
)]
pub async fn clear_ai_byok_key(
    State(state): State<Arc<AppState>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    headers: HeaderMap,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
) -> Result<Json<AiByokStatus>, ApiError> {
    require_admin(&principal, &membership)?;
    let pool = state.require_pool()?;
    let org_id = membership.org_id;
    let mut tx = begin(pool).await?;
    sqlx::query("UPDATE ai_settings SET api_key_hash = NULL, updated_at = now() WHERE org_id = $1")
        .bind(org_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    let _ = record_audit(
        &mut *tx,
        org_id,
        "ai_settings.byok_clear",
        "ai_settings",
        Some(&org_id.to_string()),
        actor_id(&principal),
        Some(&json!({ "has_byok_key": false })),
        request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts).as_deref(),
    )
    .await;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(AiByokStatus {
        has_byok_key: false,
        byok_set: false,
    }))
}
