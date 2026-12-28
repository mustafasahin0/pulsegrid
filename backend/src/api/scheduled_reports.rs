//! Port of `backend/app/api/v1/scheduled_reports.py` (V7.4).
//!
//! Reads for recurring report definitions plus their run history.
//! M7 R1 (deprecation wave 1): manual scheduling writes (create,
//! PATCH, DELETE) and the manual run trigger return `410 Gone`
//! pointing at AI briefings; reads keep working so existing schedules
//! stay exportable until M8 removes the API. Existing schedules are
//! still fired by the worker `reports` sweep (`worker/reports.rs`)
//! over the shared `core::reports` engine — only the manual surface
//! is retired. The `scheduled_reports` table is untouched.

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

use crate::api::monitors::require_writer;
use crate::api::validation::validation_error;
use crate::error::ApiError;
use crate::state::AppState;

use super::deps::CurrentMembership;

/// M7 R1 (deprecation wave 1): scheduled reports are read-only for
/// manual scheduling. Writes return `410 Gone` pointing at the AI
/// briefings replacement (M5); existing schedules stay readable and
/// keep firing via the worker sweep until M8 removes the API.
/// Id-scoped writes resolve the org-owned report first, so a
/// cross-tenant write still gets 404 rather than leaking existence
/// via a 410 ordering difference.
pub(crate) fn scheduled_reports_deprecated() -> ApiError {
    ApiError::gone(
        "Scheduled reports are deprecated and read-only: describe the \
         cadence and report type in plain language with AI briefings \
         instead of creating, editing, deleting, or running scheduled \
         reports manually. Use AI briefings from \
         /dashboard/reports#ai-briefings. Existing schedules remain \
         readable and keep firing until the API is removed.",
    )
}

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
        (status = 410, description = "Scheduled reports are deprecated and read-only; use AI briefings"),
        (status = 422, description = "Validation error"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn create_scheduled_report(
    State(_state): State<Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    membership: CurrentMembership,
    _body: Bytes,
) -> Result<(StatusCode, Json<ScheduledReportRead>), ApiError> {
    require_writer(&membership).await?;
    // M7 R1: refuse before any body parsing or side effects.
    Err(scheduled_reports_deprecated())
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
        (status = 410, description = "Scheduled reports are deprecated and read-only; use AI briefings"),
        (status = 422, description = "Validation error"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn patch_scheduled_report(
    State(state): State<Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    Path(report_id): Path<i32>,
    membership: CurrentMembership,
    _body: Bytes,
) -> Result<Json<ScheduledReportRead>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    // Resolve the org-owned report first so a cross-tenant write is
    // 404, not 410; only then refuse the (read-only) mutation. No
    // body parsing, update, or audit row follows.
    let _report = get_org_report(pool, membership.membership.org_id, report_id).await?;
    Err(scheduled_reports_deprecated())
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
        (status = 410, description = "Scheduled reports are deprecated and read-only; use AI briefings"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn delete_scheduled_report(
    State(state): State<Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    Path(report_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<StatusCode, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    // Resolve the org-owned report first so a cross-tenant write is
    // 404, not 410; only then refuse the (read-only) deletion. No
    // delete or audit row follows.
    let _report = get_org_report(pool, membership.membership.org_id, report_id).await?;
    Err(scheduled_reports_deprecated())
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
        (status = 410, description = "Scheduled reports are deprecated and read-only; use AI briefings"),
        (status = 502, description = "Failed to deliver the report digest"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn run_scheduled_report(
    State(state): State<Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    Path(report_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<Json<ReportRunRead>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    // Resolve the org-owned report first so a cross-tenant run is
    // 404, not 410; only then refuse the manual trigger. No digest,
    // report_runs row, last_sent_at stamp, or audit row follows.
    let _report = get_org_report(pool, membership.membership.org_id, report_id).await?;
    Err(scheduled_reports_deprecated())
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
    fn recipients_json_parses_round_trip() {
        assert_eq!(parse_recipients_json(r#"["a@x.io"]"#), vec!["a@x.io"]);
        assert!(parse_recipients_json("[]").is_empty());
        assert!(parse_recipients_json("not json").is_empty());
    }
}
