//! gRPC unary-unary check. Port of `backend/app/worker.py` `_grpc_check`:
//! dial the SSRF-validated IP (preserving the tenant hostname as
//! `:authority` and SNI), send one empty request frame, and map the
//! `grpc-status` trailers onto the Python outcome strings. Hand-rolled
//! on `h2` rather than tonic so authority and SNI can be pinned
//! independently of the dial address. Never raises.

use std::net::{IpAddr, SocketAddr};
use std::sync::Arc;
use std::time::Instant;

use bytes::Bytes;
use http::{HeaderMap, Request};
use tokio::io::{AsyncRead, AsyncWrite};
use tokio::net::TcpStream;

use crate::core::ssrf::{validated_tcp_ip, SsrfConfig};

use super::http::tls_client_config;
use super::udp::parse_host_port;
use super::{elapsed_ms, status_for_latency, CheckOutcome, WorkerMonitor};

fn status_name(code: i32) -> &'static str {
    match code {
        1 => "CANCELLED",
        2 => "UNKNOWN",
        3 => "INVALID_ARGUMENT",
        4 => "DEADLINE_EXCEEDED",
        5 => "NOT_FOUND",
        6 => "ALREADY_EXISTS",
        7 => "PERMISSION_DENIED",
        8 => "RESOURCE_EXHAUSTED",
        9 => "FAILED_PRECONDITION",
        10 => "ABORTED",
        11 => "OUT_OF_RANGE",
        12 => "UNIMPLEMENTED",
        13 => "INTERNAL",
        14 => "UNAVAILABLE",
        15 => "DATA_LOSS",
        16 => "UNAUTHENTICATED",
        _ => "UNKNOWN",
    }
}

/// gRPC percent-decode for `grpc-message` trailers.
fn percent_decode(input: &str) -> String {
    let bytes = input.as_bytes();
    let mut out = Vec::with_capacity(bytes.len());
    let mut index = 0;
    while index < bytes.len() {
        let decoded = if bytes[index] == b'%' && index + 2 < bytes.len() {
            let high = (bytes[index + 1] as char).to_digit(16);
            let low = (bytes[index + 2] as char).to_digit(16);
            match (high, low) {
                (Some(high), Some(low)) => Some((high << 4 | low) as u8),
                _ => None,
            }
        } else {
            None
        };
        match decoded {
            Some(byte) => {
                out.push(byte);
                index += 3;
            }
            None => {
                out.push(bytes[index]);
                index += 1;
            }
        }
    }
    String::from_utf8_lossy(&out).into_owned()
}

fn authority_for(host: &str) -> String {
    if matches!(host.parse::<IpAddr>(), Ok(ip) if ip.is_ipv6()) {
        format!("[{host}]")
    } else {
        host.to_string()
    }
}

fn extract_grpc_status(headers: &HeaderMap) -> Option<(i32, String)> {
    let status = headers
        .get("grpc-status")?
        .to_str()
        .ok()?
        .trim()
        .parse::<i32>()
        .ok()?;
    let details = headers
        .get("grpc-message")
        .and_then(|value| value.to_str().ok())
        .map(percent_decode)
        .unwrap_or_default();
    Some((status, details))
}

enum GrpcCall {
    /// Server answered with grpc-status 0 (HTTP 200 expected).
    Ok,
    /// Server answered with a non-zero grpc-status, or a non-200 HTTP
    /// status carrying no grpc-status (Python maps that to UNKNOWN/2).
    Rpc { status_code: i32, details: String },
    /// Transport / protocol failure.
    Failed(String),
}

async fn grpc_round_trip<S>(io: S, method: &str, scheme: &str, authority: &str) -> GrpcCall
where
    S: AsyncRead + AsyncWrite + Send + Unpin + 'static,
{
    let (mut send_request, connection) = match h2::client::handshake(io).await {
        Ok(pair) => pair,
        Err(err) => return GrpcCall::Failed(format!("h2 handshake failed: {err}")),
    };
    tokio::spawn(async move {
        let _ = connection.await;
    });
    let uri = format!("{scheme}://{authority}/{method}");
    let Ok(request) = Request::builder()
        .method("POST")
        .uri(&uri)
        .header("content-type", "application/grpc")
        .header("te", "trailers")
        .header("user-agent", "pulsegrid-rust-worker/0.0.0")
        .body(())
    else {
        return GrpcCall::Failed("could not build gRPC request".to_string());
    };
    // h2 derives the `:authority` pseudo-header from the request URI
    // itself; inserting it manually panics in the `http` crate (`:` is
    // not a valid header-name character).
    let (response_future, mut send_stream) = match send_request.send_request(request, false) {
        Ok(pair) => pair,
        Err(err) => return GrpcCall::Failed(format!("{err}")),
    };
    // One empty gRPC message: compressed flag 0, 4-byte length 0, EOF.
    if let Err(err) = send_stream.send_data(Bytes::from_static(&[0, 0, 0, 0, 0]), true) {
        return GrpcCall::Failed(format!("{err}"));
    }
    let Ok(response) = response_future.await else {
        return GrpcCall::Failed("gRPC response future failed".to_string());
    };
    let (parts, mut recv_stream) = response.into_parts();
    let http_status = parts.status.as_u16();
    if let Some((code, details)) = extract_grpc_status(&parts.headers) {
        if code == 0 {
            return GrpcCall::Ok;
        }
        return GrpcCall::Rpc {
            status_code: code,
            details,
        };
    }
    loop {
        match recv_stream.data().await {
            Some(Ok(data)) => {
                let _ = recv_stream.flow_control().release_capacity(data.len());
            }
            Some(Err(err)) => return GrpcCall::Failed(format!("{err}")),
            None => break,
        }
    }
    let trailer_status = match recv_stream.trailers().await {
        Ok(Some(trailers)) => extract_grpc_status(&trailers),
        Ok(None) => None,
        Err(err) => return GrpcCall::Failed(format!("{err}")),
    };
    if let Some((code, details)) = trailer_status {
        if code == 0 {
            return GrpcCall::Ok;
        }
        return GrpcCall::Rpc {
            status_code: code,
            details,
        };
    }
    if http_status != 200 {
        return GrpcCall::Rpc {
            status_code: 2,
            details: format!("HTTP {http_status}"),
        };
    }
    GrpcCall::Ok
}

/// Python formats the timeout as a float (`10.0s`, `2.5s`).
fn format_timeout(timeout: f64) -> String {
    let text = timeout.to_string();
    if text.contains('.') || text.contains('e') || text.contains('E') {
        text
    } else {
        format!("{text}.0")
    }
}

async fn run_grpc(host: &str, port: u16, pinned_ip: &str, method: &str, use_tls: bool) -> GrpcCall {
    let scheme = if use_tls { "https" } else { "http" };
    let authority = authority_for(host);
    // Build from the parsed address directly: formatting an IPv6
    // address as "{ip}:{port}" (e.g. "::1:50051") fails SocketAddr
    // parsing, so every IPv6 gRPC check would die at dial time.
    let target: std::net::SocketAddr = match pinned_ip.parse::<IpAddr>() {
        Ok(ip) => SocketAddr::new(ip, port),
        Err(err) => {
            return GrpcCall::Failed(format!("SSRFBlocked: invalid pinned address ({err})"))
        }
    };
    let Ok(stream) = TcpStream::connect(target).await else {
        return GrpcCall::Failed(format!("gRPC connect to {pinned_ip}:{port} failed"));
    };
    if use_tls {
        let server_name: rustls::pki_types::ServerName<'static> = match host.parse::<IpAddr>() {
            Ok(IpAddr::V4(v4)) => {
                rustls::pki_types::ServerName::IpAddress(rustls::pki_types::IpAddr::V4(v4.into()))
            }
            Ok(IpAddr::V6(v6)) => {
                rustls::pki_types::ServerName::IpAddress(rustls::pki_types::IpAddr::V6(v6.into()))
            }
            Err(_) => match rustls::pki_types::ServerName::try_from(host.to_string()) {
                Ok(name) => name,
                Err(err) => return GrpcCall::Failed(format!("invalid gRPC SNI: {err}")),
            },
        };
        let connector = tokio_rustls::TlsConnector::from(Arc::new(tls_client_config()));
        match connector.connect(server_name, stream).await {
            Ok(tls_stream) => grpc_round_trip(tls_stream, method, scheme, &authority).await,
            Err(err) => GrpcCall::Failed(format!("gRPC TLS handshake failed: {err}")),
        }
    } else {
        grpc_round_trip(stream, method, scheme, &authority).await
    }
}

pub async fn check(ssrf: &SsrfConfig, monitor: &WorkerMonitor) -> CheckOutcome {
    let started = Instant::now();
    let timeout = monitor.timeout_secs();
    let Some((host, port)) = parse_host_port(&monitor.url) else {
        return CheckOutcome::down(
            None,
            format!("Invalid gRPC target '{}' (expected host:port)", monitor.url),
        );
    };
    let Some(method) = monitor
        .grpc_method
        .as_deref()
        .map(str::trim)
        .filter(|text| !text.is_empty() && text.contains('/'))
    else {
        return CheckOutcome::down(
            None,
            "gRPC monitor has no valid grpc_method (\"Service/Method\") configured".to_string(),
        );
    };
    let method = method.to_string();
    let pinned = match validated_tcp_ip(ssrf, &host, port).await {
        Ok(pinned) => pinned,
        Err(err) => return CheckOutcome::down(None, format!("SSRFBlocked: {err}")),
    };
    let use_tls = monitor.grpc_use_tls.unwrap_or(false);
    let call = tokio::time::timeout(
        std::time::Duration::from_secs_f64(timeout),
        run_grpc(&host, port, &pinned, &method, use_tls),
    )
    .await;
    match call {
        Err(_) => CheckOutcome::down(
            Some(elapsed_ms(started)),
            format!(
                "gRPC call to {method} timed out after {}s",
                format_timeout(timeout)
            ),
        ),
        Ok(GrpcCall::Ok) => {
            let latency_ms = elapsed_ms(started);
            CheckOutcome {
                status: status_for_latency(monitor, latency_ms),
                latency_ms: Some(latency_ms),
                status_code: Some(0),
                error_message: None,
                assertion_error: None,
                ssl_expiry_days: None,
            }
        }
        Ok(GrpcCall::Rpc {
            status_code,
            details,
        }) => CheckOutcome {
            status: "down",
            latency_ms: Some(elapsed_ms(started)),
            status_code: Some(status_code),
            error_message: Some(format!(
                "gRPC {method} returned {}: {details}",
                status_name(status_code)
            )),
            assertion_error: None,
            ssl_expiry_days: None,
        },
        Ok(GrpcCall::Failed(message)) => CheckOutcome::down(Some(elapsed_ms(started)), message),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn status_names_and_authority() {
        assert_eq!(status_name(0), "UNKNOWN");
        assert_eq!(status_name(14), "UNAVAILABLE");
        assert_eq!(status_name(99), "UNKNOWN");
        assert_eq!(authority_for("2001:db8::1"), "[2001:db8::1]");
        assert_eq!(authority_for("example.com"), "example.com");
    }

    #[test]
    fn percent_decoding_and_timeout_format() {
        assert_eq!(percent_decode("hello%20world"), "hello world");
        assert_eq!(percent_decode("bad%zz"), "bad%zz");
        assert_eq!(format_timeout(10.0), "10.0");
        assert_eq!(format_timeout(2.5), "2.5");
    }
}
