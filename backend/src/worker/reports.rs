//! Due scheduled-report sweep. Port of `backend/app/worker.py`
//! `run_due_reports` (V7.4) and `report_is_due`, reusing
//! `core::reports::{compute_report_digest, render_report_email,
//! report_period}`. A report is stamped (`last_sent_at`) and a
//! `report_runs` row persisted only when the digest actually reached
//! its recipients (or the report has none to reach) — a failed send
//! leaves the report due so it retries next cycle (issue #126).
//!
//! Never raises past the pool: one bad report is logged and skipped,
//! the rest still go out.

use chrono::{DateTime, Utc};
use sqlx::{FromRow, PgPool};
use tracing::warn;

use crate::config::Config;
use crate::core::delivery::send_email_alert;
use crate::core::reports::{compute_report_digest, render_report_email, report_period};

#[derive(Debug, FromRow)]
struct ReportRow {
    id: i32,
    org_id: i32,
    name: String,
    cadence: String,
    report_type: String,
    recipients_json: String,
    last_sent_at: Option<DateTime<Utc>>,
}

/// Port of `report_is_due`: inactive reports are never due (filtered
/// in SQL); a report with no `last_sent_at` is due immediately;
/// otherwise it is due once `last_sent_at <= period_start`.
fn report_is_due(last_sent_at: Option<DateTime<Utc>>, period_start: DateTime<Utc>) -> bool {
    match last_sent_at {
        None => true,
        Some(last) => last <= period_start,
    }
}

fn parse_recipients(recipients_json: &str) -> Result<Vec<String>, serde_json::Error> {
    match serde_json::from_str::<serde_json::Value>(recipients_json)? {
        serde_json::Value::Array(items) => Ok(items
            .into_iter()
            .filter_map(|item| item.as_str().map(str::to_owned))
            .collect()),
        _ => Ok(Vec::new()),
    }
}

async fn org_exists(pool: &PgPool, org_id: i32) -> bool {
    sqlx::query_scalar::<_, i32>("SELECT id FROM organizations WHERE id = $1")
        .bind(org_id)
        .fetch_optional(pool)
        .await
        .ok()
        .flatten()
        .is_some()
}

/// Run every active scheduled report whose cadence has elapsed.
/// Returns the number of reports run.
pub async fn run_due_reports(pool: &PgPool, config: &Config, now: DateTime<Utc>) -> usize {
    let reports = match sqlx::query_as::<_, ReportRow>(
        "SELECT id, org_id, name, cadence, report_type, recipients_json, last_sent_at \
         FROM scheduled_reports WHERE is_active",
    )
    .fetch_all(pool)
    .await
    {
        Ok(reports) => reports,
        Err(err) => {
            warn!(%err, "due-report selection failed");
            return 0;
        }
    };
    let mut ran = 0usize;
    for report in &reports {
        let (period_start, period_end) = match report_period(&report.cadence, now) {
            Ok(period) => period,
            Err(_) => {
                warn!(report_id = report.id, cadence = %report.cadence, "unknown report cadence");
                continue;
            }
        };
        if !report_is_due(report.last_sent_at, period_start) {
            continue;
        }
        match run_one_report(pool, config, report, period_start, period_end).await {
            Ok(true) => ran += 1,
            Ok(false) => {}
            Err(err) => {
                warn!(%err, report_id = report.id, "scheduled report failed");
            }
        }
    }
    ran
}

async fn run_one_report(
    pool: &PgPool,
    config: &Config,
    report: &ReportRow,
    period_start: DateTime<Utc>,
    period_end: DateTime<Utc>,
) -> Result<bool, String> {
    if !org_exists(pool, report.org_id).await {
        // Org deleted but the report row survived (SQLite does not
        // enforce the FK cascade in tests) — nothing to digest for.
        return Ok(false);
    }
    let digest = compute_report_digest(
        pool,
        report.org_id,
        &report.report_type,
        period_start,
        period_end,
    )
    .await
    .map_err(|err| format!("digest computation failed: {err:?}"))?;
    let recipients = parse_recipients(&report.recipients_json)
        .map_err(|err| format!("recipients parse failed: {err}"))?;
    if !recipients.is_empty() {
        let (subject, body) =
            render_report_email(&report.name, &report.cadence, &report.report_type, &digest);
        if !send_email_alert(config, &recipients, &subject, &body).await {
            // Issue #126: no stamp and no run for a digest that never
            // reached anyone.
            warn!(
                report_id = report.id,
                "scheduled report delivery failed — will retry"
            );
            return Ok(false);
        }
    }
    let mut tx = pool.begin().await.map_err(|err| err.to_string())?;
    sqlx::query(
        "INSERT INTO report_runs (report_id, period_start, period_end, summary_json, status) \
         VALUES ($1, $2, $3, $4, 'completed')",
    )
    .bind(report.id)
    .bind(period_start)
    .bind(period_end)
    .bind(digest.to_string())
    .execute(&mut *tx)
    .await
    .map_err(|err| err.to_string())?;
    sqlx::query("UPDATE scheduled_reports SET last_sent_at = $2 WHERE id = $1")
        .bind(report.id)
        .bind(period_end)
        .execute(&mut *tx)
        .await
        .map_err(|err| err.to_string())?;
    tx.commit().await.map_err(|err| err.to_string())?;
    Ok(true)
}

#[cfg(test)]
mod tests {
    use super::*;
    use chrono::TimeZone;

    #[test]
    fn never_sent_report_is_due() {
        let period_start = Utc.with_ymd_and_hms(2026, 12, 18, 12, 0, 0).unwrap();
        assert!(report_is_due(None, period_start));
    }

    #[test]
    fn sent_at_or_before_period_start_is_due() {
        let period_start = Utc.with_ymd_and_hms(2026, 12, 18, 12, 0, 0).unwrap();
        assert!(report_is_due(Some(period_start), period_start));
        assert!(!report_is_due(
            Some(period_start + chrono::Duration::seconds(1)),
            period_start
        ));
    }

    #[test]
    fn recipients_parse_filters_non_strings() {
        assert_eq!(
            parse_recipients(r#"["a@example.com", 42, null]"#).unwrap(),
            vec!["a@example.com".to_string()]
        );
        assert!(parse_recipients("{}").unwrap().is_empty());
        assert!(parse_recipients("not json").is_err());
    }
}
