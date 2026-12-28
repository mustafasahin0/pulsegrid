//! Check-engine loop. Port of `backend/app/worker.py` `_due_cloud_monitors`,
//! `_process_monitor`, `run_cycle`, and `worker_loop` — check engine plus
//! the Phase 7b sweeps (maintenance, escalation, workflows, reports,
//! retention, billing dunning, heartbeats, retries) and self-alerting,
//! in Python `run_cycle` order.

use std::time::Duration;

use chrono::{DateTime, Duration as ChronoDuration, Utc};
use sqlx::{FromRow, PgPool, Row};

use crate::config::Config;
use crate::core::ssrf::SsrfConfig;

use super::claims;
use super::delivery;
use super::incidents;
use super::sweeps::{self, SweepThrottles};
use super::{run_monitor_checks, WorkerMonitor};

/// Column list shared by the due scan and the per-monitor load.
pub(crate) const MONITOR_COLUMNS: &str =
    "id, org_id, name, url, method, interval_seconds, timeout_ms, \
    expected_status, keyword, request_headers_json, request_body, json_path_assertion, \
    degraded_threshold_ms, monitor_type, dns_record_type, dns_expected_value, grpc_method, \
    grpc_use_tls, udp_payload, udp_expected_response, browser_steps_json, ssl_expiry_warn_days, \
    probe_agent_id, regions_json, failure_threshold, is_active, last_status, last_latency_ms, \
    last_checked_at, \
    claim_token, claim_worker_id, claim_expires_at";

#[derive(FromRow)]
struct IntervalRow {
    interval_seconds: i32,
}

/// Active, agent-unassigned monitors whose interval has elapsed.
/// Port of `_due_cloud_monitors`: the distinct-interval case-split SQL
/// pushes the due test down, then `is_due` re-filters in Rust exactly
/// as `cloud_monitor_is_due` does in Python.
pub async fn due_monitors(
    pool: &PgPool,
    now: DateTime<Utc>,
) -> Result<Vec<WorkerMonitor>, sqlx::Error> {
    let intervals = sqlx::query_as::<_, IntervalRow>(
        "SELECT DISTINCT interval_seconds FROM monitors \
         WHERE is_active AND probe_agent_id IS NULL",
    )
    .fetch_all(pool)
    .await?;
    if intervals.is_empty() {
        return Ok(Vec::new());
    }
    let mut clause = String::from(
        "SELECT id FROM monitors WHERE is_active AND probe_agent_id IS NULL \
         AND (last_checked_at IS NULL",
    );
    for index in 0..intervals.len() {
        clause.push_str(&format!(
            " OR (interval_seconds = ${} AND last_checked_at <= ${})",
            index * 2 + 1,
            index * 2 + 2
        ));
    }
    clause.push(')');
    let mut query = sqlx::query(sqlx::AssertSqlSafe(clause));
    for interval in &intervals {
        query = query.bind(interval.interval_seconds);
        query = query.bind(now - ChronoDuration::seconds(interval.interval_seconds as i64));
    }
    let ids = query
        .fetch_all(pool)
        .await?
        .iter()
        .map(|row| row.get::<i32, _>("id"))
        .collect::<Vec<i32>>();
    if ids.is_empty() {
        return Ok(Vec::new());
    }
    let rows = sqlx::query_as::<_, WorkerMonitor>(sqlx::AssertSqlSafe(format!(
        "SELECT {MONITOR_COLUMNS} FROM monitors WHERE id = ANY($1)"
    )))
    .bind(&ids)
    .fetch_all(pool)
    .await?;
    Ok(rows
        .into_iter()
        .filter(|monitor| monitor.is_due(now))
        .collect())
}

/// Process one monitor: claim (when enabled), load, run all region
/// checks, apply results, then deliver. The caller holds the cycle
/// semaphore for the whole monitor, as Python's `_process_monitor`
/// does. On any error the claim is released conditionally and the
/// error propagates to `run_cycle`'s per-monitor guard.
pub async fn process_monitor(
    semaphore: &tokio::sync::Semaphore,
    pool: &PgPool,
    config: &Config,
    ssrf: &SsrfConfig,
    worker_id: &str,
    monitor_id: i32,
) -> Result<(), sqlx::Error> {
    let _permit = semaphore.acquire().await.map_err(|_| {
        sqlx::Error::Io(std::io::Error::new(
            std::io::ErrorKind::BrokenPipe,
            "worker semaphore closed",
        ))
    })?;
    let mut claim_token: Option<String> = None;
    if config.worker_claim_enabled {
        let token = uuid::Uuid::new_v4().simple().to_string();
        if !claims::claim_monitor(
            pool,
            monitor_id,
            worker_id,
            &token,
            config.worker_claim_lease_seconds,
            Utc::now(),
        )
        .await?
        {
            // Another replica holds the lease: skip silently.
            return Ok(());
        }
        claim_token = Some(token);
    }
    // Release the claim on a load error too: propagating `?` without
    // releasing would strand the lease until expiry (Python releases
    // in its `try/except` around the same load).
    let monitor = match sqlx::query_as::<_, WorkerMonitor>(sqlx::AssertSqlSafe(format!(
        "SELECT {MONITOR_COLUMNS} FROM monitors WHERE id = $1"
    )))
    .bind(monitor_id)
    .fetch_optional(pool)
    .await
    {
        Ok(monitor) => monitor,
        Err(err) => {
            if let Some(token) = &claim_token {
                let _ = claims::release_monitor_claim(pool, monitor_id, token).await;
            }
            return Err(err);
        }
    };
    let Some(monitor) = monitor else {
        if let Some(token) = &claim_token {
            let _ = claims::release_monitor_claim(pool, monitor_id, token).await;
        }
        return Ok(());
    };
    if !monitor.is_active {
        if let Some(token) = &claim_token {
            let _ = claims::release_monitor_claim(pool, monitor_id, token).await;
        }
        return Ok(());
    }
    let browser = super::BrowserSettings::from_config(config);
    let results = run_monitor_checks(ssrf, &monitor, &browser).await;
    let events = match incidents::apply_check_results_inner(
        pool,
        &monitor,
        results,
        claim_token.as_deref(),
        Some(config),
    )
    .await
    {
        Ok(events) => events,
        Err(err) => {
            if let Some(token) = &claim_token {
                let _ = claims::release_monitor_claim(pool, monitor_id, token).await;
            }
            return Err(err);
        }
    };
    if claim_token.is_some() && events.webhook_events.is_empty() && events.live_events.is_empty() {
        // The claim was taken over in-transaction: the apply was
        // dropped, so there is nothing to deliver.
        return Ok(());
    }
    delivery::deliver_webhooks(pool, config, monitor.org_id, &events).await;
    delivery::dispatch_alerts(pool, config, monitor.org_id, &events).await;
    // Remediation dispatch for Rust-claimed monitors (Python
    // `run_remediation_from_events` at the same point in `_process_monitor`).
    let webhook_events: Vec<(String, serde_json::Value)> = events
        .webhook_events
        .iter()
        .map(|event| (event.name.to_string(), event.payload.clone()))
        .collect();
    crate::core::remediation::run_remediation_from_events(
        pool,
        ssrf,
        monitor.org_id,
        &webhook_events,
    )
    .await;
    delivery::publish_live_events(config, monitor.org_id, &events).await;
    Ok(())
}

/// One check cycle: pre-check sweeps, due scan + one task per monitor
/// (failures logged per monitor and never aborting the cycle), then the
/// post-check sweeps, in Python `run_cycle` order.
pub async fn run_cycle(
    pool: &PgPool,
    config: &Config,
    ssrf: &SsrfConfig,
    worker_id: &str,
    semaphore: &std::sync::Arc<tokio::sync::Semaphore>,
    throttles: &mut SweepThrottles,
) -> Result<usize, sqlx::Error> {
    sweeps::run_sweeps_before_checks(pool, config).await;
    let due = due_monitors(pool, Utc::now()).await?;
    let mut handles = Vec::with_capacity(due.len());
    for monitor in due {
        let semaphore = std::sync::Arc::clone(semaphore);
        let pool = pool.clone();
        let config = config.clone();
        let ssrf = ssrf.clone();
        let worker_id = worker_id.to_string();
        handles.push(tokio::spawn(async move {
            process_monitor(&semaphore, &pool, &config, &ssrf, &worker_id, monitor.id).await
        }));
    }
    let total = handles.len();
    for handle in handles {
        match handle.await {
            Ok(Ok(())) => {}
            Ok(Err(err)) => tracing::warn!(%err, "monitor check failed"),
            Err(err) => tracing::warn!(%err, "monitor check task failed"),
        }
    }
    // Post-check sweeps never fail the cycle: they log and skip.
    sweeps::run_sweeps_after_checks(pool, config, worker_id, throttles).await;
    Ok(total)
}

pub async fn worker_loop(pool: PgPool, config: Config) {
    let worker_id = {
        let trimmed = config.worker_id.trim();
        if trimmed.is_empty() {
            uuid::Uuid::new_v4().simple().to_string()
        } else {
            trimmed.to_string()
        }
    };
    let concurrency = config.worker_concurrency.max(1) as usize;
    let interval = Duration::from_secs(config.check_interval_seconds.max(1) as u64);
    tracing::info!(
        worker_id = %worker_id,
        concurrency,
        interval_seconds = config.check_interval_seconds,
        claim_enabled = config.worker_claim_enabled,
        "rust worker loop starting"
    );
    let semaphore = std::sync::Arc::new(tokio::sync::Semaphore::new(concurrency));
    let ssrf = SsrfConfig::from_env();
    let mut throttles = SweepThrottles::default();
    let mut detector = crate::core::self_alerting::DetectorState::default();
    loop {
        let started = std::time::Instant::now();
        let mut failed = false;
        let mut due_count: Option<i32> = None;
        match run_cycle(
            &pool,
            &config,
            &ssrf,
            &worker_id,
            &semaphore,
            &mut throttles,
        )
        .await
        {
            Ok(total) => due_count = Some(total as i32),
            Err(err) => {
                failed = true;
                tracing::error!(%err, "check cycle failed");
            }
        }
        let duration_seconds = started.elapsed().as_secs_f64();
        // Detector in its own guard: a detector bug must not interrupt
        // the sleep cadence or the loop (Python `worker_loop` finally).
        super::self_alert::maybe_self_alert(
            &config,
            &mut detector,
            failed,
            duration_seconds,
            due_count,
        )
        .await;
        tokio::time::sleep(interval).await;
    }
}
