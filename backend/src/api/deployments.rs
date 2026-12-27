//! Port of `backend/app/api/v1/deployments.py` (V9.1).
//!
//! Org-scoped CRUD for deployment/release change events plus incident
//! correlation: deployments within `window_minutes` before an incident
//! started, narrowed to the incident monitor's catalog services (plus
//! service-less deployments) when linked.

use std::collections::HashMap;
use std::net::SocketAddr;

use axum::extract::{ConnectInfo, Path, Query, State};
use axum::http::{HeaderMap, StatusCode};
use axum::response::IntoResponse;
use chrono::{DateTime, Duration, Utc};
use serde::Serialize;
use serde_json::{json, Value};
use sqlx::FromRow;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::deps::CurrentMembership;
use crate::api::monitors::require_writer;
use crate::api::validation::{
    as_object, field_present, opt_datetime, opt_string_len, parse_json_body, reject_explicit_nulls,
    req_enum, req_string_len, validation_error,
};
use crate::error::ApiError;
use crate::state::AppState;

const DEPLOYMENT_STATUSES: [&str; 4] = ["succeeded", "failed", "in_progress", "rolled_back"];

fn audit_ip(
    headers: &HeaderMap,
    peer: SocketAddr,
    state: &std::sync::Arc<AppState>,
) -> Option<String> {
    request_client_ip(headers, Some(peer), &state.config.trusted_proxy_hosts)
}

fn loc(field: &str) -> Vec<Value> {
    vec![json!("query"), json!(field)]
}

#[derive(Debug, Clone, Serialize, FromRow)]
pub(crate) struct DeploymentRow {
    pub id: i32,
    pub org_id: i32,
    pub service_id: Option<i32>,
    pub environment: String,
    pub version: String,
    pub commit_sha: Option<String>,
    pub summary: Option<String>,
    pub deployed_by: Option<String>,
    pub status: String,
    pub deployed_at: DateTime<Utc>,
}

#[derive(Debug, Serialize)]
pub(crate) struct DeploymentCorrelateResponse {
    pub incident_id: i32,
    pub incident_title: String,
    pub incident_started_at: DateTime<Utc>,
    pub window_minutes: i32,
    pub window_start: DateTime<Utc>,
    pub deployments: Vec<DeploymentRow>,
}

const DEPLOYMENT_COLUMNS: &str = "id, org_id, service_id, environment, version, \
    commit_sha, summary, deployed_by, status, deployed_at";

async fn fetch_org_deployment(
    pool: &sqlx::PgPool,
    org_id: i32,
    deployment_id: i32,
) -> Result<DeploymentRow, ApiError> {
    sqlx::query_as(sqlx::AssertSqlSafe(format!(
        "SELECT {DEPLOYMENT_COLUMNS} FROM deployments WHERE id = $1 AND org_id = $2"
    )))
    .bind(deployment_id)
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Deployment not found"))
}

async fn validate_service(
    pool: &sqlx::PgPool,
    org_id: i32,
    service_id: Option<i32>,
) -> Result<(), ApiError> {
    let Some(service_id) = service_id else {
        return Ok(());
    };
    let found: bool =
        sqlx::query_scalar("SELECT EXISTS(SELECT 1 FROM services WHERE id = $1 AND org_id = $2)")
            .bind(service_id)
            .bind(org_id)
            .fetch_one(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
    if found {
        Ok(())
    } else {
        Err(ApiError::not_found("Service not found"))
    }
}

fn parse_query_int(
    params: &HashMap<String, String>,
    field: &str,
    default: Option<i32>,
    ge: Option<i32>,
    le: Option<i32>,
) -> Result<Option<i32>, ApiError> {
    let Some(raw) = params.get(field) else {
        return Ok(default);
    };
    let value: i32 = raw.parse().map_err(|_| {
        validation_error(loc(field), "Input should be a valid integer", "int_parsing")
    })?;
    if let Some(min) = ge {
        if value < min {
            return Err(validation_error(
                loc(field),
                &format!("Input should be greater than or equal to {min}"),
                "greater_than_or_equal",
            ));
        }
    }
    if let Some(max) = le {
        if value > max {
            return Err(validation_error(
                loc(field),
                &format!("Input should be less than or equal to {max}"),
                "less_than_or_equal",
            ));
        }
    }
    Ok(Some(value))
}

#[utoipa::path(
    get,
    path = "/api/v1/deployments",
    operation_id = "list_deployments",
    responses(
        (status = 200, description = "List deployments"),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_deployments(
    State(state): State<std::sync::Arc<AppState>>,
    Query(params): Query<HashMap<String, String>>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    let environment = params.get("environment").cloned();
    let service_id = parse_query_int(&params, "service_id", None, None, None)?;
    let pool = state.require_pool()?;
    let rows = if environment.is_some() && service_id.is_some() {
        sqlx::query_as::<_, DeploymentRow>(sqlx::AssertSqlSafe(format!(
            "SELECT {DEPLOYMENT_COLUMNS} FROM deployments WHERE org_id = $1 \
             AND environment = $2 AND service_id = $3 ORDER BY deployed_at DESC, id DESC"
        )))
        .bind(membership.membership.org_id)
        .bind(environment.as_deref().unwrap_or_default())
        .bind(service_id.unwrap_or_default())
        .fetch_all(pool)
        .await
    } else if let Some(environment) = environment {
        sqlx::query_as::<_, DeploymentRow>(sqlx::AssertSqlSafe(format!(
            "SELECT {DEPLOYMENT_COLUMNS} FROM deployments WHERE org_id = $1 \
             AND environment = $2 ORDER BY deployed_at DESC, id DESC"
        )))
        .bind(membership.membership.org_id)
        .bind(&environment)
        .fetch_all(pool)
        .await
    } else if let Some(service_id) = service_id {
        sqlx::query_as::<_, DeploymentRow>(sqlx::AssertSqlSafe(format!(
            "SELECT {DEPLOYMENT_COLUMNS} FROM deployments WHERE org_id = $1 \
             AND service_id = $2 ORDER BY deployed_at DESC, id DESC"
        )))
        .bind(membership.membership.org_id)
        .bind(service_id)
        .fetch_all(pool)
        .await
    } else {
        sqlx::query_as::<_, DeploymentRow>(sqlx::AssertSqlSafe(format!(
            "SELECT {DEPLOYMENT_COLUMNS} FROM deployments WHERE org_id = $1 \
             ORDER BY deployed_at DESC, id DESC"
        )))
        .bind(membership.membership.org_id)
        .fetch_all(pool)
        .await
    }
    .map_err(|_| ApiError::Internal)?;
    Ok(axum::Json(rows))
}

#[utoipa::path(
    post,
    path = "/api/v1/deployments",
    operation_id = "create_deployment",
    request_body(content = serde_json::Value, description = "Create deployment request"),
    responses(
        (status = 200, description = "Create deployment"),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_deployment(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    body: axum::body::Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let parsed = parse_json_body(&body)?;
    let version = req_string_len(&parsed, "version", 1, 120)?;
    let environment = if field_present(&parsed, "environment") {
        match as_object(&parsed)?.get("environment") {
            Some(Value::Null) => {
                return Err(validation_error(
                    vec![json!("body"), json!("environment")],
                    "Input should be a valid string",
                    "string_type",
                ))
            }
            _ => req_string_len(&parsed, "environment", 1, 50)?,
        }
    } else {
        "production".to_string()
    };
    let service_id = match as_object(&parsed)?.get("service_id") {
        None | Some(Value::Null) => None,
        Some(value) => Some(crate::api::validation::as_integer(value, "service_id")? as i32),
    };
    let commit_sha = opt_string_len(&parsed, "commit_sha", None, Some(64))?;
    let summary = opt_string_len(&parsed, "summary", None, Some(4000))?;
    let deployed_by = opt_string_len(&parsed, "deployed_by", None, Some(255))?;
    let status = if field_present(&parsed, "status") {
        req_enum(&parsed, "status", &DEPLOYMENT_STATUSES)?
    } else {
        "succeeded".to_string()
    };
    let deployed_at = opt_datetime(&parsed, "deployed_at")?.unwrap_or_else(Utc::now);
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    validate_service(pool, org_id, service_id).await?;
    let mut tx = begin(pool).await?;
    let deployment_id: i32 = sqlx::query_scalar(
        "INSERT INTO deployments \
         (org_id, service_id, environment, version, commit_sha, summary, deployed_by, \
          status, deployed_at) \
         VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9) RETURNING id",
    )
    .bind(org_id)
    .bind(service_id)
    .bind(&environment)
    .bind(&version)
    .bind(&commit_sha)
    .bind(&summary)
    .bind(&deployed_by)
    .bind(&status)
    .bind(deployed_at)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org_id,
        "deployment.create",
        "deployment",
        Some(&deployment_id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "version": version,
            "environment": environment,
            "service_id": service_id,
            "status": status,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok((
        StatusCode::CREATED,
        axum::Json(fetch_org_deployment(pool, org_id, deployment_id).await?),
    ))
}

#[utoipa::path(
    get,
    path = "/api/v1/deployments/correlate/{incident_id}",
    operation_id = "correlate_deployments",
    params(
        ("incident_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Correlate deployments"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn correlate_deployments(
    State(state): State<std::sync::Arc<AppState>>,
    Path(incident_id): Path<i32>,
    Query(params): Query<HashMap<String, String>>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    let window_minutes =
        parse_query_int(&params, "window_minutes", Some(60), Some(1), Some(10_080))?.unwrap_or(60);
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let incident: Option<(String, Option<DateTime<Utc>>, Option<i32>)> = sqlx::query_as(
        "SELECT title, started_at, monitor_id FROM incidents WHERE id = $1 AND org_id = $2",
    )
    .bind(incident_id)
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let Some((title, started_at, monitor_id)) = incident else {
        return Err(ApiError::not_found("Incident not found"));
    };
    let started_at = started_at.ok_or(ApiError::Internal)?;
    let window_start = started_at - Duration::minutes(i64::from(window_minutes));
    let service_ids: Vec<i32> = if let Some(monitor_id) = monitor_id {
        sqlx::query_scalar("SELECT service_id FROM service_monitors WHERE monitor_id = $1")
            .bind(monitor_id)
            .fetch_all(pool)
            .await
            .map_err(|_| ApiError::Internal)?
    } else {
        Vec::new()
    };
    let rows = if service_ids.is_empty() {
        sqlx::query_as::<_, DeploymentRow>(sqlx::AssertSqlSafe(format!(
            "SELECT {DEPLOYMENT_COLUMNS} FROM deployments WHERE org_id = $1 \
             AND deployed_at >= $2 AND deployed_at <= $3 ORDER BY deployed_at DESC, id DESC"
        )))
        .bind(org_id)
        .bind(window_start)
        .bind(started_at)
        .fetch_all(pool)
        .await
    } else {
        sqlx::query_as::<_, DeploymentRow>(sqlx::AssertSqlSafe(format!(
            "SELECT {DEPLOYMENT_COLUMNS} FROM deployments WHERE org_id = $1 \
             AND deployed_at >= $2 AND deployed_at <= $3 \
             AND (service_id IS NULL OR service_id = ANY($4)) \
             ORDER BY deployed_at DESC, id DESC"
        )))
        .bind(org_id)
        .bind(window_start)
        .bind(started_at)
        .bind(&service_ids)
        .fetch_all(pool)
        .await
    }
    .map_err(|_| ApiError::Internal)?;
    Ok(axum::Json(DeploymentCorrelateResponse {
        incident_id,
        incident_title: title,
        incident_started_at: started_at,
        window_minutes,
        window_start,
        deployments: rows,
    }))
}

#[utoipa::path(
    get,
    path = "/api/v1/deployments/{deployment_id}",
    operation_id = "get_deployment",
    params(
        ("deployment_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Get deployment"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn get_deployment(
    State(state): State<std::sync::Arc<AppState>>,
    Path(deployment_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    let pool = state.require_pool()?;
    Ok(axum::Json(
        fetch_org_deployment(pool, membership.membership.org_id, deployment_id).await?,
    ))
}

#[utoipa::path(
    patch,
    path = "/api/v1/deployments/{deployment_id}",
    operation_id = "update_deployment",
    params(
        ("deployment_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Update deployment request"),
    responses(
        (status = 200, description = "Update deployment"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn update_deployment(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(deployment_id): Path<i32>,
    membership: CurrentMembership,
    body: axum::body::Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let parsed = parse_json_body(&body)?;
    reject_explicit_nulls(
        &parsed,
        &["version", "environment", "status", "deployed_at"],
    )?;
    let obj = as_object(&parsed)?;
    let version = if field_present(&parsed, "version") {
        opt_string_len(&parsed, "version", Some(1), Some(120))?
    } else {
        None
    };
    let environment = if field_present(&parsed, "environment") {
        opt_string_len(&parsed, "environment", Some(1), Some(50))?
    } else {
        None
    };
    let service_id = if field_present(&parsed, "service_id") {
        match obj.get("service_id") {
            Some(Value::Null) => Some(None),
            Some(value) => Some(Some(
                crate::api::validation::as_integer(value, "service_id")? as i32,
            )),
            None => None,
        }
    } else {
        None
    };
    let commit_sha = if field_present(&parsed, "commit_sha") {
        opt_string_len(&parsed, "commit_sha", None, Some(64)).map(Some)?
    } else {
        None
    };
    let summary = if field_present(&parsed, "summary") {
        opt_string_len(&parsed, "summary", None, Some(4000)).map(Some)?
    } else {
        None
    };
    let deployed_by = if field_present(&parsed, "deployed_by") {
        opt_string_len(&parsed, "deployed_by", None, Some(255)).map(Some)?
    } else {
        None
    };
    let status = if field_present(&parsed, "status") {
        Some(crate::api::validation::req_enum(
            &parsed,
            "status",
            &DEPLOYMENT_STATUSES,
        )?)
    } else {
        None
    };
    let deployed_at = if field_present(&parsed, "deployed_at") {
        opt_datetime(&parsed, "deployed_at").map(Some)?
    } else {
        None
    };
    let mut changed: Vec<&str> = obj.keys().map(String::as_str).collect();
    changed.sort_unstable();
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let current = fetch_org_deployment(pool, org_id, deployment_id).await?;
    if let Some(service) = service_id {
        validate_service(pool, org_id, service).await?;
    }
    let mut tx = begin(pool).await?;
    sqlx::query(
        "UPDATE deployments SET \
         version = CASE WHEN $2 THEN $3 ELSE version END, \
         environment = CASE WHEN $4 THEN $5 ELSE environment END, \
         service_id = CASE WHEN $6 THEN $7 ELSE service_id END, \
         commit_sha = CASE WHEN $8 THEN $9 ELSE commit_sha END, \
         summary = CASE WHEN $10 THEN $11 ELSE summary END, \
         deployed_by = CASE WHEN $12 THEN $13 ELSE deployed_by END, \
         status = CASE WHEN $14 THEN $15 ELSE status END, \
         deployed_at = CASE WHEN $16 THEN $17 ELSE deployed_at END \
         WHERE id = $1 AND org_id = $18",
    )
    .bind(deployment_id)
    .bind(version.is_some())
    .bind(&version)
    .bind(environment.is_some())
    .bind(&environment)
    .bind(service_id.is_some())
    .bind(service_id.flatten())
    .bind(commit_sha.is_some())
    .bind(commit_sha.flatten())
    .bind(summary.is_some())
    .bind(summary.flatten())
    .bind(deployed_by.is_some())
    .bind(deployed_by.flatten())
    .bind(status.is_some())
    .bind(&status)
    .bind(deployed_at.is_some())
    .bind(deployed_at)
    .bind(org_id)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    let new_version = version.clone().unwrap_or_else(|| current.version.clone());
    record_audit(
        &mut *tx,
        org_id,
        "deployment.update",
        "deployment",
        Some(&deployment_id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({ "version": new_version, "changed": changed })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(axum::Json(
        fetch_org_deployment(pool, org_id, deployment_id).await?,
    ))
}

#[utoipa::path(
    delete,
    path = "/api/v1/deployments/{deployment_id}",
    operation_id = "delete_deployment",
    params(
        ("deployment_id" = i32, Path),
    ),
    responses(
        (status = 204, description = "Delete deployment"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn delete_deployment(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(deployment_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let current = fetch_org_deployment(pool, org_id, deployment_id).await?;
    let mut tx = begin(pool).await?;
    sqlx::query("DELETE FROM deployments WHERE id = $1 AND org_id = $2")
        .bind(deployment_id)
        .bind(org_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org_id,
        "deployment.delete",
        "deployment",
        Some(&deployment_id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({ "version": current.version })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}
