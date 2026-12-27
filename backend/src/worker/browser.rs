//! Browser check executor. Port of `backend/app/worker.py`
//! `_browser_check`: delegate a multi-step browser run to the internal
//! Python/Playwright browser service over HTTP; the service persists
//! its own `BrowserRun` row, this only maps its outcome onto a
//! [`CheckOutcome`] for the unchanged incident pipeline.
//!
//! Any transport failure or non-200 from the service (including the
//! busy 503) degrades to `down` / "Browser check unavailable" —
//! internal details must not leak into monitor-visible errors. The
//! service's status is taken verbatim (no degraded-threshold
//! re-evaluation), matching Python.

use std::time::{Duration, Instant};

use serde_json::{json, Value};

use super::{elapsed_ms, BrowserSettings, CheckOutcome, WorkerMonitor};

/// POST `{service_url}/v1/runs` for one browser monitor; never raises.
pub async fn check(monitor: &WorkerMonitor, browser: &BrowserSettings) -> CheckOutcome {
    let started = Instant::now();
    // `timeout_ms / 1000.0 + 10` — the request budget covers the
    // service-side run plus a 10s transport grace.
    let timeout = Duration::from_secs_f64(monitor.timeout_ms.max(100) as f64 / 1000.0 + 10.0);
    let url = format!("{}/v1/runs", browser.service_url.trim_end_matches('/'));
    let payload = json!({
        "monitor_id": monitor.id,
        "org_id": monitor.org_id,
        "url": monitor.url,
        "steps": monitor.browser_steps(),
        "timeout_ms": monitor.timeout_ms,
        "degraded_threshold_ms": monitor.degraded_threshold_ms,
    });
    let outcome = run_once(&url, &browser.internal_token, &payload, timeout).await;
    match outcome {
        Ok(outcome) => outcome,
        Err(()) => CheckOutcome::down(Some(elapsed_ms(started)), "Browser check unavailable"),
    }
}

async fn run_once(
    url: &str,
    internal_token: &str,
    payload: &Value,
    timeout: Duration,
) -> Result<CheckOutcome, ()> {
    let started = Instant::now();
    let client = reqwest::Client::builder()
        .timeout(timeout)
        .build()
        .map_err(|_| ())?;
    let response = client
        .post(url)
        .header("X-Browser-Internal-Token", internal_token)
        .header(reqwest::header::CONTENT_TYPE, "application/json")
        .body(serde_json::to_string(payload).unwrap_or_default())
        .send()
        .await
        .map_err(|_| ())?;
    if response.status() != reqwest::StatusCode::OK {
        return Err(());
    }
    let text = response.text().await.map_err(|_| ())?;
    let body: Value = serde_json::from_str(&text).map_err(|_| ())?;
    let status: &'static str = match body.get("status").and_then(Value::as_str) {
        Some("up") => "up",
        Some("down") => "down",
        Some("degraded") => "degraded",
        _ => return Err(()),
    };
    let latency_ms = body
        .get("latency_ms")
        .and_then(Value::as_i64)
        .filter(|latency| *latency >= 0)
        .and_then(|latency| i32::try_from(latency).ok())
        .unwrap_or_else(|| elapsed_ms(started));
    Ok(CheckOutcome {
        status,
        latency_ms: Some(latency_ms),
        status_code: body
            .get("status_code")
            .and_then(Value::as_i64)
            .and_then(|code| i32::try_from(code).ok()),
        error_message: body
            .get("error_message")
            .and_then(Value::as_str)
            .map(str::to_string),
        assertion_error: body
            .get("assertion_error")
            .and_then(Value::as_str)
            .map(str::to_string),
        ssl_expiry_days: None,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::worker::WorkerMonitor;

    fn monitor(steps: Option<&str>) -> WorkerMonitor {
        WorkerMonitor {
            id: 7,
            org_id: 3,
            name: "checkout".into(),
            url: "https://example.com/checkout".into(),
            method: "GET".into(),
            interval_seconds: 60,
            timeout_ms: 5000,
            expected_status: 200,
            keyword: None,
            request_headers_json: None,
            request_body: None,
            json_path_assertion: None,
            degraded_threshold_ms: Some(3000),
            monitor_type: "browser".into(),
            dns_record_type: "A".into(),
            dns_expected_value: None,
            grpc_method: None,
            grpc_use_tls: Some(false),
            udp_payload: None,
            udp_expected_response: None,
            browser_steps_json: steps.map(str::to_string),
            ssl_expiry_warn_days: Some(14),
            probe_agent_id: None,
            regions_json: None,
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
    fn browser_steps_parse_parity() {
        assert_eq!(monitor(None).browser_steps(), Vec::<Value>::new());
        assert_eq!(monitor(Some("")).browser_steps(), Vec::<Value>::new());
        assert_eq!(
            monitor(Some("not json")).browser_steps(),
            Vec::<Value>::new()
        );
        assert_eq!(monitor(Some("{}")).browser_steps(), Vec::<Value>::new());
        assert_eq!(
            monitor(Some(r##"[{"action":"click","selector":"#buy"}]"##)).browser_steps(),
            vec![json!({"action": "click", "selector": "#buy"})]
        );
    }
}
