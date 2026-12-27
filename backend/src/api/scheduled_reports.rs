//! Port of `backend/app/api/v1/scheduled_reports.py` (V7.4).
//!
//! CRUD for recurring report definitions plus the on-demand run endpoint.
//! Runs compute a live digest via [`crate::core::reports::compute_report_digest`]
//! over the cadence's trailing period, render it with
//! [`crate::core::reports::render_report_email`], record a `report_runs`
//! row and stamp `last_sent_at`. Mutations are writer-gated and audited,
//! mirroring Python. The digest is computed on the pool before the write
//! transaction opens, since `compute_report_digest` needs a `'static`
//! executor.
//!
//! Delivery: the Rust service has no SMTP transport/config yet, so
//! [`deliver_report_email`] mirrors Python's `send_email_alert` dev
//! fallback — log the rendered email and report success. That keeps
//! issue #126's "record the run only after delivery" ordering intact
//! once a real transport lands.

use std::collections::HashMap;
use std::net::SocketAddr;
use std::sync::Arc;

use axum::{
    body::Bytes,
    extract::{ConnectInfo, Path, Query, State},
    http::{HeaderMap, StatusCode},
    Json,
};
use chrono::{DateTime, Utc};
use serde::Serialize;
use serde_json::{json, Value};
use sqlx::{FromRow, PgPool};
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::monitors::require_writer;
use crate::api::validation::{
    as_object, field_present, opt_bool, parse_json_body, reject_explicit_nulls, req_enum,
    req_string_len, validation_error,
};
use crate::core::reports::{compute_report_digest, render_report_email, report_period};
use crate::error::ApiError;
use crate::state::AppState;

use super::deps::CurrentMembership;

const CADENCES: &[&str] = &["daily", "weekly", "monthly"];
const REPORT_TYPES: &[&str] = &["uptime_summary", "slo_compliance", "incident_digest"];

const REPORT_COLUMNS: &str =
    "id, org_id, name, cadence, report_type, recipients_json, is_active, last_sent_at, created_at";
const RUN_COLUMNS: &str =
    "id, report_id, period_start, period_end, summary_json, status, created_at";

#[derive(Debug, FromRow)]
struct ScheduledReportRow {
    id: i32,
    org_id: i32,
    name: String,
    cadence: String,
    report_type: String,
    recipients_json: String,
    is_active: bool,
    last_sent_at: Option<DateTime<Utc>>,
    created_at: DateTime<Utc>,
}

#[derive(Debug, FromRow)]
struct ReportRunRow {
    id: i32,
    report_id: i32,
    period_start: DateTime<Utc>,
    period_end: DateTime<Utc>,
    summary_json: String,
    status: String,
    created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct ScheduledReportRead {
    pub id: i32,
    pub org_id: i32,
    pub name: String,
    pub cadence: String,
    pub report_type: String,
    pub recipients: Vec<String>,
    pub is_active: bool,
    pub last_sent_at: Option<DateTime<Utc>>,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct ReportRunRead {
    pub id: i32,
    pub report_id: i32,
    pub period_start: DateTime<Utc>,
    pub period_end: DateTime<Utc>,
    pub summary: Value,
    pub status: String,
    pub created_at: DateTime<Utc>,
}

fn parse_recipients_json(raw: &str) -> Vec<String> {
    serde_json::from_str::<Vec<String>>(raw).unwrap_or_default()
}

fn report_read(row: &ScheduledReportRow) -> ScheduledReportRead {
    ScheduledReportRead {
        id: row.id,
        org_id: row.org_id,
        name: row.name.clone(),
        cadence: row.cadence.clone(),
        report_type: row.report_type.clone(),
        recipients: parse_recipients_json(&row.recipients_json),
        is_active: row.is_active,
        last_sent_at: row.last_sent_at,
        created_at: row.created_at,
    }
}

fn run_read(row: &ReportRunRow) -> ReportRunRead {
    ReportRunRead {
        id: row.id,
        report_id: row.report_id,
        period_start: row.period_start,
        period_end: row.period_end,
        summary: serde_json::from_str(&row.summary_json).unwrap_or(Value::Null),
        status: row.status.clone(),
        created_at: row.created_at,
    }
}

async fn get_org_report(
    pool: &PgPool,
    org_id: i32,
    report_id: i32,
) -> Result<ScheduledReportRow, ApiError> {
    sqlx::query_as::<_, ScheduledReportRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {REPORT_COLUMNS} FROM scheduled_reports WHERE id = $1 AND org_id = $2"
    )))
    .bind(report_id)
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Scheduled report not found"))
}

async fn get_org_report_tx(
    executor: &mut sqlx::PgConnection,
    org_id: i32,
    report_id: i32,
) -> Result<ScheduledReportRow, ApiError> {
    sqlx::query_as::<_, ScheduledReportRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {REPORT_COLUMNS} FROM scheduled_reports WHERE id = $1 AND org_id = $2"
    )))
    .bind(report_id)
    .bind(org_id)
    .fetch_optional(executor)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Scheduled report not found"))
}

/// Validate a `recipients` array the way Pydantic's `list[EmailStr]`
/// would: every item a string, email-shaped. Python's EmailStr trims
/// and lowercases; the Rust port keeps the validated shape checks but
/// stores addresses as supplied, matching the digest email helper's
/// expectations.
fn parse_recipients(body: &Value) -> Result<Vec<String>, ApiError> {
    let Some(raw) = body.get("recipients") else {
        return Ok(Vec::new());
    };
    let Some(items) = raw.as_array() else {
        return Err(validation_error(
            vec![json!("body"), json!("recipients")],
            "Input should be a valid list",
            "list_type",
        ));
    };
    let mut out = Vec::with_capacity(items.len());
    for (idx, item) in items.iter().enumerate() {
        let Some(addr) = item.as_str() else {
            return Err(validation_error(
                vec![json!("body"), json!("recipients"), json!(idx)],
                "Input should be a valid string",
                "string_type",
            ));
        };
        let trimmed = addr.trim();
        if !valid_email_shape(trimmed) {
            return Err(validation_error(
                vec![json!("body"), json!("recipients"), json!(idx)],
                "value is not a valid email address",
                "value_error",
            ));
        }
        out.push(trimmed.to_string());
    }
    Ok(out)
}

fn valid_email_shape(value: &str) -> bool {
    if value.is_empty() || value.chars().any(|c| c.is_whitespace() || c.is_control()) {
        return false;
    }
    let mut parts = value.split('@');
    let (Some(local), Some(domain)) = (parts.next(), parts.next()) else {
        return false;
    };
    if parts.next().is_some() || local.is_empty() || domain.is_empty() {
        return false;
    }
    let labels: Vec<&str> = domain.split('.').collect();
    labels.len() >= 2 && labels.iter().all(|l| !l.is_empty())
}

fn parse_query_int(
    params: &HashMap<String, String>,
    field: &str,
    default: i64,
) -> Result<i64, ApiError> {
    let Some(raw) = params.get(field) else {
        return Ok(default);
    };
    raw.parse::<i64>().map_err(|_| {
        validation_error(
            vec![json!("query"), json!(field)],
            "Input should be a valid integer",
            "int_parsing",
        )
    })
}

fn query_param_error(field: &str, msg: &str, typ: &str) -> ApiError {
    validation_error(vec![json!("query"), json!(field)], msg, typ)
}

/// Log-only delivery mirroring Python's `send_email_alert` dev fallback
/// when SMTP is unconfigured. The Rust service has no SMTP transport yet,
/// so this always reports success — the run is recorded either way,
/// exactly as Python does when `smtp_host` is unset.
fn deliver_report_email(to_addrs: &[String], subject: &str, body: &str) -> bool {
    tracing::info!(
        "[report/email dev fallback — SMTP not configured] to={to_addrs:?} subject={subject:?} body_len={}",
        body.len()
    );
    true
}

#[utoipa::path(
    get,
    path = "/api/v1/scheduled-reports",
    operation_id = "list_scheduled_reports",
    responses(
        (status = 200, description = "Scheduled reports", body = [ScheduledReportRead]),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn list_scheduled_reports(
    State(state): State<Arc<AppState>>,
    CurrentMembership { membership, .. }: CurrentMembership,
) -> Result<Json<Vec<ScheduledReportRead>>, ApiError> {
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, ScheduledReportRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {REPORT_COLUMNS} FROM scheduled_reports WHERE org_id = $1 ORDER BY name, id"
    )))
    .bind(membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(rows.iter().map(report_read).collect()))
}

#[utoipa::path(
    post,
    path = "/api/v1/scheduled-reports",
    operation_id = "create_scheduled_report",
    request_body(content = serde_json::Value, description = "ScheduledReportCreateRequest"),
    responses(
        (status = 201, description = "Created", body = ScheduledReportRead),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 422, description = "Validation error"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn create_scheduled_report(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    membership: CurrentMembership,
    body: Bytes,
) -> Result<(StatusCode, Json<ScheduledReportRead>), ApiError> {
    require_writer(&membership).await?;
    let org_id = membership.membership.org_id;
    let parsed = parse_json_body(&body)?;
    as_object(&parsed)?;
    let name = req_string_len(&parsed, "name", 1, 120)?;
    let cadence = req_enum(&parsed, "cadence", CADENCES)?;
    let report_type = req_enum(&parsed, "report_type", REPORT_TYPES)?;
    let recipients = parse_recipients(&parsed)?;

    let pool = state.require_pool()?;
    let mut tx = begin(pool).await?;
    let row = sqlx::query_as::<_, ScheduledReportRow>(sqlx::AssertSqlSafe(format!(
        "INSERT INTO scheduled_reports (org_id, name, cadence, report_type, recipients_json) \
         VALUES ($1, $2, $3, $4, $5) RETURNING {REPORT_COLUMNS}"
    )))
    .bind(org_id)
    .bind(&name)
    .bind(&cadence)
    .bind(&report_type)
    .bind(serde_json::to_string(&recipients).unwrap_or_else(|_| "[]".to_string()))
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org_id,
        "scheduled_report.create",
        "scheduled_report",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "name": row.name,
            "cadence": row.cadence,
            "report_type": row.report_type,
            "recipients": recipients,
        })),
        request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok((StatusCode::CREATED, Json(report_read(&row))))
}

#[utoipa::path(
    get,
    path = "/api/v1/scheduled-reports/{report_id}",
    operation_id = "get_scheduled_report",
    params(("report_id" = i32, Path, description = "Scheduled report id")),
    responses(
        (status = 200, description = "Scheduled report", body = ScheduledReportRead),
        (status = 404, description = "Scheduled report not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn get_scheduled_report(
    State(state): State<Arc<AppState>>,
    Path(report_id): Path<i32>,
    CurrentMembership { membership, .. }: CurrentMembership,
) -> Result<Json<ScheduledReportRead>, ApiError> {
    let pool = state.require_pool()?;
    let row = get_org_report(pool, membership.org_id, report_id).await?;
    Ok(Json(report_read(&row)))
}

#[utoipa::path(
    patch,
    path = "/api/v1/scheduled-reports/{report_id}",
    operation_id = "patch_scheduled_report",
    params(("report_id" = i32, Path, description = "Scheduled report id")),
    request_body(content = serde_json::Value, description = "ScheduledReportPatchRequest"),
    responses(
        (status = 200, description = "Updated", body = ScheduledReportRead),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 404, description = "Scheduled report not found"),
        (status = 422, description = "Validation error"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn patch_scheduled_report(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    Path(report_id): Path<i32>,
    membership: CurrentMembership,
    body: Bytes,
) -> Result<Json<ScheduledReportRead>, ApiError> {
    require_writer(&membership).await?;
    let org_id = membership.membership.org_id;
    let parsed = parse_json_body(&body)?;
    as_object(&parsed)?;
    reject_explicit_nulls(
        &parsed,
        &["name", "cadence", "report_type", "recipients", "is_active"],
    )?;
    let mut changed: Vec<&str> = Vec::new();
    let mut new_name: Option<String> = None;
    let mut new_cadence: Option<String> = None;
    let mut new_report_type: Option<String> = None;
    let mut new_recipients: Option<Vec<String>> = None;
    let mut new_is_active: Option<bool> = None;
    if field_present(&parsed, "name") {
        new_name = Some(req_string_len(&parsed, "name", 1, 120)?);
        changed.push("name");
    }
    if field_present(&parsed, "cadence") {
        new_cadence = Some(req_enum(&parsed, "cadence", CADENCES)?);
        changed.push("cadence");
    }
    if field_present(&parsed, "report_type") {
        new_report_type = Some(req_enum(&parsed, "report_type", REPORT_TYPES)?);
        changed.push("report_type");
    }
    if field_present(&parsed, "recipients") {
        new_recipients = Some(parse_recipients(&parsed)?);
        changed.push("recipients");
    }
    if field_present(&parsed, "is_active") {
        new_is_active = opt_bool(&parsed, "is_active")?;
        changed.push("is_active");
    }
    changed.sort_unstable();

    let pool = state.require_pool()?;
    let mut tx = begin(pool).await?;
    let mut row = get_org_report_tx(&mut tx, org_id, report_id).await?;
    if let Some(v) = new_name {
        row.name = v;
    }
    if let Some(v) = new_cadence {
        row.cadence = v;
    }
    if let Some(v) = new_report_type {
        row.report_type = v;
    }
    if let Some(v) = new_recipients {
        row.recipients_json = serde_json::to_string(&v).unwrap_or_else(|_| "[]".to_string());
    }
    if let Some(v) = new_is_active {
        row.is_active = v;
    }
    sqlx::query(
        "UPDATE scheduled_reports SET name = $1, cadence = $2, report_type = $3, \
         recipients_json = $4, is_active = $5 WHERE id = $6",
    )
    .bind(&row.name)
    .bind(&row.cadence)
    .bind(&row.report_type)
    .bind(&row.recipients_json)
    .bind(row.is_active)
    .bind(row.id)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org_id,
        "scheduled_report.update",
        "scheduled_report",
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
    Ok(Json(report_read(&row)))
}

#[utoipa::path(
    delete,
    path = "/api/v1/scheduled-reports/{report_id}",
    operation_id = "delete_scheduled_report",
    params(("report_id" = i32, Path, description = "Scheduled report id")),
    responses(
        (status = 204, description = "Deleted"),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 404, description = "Scheduled report not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn delete_scheduled_report(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    Path(report_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<StatusCode, ApiError> {
    require_writer(&membership).await?;
    let org_id = membership.membership.org_id;
    let pool = state.require_pool()?;
    let mut tx = begin(pool).await?;
    let row = get_org_report_tx(&mut tx, org_id, report_id).await?;
    record_audit(
        &mut *tx,
        org_id,
        "scheduled_report.delete",
        "scheduled_report",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({ "name": row.name })),
        request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts).as_deref(),
    )
    .await?;
    sqlx::query("DELETE FROM scheduled_reports WHERE id = $1")
        .bind(row.id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

#[utoipa::path(
    post,
    path = "/api/v1/scheduled-reports/{report_id}/run",
    operation_id = "run_scheduled_report",
    params(("report_id" = i32, Path, description = "Scheduled report id")),
    responses(
        (status = 200, description = "Report run", body = ReportRunRead),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 404, description = "Scheduled report not found"),
        (status = 502, description = "Failed to deliver the report digest"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn run_scheduled_report(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    Path(report_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<Json<ReportRunRead>, ApiError> {
    require_writer(&membership).await?;
    let org_id = membership.membership.org_id;
    let pool = state.require_pool()?;
    let report = get_org_report(pool, org_id, report_id).await?;
    let now = Utc::now();
    let (period_start, period_end) = report_period(&report.cadence, now)?;
    let digest =
        compute_report_digest(pool, org_id, &report.report_type, period_start, period_end).await?;
    let recipients = parse_recipients_json(&report.recipients_json);
    if !recipients.is_empty() {
        let (subject, body) =
            render_report_email(&report.name, &report.cadence, &report.report_type, &digest);
        if !deliver_report_email(&recipients, &subject, &body) {
            // Issue #126: no stamp and no run for a digest that never
            // reached anyone.
            return Err(ApiError::BadGateway(
                "Failed to deliver the report digest to its recipients".to_string(),
            ));
        }
    }
    let mut tx = begin(pool).await?;
    let run = sqlx::query_as::<_, ReportRunRow>(sqlx::AssertSqlSafe(format!(
        "INSERT INTO report_runs (report_id, period_start, period_end, summary_json, status) \
         VALUES ($1, $2, $3, $4, 'completed') RETURNING {RUN_COLUMNS}"
    )))
    .bind(report.id)
    .bind(period_start)
    .bind(period_end)
    .bind(digest.to_string())
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    sqlx::query("UPDATE scheduled_reports SET last_sent_at = $1 WHERE id = $2")
        .bind(period_end)
        .bind(report.id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org_id,
        "scheduled_report.run",
        "scheduled_report",
        Some(&report.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "name": report.name,
            "report_type": report.report_type,
            "cadence": report.cadence,
            "run_id": run.id,
        })),
        request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(run_read(&run)))
}

#[utoipa::path(
    get,
    path = "/api/v1/scheduled-reports/{report_id}/runs",
    operation_id = "list_report_runs",
    params(
        ("report_id" = i32, Path, description = "Scheduled report id"),
        ("limit" = Option<i64>, Query, description = "Page size (1-200, default 50)"),
        ("offset" = Option<i64>, Query, description = "Row offset (default 0)"),
    ),
    responses(
        (status = 200, description = "Report runs, newest first", body = [ReportRunRead]),
        (status = 404, description = "Scheduled report not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn list_report_runs(
    State(state): State<Arc<AppState>>,
    Path(report_id): Path<i32>,
    Query(params): Query<HashMap<String, String>>,
    CurrentMembership { membership, .. }: CurrentMembership,
) -> Result<Json<Vec<ReportRunRead>>, ApiError> {
    let pool = state.require_pool()?;
    let _report = get_org_report(pool, membership.org_id, report_id).await?;
    let limit = parse_query_int(&params, "limit", 50)?;
    if limit < 1 {
        return Err(query_param_error(
            "limit",
            "Input should be greater than or equal to 1",
            "greater_than_equal",
        ));
    }
    if limit > 200 {
        return Err(query_param_error(
            "limit",
            "Input should be less than or equal to 200",
            "less_than_equal",
        ));
    }
    let offset = parse_query_int(&params, "offset", 0)?;
    if offset < 0 {
        return Err(query_param_error(
            "offset",
            "Input should be greater than or equal to 0",
            "greater_than_equal",
        ));
    }
    let rows = sqlx::query_as::<_, ReportRunRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {RUN_COLUMNS} FROM report_runs WHERE report_id = $1 \
         ORDER BY created_at DESC, id DESC LIMIT $2 OFFSET $3"
    )))
    .bind(report_id)
    .bind(limit)
    .bind(offset)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(rows.iter().map(run_read).collect()))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn recipient_validation_rejects_bad_addresses() {
        let bad = json!({ "recipients": ["ok@example.com", "nope"] });
        assert!(parse_recipients(&bad).is_err());
        let good = json!({ "recipients": ["a@example.com", " b@Example.ORG "] });
        assert_eq!(
            parse_recipients(&good).unwrap(),
            vec!["a@example.com", "b@Example.ORG"]
        );
        assert!(parse_recipients(&json!({})).unwrap().is_empty());
    }

    #[test]
    fn recipients_json_parses_round_trip() {
        assert_eq!(parse_recipients_json(r#"["a@x.io"]"#), vec!["a@x.io"]);
        assert!(parse_recipients_json("[]").is_empty());
        assert!(parse_recipients_json("not json").is_empty());
    }
}
