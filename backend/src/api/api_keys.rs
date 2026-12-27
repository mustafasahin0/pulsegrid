//! API-key CRUD, ported from `backend/app/api/v1/api_keys.py`.
//!
//! Keys are org-scoped and authenticate via `X-API-Key`; only the
//! SHA-256 hash is stored and the raw `pg_live_...` key is returned
//! exactly once, in the creation response. The whole surface is
//! human-only (issue #64): a key must never mint, list, or revoke
//! keys. Stored `scopes_json` is defensively normalized on read
//! (unknown values dropped, `write` implies `read`, corrupt/empty
//! fails closed to read-only), mirroring the `ApiKey.scopes`
//! property; creation rejects unknown scopes and empty lists with
//! 422 instead of silently minting broader/narrower privileges.

use std::net::SocketAddr;
use std::sync::Arc;

use axum::{
    body::Bytes,
    extract::{ConnectInfo, Extension, Path, State},
    http::{HeaderMap, StatusCode},
    Json,
};
use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use sqlx::FromRow;
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::deps::{api_key_scopes, require_human, require_role, ApiKeyRow, CurrentMembership};
use crate::api::validation::{field_present, parse_json_body, req_string, validation_error};
use crate::core::security::{generate_api_key, hash_token};
use crate::error::ApiError;
use crate::state::AppState;

const API_KEY_SCOPES: [&str; 2] = ["read", "write"];

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct ApiKeyRead {
    pub id: i32,
    pub org_id: i32,
    pub name: String,
    pub key_prefix: String,
    pub scopes: Vec<String>,
    pub last_used_at: Option<DateTime<Utc>>,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct ApiKeyCreated {
    #[serde(flatten)]
    pub read: ApiKeyRead,
    /// Raw key — shown exactly once, on creation only.
    pub key: String,
}

#[derive(Debug, FromRow)]
struct ApiKeyFullRow {
    id: i32,
    org_id: i32,
    name: String,
    key_prefix: String,
    scopes_json: String,
    last_used_at: Option<DateTime<Utc>>,
    created_at: DateTime<Utc>,
}

#[derive(Debug, FromRow)]
struct NewKeyRow {
    id: i32,
    created_at: DateTime<Utc>,
}

fn to_read(row: ApiKeyFullRow) -> ApiKeyRead {
    ApiKeyRead {
        id: row.id,
        org_id: row.org_id,
        name: row.name,
        key_prefix: row.key_prefix,
        scopes: api_key_scopes(&ApiKeyRow {
            id: row.id,
            org_id: row.org_id,
            scopes_json: row.scopes_json,
        })
        .iter()
        .map(|s| (*s).to_string())
        .collect(),
        last_used_at: row.last_used_at,
        created_at: row.created_at,
    }
}

fn loc(field: &str) -> Vec<Value> {
    vec![json!("body"), json!(field)]
}

#[utoipa::path(
    get,
    path = "/api/v1/api-keys",
    operation_id = "list_api_keys",
    responses(
        (status = 200, description = "API keys for the current org", body = Vec<ApiKeyRead>),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "API-key principal"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn list_api_keys(
    State(state): State<Arc<AppState>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
) -> Result<Json<Vec<ApiKeyRead>>, ApiError> {
    require_human(&principal)?;
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, ApiKeyFullRow>(
        "SELECT id, org_id, name, key_prefix, scopes_json, last_used_at, created_at \
         FROM api_keys WHERE org_id = $1 ORDER BY id",
    )
    .bind(membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(rows.into_iter().map(to_read).collect()))
}

fn normalize_scopes(input: &[String]) -> Vec<String> {
    let mut granted: Vec<&str> = Vec::new();
    for scope in input {
        if API_KEY_SCOPES.contains(&scope.as_str()) && !granted.contains(&scope.as_str()) {
            granted.push(scope.as_str());
        }
    }
    if granted.contains(&"write") && !granted.contains(&"read") {
        granted.push("read");
    }
    if granted.is_empty() {
        granted.push("read");
    }
    API_KEY_SCOPES
        .iter()
        .filter(|s| granted.contains(s))
        .map(|s| (*s).to_string())
        .collect()
}

fn parse_scopes(body: &Value) -> Result<Option<Vec<String>>, ApiError> {
    if !field_present(body, "scopes") {
        return Ok(None);
    }
    let Some(raw) = body.as_object().and_then(|obj| obj.get("scopes")) else {
        return Err(validation_error(loc("scopes"), "Field required", "missing"));
    };
    if raw.is_null() {
        return Ok(None);
    }
    let Some(items) = raw.as_array() else {
        return Err(validation_error(
            loc("scopes"),
            "Input should be a valid list",
            "list_type",
        ));
    };
    if items.is_empty() {
        return Err(validation_error(
            loc("scopes"),
            "List should have at least 1 item after validation",
            "too_short",
        ));
    }
    let mut scopes = Vec::with_capacity(items.len());
    for item in items {
        let Some(scope) = item.as_str() else {
            return Err(validation_error(
                loc("scopes"),
                "Input should be a valid string",
                "string_type",
            ));
        };
        if !API_KEY_SCOPES.contains(&scope) {
            return Err(validation_error(
                loc("scopes"),
                &format!("Input should be 'read' or 'write', got '{scope}'"),
                "enum",
            ));
        }
        scopes.push(scope.to_string());
    }
    Ok(Some(normalize_scopes(&scopes)))
}

#[utoipa::path(
    post,
    path = "/api/v1/api-keys",
    operation_id = "create_api_key",
    request_body(content = serde_json::Value, description = "ApiKeyCreateRequest"),
    responses(
        (status = 201, description = "Created API key (raw key shown once)", body = ApiKeyCreated),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires role: owner, admin, or API-key principal"),
        (status = 422, description = "Validation error"),
    ),
)]
pub async fn create_api_key(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    peer: Option<Extension<ConnectInfo<SocketAddr>>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    body_bytes: Bytes,
) -> Result<(StatusCode, Json<ApiKeyCreated>), ApiError> {
    require_role(&membership, &["owner", "admin"])?;
    require_human(&principal)?;
    let body = parse_json_body(&body_bytes)?;
    let raw_name = req_string(&body, "name")?;
    if raw_name.is_empty() {
        return Err(validation_error(
            loc("name"),
            "String should have at least 1 character",
            "string_too_short",
        ));
    }
    if raw_name.chars().count() > 120 {
        return Err(validation_error(
            loc("name"),
            "String should have at most 120 characters",
            "string_too_long",
        ));
    }
    let scopes = parse_scopes(&body)?.unwrap_or_else(|| vec!["read".to_string()]);
    let raw_key = generate_api_key();
    let key_prefix: String = raw_key.chars().take(16).collect();
    let pool = state.require_pool()?;
    let mut tx = begin(pool).await?;
    let created = sqlx::query_as::<_, NewKeyRow>(
        "INSERT INTO api_keys (org_id, name, key_prefix, hashed_key, scopes_json) \
         VALUES ($1, $2, $3, $4, $5) RETURNING id, created_at",
    )
    .bind(membership.org_id)
    .bind(&raw_name)
    .bind(&key_prefix)
    .bind(hash_token(&raw_key))
    .bind(serde_json::to_string(&scopes).unwrap_or_else(|_| r#"["read"]"#.into()))
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    let ip = request_client_ip(
        &headers,
        peer.map(|ext| ext.0 .0),
        &state.config.trusted_proxy_hosts,
    );
    record_audit(
        &mut *tx,
        membership.org_id,
        "api_key.create",
        "api_key",
        Some(&created.id.to_string()),
        actor_id(&principal),
        Some(&json!({ "name": raw_name, "scopes": scopes })),
        ip.as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok((
        StatusCode::CREATED,
        Json(ApiKeyCreated {
            read: ApiKeyRead {
                id: created.id,
                org_id: membership.org_id,
                name: raw_name,
                key_prefix,
                scopes,
                last_used_at: None,
                created_at: created.created_at,
            },
            key: raw_key,
        }),
    ))
}

#[utoipa::path(
    delete,
    path = "/api/v1/api-keys/{key_id}",
    operation_id = "delete_api_key",
    params(
        ("key_id" = i32, Path, description = "API key id"),
    ),
    responses(
        (status = 204, description = "API key revoked"),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires role: owner, admin, or API-key principal"),
        (status = 404, description = "API key not found"),
    ),
)]
pub async fn delete_api_key(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    peer: Option<Extension<ConnectInfo<SocketAddr>>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    Path(key_id): Path<i32>,
) -> Result<StatusCode, ApiError> {
    require_role(&membership, &["owner", "admin"])?;
    require_human(&principal)?;
    let pool = state.require_pool()?;
    let row: Option<(String,)> =
        sqlx::query_as("SELECT name FROM api_keys WHERE id = $1 AND org_id = $2")
            .bind(key_id)
            .bind(membership.org_id)
            .fetch_optional(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
    let Some((name,)) = row else {
        return Err(ApiError::not_found("API key not found"));
    };
    let ip = request_client_ip(
        &headers,
        peer.map(|ext| ext.0 .0),
        &state.config.trusted_proxy_hosts,
    );
    let mut tx = begin(pool).await?;
    sqlx::query("DELETE FROM api_keys WHERE id = $1 AND org_id = $2")
        .bind(key_id)
        .bind(membership.org_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        membership.org_id,
        "api_key.revoke",
        "api_key",
        Some(&key_id.to_string()),
        actor_id(&principal),
        Some(&json!({ "name": name })),
        ip.as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn scope_normalization() {
        assert_eq!(normalize_scopes(&["write".into()]), vec!["read", "write"]);
        assert_eq!(
            normalize_scopes(&["write".into(), "read".into()]),
            vec!["read", "write"]
        );
        assert_eq!(normalize_scopes(&[]), vec!["read"]);
        assert_eq!(
            normalize_scopes(&["read".into(), "read".into()]),
            vec!["read"]
        );
    }

    #[test]
    fn parse_scopes_rejects_empty_and_unknown() {
        let empty = serde_json::from_str(r#"{"name": "x", "scopes": []}"#).unwrap();
        assert!(parse_scopes(&empty).is_err());
        let unknown = serde_json::from_str(r#"{"name": "x", "scopes": ["admin"]}"#).unwrap();
        assert!(parse_scopes(&unknown).is_err());
        let omitted = serde_json::from_str(r#"{"name": "x"}"#).unwrap();
        assert_eq!(parse_scopes(&omitted).unwrap(), None);
        let explicit_null = serde_json::from_str(r#"{"name": "x", "scopes": null}"#).unwrap();
        assert_eq!(parse_scopes(&explicit_null).unwrap(), None);
    }
}
