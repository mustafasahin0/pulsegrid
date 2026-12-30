//! Rust check worker (Phase 7a): due-monitor scan, check executors,
//! incident/delivery transitions on check results, and the
//! `worker_loop` cadence.
//!
//! Runs as the Compose `worker` service (Phase 7b flip; the former
//! dual-run `rust-worker` service was consolidated into it). The
//! atomic monitor claims in [`claims`] keep replicas from duplicating
//! checks: Python and Rust replicas compete for the same
//! `monitors.claim_*` lease columns (migration `0081`).
//!
//! Porting notes: the executors mirror `backend/app/worker.py`
//! behaviour-for-behaviour (same error strings, degraded thresholds,
//! SSRF pinning and assertion semantics), with one deliberate
//! deviation: TCP checks apply the degraded threshold like the other
//! executors instead of Python `_tcp_check`'s unconditional `up`.
//! `browser` monitors delegate to the Python/Playwright browser
//! service over HTTP ([`browser`]), which stays Python; any transport
//! failure or non-200 maps to `down` / "Browser check unavailable",
//! exactly as the Python executor does.

pub mod billing;
pub mod browser;
pub mod certificates;
pub mod claims;
pub mod delivery;
pub mod dns;
pub mod escalation;
pub mod grpc;
pub mod heartbeats;
pub mod http;
pub mod incidents;
pub mod loop_;
pub mod maintenance;
pub mod remediation_intents;
pub mod reports;
pub mod retention;
pub mod retries;
pub mod self_alert;
pub mod subscriber_webhooks;
pub mod sweeps;
pub mod tcp;
pub mod udp;
pub mod workflows;

use chrono::{DateTime, Duration, Utc};
use serde_json::{json, Value};
use std::time::Instant;

use crate::core::ssrf::SsrfConfig;

/// One monitor row, as the worker needs it: every check field, the
/// lifecycle state the apply path reads, and the claim lease columns.
/// All Python primary keys are INT4, so every id here is `i32`.
#[derive(Debug, Clone, sqlx::FromRow)]
pub struct WorkerMonitor {
    pub id: i32,
    pub org_id: i32,
    pub name: String,
    pub url: String,
    pub method: String,
    pub interval_seconds: i32,
    pub timeout_ms: i32,
    pub expected_status: i32,
    pub keyword: Option<String>,
    pub request_headers_json: Option<String>,
    pub request_body: Option<String>,
    pub json_path_assertion: Option<String>,
    pub degraded_threshold_ms: Option<i32>,
    pub monitor_type: String,
    pub dns_record_type: String,
    pub dns_expected_value: Option<String>,
    pub grpc_method: Option<String>,
    pub grpc_use_tls: Option<bool>,
    pub udp_payload: Option<String>,
    pub udp_expected_response: Option<String>,
    pub browser_steps_json: Option<String>,
    pub ssl_expiry_warn_days: Option<i32>,
    pub probe_agent_id: Option<i32>,
    pub regions_json: Option<String>,
    pub failure_threshold: Option<i32>,
    pub is_active: bool,
    pub last_status: Option<String>,
    pub last_latency_ms: Option<i32>,
    pub last_checked_at: Option<DateTime<Utc>>,
    pub claim_token: Option<String>,
    pub claim_worker_id: Option<String>,
    pub claim_expires_at: Option<DateTime<Utc>>,
}

impl WorkerMonitor {
    /// `regions` property parity: defensive fallback to `["us-east"]`
    /// on NULL / empty / invalid JSON / non-list / empty list.
    pub fn regions(&self) -> Vec<String> {
        let Some(raw) = self.regions_json.as_deref().filter(|text| !text.is_empty()) else {
            return vec!["us-east".to_string()];
        };
        let Ok(Value::Array(items)) = serde_json::from_str::<Value>(raw) else {
            return vec!["us-east".to_string()];
        };
        if items.is_empty() {
            return vec!["us-east".to_string()];
        }
        let mut regions = Vec::with_capacity(items.len());
        for item in items {
            if let Some(text) = item.as_str() {
                if !text.is_empty() {
                    regions.push(text.to_string());
                }
            }
        }
        if regions.is_empty() {
            vec!["us-east".to_string()]
        } else {
            regions
        }
    }

    /// `browser_steps` property parity: parsed steps array from
    /// `browser_steps_json`, or empty when NULL / invalid / non-list.
    pub fn browser_steps(&self) -> Vec<Value> {
        let Some(raw) = self.browser_steps_json.as_deref().filter(|t| !t.is_empty()) else {
            return Vec::new();
        };
        match serde_json::from_str::<Value>(raw) {
            Ok(Value::Array(items)) => items,
            _ => Vec::new(),
        }
    }

    /// `max(timeout_ms, 100) / 1000.0` — every executor's timeout.
    pub fn timeout_secs(&self) -> f64 {
        self.timeout_ms.max(100) as f64 / 1000.0
    }

    pub fn timeout_duration(&self) -> std::time::Duration {
        std::time::Duration::from_millis(self.timeout_ms.max(100) as u64)
    }

    pub fn is_due(&self, now: DateTime<Utc>) -> bool {
        // `cloud_monitor_is_due`: active, agent-unassigned, interval elapsed.
        if !self.is_active || self.probe_agent_id.is_some() {
            return false;
        }
        match self.last_checked_at {
            None => true,
            Some(last) => last <= now - Duration::seconds(self.interval_seconds as i64),
        }
    }
}

/// One probed region, before persistence. Mirrors the worker's
/// `CheckResult` fields the executors fill; `incidents` persists it.
#[derive(Debug, Clone)]
pub struct CheckOutcome {
    pub status: &'static str,
    pub latency_ms: Option<i32>,
    pub status_code: Option<i32>,
    pub error_message: Option<String>,
    pub assertion_error: Option<String>,
    pub ssl_expiry_days: Option<i32>,
}

impl CheckOutcome {
    pub fn down(latency_ms: Option<i32>, error: impl Into<String>) -> Self {
        CheckOutcome {
            status: "down",
            latency_ms,
            status_code: None,
            error_message: Some(error.into()),
            assertion_error: None,
            ssl_expiry_days: None,
        }
    }
}

/// One event emitted on check processing: `(event_name, payload)`.
#[derive(Debug, Clone)]
pub struct CheckEvent {
    pub name: &'static str,
    pub payload: Value,
}

/// Events produced while processing a single monitor cycle. Port of
/// Python's `CheckEvents` dataclass: `webhook_events` are delivered to
/// org webhooks; `live_events` are published to the org's realtime
/// Redis channel (`org:{org_id}:events`).
#[derive(Debug, Clone, Default)]
pub struct CheckEvents {
    pub webhook_events: Vec<CheckEvent>,
    pub live_events: Vec<CheckEvent>,
}

pub fn elapsed_ms(started: Instant) -> i32 {
    i32::try_from(started.elapsed().as_millis()).unwrap_or(i32::MAX)
}

/// Degraded-vs-up decision shared by tcp/dns/grpc/udp/http executors:
/// past `degraded_threshold_ms` an otherwise-passing check degrades.
pub fn status_for_latency(monitor: &WorkerMonitor, latency_ms: i32) -> &'static str {
    if let Some(threshold) = monitor.degraded_threshold_ms {
        if latency_ms > threshold {
            return "degraded";
        }
    }
    "up"
}

/// Browser-service connection settings passed to the browser executor.
#[derive(Debug, Clone)]
pub struct BrowserSettings {
    pub service_url: String,
    pub internal_token: String,
}

impl BrowserSettings {
    pub fn from_config(config: &crate::config::Config) -> Self {
        BrowserSettings {
            service_url: config.browser_service_url.clone(),
            internal_token: config.browser_internal_token.clone(),
        }
    }
}

/// One check against a monitor; never raises. Dispatches on
/// `monitor_type` exactly like `worker.execute_check`.
pub async fn execute_check(
    ssrf: &SsrfConfig,
    monitor: &WorkerMonitor,
    browser: &BrowserSettings,
) -> CheckOutcome {
    match monitor.monitor_type.as_str() {
        "tcp" => tcp::check(ssrf, monitor).await,
        "dns" => dns::check(ssrf, monitor).await,
        "grpc" => grpc::check(ssrf, monitor).await,
        "udp" => udp::check(ssrf, monitor).await,
        "browser" => browser::check(monitor, browser).await,
        _ => http::check(ssrf, monitor).await,
    }
}

/// One check per configured region, sharing one `checked_at` stamp so
/// the consecutive-failure counter can group rows back into cycles.
/// Regions probe concurrently; the caller (`loop_`'s `process_monitor`)
/// holds the cycle semaphore for the whole monitor, exactly like
/// Python's `_process_monitor` wrapping `run_monitor_checks`.
pub async fn run_monitor_checks(
    ssrf: &SsrfConfig,
    monitor: &WorkerMonitor,
    browser: &BrowserSettings,
) -> Vec<(String, CheckOutcome, DateTime<Utc>)> {
    let regions = monitor.regions();
    let cycle_time = Utc::now();
    let mut handles = Vec::with_capacity(regions.len());
    for _ in &regions {
        let ssrf = ssrf.clone();
        let monitor = monitor.clone();
        let browser = browser.clone();
        handles.push(tokio::spawn(async move {
            execute_check(&ssrf, &monitor, &browser).await
        }));
    }
    let mut results = Vec::with_capacity(regions.len());
    for (region, handle) in regions.into_iter().zip(handles) {
        let outcome = handle
            .await
            .unwrap_or_else(|_| CheckOutcome::down(None, "check task failed"));
        results.push((region, outcome, cycle_time));
    }
    results
}

/// Worst-status ordering used to collapse per-region results (V4.3):
/// up 0, degraded 1, down 2; ties resolve to the first region.
pub fn status_rank(status: &str) -> i32 {
    match status {
        "degraded" => 1,
        "down" => 2,
        _ => 0,
    }
}

/// Collapse one cycle's per-region results into a single
/// representative: worst status wins, latency is the max, SSL days the
/// min, status/error details come from the worst region. Port of
/// `_aggregate_results`.
pub fn aggregate_results(results: &[(String, &CheckOutcome, DateTime<Utc>)]) -> CheckOutcome {
    let mut worst: Option<&CheckOutcome> = None;
    let mut worst_rank = -1;
    let mut max_latency: Option<i32> = None;
    let mut min_ssl: Option<i32> = None;
    let mut latest: Option<DateTime<Utc>> = None;
    for (_, outcome, checked_at) in results {
        let rank = status_rank(outcome.status);
        if rank > worst_rank {
            worst_rank = rank;
            worst = Some(*outcome);
        }
        if let Some(latency) = outcome.latency_ms {
            max_latency = Some(max_latency.map_or(latency, |current| current.max(latency)));
        }
        if let Some(days) = outcome.ssl_expiry_days {
            min_ssl = Some(min_ssl.map_or(days, |current| current.min(days)));
        }
        if latest.is_none_or(|current| *checked_at > current) {
            latest = Some(*checked_at);
        }
    }
    let worst = worst.expect("aggregate called with at least one result");
    CheckOutcome {
        status: worst.status,
        latency_ms: max_latency,
        status_code: worst.status_code,
        error_message: worst.error_message.clone(),
        assertion_error: worst.assertion_error.clone(),
        ssl_expiry_days: min_ssl,
    }
}

pub fn monitor_payload(monitor: &WorkerMonitor) -> Value {
    json!({
        "id": monitor.id,
        "name": monitor.name,
        "url": monitor.url,
        "method": monitor.method,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn monitor(regions_json: Option<&str>) -> WorkerMonitor {
        WorkerMonitor {
            id: 1,
            org_id: 1,
            name: "m".into(),
            url: "https://example.com".into(),
            method: "GET".into(),
            interval_seconds: 60,
            timeout_ms: 1000,
            expected_status: 200,
            keyword: None,
            request_headers_json: None,
            request_body: None,
            json_path_assertion: None,
            degraded_threshold_ms: None,
            monitor_type: "http".into(),
            dns_record_type: "A".into(),
            dns_expected_value: None,
            grpc_method: None,
            grpc_use_tls: Some(false),
            udp_payload: None,
            udp_expected_response: None,
            browser_steps_json: None,
            ssl_expiry_warn_days: Some(14),
            probe_agent_id: None,
            regions_json: regions_json.map(str::to_string),
            failure_threshold: Some(1),
            is_active: true,
            last_status: None,
            last_latency_ms: None,
            last_checked_at: None,
            claim_token: None,
            claim_worker_id: None,
            claim_expires_at: None,
        }
    }

    #[test]
    fn regions_fallbacks() {
        assert_eq!(monitor(None).regions(), vec!["us-east"]);
        assert_eq!(monitor(Some("")).regions(), vec!["us-east"]);
        assert_eq!(monitor(Some("not json")).regions(), vec!["us-east"]);
        assert_eq!(monitor(Some("[]")).regions(), vec!["us-east"]);
        assert_eq!(monitor(Some("{}")).regions(), vec!["us-east"]);
        assert_eq!(
            monitor(Some(r#"["eu-west","ap-south"]"#)).regions(),
            vec!["eu-west", "ap-south"]
        );
    }

    #[test]
    fn due_predicate() {
        let now = Utc::now();
        let mut m = monitor(None);
        assert!(m.is_due(now));
        m.last_checked_at = Some(now - Duration::seconds(61));
        assert!(m.is_due(now));
        m.last_checked_at = Some(now - Duration::seconds(59));
        assert!(!m.is_due(now));
        m.probe_agent_id = Some(7);
        m.last_checked_at = None;
        assert!(!m.is_due(now));
        m.probe_agent_id = None;
        m.is_active = false;
        assert!(!m.is_due(now));
    }

    #[test]
    fn aggregate_picks_worst_region_and_extremes() {
        let now = Utc::now();
        let up = CheckOutcome {
            status: "up",
            latency_ms: Some(10),
            status_code: Some(200),
            error_message: None,
            assertion_error: None,
            ssl_expiry_days: Some(30),
        };
        let down = CheckOutcome {
            status: "down",
            latency_ms: Some(42),
            status_code: Some(500),
            error_message: Some("boom".into()),
            assertion_error: None,
            ssl_expiry_days: Some(3),
        };
        let agg = aggregate_results(&[
            ("us-east".to_string(), &up, now),
            ("eu-west".to_string(), &down, now),
        ]);
        assert_eq!(agg.status, "down");
        assert_eq!(agg.latency_ms, Some(42));
        assert_eq!(agg.status_code, Some(500));
        assert_eq!(agg.ssl_expiry_days, Some(3));
        assert_eq!(agg.error_message.as_deref(), Some("boom"));
    }
}
