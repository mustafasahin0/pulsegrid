//! Due synthetic-workflow sweep. Port of `backend/app/worker.py`
//! `run_due_workflows` (V5.1) and `_due_workflows`, reusing the
//! `run_synthetic_workflow` executor from the workflows API (the same
//! executor the manual run-now endpoint uses). Due selection case-splits
//! over the DISTINCT `interval_seconds` values with Python-computed
//! cutoffs, then re-applies `workflow_is_due` in Rust. One commit for
//! all executions, only when at least one workflow was due.
//!
//! Never raises past the pool: callers run the sweep under a
//! single-flight guard and a cycle-level guard.

use chrono::{DateTime, Duration as ChronoDuration, Utc};
use sqlx::{FromRow, PgPool};
use tracing::warn;

use crate::core::ssrf::SsrfConfig;

use super::super::api::workflows::{run_synthetic_workflow, steps_json_of, stored_steps};

#[derive(Debug, FromRow)]
struct WorkflowRow {
    id: i32,
    interval_seconds: i64,
    steps_json: String,
    last_run_at: Option<DateTime<Utc>>,
}

/// Port of `workflow_is_due`: never run, or the interval has elapsed
/// (`last_run_at <= now - interval_seconds`).
fn workflow_is_due(
    last_run_at: Option<DateTime<Utc>>,
    interval_seconds: i64,
    now: DateTime<Utc>,
) -> bool {
    match last_run_at {
        None => true,
        Some(last) => last <= now - ChronoDuration::seconds(interval_seconds),
    }
}

async fn due_workflows(pool: &PgPool, now: DateTime<Utc>) -> Result<Vec<WorkflowRow>, sqlx::Error> {
    let intervals: Vec<i64> = sqlx::query_scalar(
        "SELECT DISTINCT interval_seconds FROM synthetic_workflows WHERE is_active",
    )
    .fetch_all(pool)
    .await?;
    if intervals.is_empty() {
        return Ok(Vec::new());
    }
    let mut sql = String::from(
        "SELECT id, interval_seconds, steps_json, last_run_at FROM synthetic_workflows \
         WHERE is_active AND (last_run_at IS NULL",
    );
    let mut binds: Vec<(i64, DateTime<Utc>)> = Vec::with_capacity(intervals.len());
    for (index, interval) in intervals.iter().enumerate() {
        let base = index * 2 + 1;
        sql.push_str(&format!(
            " OR (interval_seconds = ${base} AND last_run_at <= ${})",
            base + 1
        ));
        binds.push((*interval, now - ChronoDuration::seconds(*interval)));
    }
    sql.push(')');
    let mut query = sqlx::query_as::<_, WorkflowRow>(sqlx::AssertSqlSafe(sql));
    for (interval, cutoff) in binds {
        query = query.bind(interval).bind(cutoff);
    }
    let rows = query.fetch_all(pool).await?;
    Ok(rows
        .into_iter()
        .filter(|row| workflow_is_due(row.last_run_at, row.interval_seconds, now))
        .collect())
}

/// Run every active workflow whose interval has elapsed. Returns the
/// number of workflows executed.
pub async fn run_due_workflows(pool: &PgPool, ssrf: &SsrfConfig) -> usize {
    let now = Utc::now();
    let due = match due_workflows(pool, now).await {
        Ok(due) => due,
        Err(err) => {
            warn!(%err, "due-workflow selection failed");
            return 0;
        }
    };
    if due.is_empty() {
        return 0;
    }
    let mut executed = Vec::with_capacity(due.len());
    for workflow in &due {
        let steps = stored_steps(&workflow.steps_json);
        let (status, total_duration_ms, step_results, error_message, ran_at) =
            run_synthetic_workflow(ssrf, &steps).await;
        executed.push((
            workflow.id,
            status,
            total_duration_ms,
            steps_json_of(&step_results),
            error_message,
            ran_at,
        ));
    }
    let mut tx = match pool.begin().await {
        Ok(tx) => tx,
        Err(err) => {
            warn!(%err, "due-workflow persistence transaction failed");
            return 0;
        }
    };
    for (id, status, total_duration_ms, step_results_json, error_message, ran_at) in &executed {
        if let Err(err) = sqlx::query(
            "INSERT INTO synthetic_runs (workflow_id, status, total_duration_ms, \
             step_results_json, error_message, ran_at) VALUES ($1, $2, $3, $4, $5, $6)",
        )
        .bind(id)
        .bind(status)
        .bind(total_duration_ms)
        .bind(step_results_json)
        .bind(error_message)
        .bind(ran_at)
        .execute(&mut *tx)
        .await
        {
            warn!(%err, workflow_id = id, "synthetic run insert failed");
        }
        if let Err(err) = sqlx::query(
            "UPDATE synthetic_workflows SET last_status = $2, last_duration_ms = $3, \
             last_run_at = $4 WHERE id = $1",
        )
        .bind(id)
        .bind(status)
        .bind(total_duration_ms)
        .bind(ran_at)
        .execute(&mut *tx)
        .await
        {
            warn!(%err, workflow_id = id, "workflow stamp failed");
        }
    }
    if let Err(err) = tx.commit().await {
        warn!(%err, "due-workflow persistence commit failed");
        return 0;
    }
    executed.len()
}

#[cfg(test)]
mod tests {
    use super::*;
    use chrono::TimeZone;

    #[test]
    fn never_run_workflow_is_due() {
        let now = Utc.with_ymd_and_hms(2026, 12, 25, 12, 0, 0).unwrap();
        assert!(workflow_is_due(None, 300, now));
    }

    #[test]
    fn interval_boundary_is_due() {
        let now = Utc.with_ymd_and_hms(2026, 12, 25, 12, 0, 0).unwrap();
        // `last_run_at <= now - interval` — exactly at the boundary counts.
        assert!(workflow_is_due(
            Some(now - ChronoDuration::seconds(300)),
            300,
            now
        ));
        assert!(!workflow_is_due(
            Some(now - ChronoDuration::seconds(299)),
            300,
            now
        ));
    }
}
