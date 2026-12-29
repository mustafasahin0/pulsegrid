//! Port of `backend/app/api/v1/silences.py` (V6.1 alert silences).
//!
//! A silence suppresses incident alert dispatch while its window is
//! active (`starts_at <= now <= ends_at` and `is_active`). Mutations are
//! writer-gated and audited; every lookup is org-scoped.
//!
//! M7 R1 (deprecation wave 1): manual creation, editing and deletion
//! return `410 Gone` pointing at AI-proposed silences; the `expire`
//! lifecycle transition and the list/active reads keep working so
//! existing silences stay visible and stoppable until M8 removes the
//! API. The `alert_silences` table is untouched — the worker's
//! delivery/escalation suppression and analytics fatigue reads still
//! depend on it — and no migration ships with this change.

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
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::deps::CurrentMembership;
use crate::api::monitors::require_writer;
use crate::error::ApiError;
use crate::state::AppState;

/// M7 R1 (deprecation wave 1): manual silence writes are read-only.
/// Creation, editing and deletion return `410 Gone` pointing at
/// AI-proposed silences (copilot execute-on-create and the agent
/// triage surface); existing silences stay readable and expirable
/// until M8 removes the API. Id-scoped writes resolve the org-owned
/// silence first, so a cross-tenant write still gets 404 rather than
/// leaking existence via a 410 ordering difference.
pub(crate) fn silences_deprecated() -> ApiError {
    ApiError::gone(
        "Silences are deprecated for manual writes: silences are now \
         proposed by AI (copilot or the agent triage surface) with \
         guardrails. Use the AI agent triage surface at \
         /dashboard/agent-triage, or ask the copilot on the dashboard, \
         instead of creating, editing, or deleting silences manually. \
         Existing silences remain readable and can still be expired \
         until the API is removed.",
    )
}

fn audit_ip(
    headers: &HeaderMap,
    peer: SocketAddr,
    state: &std::sync::Arc<AppState>,
) -> Option<String> {
    request_client_ip(headers, Some(peer), &state.config.trusted_proxy_hosts)
}

#[derive(Debug, Clone, Serialize, ToSchema, FromRow)]
pub struct SilenceRow {
    pub id: i32,
    pub org_id: i32,
    pub name: String,
    pub monitor_id: Option<i32>,
    pub match_severity: Option<String>,
    pub reason: Option<String>,
    pub starts_at: DateTime<Utc>,
    pub ends_at: DateTime<Utc>,
    pub is_active: bool,
    pub suppressed_count: i32,
    pub created_by_id: Option<i32>,
    pub created_at: DateTime<Utc>,
}

const COLUMNS: &str = "id, org_id, name, monitor_id, match_severity, reason, starts_at, ends_at, \
     is_active, suppressed_count, created_by_id, created_at";

async fn get_org_silence<E>(
    executor: E,
    org_id: i32,
    silence_id: i32,
) -> Result<SilenceRow, ApiError>
where
    E: sqlx::PgExecutor<'static>,
{
    sqlx::query_as::<_, SilenceRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {COLUMNS} FROM alert_silences WHERE id = $1 AND org_id = $2"
    )))
    .bind(silence_id)
    .bind(org_id)
    .fetch_optional(executor)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Silence not found"))
}

async fn check_monitor<'a, E>(
    executor: E,
    org_id: i32,
    monitor_id: Option<i32>,
) -> Result<(), ApiError>
where
    E: sqlx::Executor<'a, Database = sqlx::Postgres>,
{
    if let Some(monitor_id) = monitor_id {
        let found: Option<bool> = sqlx::query_scalar(
            "SELECT EXISTS(SELECT 1 FROM monitors WHERE id = $1 AND org_id = $2)",
        )
        .bind(monitor_id)
        .bind(org_id)
        .fetch_one(executor)
        .await
        .map_err(|_| ApiError::Internal)?;
        if !found.unwrap_or(false) {
            return Err(ApiError::not_found("Monitor not found"));
        }
    }
    Ok(())
}

#[utoipa::path(
    get,
    path = "/api/v1/silences",
    operation_id = "list_silences",
    responses(
        (status = 200, description = "List silences"),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_silences(
    State(state): State<std::sync::Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, SilenceRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {COLUMNS} FROM alert_silences WHERE org_id = $1 \
         ORDER BY starts_at DESC, id DESC"
    )))
    .bind(membership.membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(axum::Json(rows))
}

#[utoipa::path(
    get,
    path = "/api/v1/silences/active",
    operation_id = "list_active_silences",
    responses(
        (status = 200, description = "List active silences"),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_active_silences(
    State(state): State<std::sync::Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    let pool = state.require_pool()?;
    let now = Utc::now();
    let rows = sqlx::query_as::<_, SilenceRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {COLUMNS} FROM alert_silences \
         WHERE org_id = $1 AND is_active IS TRUE AND starts_at <= $2 AND ends_at >= $2 \
         ORDER BY ends_at ASC"
    )))
    .bind(membership.membership.org_id)
    .bind(now)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(axum::Json(rows))
}

#[utoipa::path(
    post,
    path = "/api/v1/silences",
    operation_id = "create_silence",
    request_body(content = serde_json::Value, description = "Create silence request"),
    responses(
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires a writer role"),
        (status = 410, description = "Manual silence creation is deprecated; use AI-proposed silences"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_silence(
    State(_state): State<std::sync::Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    membership: CurrentMembership,
    _body: axum::body::Bytes,
) -> Result<axum::Json<serde_json::Value>, ApiError> {
    require_writer(&membership).await?;
    // M7 R1: refuse before any body parsing or side effects. Agent
    // creation goes through `insert_silence_in_tx` directly.
    Err(silences_deprecated())
}

/// Insert one silence inside the caller's transaction, including the
/// org-scoped monitor check and the audit row, so the HTTP handler and
/// the copilot executor share one write path. `created_by` is the
/// membership's user id (as the handler always used); `actor` is the
/// audit actor.
#[allow(clippy::too_many_arguments)]
pub(crate) async fn insert_silence_in_tx(
    tx: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    org_id: i32,
    created_by: Option<i32>,
    actor: Option<i32>,
    name: &str,
    monitor_id: Option<i32>,
    match_severity: Option<&str>,
    reason: Option<&str>,
    starts_at: DateTime<Utc>,
    ends_at: DateTime<Utc>,
    ip: Option<&str>,
) -> Result<SilenceRow, ApiError> {
    check_monitor(&mut **tx, org_id, monitor_id).await?;
    let row: SilenceRow = sqlx::query_as(sqlx::AssertSqlSafe(format!(
        "INSERT INTO alert_silences (org_id, name, monitor_id, match_severity, reason, \
         starts_at, ends_at, is_active, suppressed_count, created_by_id, created_at) \
         VALUES ($1, $2, $3, $4, $5, $6, $7, TRUE, 0, $8, now()) RETURNING {COLUMNS}"
    )))
    .bind(org_id)
    .bind(name)
    .bind(monitor_id)
    .bind(match_severity)
    .bind(reason)
    .bind(starts_at)
    .bind(ends_at)
    .bind(created_by)
    .fetch_one(&mut **tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut **tx,
        org_id,
        "silence.create",
        "alert_silence",
        Some(&row.id.to_string()),
        actor,
        Some(&json!({
            "name": row.name,
            "monitor_id": row.monitor_id,
            "match_severity": row.match_severity,
        })),
        ip,
    )
    .await?;
    Ok(row)
}

#[utoipa::path(
    patch,
    path = "/api/v1/silences/{silence_id}",
    operation_id = "update_silence",
    params(
        ("silence_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Update silence request"),
    responses(
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Resource not found"),
        (status = 410, description = "Manual silence edits are deprecated; use AI-proposed silences"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn update_silence(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    Path(silence_id): Path<i32>,
    membership: CurrentMembership,
    _body: axum::body::Bytes,
) -> Result<axum::Json<serde_json::Value>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    // Resolve the org-owned silence first so a cross-tenant write is
    // 404, not 410; only then refuse the (deprecated) edit. No body
    // parsing, update, or audit row follows.
    let _current = get_org_silence(pool, membership.membership.org_id, silence_id).await?;
    Err(silences_deprecated())
}

#[utoipa::path(
    post,
    path = "/api/v1/silences/{silence_id}/expire",
    operation_id = "expire_silence",
    params(
        ("silence_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Expire silence"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn expire_silence(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(silence_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let current = get_org_silence(pool, org_id, silence_id).await?;
    let mut tx = begin(pool).await?;
    let row: SilenceRow = sqlx::query_as(sqlx::AssertSqlSafe(format!(
        "UPDATE alert_silences SET is_active = FALSE WHERE id = $1 AND org_id = $2 \
         RETURNING {COLUMNS}"
    )))
    .bind(current.id)
    .bind(org_id)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org_id,
        "silence.expire",
        "alert_silence",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "name": row.name,
            "suppressed_count": row.suppressed_count,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(axum::Json(row))
}

#[utoipa::path(
    delete,
    path = "/api/v1/silences/{silence_id}",
    operation_id = "delete_silence",
    params(
        ("silence_id" = i32, Path),
    ),
    responses(
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Resource not found"),
        (status = 410, description = "Manual silence deletion is deprecated; use AI-proposed silences"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn delete_silence(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    Path(silence_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<StatusCode, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    // Resolve the org-owned silence first so a cross-tenant write is
    // 404, not 410; only then refuse the (deprecated) deletion. No
    // delete or audit row follows. Expire remains available.
    let _current = get_org_silence(pool, membership.membership.org_id, silence_id).await?;
    Err(silences_deprecated())
}
