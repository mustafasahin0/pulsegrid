//! Scheduled-report digest computation & email rendering, ported from
//! `backend/app/core/reports.py` (V7.4 / issue #126).
//!
//! Shared by the manual run endpoint (`api/scheduled_reports.rs`) and the
//! worker's cadence sweep. All queries are org-scoped runtime sqlx; digest
//! payloads are `serde_json::Value` so the JSON shapes match Python's dict
//! output exactly (including `None` -> `null`).

use std::collections::BTreeMap;

use chrono::{DateTime, Duration, Utc};
use serde_json::{json, Value};
use sqlx::FromRow;

use crate::core::round_py;
use crate::error::ApiError;

pub const CADENCE_PERIOD_DAYS: &[(&str, i64)] = &[("daily", 1), ("weekly", 7), ("monthly", 30)];

pub fn cadence_period_days(cadence: &str) -> Option<i64> {
    CADENCE_PERIOD_DAYS
        .iter()
        .find(|(name, _)| *name == cadence)
        .map(|(_, days)| *days)
}

/// The `(period_start, period_end)` trailing window a run of `cadence`
/// covers at time `now`.
pub fn report_period(
    cadence: &str,
    now: DateTime<Utc>,
) -> Result<(DateTime<Utc>, DateTime<Utc>), ApiError> {
    let days = cadence_period_days(cadence).ok_or_else(|| ApiError::Internal)?;
    Ok((now - Duration::days(days), now))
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

async fn uptime_rows<E>(
    executor: E,
    org_id: i32,
    period_start: DateTime<Utc>,
    period_end: DateTime<Utc>,
) -> Result<Vec<Value>, ApiError>
where
    E: sqlx::PgExecutor<'static> + Clone,
{
    let monitors: Vec<MonitorLite> = sqlx::query_as(
        "SELECT id, name, interval_seconds FROM monitors \
         WHERE org_id = $1 ORDER BY name",
    )
    .bind(org_id)
    .fetch_all(executor.clone())
    .await
    .map_err(|_| ApiError::Internal)?;

    let mut counts: BTreeMap<i32, BTreeMap<String, i64>> = BTreeMap::new();
    let mut down_cycles: BTreeMap<i32, i64> = BTreeMap::new();
    let mut incident_counts: BTreeMap<i32, i64> = BTreeMap::new();

    if !monitors.is_empty() {
        // Postgres array parameter for the monitor id set.
        let ids: Vec<i32> = monitors.iter().map(|m| m.id).collect();
        let check_rows: Vec<CheckAggRow> = sqlx::query_as(
            "SELECT monitor_id, status, COUNT(*) AS count, \
             COUNT(DISTINCT checked_at) AS distinct_stamps \
             FROM check_results \
             WHERE monitor_id = ANY($1) AND checked_at >= $2 AND checked_at < $3 \
             GROUP BY monitor_id, status",
        )
        .bind(&ids)
        .bind(period_start)
        .bind(period_end)
        .fetch_all(executor.clone())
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
             WHERE org_id = $1 AND started_at >= $2 AND started_at < $3 \
             GROUP BY monitor_id",
        )
        .bind(org_id)
        .bind(period_start)
        .bind(period_end)
        .fetch_all(executor.clone())
        .await
        .map_err(|_| ApiError::Internal)?;
        for row in incident_rows {
            if let Some(monitor_id) = row.monitor_id {
                incident_counts.insert(monitor_id, row.count);
            }
        }
    }

    Ok(monitors
        .iter()
        .map(|m| {
            let c = counts.get(&m.id);
            let total: i64 = c.map(|map| map.values().sum()).unwrap_or(0);
            let good = c
                .map(|map| map.get("up").copied().unwrap_or(0) + map.get("degraded").copied().unwrap_or(0))
                .unwrap_or(0);
            json!({
                "monitor_id": m.id,
                "name": m.name,
                "total_checks": total,
                "uptime_percent": if total > 0 { Some(round_py(100.0 * good as f64 / total as f64, 2)) } else { None::<f64> },
                "downtime_minutes": round_py(
                    down_cycles.get(&m.id).copied().unwrap_or(0) as f64 * m.interval_seconds as f64 / 60.0,
                    1,
                ),
                "incident_count": incident_counts.get(&m.id).copied().unwrap_or(0),
            })
        })
        .collect())
}

async fn org_incident_total<E>(
    executor: E,
    org_id: i32,
    period_start: DateTime<Utc>,
    period_end: DateTime<Utc>,
) -> Result<i64, ApiError>
where
    E: sqlx::PgExecutor<'static> + Clone,
{
    let total: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM incidents WHERE org_id = $1 AND started_at >= $2 AND started_at < $3",
    )
    .bind(org_id)
    .bind(period_start)
    .bind(period_end)
    .fetch_one(executor.clone())
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(total)
}

#[derive(Debug, FromRow)]
struct SloRow {
    id: i32,
    name: String,
    monitor_id: i32,
    target_pct: f64,
}

#[derive(Debug, FromRow)]
struct IncidentLite {
    id: i32,
    title: String,
    severity: String,
    status: String,
    started_at: Option<DateTime<Utc>>,
    resolved_at: Option<DateTime<Utc>>,
}

pub async fn compute_report_digest<E>(
    executor: E,
    org_id: i32,
    report_type: &str,
    period_start: DateTime<Utc>,
    period_end: DateTime<Utc>,
) -> Result<Value, ApiError>
where
    E: sqlx::PgExecutor<'static> + Clone,
{
    match report_type {
        "uptime_summary" => {
            let rows = uptime_rows(executor.clone(), org_id, period_start, period_end).await?;
            let uptimes: Vec<f64> = rows
                .iter()
                .filter_map(|r| r.get("uptime_percent").and_then(Value::as_f64))
                .collect();
            let total_incidents =
                org_incident_total(executor, org_id, period_start, period_end).await?;
            let total_checks: i64 = rows
                .iter()
                .map(|r| r.get("total_checks").and_then(Value::as_i64).unwrap_or(0))
                .sum();
            let total_downtime: f64 = rows
                .iter()
                .map(|r| {
                    r.get("downtime_minutes")
                        .and_then(Value::as_f64)
                        .unwrap_or(0.0)
                })
                .sum();
            Ok(json!({
                "monitors": rows,
                "summary": {
                    "monitor_count": rows.len(),
                    "total_checks": total_checks,
                    "avg_uptime_percent": if uptimes.is_empty() { None::<f64> } else { Some(round_py(uptimes.iter().sum::<f64>() / uptimes.len() as f64, 2)) },
                    "total_downtime_minutes": round_py(total_downtime, 1),
                    "total_incidents": total_incidents,
                },
            }))
        }
        "slo_compliance" => {
            let targets: Vec<SloRow> = sqlx::query_as(
                "SELECT id, name, monitor_id, target_pct FROM slo_targets \
                 WHERE org_id = $1 ORDER BY name",
            )
            .bind(org_id)
            .fetch_all(executor.clone())
            .await
            .map_err(|_| ApiError::Internal)?;
            let rows = uptime_rows(executor, org_id, period_start, period_end).await?;
            let mut uptime_by_monitor: std::collections::HashMap<i32, f64> =
                std::collections::HashMap::new();
            for r in &rows {
                if let (Some(id), Some(pct)) = (
                    r.get("monitor_id").and_then(Value::as_i64),
                    r.get("uptime_percent").and_then(Value::as_f64),
                ) {
                    uptime_by_monitor.insert(id as i32, pct);
                }
            }
            let mut out_rows = Vec::new();
            for slo in &targets {
                let measured = uptime_by_monitor.get(&slo.monitor_id).copied();
                out_rows.push(json!({
                    "slo_id": slo.id,
                    "name": slo.name,
                    "monitor_id": slo.monitor_id,
                    "target_pct": slo.target_pct,
                    "uptime_percent": measured,
                    "met": measured.map(|v| v >= slo.target_pct).unwrap_or(false),
                }));
            }
            let met = out_rows
                .iter()
                .filter(|r| r.get("met").and_then(Value::as_bool).unwrap_or(false))
                .count();
            Ok(json!({
                "slos": out_rows,
                "summary": {
                    "slo_count": targets.len(),
                    "met_count": met,
                    "compliance_rate": if out_rows.is_empty() { None::<f64> } else { Some(round_py(100.0 * met as f64 / out_rows.len() as f64, 2)) },
                },
            }))
        }
        _ => {
            // incident_digest (Python falls through to this for any other type)
            let incidents: Vec<IncidentLite> = sqlx::query_as(
                "SELECT id, title, severity, status, started_at, resolved_at FROM incidents \
                 WHERE org_id = $1 AND started_at >= $2 AND started_at < $3 \
                 ORDER BY started_at DESC, id DESC",
            )
            .bind(org_id)
            .bind(period_start)
            .bind(period_end)
            .fetch_all(executor.clone())
            .await
            .map_err(|_| ApiError::Internal)?;
            let mut by_severity: BTreeMap<&str, i64> = BTreeMap::new();
            by_severity.insert("critical", 0);
            by_severity.insert("major", 0);
            by_severity.insert("minor", 0);
            let mut rows = Vec::new();
            for inc in &incidents {
                if let Some(v) = by_severity.get_mut(inc.severity.as_str()) {
                    *v += 1;
                }
                rows.push(json!({
                    "id": inc.id,
                    "title": inc.title,
                    "severity": inc.severity,
                    "status": inc.status,
                    "started_at": inc.started_at,
                    "resolved_at": inc.resolved_at,
                }));
            }
            let resolved = incidents.iter().filter(|i| i.status == "resolved").count();
            Ok(json!({
                "incidents": rows,
                "summary": {
                    "total_incidents": rows.len(),
                    "resolved": resolved,
                    "open": rows.len() - resolved,
                    "by_severity": by_severity,
                },
            }))
        }
    }
}

const DETAIL_KEY: &[(&str, &str)] = &[
    ("uptime_summary", "monitors"),
    ("slo_compliance", "slos"),
    ("incident_digest", "incidents"),
];

fn fmt_value(value: &Value) -> String {
    match value {
        Value::Object(map) => map
            .iter()
            .map(|(k, v)| format!("{k}={}", fmt_value(v)))
            .collect::<Vec<_>>()
            .join(", "),
        Value::Array(items) => items.iter().map(fmt_value).collect::<Vec<_>>().join(", "),
        Value::String(s) => s.clone(),
        Value::Null => "None".to_string(),
        other => other.to_string(),
    }
}

fn render_item(report_type: &str, item: &Value) -> String {
    let get = |key: &str| -> String {
        match item.get(key) {
            Some(Value::Null) | None => "None".to_string(),
            Some(Value::String(s)) => s.clone(),
            Some(other) => other.to_string(),
        }
    };
    match report_type {
        "uptime_summary" => format!(
            "{}: uptime={}%, checks={}, downtime={}min, incidents={}",
            item.get("name").and_then(Value::as_str).unwrap_or("?"),
            get("uptime_percent"),
            get("total_checks"),
            get("downtime_minutes"),
            get("incident_count"),
        ),
        "slo_compliance" => format!(
            "{}: target={}%, measured={}%, met={}",
            item.get("name").and_then(Value::as_str).unwrap_or("?"),
            get("target_pct"),
            get("uptime_percent"),
            get("met"),
        ),
        _ => format!(
            "{} [{}] ({})",
            item.get("title").and_then(Value::as_str).unwrap_or("?"),
            item.get("severity").and_then(Value::as_str).unwrap_or("?"),
            item.get("status").and_then(Value::as_str).unwrap_or("?"),
        ),
    }
}

/// Subject + plain-text body for a scheduled-report digest email.
pub fn render_report_email(
    name: &str,
    cadence: &str,
    report_type: &str,
    digest: &Value,
) -> (String, String) {
    let subject = format!("[PulseGrid] {name} ({cadence} digest)");
    let mut lines: Vec<String> = vec![
        format!("Report: {name}"),
        format!("Cadence: {cadence}"),
        format!("Type: {report_type}"),
        String::new(),
        "Summary:".to_string(),
    ];
    if let Some(Value::Object(summary)) = digest.get("summary") {
        for (key, value) in summary {
            lines.push(format!("  {key}: {}", fmt_value(value)));
        }
    }
    let detail_key = DETAIL_KEY
        .iter()
        .find(|(t, _)| *t == report_type)
        .map(|(_, k)| *k);
    if let Some(key) = detail_key {
        if let Some(Value::Array(items)) = digest.get(key) {
            if !items.is_empty() {
                lines.push(String::new());
                lines.push(format!("Detail ({}):", items.len()));
                for item in items {
                    lines.push(format!("  - {}", render_item(report_type, item)));
                }
            }
        }
    }
    lines.push(String::new());
    lines.push("-- PulseGrid".to_string());
    (subject, lines.join("\n"))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn period_days() {
        assert_eq!(cadence_period_days("daily"), Some(1));
        assert_eq!(cadence_period_days("weekly"), Some(7));
        assert_eq!(cadence_period_days("monthly"), Some(30));
        assert_eq!(cadence_period_days("hourly"), None);
    }

    #[test]
    fn email_render_matches_python_shape() {
        let digest = json!({
            "monitors": [{"name": "api", "uptime_percent": 99.5, "total_checks": 10, "downtime_minutes": 1.0, "incident_count": 0}],
            "summary": {"monitor_count": 1, "total_checks": 10, "avg_uptime_percent": 99.5, "total_downtime_minutes": 1.0, "total_incidents": 0}
        });
        let (subject, body) = render_report_email("Weekly", "weekly", "uptime_summary", &digest);
        assert_eq!(subject, "[PulseGrid] Weekly (weekly digest)");
        assert!(body.contains("Report: Weekly"));
        assert!(body.contains("Detail (1):"));
        assert!(body.contains("api: uptime=99.5%, checks=10, downtime=1.0min, incidents=0"));
        assert!(body.ends_with("-- PulseGrid"));
    }
}
