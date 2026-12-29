//! Port of `backend/app/api/v1/maintenance.py` (V3.2/V13.1–V13.3).
//!
//! Org-scoped maintenance windows: a template row (`recurrence != 'none'`,
//! `parent_id` NULL) is occurrence #1; later occurrences are materialized
//! as ordinary rows pointing at the template. The list hides occurrences
//! unless `include_occurrences=true`; PATCH/DELETE operate on the series.
//! `GET /notices` lists planned subscriber notices and `GET /calendar`
//! merges one-offs, materialized occurrences and virtual expansions.
//!
//! Create/PATCH materialize the next 90 days of occurrences and plan
//! subscriber notices inside the handler transaction (the Python worker
//! helpers commit separately; the observable state is identical).
//!
//! Manual maintenance-window writes are deprecated (R0/R1):
//! session-authenticated POST/PATCH/DELETE on
//! `/api/v1/maintenance-windows` return 410 (`maintenance_deprecated`).
//! The gate is principal-aware: API-key (machine, write-scoped) callers
//! stay live — Terraform drives the same endpoints with an API key —
//! and the copilot uses the shared `*_in_tx` cores directly, bypassing
//! the HTTP gate. The list, notices, preview, and calendar reads and
//! the worker sweeps are unchanged. R2/R3 (handler removal, table
//! drop) stay deferred.

use std::collections::{HashMap, HashSet};
use std::net::SocketAddr;
use std::sync::Arc;

use axum::extract::{ConnectInfo, Path, Query, State};
use axum::http::{HeaderMap, StatusCode};
use axum::response::IntoResponse;
use axum::Json;
use chrono::{DateTime, Datelike, Duration, TimeZone, Utc};
use serde::Serialize;
use serde_json::{json, Value};
use sqlx::{FromRow, Postgres, Transaction};
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::deps::CurrentMembership;
use crate::api::monitors::{require_writer, value_error};
use crate::api::validation::{
    as_object, field_present, opt_bool, opt_datetime, opt_int_range, opt_string, opt_string_len,
    parse_datetime_value, parse_json_body, reject_explicit_nulls, req_datetime, req_enum,
    req_string_len, validation_error,
};
use crate::core::maintenance::{
    expand_occurrences, next_occurrence_at, normalize_days_csv, DEFAULT_HORIZON_DAYS,
    RECURRING_RECURRENCES,
};
use crate::error::ApiError;
use crate::state::AppState;

const MAX_PREVIEW_DAYS: i64 = 365;
const MAX_CALENDAR_DAYS: i64 = 366;
const CALENDAR_EXPANSION_LIMIT: usize = 500;
const MAX_DURATION_DAYS: i64 = 30;
const NOTICE_PAST_GRACE_MINUTES: i64 = 5;
const NOTICE_HORIZON_DAYS: i64 = 7;

const RECURRENCES: &[&str] = &["none", "daily", "weekly", "monthly"];

const WINDOW_COLUMNS: &str =
    "id, org_id, monitor_id, title, starts_at, ends_at, created_by, created_at, recurrence, \
     recurrence_interval, recurrence_days, recurrence_until, parent_id, is_public, \
     notify_subscribers";

#[derive(Debug, Clone, FromRow)]
pub(crate) struct WindowRow {
    pub id: i32,
    pub org_id: i32,
    pub monitor_id: Option<i32>,
    pub title: String,
    pub starts_at: DateTime<Utc>,
    pub ends_at: DateTime<Utc>,
    pub created_by: Option<i32>,
    pub created_at: DateTime<Utc>,
    pub recurrence: String,
    pub recurrence_interval: i32,
    pub recurrence_days: Option<String>,
    pub recurrence_until: Option<DateTime<Utc>>,
    pub parent_id: Option<i32>,
    pub is_public: bool,
    pub notify_subscribers: bool,
}

#[derive(Debug, Clone, FromRow)]
struct TemplateRow {
    id: i32,
    org_id: i32,
    monitor_id: Option<i32>,
    title: String,
    starts_at: DateTime<Utc>,
    ends_at: DateTime<Utc>,
    created_by: Option<i32>,
    recurrence: String,
    recurrence_interval: i32,
    recurrence_days: Option<String>,
    recurrence_until: Option<DateTime<Utc>>,
    is_public: bool,
    notify_subscribers: bool,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct MaintenanceWindowRead {
    id: i32,
    org_id: i32,
    monitor_id: Option<i32>,
    title: String,
    starts_at: DateTime<Utc>,
    ends_at: DateTime<Utc>,
    created_by: Option<i32>,
    created_at: DateTime<Utc>,
    recurrence: String,
    recurrence_interval: i32,
    recurrence_days: Option<String>,
    recurrence_until: Option<DateTime<Utc>>,
    parent_id: Option<i32>,
    next_occurrence_at: Option<DateTime<Utc>>,
    is_public: bool,
    notify_subscribers: bool,
}

#[derive(Debug, Serialize, ToSchema, FromRow)]
pub struct MaintenanceNoticeRead {
    id: i32,
    org_id: i32,
    window_id: i32,
    kind: String,
    scheduled_for: DateTime<Utc>,
    status: String,
    sent_at: Option<DateTime<Utc>>,
    error_message: Option<String>,
    created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct MaintenanceOccurrencePreview {
    starts_at: DateTime<Utc>,
    ends_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct MaintenanceCalendarEvent {
    id: i32,
    occurrence_start: DateTime<Utc>,
    title: String,
    starts_at: DateTime<Utc>,
    ends_at: DateTime<Utc>,
    monitor_id: Option<i32>,
    monitor_name: Option<String>,
    is_recurring: bool,
    status: String,
}

pub(crate) fn window_read(row: &WindowRow, now: DateTime<Utc>) -> MaintenanceWindowRead {
    MaintenanceWindowRead {
        id: row.id,
        org_id: row.org_id,
        monitor_id: row.monitor_id,
        title: row.title.clone(),
        starts_at: row.starts_at,
        ends_at: row.ends_at,
        created_by: row.created_by,
        created_at: row.created_at,
        recurrence: row.recurrence.clone(),
        recurrence_interval: row.recurrence_interval,
        recurrence_days: row.recurrence_days.clone(),
        recurrence_until: row.recurrence_until,
        parent_id: row.parent_id,
        next_occurrence_at: if RECURRING_RECURRENCES.contains(&row.recurrence.as_str()) {
            next_occurrence_at(
                row.starts_at,
                row.ends_at,
                &row.recurrence,
                row.recurrence_interval,
                row.recurrence_days.as_deref(),
                row.recurrence_until,
                now,
            )
        } else {
            None
        },
        is_public: row.is_public,
        notify_subscribers: row.notify_subscribers,
    }
}

fn audit_ip(headers: &HeaderMap, peer: SocketAddr, state: &Arc<AppState>) -> Option<String> {
    request_client_ip(headers, Some(peer), &state.config.trusted_proxy_hosts)
}

/// 410 for session-authenticated (UI) manual maintenance-window
/// writes. Windows are now created, edited, and retired through the
/// AI copilot; API-key (machine) callers — Terraform — keep full
/// write access through the same handlers. Id-scoped session writes
/// resolve the org-owned window first (`get_org_window`), so a
/// cross-tenant or unknown id still gets 404 rather than leaking
/// existence via a 410 ordering difference.
pub(crate) fn maintenance_deprecated() -> ApiError {
    ApiError::gone(
        "Manual maintenance-window writes are deprecated: create, edit, \
         and retire maintenance windows through the AI copilot instead. \
         The window list, notices, occurrence preview, and calendar \
         remain available, and API-key clients (Terraform) keep full \
         write access.",
    )
}

pub(crate) async fn get_org_window(
    pool: &sqlx::PgPool,
    org_id: i32,
    window_id: i32,
) -> Result<WindowRow, ApiError> {
    sqlx::query_as::<_, WindowRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {WINDOW_COLUMNS} FROM maintenance_windows WHERE id = $1 AND org_id = $2"
    )))
    .bind(window_id)
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Maintenance window not found"))
}

pub(crate) async fn check_monitor<'a, E>(
    executor: E,
    org_id: i32,
    monitor_id: Option<i32>,
) -> Result<(), ApiError>
where
    E: sqlx::Executor<'a, Database = sqlx::Postgres>,
{
    let Some(monitor_id) = monitor_id else {
        return Ok(());
    };
    let exists: Option<i32> =
        sqlx::query_scalar("SELECT id FROM monitors WHERE id = $1 AND org_id = $2")
            .bind(monitor_id)
            .bind(org_id)
            .fetch_optional(executor)
            .await
            .map_err(|_| ApiError::Internal)?;
    exists
        .ok_or_else(|| ApiError::not_found("Monitor not found"))
        .map(|_| ())
}

fn opt_id(body: &Value, field: &str) -> Result<Option<i32>, ApiError> {
    opt_int_range(body, field, None, None)?
        .map(|n| i32::try_from(n).map_err(|_| value_error(format!("{field} out of range"))))
        .transpose()
}

fn query_int_range(
    params: &HashMap<String, String>,
    name: &str,
    default: i64,
    ge: i64,
    le: i64,
) -> Result<i64, ApiError> {
    let Some(raw) = params.get(name) else {
        return Ok(default);
    };
    let parsed: i64 = raw.parse().map_err(|_| {
        validation_error(
            vec![json!("query"), json!(name)],
            &format!("Input should be a valid integer, got: {raw:?}"),
            "int_parsing",
        )
    })?;
    if parsed < ge || parsed > le {
        return Err(validation_error(
            vec![json!("query"), json!(name)],
            &format!(
                "Input should be greater than or equal to {ge} and less than or equal to {le}"
            ),
            "less_than_equal",
        ));
    }
    Ok(parsed)
}

fn parse_query_datetime(field: &str, raw: &str) -> Result<DateTime<Utc>, ApiError> {
    parse_datetime_value(field, &Value::String(raw.to_owned())).map_err(|_| {
        validation_error(
            vec![json!("query"), json!(field)],
            &format!("Input should be a valid datetime, got: {raw:?}"),
            "datetime_parsing",
        )
    })
}

fn query_datetime(
    params: &HashMap<String, String>,
    name: &str,
) -> Result<Option<DateTime<Utc>>, ApiError> {
    match params.get(name) {
        Some(raw) => parse_query_datetime(name, raw).map(Some),
        None => Ok(None),
    }
}

fn query_bool(
    params: &HashMap<String, String>,
    name: &str,
    default: bool,
) -> Result<bool, ApiError> {
    let Some(raw) = params.get(name) else {
        return Ok(default);
    };
    match raw.to_ascii_lowercase().as_str() {
        "true" | "1" | "yes" | "on" => Ok(true),
        "false" | "0" | "no" | "off" => Ok(false),
        _ => Err(validation_error(
            vec![json!("query"), json!(name)],
            &format!("Input should be a valid boolean, got: {raw:?}"),
            "bool_parsing",
        )),
    }
}

/// Cross-field rule checks shared by create and (merged-state) PATCH.
/// Returns the normalized `recurrence_days` CSV. Bare 422 string details,
/// mirroring the Python HTTPExceptions / model-validator messages.
pub(crate) fn validate_rules(
    starts_at: DateTime<Utc>,
    ends_at: DateTime<Utc>,
    recurrence: &str,
    interval: i32,
    recurrence_days: Option<&str>,
    recurrence_until: Option<DateTime<Utc>>,
) -> Result<Option<String>, ApiError> {
    if ends_at <= starts_at {
        return Err(value_error("ends_at must be after starts_at"));
    }
    if ends_at - starts_at > Duration::days(MAX_DURATION_DAYS) {
        return Err(value_error(
            "maintenance window duration must be 30 days or less",
        ));
    }
    let days = normalize_days_csv(recurrence_days);
    if recurrence == "weekly" && days.is_none() {
        return Err(value_error(
            "weekly recurrence requires at least one valid weekday (mon,tue,wed,thu,fri,sat,sun)",
        ));
    }
    if let Some(until) = recurrence_until {
        if until <= starts_at {
            return Err(value_error("recurrence_until must be after starts_at"));
        }
    }
    if recurrence == "none" && (interval != 1 || days.is_some() || recurrence_until.is_some()) {
        return Err(value_error(
            "recurrence fields are only allowed when recurrence is daily, weekly or monthly",
        ));
    }
    Ok(days)
}

#[derive(Debug, Clone)]
pub(crate) struct CreateParams {
    pub title: String,
    pub monitor_id: Option<i32>,
    pub starts_at: DateTime<Utc>,
    pub ends_at: DateTime<Utc>,
    pub recurrence: String,
    pub recurrence_interval: i32,
    pub recurrence_days: Option<String>,
    pub recurrence_until: Option<DateTime<Utc>>,
    pub is_public: bool,
    pub notify_subscribers: bool,
}

fn parse_create(body: &Value) -> Result<CreateParams, ApiError> {
    let obj = as_object(body)?;
    let title = req_string_len(body, "title", 1, 255)?;
    let monitor_id = opt_id(body, "monitor_id")?;
    let starts_at = req_datetime(body, "starts_at")?;
    let ends_at = req_datetime(body, "ends_at")?;
    let recurrence = match obj.get("recurrence") {
        Some(Value::Null) | None => "none".to_owned(),
        Some(_) => req_enum(body, "recurrence", RECURRENCES)?,
    };
    let recurrence_interval = match opt_int_range(body, "recurrence_interval", Some(1), Some(12))? {
        Some(n) => i32::try_from(n).map_err(|_| value_error("recurrence_interval out of range"))?,
        None => 1,
    };
    let recurrence_days_raw = match obj.get("recurrence_days") {
        Some(Value::Null) | None => None,
        Some(_) => opt_string(body, "recurrence_days", None)?,
    };
    let recurrence_until = opt_datetime(body, "recurrence_until")?;
    let is_public = opt_bool(body, "is_public")?.unwrap_or(true);
    let notify_subscribers = opt_bool(body, "notify_subscribers")?.unwrap_or(false);
    let recurrence_days = validate_rules(
        starts_at,
        ends_at,
        &recurrence,
        recurrence_interval,
        recurrence_days_raw.as_deref(),
        recurrence_until,
    )?;
    Ok(CreateParams {
        title,
        monitor_id,
        starts_at,
        ends_at,
        recurrence,
        recurrence_interval,
        recurrence_days,
        recurrence_until,
        is_public,
        notify_subscribers,
    })
}

/// Materialize later occurrences of recurring templates (worker port,
/// staged in the caller's transaction instead of committing itself).
pub(crate) async fn materialize_occurrences(
    executor: &mut sqlx::PgConnection,
    now: DateTime<Utc>,
) -> Result<(), ApiError> {
    let templates: Vec<TemplateRow> = sqlx::query_as(
        "SELECT id, org_id, monitor_id, title, starts_at, ends_at, created_by, recurrence, \
         recurrence_interval, recurrence_days, recurrence_until, is_public, notify_subscribers \
         FROM maintenance_windows WHERE recurrence IN ('daily', 'weekly', 'monthly') \
         AND parent_id IS NULL",
    )
    .fetch_all(&mut *executor)
    .await
    .map_err(|_| ApiError::Internal)?;
    let horizon = now + Duration::days(DEFAULT_HORIZON_DAYS);
    for template in templates {
        let duration = template.ends_at - template.starts_at;
        let occurrences = expand_occurrences(
            template.starts_at,
            template.ends_at,
            &template.recurrence,
            template.recurrence_interval,
            template.recurrence_days.as_deref(),
            template.recurrence_until,
            Some(horizon),
            (DEFAULT_HORIZON_DAYS + duration.num_days().max(0) + 2) as usize,
            // Anchor at now - duration (issue #160) so the limit is not
            // consumed by already-materialized past occurrences.
            Some(now - duration),
        );
        if occurrences.is_empty() {
            continue;
        }
        let existing: Vec<DateTime<Utc>> =
            sqlx::query_scalar("SELECT starts_at FROM maintenance_windows WHERE parent_id = $1")
                .bind(template.id)
                .fetch_all(&mut *executor)
                .await
                .map_err(|_| ApiError::Internal)?;
        let existing: HashSet<DateTime<Utc>> = existing.into_iter().collect();
        for (start, end) in occurrences {
            if existing.contains(&start) {
                continue;
            }
            sqlx::query(
                "INSERT INTO maintenance_windows \
                 (org_id, monitor_id, title, starts_at, ends_at, created_by, recurrence, \
                  recurrence_interval, parent_id, is_public, notify_subscribers) \
                 VALUES ($1, $2, $3, $4, $5, $6, 'none', 1, $7, $8, $9) \
                 ON CONFLICT (parent_id, starts_at) DO NOTHING",
            )
            .bind(template.org_id)
            .bind(template.monitor_id)
            .bind(&template.title)
            .bind(start)
            .bind(end)
            .bind(template.created_by)
            .bind(template.id)
            .bind(template.is_public)
            .bind(template.notify_subscribers)
            .execute(&mut *executor)
            .await
            .map_err(|_| ApiError::Internal)?;
        }
    }
    Ok(())
}

const NOTICE_KINDS: &[(&str, i64)] = &[
    ("reminder_24h", 24 * 3600),
    ("starting_1h", 3600),
    ("started", 0),
];

/// Plan subscriber notices for upcoming windows (worker port, staged in
/// the caller's transaction).
pub(crate) async fn plan_notices(
    executor: &mut sqlx::PgConnection,
    now: DateTime<Utc>,
) -> Result<(), ApiError> {
    let grace_cutoff = now - Duration::minutes(NOTICE_PAST_GRACE_MINUTES);
    let horizon = now + Duration::days(NOTICE_HORIZON_DAYS);
    let windows: Vec<(i32, i32, DateTime<Utc>)> = sqlx::query_as(
        "SELECT id, org_id, starts_at FROM maintenance_windows \
         WHERE notify_subscribers IS TRUE AND starts_at >= $1 AND starts_at <= $2",
    )
    .bind(grace_cutoff)
    .bind(horizon)
    .fetch_all(&mut *executor)
    .await
    .map_err(|_| ApiError::Internal)?;
    for (window_id, org_id, starts_at) in windows {
        let existing: Vec<String> =
            sqlx::query_scalar("SELECT kind FROM maintenance_notices WHERE window_id = $1")
                .bind(window_id)
                .fetch_all(&mut *executor)
                .await
                .map_err(|_| ApiError::Internal)?;
        let existing: HashSet<String> = existing.into_iter().collect();
        for (kind, offset_seconds) in NOTICE_KINDS {
            if existing.contains(*kind) {
                continue;
            }
            let scheduled_for = starts_at - Duration::seconds(*offset_seconds);
            if scheduled_for < grace_cutoff {
                continue;
            }
            sqlx::query(
                "INSERT INTO maintenance_notices (org_id, window_id, kind, scheduled_for) \
                 VALUES ($1, $2, $3, $4) ON CONFLICT (window_id, kind) DO NOTHING",
            )
            .bind(org_id)
            .bind(window_id)
            .bind(kind)
            .bind(scheduled_for)
            .execute(&mut *executor)
            .await
            .map_err(|_| ApiError::Internal)?;
        }
    }
    Ok(())
}

#[utoipa::path(
    get,
    path = "/api/v1/maintenance-windows",
    operation_id = "list_maintenance_windows",
    responses(
        (status = 200, description = "Maintenance windows", body = [MaintenanceWindowRead]),
        (status = 401, description = "Unauthenticated"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn list_windows(
    State(state): State<Arc<AppState>>,
    CurrentMembership { membership, .. }: CurrentMembership,
    Query(params): Query<HashMap<String, String>>,
) -> Result<Json<Vec<MaintenanceWindowRead>>, ApiError> {
    let pool = state.require_pool()?;
    let include_occurrences = query_bool(&params, "include_occurrences", false)?;
    let rows: Vec<WindowRow> = if include_occurrences {
        sqlx::query_as::<_, WindowRow>(sqlx::AssertSqlSafe(format!(
            "SELECT {WINDOW_COLUMNS} FROM maintenance_windows WHERE org_id = $1 \
             ORDER BY starts_at DESC"
        )))
    } else {
        sqlx::query_as::<_, WindowRow>(sqlx::AssertSqlSafe(format!(
            "SELECT {WINDOW_COLUMNS} FROM maintenance_windows WHERE org_id = $1 \
             AND parent_id IS NULL ORDER BY starts_at DESC"
        )))
    }
    .bind(membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let now = Utc::now();
    Ok(Json(rows.iter().map(|r| window_read(r, now)).collect()))
}

#[utoipa::path(
    get,
    path = "/api/v1/maintenance-windows/notices",
    operation_id = "list_maintenance_notices",
    responses(
        (status = 200, description = "Planned maintenance notices", body = [MaintenanceNoticeRead]),
        (status = 401, description = "Unauthenticated"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn list_notices(
    State(state): State<Arc<AppState>>,
    CurrentMembership { membership, .. }: CurrentMembership,
    Query(params): Query<HashMap<String, String>>,
) -> Result<Json<Vec<MaintenanceNoticeRead>>, ApiError> {
    let pool = state.require_pool()?;
    let limit = query_int_range(&params, "limit", 50, 1, 200)?;
    let window_id = match params.get("window_id") {
        Some(raw) => Some(raw.parse::<i32>().map_err(|_| {
            validation_error(
                vec![json!("query"), json!("window_id")],
                &format!("Input should be a valid integer, got: {raw:?}"),
                "int_parsing",
            )
        })?),
        None => None,
    };
    let status_filter = params.get("status").cloned();
    let mut query = String::from(
        "SELECT id, org_id, window_id, kind, scheduled_for, status, sent_at, error_message, \
         created_at FROM maintenance_notices WHERE org_id = $1",
    );
    if window_id.is_some() {
        query.push_str(" AND window_id = $2");
    }
    if status_filter.is_some() {
        query.push_str(&format!(
            " AND status = ${}",
            if window_id.is_some() { 3 } else { 2 }
        ));
    }
    let limit_param = window_id.is_some() as usize + status_filter.is_some() as usize + 2;
    query.push_str(&format!(
        " ORDER BY scheduled_for DESC, id DESC LIMIT ${limit_param}"
    ));
    let mut q = sqlx::query_as::<_, MaintenanceNoticeRead>(sqlx::AssertSqlSafe(query))
        .bind(membership.org_id);
    if let Some(window_id) = window_id {
        q = q.bind(window_id);
    }
    if let Some(status) = status_filter {
        q = q.bind(status);
    }
    let rows = q
        .bind(limit)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
    Ok(Json(rows))
}

fn event_status(start: DateTime<Utc>, end: DateTime<Utc>, now: DateTime<Utc>) -> String {
    if end < now {
        "ended".to_owned()
    } else if start > now {
        "upcoming".to_owned()
    } else {
        "active".to_owned()
    }
}

#[utoipa::path(
    get,
    path = "/api/v1/maintenance-windows/calendar",
    operation_id = "maintenance_calendar",
    responses(
        (status = 200, description = "Calendar events", body = [MaintenanceCalendarEvent]),
        (status = 401, description = "Unauthenticated"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn calendar(
    State(state): State<Arc<AppState>>,
    CurrentMembership { membership, .. }: CurrentMembership,
    Query(params): Query<HashMap<String, String>>,
) -> Result<Json<Vec<MaintenanceCalendarEvent>>, ApiError> {
    let pool = state.require_pool()?;
    let now = Utc::now();
    let mut start = query_datetime(&params, "start")?;
    let mut end = query_datetime(&params, "end")?;
    if start.is_none() || end.is_none() {
        let month_start = Utc
            .with_ymd_and_hms(now.year(), now.month(), 1, 0, 0, 0)
            .single()
            .unwrap();
        if end.is_none() {
            end = Some(if now.month() == 12 {
                Utc.with_ymd_and_hms(now.year() + 1, 1, 1, 0, 0, 0)
                    .single()
                    .unwrap()
            } else {
                Utc.with_ymd_and_hms(now.year(), now.month() + 1, 1, 0, 0, 0)
                    .single()
                    .unwrap()
            });
        }
        if start.is_none() {
            start = Some(month_start);
        }
    }
    let start = start.unwrap();
    let end = end.unwrap();
    if end <= start {
        return Err(value_error("end must be after start"));
    }
    if end - start > Duration::days(MAX_CALENDAR_DAYS) {
        return Err(value_error(format!(
            "range must be at most {MAX_CALENDAR_DAYS} days"
        )));
    }
    let windows: Vec<WindowRow> = sqlx::query_as::<_, WindowRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {WINDOW_COLUMNS} FROM maintenance_windows WHERE org_id = $1"
    )))
    .bind(membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let monitor_names: HashMap<i32, String> =
        sqlx::query_as::<_, (i32, String)>("SELECT id, name FROM monitors WHERE org_id = $1")
            .bind(membership.org_id)
            .fetch_all(pool)
            .await
            .map_err(|_| ApiError::Internal)?
            .into_iter()
            .collect();

    let mut children_by_parent: HashMap<i32, Vec<&WindowRow>> = HashMap::new();
    for window in &windows {
        if let Some(parent_id) = window.parent_id {
            children_by_parent
                .entry(parent_id)
                .or_default()
                .push(window);
        }
    }
    let recurring_ids: HashSet<i32> = windows
        .iter()
        .filter(|w| w.parent_id.is_none() && RECURRING_RECURRENCES.contains(&w.recurrence.as_str()))
        .map(|w| w.id)
        .collect();

    let mut events: Vec<MaintenanceCalendarEvent> = Vec::new();
    let mut add =
        |window: &WindowRow, occ_start: DateTime<Utc>, occ_end: DateTime<Utc>, recurring: bool| {
            if occ_start > end || occ_end < start {
                return;
            }
            events.push(MaintenanceCalendarEvent {
                id: window.id,
                occurrence_start: occ_start,
                title: window.title.clone(),
                starts_at: occ_start,
                ends_at: occ_end,
                monitor_id: window.monitor_id,
                monitor_name: window
                    .monitor_id
                    .and_then(|id| monitor_names.get(&id).cloned()),
                is_recurring: recurring,
                status: event_status(occ_start, occ_end, now),
            });
        };

    for window in &windows {
        if let Some(parent_id) = window.parent_id {
            if !recurring_ids.contains(&parent_id) {
                add(window, window.starts_at, window.ends_at, true);
            }
            continue;
        }
        if !RECURRING_RECURRENCES.contains(&window.recurrence.as_str()) {
            add(window, window.starts_at, window.ends_at, false);
            continue;
        }
        add(window, window.starts_at, window.ends_at, true);
        let virtual_occurrences = expand_occurrences(
            window.starts_at,
            window.ends_at,
            &window.recurrence,
            window.recurrence_interval,
            window.recurrence_days.as_deref(),
            window.recurrence_until,
            Some(end),
            CALENDAR_EXPANSION_LIMIT,
            Some(start - (window.ends_at - window.starts_at)),
        );
        let virtual_starts: HashSet<DateTime<Utc>> =
            virtual_occurrences.iter().map(|(s, _)| *s).collect();
        for child in children_by_parent.get(&window.id).into_iter().flatten() {
            if virtual_starts.contains(&child.starts_at) {
                continue;
            }
            add(child, child.starts_at, child.ends_at, true);
        }
        for (occ_start, occ_end) in virtual_occurrences {
            add(window, occ_start, occ_end, true);
        }
    }
    events.sort_by(|a, b| {
        a.occurrence_start
            .cmp(&b.occurrence_start)
            .then(a.id.cmp(&b.id))
    });
    Ok(Json(events))
}

/// Insert one maintenance window inside the caller's transaction,
/// including the org-scoped monitor check, the audit row, occurrence
/// materialization and subscriber-notice planning, so the HTTP handler
/// and the copilot executor share one write path.
pub(crate) async fn insert_window_in_tx(
    tx: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    org_id: i32,
    actor: Option<i32>,
    params: &CreateParams,
    ip: Option<&str>,
) -> Result<WindowRow, ApiError> {
    check_monitor(&mut **tx, org_id, params.monitor_id).await?;
    let row: WindowRow = sqlx::query_as::<_, WindowRow>(sqlx::AssertSqlSafe(format!(
        "INSERT INTO maintenance_windows \
         (org_id, monitor_id, title, starts_at, ends_at, created_by, recurrence, \
          recurrence_interval, recurrence_days, recurrence_until, is_public, notify_subscribers) \
         VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12) \
         RETURNING {WINDOW_COLUMNS}"
    )))
    .bind(org_id)
    .bind(params.monitor_id)
    .bind(&params.title)
    .bind(params.starts_at)
    .bind(params.ends_at)
    .bind(actor)
    .bind(&params.recurrence)
    .bind(params.recurrence_interval)
    .bind(&params.recurrence_days)
    .bind(params.recurrence_until)
    .bind(params.is_public)
    .bind(params.notify_subscribers)
    .fetch_one(&mut **tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut **tx,
        org_id,
        "maintenance_window.create",
        "maintenance_window",
        Some(&row.id.to_string()),
        actor,
        Some(&json!({
            "title": row.title,
            "monitor_id": row.monitor_id,
            "recurrence": row.recurrence,
        })),
        ip,
    )
    .await?;
    materialize_occurrences(tx, Utc::now()).await?;
    plan_notices(tx, Utc::now()).await?;
    Ok(row)
}

#[utoipa::path(
    post,
    path = "/api/v1/maintenance-windows",
    operation_id = "create_maintenance_window",
    request_body(content = Value, content_type = "application/json"),
    responses(
        (status = 201, description = "Created (API-key callers only)", body = MaintenanceWindowRead),
        (status = 401, description = "Unauthenticated"),
        (status = 403, description = "Requires a writer role"),
        (status = 410, description = "Manual maintenance-window creation is deprecated for session callers; use the AI copilot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
/// Create a maintenance window. Session-authenticated callers get 410
/// before any body parsing or insert; API-key callers (Terraform)
/// create normally. The copilot bypasses this gate via
/// `insert_window_in_tx`.
pub async fn create_window(
    State(state): State<Arc<AppState>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    body_bytes: axum::body::Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&CurrentMembership {
        principal: principal.clone(),
        membership: membership.clone(),
    })
    .await?;
    if !principal.is_api_key() {
        return Err(maintenance_deprecated());
    }
    let body = parse_json_body(&body_bytes)?;
    let params = parse_create(&body)?;
    let pool = state.require_pool()?;
    let actor = actor_id(&principal);
    let ip = audit_ip(&headers, peer, &state);
    let mut tx = begin(pool).await?;
    let row =
        insert_window_in_tx(&mut tx, membership.org_id, actor, &params, ip.as_deref()).await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok((StatusCode::CREATED, Json(window_read(&row, Utc::now()))))
}

/// Shared PATCH core for the form handler and the copilot
/// `patch_maintenance` intent: merge onto the stored row, validate the
/// whole rule together, rewrite the series, then rematerialize future
/// occurrences / replan notices when the schedule changed (or propagate
/// title/visibility/notify flags to future children when it did not).
/// Series-only: editing an occurrence is a 400. Runs inside the caller's
/// transaction; an empty body is a no-op returning the stored row.
#[allow(clippy::too_many_arguments)]
pub(crate) async fn patch_window_in_tx(
    tx: &mut Transaction<'_, Postgres>,
    org_id: i32,
    actor: Option<i32>,
    row: WindowRow,
    body: &Value,
    ip: Option<&str>,
) -> Result<WindowRow, ApiError> {
    let window_id = row.id;
    if row.parent_id.is_some() {
        return Err(ApiError::bad_request("Edit the series, not an occurrence"));
    }
    let obj = as_object(body)?;
    reject_explicit_nulls(
        body,
        &[
            "title",
            "starts_at",
            "ends_at",
            "recurrence",
            "recurrence_interval",
            "is_public",
            "notify_subscribers",
        ],
    )?;
    if obj.is_empty() {
        return Ok(row);
    }
    // Merge onto stored state and validate the whole rule together.
    let title = match field_present(body, "title") {
        true => opt_string_len(body, "title", Some(1), Some(255))?.unwrap_or_default(),
        false => row.title.clone(),
    };
    let monitor_id = match field_present(body, "monitor_id") {
        true => opt_id(body, "monitor_id")?,
        false => row.monitor_id,
    };
    let starts_at = match field_present(body, "starts_at") {
        true => opt_datetime(body, "starts_at")?.unwrap_or(row.starts_at),
        false => row.starts_at,
    };
    let ends_at = match field_present(body, "ends_at") {
        true => opt_datetime(body, "ends_at")?.unwrap_or(row.ends_at),
        false => row.ends_at,
    };
    let recurrence = match field_present(body, "recurrence") {
        true => opt_string(body, "recurrence", None)?
            .map(|r| {
                if RECURRENCES.contains(&r.as_str()) {
                    Ok(r)
                } else {
                    Err(validation_error(
                        vec![json!("body"), json!("recurrence")],
                        &format!("Input should be {RECURRENCES:?}"),
                        "enum",
                    ))
                }
            })
            .transpose()?
            .unwrap_or_else(|| row.recurrence.clone()),
        false => row.recurrence.clone(),
    };
    let recurrence_interval = match field_present(body, "recurrence_interval") {
        true => opt_int_range(body, "recurrence_interval", Some(1), Some(12))?
            .map(|n| i32::try_from(n).map_err(|_| value_error("recurrence_interval out of range")))
            .transpose()?
            .unwrap_or(row.recurrence_interval),
        false => row.recurrence_interval,
    };
    let recurrence_days_raw = match field_present(body, "recurrence_days") {
        true => opt_string(body, "recurrence_days", None)?,
        false => row.recurrence_days.clone(),
    };
    let recurrence_until = match field_present(body, "recurrence_until") {
        true => opt_datetime(body, "recurrence_until")?,
        false => row.recurrence_until,
    };
    let is_public = match field_present(body, "is_public") {
        true => opt_bool(body, "is_public")?.unwrap_or(row.is_public),
        false => row.is_public,
    };
    let notify_subscribers = match field_present(body, "notify_subscribers") {
        true => opt_bool(body, "notify_subscribers")?.unwrap_or(row.notify_subscribers),
        false => row.notify_subscribers,
    };
    let recurrence_days = validate_rules(
        starts_at,
        ends_at,
        &recurrence,
        recurrence_interval,
        recurrence_days_raw.as_deref(),
        recurrence_until,
    )?;
    check_monitor(&mut **tx, org_id, monitor_id).await?;

    let schedule_fields: [(&str, bool); 7] = [
        ("starts_at", starts_at != row.starts_at),
        ("ends_at", ends_at != row.ends_at),
        ("monitor_id", monitor_id != row.monitor_id),
        ("recurrence", recurrence != row.recurrence),
        (
            "recurrence_interval",
            recurrence_interval != row.recurrence_interval,
        ),
        ("recurrence_days", recurrence_days != row.recurrence_days),
        ("recurrence_until", recurrence_until != row.recurrence_until),
    ];
    let schedule_changed = schedule_fields.iter().any(|(_, changed)| *changed);
    let old_notify_subscribers = row.notify_subscribers;
    let mut changed: Vec<&str> = obj.keys().map(String::as_str).collect();
    changed.sort_unstable();

    if schedule_changed {
        let now = Utc::now();
        sqlx::query(
            "DELETE FROM maintenance_notices WHERE window_id = $1 OR window_id IN \
             (SELECT id FROM maintenance_windows WHERE parent_id = $1 AND starts_at > $2)",
        )
        .bind(window_id)
        .bind(now)
        .execute(&mut **tx)
        .await
        .map_err(|_| ApiError::Internal)?;
        sqlx::query("DELETE FROM maintenance_windows WHERE parent_id = $1 AND starts_at > $2")
            .bind(window_id)
            .bind(now)
            .execute(&mut **tx)
            .await
            .map_err(|_| ApiError::Internal)?;
    }
    let updated: WindowRow = sqlx::query_as::<_, WindowRow>(sqlx::AssertSqlSafe(format!(
        "UPDATE maintenance_windows SET title = $1, monitor_id = $2, starts_at = $3, \
         ends_at = $4, recurrence = $5, recurrence_interval = $6, recurrence_days = $7, \
         recurrence_until = $8, is_public = $9, notify_subscribers = $10 \
         WHERE id = $11 AND org_id = $12 RETURNING {WINDOW_COLUMNS}"
    )))
    .bind(&title)
    .bind(monitor_id)
    .bind(starts_at)
    .bind(ends_at)
    .bind(&recurrence)
    .bind(recurrence_interval)
    .bind(&recurrence_days)
    .bind(recurrence_until)
    .bind(is_public)
    .bind(notify_subscribers)
    .bind(window_id)
    .bind(org_id)
    .fetch_one(&mut **tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut **tx,
        org_id,
        "maintenance_window.update",
        "maintenance_window",
        Some(&window_id.to_string()),
        actor,
        Some(&json!({ "title": updated.title, "changes": changed })),
        ip,
    )
    .await?;
    if schedule_changed {
        materialize_occurrences(tx, Utc::now()).await?;
        plan_notices(tx, Utc::now()).await?;
    } else {
        let propagatable = ["title", "is_public", "notify_subscribers"];
        if propagatable.iter().any(|f| changed.contains(f)) {
            sqlx::query(
                "UPDATE maintenance_windows SET title = $1, is_public = $2, \
                 notify_subscribers = $3 WHERE parent_id = $4 AND starts_at > $5",
            )
            .bind(&updated.title)
            .bind(updated.is_public)
            .bind(updated.notify_subscribers)
            .bind(window_id)
            .bind(Utc::now())
            .execute(&mut **tx)
            .await
            .map_err(|_| ApiError::Internal)?;
            if old_notify_subscribers != updated.notify_subscribers {
                sqlx::query(
                    "DELETE FROM maintenance_notices WHERE status = 'pending' AND \
                     (window_id = $1 OR window_id IN \
                     (SELECT id FROM maintenance_windows WHERE parent_id = $1 AND starts_at > $2))",
                )
                .bind(window_id)
                .bind(Utc::now())
                .execute(&mut **tx)
                .await
                .map_err(|_| ApiError::Internal)?;
                plan_notices(tx, Utc::now()).await?;
            }
        }
    }
    Ok(updated)
}

#[utoipa::path(
    patch,
    path = "/api/v1/maintenance-windows/{window_id}",
    operation_id = "patch_maintenance_window",
    request_body(content = Value, content_type = "application/json"),
    responses(
        (status = 200, description = "Updated (API-key callers only)", body = MaintenanceWindowRead),
        (status = 401, description = "Unauthenticated"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Resource not found"),
        (status = 410, description = "Manual maintenance-window edits are deprecated for session callers; use the AI copilot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
/// Patch a maintenance window. The org-owned row resolves first
/// (404), then session-authenticated callers get 410 — no body
/// parsing, update, or audit row follows on the 410 path. API-key
/// callers (Terraform) patch normally; the copilot bypasses via
/// `patch_window_in_tx`.
pub async fn patch_window(
    State(state): State<Arc<AppState>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(window_id): Path<i32>,
    body_bytes: axum::body::Bytes,
) -> Result<Json<MaintenanceWindowRead>, ApiError> {
    require_writer(&CurrentMembership {
        principal: principal.clone(),
        membership: membership.clone(),
    })
    .await?;
    let pool = state.require_pool()?;
    let row = get_org_window(pool, membership.org_id, window_id).await?;
    if !principal.is_api_key() {
        return Err(maintenance_deprecated());
    }
    let body = parse_json_body(&body_bytes)?;
    let mut tx = begin(pool).await?;
    let ip = audit_ip(&headers, peer, &state);
    let updated = match patch_window_in_tx(
        &mut tx,
        membership.org_id,
        actor_id(&principal),
        row,
        &body,
        ip.as_deref(),
    )
    .await
    {
        Ok(updated) => updated,
        Err(err) => {
            let _ = tx.rollback().await;
            return Err(err);
        }
    };
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(window_read(&updated, Utc::now())))
}

#[utoipa::path(
    get,
    path = "/api/v1/maintenance-windows/{window_id}/occurrences",
    operation_id = "preview_maintenance_occurrences",
    responses(
        (status = 200, description = "Occurrence preview", body = [MaintenanceOccurrencePreview]),
        (status = 401, description = "Unauthenticated"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn preview_occurrences(
    State(state): State<Arc<AppState>>,
    CurrentMembership { membership, .. }: CurrentMembership,
    Path(window_id): Path<i32>,
    Query(params): Query<HashMap<String, String>>,
) -> Result<Json<Vec<MaintenanceOccurrencePreview>>, ApiError> {
    let pool = state.require_pool()?;
    let row = get_org_window(pool, membership.org_id, window_id).await?;
    if !RECURRING_RECURRENCES.contains(&row.recurrence.as_str()) {
        return Ok(Json(Vec::new()));
    }
    let now = Utc::now();
    let until = query_datetime(&params, "until")?;
    if let Some(until) = until {
        if until > now + Duration::days(MAX_PREVIEW_DAYS) {
            return Err(value_error(format!(
                "until must be at most {MAX_PREVIEW_DAYS} days ahead"
            )));
        }
    }
    let limit = query_int_range(&params, "limit", 50, 1, 100)? as usize;
    let occurrences = expand_occurrences(
        row.starts_at,
        row.ends_at,
        &row.recurrence,
        row.recurrence_interval,
        row.recurrence_days.as_deref(),
        row.recurrence_until,
        until,
        limit,
        None,
    );
    Ok(Json(
        occurrences
            .into_iter()
            .map(|(starts_at, ends_at)| MaintenanceOccurrencePreview { starts_at, ends_at })
            .collect(),
    ))
}

#[utoipa::path(
    delete,
    path = "/api/v1/maintenance-windows/{window_id}",
    operation_id = "delete_maintenance_window",
    responses(
        (status = 204, description = "Deleted (API-key callers only)"),
        (status = 401, description = "Unauthenticated"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Resource not found"),
        (status = 410, description = "Manual maintenance-window deletion is deprecated for session callers; use the AI copilot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
/// Delete a maintenance window. The org-owned row resolves first
/// (404), then session-authenticated callers get 410 — no
/// transaction, delete, or audit row follows on the 410 path.
/// API-key callers (Terraform) delete normally; the copilot
/// bypasses via `delete_window_in_tx`.
pub async fn delete_window(
    State(state): State<Arc<AppState>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(window_id): Path<i32>,
) -> Result<StatusCode, ApiError> {
    require_writer(&CurrentMembership {
        principal: principal.clone(),
        membership: membership.clone(),
    })
    .await?;
    let pool = state.require_pool()?;
    let row = get_org_window(pool, membership.org_id, window_id).await?;
    if !principal.is_api_key() {
        return Err(maintenance_deprecated());
    }
    let mut tx = begin(pool).await?;
    let ip = audit_ip(&headers, peer, &state);
    if let Err(err) = delete_window_in_tx(
        &mut tx,
        membership.org_id,
        actor_id(&principal),
        row,
        ip.as_deref(),
    )
    .await
    {
        let _ = tx.rollback().await;
        return Err(err);
    }
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

/// Shared delete core for the form handler and the copilot
/// `delete_maintenance` intent: remove the series' notices and future
/// children, audit, then delete the parent row. Series-only. Runs inside
/// the caller's transaction.
pub(crate) async fn delete_window_in_tx(
    tx: &mut Transaction<'_, Postgres>,
    org_id: i32,
    actor: Option<i32>,
    row: WindowRow,
    ip: Option<&str>,
) -> Result<(), ApiError> {
    let window_id = row.id;
    if row.parent_id.is_some() {
        return Err(ApiError::bad_request(
            "Delete the series, not an occurrence",
        ));
    }
    sqlx::query(
        "DELETE FROM maintenance_notices WHERE window_id = $1 OR window_id IN \
         (SELECT id FROM maintenance_windows WHERE parent_id = $1)",
    )
    .bind(window_id)
    .execute(&mut **tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    sqlx::query("DELETE FROM maintenance_windows WHERE parent_id = $1")
        .bind(window_id)
        .execute(&mut **tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut **tx,
        org_id,
        "maintenance_window.delete",
        "maintenance_window",
        Some(&window_id.to_string()),
        actor,
        Some(&json!({ "title": row.title, "series": row.recurrence != "none" })),
        ip,
    )
    .await?;
    sqlx::query("DELETE FROM maintenance_windows WHERE id = $1 AND org_id = $2")
        .bind(window_id)
        .bind(org_id)
        .execute(&mut **tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn stamp() -> DateTime<Utc> {
        chrono::TimeZone::with_ymd_and_hms(&Utc, 2026, 1, 2, 3, 4, 5).unwrap()
    }

    #[test]
    fn weekly_without_days_is_rejected() {
        assert!(validate_rules(
            stamp(),
            stamp() + Duration::hours(1),
            "weekly",
            1,
            None,
            None
        )
        .is_err());
        assert!(validate_rules(
            stamp(),
            stamp() + Duration::hours(1),
            "weekly",
            1,
            Some("fri, mon"),
            None
        )
        .is_ok());
    }

    #[test]
    fn recurrence_fields_rejected_on_none() {
        assert!(
            validate_rules(stamp(), stamp() + Duration::hours(1), "none", 2, None, None).is_err()
        );
        assert!(validate_rules(
            stamp(),
            stamp() + Duration::hours(1),
            "none",
            1,
            Some("mon"),
            None
        )
        .is_err());
        assert!(
            validate_rules(stamp(), stamp() + Duration::hours(1), "none", 1, None, None).is_ok()
        );
    }

    #[test]
    fn duration_over_thirty_days_is_rejected() {
        assert!(
            validate_rules(stamp(), stamp() + Duration::days(31), "none", 1, None, None).is_err()
        );
        assert!(
            validate_rules(stamp(), stamp() + Duration::days(30), "none", 1, None, None).is_ok()
        );
    }

    #[test]
    fn recurrence_until_must_follow_start() {
        assert!(validate_rules(
            stamp(),
            stamp() + Duration::hours(1),
            "daily",
            1,
            None,
            Some(stamp())
        )
        .is_err());
        assert!(validate_rules(
            stamp(),
            stamp() + Duration::hours(1),
            "daily",
            1,
            None,
            Some(stamp() + Duration::days(1))
        )
        .is_ok());
    }

    #[test]
    fn event_status_boundaries() {
        let now = stamp();
        assert_eq!(
            event_status(now - Duration::hours(1), now - Duration::minutes(1), now),
            "ended"
        );
        assert_eq!(
            event_status(now + Duration::hours(1), now + Duration::hours(2), now),
            "upcoming"
        );
        assert_eq!(
            event_status(now - Duration::hours(1), now + Duration::hours(1), now),
            "active"
        );
    }

    #[test]
    fn query_bool_accepts_fastapi_spellings() {
        let mut params = HashMap::new();
        params.insert("include_occurrences".to_owned(), "True".to_owned());
        assert!(query_bool(&params, "include_occurrences", false).unwrap());
        params.insert("include_occurrences".to_owned(), "0".to_owned());
        assert!(!query_bool(&params, "include_occurrences", true).unwrap());
        params.insert("include_occurrences".to_owned(), "maybe".to_owned());
        assert!(query_bool(&params, "include_occurrences", false).is_err());
    }

    #[test]
    fn query_int_range_bounds() {
        let mut params = HashMap::new();
        params.insert("limit".to_owned(), "0".to_owned());
        assert!(query_int_range(&params, "limit", 50, 1, 200).is_err());
        params.insert("limit".to_owned(), "200".to_owned());
        assert_eq!(query_int_range(&params, "limit", 50, 1, 200).unwrap(), 200);
        params.insert("limit".to_owned(), "201".to_owned());
        assert!(query_int_range(&params, "limit", 50, 1, 200).is_err());
    }
}
