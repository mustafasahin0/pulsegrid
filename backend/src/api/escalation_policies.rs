//! Port of `backend/app/api/v1/escalation_policies.py` (V4.2).
//!
//! CRUD for the org's escalation policies. Each policy is an ordered
//! list of steps binding an alert channel to a delay in minutes.
//! Mutations are writer-gated and audited; every lookup is org-scoped.
//!
//! R0/R1 deprecation (manual-surface retirement, A5): manual policy
//! writes (POST create, PATCH, DELETE on `/api/v1/escalation-policies`)
//! return `410 Gone` pointing at the copilot `create_escalation_policy`
//! / `update_escalation_policy` intents; the list/get reads and the
//! worker escalation sweep that fires existing policies keep working.
//! No machine caller uses the policy write endpoints (Terraform only
//! references `escalation_policy_id` on monitors; there is no
//! escalation-policy resource), so the 410 is plain
//! `require_writer`-gated rather than session-only. The
//! `escalation_policies` and `escalation_steps` tables are untouched —
//! the worker escalation engine and triage evidence reads still use
//! them — and no migration ships with this change. Copilot writes go
//! through `insert_escalation_policy_in_tx` /
//! `update_escalation_policy_in_tx` directly.

use std::net::SocketAddr;

use axum::extract::{ConnectInfo, Path, State};
use axum::http::{HeaderMap, StatusCode};
use axum::response::IntoResponse;
use chrono::{DateTime, Utc};
use serde::Serialize;
use serde_json::{json, Value};
use sqlx::FromRow;
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::deps::CurrentMembership;
use crate::api::monitors::require_writer;
use crate::error::ApiError;
use crate::state::AppState;

#[derive(Debug, Clone, Serialize, FromRow, ToSchema)]
pub struct EscalationPolicyRow {
    pub id: i32,
    pub org_id: i32,
    pub name: String,
    pub description: Option<String>,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Clone, Serialize, FromRow, ToSchema)]
pub struct EscalationStepRow {
    pub id: i32,
    pub policy_id: i32,
    pub step_order: i32,
    pub delay_minutes: i32,
    pub alert_channel_id: i32,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct EscalationPolicyRead {
    #[serde(flatten)]
    pub policy: EscalationPolicyRow,
    pub steps: Vec<EscalationStepRow>,
}

/// One resolved escalation step: a concrete, org-owned channel id
/// and its delay in minutes. The copilot authoring intents resolve
/// channel locators to ids before calling the `*_in_tx` helpers.
#[derive(Debug, Clone, Copy)]
pub(crate) struct ParsedStep {
    pub alert_channel_id: i32,
    pub delay_minutes: i32,
}

async fn check_channels<'q, E>(
    executor: E,
    org_id: i32,
    steps: &[ParsedStep],
) -> Result<(), ApiError>
where
    E: sqlx::PgExecutor<'q>,
{
    let mut unique: Vec<i32> = steps.iter().map(|s| s.alert_channel_id).collect();
    unique.sort_unstable();
    unique.dedup();
    let owned: i64 = sqlx::query_scalar(
        "SELECT COUNT(*)::bigint FROM alert_channels WHERE org_id = $1 AND id = ANY($2)",
    )
    .bind(org_id)
    .bind(&unique)
    .fetch_one(executor)
    .await
    .map_err(|_| ApiError::Internal)?;
    if owned as usize != unique.len() {
        return Err(ApiError::bad_request(
            "One or more alert channels not found",
        ));
    }
    Ok(())
}

async fn fetch_policy<E>(
    executor: E,
    org_id: i32,
    policy_id: i32,
) -> Result<EscalationPolicyRead, ApiError>
where
    E: sqlx::PgExecutor<'static> + Clone,
{
    let policy: EscalationPolicyRow = sqlx::query_as(
        "SELECT id, org_id, name, description, created_at FROM escalation_policies \
         WHERE id = $1 AND org_id = $2",
    )
    .bind(policy_id)
    .bind(org_id)
    .fetch_optional(executor.clone())
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Escalation policy not found"))?;
    let steps = sqlx::query_as::<_, EscalationStepRow>(
        "SELECT id, policy_id, step_order, delay_minutes, alert_channel_id \
         FROM escalation_steps WHERE policy_id = $1 ORDER BY step_order, id",
    )
    .bind(policy_id)
    .fetch_all(executor.clone())
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(EscalationPolicyRead { policy, steps })
}

/// Org-scoped fetch on a transaction connection, for the
/// `*_in_tx` helpers. Same queries as [`fetch_policy`] but on a
/// single `&mut PgConnection` (the pool version needs two
/// executors; a connection is reborrowed per query).
async fn fetch_policy_on_conn(
    conn: &mut sqlx::PgConnection,
    org_id: i32,
    policy_id: i32,
) -> Result<EscalationPolicyRead, ApiError> {
    let policy: EscalationPolicyRow = sqlx::query_as(
        "SELECT id, org_id, name, description, created_at FROM escalation_policies \
         WHERE id = $1 AND org_id = $2",
    )
    .bind(policy_id)
    .bind(org_id)
    .fetch_optional(&mut *conn)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Escalation policy not found"))?;
    let steps = sqlx::query_as::<_, EscalationStepRow>(
        "SELECT id, policy_id, step_order, delay_minutes, alert_channel_id \
         FROM escalation_steps WHERE policy_id = $1 ORDER BY step_order, id",
    )
    .bind(policy_id)
    .fetch_all(&mut *conn)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(EscalationPolicyRead { policy, steps })
}

/// Shared write path for escalation-policy creation, used by the
/// copilot `create_escalation_policy` intent (manual creation is 410).
/// Validates channels org-scoped on the caller's transaction, inserts
/// the policy and its steps, and audits `escalation_policy.create`
/// inside the same transaction.
#[allow(clippy::too_many_arguments)]
pub(crate) async fn insert_escalation_policy_in_tx(
    tx: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    _pool: &sqlx::PgPool,
    org_id: i32,
    actor: Option<i32>,
    name: &str,
    description: Option<&str>,
    steps: &[ParsedStep],
    ip: Option<&str>,
) -> Result<EscalationPolicyRead, ApiError> {
    check_channels(&mut **tx, org_id, steps).await?;
    let policy_id: i32 = sqlx::query_scalar(
        "INSERT INTO escalation_policies (org_id, name, description, created_at) \
         VALUES ($1, $2, $3, now()) RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .bind(description)
    .fetch_one(&mut **tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    insert_steps(tx, policy_id, steps).await?;
    record_audit(
        &mut **tx,
        org_id,
        "escalation_policy.create",
        "escalation_policy",
        Some(&policy_id.to_string()),
        actor,
        Some(&json!({
            "name": name,
            "step_count": steps.len(),
        })),
        ip,
    )
    .await?;
    fetch_policy_on_conn(tx, org_id, policy_id).await
}

/// Shared write path for escalation-policy updates, used by the
/// copilot `update_escalation_policy` intent (manual edits are 410).
/// Org-scoped fetch first (404 on miss), partial name/description
/// via COALESCE/CASE, steps replace-all when present, and audits
/// `escalation_policy.update` inside the same transaction.
///
/// `description` distinguishes three states: `None` leaves it
/// unchanged, `Some(None)` clears it, `Some(Some(text))` sets it.
#[allow(clippy::too_many_arguments)]
pub(crate) async fn update_escalation_policy_in_tx(
    tx: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    _pool: &sqlx::PgPool,
    org_id: i32,
    actor: Option<i32>,
    policy_id: i32,
    name: Option<&str>,
    description: Option<Option<&str>>,
    steps: Option<&[ParsedStep]>,
    ip: Option<&str>,
) -> Result<EscalationPolicyRead, ApiError> {
    let current = fetch_policy_on_conn(tx, org_id, policy_id).await?;
    if let Some(steps) = steps {
        check_channels(&mut **tx, org_id, steps).await?;
    }
    if name.is_some() || description.is_some() {
        sqlx::query(
            "UPDATE escalation_policies SET \
             name = COALESCE($2, name), \
             description = CASE WHEN $3 THEN $4 ELSE description END \
             WHERE id = $1 AND org_id = $5",
        )
        .bind(current.policy.id)
        .bind(name)
        .bind(description.is_some())
        .bind(description.flatten())
        .bind(org_id)
        .execute(&mut **tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    }
    if let Some(steps) = steps {
        sqlx::query("DELETE FROM escalation_steps WHERE policy_id = $1")
            .bind(current.policy.id)
            .execute(&mut **tx)
            .await
            .map_err(|_| ApiError::Internal)?;
        insert_steps(tx, current.policy.id, steps).await?;
    }
    let updated_name = name.unwrap_or(&current.policy.name);
    record_audit(
        &mut **tx,
        org_id,
        "escalation_policy.update",
        "escalation_policy",
        Some(&current.policy.id.to_string()),
        actor,
        Some(&json!({
            "name": updated_name,
        })),
        ip,
    )
    .await?;
    fetch_policy_on_conn(tx, org_id, current.policy.id).await
}

async fn insert_steps(
    conn: &mut sqlx::PgConnection,
    policy_id: i32,
    steps: &[ParsedStep],
) -> Result<(), ApiError> {
    for (index, step) in steps.iter().enumerate() {
        sqlx::query(
            "INSERT INTO escalation_steps (policy_id, step_order, delay_minutes, alert_channel_id) \
             VALUES ($1, $2, $3, $4)",
        )
        .bind(policy_id)
        .bind((index + 1) as i32)
        .bind(step.delay_minutes)
        .bind(step.alert_channel_id)
        .execute(&mut *conn)
        .await
        .map_err(|_| ApiError::Internal)?;
    }
    Ok(())
}

/// R0/R1 deprecation (manual-surface retirement, A5): manual
/// escalation-policy writes are read-only. Creation, editing and
/// deletion return `410 Gone` pointing at the copilot
/// `create_escalation_policy` / `update_escalation_policy` intents;
/// existing policies stay readable and keep firing through the worker
/// escalation sweep until the API is removed. Id-scoped writes
/// resolve the org-owned policy first, so a cross-tenant write still
/// gets 404 rather than leaking existence via a 410 ordering
/// difference.
pub(crate) fn escalation_policies_deprecated() -> ApiError {
    ApiError::gone(
        "Escalation policies are deprecated for manual writes: create \
         and update policies through the AI copilot instead — ask it \
         in natural language on the dashboard. The policy list and \
         detail views, and the worker escalation engine that fires \
         existing policies, remain available until the API is removed \
         — no policies are deleted by this change.",
    )
}

#[utoipa::path(
    get,
    path = "/api/v1/escalation-policies",
    operation_id = "list_escalation_policies",
    responses(
        (status = 200, description = "List escalation policies"),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_escalation_policies(
    State(state): State<std::sync::Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let policies = sqlx::query_as::<_, EscalationPolicyRow>(
        "SELECT id, org_id, name, description, created_at FROM escalation_policies \
         WHERE org_id = $1 ORDER BY id",
    )
    .bind(org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let mut reads = Vec::with_capacity(policies.len());
    for policy in policies {
        reads.push(fetch_policy(pool, org_id, policy.id).await?);
    }
    Ok(axum::Json(reads))
}

#[utoipa::path(
    get,
    path = "/api/v1/escalation-policies/{policy_id}",
    operation_id = "get_escalation_policy",
    params(
        ("policy_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Get escalation policy"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn get_escalation_policy(
    State(state): State<std::sync::Arc<AppState>>,
    Path(policy_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    let pool = state.require_pool()?;
    Ok(axum::Json(
        fetch_policy(pool, membership.membership.org_id, policy_id).await?,
    ))
}

#[utoipa::path(
    post,
    path = "/api/v1/escalation-policies",
    operation_id = "create_escalation_policy",
    request_body(content = serde_json::Value, description = "Create escalation policy request"),
    responses(
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires a writer role"),
        (status = 410, description = "Manual escalation policy creation is deprecated; use the AI copilot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_escalation_policy(
    State(_state): State<std::sync::Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    membership: CurrentMembership,
    _body: axum::body::Bytes,
) -> Result<axum::Json<Value>, ApiError> {
    require_writer(&membership).await?;
    // R0/R1: refuse before any body parsing or side effects. Copilot
    // creation goes through `insert_escalation_policy_in_tx` directly.
    Err(escalation_policies_deprecated())
}

#[utoipa::path(
    patch,
    path = "/api/v1/escalation-policies/{policy_id}",
    operation_id = "update_escalation_policy",
    params(
        ("policy_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Update escalation policy request"),
    responses(
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Resource not found"),
        (status = 410, description = "Manual escalation policy edits are deprecated; use the AI copilot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn update_escalation_policy(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    Path(policy_id): Path<i32>,
    membership: CurrentMembership,
    _body: axum::body::Bytes,
) -> Result<axum::Json<Value>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    // Resolve the org-owned policy first so a cross-tenant write is
    // 404, not 410; only then refuse the (deprecated) edit. No body
    // parsing, update, or audit row follows.
    let _current = fetch_policy(pool, membership.membership.org_id, policy_id).await?;
    Err(escalation_policies_deprecated())
}

#[utoipa::path(
    delete,
    path = "/api/v1/escalation-policies/{policy_id}",
    operation_id = "delete_escalation_policy",
    params(
        ("policy_id" = i32, Path),
    ),
    responses(
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Resource not found"),
        (status = 410, description = "Manual escalation policy deletion is deprecated; use the AI copilot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn delete_escalation_policy(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    Path(policy_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<StatusCode, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    // Resolve the org-owned policy first so a cross-tenant write is
    // 404, not 410; only then refuse the (deprecated) deletion. No
    // delete or audit row follows.
    let _current = fetch_policy(pool, membership.membership.org_id, policy_id).await?;
    Err(escalation_policies_deprecated())
}
