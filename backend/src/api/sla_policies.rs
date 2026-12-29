//! Port of `backend/app/api/v1/sla_policies.py` (V7.3 SLA policies).
//!
//! One policy per severity per org — a duplicate severity 409s, with the
//! unique constraint (`uq_sla_policies_pair`) as the real gate for races
//! (#154). Mutations are writer-gated and audited.
//! R0/R1 deprecation (manual-surface retirement, A15): manual SLA
//! policy writes (create, PATCH, DELETE on `/api/v1/sla-policies`)
//! return `410 Gone` pointing at the copilot `create_sla_policy`
//! intent; the list/get reads and the SLA report keep working. No
//! machine caller uses the SLA policy write endpoints (no Terraform
//! resource), so the 410 is plain `require_writer`-gated rather than
//! session-only. The `sla_policies` table is untouched — analytics
//! and the reports SLA export still read it — and no migration
//! ships. Copilot creation goes through `insert_sla_policy_in_tx`
//! directly.

use std::net::SocketAddr;

use axum::extract::{ConnectInfo, Path, State};
use axum::http::HeaderMap;
use axum::response::IntoResponse;
use chrono::{DateTime, Utc};
use serde::Serialize;
use serde_json::json;
use sqlx::FromRow;
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::is_unique_violation;
use crate::api::deps::CurrentMembership;
use crate::api::monitors::require_writer;
use crate::error::ApiError;
use crate::state::AppState;

pub(crate) const SEVERITIES: [&str; 3] = ["critical", "major", "minor"];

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

/// R0/R1 deprecation (manual-surface retirement, A15): manual SLA
/// policy writes are read-only. Creation, editing and deletion return
/// `410 Gone` pointing at the copilot `create_sla_policy` intent; the
/// list/get reads and the SLA report keep working until the API is
/// removed. Id-scoped writes resolve the org-owned policy first, so a
/// cross-tenant write still gets 404 rather than leaking existence via
/// a 410 ordering difference.
pub(crate) fn sla_policies_deprecated() -> ApiError {
    ApiError::gone(
        "SLA policies are deprecated for manual writes: create SLA \
         policies through the AI copilot instead — ask it in natural \
         language on the dashboard. The SLA policy list and detail \
         views, and the SLA report, remain available until the API is \
         removed — no SLA policies are deleted by this change.",
    )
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
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires a writer role"),
        (status = 410, description = "Manual SLA policy creation is deprecated; use the AI copilot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_sla_policy(
    State(_state): State<std::sync::Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    membership: CurrentMembership,
    _body: axum::body::Bytes,
) -> Result<axum::Json<serde_json::Value>, ApiError> {
    require_writer(&membership).await?;
    // R0/R1: refuse before any body parsing or side effects. Copilot
    // creation goes through `insert_sla_policy_in_tx` directly.
    Err(sla_policies_deprecated())
}

/// Shared write path for SLA policy creation, used by the copilot
/// `create_sla_policy` intent (manual HTTP creation is deprecated,
/// R0/R1). Probes the (org, severity) uniqueness, inserts, and audits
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
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Resource not found"),
        (status = 410, description = "Manual SLA policy edits are deprecated; use the AI copilot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn patch_sla_policy(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    Path(policy_id): Path<i32>,
    membership: CurrentMembership,
    _body: axum::body::Bytes,
) -> Result<axum::Json<serde_json::Value>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    // 404-first: a cross-tenant (or unknown) policy stays 404, not 410.
    get_org_policy(pool, membership.membership.org_id, policy_id).await?;
    Err(sla_policies_deprecated())
}

#[utoipa::path(
    delete,
    path = "/api/v1/sla-policies/{policy_id}",
    operation_id = "delete_sla_policy",
    params(
        ("policy_id" = i32, Path),
    ),
    responses(
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Resource not found"),
        (status = 410, description = "Manual SLA policy deletion is deprecated; use the AI copilot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn delete_sla_policy(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    Path(policy_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<axum::Json<serde_json::Value>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    // 404-first: a cross-tenant (or unknown) policy stays 404, not 410.
    get_org_policy(pool, membership.membership.org_id, policy_id).await?;
    Err(sla_policies_deprecated())
}
