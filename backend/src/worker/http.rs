//! HTTP(S) check executor. Port of `backend/app/worker.py` `_http_check`
//! and `_ssrf_guarded_request`: per-hop SSRF pinning via
//! `pin_http_url` (dial the validated IP, preserve Host/SNI), manual
//! redirect handling with credential stripping on cross-host /
//! https→http hops, a bounded 1 MiB body read, status / keyword /
//! JSON-path assertions, degraded thresholds, and a best-effort TLS
//! certificate expiry probe for https targets. Never raises.

use std::collections::BTreeMap;
use std::net::{IpAddr, SocketAddr, TcpStream};
use std::sync::Arc;
use std::time::{Duration, Instant};

use chrono::{DateTime, Utc};
use reqwest::header::{HeaderName, HeaderValue};
use serde_json::Value;
use url::Url;

use x509_parser::nom::Parser as _;

use crate::core::redact::redact_headers;
use crate::core::ssrf::{pin_http_url, validated_tcp_ip, SsrfConfig};

use super::{elapsed_ms, status_for_latency, CheckOutcome, WorkerMonitor};

const MAX_HTTP_BODY_BYTES: usize = 1 << 20; // 1 MiB, mirrors worker MAX_HTTP_BODY_BYTES
const MAX_REDIRECTS: usize = 10;
const REDIRECT_STATUSES: [u16; 5] = [301, 302, 303, 307, 308];
const SENSITIVE_REDIRECT_HEADERS: [&str; 4] = [
    "authorization",
    "cookie",
    "proxy-authorization",
    "x-api-key",
];

/// Parse `request_headers_json` into a header list; empty on any
/// unusable shape. Port of `_parse_custom_headers` (defensive: a
/// hand-edited DB row can never crash a check).
pub fn parse_custom_headers(raw: Option<&str>) -> Vec<(String, String)> {
    let Some(raw) = raw.filter(|text| !text.is_empty()) else {
        return Vec::new();
    };
    let Ok(Value::Object(map)) = serde_json::from_str::<Value>(raw) else {
        return Vec::new();
    };
    map.into_iter()
        .map(|(key, value)| match value {
            Value::String(text) => (key, text),
            Value::Null => (key, String::new()),
            other => (key, other.to_string()),
        })
        .collect()
}

/// Mirror of `worker.evaluate_json_assertion`: dot-notation
/// `path=value` against a JSON body. Returns `Some(error)` on failure,
/// `None` when the assertion passes.
pub fn evaluate_json_assertion(body: &str, assertion: &str) -> Option<String> {
    if !assertion.contains('=') {
        return Some(format!(
            "Invalid assertion '{assertion}' (expected path=value, e.g. status=ok or data.healthy=true)"
        ));
    }
    let (path, expected) = assertion.split_once('=').unwrap();
    let path = path.trim();
    let expected = expected.trim();
    if path.is_empty() {
        return Some(format!("Invalid assertion '{assertion}' (empty path)"));
    }
    let mut current = match serde_json::from_str::<Value>(body) {
        Ok(data) => data,
        Err(_) => {
            return Some(format!(
                "Assertion '{assertion}' failed: response body is not valid JSON"
            ));
        }
    };
    for segment in path.split('.') {
        let next = match &current {
            Value::Object(map) => map.get(segment).cloned(),
            Value::Array(items) => segment
                .parse::<usize>()
                .ok()
                .and_then(|index| items.get(index).cloned()),
            _ => None,
        };
        match next {
            Some(value) => current = value,
            None => {
                return Some(format!(
                    "Assertion '{assertion}' failed: path '{path}' not found in response"
                ));
            }
        }
    }
    let actual_str = match current {
        Value::Bool(true) => "true".to_string(),
        Value::Bool(false) => "false".to_string(),
        Value::Object(_) | Value::Array(_) => current.to_string(),
        Value::String(text) => text,
        Value::Null => "null".to_string(),
        other => other.to_string(),
    };
    if actual_str != expected {
        return Some(format!(
            "Assertion '{assertion}' failed: got '{actual_str}'"
        ));
    }
    None
}

fn header_name(name: &str) -> Option<HeaderName> {
    HeaderName::from_bytes(name.as_bytes()).ok()
}

fn header_value(value: &str) -> Option<HeaderValue> {
    HeaderValue::from_str(value).ok()
}

/// `(host, port)` for an https URL, else `None`. Port of `_https_target`.
fn https_target(url: &str) -> Option<(String, u16)> {
    let parsed = Url::parse(url).ok()?;
    if parsed.scheme() != "https" {
        return None;
    }
    let host = parsed.host_str()?.to_string();
    Some((host, parsed.port_or_known_default()?))
}

enum BodyOutcome {
    Body(String),
    TooLarge,
    ReadTimeout,
    ReadError(String),
}

async fn read_bounded_body(
    response: &mut reqwest::Response,
    started: Instant,
    timeout: Duration,
) -> BodyOutcome {
    let mut buf: Vec<u8> = Vec::new();
    loop {
        if started.elapsed() > timeout {
            return BodyOutcome::ReadTimeout;
        }
        match response.chunk().await {
            Ok(Some(chunk)) => {
                if buf.len() + chunk.len() > MAX_HTTP_BODY_BYTES {
                    return BodyOutcome::TooLarge;
                }
                buf.extend_from_slice(&chunk);
            }
            Ok(None) => return BodyOutcome::Body(String::from_utf8_lossy(&buf).into_owned()),
            Err(err) => return BodyOutcome::ReadError(format!("RequestError: {err}")),
        }
    }
}

async fn evaluate_final(
    monitor: &WorkerMonitor,
    started: Instant,
    timeout: Duration,
    response: &mut reqwest::Response,
    status_code: i32,
) -> CheckOutcome {
    let body_text = match read_bounded_body(response, started, timeout).await {
        BodyOutcome::Body(text) => text,
        BodyOutcome::TooLarge => {
            return CheckOutcome {
                status: "down",
                latency_ms: Some(elapsed_ms(started)),
                status_code: Some(status_code),
                error_message: Some(format!(
                    "BodyTooLargeError: response body exceeded the {MAX_HTTP_BODY_BYTES}-byte cap"
                )),
                assertion_error: None,
                ssl_expiry_days: None,
            };
        }
        BodyOutcome::ReadTimeout => {
            return CheckOutcome {
                status: "down",
                latency_ms: Some(elapsed_ms(started)),
                status_code: Some(status_code),
                error_message: Some(format!(
                    "BodyReadTimeoutError: response body read exceeded the {}s deadline",
                    timeout.as_millis() as f64 / 1000.0
                )),
                assertion_error: None,
                ssl_expiry_days: None,
            };
        }
        BodyOutcome::ReadError(message) => {
            return CheckOutcome {
                status: "down",
                latency_ms: Some(elapsed_ms(started)),
                status_code: Some(status_code),
                error_message: Some(message),
                assertion_error: None,
                ssl_expiry_days: None,
            };
        }
    };
    let latency_ms = elapsed_ms(started);
    let mut ok = status_code == monitor.expected_status;
    let mut error: Option<String> = None;
    let mut assertion_error: Option<String> = None;
    if !ok {
        error = Some(format!(
            "Expected status {}, got {status_code}",
            monitor.expected_status
        ));
    } else if let Some(keyword) = &monitor.keyword {
        if !keyword.is_empty() && !body_text.contains(keyword.as_str()) {
            ok = false;
            error = Some(format!("Keyword '{keyword}' not found in response body"));
        }
    } else if let Some(assertion) = &monitor.json_path_assertion {
        if let Some(text) = evaluate_json_assertion(&body_text, assertion) {
            ok = false;
            assertion_error = Some(text.clone());
            error = Some(text);
        }
    }
    CheckOutcome {
        status: if ok {
            status_for_latency(monitor, latency_ms)
        } else {
            "down"
        },
        latency_ms: Some(latency_ms),
        status_code: Some(status_code),
        error_message: error,
        assertion_error,
        ssl_expiry_days: None,
    }
}

/// The pinned-redirect request loop of `_ssrf_guarded_request`, plus
/// `_http_check`'s evaluation. Returns the outcome and whether any hop
/// was SSRF-blocked (the TLS probe must then be skipped).
async fn http_check(ssrf: &SsrfConfig, monitor: &WorkerMonitor) -> (CheckOutcome, bool) {
    let started = Instant::now();
    let timeout = monitor.timeout_duration();
    let mut current_headers = parse_custom_headers(monitor.request_headers_json.as_deref());
    if !current_headers.is_empty() {
        let header_map: BTreeMap<String, String> = current_headers.iter().cloned().collect();
        tracing::debug!(
            monitor_id = monitor.id,
            headers = ?redact_headers(Some(&header_map)),
            "monitor request headers"
        );
    }
    let mut current_url = monitor.url.clone();
    let mut current_method = monitor.method.clone();
    let mut current_content: Option<String> = monitor.request_body.clone();

    for hop in 0..=MAX_REDIRECTS {
        let (pinned_url, host_header, _sni) = match pin_http_url(ssrf, &current_url).await {
            Ok(pinned) => pinned,
            Err(err) => {
                return (
                    CheckOutcome::down(Some(elapsed_ms(started)), format!("SSRFBlocked: {err}")),
                    true,
                );
            }
        };
        let mut builder = reqwest::Client::builder()
            .timeout(timeout)
            .no_proxy()
            .redirect(reqwest::redirect::Policy::none());
        if host_header.is_some() {
            let Ok(parsed_pinned) = Url::parse(&pinned_url) else {
                return (
                    CheckOutcome::down(
                        Some(elapsed_ms(started)),
                        "SSRFBlocked: invalid pinned URL",
                    ),
                    false,
                );
            };
            let Some(pinned_ip) = parsed_pinned
                .host_str()
                .and_then(|text| text.parse::<IpAddr>().ok())
            else {
                return (
                    CheckOutcome::down(
                        Some(elapsed_ms(started)),
                        "SSRFBlocked: pinned target is not an IP address",
                    ),
                    false,
                );
            };
            let Ok(parsed_current) = Url::parse(&current_url) else {
                return (
                    CheckOutcome::down(
                        Some(elapsed_ms(started)),
                        "SSRFBlocked: invalid monitor URL",
                    ),
                    false,
                );
            };
            let (Some(domain), Some(port)) = (
                parsed_current.host_str(),
                parsed_current.port_or_known_default(),
            ) else {
                return (
                    CheckOutcome::down(
                        Some(elapsed_ms(started)),
                        "SSRFBlocked: monitor URL has no host",
                    ),
                    false,
                );
            };
            builder = builder.resolve(domain, SocketAddr::new(pinned_ip, port));
        }
        let client = match builder.build() {
            Ok(client) => client,
            Err(err) => {
                return (
                    CheckOutcome::down(None, format!("HTTP client error: {err}")),
                    false,
                );
            }
        };
        let mut request = client.request(
            reqwest::Method::from_bytes(current_method.as_bytes()).unwrap_or(reqwest::Method::GET),
            &current_url,
        );
        for (key, value) in &current_headers {
            if let (Some(name), Some(val)) = (header_name(key), header_value(value)) {
                request = request.header(name, val);
            }
        }
        if let Some(body) = &current_content {
            request = request.body(body.clone());
        }
        let mut response = match request.send().await {
            Ok(response) => response,
            Err(err) => {
                return (
                    CheckOutcome::down(Some(elapsed_ms(started)), format!("RequestError: {err}")),
                    false,
                );
            }
        };
        let status_code = response.status().as_u16() as i32;
        let location = response
            .headers()
            .get("location")
            .and_then(|value| value.to_str().ok())
            .map(str::to_string);
        if REDIRECT_STATUSES.contains(&(status_code as u16)) && hop < MAX_REDIRECTS {
            if let Some(next_location) = location {
                let next_url = match Url::parse(&current_url)
                    .ok()
                    .and_then(|base| base.join(&next_location).ok())
                {
                    Some(next) => next.to_string(),
                    None => {
                        return (
                            CheckOutcome {
                                status: "down",
                                latency_ms: Some(elapsed_ms(started)),
                                status_code: Some(status_code),
                                error_message: Some(format!(
                                    "Redirect target '{next_location}' is not a valid URL"
                                )),
                                assertion_error: None,
                                ssl_expiry_days: None,
                            },
                            false,
                        );
                    }
                };
                let upper = current_method.to_ascii_uppercase();
                if (status_code as u16 == 303 && upper != "HEAD")
                    || ((status_code as u16 == 301 || status_code as u16 == 302) && upper == "POST")
                {
                    current_method = "GET".to_string();
                    current_content = None;
                    current_headers.retain(|(key, _)| {
                        !matches!(
                            key.to_ascii_lowercase().as_str(),
                            "content-length" | "content-type"
                        )
                    });
                }
                let (Some(current_parsed), Some(next_parsed)) =
                    (Url::parse(&current_url).ok(), Url::parse(&next_url).ok())
                else {
                    return (
                        CheckOutcome::down(Some(elapsed_ms(started)), "Invalid redirect target"),
                        false,
                    );
                };
                let cross_host = !current_parsed
                    .host_str()
                    .unwrap_or_default()
                    .eq_ignore_ascii_case(next_parsed.host_str().unwrap_or_default());
                let downgrade =
                    current_parsed.scheme() == "https" && next_parsed.scheme() == "http";
                if cross_host || downgrade {
                    current_headers.retain(|(key, _)| {
                        !SENSITIVE_REDIRECT_HEADERS.contains(&key.to_ascii_lowercase().as_str())
                    });
                }
                current_url = next_url;
                continue;
            }
        }
        let outcome = evaluate_final(monitor, started, timeout, &mut response, status_code).await;
        return (outcome, false);
    }
    (
        CheckOutcome::down(
            Some(elapsed_ms(started)),
            format!("Exceeded {MAX_REDIRECTS} redirects"),
        ),
        false,
    )
}

// --- TLS certificate expiry probe -------------------------------------------

/// Accept-all certificate verifier: the probe only needs the peer
/// certificate's `notAfter` date, never trust (mirrors Python's
/// `CERT_NONE` context), so self-signed and expired certs still yield
/// a reading.
#[derive(Debug)]
pub(super) struct AcceptAnyServerCertVerifier;

impl rustls::client::danger::ServerCertVerifier for AcceptAnyServerCertVerifier {
    fn verify_server_cert(
        &self,
        _end_entity: &rustls::pki_types::CertificateDer<'_>,
        _intermediates: &[rustls::pki_types::CertificateDer<'_>],
        _server_name: &rustls::pki_types::ServerName<'_>,
        _ocsp_response: &[u8],
        _now: rustls::pki_types::UnixTime,
    ) -> Result<rustls::client::danger::ServerCertVerified, rustls::Error> {
        Ok(rustls::client::danger::ServerCertVerified::assertion())
    }

    fn verify_tls12_signature(
        &self,
        _message: &[u8],
        _cert: &rustls::pki_types::CertificateDer<'_>,
        _dss: &rustls::DigitallySignedStruct,
    ) -> Result<rustls::client::danger::HandshakeSignatureValid, rustls::Error> {
        Ok(rustls::client::danger::HandshakeSignatureValid::assertion())
    }

    fn verify_tls13_signature(
        &self,
        _message: &[u8],
        _cert: &rustls::pki_types::CertificateDer<'_>,
        _dss: &rustls::DigitallySignedStruct,
    ) -> Result<rustls::client::danger::HandshakeSignatureValid, rustls::Error> {
        Ok(rustls::client::danger::HandshakeSignatureValid::assertion())
    }

    fn supported_verify_schemes(&self) -> Vec<rustls::SignatureScheme> {
        use rustls::SignatureScheme::*;
        vec![
            ECDSA_NISTP256_SHA256,
            ECDSA_NISTP384_SHA384,
            ECDSA_NISTP521_SHA512,
            ED25519,
            RSA_PKCS1_SHA256,
            RSA_PKCS1_SHA384,
            RSA_PKCS1_SHA512,
            RSA_PSS_SHA256,
            RSA_PSS_SHA384,
            RSA_PSS_SHA512,
        ]
    }
}

#[allow(deprecated)] // ring provider matches the reqwest/rustls defaults already in use
pub(super) fn tls_client_config() -> rustls::ClientConfig {
    rustls::ClientConfig::builder_with_provider(Arc::new(rustls::crypto::ring::default_provider()))
        .with_safe_default_protocol_versions()
        .expect("default protocol versions supported by ring provider")
        .dangerous()
        .with_custom_certificate_verifier(Arc::new(AcceptAnyServerCertVerifier))
        .with_no_client_auth()
}

/// Whole days until `not_after`; negative (truncated toward zero)
/// once expired. Port of `ssl_days_remaining`.
fn days_remaining(not_after: DateTime<Utc>) -> i32 {
    ((not_after - Utc::now()).num_seconds() / 86_400) as i32
}

/// Blocking TLS handshake driving a `rustls::ClientConnection` with
/// `complete_io` (the same sync style as the DNS client). Dials the
/// validated `host` IP while presenting `server_hostname` as SNI when
/// the dial target is not itself an IP.
fn tls_probe_blocking(
    host: &str,
    port: u16,
    timeout: f64,
    server_hostname: &str,
) -> Option<DateTime<Utc>> {
    let address: SocketAddr = format!("{host}:{port}").parse().ok()?;
    let mut stream =
        TcpStream::connect_timeout(&address, Duration::from_secs_f64(timeout.max(0.1))).ok()?;
    let budget = Duration::from_secs_f64(timeout.max(0.1));
    stream.set_read_timeout(Some(budget)).ok()?;
    stream.set_write_timeout(Some(budget)).ok()?;
    let server_name: rustls::pki_types::ServerName<'static> = match host.parse::<IpAddr>() {
        Ok(IpAddr::V4(v4)) => {
            rustls::pki_types::ServerName::IpAddress(rustls::pki_types::IpAddr::V4(v4.into()))
        }
        Ok(IpAddr::V6(v6)) => {
            rustls::pki_types::ServerName::IpAddress(rustls::pki_types::IpAddr::V6(v6.into()))
        }
        Err(_) => rustls::pki_types::ServerName::try_from(server_hostname.to_string()).ok()?,
    };
    let mut connection =
        rustls::ClientConnection::new(Arc::new(tls_client_config()), server_name).ok()?;
    connection.complete_io(&mut stream).ok()?;
    let cert = connection.peer_certificates()?.first()?.as_ref().to_vec();
    let parsed = x509_parser::certificate::X509CertificateParser::new()
        .parse(&cert)
        .ok()?
        .1;
    DateTime::from_timestamp(parsed.validity().not_after.timestamp(), 0)
}

/// TLS handshake against `host:port` (dialing a validated IP while
/// presenting `server_hostname` as SNI) and the peer certificate's
/// expiry in days, or `None` on any failure. Port of
/// `tls_cert_expiry_days`. The blocking probe runs in
/// `spawn_blocking` under a tokio timeout, like Python's
/// `asyncio.to_thread` call.
async fn tls_cert_expiry_days(
    host: &str,
    port: u16,
    timeout: f64,
    server_hostname: &str,
) -> Option<i32> {
    let host = host.to_string();
    let server_hostname = server_hostname.to_string();
    let probe = tokio::task::spawn_blocking(move || {
        tls_probe_blocking(&host, port, timeout, &server_hostname)
    });
    tokio::time::timeout(Duration::from_secs_f64(timeout.max(0.1)), probe)
        .await
        .ok()?
        .ok()
        .and_then(|result| result)
        .map(days_remaining)
}

/// Snapshot of a peer certificate's expiry plus its issuer and subject
/// DNs, for the tracked-certificate sweep. Same accept-all handshake as
/// `tls_cert_expiry_days` — expiry observation only, never trust.
pub(super) struct CertSnapshot {
    pub not_after: DateTime<Utc>,
    pub issuer: String,
    pub subject: String,
}

/// Blocking TLS handshake returning the full `CertSnapshot`. Mirrors
/// `tls_probe_blocking` but also renders the issuer and subject DNs.
fn tls_snapshot_blocking(
    host: &str,
    port: u16,
    timeout: f64,
    server_hostname: &str,
) -> Option<CertSnapshot> {
    let address: SocketAddr = format!("{host}:{port}").parse().ok()?;
    let mut stream =
        TcpStream::connect_timeout(&address, Duration::from_secs_f64(timeout.max(0.1))).ok()?;
    let budget = Duration::from_secs_f64(timeout.max(0.1));
    stream.set_read_timeout(Some(budget)).ok()?;
    stream.set_write_timeout(Some(budget)).ok()?;
    let server_name: rustls::pki_types::ServerName<'static> = match host.parse::<IpAddr>() {
        Ok(IpAddr::V4(v4)) => {
            rustls::pki_types::ServerName::IpAddress(rustls::pki_types::IpAddr::V4(v4.into()))
        }
        Ok(IpAddr::V6(v6)) => {
            rustls::pki_types::ServerName::IpAddress(rustls::pki_types::IpAddr::V6(v6.into()))
        }
        Err(_) => rustls::pki_types::ServerName::try_from(server_hostname.to_string()).ok()?,
    };
    let mut connection =
        rustls::ClientConnection::new(Arc::new(tls_client_config()), server_name).ok()?;
    connection.complete_io(&mut stream).ok()?;
    let cert = connection.peer_certificates()?.first()?.as_ref().to_vec();
    let parsed = x509_parser::certificate::X509CertificateParser::new()
        .parse(&cert)
        .ok()?
        .1;
    let not_after = DateTime::from_timestamp(parsed.validity().not_after.timestamp(), 0)?;
    let issuer = parsed.issuer().to_string();
    let subject = parsed.subject().to_string();
    Some(CertSnapshot {
        not_after,
        issuer,
        subject,
    })
}

/// TLS handshake against `host:port` (dialing a validated IP while
/// presenting `server_hostname` as SNI) and a `CertSnapshot`, or
/// `None` on any failure. Runs the blocking probe in `spawn_blocking`
/// under a tokio timeout, like `tls_cert_expiry_days`.
pub(super) async fn tls_cert_snapshot(
    host: &str,
    port: u16,
    timeout: f64,
    server_hostname: &str,
) -> Option<CertSnapshot> {
    let host = host.to_string();
    let server_hostname = server_hostname.to_string();
    let probe = tokio::task::spawn_blocking(move || {
        tls_snapshot_blocking(&host, port, timeout, &server_hostname)
    });
    tokio::time::timeout(Duration::from_secs_f64(timeout.max(0.1)), probe)
        .await
        .ok()?
        .ok()
        .and_then(|result| result)
}

pub async fn check(ssrf: &SsrfConfig, monitor: &WorkerMonitor) -> CheckOutcome {
    let (mut outcome, ssrf_blocked) = http_check(ssrf, monitor).await;
    // TLS expiry probe (https only): best-effort and independent of the
    // request outcome; skipped when SSRF blocked the request, so a
    // rebinding answer cannot re-aim this second connection.
    if let Some((host, port)) = https_target(&monitor.url) {
        if !ssrf_blocked {
            let mut probe_host = host.clone();
            let mut skip_probe = false;
            if !ssrf.allow_private_targets {
                match validated_tcp_ip(ssrf, &host, port).await {
                    Ok(pinned) => probe_host = pinned,
                    Err(_) => skip_probe = true,
                }
            }
            if !skip_probe {
                outcome.ssl_expiry_days =
                    tls_cert_expiry_days(&probe_host, port, monitor.timeout_secs(), &host).await;
            }
        }
    }
    outcome
}

#[cfg(test)]
mod tests {
    use super::*;

    fn monitor_with(assertion: Option<&str>, keyword: Option<&str>) -> WorkerMonitor {
        WorkerMonitor {
            id: 1,
            org_id: 1,
            name: "m".into(),
            url: "https://example.com".into(),
            method: "GET".into(),
            interval_seconds: 60,
            timeout_ms: 1000,
            expected_status: 200,
            keyword: keyword.map(str::to_string),
            request_headers_json: None,
            request_body: None,
            json_path_assertion: assertion.map(str::to_string),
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
    fn json_assertion_paths_and_errors() {
        let body = r#"{"status":"ok","data":{"healthy":true,"items":[{"id":7}]}}"#;
        assert_eq!(evaluate_json_assertion(body, "status=ok"), None);
        assert_eq!(evaluate_json_assertion(body, "data.healthy=true"), None);
        assert_eq!(evaluate_json_assertion(body, "data.items.0.id=7"), None);
        assert_eq!(
            evaluate_json_assertion(body, "data.items.1.id=7").as_deref(),
            Some("Assertion 'data.items.1.id=7' failed: path 'data.items.1.id' not found in response")
        );
        assert_eq!(
            evaluate_json_assertion(body, "status=down").as_deref(),
            Some("Assertion 'status=down' failed: got 'ok'")
        );
        assert_eq!(
            evaluate_json_assertion("not json", "status=ok").as_deref(),
            Some("Assertion 'status=ok' failed: response body is not valid JSON")
        );
        assert_eq!(
            evaluate_json_assertion(body, "status").as_deref(),
            Some("Invalid assertion 'status' (expected path=value, e.g. status=ok or data.healthy=true)")
        );
    }

    #[test]
    fn monitor_helper_builds() {
        let m = monitor_with(Some("status=ok"), None);
        assert_eq!(m.json_path_assertion.as_deref(), Some("status=ok"));
    }

    #[test]
    fn header_parsing_is_defensive() {
        assert!(parse_custom_headers(None).is_empty());
        assert!(parse_custom_headers(Some("")).is_empty());
        assert!(parse_custom_headers(Some("{bad")).is_empty());
        assert!(parse_custom_headers(Some(r#"["a"]"#)).is_empty());
        assert_eq!(
            parse_custom_headers(Some(r#"{"X-Key":123,"X-N":null}"#)),
            vec![
                ("X-Key".to_string(), "123".to_string()),
                ("X-N".to_string(), String::new())
            ]
        );
    }
}
