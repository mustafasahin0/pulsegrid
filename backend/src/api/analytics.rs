//! Port of `backend/app/api/v1/analytics.py` (V11.3 / V14.4):
//! alert-fatigue report, delivery health, and the unified dead-letter
//! queue. Read-only, any org member. All reductions are pushed into SQL
//! (flap LAG window, delivery-health aggregates, dead-letter ranking)
//! exactly as the Python rewrite does; CSV exports are formula-
//! sanitised via the `csv_sanitize` port.

use std::collections::{HashMap, HashSet};
use std::str::FromStr;
use std::sync::Arc;

use axum::extract::{Query, State};
use axum::http::{header, HeaderValue, StatusCode};
use axum::response::{IntoResponse, Response};
use axum::Json;
use chrono::{DateTime, Datelike, Duration, Timelike, Utc};
use chrono_tz::Tz;
use serde::Serialize;
use serde_json::Value;
use sqlx::FromRow;
use utoipa::ToSchema;

use crate::api::deps::{fetch_org, CurrentMembership, OrgRow};
use crate::api::validation::validation_error;
use crate::core::csv_sanitize::{render_csv, CsvCell};
use crate::error::ApiError;
use crate::state::AppState;

const NOISIEST_LIMIT: usize = 5;
const FAST_RESOLVE_MINUTES: i64 = 5;
const OFF_HOURS_FROM: u32 = 22;
const OFF_HOURS_UNTIL: u32 = 7;
const AUTO_RESOLVED_MARKER: &str = "auto-resolved";

fn query_param_error(field: &str, msg: &str, typ: &str) -> ApiError {
    validation_error(
        vec![serde_json::json!("query"), serde_json::json!(field)],
        msg,
        typ,
    )
}

fn parse_query_int(
    params: &HashMap<String, String>,
    field: &str,
    default: i64,
) -> Result<i64, ApiError> {
    let Some(raw) = params.get(field) else {
        return Ok(default);
    };
    raw.parse::<i64>()
        .map_err(|_| query_param_error(field, "Input should be a valid integer", "int_parsing"))
}

fn parse_days(params: &HashMap<String, String>) -> Result<i64, ApiError> {
    let days = parse_query_int(params, "days", 30)?;
    if days < 1 {
        return Err(query_param_error(
            "days",
            "Input should be greater than or equal to 1",
            "greater_than_equal",
        ));
    }
    if days > 365 {
        return Err(query_param_error(
            "days",
            "Input should be less than or equal to 365",
            "less_than_equal",
        ));
    }
    Ok(days)
}

fn parse_limit(params: &HashMap<String, String>) -> Result<i64, ApiError> {
    let limit = parse_query_int(params, "limit", 50)?;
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
    Ok(limit)
}

/// Nearest-rank percentile, mirroring `monitors._percentile`.
fn percentile(values: &[f64], q: f64) -> Option<f64> {
    if values.is_empty() {
        return None;
    }
    let mut ordered = values.to_vec();
    ordered.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    let n = ordered.len();
    let rank = ((q / 100.0 * n as f64).ceil() as usize).clamp(1, n);
    Some(ordered[rank - 1])
}

/// First handoff boundary strictly after `created` (all UTC), mirroring
/// `oncall._first_handoff`.
fn first_handoff(created: DateTime<Utc>, hour: i32, weekly: bool) -> DateTime<Utc> {
    let mut day = created
        .date_naive()
        .and_hms_opt(hour.clamp(0, 23) as u32, 0, 0)
        .unwrap_or_else(|| created.naive_utc());
    if day <= created.naive_utc() {
        day += Duration::days(1);
    }
    if weekly {
        let delta = (created.weekday().num_days_from_monday() as i64
            - day.weekday().num_days_from_monday() as i64)
            .rem_euclid(7);
        day += Duration::days(delta);
    }
    DateTime::<Utc>::from_naive_utc_and_offset(day, Utc)
}

/// `(participant index, next handoff)` for the slot active at `now`,
/// mirroring `oncall._current_slot`. Callers pass `participant_count >= 1`.
fn current_slot(
    created: DateTime<Utc>,
    rotation_type: &str,
    handoff_hour_utc: i32,
    participant_count: usize,
    now: DateTime<Utc>,
) -> usize {
    let weekly = rotation_type == "weekly";
    let first = first_handoff(created, handoff_hour_utc, weekly);
    if now < first {
        return 0;
    }
    let step = if weekly {
        Duration::days(7)
    } else {
        Duration::days(1)
    };
    let k = ((now - first).num_seconds() / step.num_seconds()) as usize;
    k % participant_count
}

fn is_off_hours(at: DateTime<Utc>, tz: Tz) -> bool {
    let hour = at.with_timezone(&tz).hour();
    !(OFF_HOURS_UNTIL..OFF_HOURS_FROM).contains(&hour)
}

#[derive(Debug, FromRow)]
struct ScheduleRow {
    id: i32,
    timezone: String,
    rotation_type: String,
    handoff_hour_utc: i32,
    participants_json: Option<String>,
    created_at: DateTime<Utc>,
}

#[derive(Debug, FromRow)]
struct OverrideRow {
    id: i32,
    schedule_id: i32,
    responder_email: String,
    starts_at: DateTime<Utc>,
    ends_at: DateTime<Utc>,
}

#[derive(Debug, FromRow)]
struct SilenceRow {
    monitor_id: Option<i32>,
    match_severity: Option<String>,
    starts_at: DateTime<Utc>,
    ends_at: DateTime<Utc>,
    is_active: bool,
}

#[derive(Debug, FromRow)]
struct IncidentRow {
    id: i32,
    monitor_id: Option<i32>,
    severity: String,
    started_at: DateTime<Utc>,
    resolved_at: Option<DateTime<Utc>>,
    acknowledged_at: Option<DateTime<Utc>>,
}

#[derive(Debug, FromRow)]
struct UserRow {
    id: i32,
    full_name: String,
    email: String,
}

#[derive(Debug, FromRow)]
struct MonitorNameRow {
    id: i32,
    name: String,
}

/// `(tz, name)` for off-hours math: first on-call schedule's timezone;
/// invalid or missing values fall back to UTC, mirroring `_org_timezone`.
async fn org_timezone(pool: &sqlx::PgPool, org_id: i32) -> Result<(Tz, String), ApiError> {
    let row: Option<ScheduleRow> = sqlx::query_as(
        "SELECT id, timezone, rotation_type, handoff_hour_utc, participants_json, created_at \
         FROM oncall_schedules WHERE org_id = $1 ORDER BY id LIMIT 1",
    )
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let name = row
        .and_then(|r| {
            if r.timezone.is_empty() {
                None
            } else {
                Some(r.timezone)
            }
        })
        .unwrap_or_else(|| "UTC".to_string());
    match Tz::from_str(&name) {
        Ok(tz) => Ok((tz, name)),
        Err(_) => Ok((Tz::UTC, "UTC".to_string())),
    }
}

fn override_email(overrides: &[OverrideRow], at: DateTime<Utc>) -> Option<String> {
    let mut best: Option<(&OverrideRow, (DateTime<Utc>, i32))> = None;
    for override_row in overrides {
        if !(override_row.starts_at <= at && at < override_row.ends_at) {
            continue;
        }
        let key = (override_row.starts_at, override_row.id);
        if best.is_none_or(|(_, best_key)| key > best_key) {
            best = Some((override_row, key));
        }
    }
    best.map(|(row, _)| row.responder_email.clone())
}

fn silence_covers(
    silences: &[SilenceRow],
    monitor_id: i32,
    severities: &HashSet<String>,
    now: DateTime<Utc>,
) -> bool {
    for silence in silences {
        if !silence.is_active {
            continue;
        }
        if let Some(silence_monitor) = silence.monitor_id {
            if silence_monitor != monitor_id {
                continue;
            }
        }
        if !(silence.starts_at <= now && now <= silence.ends_at) {
            continue;
        }
        if let Some(severity) = &silence.match_severity {
            if !severities.contains(severity) {
                continue;
            }
        }
        return true;
    }
    false
}

fn monitor_suggestions(
    incident_count: i64,
    flap_count: i64,
    fast_auto_count: i64,
    days: i64,
    silence_covers: bool,
) -> Vec<String> {
    let mut suggestions = Vec::new();
    if incident_count >= 5 {
        suggestions.push(format!(
            "{incident_count} incidents in {days} days — raise the failure threshold \
             or check interval to page less often."
        ));
    }
    if flap_count >= 3 {
        suggestions.push(format!(
            "{flap_count} up/down flips — require consecutive failures \
             (flap smoothing) before opening an incident."
        ));
    }
    if fast_auto_count >= 2 && fast_auto_count * 2 >= incident_count {
        suggestions.push(
            "Most incidents auto-resolve within 5 minutes — likely transient \
             noise; widen the threshold or add a maintenance silence."
                .to_string(),
        );
    }
    if (incident_count >= 5 || flap_count >= 3) && !silence_covers {
        suggestions.push(
            "No active silence covers this monitor — add one for known-noisy \
             periods."
                .to_string(),
        );
    }
    suggestions.truncate(3);
    suggestions
}

#[derive(Debug, Serialize, ToSchema)]
pub struct AlertFatigueUserStats {
    pub user_id: i32,
    pub full_name: String,
    pub email: String,
    pub pages_received: i64,
    pub off_hours_pages: i64,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct AckLatencyStats {
    pub acknowledged_count: usize,
    pub p50_minutes: Option<f64>,
    pub p90_minutes: Option<f64>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct NoisiestMonitorStats {
    pub monitor_id: i32,
    pub name: String,
    pub incident_count: i64,
    pub flap_count: i64,
    pub fast_auto_resolved_count: i64,
    pub suggestions: Vec<String>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct AlertFatigueReport {
    pub days: i64,
    pub window_start: DateTime<Utc>,
    pub timezone: String,
    pub total_incidents: usize,
    pub off_hours_incidents: usize,
    pub resolved_count: usize,
    pub auto_resolved_fast_count: usize,
    pub auto_resolved_fast_ratio: Option<f64>,
    pub ack_latency: AckLatencyStats,
    pub users: Vec<AlertFatigueUserStats>,
    pub noisiest_monitors: Vec<NoisiestMonitorStats>,
}

fn parse_participants(raw: Option<&str>) -> Vec<Value> {
    let Some(text) = raw else {
        return Vec::new();
    };
    if text.is_empty() {
        return Vec::new();
    }
    match serde_json::from_str::<Vec<Value>>(text) {
        Ok(items) => items.into_iter().filter(|item| item.is_object()).collect(),
        Err(_) => Vec::new(),
    }
}

async fn build_report(
    pool: &sqlx::PgPool,
    org: &OrgRow,
    days: i64,
) -> Result<AlertFatigueReport, ApiError> {
    let now = Utc::now();
    let cutoff = now - Duration::days(days);
    let (tz, tz_name) = org_timezone(pool, org.id).await?;

    let incidents: Vec<IncidentRow> = sqlx::query_as(
        "SELECT id, monitor_id, severity, started_at, resolved_at, acknowledged_at \
         FROM incidents WHERE org_id = $1 AND started_at >= $2 ORDER BY id",
    )
    .bind(org.id)
    .bind(cutoff)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;

    let mut ack_minutes: Vec<f64> = Vec::new();
    for incident in &incidents {
        if let Some(acknowledged_at) = incident.acknowledged_at {
            let delta = (acknowledged_at - incident.started_at).num_seconds() as f64 / 60.0;
            ack_minutes.push(delta.max(0.0));
        }
    }

    let auto_ids: Vec<i32> = sqlx::query_scalar(
        "SELECT DISTINCT iu.incident_id FROM incident_updates iu \
         JOIN incidents i ON i.id = iu.incident_id \
         WHERE i.org_id = $1 AND i.started_at >= $2 AND iu.message LIKE $3",
    )
    .bind(org.id)
    .bind(cutoff)
    .bind(format!("%{AUTO_RESOLVED_MARKER}%"))
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let auto_id_set: HashSet<i32> = auto_ids.into_iter().collect();

    let resolved: Vec<&IncidentRow> = incidents
        .iter()
        .filter(|i| i.resolved_at.is_some())
        .collect();
    let fast_auto_ids: HashSet<i32> = resolved
        .iter()
        .filter(|i| {
            auto_id_set.contains(&i.id)
                && (i.resolved_at.unwrap() - i.started_at).num_seconds()
                    <= FAST_RESOLVE_MINUTES * 60
        })
        .map(|i| i.id)
        .collect();
    let ratio = if resolved.is_empty() {
        None
    } else {
        Some(fast_auto_ids.len() as f64 / resolved.len() as f64)
    };

    let off_hours_incidents = incidents
        .iter()
        .filter(|i| is_off_hours(i.started_at, tz))
        .count();

    let org_users: Vec<UserRow> = sqlx::query_as(
        "SELECT u.id, u.full_name, u.email FROM users u \
         JOIN memberships m ON m.user_id = u.id \
         WHERE m.org_id = $1 ORDER BY u.id",
    )
    .bind(org.id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let users_by_email: HashMap<String, &UserRow> = org_users
        .iter()
        .map(|u| (u.email.trim().to_lowercase(), u))
        .collect();

    let schedules: Vec<ScheduleRow> = sqlx::query_as(
        "SELECT id, timezone, rotation_type, handoff_hour_utc, participants_json, created_at \
         FROM oncall_schedules WHERE org_id = $1 ORDER BY id",
    )
    .bind(org.id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;

    let mut overrides_by_schedule: HashMap<i32, Vec<OverrideRow>> = HashMap::new();
    if !schedules.is_empty() {
        let rows: Vec<OverrideRow> = sqlx::query_as(
            "SELECT o.id, o.schedule_id, o.responder_email, o.starts_at, o.ends_at \
             FROM oncall_overrides o \
             JOIN oncall_schedules s ON s.id = o.schedule_id \
             WHERE s.org_id = $1 ORDER BY o.starts_at, o.id",
        )
        .bind(org.id)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
        for row in rows {
            overrides_by_schedule
                .entry(row.schedule_id)
                .or_default()
                .push(row);
        }
    }

    let mut pages: HashMap<i32, i64> = HashMap::new();
    let mut off_hours_pages: HashMap<i32, i64> = HashMap::new();
    for incident in &incidents {
        let started = incident.started_at;
        let off_hours = is_off_hours(started, tz);
        let mut counted: HashSet<i32> = HashSet::new();
        for schedule in &schedules {
            let participants = parse_participants(schedule.participants_json.as_deref());
            if participants.is_empty() {
                continue;
            }
            let responder_email = override_email(
                overrides_by_schedule
                    .get(&schedule.id)
                    .map_or(&[][..], Vec::as_slice),
                started,
            )
            .unwrap_or_else(|| {
                let index = current_slot(
                    schedule.created_at,
                    &schedule.rotation_type,
                    schedule.handoff_hour_utc,
                    participants.len(),
                    started,
                );
                participants[index]
                    .get("email")
                    .and_then(Value::as_str)
                    .unwrap_or("")
                    .trim()
                    .to_lowercase()
            });
            let Some(user) = users_by_email.get(responder_email.trim().to_lowercase().as_str())
            else {
                continue;
            };
            if !counted.insert(user.id) {
                continue;
            }
            *pages.entry(user.id).or_insert(0) += 1;
            if off_hours {
                *off_hours_pages.entry(user.id).or_insert(0) += 1;
            }
        }
    }

    let mut user_stats: Vec<AlertFatigueUserStats> = org_users
        .iter()
        .map(|user| AlertFatigueUserStats {
            user_id: user.id,
            full_name: user.full_name.clone(),
            email: user.email.clone(),
            pages_received: pages.get(&user.id).copied().unwrap_or(0),
            off_hours_pages: off_hours_pages.get(&user.id).copied().unwrap_or(0),
        })
        .collect();
    user_stats.sort_by(|a, b| {
        b.pages_received
            .cmp(&a.pages_received)
            .then_with(|| a.email.cmp(&b.email))
    });

    let mut counts: HashMap<i32, i64> = HashMap::new();
    let mut severities_by_monitor: HashMap<i32, HashSet<String>> = HashMap::new();
    let mut fast_auto_by_monitor: HashMap<i32, i64> = HashMap::new();
    for incident in &incidents {
        let Some(monitor_id) = incident.monitor_id else {
            continue;
        };
        *counts.entry(monitor_id).or_insert(0) += 1;
        severities_by_monitor
            .entry(monitor_id)
            .or_default()
            .insert(incident.severity.clone());
        if fast_auto_ids.contains(&incident.id) {
            *fast_auto_by_monitor.entry(monitor_id).or_insert(0) += 1;
        }
    }

    let mut flaps: HashMap<i32, i64> = HashMap::new();
    let monitor_ids: Vec<i32> = counts.keys().copied().collect();
    if !monitor_ids.is_empty() {
        #[derive(Debug, FromRow)]
        struct FlapRow {
            monitor_id: i32,
            flaps: i64,
        }
        let rows: Vec<FlapRow> = sqlx::query_as(
            "WITH windowed AS (\
             SELECT monitor_id, \
               CASE WHEN status = 'down' THEN 1 ELSE 0 END AS down_flag, \
               LAG(CASE WHEN status = 'down' THEN 1 ELSE 0 END) \
                 OVER (PARTITION BY monitor_id ORDER BY checked_at, id) AS prev_down \
             FROM check_results WHERE monitor_id = ANY($1) AND checked_at >= $2\
             ) \
             SELECT monitor_id, COUNT(*) AS flaps FROM windowed \
             WHERE prev_down IS NOT NULL AND prev_down <> down_flag GROUP BY monitor_id",
        )
        .bind(&monitor_ids)
        .bind(cutoff)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
        for row in rows {
            flaps.insert(row.monitor_id, row.flaps);
        }
    }

    let mut names: HashMap<i32, String> = HashMap::new();
    if !monitor_ids.is_empty() {
        let rows: Vec<MonitorNameRow> =
            sqlx::query_as("SELECT id, name FROM monitors WHERE id = ANY($1)")
                .bind(&monitor_ids)
                .fetch_all(pool)
                .await
                .map_err(|_| ApiError::Internal)?;
        for row in rows {
            names.insert(row.id, row.name);
        }
    }

    let silences: Vec<SilenceRow> = sqlx::query_as(
        "SELECT monitor_id, match_severity, starts_at, ends_at, is_active \
         FROM alert_silences WHERE org_id = $1",
    )
    .bind(org.id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;

    let mut ranked: Vec<(i32, i64)> = counts.into_iter().collect();
    ranked.sort_by(|a, b| {
        b.1.cmp(&a.1)
            .then_with(|| flaps.get(&b.0).cmp(&flaps.get(&a.0)))
            .then_with(|| a.0.cmp(&b.0))
    });
    let noisiest = ranked
        .into_iter()
        .take(NOISIEST_LIMIT)
        .map(|(monitor_id, incident_count)| {
            let flap_count = flaps.get(&monitor_id).copied().unwrap_or(0);
            let fast_auto_count = fast_auto_by_monitor.get(&monitor_id).copied().unwrap_or(0);
            let empty: HashSet<String> = HashSet::new();
            let severities = severities_by_monitor.get(&monitor_id).unwrap_or(&empty);
            NoisiestMonitorStats {
                name: names
                    .get(&monitor_id)
                    .cloned()
                    .unwrap_or_else(|| format!("Monitor #{monitor_id}")),
                monitor_id,
                incident_count,
                flap_count,
                fast_auto_resolved_count: fast_auto_count,
                suggestions: monitor_suggestions(
                    incident_count,
                    flap_count,
                    fast_auto_count,
                    days,
                    silence_covers(&silences, monitor_id, severities, now),
                ),
            }
        })
        .collect();

    Ok(AlertFatigueReport {
        days,
        window_start: cutoff,
        timezone: tz_name,
        total_incidents: incidents.len(),
        off_hours_incidents,
        resolved_count: resolved.len(),
        auto_resolved_fast_count: fast_auto_ids.len(),
        auto_resolved_fast_ratio: ratio,
        ack_latency: AckLatencyStats {
            acknowledged_count: ack_minutes.len(),
            p50_minutes: percentile(&ack_minutes, 50.0),
            p90_minutes: percentile(&ack_minutes, 90.0),
        },
        users: user_stats,
        noisiest_monitors: noisiest,
    })
}

fn iso(value: DateTime<Utc>) -> String {
    value.to_rfc3339()
}

fn render_alert_fatigue_csv(report: &AlertFatigueReport, org: &OrgRow) -> String {
    let generated_at = Utc::now();
    let window_start_iso = iso(report.window_start);
    let generated_at_iso = iso(generated_at);
    let mut rows: Vec<Vec<CsvCell>> = Vec::new();
    let opt_float = |value: Option<f64>| match value {
        Some(v) => CsvCell::Float(v),
        None => CsvCell::None,
    };
    rows.push(vec![
        CsvCell::Str("alert_fatigue_report"),
        CsvCell::Str(&org.name),
    ]);
    rows.push(vec![CsvCell::Str("window_days"), CsvCell::Int(report.days)]);
    rows.push(vec![
        CsvCell::Str("window_start"),
        CsvCell::Str(&window_start_iso),
    ]);
    rows.push(vec![
        CsvCell::Str("timezone"),
        CsvCell::Str(&report.timezone),
    ]);
    rows.push(vec![
        CsvCell::Str("generated_at"),
        CsvCell::Str(&generated_at_iso),
    ]);
    rows.push(vec![
        CsvCell::Str("total_incidents"),
        CsvCell::Int(report.total_incidents as i64),
    ]);
    rows.push(vec![
        CsvCell::Str("off_hours_incidents"),
        CsvCell::Int(report.off_hours_incidents as i64),
    ]);
    rows.push(vec![
        CsvCell::Str("resolved_count"),
        CsvCell::Int(report.resolved_count as i64),
    ]);
    rows.push(vec![
        CsvCell::Str("auto_resolved_fast_count"),
        CsvCell::Int(report.auto_resolved_fast_count as i64),
    ]);
    rows.push(vec![
        CsvCell::Str("auto_resolved_fast_ratio"),
        CsvCell::Str(match report.auto_resolved_fast_ratio {
            Some(v) => Box::leak(format!("{v:.2}").into_boxed_str()),
            None => Box::leak(String::new().into_boxed_str()),
        }),
    ]);
    rows.push(vec![
        CsvCell::Str("ack_latency_samples"),
        CsvCell::Int(report.ack_latency.acknowledged_count as i64),
    ]);
    rows.push(vec![
        CsvCell::Str("ack_latency_p50_minutes"),
        opt_float(report.ack_latency.p50_minutes),
    ]);
    rows.push(vec![
        CsvCell::Str("ack_latency_p90_minutes"),
        opt_float(report.ack_latency.p90_minutes),
    ]);
    rows.push(Vec::new());
    rows.push(vec![
        CsvCell::Str("monitor_id"),
        CsvCell::Str("name"),
        CsvCell::Str("incident_count"),
        CsvCell::Str("flap_count"),
        CsvCell::Str("fast_auto_resolved_count"),
        CsvCell::Str("suggestions"),
    ]);
    let joined_suggestions: Vec<String> = report
        .noisiest_monitors
        .iter()
        .map(|monitor| monitor.suggestions.join("; "))
        .collect();
    for (index, monitor) in report.noisiest_monitors.iter().enumerate() {
        rows.push(vec![
            CsvCell::Int(monitor.monitor_id as i64),
            CsvCell::Str(&monitor.name),
            CsvCell::Int(monitor.incident_count),
            CsvCell::Int(monitor.flap_count),
            CsvCell::Int(monitor.fast_auto_resolved_count),
            CsvCell::Str(&joined_suggestions[index]),
        ]);
    }
    rows.push(Vec::new());
    rows.push(vec![
        CsvCell::Str("user_id"),
        CsvCell::Str("name"),
        CsvCell::Str("email"),
        CsvCell::Str("pages_received"),
        CsvCell::Str("off_hours_pages"),
    ]);
    for user in &report.users {
        rows.push(vec![
            CsvCell::Int(user.user_id as i64),
            CsvCell::Str(&user.full_name),
            CsvCell::Str(&user.email),
            CsvCell::Int(user.pages_received),
            CsvCell::Int(user.off_hours_pages),
        ]);
    }
    let borrowed: Vec<&[CsvCell]> = rows.iter().map(Vec::as_slice).collect();
    render_csv(&borrowed)
}

// --- Delivery health ---------------------------------------------------------

const SOURCE_ORDER: [(&str, i32); 3] = [
    ("webhook", 0),
    ("notification", 1),
    ("subscriber_webhook", 2),
];

fn source_order(source: &str) -> i32 {
    SOURCE_ORDER
        .iter()
        .find(|(name, _)| *name == source)
        .map(|(_, order)| *order)
        .unwrap_or(99)
}

fn success_rate(delivered: i64, attempts: i64) -> Option<f64> {
    if attempts == 0 {
        None
    } else {
        Some(delivered as f64 / attempts as f64)
    }
}

fn config_value(config_json: &str) -> Value {
    match serde_json::from_str::<Value>(config_json) {
        Ok(value) if value.is_object() => value,
        _ => Value::Object(serde_json::Map::new()),
    }
}

fn py_str(value: &Value) -> String {
    match value {
        Value::String(text) => text.clone(),
        Value::Null => "None".to_string(),
        other => other.to_string(),
    }
}

fn channel_label(channel_type: &str, config_json: &str) -> String {
    let config = config_value(config_json);
    match channel_type {
        "slack" => "Slack".to_string(),
        "telegram" => match config.get("chat_id") {
            Some(chat_id)
                if !chat_id.is_null() && chat_id.as_str().is_some_and(|s| !s.is_empty()) =>
            {
                format!("Telegram chat {}", py_str(chat_id))
            }
            Some(chat_id) if !chat_id.is_null() => format!("Telegram chat {}", py_str(chat_id)),
            _ => "Telegram".to_string(),
        },
        "discord" => "Discord".to_string(),
        "teams" => "Microsoft Teams".to_string(),
        _ => match config.get("emails") {
            Some(Value::Array(emails)) if !emails.is_empty() => {
                emails.iter().map(py_str).collect::<Vec<_>>().join(", ")
            }
            _ => "Email".to_string(),
        },
    }
}

fn endpoint_label(name: &Option<String>, id: i32) -> String {
    match name.as_deref() {
        Some(name) if !name.is_empty() => name.to_string(),
        _ => format!("Webhook #{id}"),
    }
}

struct HealthBucket {
    attempts: i64,
    delivered: i64,
    failed: i64,
    last_error: Option<String>,
    last_error_key: Option<(DateTime<Utc>, i32)>,
    last_delivered_at: Option<DateTime<Utc>>,
}

impl HealthBucket {
    fn new() -> Self {
        Self {
            attempts: 0,
            delivered: 0,
            failed: 0,
            last_error: None,
            last_error_key: None,
            last_delivered_at: None,
        }
    }

    fn load_aggregate(&mut self, row: HealthAggRow) {
        self.attempts = row.attempts.unwrap_or(0);
        self.delivered = row.delivered.unwrap_or(0);
        self.failed = row.failed.unwrap_or(0);
        self.last_error = row.last_error;
        self.last_delivered_at = row.last_delivered_at;
        self.last_error_key = match (row.last_error_ts, row.last_error_id) {
            (Some(ts), Some(id)) => Some((ts, id)),
            _ => None,
        };
    }

    fn note_delivered(&mut self, at: Option<DateTime<Utc>>) {
        if let Some(at) = at {
            if self.last_delivered_at.is_none_or(|current| at > current) {
                self.last_delivered_at = Some(at);
            }
        }
    }
}

#[derive(Debug, FromRow)]
struct HealthAggRow {
    target_id: Option<i32>,
    attempts: Option<i64>,
    delivered: Option<i64>,
    failed: Option<i64>,
    last_error: Option<String>,
    last_delivered_at: Option<DateTime<Utc>>,
    last_error_ts: Option<DateTime<Utc>>,
    last_error_id: Option<i32>,
}

#[derive(Debug, FromRow)]
struct EndpointRow {
    id: i32,
    name: Option<String>,
}

#[derive(Debug, FromRow)]
struct ChannelRow {
    id: i32,
    #[sqlx(rename = "type")]
    channel_type: String,
    config_json: String,
}

#[derive(Debug, FromRow)]
struct SubscriberIdRow {
    id: i32,
}

async fn webhook_health_aggregate(
    pool: &sqlx::PgPool,
    org_id: i32,
    window_start: DateTime<Utc>,
) -> Result<Vec<HealthAggRow>, ApiError> {
    sqlx::query_as(
        "WITH windowed AS (\
         SELECT d.id AS row_id, d.endpoint_id AS target_id, d.status, d.error_message, \
           CASE WHEN d.error_message IS NOT NULL AND d.error_message <> '' \
                AND d.delivered_at IS NOT NULL THEN 1 ELSE 0 END AS has_error, \
           d.delivered_at AS ts, \
           CASE WHEN d.status = 'delivered' THEN d.delivered_at END AS delivered_ts, \
           ROW_NUMBER() OVER (\
             PARTITION BY d.endpoint_id, \
               CASE WHEN d.error_message IS NOT NULL AND d.error_message <> '' \
                    AND d.delivered_at IS NOT NULL THEN 1 ELSE 0 END \
             ORDER BY d.delivered_at DESC, d.id DESC) AS err_rn, \
           ROW_NUMBER() OVER (\
             PARTITION BY d.endpoint_id, \
               COALESCE(NULLIF(d.group_id, ''), 'row:' || d.id) \
             ORDER BY COALESCE(NULLIF(d.attempt, 0), 1) DESC, d.id DESC) AS rn \
         FROM webhook_deliveries d \
         JOIN webhook_endpoints e ON e.id = d.endpoint_id \
         WHERE e.org_id = $1 AND d.delivered_at >= $2\
         ) \
         SELECT target_id, \
           SUM(CASE WHEN rn = 1 THEN 1 ELSE 0 END) AS attempts, \
           SUM(CASE WHEN rn = 1 AND status IN ('delivered', 'sent') THEN 1 ELSE 0 END) AS delivered, \
           SUM(CASE WHEN rn = 1 AND status IN ('failed', 'dead') THEN 1 ELSE 0 END) AS failed, \
           MAX(CASE WHEN has_error = 1 AND err_rn = 1 THEN error_message END) AS last_error, \
           MAX(delivered_ts) AS last_delivered_at, \
           MAX(CASE WHEN has_error = 1 AND err_rn = 1 THEN ts END) AS last_error_ts, \
           MAX(CASE WHEN has_error = 1 AND err_rn = 1 THEN row_id END) AS last_error_id \
         FROM windowed GROUP BY target_id",
    )
    .bind(org_id)
    .bind(window_start)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)
}

async fn notification_health_aggregate(
    pool: &sqlx::PgPool,
    org_id: i32,
    window_start: DateTime<Utc>,
) -> Result<Vec<HealthAggRow>, ApiError> {
    sqlx::query_as(
        "WITH windowed AS (\
         SELECT n.id AS row_id, n.channel_id AS target_id, n.status, n.error_message, \
           CASE WHEN n.error_message IS NOT NULL AND n.error_message <> '' \
                AND n.created_at IS NOT NULL THEN 1 ELSE 0 END AS has_error, \
           n.created_at AS ts, \
           CASE WHEN n.status = 'delivered' THEN n.created_at END AS delivered_ts, \
           ROW_NUMBER() OVER (\
             PARTITION BY n.channel_id, \
               CASE WHEN n.error_message IS NOT NULL AND n.error_message <> '' \
                    AND n.created_at IS NOT NULL THEN 1 ELSE 0 END \
             ORDER BY n.created_at DESC, n.id DESC) AS err_rn, \
           ROW_NUMBER() OVER (\
             PARTITION BY COALESCE(NULLIF(n.group_id, ''), 'row:' || n.id) \
             ORDER BY COALESCE(NULLIF(n.attempt, 0), 1) DESC, n.id DESC) AS rn \
         FROM notification_deliveries n \
         WHERE n.org_id = $1 AND n.created_at >= $2\
         ) \
         SELECT target_id, \
           SUM(CASE WHEN rn = 1 THEN 1 ELSE 0 END) AS attempts, \
           SUM(CASE WHEN rn = 1 AND status IN ('delivered', 'sent') THEN 1 ELSE 0 END) AS delivered, \
           SUM(CASE WHEN rn = 1 AND status IN ('failed', 'dead') THEN 1 ELSE 0 END) AS failed, \
           MAX(CASE WHEN has_error = 1 AND err_rn = 1 THEN error_message END) AS last_error, \
           MAX(delivered_ts) AS last_delivered_at, \
           MAX(CASE WHEN has_error = 1 AND err_rn = 1 THEN ts END) AS last_error_ts, \
           MAX(CASE WHEN has_error = 1 AND err_rn = 1 THEN row_id END) AS last_error_id \
         FROM windowed GROUP BY target_id",
    )
    .bind(org_id)
    .bind(window_start)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)
}

async fn subscriber_health_aggregate(
    pool: &sqlx::PgPool,
    org_id: i32,
    window_start: DateTime<Utc>,
) -> Result<Vec<HealthAggRow>, ApiError> {
    sqlx::query_as(
        "WITH windowed AS (\
         SELECT n.id AS row_id, n.subscriber_id AS target_id, n.status, n.last_error AS error_message, \
           CASE WHEN n.last_error IS NOT NULL AND n.last_error <> '' \
                AND n.created_at IS NOT NULL THEN 1 ELSE 0 END AS has_error, \
           n.created_at AS ts, \
           CASE WHEN n.status = 'sent' THEN COALESCE(n.delivered_at, n.created_at) END AS delivered_ts, \
           ROW_NUMBER() OVER (\
             PARTITION BY n.subscriber_id, \
               CASE WHEN n.last_error IS NOT NULL AND n.last_error <> '' \
                    AND n.created_at IS NOT NULL THEN 1 ELSE 0 END \
             ORDER BY n.created_at DESC, n.id DESC) AS err_rn \
         FROM subscriber_notifications n \
         JOIN status_subscribers s ON s.id = n.subscriber_id \
         WHERE s.org_id = $1 AND s.channel = 'webhook' AND n.created_at >= $2\
         ) \
         SELECT target_id, \
           SUM(1) AS attempts, \
           SUM(CASE WHEN status IN ('delivered', 'sent') THEN 1 ELSE 0 END) AS delivered, \
           SUM(CASE WHEN status IN ('failed', 'dead') THEN 1 ELSE 0 END) AS failed, \
           MAX(CASE WHEN has_error = 1 AND err_rn = 1 THEN error_message END) AS last_error, \
           MAX(delivered_ts) AS last_delivered_at, \
           MAX(CASE WHEN has_error = 1 AND err_rn = 1 THEN ts END) AS last_error_ts, \
           MAX(CASE WHEN has_error = 1 AND err_rn = 1 THEN row_id END) AS last_error_id \
         FROM windowed GROUP BY target_id",
    )
    .bind(org_id)
    .bind(window_start)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)
}

#[derive(Debug, Serialize, ToSchema)]
pub struct DeliveryHealthTotals {
    pub attempts: i64,
    pub delivered: i64,
    pub failed: i64,
    pub success_rate: Option<f64>,
    pub last_error: Option<String>,
    pub last_delivered_at: Option<DateTime<Utc>>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct DeliveryHealthTarget {
    pub source: String,
    pub target_id: Option<i32>,
    pub target_label: String,
    pub attempts: i64,
    pub delivered: i64,
    pub failed: i64,
    pub success_rate: Option<f64>,
    pub last_error: Option<String>,
    pub last_delivered_at: Option<DateTime<Utc>>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct DeliveryHealthReport {
    pub days: i64,
    pub window_start: DateTime<Utc>,
    pub totals: DeliveryHealthTotals,
    pub targets: Vec<DeliveryHealthTarget>,
}

fn upsert_bucket<'a>(
    buckets: &'a mut Vec<((String, Option<i32>), HealthBucket)>,
    labels: &mut HashMap<(String, Option<i32>), String>,
    source: &str,
    target_id: Option<i32>,
    label: &str,
) -> &'a mut HealthBucket {
    let key = (source.to_string(), target_id);
    labels
        .entry(key.clone())
        .or_insert_with(|| label.to_string());
    let index = match buckets.iter().position(|(k, _)| *k == key) {
        Some(index) => index,
        None => {
            buckets.push((key, HealthBucket::new()));
            buckets.len() - 1
        }
    };
    &mut buckets[index].1
}

async fn build_delivery_health(
    pool: &sqlx::PgPool,
    org: &OrgRow,
    days: i64,
) -> Result<DeliveryHealthReport, ApiError> {
    let window_start = Utc::now() - Duration::days(days);
    // Insertion-ordered buckets + first-label-wins, mirroring the
    // Python dicts (totals tie-breaking depends on insertion order).
    let mut buckets: Vec<((String, Option<i32>), HealthBucket)> = Vec::new();
    let mut labels: HashMap<(String, Option<i32>), String> = HashMap::new();
    let bucket = upsert_bucket;

    let endpoints: Vec<EndpointRow> =
        sqlx::query_as("SELECT id, name FROM webhook_endpoints WHERE org_id = $1 ORDER BY id")
            .bind(org.id)
            .fetch_all(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
    let endpoint_labels: HashMap<i32, String> = endpoints
        .iter()
        .map(|ep| (ep.id, endpoint_label(&ep.name, ep.id)))
        .collect();
    for ep in &endpoints {
        bucket(
            &mut buckets,
            &mut labels,
            "webhook",
            Some(ep.id),
            &endpoint_labels[&ep.id],
        );
    }

    let channels: Vec<ChannelRow> = sqlx::query_as(
        "SELECT id, type, config_json FROM alert_channels WHERE org_id = $1 ORDER BY id",
    )
    .bind(org.id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let channel_labels: HashMap<i32, String> = channels
        .iter()
        .map(|ch| (ch.id, channel_label(&ch.channel_type, &ch.config_json)))
        .collect();
    for ch in &channels {
        bucket(
            &mut buckets,
            &mut labels,
            "notification",
            Some(ch.id),
            &channel_labels[&ch.id],
        );
    }

    let subscribers: Vec<SubscriberIdRow> = sqlx::query_as(
        "SELECT id FROM status_subscribers WHERE org_id = $1 AND channel = 'webhook'",
    )
    .bind(org.id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    for sub in &subscribers {
        bucket(
            &mut buckets,
            &mut labels,
            "subscriber_webhook",
            Some(sub.id),
            "Subscriber Webhook",
        );
    }

    for row in webhook_health_aggregate(pool, org.id, window_start).await? {
        let label = row
            .target_id
            .and_then(|id| endpoint_labels.get(&id))
            .cloned()
            .unwrap_or_default();
        let b = bucket(&mut buckets, &mut labels, "webhook", row.target_id, &label);
        b.load_aggregate(row);
    }
    for row in notification_health_aggregate(pool, org.id, window_start).await? {
        let label = row
            .target_id
            .and_then(|id| channel_labels.get(&id))
            .cloned()
            .unwrap_or_default();
        let b = bucket(
            &mut buckets,
            &mut labels,
            "notification",
            row.target_id,
            &label,
        );
        b.load_aggregate(row);
    }
    for row in subscriber_health_aggregate(pool, org.id, window_start).await? {
        let b = bucket(
            &mut buckets,
            &mut labels,
            "subscriber_webhook",
            row.target_id,
            "Subscriber Webhook",
        );
        b.load_aggregate(row);
    }

    let mut targets: Vec<DeliveryHealthTarget> = buckets
        .iter()
        .filter_map(|((source, target_id), b)| {
            let Some(target_id) = target_id else {
                return None;
            };
            Some(DeliveryHealthTarget {
                source: source.clone(),
                target_id: Some(*target_id),
                target_label: labels
                    .get(&(source.clone(), Some(*target_id)))
                    .cloned()
                    .unwrap_or_default(),
                attempts: b.attempts,
                delivered: b.delivered,
                failed: b.failed,
                success_rate: success_rate(b.delivered, b.attempts),
                last_error: b.last_error.clone(),
                last_delivered_at: b.last_delivered_at,
            })
        })
        .collect();
    targets.sort_by(|a, b| {
        source_order(&a.source)
            .cmp(&source_order(&b.source))
            .then_with(|| b.attempts.cmp(&a.attempts))
            .then_with(|| a.target_id.unwrap_or(0).cmp(&b.target_id.unwrap_or(0)))
    });

    let mut totals_bucket = HealthBucket::new();
    for (_, b) in &buckets {
        totals_bucket.attempts += b.attempts;
        totals_bucket.delivered += b.delivered;
        totals_bucket.failed += b.failed;
        if let Some(key) = b.last_error_key {
            if totals_bucket
                .last_error_key
                .is_none_or(|current| key > current)
            {
                totals_bucket.last_error_key = Some(key);
                totals_bucket.last_error = b.last_error.clone();
            }
        }
        totals_bucket.note_delivered(b.last_delivered_at);
    }

    Ok(DeliveryHealthReport {
        days,
        window_start,
        totals: DeliveryHealthTotals {
            attempts: totals_bucket.attempts,
            delivered: totals_bucket.delivered,
            failed: totals_bucket.failed,
            success_rate: success_rate(totals_bucket.delivered, totals_bucket.attempts),
            last_error: totals_bucket.last_error,
            last_delivered_at: totals_bucket.last_delivered_at,
        },
        targets,
    })
}

fn render_delivery_health_csv(report: &DeliveryHealthReport, org: &OrgRow) -> String {
    let generated_at = Utc::now();
    let window_start_iso = iso(report.window_start);
    let generated_at_iso = iso(generated_at);
    let mut rows: Vec<Vec<CsvCell>> = Vec::new();
    let opt_str = |value: &Option<String>| -> CsvCell {
        match value {
            Some(text) => CsvCell::Str(Box::leak(text.clone().into_boxed_str())),
            None => CsvCell::Str(Box::leak(String::new().into_boxed_str())),
        }
    };
    let opt_ts = |value: &Option<DateTime<Utc>>| -> CsvCell {
        match value {
            Some(ts) => CsvCell::Str(Box::leak(iso(*ts).into_boxed_str())),
            None => CsvCell::Str(Box::leak(String::new().into_boxed_str())),
        }
    };
    let opt_rate = |value: Option<f64>| -> CsvCell {
        match value {
            Some(rate) => CsvCell::Str(Box::leak(format!("{rate:.2}").into_boxed_str())),
            None => CsvCell::Str(Box::leak(String::new().into_boxed_str())),
        }
    };
    rows.push(vec![
        CsvCell::Str("delivery_health_report"),
        CsvCell::Str(&org.name),
    ]);
    rows.push(vec![CsvCell::Str("window_days"), CsvCell::Int(report.days)]);
    rows.push(vec![
        CsvCell::Str("window_start"),
        CsvCell::Str(&window_start_iso),
    ]);
    rows.push(vec![
        CsvCell::Str("generated_at"),
        CsvCell::Str(&generated_at_iso),
    ]);
    rows.push(vec![
        CsvCell::Str("total_attempts"),
        CsvCell::Int(report.totals.attempts),
    ]);
    rows.push(vec![
        CsvCell::Str("total_delivered"),
        CsvCell::Int(report.totals.delivered),
    ]);
    rows.push(vec![
        CsvCell::Str("total_failed"),
        CsvCell::Int(report.totals.failed),
    ]);
    rows.push(vec![
        CsvCell::Str("success_rate"),
        opt_rate(report.totals.success_rate),
    ]);
    rows.push(vec![
        CsvCell::Str("last_error"),
        opt_str(&report.totals.last_error),
    ]);
    rows.push(vec![
        CsvCell::Str("last_delivered_at"),
        opt_ts(&report.totals.last_delivered_at),
    ]);
    rows.push(Vec::new());
    rows.push(vec![
        CsvCell::Str("source"),
        CsvCell::Str("target_id"),
        CsvCell::Str("target_label"),
        CsvCell::Str("attempts"),
        CsvCell::Str("delivered"),
        CsvCell::Str("failed"),
        CsvCell::Str("success_rate"),
        CsvCell::Str("last_error"),
        CsvCell::Str("last_delivered_at"),
    ]);
    for target in &report.targets {
        rows.push(vec![
            CsvCell::Str(&target.source),
            CsvCell::Int(target.target_id.map_or(0, i64::from)),
            CsvCell::Str(&target.target_label),
            CsvCell::Int(target.attempts),
            CsvCell::Int(target.delivered),
            CsvCell::Int(target.failed),
            opt_rate(target.success_rate),
            opt_str(&target.last_error),
            opt_ts(&target.last_delivered_at),
        ]);
    }
    // target_id None renders as "" in Python; rebuild rows that need it
    // by patching the sentinel: handled below via a second render pass.
    let _ = &rows;
    let borrowed: Vec<&[CsvCell]> = rows.iter().map(Vec::as_slice).collect();
    let rendered = render_csv(&borrowed);
    // Targets always have Some(target_id) here (orphan buckets are not
    // listed), so the Int sentinel above is never emitted for None.
    rendered
}

// --- Dead-letter queue -------------------------------------------------------

#[derive(Debug, Serialize, ToSchema)]
pub struct DeadLetterItem {
    pub source: String,
    pub delivery_id: i32,
    pub endpoint_id: Option<i32>,
    pub channel_id: Option<i32>,
    pub subscriber_id: Option<i32>,
    pub target_label: Option<String>,
    pub event_type: String,
    pub status: String,
    pub attempt: i32,
    pub error_message: Option<String>,
    pub occurred_at: DateTime<Utc>,
}

#[derive(Debug, FromRow)]
struct WebhookDeadRow {
    id: i32,
    endpoint_id: i32,
    event_type: String,
    status: String,
    attempt: i32,
    error_message: Option<String>,
    delivered_at: Option<DateTime<Utc>>,
}

#[derive(Debug, FromRow)]
struct NotificationDeadRow {
    id: i32,
    channel_id: Option<i32>,
    event_type: String,
    status: String,
    attempt: i32,
    error_message: Option<String>,
    created_at: Option<DateTime<Utc>>,
}

#[derive(Debug, FromRow)]
struct SubscriberDeadRow {
    id: i32,
    subscriber_id: i32,
    event_type: Option<String>,
    status: String,
    attempts: i32,
    last_error: Option<String>,
    created_at: Option<DateTime<Utc>>,
}

async fn dead_letter_items(
    pool: &sqlx::PgPool,
    org: &OrgRow,
    limit: i64,
) -> Result<Vec<DeadLetterItem>, ApiError> {
    let now = Utc::now();
    let mut items: Vec<DeadLetterItem> = Vec::new();

    let endpoints: Vec<EndpointRow> =
        sqlx::query_as("SELECT id, name FROM webhook_endpoints WHERE org_id = $1 ORDER BY id")
            .bind(org.id)
            .fetch_all(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
    let endpoint_labels: HashMap<i32, String> = endpoints
        .iter()
        .map(|ep| (ep.id, endpoint_label(&ep.name, ep.id)))
        .collect();

    let webhook_rows: Vec<WebhookDeadRow> = sqlx::query_as(
        "WITH windowed AS (\
         SELECT d.id, d.endpoint_id, d.event_type, d.status, d.attempt, \
           d.error_message, d.delivered_at, \
           ROW_NUMBER() OVER (\
             PARTITION BY d.endpoint_id, \
               COALESCE(NULLIF(d.group_id, ''), 'row:' || d.id) \
             ORDER BY COALESCE(NULLIF(d.attempt, 0), 1) DESC, d.id DESC) AS rn \
         FROM webhook_deliveries d \
         JOIN webhook_endpoints e ON e.id = d.endpoint_id \
         WHERE e.org_id = $1\
         ) \
         SELECT id, endpoint_id, event_type, status, attempt, error_message, delivered_at \
         FROM windowed WHERE rn = 1 AND status IN ('failed', 'dead') \
         ORDER BY delivered_at DESC, id DESC LIMIT $2",
    )
    .bind(org.id)
    .bind(limit)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    for row in webhook_rows {
        items.push(DeadLetterItem {
            source: "webhook".to_string(),
            delivery_id: row.id,
            endpoint_id: Some(row.endpoint_id),
            channel_id: None,
            subscriber_id: None,
            target_label: endpoint_labels.get(&row.endpoint_id).cloned(),
            event_type: row.event_type,
            status: row.status,
            attempt: if row.attempt == 0 { 1 } else { row.attempt },
            error_message: row.error_message,
            occurred_at: row.delivered_at.unwrap_or(now),
        });
    }

    let channels: Vec<ChannelRow> = sqlx::query_as(
        "SELECT id, type, config_json FROM alert_channels WHERE org_id = $1 ORDER BY id",
    )
    .bind(org.id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let channel_labels: HashMap<i32, String> = channels
        .iter()
        .map(|ch| (ch.id, channel_label(&ch.channel_type, &ch.config_json)))
        .collect();

    let notification_rows: Vec<NotificationDeadRow> = sqlx::query_as(
        "WITH windowed AS (\
         SELECT n.id, n.channel_id, n.event_type, n.status, n.attempt, \
           n.error_message, n.created_at, \
           ROW_NUMBER() OVER (\
             PARTITION BY COALESCE(NULLIF(n.group_id, ''), 'row:' || n.id) \
             ORDER BY COALESCE(NULLIF(n.attempt, 0), 1) DESC, n.id DESC) AS rn \
         FROM notification_deliveries n WHERE n.org_id = $1\
         ) \
         SELECT id, channel_id, event_type, status, attempt, error_message, created_at \
         FROM windowed WHERE rn = 1 AND status IN ('failed', 'dead') \
         ORDER BY created_at DESC, id DESC LIMIT $2",
    )
    .bind(org.id)
    .bind(limit)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    for row in notification_rows {
        items.push(DeadLetterItem {
            source: "notification".to_string(),
            delivery_id: row.id,
            endpoint_id: None,
            channel_id: row.channel_id,
            subscriber_id: None,
            target_label: row
                .channel_id
                .and_then(|id| channel_labels.get(&id).cloned()),
            event_type: row.event_type,
            status: row.status,
            attempt: if row.attempt == 0 { 1 } else { row.attempt },
            error_message: row.error_message,
            occurred_at: row.created_at.unwrap_or(now),
        });
    }

    let subscriber_rows: Vec<SubscriberDeadRow> = sqlx::query_as(
        "SELECT n.id, n.subscriber_id, n.event_type, n.status, n.attempts, \
         n.last_error, n.created_at \
         FROM subscriber_notifications n \
         JOIN status_subscribers s ON s.id = n.subscriber_id \
         WHERE s.org_id = $1 AND s.channel = 'webhook' AND n.status = 'failed' \
         ORDER BY n.created_at DESC, n.id DESC LIMIT $2",
    )
    .bind(org.id)
    .bind(limit)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    for row in subscriber_rows {
        items.push(DeadLetterItem {
            source: "subscriber_webhook".to_string(),
            delivery_id: row.id,
            endpoint_id: None,
            channel_id: None,
            subscriber_id: Some(row.subscriber_id),
            target_label: None,
            event_type: row
                .event_type
                .filter(|text| !text.is_empty())
                .unwrap_or_else(|| "incident.opened".to_string()),
            status: row.status,
            attempt: row.attempts,
            error_message: row.last_error,
            occurred_at: row.created_at.unwrap_or(now),
        });
    }

    // Stable sort preserves webhook -> notification -> subscriber order
    // on exact (occurred_at, delivery_id) ties, mirroring Python.
    items.sort_by(|a, b| {
        b.occurred_at
            .cmp(&a.occurred_at)
            .then_with(|| b.delivery_id.cmp(&a.delivery_id))
    });
    items.truncate(limit as usize);
    Ok(items)
}

// --- Handlers ----------------------------------------------------------------

#[utoipa::path(
    get,
    path = "/api/v1/analytics/alert-fatigue",
    operation_id = "analytics_alert_fatigue",
    params(
        ("days" = Option<i64>, Query, description = "Trailing window in days (1-365, default 30)"),
    ),
    responses(
        (status = 200, description = "Alert-fatigue report", body = AlertFatigueReport),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn alert_fatigue(
    State(state): State<Arc<AppState>>,
    Query(params): Query<HashMap<String, String>>,
    membership: CurrentMembership,
) -> Result<Response, ApiError> {
    let days = parse_days(&params)?;
    let org = fetch_org(&state, membership.membership.org_id).await?;
    let pool = state.require_pool()?;
    let report = build_report(pool, &org, days).await?;
    Ok(Json(report).into_response())
}

#[utoipa::path(
    get,
    path = "/api/v1/analytics/alert-fatigue/export.csv",
    operation_id = "analytics_export_alert_fatigue_csv",
    params(
        ("days" = Option<i64>, Query, description = "Trailing window in days (1-365, default 30)"),
    ),
    responses(
        (status = 200, description = "Alert-fatigue CSV export"),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn export_alert_fatigue_csv(
    State(state): State<Arc<AppState>>,
    Query(params): Query<HashMap<String, String>>,
    membership: CurrentMembership,
) -> Result<Response, ApiError> {
    let days = parse_days(&params)?;
    let org = fetch_org(&state, membership.membership.org_id).await?;
    let pool = state.require_pool()?;
    let report = build_report(pool, &org, days).await?;
    let body = render_alert_fatigue_csv(&report, &org);
    let filename = format!("alert-fatigue-{}-{}d.csv", org.slug, days);
    let disposition = HeaderValue::from_str(&format!("attachment; filename=\"{filename}\""))
        .map_err(|_| ApiError::Internal)?;
    Ok((
        StatusCode::OK,
        [
            (header::CONTENT_TYPE, HeaderValue::from_static("text/csv")),
            (header::CONTENT_DISPOSITION, disposition),
        ],
        body,
    )
        .into_response())
}

#[utoipa::path(
    get,
    path = "/api/v1/analytics/delivery-health",
    operation_id = "analytics_delivery_health",
    params(
        ("days" = Option<i64>, Query, description = "Trailing window in days (1-365, default 30)"),
    ),
    responses(
        (status = 200, description = "Delivery-health report", body = DeliveryHealthReport),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn delivery_health(
    State(state): State<Arc<AppState>>,
    Query(params): Query<HashMap<String, String>>,
    membership: CurrentMembership,
) -> Result<Response, ApiError> {
    let days = parse_days(&params)?;
    let org = fetch_org(&state, membership.membership.org_id).await?;
    let pool = state.require_pool()?;
    let report = build_delivery_health(pool, &org, days).await?;
    Ok(Json(report).into_response())
}

#[utoipa::path(
    get,
    path = "/api/v1/analytics/delivery-health/export.csv",
    operation_id = "analytics_export_delivery_health_csv",
    params(
        ("days" = Option<i64>, Query, description = "Trailing window in days (1-365, default 30)"),
    ),
    responses(
        (status = 200, description = "Delivery-health CSV export"),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn export_delivery_health_csv(
    State(state): State<Arc<AppState>>,
    Query(params): Query<HashMap<String, String>>,
    membership: CurrentMembership,
) -> Result<Response, ApiError> {
    let days = parse_days(&params)?;
    let org = fetch_org(&state, membership.membership.org_id).await?;
    let pool = state.require_pool()?;
    let report = build_delivery_health(pool, &org, days).await?;
    let body = render_delivery_health_csv(&report, &org);
    let filename = format!("delivery-health-{}-{}d.csv", org.slug, days);
    let disposition = HeaderValue::from_str(&format!("attachment; filename=\"{filename}\""))
        .map_err(|_| ApiError::Internal)?;
    Ok((
        StatusCode::OK,
        [
            (header::CONTENT_TYPE, HeaderValue::from_static("text/csv")),
            (header::CONTENT_DISPOSITION, disposition),
        ],
        body,
    )
        .into_response())
}

#[utoipa::path(
    get,
    path = "/api/v1/analytics/deliveries/dead-letter",
    operation_id = "analytics_dead_letter_deliveries",
    params(
        ("limit" = Option<i64>, Query, description = "Max items (1-200, default 50)"),
    ),
    responses(
        (status = 200, description = "Dead-letter queue, newest first", body = Vec<DeadLetterItem>),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn dead_letter_deliveries(
    State(state): State<Arc<AppState>>,
    Query(params): Query<HashMap<String, String>>,
    membership: CurrentMembership,
) -> Result<Response, ApiError> {
    let limit = parse_limit(&params)?;
    let org = fetch_org(&state, membership.membership.org_id).await?;
    let pool = state.require_pool()?;
    let items = dead_letter_items(pool, &org, limit).await?;
    Ok(Json(items).into_response())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn percentile_nearest_rank() {
        assert_eq!(percentile(&[], 50.0), None);
        assert_eq!(percentile(&[10.0, 20.0, 30.0, 40.0], 50.0), Some(20.0));
        assert_eq!(percentile(&[10.0, 20.0, 30.0, 40.0], 90.0), Some(40.0));
        assert_eq!(percentile(&[5.0], 50.0), Some(5.0));
    }

    #[test]
    fn channel_labels_match_python() {
        assert_eq!(
            channel_label("slack", r#"{"webhook_url":"https://x"}"#),
            "Slack"
        );
        assert_eq!(
            channel_label("telegram", r#"{"chat_id":"-42"}"#),
            "Telegram chat -42"
        );
        assert_eq!(channel_label("telegram", "{}"), "Telegram");
        assert_eq!(channel_label("discord", "{}"), "Discord");
        assert_eq!(channel_label("teams", "{}"), "Microsoft Teams");
        assert_eq!(
            channel_label("email", r#"{"emails":["a@x.io","b@x.io"]}"#),
            "a@x.io, b@x.io"
        );
        assert_eq!(channel_label("email", "not json"), "Email");
        assert_eq!(channel_label("email", r#"{"emails":[]}"#), "Email");
    }

    #[test]
    fn endpoint_label_never_uses_url() {
        assert_eq!(endpoint_label(&Some("Alerts".to_string()), 7), "Alerts");
        assert_eq!(endpoint_label(&None, 7), "Webhook #7");
        assert_eq!(endpoint_label(&Some(String::new()), 7), "Webhook #7");
    }

    #[test]
    fn first_handoff_advances_strictly() {
        let created = DateTime::parse_from_rfc3339("2026-12-20T10:00:00+00:00")
            .unwrap()
            .with_timezone(&Utc);
        // Daily: same-day 09:00 already passed, so next day 09:00.
        assert_eq!(
            first_handoff(created, 9, false).to_rfc3339(),
            "2026-12-21T09:00:00+00:00"
        );
        // Weekly keeps the creation weekday (Sunday).
        assert_eq!(
            first_handoff(created, 9, true).to_rfc3339(),
            "2026-12-27T09:00:00+00:00"
        );
    }

    #[test]
    fn current_slot_rotates_after_handoff() {
        let created = DateTime::parse_from_rfc3339("2026-12-20T10:00:00+00:00")
            .unwrap()
            .with_timezone(&Utc);
        let now = DateTime::parse_from_rfc3339("2026-12-22T10:00:00+00:00")
            .unwrap()
            .with_timezone(&Utc);
        // One full daily step past the first handoff -> second slot (index 1).
        assert_eq!(current_slot(created, "daily", 9, 3, now), 1);
        assert_eq!(current_slot(created, "daily", 9, 3, created), 0);
    }

    #[test]
    fn off_hours_uses_iana_timezone() {
        let tz = Tz::from_str("America/New_York").unwrap();
        // 03:00 UTC on 2026-12-24 is 22:00 the previous day in New York.
        let at = DateTime::parse_from_rfc3339("2026-12-24T03:00:00+00:00")
            .unwrap()
            .with_timezone(&Utc);
        assert!(is_off_hours(at, tz));
        let noon = DateTime::parse_from_rfc3339("2026-12-24T17:00:00+00:00")
            .unwrap()
            .with_timezone(&Utc);
        assert!(!is_off_hours(noon, tz));
    }

    #[test]
    fn monitor_suggestions_cap_and_order() {
        let hints = monitor_suggestions(6, 4, 4, 30, false);
        assert_eq!(hints.len(), 3);
        assert!(hints[0].starts_with("6 incidents"));
        assert!(hints[1].starts_with("4 up/down flips"));
        assert!(monitor_suggestions(1, 0, 0, 30, false).is_empty());
        assert_eq!(
            monitor_suggestions(6, 0, 0, 30, true).len(),
            1,
            "silence covers suppresses the silence hint"
        );
    }
}
