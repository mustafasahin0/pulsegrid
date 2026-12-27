//! Tracked-certificate inventory, ported from
//! `backend/app/api/v1/certificates.py` (V9.2). Tracking parameters
//! (hostname, port, warn threshold) are CRUD; the observed snapshot
//! and derived `status` are written only by `record-check`.

use std::net::SocketAddr;
use std::sync::Arc;

use axum::{
    body::Bytes,
    extract::{ConnectInfo, Path, Query, State},
    http::{HeaderMap, StatusCode},
    Json,
};
use chrono::{DateTime, NaiveDateTime, Utc};
use serde::Serialize;
use serde_json::{json, Map, Value};
use sqlx::{FromRow, PgPool, Postgres, QueryBuilder};
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::deps::CurrentMembership;
use crate::api::monitors::require_writer;
use crate::api::validation::{
    as_integer, as_object, field_present, parse_json_body, req_string_len, validation_error,
};
use crate::error::ApiError;
use crate::state::AppState;

fn loc(field: &str) -> Vec<Value> {
    vec![json!("body"), json!(field)]
}

const NOT_FOUND: &str = "Certificate not found";
const COLUMNS: &str = "id, org_id, hostname, port, issuer, subject, expires_at, \
     warn_days_before, status, last_checked_at, created_at";

#[derive(Debug, Clone, FromRow)]
struct CertificateRow {
    id: i32,
    org_id: i32,
    hostname: String,
    port: i32,
    issuer: Option<String>,
    subject: Option<String>,
    expires_at: Option<DateTime<Utc>>,
    warn_days_before: i32,
    status: String,
    last_checked_at: Option<DateTime<Utc>>,
    created_at: DateTime<Utc>,
}

#[derive(Serialize, ToSchema)]
pub(crate) struct CertificateRead {
    id: i32,
    org_id: i32,
    hostname: String,
    port: i32,
    issuer: Option<String>,
    subject: Option<String>,
    expires_at: Option<DateTime<Utc>>,
    warn_days_before: i32,
    status: String,
    last_checked_at: Option<DateTime<Utc>>,
    created_at: DateTime<Utc>,
}

fn certificate_read(row: &CertificateRow) -> CertificateRead {
    CertificateRead {
        id: row.id,
        org_id: row.org_id,
        hostname: row.hostname.clone(),
        port: row.port,
        issuer: row.issuer.clone(),
        subject: row.subject.clone(),
        expires_at: row.expires_at,
        warn_days_before: row.warn_days_before,
        status: row.status.clone(),
        last_checked_at: row.last_checked_at,
        created_at: row.created_at,
    }
}

async fn get_org_certificate(
    pool: &PgPool,
    org_id: i32,
    certificate_id: i32,
) -> Result<CertificateRow, ApiError> {
    sqlx::query_as::<_, CertificateRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {COLUMNS} FROM tracked_certificates WHERE id = $1 AND org_id = $2"
    )))
    .bind(certificate_id)
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found(NOT_FOUND))
}

fn int_or_default(
    body: &Value,
    field: &str,
    default: i32,
    min: i64,
    max: i64,
) -> Result<i32, ApiError> {
    let Some(value) = body.get(field) else {
        return Ok(default);
    };
    let parsed = as_integer(value, field)?;
    if parsed < min {
        return Err(validation_error(
            loc(field),
            &format!("Input should be greater than or equal to {min}"),
            "greater_than_or_equal",
        ));
    }
    if parsed > max {
        return Err(validation_error(
            loc(field),
            &format!("Input should be less than or equal to {max}"),
            "less_than_or_equal",
        ));
    }
    Ok(parsed as i32)
}

#[utoipa::path(
    get,
    path = "/api/v1/certificates",
    operation_id = "list_certificates",
    responses(
        (status = 200, description = "List certificates", body = Vec<CertificateRead>),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_certificates(
    State(state): State<Arc<AppState>>,
    Query(params): Query<Map<String, Value>>,
    membership: CurrentMembership,
) -> Result<Json<Vec<CertificateRead>>, ApiError> {
    let pool = state.require_pool()?;
    let status_filter = params.get("status").and_then(Value::as_str);
    let rows = match status_filter {
        Some(status) => sqlx::query_as::<_, CertificateRow>(sqlx::AssertSqlSafe(format!(
            "SELECT {COLUMNS} FROM tracked_certificates \
             WHERE org_id = $1 AND status = $2 ORDER BY hostname, id"
        )))
        .bind(membership.membership.org_id)
        .bind(status)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?,
        None => sqlx::query_as::<_, CertificateRow>(sqlx::AssertSqlSafe(format!(
            "SELECT {COLUMNS} FROM tracked_certificates \
             WHERE org_id = $1 ORDER BY hostname, id"
        )))
        .bind(membership.membership.org_id)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?,
    };
    Ok(Json(rows.iter().map(certificate_read).collect()))
}

#[utoipa::path(
    post,
    path = "/api/v1/certificates",
    operation_id = "create_certificate",
    request_body(content = serde_json::Value, description = "Create certificate request"),
    responses(
        (status = 201, description = "Create certificate", body = CertificateRead),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_certificate(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    body_bytes: Bytes,
) -> Result<(StatusCode, Json<CertificateRead>), ApiError> {
    require_writer(&membership).await?;
    let body = parse_json_body(&body_bytes)?;
    let hostname = req_string_len(&body, "hostname", 1, 255)?;
    let port = int_or_default(&body, "port", 443, 1, 65_535)?;
    let warn_days_before = int_or_default(&body, "warn_days_before", 30, 0, 365)?;
    let org_id = membership.membership.org_id;
    let pool = state.require_pool()?;
    let mut tx = begin(pool).await?;
    let created = sqlx::query_as::<_, CertificateRow>(sqlx::AssertSqlSafe(format!(
        "INSERT INTO tracked_certificates (org_id, hostname, port, warn_days_before) \
         VALUES ($1, $2, $3, $4) RETURNING {COLUMNS}"
    )))
    .bind(org_id)
    .bind(&hostname)
    .bind(port)
    .bind(warn_days_before)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    let ip = request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts);
    record_audit(
        &mut *tx,
        org_id,
        "certificate.create",
        "certificate",
        Some(&created.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "hostname": created.hostname,
            "port": created.port,
            "warn_days_before": created.warn_days_before,
        })),
        ip.as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok((StatusCode::CREATED, Json(certificate_read(&created))))
}

#[utoipa::path(
    get,
    path = "/api/v1/certificates/expiring",
    operation_id = "list_expiring_certificates",
    responses(
        (status = 200, description = "List expiring certificates", body = Vec<CertificateRead>),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_expiring_certificates(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<Json<Vec<CertificateRead>>, ApiError> {
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, CertificateRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {COLUMNS} FROM tracked_certificates \
         WHERE org_id = $1 AND status IN ('expired', 'expiring_soon') \
         ORDER BY (expires_at IS NULL), expires_at, id"
    )))
    .bind(membership.membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(rows.iter().map(certificate_read).collect()))
}

#[utoipa::path(
    get,
    path = "/api/v1/certificates/{certificate_id}",
    operation_id = "get_certificate",
    params(
        ("certificate_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Get certificate", body = CertificateRead),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn get_certificate(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(certificate_id): Path<i32>,
) -> Result<Json<CertificateRead>, ApiError> {
    let pool = state.require_pool()?;
    let row = get_org_certificate(pool, membership.membership.org_id, certificate_id).await?;
    Ok(Json(certificate_read(&row)))
}

#[utoipa::path(
    patch,
    path = "/api/v1/certificates/{certificate_id}",
    operation_id = "update_certificate",
    params(
        ("certificate_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Update certificate request"),
    responses(
        (status = 200, description = "Update certificate", body = CertificateRead),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn update_certificate(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(certificate_id): Path<i32>,
    body_bytes: Bytes,
) -> Result<Json<CertificateRead>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let current = get_org_certificate(pool, org_id, certificate_id).await?;
    let body = parse_json_body(&body_bytes)?;
    let obj = as_object(&body)?;

    let mut updates: Vec<(&str, Value)> = Vec::new();
    if field_present(&body, "hostname") {
        let value = obj.get("hostname").expect("field_present checked");
        if value.is_null() {
            return Err(ApiError::unprocessable("hostname cannot be null"));
        }
        let text = value.as_str().ok_or_else(|| {
            validation_error(
                loc("hostname"),
                "Input should be a valid string",
                "string_type",
            )
        })?;
        if text.is_empty() {
            return Err(validation_error(
                loc("hostname"),
                "String should have at least 1 character",
                "string_too_short",
            ));
        }
        if text.len() > 255 {
            return Err(validation_error(
                loc("hostname"),
                "String should have at most 255 characters",
                "string_too_long",
            ));
        }
        updates.push(("hostname", Value::String(text.to_string())));
    }
    for (field, min, max) in [
        ("port", 1_i64, 65_535_i64),
        ("warn_days_before", 0_i64, 365_i64),
    ] {
        if field_present(&body, field) {
            let value = obj.get(field).expect("field_present checked");
            if value.is_null() {
                return Err(ApiError::unprocessable(format!("{field} cannot be null")));
            }
            let parsed = as_integer(value, field)?;
            if parsed < min {
                return Err(validation_error(
                    loc(field),
                    &format!("Input should be greater than or equal to {min}"),
                    "greater_than_or_equal",
                ));
            }
            if parsed > max {
                return Err(validation_error(
                    loc(field),
                    &format!("Input should be less than or equal to {max}"),
                    "less_than_or_equal",
                ));
            }
            updates.push((field, Value::Number(parsed.into())));
        }
    }

    let mut tx = begin(pool).await?;
    let mut updated = current.clone();
    if !updates.is_empty() {
        let mut qb = QueryBuilder::<Postgres>::new("UPDATE tracked_certificates SET ");
        let mut first = true;
        for (field, value) in &updates {
            if !first {
                qb.push(", ");
            }
            first = false;
            qb.push(*field).push(" = ");
            match value {
                Value::String(text) => qb.push_bind(text.clone()),
                Value::Number(n) => qb.push_bind(n.as_i64().unwrap_or_default()),
                _ => unreachable!("updates only carry strings or integers"),
            };
        }
        qb.push(" WHERE id = ").push_bind(certificate_id);
        qb.push(" AND org_id = ").push_bind(org_id);
        qb.push(format!(" RETURNING {COLUMNS}"));
        updated = qb
            .build_query_as::<CertificateRow>()
            .fetch_optional(&mut *tx)
            .await
            .map_err(|_| ApiError::Internal)?
            .ok_or_else(|| ApiError::not_found(NOT_FOUND))?;
    }
    let mut changed: Vec<&str> = updates.iter().map(|(field, _)| *field).collect();
    changed.sort_unstable();
    let ip = request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts);
    record_audit(
        &mut *tx,
        org_id,
        "certificate.update",
        "certificate",
        Some(&updated.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({ "hostname": updated.hostname, "changed": changed })),
        ip.as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(certificate_read(&updated)))
}

#[utoipa::path(
    delete,
    path = "/api/v1/certificates/{certificate_id}",
    operation_id = "delete_certificate",
    params(
        ("certificate_id" = i32, Path),
    ),
    responses(
        (status = 204, description = "Delete certificate"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn delete_certificate(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(certificate_id): Path<i32>,
) -> Result<StatusCode, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let certificate = get_org_certificate(pool, org_id, certificate_id).await?;
    let mut tx = begin(pool).await?;
    let ip = request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts);
    record_audit(
        &mut *tx,
        org_id,
        "certificate.delete",
        "certificate",
        Some(&certificate.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({ "hostname": certificate.hostname })),
        ip.as_deref(),
    )
    .await?;
    sqlx::query("DELETE FROM tracked_certificates WHERE id = $1 AND org_id = $2")
        .bind(certificate_id)
        .bind(org_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

fn parse_datetime(field: &str, value: &Value) -> Result<DateTime<Utc>, ApiError> {
    let text = value.as_str().ok_or_else(|| {
        validation_error(
            loc(field),
            "Input should be a valid datetime",
            "datetime_type",
        )
    })?;
    if let Ok(parsed) = DateTime::parse_from_rfc3339(text) {
        return Ok(parsed.with_timezone(&Utc));
    }
    // Naive datetimes are normalized to UTC, mirroring Python.
    for pattern in [
        "%Y-%m-%dT%H:%M:%S%.f",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M:%S%.f",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d",
    ] {
        if let Ok(naive) = NaiveDateTime::parse_from_str(text, pattern) {
            return Ok(DateTime::from_naive_utc_and_offset(naive, Utc));
        }
    }
    Err(validation_error(
        loc(field),
        &format!("Input should be a valid datetime, got: {text:?}"),
        "datetime_parsing",
    ))
}

fn compute_status(expires_at: Option<DateTime<Utc>>, warn_days_before: i32) -> Option<String> {
    let expires_at = expires_at?;
    let now = Utc::now();
    if expires_at <= now {
        Some("expired".to_string())
    } else if expires_at <= now + chrono::Duration::days(warn_days_before as i64) {
        Some("expiring_soon".to_string())
    } else {
        Some("valid".to_string())
    }
}

#[utoipa::path(
    post,
    path = "/api/v1/certificates/{certificate_id}/record-check",
    operation_id = "record_certificate_check",
    params(
        ("certificate_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Record certificate check request"),
    responses(
        (status = 201, description = "Record certificate check", body = CertificateRead),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn record_certificate_check(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(certificate_id): Path<i32>,
    body_bytes: Bytes,
) -> Result<Json<CertificateRead>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let mut current = get_org_certificate(pool, org_id, certificate_id).await?;
    let body = parse_json_body(&body_bytes)?;
    let obj = as_object(&body)?;

    if field_present(&body, "issuer") {
        let value = obj.get("issuer").expect("field_present checked");
        current.issuer = match value {
            Value::Null => None,
            Value::String(text) if text.len() <= 255 => Some(text.clone()),
            Value::String(_) => {
                return Err(validation_error(
                    loc("issuer"),
                    "String should have at most 255 characters",
                    "string_too_long",
                ));
            }
            _ => {
                return Err(validation_error(
                    loc("issuer"),
                    "Input should be a valid string",
                    "string_type",
                ));
            }
        };
    }
    if field_present(&body, "subject") {
        let value = obj.get("subject").expect("field_present checked");
        current.subject = match value {
            Value::Null => None,
            Value::String(text) if text.len() <= 255 => Some(text.clone()),
            Value::String(_) => {
                return Err(validation_error(
                    loc("subject"),
                    "String should have at most 255 characters",
                    "string_too_long",
                ));
            }
            _ => {
                return Err(validation_error(
                    loc("subject"),
                    "Input should be a valid string",
                    "string_type",
                ));
            }
        };
    }
    if field_present(&body, "expires_at") {
        let value = obj.get("expires_at").expect("field_present checked");
        current.expires_at = match value {
            Value::Null => None,
            _ => Some(parse_datetime("expires_at", value)?),
        };
    }
    if let Some(status) = compute_status(current.expires_at, current.warn_days_before) {
        current.status = status;
    }
    current.last_checked_at = Some(Utc::now());

    let mut tx = begin(pool).await?;
    let updated = sqlx::query_as::<_, CertificateRow>(sqlx::AssertSqlSafe(format!(
        "UPDATE tracked_certificates SET issuer = $2, subject = $3, expires_at = $4, \
         status = $5, last_checked_at = $6 WHERE id = $1 AND org_id = $7 RETURNING {COLUMNS}"
    )))
    .bind(certificate_id)
    .bind(&current.issuer)
    .bind(&current.subject)
    .bind(current.expires_at)
    .bind(&current.status)
    .bind(current.last_checked_at)
    .bind(org_id)
    .fetch_optional(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found(NOT_FOUND))?;
    let ip = request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts);
    record_audit(
        &mut *tx,
        org_id,
        "certificate.check",
        "certificate",
        Some(&updated.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "hostname": updated.hostname,
            "status": updated.status,
            "expires_at": updated.expires_at.map(|d| d.to_rfc3339()),
        })),
        ip.as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(certificate_read(&updated)))
}
