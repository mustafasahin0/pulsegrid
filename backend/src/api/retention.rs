//! Port of `backend/app/api/v1/retention.py` — per-org data-retention
//! settings.
//!
//! `GET /retention/settings` — any org member; auto-provisions an
//! all-NULL settings row on first read (mirroring the Python
//! `_get_or_provision_retention_settings`, issue #219) and reports
//! stored values plus effective values resolved against the global
//! `RETENTION_*_DAYS` config via `core::retention`.
//!
//! `PATCH /retention/settings` — owner/admin, human principals only
//! (API keys get 403, mirroring `PATCH /orgs/current`). Partial
//! update; an explicit `null` resets a window to inherit. Audit-logged
//! as `retention.update` with field names only.
//!
//! The org is derived from the membership — no org id is ever taken
//! from the client.

use std::net::SocketAddr;
use std::sync::Arc;

use axum::extract::{ConnectInfo, State};
use axum::http::{HeaderMap, StatusCode};
use axum::response::IntoResponse;
use axum::Json;
use chrono::{DateTime, Utc};
use serde_json::{json, Value};
use sqlx::FromRow;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, is_unique_violation, request_client_ip};
use crate::api::deps::{require_human, CurrentMembership};
use crate::api::monitors::require_writer;
use crate::api::validation::{field_present, opt_int_range, parse_json_body};
use crate::core::retention::{
    resolve_effective_days, RetentionGlobals, StoredRetention, Window, WINDOWS,
};
use crate::error::ApiError;
use crate::state::AppState;

const RETENTION_COLUMNS: &str = "id, org_id, check_results_days, synthetic_runs_days, \
    webhook_deliveries_days, notification_deliveries_days, subscriber_notifications_days, \
    anomaly_events_days, audit_logs_days, report_runs_days, inbound_events_days, \
    external_dependency_events_days, remediation_runs_days, agent_investigations_days, \
    monitor_revisions_days, last_purged_at, updated_at";

#[derive(Debug, Clone, FromRow)]
struct RetentionRow {
    id: i32,
    org_id: i32,
    check_results_days: Option<i32>,
    synthetic_runs_days: Option<i32>,
    webhook_deliveries_days: Option<i32>,
    notification_deliveries_days: Option<i32>,
    subscriber_notifications_days: Option<i32>,
    anomaly_events_days: Option<i32>,
    audit_logs_days: Option<i32>,
    report_runs_days: Option<i32>,
    inbound_events_days: Option<i32>,
    external_dependency_events_days: Option<i32>,
    remediation_runs_days: Option<i32>,
    agent_investigations_days: Option<i32>,
    monitor_revisions_days: Option<i32>,
    last_purged_at: Option<DateTime<Utc>>,
    updated_at: DateTime<Utc>,
}

impl From<&RetentionRow> for StoredRetention {
    fn from(row: &RetentionRow) -> Self {
        StoredRetention {
            check_results_days: row.check_results_days,
            synthetic_runs_days: row.synthetic_runs_days,
            webhook_deliveries_days: row.webhook_deliveries_days,
            notification_deliveries_days: row.notification_deliveries_days,
            subscriber_notifications_days: row.subscriber_notifications_days,
            anomaly_events_days: row.anomaly_events_days,
            audit_logs_days: row.audit_logs_days,
            report_runs_days: row.report_runs_days,
            inbound_events_days: row.inbound_events_days,
            external_dependency_events_days: row.external_dependency_events_days,
            remediation_runs_days: row.remediation_runs_days,
            agent_investigations_days: row.agent_investigations_days,
            monitor_revisions_days: row.monitor_revisions_days,
        }
    }
}

fn to_read(row: &RetentionRow, state: &Arc<AppState>) -> Result<Value, ApiError> {
    let stored = StoredRetention::from(row);
    let effective =
        resolve_effective_days(Some(&stored), &RetentionGlobals::from_config(&state.config))
            .map_err(ApiError::unprocessable)?;
    let mut read = json!({
        "id": row.id,
        "org_id": row.org_id,
        "check_results_days": row.check_results_days,
        "synthetic_runs_days": row.synthetic_runs_days,
        "webhook_deliveries_days": row.webhook_deliveries_days,
        "notification_deliveries_days": row.notification_deliveries_days,
        "subscriber_notifications_days": row.subscriber_notifications_days,
        "anomaly_events_days": row.anomaly_events_days,
        "audit_logs_days": row.audit_logs_days,
        "report_runs_days": row.report_runs_days,
        "inbound_events_days": row.inbound_events_days,
        "external_dependency_events_days": row.external_dependency_events_days,
        "remediation_runs_days": row.remediation_runs_days,
        "agent_investigations_days": row.agent_investigations_days,
        "monitor_revisions_days": row.monitor_revisions_days,
        "last_purged_at": row.last_purged_at,
        "updated_at": row.updated_at,
    });
    let Some(object) = read.as_object_mut() else {
        return Err(ApiError::Internal);
    };
    for (field, days) in effective {
        object.insert(format!("effective_{field}"), json!(days));
    }
    Ok(read)
}

async fn fetch_row(pool: &sqlx::PgPool, org_id: i32) -> Result<Option<RetentionRow>, ApiError> {
    sqlx::query_as::<_, RetentionRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {RETENTION_COLUMNS} FROM org_retention_settings WHERE org_id = $1"
    )))
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)
}

/// The org's retention row, auto-provisioning all-NULL if missing. A
/// concurrent provisioning loses on the UNIQUE `org_id` constraint;
/// the insert is retried as a read, mirroring issue #219 handling.
async fn get_or_provision(pool: &sqlx::PgPool, org_id: i32) -> Result<RetentionRow, ApiError> {
    if let Some(row) = fetch_row(pool, org_id).await? {
        return Ok(row);
    }
    match sqlx::query_as::<_, RetentionRow>(sqlx::AssertSqlSafe(format!(
        "INSERT INTO org_retention_settings (org_id) VALUES ($1) \
         RETURNING {RETENTION_COLUMNS}"
    )))
    .bind(org_id)
    .fetch_one(pool)
    .await
    {
        Ok(row) => Ok(row),
        Err(err) if is_unique_violation(&err) => {
            fetch_row(pool, org_id).await?.ok_or(ApiError::Internal)
        }
        Err(_) => Err(ApiError::Internal),
    }
}

#[utoipa::path(
    get,
    path = "/api/v1/retention/settings",
    operation_id = "get_retention_settings",
    responses(
        (status = 200, description = "Stored windows plus effective values", body = Value),
        (status = 401, description = "Unauthenticated"),
        (status = 404, description = "Organization not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn get_retention_settings(
    State(state): State<Arc<AppState>>,
    CurrentMembership { membership, .. }: CurrentMembership,
) -> Result<Json<Value>, ApiError> {
    let pool = state.require_pool()?;
    let org_id = membership.org_id;
    let row = get_or_provision(pool, org_id).await?;
    Ok(Json(to_read(&row, &state)?))
}

fn reject_unknown_fields(body: &Value) -> Result<(), ApiError> {
    let Some(object) = body.as_object() else {
        return Err(ApiError::unprocessable(
            "Input should be a valid dictionary",
        ));
    };
    for key in object.keys() {
        if WINDOWS.iter().any(|window: &Window| window.field == key) {
            continue;
        }
        return Err(crate::api::validation::validation_error(
            vec![json!("body"), json!(key)],
            "Extra inputs are not permitted",
            "extra_forbidden",
        ));
    }
    Ok(())
}

fn patch_assignments(body: &Value) -> Result<Vec<(&'static str, Option<i32>)>, ApiError> {
    let mut assignments = Vec::new();
    for window in WINDOWS {
        if !field_present(body, window.field) {
            continue;
        }
        let value = opt_int_range(
            body,
            window.field,
            Some(i64::from(window.min)),
            Some(i64::from(window.max)),
        )?;
        assignments.push((
            window.field,
            value.map(|v| i32::try_from(v).unwrap_or_default()),
        ));
    }
    Ok(assignments)
}

#[utoipa::path(
    patch,
    path = "/api/v1/retention/settings",
    operation_id = "patch_retention_settings",
    request_body(content = Value, content_type = "application/json"),
    responses(
        (status = 200, description = "Updated retention settings", body = Value),
        (status = 401, description = "Unauthenticated"),
        (status = 403, description = "Requires a human owner/admin"),
        (status = 422, description = "Validation error"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn patch_retention_settings(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    body_bytes: axum::body::Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&CurrentMembership {
        principal: principal.clone(),
        membership: membership.clone(),
    })
    .await?;
    require_human(&principal)?;
    let pool = state.require_pool()?;
    let body = parse_json_body(&body_bytes)?;
    reject_unknown_fields(&body)?;
    let assignments = patch_assignments(&body)?;
    let org_id = membership.org_id;
    let row = get_or_provision(pool, org_id).await?;

    let mut tx = begin(pool).await?;
    if !assignments.is_empty() {
        let mut set_clause = String::new();
        for (index, (field, _)) in assignments.iter().enumerate() {
            if index > 0 {
                set_clause.push_str(", ");
            }
            set_clause.push_str(&format!("{field} = ${}", index + 2));
        }
        // Column names come from the static WINDOWS table, never from
        // client input; values are bound parameters.
        let mut query = sqlx::query(sqlx::AssertSqlSafe(format!(
            "UPDATE org_retention_settings SET {set_clause} WHERE org_id = $1"
        )))
        .bind(org_id);
        for (_, value) in &assignments {
            query = query.bind(*value);
        }
        query
            .execute(&mut *tx)
            .await
            .map_err(|_| ApiError::Internal)?;
    }
    let fields: Vec<&str> = assignments.iter().map(|(field, _)| *field).collect();
    record_audit(
        &mut *tx,
        org_id,
        "retention.update",
        "org_retention_settings",
        Some(&row.id.to_string()),
        actor_id(&principal),
        Some(&json!({ "fields": fields })),
        request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    let updated = fetch_row(pool, org_id).await?.ok_or(ApiError::Internal)?;
    Ok((StatusCode::OK, Json(to_read(&updated, &state)?)))
}
