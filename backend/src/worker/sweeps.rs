//! Single-flight sweep plumbing and the Phase 7b sweep orchestration.
//!
//! Port of `backend/app/worker.py` `_single_flight`,
//! `_retention_due`, `_billing_dunning_due`, and the sweep portion of
//! `run_cycle`. Pre-check sweeps (maintenance materialization /
//! notices, delivery retries, subscriber webhooks) run before the due
//! monitor pass; post-check sweeps (heartbeats, escalation, retention,
//! billing dunning) run after it, in Python order.
//!
//! Sweeps never fail a cycle: a claim error or a sweep error logs and
//! skips, mirroring Python's per-sweep guards (retention and billing
//! explicitly never raise; the other sweeps run in their own sessions
//! under `worker_loop`'s outer guard).

use chrono::{DateTime, Duration as ChronoDuration, Utc};
use sqlx::PgPool;

use crate::config::Config;

use super::claims;

/// A held `worker_leases` single-flight lease. Ungated (no lease held)
/// when `worker_single_flight_enabled` is false. The lease is released
/// (token-guarded) when the guard drops, via a spawned task so the
/// release still runs when the caller is dropping synchronously.
pub struct SingleFlightGuard {
    pool: PgPool,
    name: String,
    token: Option<String>,
}

impl Drop for SingleFlightGuard {
    fn drop(&mut self) {
        if let Some(token) = self.token.take() {
            let pool = self.pool.clone();
            let name = self.name.clone();
            tokio::spawn(async move {
                if let Err(err) = claims::release_sweep(&pool, &name, &token).await {
                    tracing::warn!(%err, name, "single-flight lease release failed");
                }
            });
        }
    }
}

/// Claim sweep `name`'s single-flight lease. Returns `Some` when this
/// replica may run the sweep (lease held, or single-flight disabled)
/// and `None` when a peer holds it or the claim failed. Port of the
/// `async with _single_flight(...) as claimed` pattern.
pub async fn acquire_single_flight(
    pool: &PgPool,
    config: &Config,
    worker_id: &str,
    name: &str,
) -> Option<SingleFlightGuard> {
    if !config.worker_single_flight_enabled {
        return Some(SingleFlightGuard {
            pool: pool.clone(),
            name: name.to_owned(),
            token: None,
        });
    }
    let token = uuid::Uuid::new_v4().simple().to_string();
    match claims::claim_sweep(
        pool,
        name,
        worker_id,
        &token,
        config.worker_single_flight_lease_seconds,
        Utc::now(),
    )
    .await
    {
        Ok(true) => Some(SingleFlightGuard {
            pool: pool.clone(),
            name: name.to_owned(),
            token: Some(token),
        }),
        Ok(false) => None,
        Err(err) => {
            tracing::warn!(%err, name, "single-flight claim failed; skipping sweep");
            None
        }
    }
}

/// Process-local cadence throttles for the throttled sweeps, mirroring
/// Python's `_last_retention_attempt` / `_last_billing_dunning_attempt`
/// module globals. A throttle is stamped only after a successful sweep
/// run, so a failed attempt retries next cycle.
#[derive(Debug, Default)]
pub struct SweepThrottles {
    pub retention: Option<DateTime<Utc>>,
    pub billing_dunning: Option<DateTime<Utc>>,
}

impl SweepThrottles {
    /// True on the first cycle, then once per interval. Port of
    /// `_retention_due`.
    pub fn retention_due(&self, now: DateTime<Utc>, interval_seconds: i64) -> bool {
        self.retention
            .is_none_or(|last| now - last >= ChronoDuration::seconds(interval_seconds))
    }

    /// True on the first cycle, then once per interval. Port of
    /// `_billing_dunning_due`.
    pub fn billing_dunning_due(&self, now: DateTime<Utc>, interval_seconds: i64) -> bool {
        self.billing_dunning
            .is_none_or(|last| now - last >= ChronoDuration::seconds(interval_seconds))
    }
}

/// Pre-check sweeps, in Python `run_cycle` order: maintenance
/// materialization, notice planning, due-notice delivery, webhook
/// retry sweep, notification retry sweep, subscriber webhook sweep.
/// Each step is individually failure-tolerant (logs and continues).
pub async fn run_sweeps_before_checks(pool: &PgPool, config: &Config) {
    super::maintenance::materialize_occurrences(pool).await;
    super::maintenance::plan_notices(pool).await;
    super::maintenance::send_due_notices(pool, config).await;
    super::retries::retry_due_webhook_deliveries(pool, config).await;
    super::retries::retry_due_notifications(pool, config).await;
    super::subscriber_webhooks::deliver_subscriber_webhooks(pool, config).await;
}

/// Post-check sweeps, in Python `run_cycle` order: heartbeats,
/// escalation (single-flight `escalate_incidents`), then the throttled
/// retention purge and billing dunning sweeps. Each step is
/// individually guarded, so one failing step never blocks the next
/// (and a peer holding the escalation lease does not suppress the
/// throttled sweeps).
pub async fn run_sweeps_after_checks(
    pool: &PgPool,
    config: &Config,
    worker_id: &str,
    throttles: &mut SweepThrottles,
) {
    // Heartbeat scan runs before the escalation sweep in `run_cycle`
    // and dispatches its own events (Python `_process_monitor` shape).
    if let Ok(results) = super::heartbeats::check_heartbeats(pool).await {
        for (org_id, events) in &results {
            super::delivery::deliver_webhooks(pool, config, *org_id, events).await;
            super::delivery::dispatch_alerts(pool, config, *org_id, events).await;
            let webhook_events: Vec<(String, serde_json::Value)> = events
                .webhook_events
                .iter()
                .map(|event| (event.name.to_string(), event.payload.clone()))
                .collect();
            crate::core::remediation::run_remediation_from_events(
                pool,
                &config.ssrf,
                *org_id,
                &webhook_events,
            )
            .await;
            super::delivery::publish_live_events(config, *org_id, events).await;
        }
    }
    // V4.2 escalation sweep: the step's channel is notified inside the
    // sweep, so only live events need dispatching here.
    let mut results = Vec::new();
    if let Some(_guard) = acquire_single_flight(pool, config, worker_id, "escalate_incidents").await
    {
        results = super::escalation::escalate_incidents(pool, config).await;
    }
    for (org_id, events) in &results {
        super::delivery::publish_live_events(config, *org_id, events).await;
    }

    // Agent-queued remediation fire intents: post-commit fires through
    // `apply_action`, best-effort per intent like the event engine.
    if let Some(_guard) =
        acquire_single_flight(pool, config, worker_id, "drain_remediation_fire_intents").await
    {
        super::remediation_intents::drain_remediation_fire_intents(pool, config).await;
    }
    if let Some(_guard) = acquire_single_flight(pool, config, worker_id, "run_due_workflows").await
    {
        super::workflows::run_due_workflows(pool, &config.ssrf).await;
    }
    if let Some(_guard) = acquire_single_flight(pool, config, worker_id, "run_due_reports").await {
        super::reports::run_due_reports(pool, config, Utc::now()).await;
    }
    // Tracked-certificate expiry sweep: deterministic, runs
    // regardless of `ai_settings.enabled`, single-flight.
    if let Some(_guard) =
        acquire_single_flight(pool, config, worker_id, "sweep_tracked_certificates").await
    {
        super::certificates::sweep_tracked_certificates(pool, config, worker_id).await;
    }

    let now = Utc::now();
    if throttles.retention_due(now, config.retention_interval_seconds) {
        super::retention::purge_all(pool, config, now).await;
        // `purge_all` never raises (per-org errors are caught inside),
        // so the throttle stamps on every attempt, matching Python's
        // `else` after `purge_all` returns.
        throttles.retention = Some(now);
    }
    if throttles.billing_dunning_due(now, config.billing_dunning_interval_seconds) {
        // The billing sweep (downgrade -> grace reminders -> trial
        // reminders) stamps only when all three steps succeed.
        if super::billing::run_billing_dunning(pool, config, now)
            .await
            .is_ok()
        {
            throttles.billing_dunning = Some(now);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use chrono::TimeZone;

    #[test]
    fn throttles_due_on_first_cycle_then_by_interval() {
        let throttles = SweepThrottles::default();
        let now = Utc.with_ymd_and_hms(2026, 12, 25, 12, 0, 0).unwrap();
        assert!(throttles.retention_due(now, 3600));
        assert!(throttles.billing_dunning_due(now, 3600));
        let throttles = SweepThrottles {
            retention: Some(now - ChronoDuration::seconds(3599)),
            billing_dunning: Some(now - ChronoDuration::seconds(3600)),
        };
        assert!(!throttles.retention_due(now, 3600));
        assert!(throttles.billing_dunning_due(now, 3600));
    }
}
