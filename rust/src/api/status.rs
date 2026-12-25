//! Port of `backend/app/api/v1/status.py` — public (no-auth) status page
//! payload, email subscriptions, SVG badge, RSS feed, incident-history
//! archive, uptime calendar, and maintenance surfaces for a tenant slug.
//!
//! Caps mirror Python (issue #193 on the page: 200 open / 100 resolved
//! incidents and 1000 public updates, with exact `truncated` flags from
//! fetching one row past each cap; issue #188 on the history archive:
//! 500 incidents / 1000 updates). Email subscription flows reuse the
//! shared plumbing in [`super::status_subscribers`] so the legacy
//! `/status/{slug}/subscribe` and the `/public/status/...` variants
//! cannot drift apart; only digests of confirmation/unsubscribe tokens
//! are ever stored (issues #403/#418).

use std::collections::{BTreeMap, HashMap, HashSet};
use std::sync::Arc;

use axum::{
    extract::{Path, Query, State},
    http::{header, HeaderMap, StatusCode},
    response::Response,
    Json,
};
use chrono::{DateTime, Datelike, NaiveDate, TimeZone, Utc};
use serde::{Deserialize, Serialize};
use sqlx::{FromRow, PgPool};
use utoipa::ToSchema;

use crate::api::status_subscribers::{
    apply_existing_subscription, find_subscriber, send_subscription_confirmation,
    SubscribeResponse, UnsubscribeResponse,
};
use crate::api::validation::{parse_json_body, req_email, validation_error};
use crate::core::maintenance::{to_ics, IcsEvent};
use crate::core::round_py;
use crate::core::security::{hash_token, new_token_urlsafe32};
use crate::error::ApiError;
use crate::state::AppState;

const DAILY_BUCKET_DAYS: i64 = 90;
const UPCOMING_MAINTENANCE_DAYS: i64 = 14;
const MAINTENANCE_LIST_DAYS_DEFAULT: i64 = 30;
const MAINTENANCE_LIST_DAYS_MAX: i64 = 90;
const STATUS_PAGE_OPEN_INCIDENT_LIMIT: i64 = 200;
const STATUS_PAGE_RESOLVED_INCIDENT_LIMIT: i64 = 100;
const STATUS_PAGE_UPDATE_LIMIT: i64 = 1000;
const FEED_ITEM_LIMIT: i64 = 25;
const FEED_WINDOW_DAYS: i64 = 30;
const HISTORY_MONTHS_DEFAULT: i64 = 3;
const HISTORY_MONTHS_MAX: i64 = 12;
const HISTORY_INCIDENT_LIMIT: i64 = 500;
const HISTORY_UPDATE_LIMIT: i64 = 1000;
const CALENDAR_DAYS_DEFAULT: i64 = 90;
const CALENDAR_DAYS_MAX: i64 = 365;
const ICS_LOOKBACK_DAYS: i64 = 30;
const ICS_LOOKAHEAD_DAYS: i64 = 180;

const EMAIL_ALREADY_SUBSCRIBED_MESSAGE: &str =
    "This email is already subscribed to status updates.";

const BADGE_OK: &str = "#3fb950";
const BADGE_WARN: &str = "#d29922";
const BADGE_BAD: &str = "#f85149";
const BADGE_GRAY: &str = "#484f58";
const BADGE_LEFT: &str = "#444444";
const BADGE_LABEL: &str = "PulseGrid";

#[derive(Debug, FromRow)]
struct OrgFull {
    id: i32,
    name: String,
    slug: String,
    brand_color: Option<String>,
    logo_url: Option<String>,
    announcement_banner: Option<String>,
}

#[derive(Debug, FromRow, Clone)]
struct MonitorLite {
    id: i32,
    name: String,
    is_active: bool,
    last_status: Option<String>,
    last_checked_at: Option<DateTime<Utc>>,
}

#[derive(Debug, FromRow)]
struct DayCountRow {
    monitor_id: i32,
    day: NaiveDate,
    status: String,
    count: i64,
}

#[derive(Debug, FromRow, Clone)]
struct IncidentRow {
    id: i32,
    monitor_id: Option<i32>,
    heartbeat_id: Option<i32>,
    title: String,
    severity: String,
    status: String,
    started_at: DateTime<Utc>,
    resolved_at: Option<DateTime<Utc>>,
    monitor_name: Option<String>,
}

#[derive(Debug, FromRow)]
struct UpdateRow {
    id: i32,
    incident_id: i32,
    message: String,
    status: String,
    created_at: DateTime<Utc>,
}

#[derive(Debug, FromRow)]
struct PostmortemRow {
    id: i32,
    incident_id: i32,
    incident_title: String,
    severity: String,
    summary: Option<String>,
    root_cause: Option<String>,
    impact: Option<String>,
    action_items_json: String,
    published_at: Option<DateTime<Utc>>,
}

#[derive(Debug, FromRow)]
struct MaintenanceRow {
    id: i32,
    title: String,
    starts_at: DateTime<Utc>,
    ends_at: DateTime<Utc>,
    recurrence: String,
    parent_id: Option<i32>,
    monitor_name: Option<String>,
}

#[derive(Debug, Clone, Serialize, ToSchema)]
pub struct StatusDailyBucket {
    pub date: String,
    pub status: String,
    pub checks: i64,
    pub downs: i64,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct StatusMonitor {
    pub id: i32,
    pub name: String,
    pub is_active: bool,
    pub last_status: Option<String>,
    pub last_checked_at: Option<DateTime<Utc>>,
    pub uptime_percent_24h: Option<f64>,
    pub daily_buckets: Vec<StatusDailyBucket>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct StatusCheck {
    pub monitor_id: i32,
    pub monitor_name: String,
    pub status: String,
    pub latency_ms: Option<i32>,
    pub status_code: Option<i32>,
    pub checked_at: DateTime<Utc>,
}

#[derive(Debug, Clone, Serialize, ToSchema)]
pub struct StatusIncidentUpdate {
    pub id: i32,
    pub message: String,
    pub status: String,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct StatusIncident {
    pub id: i32,
    pub monitor_id: Option<i32>,
    pub monitor_name: Option<String>,
    pub heartbeat_name: Option<String>,
    pub title: String,
    pub severity: String,
    pub status: String,
    pub started_at: DateTime<Utc>,
    pub resolved_at: Option<DateTime<Utc>>,
    pub updates: Vec<StatusIncidentUpdate>,
}

#[derive(Debug, Clone, Serialize, Deserialize, ToSchema)]
pub struct ActionItem {
    pub title: String,
    pub owner: Option<String>,
    pub done: bool,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct StatusPostmortem {
    pub id: i32,
    pub incident_id: i32,
    pub incident_title: String,
    pub severity: String,
    pub summary: Option<String>,
    pub root_cause: Option<String>,
    pub impact: Option<String>,
    pub action_items: Vec<ActionItem>,
    pub published_at: Option<DateTime<Utc>>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct StatusUpcomingMaintenance {
    pub id: i32,
    pub title: String,
    pub starts_at: DateTime<Utc>,
    pub ends_at: DateTime<Utc>,
    pub monitor_name: Option<String>,
    pub is_recurring: bool,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct StatusPageResponse {
    pub org_name: String,
    pub org_slug: String,
    pub generated_at: DateTime<Utc>,
    pub monitors: Vec<StatusMonitor>,
    pub recent_checks: Vec<StatusCheck>,
    pub open_incidents: Vec<StatusIncident>,
    pub recently_resolved_incidents: Vec<StatusIncident>,
    pub truncated: bool,
    pub postmortems: Vec<StatusPostmortem>,
    pub brand_color: Option<String>,
    pub logo_url: Option<String>,
    pub announcement_banner: Option<String>,
    pub upcoming_maintenance: Vec<StatusUpcomingMaintenance>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct StatusArchiveIncident {
    pub id: i32,
    pub monitor_id: Option<i32>,
    pub monitor_name: Option<String>,
    pub title: String,
    pub severity: String,
    pub status: String,
    pub started_at: DateTime<Utc>,
    pub resolved_at: Option<DateTime<Utc>>,
    pub updates: Vec<StatusIncidentUpdate>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct StatusArchiveMonth {
    pub month: String,
    pub incidents: Vec<StatusArchiveIncident>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct StatusHistoryResponse {
    pub org_slug: String,
    pub org_name: String,
    pub brand_color: Option<String>,
    pub months_returned: i64,
    pub window_start: String,
    pub generated_at: DateTime<Utc>,
    pub truncated: bool,
    pub months: Vec<StatusArchiveMonth>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct StatusCalendarDay {
    pub date: String,
    pub status: String,
    pub checks: i64,
    pub downs: i64,
    pub uptime_percent: Option<f64>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct StatusCalendarComponent {
    pub monitor_id: i32,
    pub name: String,
    pub is_active: bool,
    pub uptime_percent: Option<f64>,
    pub days: Vec<StatusCalendarDay>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct StatusCalendarResponse {
    pub org_slug: String,
    pub org_name: String,
    pub brand_color: Option<String>,
    pub days: i64,
    pub window_start: String,
    pub window_end: String,
    pub generated_at: DateTime<Utc>,
    pub components: Vec<StatusCalendarComponent>,
}

async fn get_org(pool: &PgPool, slug: &str) -> Result<OrgFull, ApiError> {
    sqlx::query_as::<_, OrgFull>(
        "SELECT id, name, slug, brand_color, logo_url, announcement_banner \
         FROM organizations WHERE slug = $1",
    )
    .bind(slug)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::NotFound("Status page not found".to_string()))
}

fn worst_rank(status: &str) -> u8 {
    match status {
        "down" => 2,
        "degraded" => 1,
        _ => 0,
    }
}

fn worst_of(counts: &HashMap<&str, i64>) -> String {
    counts
        .iter()
        .max_by_key(|(status, _)| worst_rank(status))
        .map(|(status, _)| (*status).to_string())
        .unwrap_or_else(|| "none".to_string())
}

async fn fetch_day_counts(
    pool: &PgPool,
    monitor_ids: &[i32],
    cutoff: DateTime<Utc>,
) -> Result<HashMap<(i32, NaiveDate), HashMap<String, i64>>, ApiError> {
    if monitor_ids.is_empty() {
        return Ok(HashMap::new());
    }
    let rows = sqlx::query_as::<_, DayCountRow>(
        "SELECT monitor_id, DATE(checked_at) AS day, status, COUNT(*) AS count \
         FROM check_results WHERE monitor_id = ANY($1) AND checked_at >= $2 \
         GROUP BY monitor_id, DATE(checked_at), status",
    )
    .bind(monitor_ids)
    .bind(cutoff)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let mut per_monitor: HashMap<(i32, NaiveDate), HashMap<String, i64>> = HashMap::new();
    for row in rows {
        per_monitor
            .entry((row.monitor_id, row.day))
            .or_default()
            .insert(row.status, row.count);
    }
    Ok(per_monitor)
}

async fn daily_buckets(
    pool: &PgPool,
    monitor_ids: &[i32],
) -> Result<HashMap<i32, Vec<StatusDailyBucket>>, ApiError> {
    let today = Utc::now().date_naive();
    let cutoff = Utc.from_utc_datetime(
        &(today - chrono::Duration::days(DAILY_BUCKET_DAYS - 1))
            .and_hms_opt(0, 0, 0)
            .unwrap(),
    );
    let per_monitor = fetch_day_counts(pool, monitor_ids, cutoff).await?;
    let mut out = HashMap::new();
    for &monitor_id in monitor_ids {
        let mut buckets = Vec::with_capacity(DAILY_BUCKET_DAYS as usize);
        for i in (0..DAILY_BUCKET_DAYS).rev() {
            let day = today - chrono::Duration::days(i);
            let counts: HashMap<&str, i64> = per_monitor
                .get(&(monitor_id, day))
                .map(|m| m.iter().map(|(k, v)| (k.as_str(), *v)).collect())
                .unwrap_or_default();
            let checks: i64 = counts.values().sum();
            let downs = counts.get("down").copied().unwrap_or(0);
            let status = if checks > 0 {
                worst_of(&counts)
            } else {
                "none".to_string()
            };
            buckets.push(StatusDailyBucket {
                date: day.format("%Y-%m-%d").to_string(),
                status,
                checks,
                downs,
            });
        }
        out.insert(monitor_id, buckets);
    }
    Ok(out)
}

async fn upcoming_maintenance(
    pool: &PgPool,
    org_id: i32,
    horizon: DateTime<Utc>,
) -> Result<Vec<StatusUpcomingMaintenance>, ApiError> {
    let now = Utc::now();
    let rows = sqlx::query_as::<_, MaintenanceRow>(
        "SELECT w.id, w.title, w.starts_at, w.ends_at, w.recurrence, w.parent_id, \
         m.name AS monitor_name FROM maintenance_windows w \
         LEFT JOIN monitors m ON m.id = w.monitor_id \
         WHERE w.org_id = $1 AND w.is_public AND w.starts_at <= $2 AND w.ends_at >= $3 \
         ORDER BY w.starts_at",
    )
    .bind(org_id)
    .bind(horizon)
    .bind(now)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(rows
        .into_iter()
        .map(|r| StatusUpcomingMaintenance {
            id: r.id,
            title: r.title,
            starts_at: r.starts_at,
            ends_at: r.ends_at,
            monitor_name: r.monitor_name,
            is_recurring: r.recurrence != "none" || r.parent_id.is_some(),
        })
        .collect())
}

async fn capped_incidents(
    pool: &PgPool,
    org_id: i32,
    condition: &str,
    bind_value: Option<DateTime<Utc>>,
    limit: i64,
) -> Result<(Vec<IncidentRow>, bool), ApiError> {
    // `condition` is one of two fixed SQL fragments built by the caller.
    // When a cutoff bind is present it takes $2 and the limit is $3.
    let limit_ph = if bind_value.is_some() { 3 } else { 2 };
    let sql = format!(
        "SELECT i.id, i.monitor_id, i.heartbeat_id, i.title, i.severity, i.status, \
         i.started_at, i.resolved_at, m.name AS monitor_name \
         FROM incidents i LEFT JOIN monitors m ON m.id = i.monitor_id \
         WHERE i.org_id = $1 AND {condition} ORDER BY i.started_at DESC LIMIT ${limit_ph}",
        condition = condition
    );
    let mut query = sqlx::query_as::<_, IncidentRow>(sqlx::AssertSqlSafe(sql));
    query = query.bind(org_id);
    if let Some(cutoff) = bind_value {
        query = query.bind(cutoff);
    }
    let rows = query
        .bind(limit + 1)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
    let truncated = rows.len() as i64 > limit;
    Ok((rows.into_iter().take(limit as usize).collect(), truncated))
}

async fn public_updates(
    pool: &PgPool,
    incident_ids: &[i32],
    limit: i64,
) -> Result<(HashMap<i32, Vec<StatusIncidentUpdate>>, bool), ApiError> {
    if incident_ids.is_empty() {
        return Ok((HashMap::new(), false));
    }
    let rows = sqlx::query_as::<_, UpdateRow>(
        "SELECT id, incident_id, message, status, created_at FROM incident_updates \
         WHERE incident_id = ANY($1) AND is_public \
         ORDER BY created_at DESC LIMIT $2",
    )
    .bind(incident_ids)
    .bind(limit + 1)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let truncated = rows.len() as i64 > limit;
    let mut updates: HashMap<i32, Vec<StatusIncidentUpdate>> = HashMap::new();
    let mut kept: Vec<UpdateRow> = rows.into_iter().take(limit as usize).collect();
    kept.sort_by_key(|u| u.created_at);
    for u in kept {
        updates
            .entry(u.incident_id)
            .or_default()
            .push(StatusIncidentUpdate {
                id: u.id,
                message: u.message,
                status: u.status,
                created_at: u.created_at,
            });
    }
    Ok((updates, truncated))
}

async fn heartbeat_names(pool: &PgPool, org_id: i32, ids: &[i32]) -> HashMap<i32, String> {
    if ids.is_empty() {
        return HashMap::new();
    }
    sqlx::query_as::<_, (i32, String)>(
        "SELECT id, name FROM heartbeats WHERE org_id = $1 AND id = ANY($2)",
    )
    .bind(org_id)
    .bind(ids)
    .fetch_all(pool)
    .await
    .unwrap_or_default()
    .into_iter()
    .collect()
}

fn to_status_incident(
    row: IncidentRow,
    updates: &HashMap<i32, Vec<StatusIncidentUpdate>>,
    names: &HashMap<i32, String>,
) -> StatusIncident {
    let heartbeat_name = row.heartbeat_id.and_then(|id| names.get(&id).cloned());
    StatusIncident {
        id: row.id,
        monitor_id: row.monitor_id,
        monitor_name: row.monitor_name,
        heartbeat_name,
        title: row.title,
        severity: row.severity,
        status: row.status,
        started_at: row.started_at,
        resolved_at: row.resolved_at,
        updates: updates.get(&row.id).cloned().unwrap_or_default(),
    }
}

fn parse_action_items(raw: &str) -> Vec<ActionItem> {
    serde_json::from_str::<Vec<ActionItem>>(raw).unwrap_or_default()
}

async fn postmortems(
    pool: &PgPool,
    org_id: i32,
    limit: i64,
) -> Result<Vec<StatusPostmortem>, ApiError> {
    let rows = sqlx::query_as::<_, PostmortemRow>(
        "SELECT p.id, p.incident_id, i.title AS incident_title, i.severity, \
         p.summary, p.root_cause, p.impact, p.action_items_json, p.published_at \
         FROM postmortems p JOIN incidents i ON i.id = p.incident_id \
         WHERE p.org_id = $1 AND p.is_public AND p.published_at IS NOT NULL \
         ORDER BY p.published_at DESC LIMIT $2",
    )
    .bind(org_id)
    .bind(limit)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(rows
        .into_iter()
        .map(|r| StatusPostmortem {
            id: r.id,
            incident_id: r.incident_id,
            incident_title: r.incident_title,
            severity: r.severity,
            summary: r.summary,
            root_cause: r.root_cause,
            impact: r.impact,
            action_items: parse_action_items(&r.action_items_json),
            published_at: r.published_at,
        })
        .collect())
}

fn cached<T>(payload: T) -> ([(header::HeaderName, &'static str); 1], Json<T>) {
    ([(header::CACHE_CONTROL, "max-age=60")], Json(payload))
}

#[utoipa::path(
    get,
    path = "/api/v1/status/{slug}",
    operation_id = "public_status_page",
    params(("slug" = String, Path, description = "Tenant status page slug")),
    responses(
        (status = 200, description = "Public status page payload", body = StatusPageResponse),
        (status = 404, description = "Status page not found"),
    ),
)]
pub async fn public_status_page(
    State(state): State<Arc<AppState>>,
    Path(slug): Path<String>,
) -> Result<
    (
        [(header::HeaderName, &'static str); 1],
        Json<StatusPageResponse>,
    ),
    ApiError,
> {
    let pool = state.require_pool()?;
    let org = get_org(pool, &slug).await?;

    let monitors = sqlx::query_as::<_, MonitorLite>(
        "SELECT id, name, is_active, last_status, last_checked_at FROM monitors \
         WHERE org_id = $1 ORDER BY name",
    )
    .bind(org.id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;

    let since = Utc::now() - chrono::Duration::hours(24);
    let uptime_rows = sqlx::query_as::<_, (i32, String, i64)>(
        "SELECT cr.monitor_id, cr.status, COUNT(*) FROM check_results cr \
         JOIN monitors m ON m.id = cr.monitor_id \
         WHERE m.org_id = $1 AND cr.checked_at >= $2 \
         GROUP BY cr.monitor_id, cr.status",
    )
    .bind(org.id)
    .bind(since)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let mut totals: HashMap<i32, HashMap<String, i64>> = HashMap::new();
    for (monitor_id, status, count) in uptime_rows {
        totals.entry(monitor_id).or_default().insert(status, count);
    }

    let monitor_ids: Vec<i32> = monitors.iter().map(|m| m.id).collect();
    let buckets = daily_buckets(pool, &monitor_ids).await?;

    let recent = sqlx::query_as::<_, (i32, String, String, Option<i32>, Option<i32>, DateTime<Utc>)>(
        "SELECT cr.monitor_id, m.name, cr.status, cr.latency_ms, cr.status_code, cr.checked_at \
         FROM check_results cr JOIN monitors m ON m.id = cr.monitor_id \
         WHERE m.org_id = $1 ORDER BY cr.checked_at DESC LIMIT 50",
    )
    .bind(org.id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;

    let resolved_cutoff = Utc::now() - chrono::Duration::days(7);
    let (open_rows, open_truncated) = capped_incidents(
        pool,
        org.id,
        "i.status <> 'resolved'",
        None,
        STATUS_PAGE_OPEN_INCIDENT_LIMIT,
    )
    .await?;
    let (resolved_rows, resolved_truncated) = capped_incidents(
        pool,
        org.id,
        "i.status = 'resolved' AND i.resolved_at >= $3",
        Some(resolved_cutoff),
        STATUS_PAGE_RESOLVED_INCIDENT_LIMIT,
    )
    .await?;

    let all_incidents: Vec<IncidentRow> = open_rows
        .iter()
        .chain(resolved_rows.iter())
        .cloned()
        .collect();
    let incident_ids: Vec<i32> = all_incidents.iter().map(|i| i.id).collect();
    let (updates_by_incident, updates_truncated) =
        public_updates(pool, &incident_ids, STATUS_PAGE_UPDATE_LIMIT).await?;

    let heartbeat_ids: Vec<i32> = all_incidents
        .iter()
        .filter_map(|i| i.heartbeat_id)
        .collect::<HashSet<_>>()
        .into_iter()
        .collect();
    let names = heartbeat_names(pool, org.id, &heartbeat_ids).await;

    let page = StatusPageResponse {
        org_name: org.name.clone(),
        org_slug: org.slug.clone(),
        generated_at: Utc::now(),
        monitors: monitors
            .iter()
            .map(|m| {
                let uptime_percent_24h = totals.get(&m.id).and_then(|t| {
                    let total: i64 = t.values().sum();
                    if total == 0 {
                        return None;
                    }
                    let good = *t.get("up").unwrap_or(&0) + *t.get("degraded").unwrap_or(&0);
                    Some(round_py(100.0 * good as f64 / total as f64, 2))
                });
                StatusMonitor {
                    id: m.id,
                    name: m.name.clone(),
                    is_active: m.is_active,
                    last_status: m.last_status.clone(),
                    last_checked_at: m.last_checked_at,
                    uptime_percent_24h,
                    daily_buckets: buckets.get(&m.id).cloned().unwrap_or_default(),
                }
            })
            .collect(),
        recent_checks: recent
            .into_iter()
            .map(
                |(monitor_id, monitor_name, status, latency_ms, status_code, checked_at)| {
                    StatusCheck {
                        monitor_id,
                        monitor_name,
                        status,
                        latency_ms,
                        status_code,
                        checked_at,
                    }
                },
            )
            .collect(),
        open_incidents: open_rows
            .iter()
            .cloned()
            .map(|row| to_status_incident(row, &updates_by_incident, &names))
            .collect(),
        recently_resolved_incidents: resolved_rows
            .iter()
            .cloned()
            .map(|row| to_status_incident(row, &updates_by_incident, &names))
            .collect(),
        truncated: open_truncated || resolved_truncated || updates_truncated,
        postmortems: postmortems(pool, org.id, 20).await?,
        brand_color: org.brand_color,
        logo_url: org.logo_url,
        announcement_banner: org.announcement_banner,
        upcoming_maintenance: upcoming_maintenance(
            pool,
            org.id,
            Utc::now() + chrono::Duration::days(UPCOMING_MAINTENANCE_DAYS),
        )
        .await?,
    };
    Ok(cached(page))
}

#[utoipa::path(
    post,
    path = "/api/v1/status/{slug}/subscribe",
    operation_id = "status_subscribe",
    params(("slug" = String, Path, description = "Tenant status page slug")),
    responses(
        (status = 200, description = "Already subscribed", body = SubscribeResponse),
        (status = 201, description = "Confirmation sent", body = SubscribeResponse),
        (status = 404, description = "Status page not found"),
    ),
    request_body(content = serde_json::Value, description = "SubscribeRequest"),
)]
pub async fn subscribe(
    State(state): State<Arc<AppState>>,
    Path(slug): Path<String>,
    body: axum::body::Bytes,
) -> Result<(StatusCode, Json<SubscribeResponse>), ApiError> {
    let pool = state.require_pool()?;
    let org_full = get_org(pool, &slug).await?;
    let parsed = parse_json_body(&body)?;
    let email = req_email(&parsed, "email")?;

    if let Some(existing) = find_subscriber(pool, org_full.id, "email", &email).await? {
        let (code, resp) = apply_existing_subscription(
            pool,
            &crate::api::status_subscribers::OrgLite {
                id: org_full.id,
                name: org_full.name.clone(),
                slug: org_full.slug.clone(),
            },
            &existing,
            EMAIL_ALREADY_SUBSCRIBED_MESSAGE,
        )
        .await?;
        return Ok((code, Json(resp)));
    }

    let raw_confirm_token = new_token_urlsafe32();
    let org_id = org_full.id;
    let insert = sqlx::query(
        "INSERT INTO status_subscribers \
         (org_id, channel, endpoint, unsubscribe_token, confirm_token, is_active) \
         VALUES ($1, 'email', $2, $3, $4, FALSE)",
    )
    .bind(org_id)
    .bind(&email)
    .bind(hash_token(&new_token_urlsafe32()))
    .bind(hash_token(&raw_confirm_token))
    .execute(pool)
    .await;
    if insert.is_err() {
        // Issue #137 race-loser settlement via the sequential path.
        match find_subscriber(pool, org_id, "email", &email).await {
            Ok(Some(winner)) => {
                let (code, resp) = apply_existing_subscription(
                    pool,
                    &crate::api::status_subscribers::OrgLite {
                        id: org_id,
                        name: org_full.name.clone(),
                        slug: org_full.slug.clone(),
                    },
                    &winner,
                    EMAIL_ALREADY_SUBSCRIBED_MESSAGE,
                )
                .await?;
                return Ok((code, Json(resp)));
            }
            Ok(None) => return Err(ApiError::Internal),
            Err(_) => {
                return Ok((
                    StatusCode::OK,
                    Json(SubscribeResponse {
                        status: "already_subscribed".to_string(),
                        message: EMAIL_ALREADY_SUBSCRIBED_MESSAGE.to_string(),
                    }),
                ));
            }
        }
    }
    // Confirmation mail (log-only delivery; pending row already committed).
    if let Some(row) = find_subscriber(pool, org_id, "email", &email).await? {
        send_subscription_confirmation(
            &crate::api::status_subscribers::OrgLite {
                id: org_full.id,
                name: org_full.name.clone(),
                slug: org_full.slug.clone(),
            },
            &row,
            &raw_confirm_token,
        )
        .await;
    }
    Ok((
        StatusCode::CREATED,
        Json(SubscribeResponse {
            status: "confirmation_sent".to_string(),
            message:
                "Confirmation sent — follow the link we just emailed to activate status updates."
                    .to_string(),
        }),
    ))
}

fn query_param(params: &HashMap<String, String>, field: &str) -> Result<String, ApiError> {
    params
        .get(field)
        .filter(|v| !v.is_empty())
        .cloned()
        .ok_or_else(|| {
            validation_error(
                vec![serde_json::json!("query"), serde_json::json!(field)],
                "Field required",
                "missing",
            )
        })
}

#[utoipa::path(
    get,
    path = "/api/v1/status/{slug}/subscribe/confirm",
    operation_id = "confirm_subscription",
    params(
        ("slug" = String, Path, description = "Tenant status page slug"),
        ("token" = String, Query, description = "Confirmation token from the email"),
    ),
    responses(
        (status = 200, description = "Subscription confirmed", body = SubscribeResponse),
        (status = 404, description = "Invalid confirmation token"),
    ),
)]
pub async fn confirm_subscription(
    State(state): State<Arc<AppState>>,
    Path(slug): Path<String>,
    Query(params): Query<HashMap<String, String>>,
) -> Result<Json<SubscribeResponse>, ApiError> {
    let pool = state.require_pool()?;
    let org = get_org(pool, &slug).await?;
    let token = query_param(&params, "token")?;
    let affected = sqlx::query(
        "UPDATE status_subscribers SET is_active = TRUE, confirm_token = NULL \
         WHERE org_id = $1 AND confirm_token = $2",
    )
    .bind(org.id)
    .bind(hash_token(&token))
    .execute(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .rows_affected();
    if affected == 0 {
        return Err(ApiError::NotFound("Invalid confirmation token".to_string()));
    }
    Ok(Json(SubscribeResponse {
        status: "confirmed".to_string(),
        message: "Subscription confirmed — you'll be emailed when incidents open or resolve."
            .to_string(),
    }))
}

#[utoipa::path(
    get,
    path = "/api/v1/status/{slug}/unsubscribe",
    operation_id = "status_unsubscribe",
    params(
        ("slug" = String, Path, description = "Tenant status page slug"),
        ("token" = String, Query, description = "Unsubscribe token"),
    ),
    responses(
        (status = 200, description = "Unsubscribed", body = UnsubscribeResponse),
        (status = 404, description = "Invalid unsubscribe token"),
    ),
)]
pub async fn unsubscribe(
    State(state): State<Arc<AppState>>,
    Path(slug): Path<String>,
    Query(params): Query<HashMap<String, String>>,
) -> Result<Json<UnsubscribeResponse>, ApiError> {
    let pool = state.require_pool()?;
    let org = get_org(pool, &slug).await?;
    let token = query_param(&params, "token")?;
    let affected = sqlx::query(
        "UPDATE status_subscribers SET is_active = FALSE, confirm_token = NULL \
         WHERE org_id = $1 AND unsubscribe_token = $2",
    )
    .bind(org.id)
    .bind(hash_token(&token))
    .execute(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .rows_affected();
    if affected == 0 {
        return Err(ApiError::NotFound("Invalid unsubscribe token".to_string()));
    }
    Ok(Json(UnsubscribeResponse {
        status: "unsubscribed".to_string(),
        message: "You have been unsubscribed from status updates.".to_string(),
    }))
}

fn xml_escape(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    for c in text.chars() {
        match c {
            '&' => out.push_str("&amp;"),
            '<' => out.push_str("&lt;"),
            '>' => out.push_str("&gt;"),
            _ => out.push(c),
        }
    }
    out
}

fn badge_svg(message: &str, color: &str) -> String {
    let label_w = (BADGE_LABEL.len() as f64 * 6.6).round() as i64 + 20;
    let msg_w = (message.len() as f64 * 6.6).round() as i64 + 20;
    let total_w = label_w + msg_w;
    let label_text = xml_escape(BADGE_LABEL);
    let msg_text = xml_escape(message);
    format!(
        r##"<svg xmlns="http://www.w3.org/2000/svg" width="{total_w}" height="20" role="img" aria-label="{label_text}: {msg_text}"><linearGradient id="b" x2="0" y2="100%"><stop offset="0" stop-color="#ffffff" stop-opacity=".1"/><stop offset="1" stop-opacity=".1"/></linearGradient><clipPath id="c"><rect width="{total_w}" height="20" rx="3" fill="#fff"/></clipPath><g clip-path="url(#c)"><rect width="{total_w}" height="20" fill="{BADGE_LEFT}"/><rect x="{label_w}" width="{msg_w}" height="20" fill="{color}"/><rect width="{total_w}" height="20" fill="url(#b)"/></g><g fill="#fff" text-anchor="middle" font-family="Verdana,DejaVu Sans,sans-serif" font-size="11"><text x="{}" y="14" textLength="{}" lengthAdjust="spacingAndGlyphs">{label_text}</text><text x="{}" y="14" textLength="{}" lengthAdjust="spacingAndGlyphs">{msg_text}</text></g></svg>"##,
        label_w / 2,
        BADGE_LABEL.len() as f64 * 6.6,
        label_w + msg_w / 2,
        message.len() as f64 * 6.6,
    )
}

fn svg_response(body: String) -> Response {
    Response::builder()
        .header(header::CONTENT_TYPE, "image/svg+xml")
        .header(header::CACHE_CONTROL, "max-age=60")
        .body(axum::body::Body::from(body))
        .unwrap_or_else(|_| Response::new(axum::body::Body::empty()))
}

#[utoipa::path(
    get,
    path = "/api/v1/status/{slug}/badge.svg",
    operation_id = "status_badge",
    params(("slug" = String, Path, description = "Tenant status page slug")),
    responses((status = 200, description = "SVG uptime badge", body = String)),
)]
pub async fn status_badge(
    State(state): State<Arc<AppState>>,
    Path(slug): Path<String>,
) -> Result<Response, ApiError> {
    let pool = state.require_pool()?;
    let org = get_org(pool, &slug).await?;
    let monitors = sqlx::query_as::<_, (i32, Option<String>)>(
        "SELECT id, last_status FROM monitors WHERE org_id = $1",
    )
    .bind(org.id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    if monitors.is_empty() {
        return Ok(svg_response(badge_svg("No Data", BADGE_GRAY)));
    }
    let severities: Vec<String> = sqlx::query_scalar(
        "SELECT DISTINCT severity FROM incidents WHERE org_id = $1 AND status <> 'resolved'",
    )
    .bind(org.id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let (message, color) = if severities.iter().any(|s| s == "critical" || s == "major") {
        ("Major Outage".to_string(), BADGE_BAD.to_string())
    } else if !severities.is_empty() {
        ("Degraded".to_string(), BADGE_WARN.to_string())
    } else if monitors.iter().any(|(_, s)| s.as_deref() == Some("down")) {
        ("Major Outage".to_string(), BADGE_BAD.to_string())
    } else if monitors
        .iter()
        .any(|(_, s)| s.as_deref() == Some("degraded"))
    {
        ("Degraded".to_string(), BADGE_WARN.to_string())
    } else {
        let since = Utc::now() - chrono::Duration::hours(24);
        let (good, total): (Option<i64>, Option<i64>) = sqlx::query_as(
            "SELECT SUM(CASE WHEN cr.status IN ('up', 'degraded') THEN 1 ELSE 0 END), \
             COUNT(*) FROM check_results cr JOIN monitors m ON m.id = cr.monitor_id \
             WHERE m.org_id = $1 AND cr.checked_at >= $2",
        )
        .bind(org.id)
        .bind(since)
        .fetch_one(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
        let (good, total) = (good.unwrap_or(0), total.unwrap_or(0));
        if total > 0 {
            let pct = round_py(100.0 * good as f64 / total as f64, 2);
            (format!("{pct}% uptime"), BADGE_OK.to_string())
        } else {
            ("No Data".to_string(), BADGE_GRAY.to_string())
        }
    };
    Ok(svg_response(badge_svg(&message, &color)))
}

fn rfc822(value: Option<DateTime<Utc>>) -> String {
    value
        .unwrap_or_else(Utc::now)
        .format("%a, %d %b %Y %H:%M:%S +0000")
        .to_string()
}

fn feed_base_url(state: &AppState, headers: &HeaderMap) -> String {
    let base = state.config.public_base_url.trim();
    if !base.is_empty() {
        return format!("{}/", base.trim_end_matches('/'));
    }
    let host = headers
        .get(header::HOST)
        .and_then(|v| v.to_str().ok())
        .filter(|h| !h.is_empty())
        .unwrap_or("localhost");
    let scheme = headers
        .get("x-forwarded-proto")
        .and_then(|v| v.to_str().ok())
        .filter(|s| matches!(*s, "http" | "https"))
        .unwrap_or("http");
    format!("{scheme}://{host}/")
}

#[utoipa::path(
    get,
    path = "/api/v1/status/{slug}/feed.xml",
    operation_id = "status_feed",
    params(("slug" = String, Path, description = "Tenant status page slug")),
    responses((status = 200, description = "RSS 2.0 feed", body = String)),
)]
pub async fn status_feed(
    State(state): State<Arc<AppState>>,
    Path(slug): Path<String>,
    headers: HeaderMap,
) -> Result<Response, ApiError> {
    let pool = state.require_pool()?;
    let org = get_org(pool, &slug).await?;
    let feed_link = format!("{}status/{}", feed_base_url(&state, &headers), org.slug);
    let cutoff = Utc::now() - chrono::Duration::days(FEED_WINDOW_DAYS);
    let incidents = sqlx::query_as::<_, IncidentRow>(
        "SELECT i.id, i.monitor_id, i.heartbeat_id, i.title, i.severity, i.status, \
         i.started_at, i.resolved_at, NULL::text AS monitor_name FROM incidents i \
         WHERE i.org_id = $1 AND i.started_at >= $2 \
         AND (i.status <> 'resolved' OR i.resolved_at >= $2) \
         ORDER BY i.started_at DESC LIMIT $3",
    )
    .bind(org.id)
    .bind(cutoff)
    .bind(FEED_ITEM_LIMIT)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let pms = postmortems(pool, org.id, FEED_ITEM_LIMIT).await?;

    let mut xml = String::from("<?xml version='1.0' encoding='UTF-8'?>\n");
    xml.push_str("<rss version=\"2.0\"><channel>");
    let text = |xml: &mut String, tag: &str, value: &str| {
        xml.push_str(&format!("<{tag}>{}</{tag}>", xml_escape(value)));
    };
    text(&mut xml, "title", &format!("{} — status updates", org.name));
    text(&mut xml, "link", &feed_link);
    text(
        &mut xml,
        "description",
        &format!(
            "Recent incidents and published postmortems for {}.",
            org.name
        ),
    );
    text(&mut xml, "language", "en");
    text(&mut xml, "lastBuildDate", &rfc822(Some(Utc::now())));

    for inc in &incidents {
        xml.push_str("<item>");
        text(&mut xml, "title", &format!("Incident: {}", inc.title));
        text(
            &mut xml,
            "description",
            &format!("{} incident — status: {}.", inc.severity, inc.status),
        );
        text(
            &mut xml,
            "link",
            &format!("{feed_link}#incident-{}", inc.id),
        );
        xml.push_str(&format!(
            "<guid isPermaLink=\"false\">pulsegrid:incident:{}</guid>",
            inc.id
        ));
        text(&mut xml, "pubDate", &rfc822(Some(inc.started_at)));
        xml.push_str("</item>");
    }
    for pm in &pms {
        xml.push_str("<item>");
        text(
            &mut xml,
            "title",
            &format!("Postmortem: {}", pm.incident_title),
        );
        text(
            &mut xml,
            "description",
            pm.summary
                .as_deref()
                .unwrap_or(&format!("{} incident postmortem published.", pm.severity)),
        );
        text(
            &mut xml,
            "link",
            &format!("{feed_link}#postmortem-{}", pm.id),
        );
        xml.push_str(&format!(
            "<guid isPermaLink=\"false\">pulsegrid:postmortem:{}</guid>",
            pm.id
        ));
        text(&mut xml, "pubDate", &rfc822(pm.published_at));
        xml.push_str("</item>");
    }
    xml.push_str("</channel></rss>");

    Ok(Response::builder()
        .header(header::CONTENT_TYPE, "application/rss+xml")
        .header(header::CACHE_CONTROL, "max-age=60")
        .body(axum::body::Body::from(xml))
        .unwrap_or_else(|_| Response::new(axum::body::Body::empty())))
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
            vec![serde_json::json!("query"), serde_json::json!(field)],
            "Input should be a valid integer",
            "int_parsing",
        )
    })
}

fn parse_window(
    params: &HashMap<String, String>,
    field: &str,
    default: i64,
    max: i64,
) -> Result<i64, ApiError> {
    let value = parse_query_int(params, field, default)?;
    if value < 1 {
        return Err(validation_error(
            vec![serde_json::json!("query"), serde_json::json!(field)],
            "Input should be greater than or equal to 1",
            "greater_than_equal",
        ));
    }
    if value > max {
        return Err(validation_error(
            vec![serde_json::json!("query"), serde_json::json!(field)],
            &format!("Input should be less than or equal to {max}"),
            "less_than_equal",
        ));
    }
    Ok(value)
}

fn month_floor(months: i64, today: NaiveDate) -> NaiveDate {
    let total = today.year() as i64 * 12 + (today.month() as i64 - 1) - (months - 1);
    let (year, month0) = div_mod(total, 12);
    NaiveDate::from_ymd_opt(year as i32, (month0 + 1) as u32, 1).unwrap_or(today)
}

fn div_mod(a: i64, b: i64) -> (i64, i64) {
    let q = a.div_euclid(b);
    (q, a.rem_euclid(b))
}

async fn history_payload(
    pool: &PgPool,
    org: &OrgFull,
    months: i64,
) -> Result<StatusHistoryResponse, ApiError> {
    let today = Utc::now().date_naive();
    let window_start = month_floor(months, today);
    let cutoff = Utc.from_utc_datetime(&window_start.and_hms_opt(0, 0, 0).unwrap());
    let rows = sqlx::query_as::<_, IncidentRow>(
        "SELECT i.id, i.monitor_id, i.heartbeat_id, i.title, i.severity, i.status, \
         i.started_at, i.resolved_at, m.name AS monitor_name FROM incidents i \
         LEFT JOIN monitors m ON m.id = i.monitor_id \
         WHERE i.org_id = $1 AND i.started_at >= $2 \
         ORDER BY i.started_at DESC LIMIT $3",
    )
    .bind(org.id)
    .bind(cutoff)
    .bind(HISTORY_INCIDENT_LIMIT + 1)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let mut truncated = rows.len() as i64 > HISTORY_INCIDENT_LIMIT;
    let rows: Vec<IncidentRow> = rows
        .into_iter()
        .take(HISTORY_INCIDENT_LIMIT as usize)
        .collect();
    let incident_ids: Vec<i32> = rows.iter().map(|i| i.id).collect();
    let (updates_by_incident, updates_truncated) =
        public_updates(pool, &incident_ids, HISTORY_UPDATE_LIMIT).await?;
    truncated |= updates_truncated;

    let mut by_month: BTreeMap<String, Vec<StatusArchiveIncident>> = BTreeMap::new();
    for row in rows {
        by_month
            .entry(row.started_at.format("%Y-%m").to_string())
            .or_default()
            .push(StatusArchiveIncident {
                id: row.id,
                monitor_id: row.monitor_id,
                monitor_name: row.monitor_name,
                title: row.title,
                severity: row.severity,
                status: row.status,
                started_at: row.started_at,
                resolved_at: row.resolved_at,
                updates: updates_by_incident
                    .get(&row.id)
                    .cloned()
                    .unwrap_or_default(),
            });
    }
    Ok(StatusHistoryResponse {
        org_slug: org.slug.clone(),
        org_name: org.name.clone(),
        brand_color: org.brand_color.clone(),
        months_returned: months,
        window_start: window_start.format("%Y-%m-%d").to_string(),
        generated_at: Utc::now(),
        truncated,
        months: by_month
            .into_iter()
            .rev()
            .map(|(month, incidents)| StatusArchiveMonth { month, incidents })
            .collect(),
    })
}

#[utoipa::path(
    get,
    path = "/api/v1/public/status/{slug}/history",
    operation_id = "public_status_history",
    params(
        ("slug" = String, Path, description = "Tenant status page slug"),
        ("months" = Option<i64>, Query, description = "Calendar months of archive (1-12, default 3)"),
    ),
    responses(
        (status = 200, description = "Incident history archive", body = StatusHistoryResponse),
        (status = 404, description = "Status page not found"),
    ),
)]
pub async fn public_status_history(
    State(state): State<Arc<AppState>>,
    Path(slug): Path<String>,
    Query(params): Query<HashMap<String, String>>,
) -> Result<
    (
        [(header::HeaderName, &'static str); 1],
        Json<StatusHistoryResponse>,
    ),
    ApiError,
> {
    let months = parse_window(
        &params,
        "months",
        HISTORY_MONTHS_DEFAULT,
        HISTORY_MONTHS_MAX,
    )?;
    let pool = state.require_pool()?;
    let org = get_org(pool, &slug).await?;
    Ok(cached(history_payload(pool, &org, months).await?))
}

#[utoipa::path(
    get,
    path = "/api/v1/status/{slug}/history.json",
    operation_id = "status_history_json",
    params(
        ("slug" = String, Path, description = "Tenant status page slug"),
        ("months" = Option<i64>, Query, description = "Calendar months of archive (1-12, default 3)"),
    ),
    responses(
        (status = 200, description = "Incident history archive (JSON mirror)", body = StatusHistoryResponse),
        (status = 404, description = "Status page not found"),
    ),
)]
pub async fn status_history_json(
    State(state): State<Arc<AppState>>,
    Path(slug): Path<String>,
    Query(params): Query<HashMap<String, String>>,
) -> Result<
    (
        [(header::HeaderName, &'static str); 1],
        Json<StatusHistoryResponse>,
    ),
    ApiError,
> {
    let months = parse_window(
        &params,
        "months",
        HISTORY_MONTHS_DEFAULT,
        HISTORY_MONTHS_MAX,
    )?;
    let pool = state.require_pool()?;
    let org = get_org(pool, &slug).await?;
    Ok(cached(history_payload(pool, &org, months).await?))
}

async fn uptime_calendar(
    pool: &PgPool,
    monitors: &[MonitorLite],
    days: i64,
) -> Result<Vec<StatusCalendarComponent>, ApiError> {
    let today = Utc::now().date_naive();
    let cutoff = Utc.from_utc_datetime(
        &(today - chrono::Duration::days(days - 1))
            .and_hms_opt(0, 0, 0)
            .unwrap(),
    );
    let monitor_ids: Vec<i32> = monitors.iter().map(|m| m.id).collect();
    let per_monitor = fetch_day_counts(pool, &monitor_ids, cutoff).await?;
    let mut components = Vec::with_capacity(monitors.len());
    for m in monitors {
        let mut cal_days = Vec::with_capacity(days as usize);
        let (mut good_total, mut checks_total) = (0i64, 0i64);
        for i in (0..days).rev() {
            let day = today - chrono::Duration::days(i);
            let counts: HashMap<&str, i64> = per_monitor
                .get(&(m.id, day))
                .map(|map| map.iter().map(|(k, v)| (k.as_str(), *v)).collect())
                .unwrap_or_default();
            let checks: i64 = counts.values().sum();
            let downs = counts.get("down").copied().unwrap_or(0);
            let good = checks - downs;
            let status = if checks > 0 {
                worst_of(&counts)
            } else {
                "none".to_string()
            };
            cal_days.push(StatusCalendarDay {
                date: day.format("%Y-%m-%d").to_string(),
                status,
                checks,
                downs,
                uptime_percent: if checks > 0 {
                    Some(round_py(100.0 * good as f64 / checks as f64, 2))
                } else {
                    None
                },
            });
            good_total += good;
            checks_total += checks;
        }
        components.push(StatusCalendarComponent {
            monitor_id: m.id,
            name: m.name.clone(),
            is_active: m.is_active,
            uptime_percent: if checks_total > 0 {
                Some(round_py(100.0 * good_total as f64 / checks_total as f64, 2))
            } else {
                None
            },
            days: cal_days,
        });
    }
    Ok(components)
}

#[utoipa::path(
    get,
    path = "/api/v1/public/status/{slug}/calendar",
    operation_id = "public_status_calendar",
    params(
        ("slug" = String, Path, description = "Tenant status page slug"),
        ("days" = Option<i64>, Query, description = "Calendar window in days (1-365, default 90)"),
    ),
    responses(
        (status = 200, description = "Per-day uptime calendar", body = StatusCalendarResponse),
        (status = 404, description = "Status page not found"),
    ),
)]
pub async fn public_status_calendar(
    State(state): State<Arc<AppState>>,
    Path(slug): Path<String>,
    Query(params): Query<HashMap<String, String>>,
) -> Result<Json<StatusCalendarResponse>, ApiError> {
    let days = parse_window(&params, "days", CALENDAR_DAYS_DEFAULT, CALENDAR_DAYS_MAX)?;
    let pool = state.require_pool()?;
    let org = get_org(pool, &slug).await?;
    let monitors = sqlx::query_as::<_, MonitorLite>(
        "SELECT id, name, is_active, last_status, last_checked_at FROM monitors \
         WHERE org_id = $1 ORDER BY name",
    )
    .bind(org.id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let components = uptime_calendar(pool, &monitors, days).await?;
    let today = Utc::now().date_naive();
    Ok(Json(StatusCalendarResponse {
        org_slug: org.slug.clone(),
        org_name: org.name.clone(),
        brand_color: org.brand_color,
        days,
        window_start: (today - chrono::Duration::days(days - 1))
            .format("%Y-%m-%d")
            .to_string(),
        window_end: today.format("%Y-%m-%d").to_string(),
        generated_at: Utc::now(),
        components,
    }))
}

#[utoipa::path(
    get,
    path = "/api/v1/public/status/{slug}/maintenance",
    operation_id = "public_status_maintenance",
    params(
        ("slug" = String, Path, description = "Tenant status page slug"),
        ("days" = Option<i64>, Query, description = "Look-ahead window in days (1-90, default 30)"),
    ),
    responses(
        (status = 200, description = "Public maintenance windows", body = [StatusUpcomingMaintenance]),
        (status = 404, description = "Status page not found"),
    ),
)]
pub async fn public_status_maintenance(
    State(state): State<Arc<AppState>>,
    Path(slug): Path<String>,
    Query(params): Query<HashMap<String, String>>,
) -> Result<Json<Vec<StatusUpcomingMaintenance>>, ApiError> {
    let days = parse_window(
        &params,
        "days",
        MAINTENANCE_LIST_DAYS_DEFAULT,
        MAINTENANCE_LIST_DAYS_MAX,
    )?;
    let pool = state.require_pool()?;
    let org = get_org(pool, &slug).await?;
    Ok(Json(
        upcoming_maintenance(pool, org.id, Utc::now() + chrono::Duration::days(days)).await?,
    ))
}

#[utoipa::path(
    get,
    path = "/api/v1/public/status/{slug}/maintenance.ics",
    operation_id = "public_status_maintenance_ics",
    params(("slug" = String, Path, description = "Tenant status page slug")),
    responses((status = 200, description = "RFC 5545 maintenance calendar feed", body = String)),
)]
pub async fn public_status_maintenance_ics(
    State(state): State<Arc<AppState>>,
    Path(slug): Path<String>,
) -> Result<Response, ApiError> {
    let pool = state.require_pool()?;
    let org = get_org(pool, &slug).await?;
    let now = Utc::now();
    let rows = sqlx::query_as::<_, MaintenanceRow>(
        "SELECT w.id, w.title, w.starts_at, w.ends_at, w.recurrence, w.parent_id, \
         m.name AS monitor_name FROM maintenance_windows w \
         LEFT JOIN monitors m ON m.id = w.monitor_id \
         WHERE w.org_id = $1 AND w.is_public AND w.ends_at >= $2 AND w.starts_at <= $3 \
         ORDER BY w.starts_at",
    )
    .bind(org.id)
    .bind(now - chrono::Duration::days(ICS_LOOKBACK_DAYS))
    .bind(now + chrono::Duration::days(ICS_LOOKAHEAD_DAYS))
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let events: Vec<IcsEvent> = rows
        .into_iter()
        .map(|r| {
            let description = match &r.monitor_name {
                None => "Scope: all monitors.".to_string(),
                Some(name) => format!("Scope: monitor {name}."),
            };
            IcsEvent::new(
                format!(
                    "pulsegrid-{}-{}-{}@pulsegrid",
                    org.id,
                    r.id,
                    r.starts_at.format("%Y%m%dT%H%M%SZ")
                ),
                r.starts_at,
                r.ends_at,
                r.title,
            )
            .with_description(description)
        })
        .collect();
    let ics = to_ics(&events, &org.name, None, None);
    Ok(Response::builder()
        .header(header::CONTENT_TYPE, "text/calendar; charset=utf-8")
        .header(
            header::CONTENT_DISPOSITION,
            "attachment; filename=\"pulsegrid-maintenance.ics\"",
        )
        .header(header::CACHE_CONTROL, "max-age=60")
        .body(axum::body::Body::from(ics))
        .unwrap_or_else(|_| Response::new(axum::body::Body::empty())))
}
#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn month_floor_counts_current_month() {
        assert_eq!(
            month_floor(1, NaiveDate::from_ymd_opt(2026, 12, 24).unwrap()),
            NaiveDate::from_ymd_opt(2026, 12, 1).unwrap()
        );
        assert_eq!(
            month_floor(3, NaiveDate::from_ymd_opt(2026, 1, 15).unwrap()),
            NaiveDate::from_ymd_opt(2025, 11, 1).unwrap()
        );
    }

    #[test]
    fn badge_widths_and_escaping() {
        let svg = badge_svg("99.9% uptime", BADGE_OK);
        assert!(svg.contains("width=\"200\"") || svg.contains("height=\"20\""));
        assert!(badge_svg("<x>", BADGE_BAD).contains("&lt;x&gt;"));
    }

    #[test]
    fn worst_of_prefers_down() {
        let mut counts: HashMap<&str, i64> = HashMap::new();
        counts.insert("up", 3);
        counts.insert("degraded", 1);
        counts.insert("down", 1);
        assert_eq!(worst_of(&counts), "down");
        assert_eq!(worst_of(&HashMap::new()), "none");
    }
}
