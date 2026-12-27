//! Port of `backend/app/api/v1/reports.py` (V3.4): SLA report export.
//!
//! `GET /reports/sla?days=30&format=csv|json` — per-monitor uptime,
//! checks, downtime & incidents. CSV is formula-sanitised via the
//! `csv_sanitize` port and served as an attachment.

use std::collections::BTreeMap;
use std::sync::Arc;

use axum::extract::{Query, State};
use axum::http::{header, HeaderValue, StatusCode};
use axum::response::{IntoResponse, Response};
use chrono::{DateTime, Duration, Utc};
use serde::Serialize;
use sqlx::FromRow;
use utoipa::ToSchema;

use crate::api::deps::{fetch_org, CurrentMembership};
use crate::api::validation::validation_error;
use crate::core::csv_sanitize::{render_csv, CsvCell};
use crate::core::round_py;
use crate::error::ApiError;
use crate::state::AppState;

#[derive(Debug, Serialize, ToSchema)]
pub struct SlaMonitorRow {
    pub monitor_id: i32,
    pub name: String,
    pub total_checks: i64,
    pub uptime_percent: Option<f64>,
    pub downtime_minutes: f64,
    pub incident_count: i64,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct SlaSummary {
    pub monitor_count: usize,
    pub total_checks: i64,
    pub avg_uptime_percent: Option<f64>,
    pub total_downtime_minutes: f64,
    pub total_incidents: i64,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct SlaReport {
    pub org_name: String,
    pub org_slug: String,
    pub days: i64,
    pub generated_at: DateTime<Utc>,
    pub monitors: Vec<SlaMonitorRow>,
    pub summary: SlaSummary,
}

fn query_param_error(field: &str, msg: &str, typ: &str) -> ApiError {
    validation_error(
        vec![serde_json::json!("query"), serde_json::json!(field)],
        msg,
        typ,
    )
}

fn parse_days(params: &std::collections::HashMap<String, String>) -> Result<i64, ApiError> {
    let Some(raw) = params.get("days") else {
        return Ok(30);
    };
    let days: i64 = raw
        .parse()
        .map_err(|_| query_param_error("days", "Input should be a valid integer", "int_parsing"))?;
    if !(1..=365).contains(&days) {
        return Err(query_param_error(
            "days",
            "Input should be greater than or equal to 1 and less than or equal to 365",
            "greater_than_equal",
        ));
    }
    Ok(days)
}

fn parse_format(params: &std::collections::HashMap<String, String>) -> Result<String, ApiError> {
    match params.get("format").map(String::as_str) {
        None => Ok("csv".to_string()),
        Some("csv") | Some("json") => Ok(params["format"].clone()),
        Some(_) => Err(query_param_error(
            "format",
            "String should match pattern '^(csv|json)$'",
            "pattern_mismatch",
        )),
    }
}

#[derive(Debug, FromRow)]
struct MonitorLite {
    id: i32,
    name: String,
    interval_seconds: i32,
}

#[derive(Debug, FromRow)]
struct CheckAggRow {
    monitor_id: i32,
    status: String,
    count: i64,
    distinct_stamps: i64,
}

#[derive(Debug, FromRow)]
struct IncidentCountRow {
    monitor_id: Option<i32>,
    count: i64,
}

#[utoipa::path(
    get,
    path = "/api/v1/reports/sla",
    operation_id = "export_sla_report",
    params(
        ("days" = Option<i64>, Query, description = "Window in days (1-365, default 30)"),
        ("format" = Option<String>, Query, description = "csv or json (default csv)"),
    ),
    responses(
        (status = 200, description = "SLA report (JSON body or CSV attachment)"),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn export_sla_report(
    State(state): State<Arc<AppState>>,
    Query(params): Query<std::collections::HashMap<String, String>>,
    membership: CurrentMembership,
) -> Result<Response, ApiError> {
    let days = parse_days(&params)?;
    let format = parse_format(&params)?;
    let org = fetch_org(&state, membership.membership.org_id).await?;
    let pool = state.require_pool()?;
    let cutoff = Utc::now() - Duration::days(days);

    let monitors: Vec<MonitorLite> = sqlx::query_as(
        "SELECT id, name, interval_seconds FROM monitors WHERE org_id = $1 ORDER BY name",
    )
    .bind(org.id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;

    let mut counts: BTreeMap<i32, BTreeMap<String, i64>> = BTreeMap::new();
    let mut down_cycles: BTreeMap<i32, i64> = BTreeMap::new();
    let mut incident_counts: BTreeMap<i32, i64> = BTreeMap::new();
    if !monitors.is_empty() {
        let ids: Vec<i32> = monitors.iter().map(|m| m.id).collect();
        let check_rows: Vec<CheckAggRow> = sqlx::query_as(
            "SELECT monitor_id, status, COUNT(*) AS count, \
             COUNT(DISTINCT checked_at) AS distinct_stamps \
             FROM check_results WHERE monitor_id = ANY($1) AND checked_at >= $2 \
             GROUP BY monitor_id, status",
        )
        .bind(&ids)
        .bind(cutoff)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
        for row in check_rows {
            counts
                .entry(row.monitor_id)
                .or_default()
                .insert(row.status.clone(), row.count);
            if row.status == "down" {
                down_cycles.insert(row.monitor_id, row.distinct_stamps);
            }
        }
        let incident_rows: Vec<IncidentCountRow> = sqlx::query_as(
            "SELECT monitor_id, COUNT(*) AS count FROM incidents \
             WHERE org_id = $1 AND started_at >= $2 GROUP BY monitor_id",
        )
        .bind(org.id)
        .bind(cutoff)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
        for row in incident_rows {
            if let Some(monitor_id) = row.monitor_id {
                incident_counts.insert(monitor_id, row.count);
            }
        }
    }
    let total_incidents: i64 =
        sqlx::query_scalar("SELECT COUNT(*) FROM incidents WHERE org_id = $1 AND started_at >= $2")
            .bind(org.id)
            .bind(cutoff)
            .fetch_one(pool)
            .await
            .map_err(|_| ApiError::Internal)?;

    let mut rows: Vec<SlaMonitorRow> = Vec::new();
    for m in &monitors {
        let c = counts.get(&m.id);
        let total: i64 = c.map(|map| map.values().sum()).unwrap_or(0);
        let good = c
            .map(|map| {
                map.get("up").copied().unwrap_or(0) + map.get("degraded").copied().unwrap_or(0)
            })
            .unwrap_or(0);
        rows.push(SlaMonitorRow {
            monitor_id: m.id,
            name: m.name.clone(),
            total_checks: total,
            uptime_percent: if total > 0 {
                Some(round_py(100.0 * good as f64 / total as f64, 2))
            } else {
                None
            },
            downtime_minutes: round_py(
                down_cycles.get(&m.id).copied().unwrap_or(0) as f64 * m.interval_seconds as f64
                    / 60.0,
                1,
            ),
            incident_count: incident_counts.get(&m.id).copied().unwrap_or(0),
        });
    }
    let uptimes: Vec<f64> = rows.iter().filter_map(|r| r.uptime_percent).collect();
    let summary = SlaSummary {
        monitor_count: rows.len(),
        total_checks: rows.iter().map(|r| r.total_checks).sum(),
        avg_uptime_percent: if uptimes.is_empty() {
            None
        } else {
            Some(round_py(
                uptimes.iter().sum::<f64>() / uptimes.len() as f64,
                2,
            ))
        },
        total_downtime_minutes: round_py(rows.iter().map(|r| r.downtime_minutes).sum(), 1),
        total_incidents,
    };

    if format == "json" {
        let report = SlaReport {
            org_name: org.name.clone(),
            org_slug: org.slug.clone(),
            days,
            generated_at: Utc::now(),
            monitors: rows,
            summary,
        };
        return Ok((
            StatusCode::OK,
            [(
                header::CONTENT_TYPE,
                HeaderValue::from_static("application/json"),
            )],
            serde_json::to_string(&report).map_err(|_| ApiError::Internal)?,
        )
            .into_response());
    }

    let mut owned_rows: Vec<Vec<CsvCell<'_>>> = Vec::new();
    owned_rows.push(vec![
        CsvCell::Str("monitor_id"),
        CsvCell::Str("name"),
        CsvCell::Str("total_checks"),
        CsvCell::Str("uptime_percent"),
        CsvCell::Str("downtime_minutes"),
        CsvCell::Str("incident_count"),
    ]);
    for r in &rows {
        owned_rows.push(vec![
            CsvCell::Int(i64::from(r.monitor_id)),
            CsvCell::Str(&r.name),
            CsvCell::Int(r.total_checks),
            match r.uptime_percent {
                Some(v) => CsvCell::Float(v),
                None => CsvCell::None,
            },
            CsvCell::Float(r.downtime_minutes),
            CsvCell::Int(r.incident_count),
        ]);
    }
    owned_rows.push(Vec::new());
    let summary_label = format!("{} — last {days} days", org.name);
    owned_rows.push(vec![
        CsvCell::Str("summary"),
        CsvCell::Str(&summary_label),
        CsvCell::Int(summary.total_checks),
        match summary.avg_uptime_percent {
            Some(v) => CsvCell::Float(v),
            None => CsvCell::None,
        },
        CsvCell::Float(summary.total_downtime_minutes),
        CsvCell::Int(summary.total_incidents),
    ]);
    let borrow_rows: Vec<&[CsvCell<'_>]> = owned_rows.iter().map(Vec::as_slice).collect();
    let body = render_csv(&borrow_rows);
    let filename = format!("sla-report-{}-{}d.csv", org.slug, days);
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
