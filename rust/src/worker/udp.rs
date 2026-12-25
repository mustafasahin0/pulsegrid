//! UDP one-datagram check. Port of `backend/app/worker.py` `_udp_check`
//! and `_udp_exchange`: send one datagram to the SSRF-validated IP,
//! up when a reply arrives (and contains `udp_expected_response` when
//! set), down on timeout or mismatch. Never raises.

use std::net::{IpAddr, SocketAddr};
use std::time::{Duration, Instant};

use crate::core::ssrf::{validated_tcp_ip, SsrfConfig};

use super::{elapsed_ms, status_for_latency, CheckOutcome, WorkerMonitor};

/// Split a `host:port` target, bracketed IPv6 accepted — the
/// `_parse_host_port` shape shared by gRPC and UDP.
pub(super) fn parse_host_port(target: &str) -> Option<(String, u16)> {
    let raw = target.trim();
    let (host, port_str) = raw.rsplit_once(':')?;
    if host.is_empty() {
        return None;
    }
    let host = if host.starts_with('[') && host.ends_with(']') {
        &host[1..host.len() - 1]
    } else {
        host
    };
    if host.is_empty() || host.chars().any(char::is_whitespace) {
        return None;
    }
    let port: u16 = port_str.parse().ok()?;
    if !(1..=65535).contains(&port) {
        return None;
    }
    Some((host.to_string(), port))
}

/// Send one datagram to `host:port`; return the first reply, or `None`
/// when no datagram arrives within `timeout`. Socket errors propagate
/// as `Err`. Port of `_udp_exchange`.
fn exchange(
    host: &str,
    port: u16,
    payload: &[u8],
    timeout: Duration,
) -> Result<Option<Vec<u8>>, std::io::Error> {
    let Ok(ip) = host.parse::<IpAddr>() else {
        return Err(std::io::Error::other(format!("invalid IP address: {host}")));
    };
    let addr = SocketAddr::new(ip, port);
    // Bind in the destination's address family: a v4 socket cannot
    // send to a validated IPv6 target.
    let bind_addr = if ip.is_ipv6() { "[::]:0" } else { "0.0.0.0:0" };
    let socket = std::net::UdpSocket::bind(bind_addr)?;
    socket.set_read_timeout(Some(timeout))?;
    socket.send_to(payload, addr)?;
    let mut buf = vec![0u8; 65_535];
    match socket.recv_from(&mut buf) {
        Ok((len, _)) => Ok(Some(buf[..len].to_vec())),
        Err(err)
            if err.kind() == std::io::ErrorKind::WouldBlock
                || err.kind() == std::io::ErrorKind::TimedOut =>
        {
            Ok(None)
        }
        Err(err) => Err(err),
    }
}

pub async fn check(ssrf: &SsrfConfig, monitor: &WorkerMonitor) -> CheckOutcome {
    let started = Instant::now();
    let timeout = monitor.timeout_secs();
    let Some((host, port)) = parse_host_port(&monitor.url) else {
        return CheckOutcome::down(
            None,
            format!("Invalid UDP target '{}' (expected host:port)", monitor.url),
        );
    };
    let pinned = match validated_tcp_ip(ssrf, &host, port).await {
        Ok(pinned) => pinned,
        Err(err) => return CheckOutcome::down(None, format!("SSRFBlocked: {err}")),
    };
    let payload = monitor.udp_payload.clone().unwrap_or_default();
    let response = tokio::task::spawn_blocking(move || {
        exchange(
            &pinned,
            port,
            payload.as_bytes(),
            Duration::from_secs_f64(timeout),
        )
    })
    .await;
    let response = match response {
        Ok(Ok(response)) => response,
        Ok(Err(err)) => {
            return CheckOutcome::down(Some(elapsed_ms(started)), format!("{err}"));
        }
        Err(_) => {
            return CheckOutcome::down(Some(elapsed_ms(started)), "UDP probe task failed");
        }
    };
    let latency_ms = elapsed_ms(started);
    if response.is_none() {
        return CheckOutcome::down(
            Some(latency_ms),
            format!("UDP check timed out after {timeout}s (no reply datagram)"),
        );
    }
    let expected = monitor
        .udp_expected_response
        .as_deref()
        .unwrap_or("")
        .trim();
    if !expected.is_empty() {
        let reply = String::from_utf8_lossy(response.as_deref().unwrap_or_default());
        if !reply.contains(expected) {
            // Name the expected value only — never the reply or payload,
            // which may carry credentials.
            let mismatch = format!("UDP response did not contain expected value '{expected}'");
            return CheckOutcome {
                status: "down",
                latency_ms: Some(latency_ms),
                status_code: None,
                error_message: Some(mismatch.clone()),
                assertion_error: Some(mismatch),
                ssl_expiry_days: None,
            };
        }
    }
    CheckOutcome {
        status: status_for_latency(monitor, latency_ms),
        latency_ms: Some(latency_ms),
        status_code: None,
        error_message: None,
        assertion_error: None,
        ssl_expiry_days: None,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parse_host_port_shapes() {
        assert_eq!(
            parse_host_port("example.com:53"),
            Some(("example.com".to_string(), 53))
        );
        assert_eq!(
            parse_host_port("[2001:db8::1]:50051"),
            Some(("2001:db8::1".to_string(), 50051))
        );
        assert_eq!(parse_host_port("no-port"), None);
        assert_eq!(parse_host_port(":53"), None);
        assert_eq!(parse_host_port("host:0"), None);
        assert_eq!(parse_host_port("host:70000"), None);
        assert_eq!(parse_host_port("ho st:53"), None);
    }
}
