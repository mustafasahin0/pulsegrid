//! Audit-log writer, shared by API handlers and core services.
//!
//! `record_audit` stages a row on the caller's executor without
//! committing — the mutation and its audit entry commit together, and
//! an empty metadata object is stored as NULL (Python's `if metadata`).
//! Secrets are never written: callers pass only names, scopes, roles,
//! and emails (mirroring Python's redaction discipline).
//!
//! This lives in `core/` rather than `api/` because core services (the
//! AI incident commander) must audit auto-executed actions too, and
//! core never imports api. `crate::api::audit` re-exports it so existing
//! handler imports keep working unchanged.

use serde_json::Value;

use crate::error::ApiError;

/// Stage an audit row on `executor` (a pool or transaction) without
/// committing. `resource_id` is stringified; an empty metadata object
/// is stored as NULL.
#[allow(clippy::too_many_arguments)]
pub async fn record_audit<'a, E>(
    executor: E,
    org_id: i32,
    action: &str,
    resource_type: &str,
    resource_id: Option<&str>,
    actor_user_id: Option<i32>,
    metadata: Option<&Value>,
    ip_address: Option<&str>,
) -> Result<(), ApiError>
where
    E: sqlx::Executor<'a, Database = sqlx::Postgres>,
{
    let metadata_json = match metadata {
        Some(Value::Object(map)) if map.is_empty() => None,
        Some(value) => Some(value.to_string()),
        None => None,
    };
    sqlx::query(
        "INSERT INTO audit_logs \
         (org_id, actor_user_id, action, resource_type, resource_id, metadata_json, ip_address) \
         VALUES ($1, $2, $3, $4, $5, $6, $7)",
    )
    .bind(org_id)
    .bind(actor_user_id)
    .bind(action)
    .bind(resource_type)
    .bind(resource_id)
    .bind(metadata_json)
    .bind(ip_address)
    .execute(executor)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(())
}
