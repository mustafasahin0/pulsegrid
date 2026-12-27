//! Port of `backend/app/api/v1/scorecards.py` (V12.3 weekly reliability
//! scorecards).
//!
//! `GET /scorecards?weeks=N` (1-26, default 8) returns one scorecard per
//! monitor group plus a synthetic `Ungrouped` row. Each card carries the
//! trailing N 7-day week buckets; per week a 0-100 score is a weighted
//! mean of the observed components (uptime 40, error_budget 25, mttr 20,
//! incident_count 15), with excluded components dropped and weights
//! renormalized. Downtime is priced per DOWN check cycle (distinct
//! `checked_at` stamps, issue #185); `suppressed_by_dependency`
//! incidents are excluded. Any member may read. `GET /export.csv`
//! renders the same data as a flat CSV.

use std::collections::HashMap;

use axum::extract::{Query, State};
use axum::http::{header, HeaderValue, StatusCode};
use axum::response::{IntoResponse, Response};
use chrono::{DateTime, Duration, Utc};
use serde::Serialize;
use serde_json::json;
use sqlx::FromRow;

use crate::api::deps::CurrentMembership;
use crate::api::validation::validation_error;
use crate::core::csv_sanitize::{render_csv, CsvCell};
use crate::core::round_py;
use crate::error::ApiError;
use crate::state::AppState;

const WEEK_DAYS: i64 = 7;
const MTTR_ZERO_SCORE_MINUTES: f64 = 240.0;
const INCIDENT_PENALTY_POINTS: f64 = 25.0;
const UNGROUPED_NAME: &str = "Ungrouped";

fn weight_of(name: &str) -> i32 {
    match name {
        "uptime" => 40,
        "error_budget" => 25,
        "mttr" => 20,
        "incident_count" => 15,
        _ => 0,
    }
}

/// Letter grade for a 0-100 score: A >= 90, B >= 80, C >= 70, D >= 60, F.
fn grade_for_score(score: f64) -> &'static str {
    if score >= 90.0 {
        "A"
    } else if score >= 80.0 {
        "B"
    } else if score >= 70.0 {
        "C"
    } else if score >= 60.0 {
        "D"
    } else {
        "F"
    }
}

/// Recovery-speed component: 100 at 0 min, linear to 0 at 4 h, floor 0.
fn mttr_component(mttr_minutes: f64) -> f64 {
    (100.0 * (1.0 - mttr_minutes / MTTR_ZERO_SCORE_MINUTES)).max(0.0)
}

/// Incident-volume component: 100 at zero, -25 per incident, floor 0.
fn incident_component(incident_count: usize) -> f64 {
    (100.0 - INCIDENT_PENALTY_POINTS * incident_count as f64).max(0.0)
}

/// Weighted mean over the *included* (non-None) components; None when
/// nothing was observed.
fn weighted_score(components: &[(&str, Option<f64>)]) -> Option<f64> {
    let included: Vec<(&str, f64)> = components
        .iter()
        .filter_map(|(name, value)| value.map(|v| (*name, v)))
        .collect();
    if included.is_empty() {
        return None;
    }
    let total_weight: i32 = included.iter().map(|(name, _)| weight_of(name)).sum();
    Some(round_py(
        included
            .iter()
            .map(|(name, value)| weight_of(name) as f64 * *value)
            .sum::<f64>()
            / total_weight as f64,
        1,
    ))
}

#[derive(Debug, Clone, Serialize)]
struct ScorecardWeekRead {
    week_start: DateTime<Utc>,
    week_end: DateTime<Utc>,
    score: Option<f64>,
    grade: Option<String>,
    uptime_pct: Option<f64>,
    checks_total: i64,
    checks_down: i64,
    incident_count: usize,
    mttr_minutes: Option<f64>,
    error_budget_remaining_pct: Option<f64>,
}

#[derive(Debug, Clone, Serialize)]
struct ServiceScorecardRead {
    group_id: Option<i32>,
    name: String,
    color: Option<String>,
    monitor_count: usize,
    weeks: Vec<ScorecardWeekRead>,
    current_score: Option<f64>,
    current_grade: Option<String>,
    trend_delta: Option<f64>,
}

#[derive(Debug, Serialize)]
struct Weights {
    uptime: i32,
    error_budget: i32,
    mttr: i32,
    incident_count: i32,
}

#[derive(Debug, Serialize)]
struct ScorecardReport {
    weeks: i32,
    window_start: DateTime<Utc>,
    generated_at: DateTime<Utc>,
    weights: Weights,
    scorecards: Vec<ServiceScorecardRead>,
}

#[derive(Debug, Clone, FromRow)]
struct GroupRow {
    id: i32,
    name: String,
    color: Option<String>,
}

#[derive(Debug, Clone, FromRow)]
struct MonitorRow {
    id: i32,
    interval_seconds: i32,
    group_id: Option<i32>,
}

#[derive(Debug, Clone, FromRow)]
struct IncidentRow {
    monitor_id: Option<i32>,
    started_at: DateTime<Utc>,
    resolved_at: Option<DateTime<Utc>>,
    suppressed_by_dependency: Option<bool>,
}

#[derive(Debug, FromRow)]
struct TallyRow {
    monitor_id: i32,
    status: String,
    n: i64,
    distinct_stamps: i64,
}

fn parse_weeks(params: &HashMap<String, String>) -> Result<i32, ApiError> {
    let Some(raw) = params.get("weeks") else {
        return Ok(8);
    };
    let value: i32 = raw.parse().map_err(|_| {
        validation_error(
            vec![json!("query"), json!("weeks")],
            "Input should be a valid integer",
            "int_parsing",
        )
    })?;
    if value < 1 {
        return Err(validation_error(
            vec![json!("query"), json!("weeks")],
            "Input should be greater than or equal to 1",
            "greater_than_or_equal",
        ));
    }
    if value > 26 {
        return Err(validation_error(
            vec![json!("query"), json!("weeks")],
            "Input should be less than or equal to 26",
            "less_than_or_equal",
        ));
    }
    Ok(value)
}

async fn build_report(
    pool: &sqlx::PgPool,
    org_id: i32,
    weeks: i32,
) -> Result<ScorecardReport, ApiError> {
    let now = Utc::now();
    let window_start = now - Duration::weeks(weeks as i64);
    let buckets: Vec<(DateTime<Utc>, DateTime<Utc>)> = (0..weeks)
        .rev()
        .map(|k| {
            (
                now - Duration::weeks(i64::from(k) + 1),
                now - Duration::weeks(i64::from(k)),
            )
        })
        .collect();

    let groups = sqlx::query_as::<_, GroupRow>(
        "SELECT id, name, color FROM monitor_groups WHERE org_id = $1 \
         ORDER BY name, id",
    )
    .bind(org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let monitors = sqlx::query_as::<_, MonitorRow>(
        "SELECT id, interval_seconds, group_id FROM monitors WHERE org_id = $1",
    )
    .bind(org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let monitor_by_id: HashMap<i32, MonitorRow> =
        monitors.iter().map(|m| (m.id, m.clone())).collect();
    // Membership keyed by group id; None = ungrouped. A monitor whose
    // group_id dangles lands in ungrouped rather than disappearing.
    let known_group_ids: std::collections::HashSet<i32> = groups.iter().map(|g| g.id).collect();
    let mut members: HashMap<Option<i32>, Vec<MonitorRow>> = HashMap::new();
    for monitor in &monitors {
        let key = if monitor
            .group_id
            .is_some_and(|gid| known_group_ids.contains(&gid))
        {
            monitor.group_id
        } else {
            None
        };
        members.entry(key).or_default().push(monitor.clone());
    }

    let mut strictest_target: HashMap<i32, f64> = HashMap::new();
    let slo_rows: Vec<(i32, f64)> =
        sqlx::query_as("SELECT monitor_id, target_pct FROM slo_targets WHERE org_id = $1")
            .bind(org_id)
            .fetch_all(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
    for (monitor_id, target_pct) in slo_rows {
        strictest_target
            .entry(monitor_id)
            .and_modify(|current| *current = (*current).min(target_pct))
            .or_insert(target_pct);
    }

    let all_monitor_ids: Vec<i32> = monitors.iter().map(|m| m.id).collect();
    let window_incidents: Vec<IncidentRow> = if all_monitor_ids.is_empty() {
        Vec::new()
    } else {
        sqlx::query_as(
            "SELECT monitor_id, started_at, resolved_at, suppressed_by_dependency \
             FROM incidents WHERE org_id = $1 AND monitor_id IS NOT NULL \
             AND monitor_id = ANY($2) \
             AND (started_at >= $3 OR resolved_at >= $3)",
        )
        .bind(org_id)
        .bind(&all_monitor_ids)
        .bind(window_start)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?
    };

    let mut week_tallies: Vec<Vec<TallyRow>> = Vec::with_capacity(buckets.len());
    if all_monitor_ids.is_empty() {
        week_tallies = (0..buckets.len()).map(|_| Vec::new()).collect();
    } else {
        for (week_start, week_end) in &buckets {
            let rows = sqlx::query_as::<_, TallyRow>(
                "SELECT monitor_id, status, COUNT(*) AS n, \
                 COUNT(DISTINCT checked_at) AS distinct_stamps \
                 FROM check_results WHERE monitor_id = ANY($1) \
                 AND checked_at >= $2 AND checked_at < $3 \
                 GROUP BY monitor_id, status",
            )
            .bind(&all_monitor_ids)
            .bind(*week_start)
            .bind(*week_end)
            .fetch_all(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
            week_tallies.push(rows);
        }
    }

    type ScorecardTarget = (Option<i32>, String, Option<String>, Vec<MonitorRow>);
    let mut targets: Vec<ScorecardTarget> = groups
        .iter()
        .filter_map(|group| {
            let members = members.get(&Some(group.id))?;
            if members.is_empty() {
                return None;
            }
            Some((
                Some(group.id),
                group.name.clone(),
                group.color.clone(),
                members.clone(),
            ))
        })
        .collect();
    if let Some(ungrouped) = members.get(&None) {
        if !ungrouped.is_empty() {
            targets.push((None, UNGROUPED_NAME.to_string(), None, ungrouped.clone()));
        }
    }

    let mut scorecards = Vec::new();
    for (group_id, name, color, group_monitors) in targets {
        let group_monitor_ids: std::collections::HashSet<i32> =
            group_monitors.iter().map(|m| m.id).collect();
        let mut week_reads = Vec::with_capacity(buckets.len());
        for (bucket_index, (week_start, week_end)) in buckets.iter().enumerate() {
            let mut counts: HashMap<i32, (i64, i64)> = HashMap::new(); // (total, down)
            let mut down_cycles: HashMap<i32, i64> = HashMap::new();
            for tally in &week_tallies[bucket_index] {
                if !group_monitor_ids.contains(&tally.monitor_id) {
                    continue;
                }
                let entry = counts.entry(tally.monitor_id).or_insert((0, 0));
                entry.0 += tally.n;
                if tally.status == "down" {
                    entry.1 += tally.n;
                    down_cycles.insert(tally.monitor_id, tally.distinct_stamps);
                }
            }
            let checks_total: i64 = counts.values().map(|t| t.0).sum();
            let checks_down: i64 = counts.values().map(|t| t.1).sum();
            let in_group = |incident: &IncidentRow| -> bool {
                incident
                    .monitor_id
                    .is_some_and(|mid| group_monitor_ids.contains(&mid))
                    && !incident.suppressed_by_dependency.unwrap_or(false)
            };
            let started: Vec<&IncidentRow> = window_incidents
                .iter()
                .filter(|i| in_group(i) && *week_start <= i.started_at && i.started_at < *week_end)
                .collect();
            let resolved: Vec<&IncidentRow> = window_incidents
                .iter()
                .filter(|i| {
                    in_group(i)
                        && i.resolved_at
                            .is_some_and(|r| *week_start <= r && r < *week_end)
                })
                .collect();

            if checks_total == 0 && started.is_empty() && resolved.is_empty() {
                week_reads.push(ScorecardWeekRead {
                    week_start: *week_start,
                    week_end: *week_end,
                    score: None,
                    grade: None,
                    uptime_pct: None,
                    checks_total: 0,
                    checks_down: 0,
                    incident_count: 0,
                    mttr_minutes: None,
                    error_budget_remaining_pct: None,
                });
                continue;
            }

            let uptime_pct = if checks_total > 0 {
                Some(round_py(
                    100.0 * (checks_total - checks_down) as f64 / checks_total as f64,
                    2,
                ))
            } else {
                None
            };
            let mttr_minutes = if resolved.is_empty() {
                None
            } else {
                let sum: f64 = resolved
                    .iter()
                    .filter_map(|i| {
                        i.resolved_at
                            .map(|r| (r - i.started_at).num_seconds() as f64 / 60.0)
                    })
                    .map(|minutes| minutes.max(0.0))
                    .sum();
                Some(round_py(sum / resolved.len() as f64, 1))
            };

            let mut budget_samples: Vec<f64> = Vec::new();
            for (&monitor_id, &(total, _)) in &counts {
                if total == 0 {
                    continue;
                }
                let Some(&target) = strictest_target.get(&monitor_id) else {
                    continue;
                };
                let Some(monitor) = monitor_by_id.get(&monitor_id) else {
                    continue;
                };
                let allowed = WEEK_DAYS as f64 * 1440.0 * (100.0 - target) / 100.0;
                let downtime = *down_cycles.get(&monitor_id).unwrap_or(&0) as f64
                    * monitor.interval_seconds as f64
                    / 60.0;
                if allowed <= 0.0 {
                    budget_samples.push(if downtime <= 0.0 { 100.0 } else { 0.0 });
                } else {
                    budget_samples.push((100.0 * (allowed - downtime) / allowed).clamp(0.0, 100.0));
                }
            }
            let budget_pct = if budget_samples.is_empty() {
                None
            } else {
                Some(round_py(
                    budget_samples.iter().sum::<f64>() / budget_samples.len() as f64,
                    2,
                ))
            };

            let score = weighted_score(&[
                ("uptime", uptime_pct),
                ("error_budget", budget_pct),
                ("mttr", mttr_minutes.map(mttr_component)),
                ("incident_count", Some(incident_component(started.len()))),
            ]);
            week_reads.push(ScorecardWeekRead {
                week_start: *week_start,
                week_end: *week_end,
                score,
                grade: score.map(|s| grade_for_score(s).to_string()),
                uptime_pct,
                checks_total,
                checks_down,
                incident_count: started.len(),
                mttr_minutes,
                error_budget_remaining_pct: budget_pct,
            });
        }
        let current_score = week_reads.last().and_then(|w| w.score);
        let current_grade = week_reads.last().and_then(|w| w.grade.clone());
        let previous_score = week_reads
            .get(week_reads.len().saturating_sub(2))
            .and_then(|w| w.score);
        let trend_delta = match (current_score, previous_score) {
            (Some(current), Some(previous)) => Some(round_py(current - previous, 1)),
            _ => None,
        };
        scorecards.push(ServiceScorecardRead {
            group_id,
            name,
            color,
            monitor_count: group_monitors.len(),
            weeks: week_reads,
            current_score,
            current_grade,
            trend_delta,
        });
    }

    Ok(ScorecardReport {
        weeks,
        window_start,
        generated_at: now,
        weights: Weights {
            uptime: 40,
            error_budget: 25,
            mttr: 20,
            incident_count: 15,
        },
        scorecards,
    })
}

fn isoformat(value: DateTime<Utc>) -> String {
    value.to_rfc3339()
}

fn render_csv_body(report: &ScorecardReport, org_name: &str) -> String {
    // Generated strings (ISO timestamps, weight keys) must outlive the
    // rows that borrow them, so hoist them into a persistent buffer.
    let mut aux: Vec<String> = vec![
        isoformat(report.window_start),
        isoformat(report.generated_at),
        "weight_uptime".to_string(),
        "weight_error_budget".to_string(),
        "weight_mttr".to_string(),
        "weight_incident_count".to_string(),
    ];
    // Pre-populate every week timestamp before any row borrows `aux`.
    for card in &report.scorecards {
        for week in &card.weeks {
            aux.push(isoformat(week.week_start));
            aux.push(isoformat(week.week_end));
        }
    }
    let mut week_aux_offset = 6usize;
    let mut rows: Vec<Vec<CsvCell<'_>>> = vec![
        vec![CsvCell::Str("scorecards_report"), CsvCell::Str(org_name)],
        vec![CsvCell::Str("weeks"), CsvCell::Int(i64::from(report.weeks))],
        vec![CsvCell::Str("window_start"), CsvCell::Str(&aux[0])],
        vec![CsvCell::Str("generated_at"), CsvCell::Str(&aux[1])],
    ];
    for (offset, weight) in [(2usize, 40i64), (3, 25), (4, 20), (5, 15)] {
        rows.push(vec![CsvCell::Str(&aux[offset]), CsvCell::Int(weight)]);
    }
    rows.push(Vec::new());
    rows.push(
        [
            "group_id",
            "name",
            "monitor_count",
            "week_start",
            "week_end",
            "score",
            "grade",
            "uptime_pct",
            "checks_total",
            "checks_down",
            "incident_count",
            "mttr_minutes",
            "error_budget_remaining_pct",
            "trend_delta",
        ]
        .iter()
        .map(|header| CsvCell::Str(header))
        .collect(),
    );
    for card in &report.scorecards {
        for (index, week) in card.weeks.iter().enumerate() {
            let delta = if index > 0 {
                match (week.score, card.weeks[index - 1].score) {
                    (Some(current), Some(previous)) => Some(round_py(current - previous, 1)),
                    _ => None,
                }
            } else {
                None
            };
            let start_idx = week_aux_offset;
            week_aux_offset += 2;
            rows.push(vec![
                match card.group_id {
                    Some(id) => CsvCell::Int(i64::from(id)),
                    None => CsvCell::None,
                },
                CsvCell::Str(&card.name),
                CsvCell::Int(card.monitor_count as i64),
                CsvCell::Str(&aux[start_idx]),
                CsvCell::Str(&aux[start_idx + 1]),
                float_cell(week.score),
                match &week.grade {
                    Some(grade) => CsvCell::Str(grade),
                    None => CsvCell::None,
                },
                float_cell(week.uptime_pct),
                CsvCell::Int(week.checks_total),
                CsvCell::Int(week.checks_down),
                CsvCell::Int(week.incident_count as i64),
                float_cell(week.mttr_minutes),
                float_cell(week.error_budget_remaining_pct),
                float_cell(delta),
            ]);
        }
    }
    let refs: Vec<&[CsvCell<'_>]> = rows.iter().map(Vec::as_slice).collect();
    render_csv(&refs)
}

fn float_cell(value: Option<f64>) -> CsvCell<'static> {
    match value {
        Some(v) => CsvCell::Float(v),
        None => CsvCell::None,
    }
}

#[utoipa::path(
    get,
    path = "/api/v1/scorecards",
    operation_id = "get_scorecards",
    responses(
        (status = 200, description = "Get scorecards"),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn get_scorecards(
    State(state): State<std::sync::Arc<AppState>>,
    Query(params): Query<HashMap<String, String>>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    let weeks = parse_weeks(&params)?;
    let pool = state.require_pool()?;
    Ok(axum::Json(
        build_report(pool, membership.membership.org_id, weeks).await?,
    ))
}

#[utoipa::path(
    get,
    path = "/api/v1/scorecards/export.csv",
    operation_id = "export_scorecards_csv",
    responses(
        (status = 200, description = "Export scorecards csv"),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn export_scorecards_csv(
    State(state): State<std::sync::Arc<AppState>>,
    Query(params): Query<HashMap<String, String>>,
    membership: CurrentMembership,
) -> Result<Response, ApiError> {
    let weeks = parse_weeks(&params)?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let org: (String, String) =
        sqlx::query_as("SELECT name, slug FROM organizations WHERE id = $1")
            .bind(org_id)
            .fetch_one(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
    let report = build_report(pool, org_id, weeks).await?;
    let body = render_csv_body(&report, &org.0);
    let filename = format!("scorecards-{}-{weeks}w.csv", org.1);
    let mut response = Response::new(axum::body::Body::from(body));
    *response.status_mut() = StatusCode::OK;
    response
        .headers_mut()
        .insert(header::CONTENT_TYPE, HeaderValue::from_static("text/csv"));
    response.headers_mut().insert(
        header::CONTENT_DISPOSITION,
        HeaderValue::from_str(&format!("attachment; filename=\"{filename}\""))
            .map_err(|_| ApiError::Internal)?,
    );
    Ok(response)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn grades_boundaries() {
        assert_eq!(grade_for_score(90.0), "A");
        assert_eq!(grade_for_score(89.9), "B");
        assert_eq!(grade_for_score(80.0), "B");
        assert_eq!(grade_for_score(70.0), "C");
        assert_eq!(grade_for_score(60.0), "D");
        assert_eq!(grade_for_score(59.9), "F");
    }

    #[test]
    fn mttr_and_incident_components() {
        assert_eq!(mttr_component(0.0), 100.0);
        assert_eq!(mttr_component(120.0), 50.0);
        assert_eq!(mttr_component(240.0), 0.0);
        assert_eq!(mttr_component(480.0), 0.0);
        assert_eq!(incident_component(0), 100.0);
        assert_eq!(incident_component(2), 50.0);
        assert_eq!(incident_component(5), 0.0);
    }

    #[test]
    fn weighted_score_renormalizes_excluded() {
        // Only uptime (40) and incident_count (15) observed.
        let score = weighted_score(&[
            ("uptime", Some(100.0)),
            ("error_budget", None),
            ("mttr", None),
            ("incident_count", Some(75.0)),
        ]);
        assert_eq!(
            score,
            Some(round_py((40.0 * 100.0 + 15.0 * 75.0) / 55.0, 1))
        );
    }

    #[test]
    fn weighted_score_none_when_nothing_observed() {
        assert_eq!(weighted_score(&[("uptime", None), ("mttr", None)]), None);
    }

    #[test]
    fn weeks_query_bounds() {
        assert_eq!(parse_weeks(&HashMap::new()).unwrap(), 8);
        assert_eq!(
            parse_weeks(&HashMap::from([("weeks".to_string(), "26".to_string())])).unwrap(),
            26
        );
        assert!(parse_weeks(&HashMap::from([("weeks".to_string(), "0".to_string())])).is_err());
        assert!(parse_weeks(&HashMap::from([("weeks".to_string(), "27".to_string())])).is_err());
        assert!(parse_weeks(&HashMap::from([("weeks".to_string(), "many".to_string())])).is_err());
    }
}
