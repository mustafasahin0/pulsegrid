//! Port of `backend/app/api/v1/escalation_policies.py` (V4.2).
//!
//! CRUD for the org's escalation policies. Each policy is an ordered
//! list of steps binding an alert channel to a delay in minutes.
//! Mutations are writer-gated and audited; every lookup is org-scoped.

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
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::deps::CurrentMembership;
use crate::api::monitors::require_writer;
use crate::api::validation::{
    as_integer, as_object, field_present, opt_int_range, opt_string_len, parse_json_body,
    reject_explicit_nulls, req_string_len, validation_error,
};
use crate::error::ApiError;
use crate::state::AppState;

fn audit_ip(
    headers: &HeaderMap,
    peer: SocketAddr,
    state: &std::sync::Arc<AppState>,
) -> Option<String> {
    request_client_ip(headers, Some(peer), &state.config.trusted_proxy_hosts)
}

fn loc(field: &str) -> Vec<Value> {
    vec![json!("body"), json!(field)]
}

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
/// and its delay in minutes. Shared by the form handlers and the
/// copilot authoring intents (which resolve channel locators to ids
/// before calling the `*_in_tx` helpers).
#[derive(Debug, Clone, Copy)]
pub(crate) struct ParsedStep {
    pub alert_channel_id: i32,
    pub delay_minutes: i32,
}

fn parse_steps(value: &Value) -> Result<Vec<ParsedStep>, ApiError> {
    let Some(items) = value.as_array() else {
        return Err(validation_error(
            loc("steps"),
            "Input should be a valid list",
            "list_type",
        ));
    };
    if items.is_empty() {
        return Err(validation_error(
            loc("steps"),
            "List should have at least 1 item after validation",
            "too_short",
        ));
    }
    let mut steps = Vec::with_capacity(items.len());
    for item in items {
        let obj = as_object(item)?;
        let channel_id = match obj.get("alert_channel_id") {
            Some(v) => as_integer(v, "alert_channel_id")? as i32,
            None => {
                return Err(validation_error(
                    loc("alert_channel_id"),
                    "Field required",
                    "missing",
                ))
            }
        };
        let delay = match opt_int_range(item, "delay_minutes", Some(0), Some(10_080))? {
            Some(v) => v as i32,
            None => 0,
        };
        steps.push(ParsedStep {
            alert_channel_id: channel_id,
            delay_minutes: delay,
        });
    }
    Ok(steps)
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
/// form handler and the copilot `create_escalation_policy` intent.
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
/// form handler and the copilot `update_escalation_policy` intent.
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
        (status = 200, description = "Create escalation policy"),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_escalation_policy(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    body: axum::body::Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let parsed = parse_json_body(&body)?;
    let name = req_string_len(&parsed, "name", 1, 120)?;
    let description = opt_string_len(&parsed, "description", None, Some(500))?;
    let steps = match as_object(&parsed)?.get("steps") {
        Some(value) => parse_steps(value)?,
        None => return Err(validation_error(loc("steps"), "Field required", "missing")),
    };
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let mut tx = begin(pool).await?;
    let read = insert_escalation_policy_in_tx(
        &mut tx,
        pool,
        org_id,
        actor_id(&membership.principal),
        &name,
        description.as_deref(),
        &steps,
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok((StatusCode::CREATED, axum::Json(read)))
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
        (status = 200, description = "Update escalation policy"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn update_escalation_policy(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(policy_id): Path<i32>,
    membership: CurrentMembership,
    body: axum::body::Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let parsed = parse_json_body(&body)?;
    reject_explicit_nulls(&parsed, &["name", "steps"])?;
    let obj = as_object(&parsed)?;
    let name = if field_present(&parsed, "name") {
        opt_string_len(&parsed, "name", Some(1), Some(120))?
    } else {
        None
    };
    // Three states for description: absent (leave unchanged),
    // explicit null (clear), or a new value.
    let description: Option<Option<String>> = if field_present(&parsed, "description") {
        Some(opt_string_len(&parsed, "description", None, Some(500))?)
    } else {
        None
    };
    let new_steps = match obj.get("steps") {
        Some(value) => Some(parse_steps(value)?),
        None => None,
    };
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let mut tx = begin(pool).await?;
    let read = update_escalation_policy_in_tx(
        &mut tx,
        pool,
        org_id,
        actor_id(&membership.principal),
        policy_id,
        name.as_deref(),
        description.as_ref().map(|value| value.as_deref()),
        new_steps.as_deref(),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(axum::Json(read))
}

#[utoipa::path(
    delete,
    path = "/api/v1/escalation-policies/{policy_id}",
    operation_id = "delete_escalation_policy",
    params(
        ("policy_id" = i32, Path),
    ),
    responses(
        (status = 204, description = "Delete escalation policy"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn delete_escalation_policy(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(policy_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let current = fetch_policy(pool, org_id, policy_id).await?;
    let mut tx = begin(pool).await?;
    sqlx::query("UPDATE monitors SET escalation_policy_id = NULL WHERE escalation_policy_id = $1")
        .bind(current.policy.id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org_id,
        "escalation_policy.delete",
        "escalation_policy",
        Some(&current.policy.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "name": current.policy.name,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    sqlx::query("DELETE FROM escalation_steps WHERE policy_id = $1")
        .bind(current.policy.id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    sqlx::query("DELETE FROM escalation_policies WHERE id = $1 AND org_id = $2")
        .bind(current.policy.id)
        .bind(org_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}
