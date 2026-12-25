//! TCP connect check. Port of `backend/app/worker.py` `_tcp_check`:
//! `host:port` target, connect-time SSRF pinning via
//! `validated_tcp_ip`, up on connect, down with the error otherwise.
//! Never raises.

use std::net::{IpAddr, SocketAddr};
use std::time::Instant;

use crate::core::ssrf::{validated_tcp_ip, SsrfConfig};

use super::{elapsed_ms, status_for_latency, CheckOutcome, WorkerMonitor};

/// Split a `host:port` target with `rpartition(':')`, mirroring
/// `_tcp_check`'s inline parse (port must be in `1..=65535`).
fn parse_target(target: &str) -> Option<(String, u16)> {
    let (host, port_str) = target.rsplit_once(':')?;
    if host.is_empty() {
        return None;
    }
    let port: u16 = port_str.parse().ok()?;
    if !(1..=65535).contains(&port) {
        return None;
    }
    Some((host.to_string(), port))
}

pub async fn check(ssrf: &SsrfConfig, monitor: &WorkerMonitor) -> CheckOutcome {
    let started = Instant::now();
    let timeout = monitor.timeout_duration();
    let Some((host, port)) = parse_target(&monitor.url) else {
        return CheckOutcome::down(
            None,
            format!("Invalid TCP target '{}' (expected host:port)", monitor.url),
        );
    };
    let pinned = match validated_tcp_ip(ssrf, &host, port).await {
        Ok(pinned) => pinned,
        Err(err) => return CheckOutcome::down(None, format!("SSRFBlocked: {err}")),
    };
    let Ok(pinned_addr) = pinned.parse::<IpAddr>().map(|ip| SocketAddr::new(ip, port)) else {
        return CheckOutcome::down(None, "SSRFBlocked: invalid pinned address");
    };
    let result = tokio::task::spawn_blocking(move || {
        std::net::TcpStream::connect_timeout(&pinned_addr, timeout).map(|_| ())
    })
    .await;
    match result {
        Ok(Ok(())) => {
            let latency_ms = elapsed_ms(started);
            CheckOutcome {
                status: status_for_latency(monitor, latency_ms),
                latency_ms: Some(latency_ms),
                status_code: None,
                error_message: None,
                assertion_error: None,
                ssl_expiry_days: None,
            }
        }
        Ok(Err(err)) => CheckOutcome::down(Some(elapsed_ms(started)), format!("{err}")),
        Err(_) => CheckOutcome::down(Some(elapsed_ms(started)), "TCP probe task failed"),
    }
}
