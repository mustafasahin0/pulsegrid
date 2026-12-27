//! Port of `backend/app/api/v1/usage.py` (V9.4, #93).
//!
//! `GET /usage/summary` — plan tier (billing-owned `organizations.plan`)
//! plus live counts vs limits; `PATCH /usage/quotas` — writer-gated
//! adjustment of the informational metering limits, audit-logged.
//! `plan_tier` / `max_monitors` are billing-owned and rejected with 422
//! (extra=forbid on the Python schema).

use std::collections::HashMap;
use std::net::SocketAddr;
use std::sync::Arc;

use axum::body::Bytes;
use axum::extract::{ConnectInfo, State};
use axum::http::HeaderMap;
use axum::Json;
use chrono::{DateTime, Utc};
use serde::Serialize;
use serde_json::Value;
use sqlx::{FromRow, Postgres, Transaction};
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::deps::{fetch_org, CurrentMembership};
use crate::api::monitors::require_writer;
use crate::api::validation::{as_object, parse_json_body, reject_explicit_nulls, validation_error};
use crate::core::round_py;
use crate::error::ApiError;
use crate::state::AppState;

#[derive(Debug, Serialize, ToSchema)]
pub struct UsageResource {
    pub resource: String,
    pub used: i64,
    pub limit: i32,
    pub utilization_pct: f64,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct UsageSummary {
    pub plan_tier: String,
    pub updated_at: DateTime<Utc>,
    pub resources: Vec<UsageResource>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct OrgQuotaRead {
    pub id: i32,
    pub org_id: i32,
    pub max_members: i32,
    pub max_webhooks: i32,
    pub max_status_subscribers: i32,
    pub updated_at: DateTime<Utc>,
}

#[derive(Debug, Clone, FromRow)]
struct QuotaRow {
    id: i32,
    org_id: i32,
    max_members: i32,
    max_webhooks: i32,
    max_status_subscribers: i32,
    updated_at: DateTime<Utc>,
}

const QUOTA_COLUMNS: &str =
    "id, org_id, max_members, max_webhooks, max_status_subscribers, updated_at";

async fn fetch_quota<'q, E>(executor: E, org_id: i32) -> Result<Option<QuotaRow>, ApiError>
where
    E: sqlx::PgExecutor<'q>,
{
    sqlx::query_as::<_, QuotaRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {QUOTA_COLUMNS} FROM org_quotas WHERE org_id = $1"
    )))
    .bind(org_id)
    .fetch_optional(executor)
    .await
    .map_err(|_| ApiError::Internal)
}

/// Insert the default quota row; returns `None` only when a concurrent
/// insert won the race (`ON CONFLICT DO NOTHING`), in which case the
/// caller re-reads with [`fetch_quota`].
async fn insert_quota<'q, E>(executor: E, org_id: i32) -> Result<Option<QuotaRow>, ApiError>
where
    E: sqlx::PgExecutor<'q>,
{
    sqlx::query_as::<_, QuotaRow>(
        "INSERT INTO org_quotas (org_id) VALUES ($1) \
         ON CONFLICT (org_id) DO NOTHING RETURNING id, org_id, max_members, \
         max_webhooks, max_status_subscribers, updated_at",
    )
    .bind(org_id)
    .fetch_optional(executor)
    .await
    .map_err(|_| ApiError::Internal)
}

fn utilization(used: i64, limit: i32) -> f64 {
    if limit > 0 {
        round_py(used as f64 / limit as f64 * 100.0, 1)
    } else if used == 0 {
        0.0
    } else {
        100.0
    }
}

async fn count_resource(
    pool: &sqlx::PgPool,
    sql: &'static str,
    org_id: i32,
) -> Result<i64, ApiError> {
    sqlx::query_scalar::<_, i64>(sqlx::AssertSqlSafe(sql.to_string()))
        .bind(org_id)
        .fetch_one(pool)
        .await
        .map_err(|_| ApiError::Internal)
}

#[utoipa::path(
    get,
    path = "/api/v1/usage/summary",
    operation_id = "get_usage_summary",
    responses(
        (status = 200, description = "Usage summary", body = UsageSummary),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn get_usage_summary(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<Json<UsageSummary>, ApiError> {
    let org = fetch_org(&state, membership.membership.org_id).await?;
    let org_id = org.id;
    let pool = state.require_pool()?;
    let quota = match fetch_quota(pool, org_id).await? {
        Some(row) => row,
        None => match insert_quota(pool, org_id).await? {
            Some(row) => row,
            // Race loser: re-read the winner's row.
            None => fetch_quota(pool, org_id)
                .await?
                .ok_or_else(|| ApiError::Internal)?,
        },
    };

    let monitors = count_resource(
        pool,
        "SELECT COUNT(*) FROM monitors WHERE org_id = $1",
        org_id,
    )
    .await?;
    let members = count_resource(
        pool,
        "SELECT COUNT(*) FROM memberships WHERE org_id = $1",
        org_id,
    )
    .await?;
    let webhooks = count_resource(
        pool,
        "SELECT COUNT(*) FROM webhook_endpoints WHERE org_id = $1",
        org_id,
    )
    .await?;
    let subscribers = count_resource(
        pool,
        "SELECT COUNT(*) FROM status_subscribers WHERE org_id = $1 AND is_active = TRUE",
        org_id,
    )
    .await?;

    let resources = vec![
        UsageResource {
            resource: "monitors".into(),
            used: monitors,
            limit: org.max_monitors,
            utilization_pct: utilization(monitors, org.max_monitors),
        },
        UsageResource {
            resource: "members".into(),
            used: members,
            limit: quota.max_members,
            utilization_pct: utilization(members, quota.max_members),
        },
        UsageResource {
            resource: "webhooks".into(),
            used: webhooks,
            limit: quota.max_webhooks,
            utilization_pct: utilization(webhooks, quota.max_webhooks),
        },
        UsageResource {
            resource: "status_subscribers".into(),
            used: subscribers,
            limit: quota.max_status_subscribers,
            utilization_pct: utilization(subscribers, quota.max_status_subscribers),
        },
    ];
    Ok(Json(UsageSummary {
        plan_tier: org.plan,
        updated_at: quota.updated_at,
        resources,
    }))
}

fn reject_billing_fields(body: &Value) -> Result<(), ApiError> {
    let obj = as_object(body)?;
    for forbidden in ["plan_tier", "max_monitors"] {
        if obj.contains_key(forbidden) {
            return Err(validation_error(
                vec![serde_json::json!("body"), serde_json::json!(forbidden)],
                "Extra inputs are not allowed",
                "extra_forbidden",
            ));
        }
    }
    Ok(())
}

fn parse_quota_patch(body: &Value) -> Result<HashMap<&'static str, i32>, ApiError> {
    reject_billing_fields(body)?;
    reject_explicit_nulls(
        body,
        &["max_members", "max_webhooks", "max_status_subscribers"],
    )?;
    let mut updates = HashMap::new();
    for (field, max) in [
        ("max_members", 100_000_i32),
        ("max_webhooks", 100_000_i32),
        ("max_status_subscribers", 1_000_000_i32),
    ] {
        if let Some(raw) = as_object(body)?.get(field) {
            let value = raw.as_i64().ok_or_else(|| {
                validation_error(
                    vec![serde_json::json!("body"), serde_json::json!(field)],
                    "Input should be a valid integer",
                    "int_type",
                )
            })?;
            if value < 0 || value > i64::from(max) {
                return Err(validation_error(
                    vec![serde_json::json!("body"), serde_json::json!(field)],
                    &format!("Input should be greater than or equal to 0 and less than or equal to {max}"),
                    "less_than_equal",
                ));
            }
            updates.insert(field, value as i32);
        }
    }
    Ok(updates)
}

#[utoipa::path(
    patch,
    path = "/api/v1/usage/quotas",
    operation_id = "update_quotas",
    request_body(content = serde_json::Value, description = "OrgQuotaPatchRequest"),
    responses(
        (status = 200, description = "Updated quotas", body = OrgQuotaRead),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 422, description = "Validation error"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn update_quotas(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    membership: CurrentMembership,
    body: Bytes,
) -> Result<Json<OrgQuotaRead>, ApiError> {
    require_writer(&membership).await?;
    let org_id = membership.membership.org_id;
    let parsed = parse_json_body(&body)?;
    let updates = parse_quota_patch(&parsed)?;

    let pool = state.require_pool()?;
    let mut tx: Transaction<'_, Postgres> = begin(pool).await?;
    let mut quota = match fetch_quota(&mut *tx, org_id).await? {
        Some(row) => row,
        None => match insert_quota(&mut *tx, org_id).await? {
            Some(row) => row,
            // Race loser: re-read the winner's row.
            None => fetch_quota(&mut *tx, org_id)
                .await?
                .ok_or_else(|| ApiError::Internal)?,
        },
    };
    if !updates.is_empty() {
        quota.max_members = updates
            .get("max_members")
            .copied()
            .unwrap_or(quota.max_members);
        quota.max_webhooks = updates
            .get("max_webhooks")
            .copied()
            .unwrap_or(quota.max_webhooks);
        quota.max_status_subscribers = updates
            .get("max_status_subscribers")
            .copied()
            .unwrap_or(quota.max_status_subscribers);
        sqlx::query(
            "UPDATE org_quotas SET max_members = $1, max_webhooks = $2, \
             max_status_subscribers = $3, updated_at = now() WHERE id = $4",
        )
        .bind(quota.max_members)
        .bind(quota.max_webhooks)
        .bind(quota.max_status_subscribers)
        .bind(quota.id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
        // Python refreshes after commit; re-read `updated_at` here.
        quota = sqlx::query_as::<_, QuotaRow>(sqlx::AssertSqlSafe(format!(
            "SELECT {QUOTA_COLUMNS} FROM org_quotas WHERE id = $1"
        )))
        .bind(quota.id)
        .fetch_one(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    }
    let changed: Vec<&str> = {
        let mut keys: Vec<&str> = updates.keys().copied().collect();
        keys.sort_unstable();
        keys
    };
    let metadata = serde_json::json!({
        "changed": changed,
        "max_members": quota.max_members,
        "max_webhooks": quota.max_webhooks,
        "max_status_subscribers": quota.max_status_subscribers,
    });
    record_audit(
        &mut *tx,
        org_id,
        "org_quota.update",
        "org_quota",
        Some(&quota.id.to_string()),
        actor_id(&membership.principal),
        Some(&metadata),
        request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(OrgQuotaRead {
        id: quota.id,
        org_id: quota.org_id,
        max_members: quota.max_members,
        max_webhooks: quota.max_webhooks,
        max_status_subscribers: quota.max_status_subscribers,
        updated_at: quota.updated_at,
    }))
}
