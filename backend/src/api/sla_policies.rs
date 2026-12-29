//! Port of `backend/app/api/v1/sla_policies.py` (V7.3 SLA policies).
//!
//! One policy per severity per org — a duplicate severity 409s, with the
//! unique constraint (`uq_sla_policies_pair`) as the real gate for races
//! (#154). Mutations are writer-gated and audited.

use std::net::SocketAddr;

use axum::extract::{ConnectInfo, Path, State};
use axum::http::{HeaderMap, StatusCode};
use axum::response::IntoResponse;
use chrono::{DateTime, Utc};
use serde::Serialize;
use serde_json::json;
use sqlx::FromRow;
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, is_unique_violation, request_client_ip};
use crate::api::deps::CurrentMembership;
use crate::api::monitors::require_writer;
use crate::api::validation::{
    field_present, opt_int_range, parse_json_body, reject_explicit_nulls, req_enum,
};
use crate::error::ApiError;
use crate::state::AppState;

pub(crate) const SEVERITIES: [&str; 3] = ["critical", "major", "minor"];

fn audit_ip(
    headers: &HeaderMap,
    peer: SocketAddr,
    state: &std::sync::Arc<AppState>,
) -> Option<String> {
    request_client_ip(headers, Some(peer), &state.config.trusted_proxy_hosts)
}

#[derive(Debug, Clone, Serialize, FromRow, ToSchema)]
pub struct SlaPolicyRow {
    pub id: i32,
    pub org_id: i32,
    pub severity: String,
    pub ack_target_minutes: i32,
    pub resolve_target_minutes: i32,
    pub created_at: DateTime<Utc>,
}

const COLUMNS: &str =
    "id, org_id, severity, ack_target_minutes, resolve_target_minutes, created_at";

fn duplicate_error(severity: &str) -> ApiError {
    ApiError::conflict(format!(
        "An SLA policy for severity '{severity}' already exists"
    ))
}

async fn get_org_policy<E>(
    executor: E,
    org_id: i32,
    policy_id: i32,
) -> Result<SlaPolicyRow, ApiError>
where
    E: sqlx::PgExecutor<'static>,
{
    sqlx::query_as::<_, SlaPolicyRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {COLUMNS} FROM sla_policies WHERE id = $1 AND org_id = $2"
    )))
    .bind(policy_id)
    .bind(org_id)
    .fetch_optional(executor)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("SLA policy not found"))
}

#[utoipa::path(
    get,
    path = "/api/v1/sla-policies",
    operation_id = "list_sla_policies",
    responses(
        (status = 200, description = "List sla policies"),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_sla_policies(
    State(state): State<std::sync::Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, SlaPolicyRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {COLUMNS} FROM sla_policies WHERE org_id = $1 ORDER BY severity, id"
    )))
    .bind(membership.membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(axum::Json(rows))
}

#[utoipa::path(
    post,
    path = "/api/v1/sla-policies",
    operation_id = "create_sla_policy",
    request_body(content = serde_json::Value, description = "Create sla policy request"),
    responses(
        (status = 200, description = "Create sla policy"),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_sla_policy(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    body: axum::body::Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let parsed = parse_json_body(&body)?;
    let severity = req_enum(&parsed, "severity", &SEVERITIES)?;
    let ack_target_minutes = match crate::api::validation::opt_int_range(
        &parsed,
        "ack_target_minutes",
        Some(1),
        Some(525600),
    )? {
        Some(v) => v as i32,
        None => 15,
    };
    let resolve_target_minutes = match crate::api::validation::opt_int_range(
        &parsed,
        "resolve_target_minutes",
        Some(1),
        Some(525600),
    )? {
        Some(v) => v as i32,
        None => 120,
    };
    let pool = state.require_pool()?;
    let mut tx = begin(pool).await?;
    let row = insert_sla_policy_in_tx(
        &mut tx,
        pool,
        membership.membership.org_id,
        actor_id(&membership.principal),
        &severity,
        ack_target_minutes,
        resolve_target_minutes,
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok((StatusCode::CREATED, axum::Json(row)))
}

/// Shared write path for SLA policy creation, used by the form
/// handler and the copilot `create_sla_policy` intent. Probes the
/// (org, severity) uniqueness, inserts, and audits
/// `sla_policy.create`.
#[allow(clippy::too_many_arguments)]
pub(crate) async fn insert_sla_policy_in_tx(
    tx: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    pool: &sqlx::PgPool,
    org_id: i32,
    actor: Option<i32>,
    severity: &str,
    ack_target_minutes: i32,
    resolve_target_minutes: i32,
    ip: Option<&str>,
) -> Result<SlaPolicyRow, ApiError> {
    let existing: Option<i32> =
        sqlx::query_scalar("SELECT id FROM sla_policies WHERE org_id = $1 AND severity = $2")
            .bind(org_id)
            .bind(severity)
            .fetch_optional(&mut **tx)
            .await
            .map_err(|_| ApiError::Internal)?;
    if existing.is_some() {
        return Err(duplicate_error(severity));
    }
    let insert_result: Result<SlaPolicyRow, sqlx::Error> =
        sqlx::query_as(sqlx::AssertSqlSafe(format!(
            "INSERT INTO sla_policies (org_id, severity, ack_target_minutes, \
         resolve_target_minutes, created_at) VALUES ($1, $2, $3, $4, now()) RETURNING {COLUMNS}"
        )))
        .bind(org_id)
        .bind(severity)
        .bind(ack_target_minutes)
        .bind(resolve_target_minutes)
        .fetch_one(&mut **tx)
        .await;
    let row = match insert_result {
        Ok(row) => row,
        Err(err) if is_unique_violation(&err) => {
            // The caller rolls the aborted transaction back; the
            // winner probe runs on the pool, a separate connection.
            let winner: Option<i32> = sqlx::query_scalar(
                "SELECT id FROM sla_policies WHERE org_id = $1 AND severity = $2",
            )
            .bind(org_id)
            .bind(severity)
            .fetch_optional(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
            if winner.is_some() {
                return Err(duplicate_error(severity));
            }
            return Err(ApiError::Internal);
        }
        Err(_) => return Err(ApiError::Internal),
    };
    record_audit(
        &mut **tx,
        org_id,
        "sla_policy.create",
        "sla_policy",
        Some(&row.id.to_string()),
        actor,
        Some(&json!({
            "severity": row.severity,
            "ack_target_minutes": row.ack_target_minutes,
            "resolve_target_minutes": row.resolve_target_minutes,
        })),
        ip,
    )
    .await?;
    Ok(row)
}

#[utoipa::path(
    get,
    path = "/api/v1/sla-policies/{policy_id}",
    operation_id = "get_sla_policy",
    params(
        ("policy_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Get sla policy"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn get_sla_policy(
    State(state): State<std::sync::Arc<AppState>>,
    Path(policy_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    let pool = state.require_pool()?;
    Ok(axum::Json(
        get_org_policy(pool, membership.membership.org_id, policy_id).await?,
    ))
}

#[utoipa::path(
    patch,
    path = "/api/v1/sla-policies/{policy_id}",
    operation_id = "patch_sla_policy",
    params(
        ("policy_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Patch sla policy request"),
    responses(
        (status = 200, description = "Patch sla policy"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn patch_sla_policy(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(policy_id): Path<i32>,
    membership: CurrentMembership,
    body: axum::body::Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let parsed = parse_json_body(&body)?;
    reject_explicit_nulls(&parsed, &["ack_target_minutes", "resolve_target_minutes"])?;
    let ack = opt_int_range(&parsed, "ack_target_minutes", Some(1), Some(525600))?;
    let resolve = opt_int_range(&parsed, "resolve_target_minutes", Some(1), Some(525600))?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let current = get_org_policy(pool, org_id, policy_id).await?;
    let mut changed: Vec<&str> = Vec::new();
    if field_present(&parsed, "ack_target_minutes") {
        changed.push("ack_target_minutes");
    }
    if field_present(&parsed, "resolve_target_minutes") {
        changed.push("resolve_target_minutes");
    }
    let new_ack = ack.map(|v| v as i32).unwrap_or(current.ack_target_minutes);
    let new_resolve = resolve
        .map(|v| v as i32)
        .unwrap_or(current.resolve_target_minutes);
    let mut tx = begin(pool).await?;
    let row: SlaPolicyRow = sqlx::query_as(sqlx::AssertSqlSafe(format!(
        "UPDATE sla_policies SET ack_target_minutes = $2, resolve_target_minutes = $3 \
         WHERE id = $1 AND org_id = $4 RETURNING {COLUMNS}"
    )))
    .bind(current.id)
    .bind(new_ack)
    .bind(new_resolve)
    .bind(org_id)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org_id,
        "sla_policy.update",
        "sla_policy",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "severity": row.severity,
            "changed": changed,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(axum::Json(row))
}

#[utoipa::path(
    delete,
    path = "/api/v1/sla-policies/{policy_id}",
    operation_id = "delete_sla_policy",
    params(
        ("policy_id" = i32, Path),
    ),
    responses(
        (status = 204, description = "Delete sla policy"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn delete_sla_policy(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(policy_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let current = get_org_policy(pool, org_id, policy_id).await?;
    let mut tx = begin(pool).await?;
    record_audit(
        &mut *tx,
        org_id,
        "sla_policy.delete",
        "sla_policy",
        Some(&current.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "severity": current.severity,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    sqlx::query("DELETE FROM sla_policies WHERE id = $1 AND org_id = $2")
        .bind(current.id)
        .bind(org_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}
