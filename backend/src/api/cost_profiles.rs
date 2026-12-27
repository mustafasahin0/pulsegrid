//! Port of `backend/app/api/v1/cost_profiles.py` (V10.3).
//!
//! Org-scoped CRUD for downtime cost profiles plus the `/impact`
//! report. Impact prices each incident in the window from the
//! highest-$ /min profile among its monitor's linked services
//! (ties → lowest id), falling back to the org-wide profile
//! (`service_id` NULL, first by id); incidents with no matching
//! profile count toward minutes but add $0. Open incidents accrue
//! up to `now`. All three severity rows are always present.

use std::collections::{HashMap, HashSet};
use std::net::SocketAddr;
use std::sync::Arc;

use axum::{
    body::Bytes,
    extract::{ConnectInfo, Path, Query, State},
    http::{HeaderMap, StatusCode},
    Json,
};
use chrono::{DateTime, Duration, Utc};
use serde::Serialize;
use serde_json::{json, Value};
use sqlx::{FromRow, PgPool};
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::monitors::require_writer;
use crate::api::validation::{
    as_integer, as_object, field_present, opt_float_range, opt_int_range, parse_json_body,
    reject_explicit_nulls, req_float_range, req_int_range, req_string_len, validation_error,
};
use crate::core::round_py;
use crate::error::ApiError;
use crate::state::AppState;

use super::deps::CurrentMembership;

const SEVERITY_ORDER: &[&str] = &["critical", "major", "minor"];

const PROFILE_COLUMNS: &str =
    "id, org_id, service_id, name, cost_per_minute_usd, sla_penalty_per_hour_usd, \
     affected_users_estimate, created_at";

#[derive(Debug, FromRow)]
struct CostProfileRow {
    id: i32,
    org_id: i32,
    service_id: Option<i32>,
    name: String,
    cost_per_minute_usd: f64,
    sla_penalty_per_hour_usd: f64,
    affected_users_estimate: i32,
    created_at: DateTime<Utc>,
}

#[derive(Debug, FromRow)]
struct IncidentLite {
    monitor_id: Option<i32>,
    severity: String,
    started_at: DateTime<Utc>,
    resolved_at: Option<DateTime<Utc>>,
}

#[derive(Debug, FromRow)]
struct ServiceMonitorRow {
    monitor_id: i32,
    service_id: i32,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct ServiceCostProfileRead {
    pub id: i32,
    pub org_id: i32,
    pub service_id: Option<i32>,
    pub name: String,
    pub cost_per_minute_usd: f64,
    pub sla_penalty_per_hour_usd: f64,
    pub affected_users_estimate: i32,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct ImpactSeverityBreakdown {
    pub severity: String,
    pub incident_count: i64,
    pub downtime_minutes: f64,
    pub cost_usd: f64,
    pub sla_penalty_usd: f64,
    pub total_usd: f64,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct DowntimeImpactReport {
    pub days: i64,
    pub window_start: DateTime<Utc>,
    pub incident_count: i64,
    pub total_downtime_minutes: f64,
    pub total_cost_usd: f64,
    pub total_sla_penalty_usd: f64,
    pub total_impact_usd: f64,
    pub by_severity: Vec<ImpactSeverityBreakdown>,
}

fn profile_read(row: &CostProfileRow) -> ServiceCostProfileRead {
    ServiceCostProfileRead {
        id: row.id,
        org_id: row.org_id,
        service_id: row.service_id,
        name: row.name.clone(),
        cost_per_minute_usd: row.cost_per_minute_usd,
        sla_penalty_per_hour_usd: row.sla_penalty_per_hour_usd,
        affected_users_estimate: row.affected_users_estimate,
        created_at: row.created_at,
    }
}

async fn get_org_profile(
    pool: &PgPool,
    org_id: i32,
    profile_id: i32,
) -> Result<CostProfileRow, ApiError> {
    sqlx::query_as::<_, CostProfileRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {PROFILE_COLUMNS} FROM service_cost_profiles WHERE id = $1 AND org_id = $2"
    )))
    .bind(profile_id)
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Cost profile not found"))
}

async fn get_org_profile_tx(
    executor: &mut sqlx::PgConnection,
    org_id: i32,
    profile_id: i32,
) -> Result<CostProfileRow, ApiError> {
    sqlx::query_as::<_, CostProfileRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {PROFILE_COLUMNS} FROM service_cost_profiles WHERE id = $1 AND org_id = $2"
    )))
    .bind(profile_id)
    .bind(org_id)
    .fetch_optional(executor)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Cost profile not found"))
}

/// Optional nullable int field: unset or explicit `null` → `None`;
/// otherwise must be an integer.
fn opt_nullable_int(body: &Value, field: &str) -> Result<Option<i32>, ApiError> {
    let Some(value) = body.get(field) else {
        return Ok(None);
    };
    if value.is_null() {
        return Ok(None);
    }
    let n = as_integer(value, field)?;
    if !(i32::MIN as i64..=i32::MAX as i64).contains(&n) {
        return Err(validation_error(
            vec![json!("body"), json!(field)],
            "Input should be less than or equal to 2147483647",
            "less_than_equal",
        ));
    }
    Ok(Some(n as i32))
}

async fn validate_service(
    pool: &PgPool,
    org_id: i32,
    service_id: Option<i32>,
) -> Result<(), ApiError> {
    let Some(service_id) = service_id else {
        return Ok(());
    };
    let found: Option<i32> =
        sqlx::query_scalar("SELECT id FROM services WHERE id = $1 AND org_id = $2")
            .bind(service_id)
            .bind(org_id)
            .fetch_optional(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
    found
        .map(|_| ())
        .ok_or_else(|| ApiError::not_found("Service not found"))
}

async fn validate_service_tx(
    executor: &mut sqlx::PgConnection,
    org_id: i32,
    service_id: Option<i32>,
) -> Result<(), ApiError> {
    let Some(service_id) = service_id else {
        return Ok(());
    };
    let found: Option<i32> =
        sqlx::query_scalar("SELECT id FROM services WHERE id = $1 AND org_id = $2")
            .bind(service_id)
            .bind(org_id)
            .fetch_optional(executor)
            .await
            .map_err(|_| ApiError::Internal)?;
    found
        .map(|_| ())
        .ok_or_else(|| ApiError::not_found("Service not found"))
}

#[utoipa::path(
    get,
    path = "/api/v1/cost-profiles",
    operation_id = "list_cost_profiles",
    responses(
        (status = 200, description = "Cost profiles", body = [ServiceCostProfileRead]),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn list_cost_profiles(
    State(state): State<Arc<AppState>>,
    CurrentMembership { membership, .. }: CurrentMembership,
) -> Result<Json<Vec<ServiceCostProfileRead>>, ApiError> {
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, CostProfileRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {PROFILE_COLUMNS} FROM service_cost_profiles WHERE org_id = $1 ORDER BY name, id"
    )))
    .bind(membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(rows.iter().map(profile_read).collect()))
}

#[utoipa::path(
    post,
    path = "/api/v1/cost-profiles",
    operation_id = "create_cost_profile",
    request_body(content = serde_json::Value, description = "ServiceCostProfileCreateRequest"),
    responses(
        (status = 201, description = "Created", body = ServiceCostProfileRead),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 404, description = "Service not found"),
        (status = 422, description = "Validation error"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn create_cost_profile(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    membership: CurrentMembership,
    body: Bytes,
) -> Result<(StatusCode, Json<ServiceCostProfileRead>), ApiError> {
    require_writer(&membership).await?;
    let org_id = membership.membership.org_id;
    let parsed = parse_json_body(&body)?;
    as_object(&parsed)?;
    let name = req_string_len(&parsed, "name", 1, 120)?;
    let service_id = opt_nullable_int(&parsed, "service_id")?;
    reject_explicit_nulls(
        &parsed,
        &[
            "cost_per_minute_usd",
            "sla_penalty_per_hour_usd",
            "affected_users_estimate",
        ],
    )?;
    let cost_per_minute_usd = opt_float_range(
        &parsed,
        "cost_per_minute_usd",
        Some(0.0),
        None,
        Some(1_000_000.0),
    )?
    .unwrap_or(100.0);
    let sla_penalty_per_hour_usd = opt_float_range(
        &parsed,
        "sla_penalty_per_hour_usd",
        Some(0.0),
        None,
        Some(1_000_000.0),
    )?
    .unwrap_or(0.0);
    let affected_users_estimate = opt_int_range(
        &parsed,
        "affected_users_estimate",
        Some(0),
        Some(1_000_000_000),
    )?
    .unwrap_or(0) as i32;

    let pool = state.require_pool()?;
    validate_service(pool, org_id, service_id).await?;
    let mut tx = begin(pool).await?;
    let row = sqlx::query_as::<_, CostProfileRow>(sqlx::AssertSqlSafe(format!(
        "INSERT INTO service_cost_profiles \
         (org_id, service_id, name, cost_per_minute_usd, sla_penalty_per_hour_usd, affected_users_estimate) \
         VALUES ($1, $2, $3, $4, $5, $6) RETURNING {PROFILE_COLUMNS}"
    )))
    .bind(org_id)
    .bind(service_id)
    .bind(&name)
    .bind(cost_per_minute_usd)
    .bind(sla_penalty_per_hour_usd)
    .bind(affected_users_estimate)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org_id,
        "cost_profile.create",
        "cost_profile",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "name": row.name,
            "service_id": row.service_id,
            "cost_per_minute_usd": row.cost_per_minute_usd,
        })),
        request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok((StatusCode::CREATED, Json(profile_read(&row))))
}

#[utoipa::path(
    get,
    path = "/api/v1/cost-profiles/impact",
    operation_id = "downtime_impact",
    params(("days" = Option<i64>, Query, description = "Window in days (1-365, default 30)")),
    responses(
        (status = 200, description = "Downtime impact report", body = DowntimeImpactReport),
        (status = 422, description = "Validation error"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn downtime_impact(
    State(state): State<Arc<AppState>>,
    Query(params): Query<HashMap<String, String>>,
    CurrentMembership { membership, .. }: CurrentMembership,
) -> Result<Json<DowntimeImpactReport>, ApiError> {
    let days: i64 = match params.get("days") {
        Some(raw) => raw.parse::<i64>().map_err(|_| {
            validation_error(
                vec![json!("query"), json!("days")],
                "Input should be a valid integer",
                "int_parsing",
            )
        })?,
        None => 30,
    };
    if days < 1 {
        return Err(validation_error(
            vec![json!("query"), json!("days")],
            "Input should be greater than or equal to 1",
            "greater_than_equal",
        ));
    }
    if days > 365 {
        return Err(validation_error(
            vec![json!("query"), json!("days")],
            "Input should be less than or equal to 365",
            "less_than_equal",
        ));
    }
    let org_id = membership.org_id;
    let pool = state.require_pool()?;
    let now = Utc::now();
    let cutoff = now - Duration::days(days);
    let incidents = sqlx::query_as::<_, IncidentLite>(
        "SELECT monitor_id, severity, started_at, resolved_at FROM incidents \
         WHERE org_id = $1 AND started_at >= $2",
    )
    .bind(org_id)
    .bind(cutoff)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let profiles = sqlx::query_as::<_, CostProfileRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {PROFILE_COLUMNS} FROM service_cost_profiles WHERE org_id = $1 ORDER BY id"
    )))
    .bind(org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;

    let org_profile = profiles.iter().find(|p| p.service_id.is_none());
    let mut service_profiles: HashMap<i32, Vec<&CostProfileRow>> = HashMap::new();
    for profile in &profiles {
        if let Some(sid) = profile.service_id {
            service_profiles.entry(sid).or_default().push(profile);
        }
    }

    let monitor_ids: Vec<i32> = incidents
        .iter()
        .filter_map(|i| i.monitor_id)
        .collect::<HashSet<_>>()
        .into_iter()
        .collect();
    let mut monitor_services: HashMap<i32, Vec<i32>> = HashMap::new();
    if !monitor_ids.is_empty() {
        let links = sqlx::query_as::<_, ServiceMonitorRow>(
            "SELECT monitor_id, service_id FROM service_monitors WHERE monitor_id = ANY($1)",
        )
        .bind(&monitor_ids)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
        for link in links {
            monitor_services
                .entry(link.monitor_id)
                .or_default()
                .push(link.service_id);
        }
    }

    let mut buckets: HashMap<&str, (i64, f64, f64, f64)> = SEVERITY_ORDER
        .iter()
        .map(|s| (*s, (0, 0.0, 0.0, 0.0)))
        .collect();
    let mut total_minutes = 0.0f64;
    let mut total_cost = 0.0f64;
    let mut total_penalty = 0.0f64;
    for incident in &incidents {
        let ended = incident.resolved_at.unwrap_or(now);
        let minutes = ((ended - incident.started_at).num_seconds() as f64 / 60.0).max(0.0);
        let profile = incident
            .monitor_id
            .and_then(|mid| monitor_services.get(&mid))
            .and_then(|sids| {
                sids.iter()
                    .flat_map(|sid| service_profiles.get(sid).into_iter().flatten().copied())
                    .min_by(|a, b| {
                        b.cost_per_minute_usd
                            .partial_cmp(&a.cost_per_minute_usd)
                            .unwrap_or(std::cmp::Ordering::Equal)
                            .then_with(|| a.id.cmp(&b.id))
                    })
            })
            .or(org_profile);
        let cost = profile.map_or(0.0, |p| minutes * p.cost_per_minute_usd);
        let penalty = profile.map_or(0.0, |p| (minutes / 60.0) * p.sla_penalty_per_hour_usd);
        total_minutes += minutes;
        total_cost += cost;
        total_penalty += penalty;
        if let Some(bucket) = buckets.get_mut(incident.severity.as_str()) {
            bucket.0 += 1;
            bucket.1 += minutes;
            bucket.2 += cost;
            bucket.3 += penalty;
        }
    }

    let by_severity = SEVERITY_ORDER
        .iter()
        .map(|severity| {
            let (count, minutes, cost, penalty) = buckets[*severity];
            ImpactSeverityBreakdown {
                severity: severity.to_string(),
                incident_count: count,
                downtime_minutes: round_py(minutes, 1),
                cost_usd: round_py(cost, 2),
                sla_penalty_usd: round_py(penalty, 2),
                total_usd: round_py(cost + penalty, 2),
            }
        })
        .collect();
    Ok(Json(DowntimeImpactReport {
        days,
        window_start: cutoff,
        incident_count: incidents.len() as i64,
        total_downtime_minutes: round_py(total_minutes, 1),
        total_cost_usd: round_py(total_cost, 2),
        total_sla_penalty_usd: round_py(total_penalty, 2),
        total_impact_usd: round_py(total_cost + total_penalty, 2),
        by_severity,
    }))
}

#[utoipa::path(
    get,
    path = "/api/v1/cost-profiles/{profile_id}",
    operation_id = "get_cost_profile",
    params(("profile_id" = i32, Path, description = "Cost profile id")),
    responses(
        (status = 200, description = "Cost profile", body = ServiceCostProfileRead),
        (status = 404, description = "Cost profile not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn get_cost_profile(
    State(state): State<Arc<AppState>>,
    Path(profile_id): Path<i32>,
    CurrentMembership { membership, .. }: CurrentMembership,
) -> Result<Json<ServiceCostProfileRead>, ApiError> {
    let pool = state.require_pool()?;
    let row = get_org_profile(pool, membership.org_id, profile_id).await?;
    Ok(Json(profile_read(&row)))
}

#[utoipa::path(
    patch,
    path = "/api/v1/cost-profiles/{profile_id}",
    operation_id = "update_cost_profile",
    params(("profile_id" = i32, Path, description = "Cost profile id")),
    request_body(content = serde_json::Value, description = "ServiceCostProfilePatchRequest"),
    responses(
        (status = 200, description = "Updated", body = ServiceCostProfileRead),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 404, description = "Cost profile or service not found"),
        (status = 422, description = "Validation error"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn update_cost_profile(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    Path(profile_id): Path<i32>,
    membership: CurrentMembership,
    body: Bytes,
) -> Result<Json<ServiceCostProfileRead>, ApiError> {
    require_writer(&membership).await?;
    let org_id = membership.membership.org_id;
    let parsed = parse_json_body(&body)?;
    as_object(&parsed)?;
    reject_explicit_nulls(
        &parsed,
        &[
            "name",
            "cost_per_minute_usd",
            "sla_penalty_per_hour_usd",
            "affected_users_estimate",
        ],
    )?;
    let mut changed: Vec<&str> = Vec::new();
    let mut new_name: Option<String> = None;
    let mut new_service_id: Option<Option<i32>> = None;
    let mut new_cost: Option<f64> = None;
    let mut new_sla: Option<f64> = None;
    let mut new_affected: Option<i32> = None;
    if field_present(&parsed, "name") {
        new_name = Some(req_string_len(&parsed, "name", 1, 120)?);
        changed.push("name");
    }
    if field_present(&parsed, "service_id") {
        new_service_id = Some(opt_nullable_int(&parsed, "service_id")?);
        changed.push("service_id");
    }
    if field_present(&parsed, "cost_per_minute_usd") {
        new_cost = Some(req_float_range(
            &parsed,
            "cost_per_minute_usd",
            Some(0.0),
            None,
            Some(1_000_000.0),
        )?);
        changed.push("cost_per_minute_usd");
    }
    if field_present(&parsed, "sla_penalty_per_hour_usd") {
        new_sla = Some(req_float_range(
            &parsed,
            "sla_penalty_per_hour_usd",
            Some(0.0),
            None,
            Some(1_000_000.0),
        )?);
        changed.push("sla_penalty_per_hour_usd");
    }
    if field_present(&parsed, "affected_users_estimate") {
        new_affected = Some(req_int_range(
            &parsed,
            "affected_users_estimate",
            Some(0),
            Some(1_000_000_000),
        )? as i32);
        changed.push("affected_users_estimate");
    }
    changed.sort_unstable();

    let pool = state.require_pool()?;
    let mut tx = begin(pool).await?;
    if let Some(Some(service_id)) = new_service_id {
        validate_service_tx(&mut tx, org_id, Some(service_id)).await?;
    }
    let mut row = get_org_profile_tx(&mut tx, org_id, profile_id).await?;
    if let Some(v) = new_name {
        row.name = v;
    }
    if let Some(v) = new_service_id {
        row.service_id = v;
    }
    if let Some(v) = new_cost {
        row.cost_per_minute_usd = v;
    }
    if let Some(v) = new_sla {
        row.sla_penalty_per_hour_usd = v;
    }
    if let Some(v) = new_affected {
        row.affected_users_estimate = v;
    }
    sqlx::query(
        "UPDATE service_cost_profiles SET service_id = $1, name = $2, \
         cost_per_minute_usd = $3, sla_penalty_per_hour_usd = $4, \
         affected_users_estimate = $5 WHERE id = $6",
    )
    .bind(row.service_id)
    .bind(&row.name)
    .bind(row.cost_per_minute_usd)
    .bind(row.sla_penalty_per_hour_usd)
    .bind(row.affected_users_estimate)
    .bind(row.id)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org_id,
        "cost_profile.update",
        "cost_profile",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "name": row.name,
            "changed": changed,
        })),
        request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(profile_read(&row)))
}

#[utoipa::path(
    delete,
    path = "/api/v1/cost-profiles/{profile_id}",
    operation_id = "delete_cost_profile",
    params(("profile_id" = i32, Path, description = "Cost profile id")),
    responses(
        (status = 204, description = "Deleted"),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 404, description = "Cost profile not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn delete_cost_profile(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    Path(profile_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<StatusCode, ApiError> {
    require_writer(&membership).await?;
    let org_id = membership.membership.org_id;
    let pool = state.require_pool()?;
    let mut tx = begin(pool).await?;
    let row = get_org_profile_tx(&mut tx, org_id, profile_id).await?;
    record_audit(
        &mut *tx,
        org_id,
        "cost_profile.delete",
        "cost_profile",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({ "name": row.name })),
        request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts).as_deref(),
    )
    .await?;
    sqlx::query("DELETE FROM service_cost_profiles WHERE id = $1")
        .bind(row.id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}
