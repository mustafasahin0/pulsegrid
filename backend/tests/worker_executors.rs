//! Local-fixture tests for the Rust worker check executors.
//!
//! HTTP, TCP, UDP and gRPC are exercised against real loopback
//! listeners with `SsrfConfig::allow_private_targets` enabled.
//! DNS and TLS-expiry live fixtures are covered by unit tests in
//! their modules (DNS uses `/etc/resolv.conf` nameservers; TLS
//! expiry needs a certificate fixture this crate does not ship).

use std::io::{Read, Write};
use std::net::{TcpListener, UdpSocket};
use std::thread;
use std::time::Duration;

use bytes::Bytes;
use futures_util::stream::StreamExt;
use http::{HeaderMap, HeaderValue, Response, StatusCode};
use pulsegrid_rust::core::ssrf::SsrfConfig;
use pulsegrid_rust::worker::{grpc, http as http_exec, tcp, udp, WorkerMonitor};

fn ssrf() -> SsrfConfig {
    SsrfConfig {
        allow_private_targets: true,
        allowed_hosts: Vec::new(),
    }
}

fn monitor(url: &str, monitor_type: &str) -> WorkerMonitor {
    WorkerMonitor {
        id: 1,
        org_id: 1,
        name: "fixture".to_string(),
        url: url.to_string(),
        method: "GET".to_string(),
        interval_seconds: 60,
        timeout_ms: 5_000,
        expected_status: 200,
        keyword: None,
        request_headers_json: None,
        request_body: None,
        json_path_assertion: None,
        degraded_threshold_ms: None,
        monitor_type: monitor_type.to_string(),
        dns_record_type: "A".to_string(),
        dns_expected_value: None,
        grpc_method: None,
        grpc_use_tls: Some(false),
        udp_payload: None,
        udp_expected_response: None,
        browser_steps_json: None,
        ssl_expiry_warn_days: None,
        probe_agent_id: None,
        regions_json: Some("[\"us-east\"]".to_string()),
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

fn serve_http(status: u16, body: &'static str) -> u16 {
    let listener = TcpListener::bind("127.0.0.1:0").expect("bind http fixture");
    let port = listener.local_addr().expect("local addr").port();
    thread::spawn(move || {
        if let Ok((mut stream, _)) = listener.accept() {
            let _ = stream.set_read_timeout(Some(Duration::from_secs(5)));
            let mut buf = [0_u8; 4096];
            let _ = stream.read(&mut buf);
            let response = format!(
                "HTTP/1.1 {status} OK\r\nContent-Type: text/plain\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
                body.len()
            );
            let _ = stream.write_all(response.as_bytes());
            let _ = stream.flush();
        }
    });
    port
}

#[tokio::test]
async fn http_keyword_and_status_assertions() {
    let port = serve_http(200, "hello pulsegrid");
    let mut m = monitor(&format!("http://127.0.0.1:{port}/"), "http");
    m.keyword = Some("pulsegrid".to_string());
    let outcome = http_exec::check(&ssrf(), &m).await;
    assert_eq!(outcome.status, "up", "{:?}", outcome);
    assert_eq!(outcome.status_code, Some(200));
    assert!(outcome.error_message.is_none());

    let port = serve_http(200, "hello pulsegrid");
    let mut m = monitor(&format!("http://127.0.0.1:{port}/"), "http");
    m.expected_status = 500;
    let outcome = http_exec::check(&ssrf(), &m).await;
    assert_eq!(outcome.status, "down", "{:?}", outcome);
    assert_eq!(outcome.status_code, Some(200));
    assert!(
        outcome
            .error_message
            .as_deref()
            .unwrap_or("")
            .contains("500"),
        "expected-status error should name the expectation: {:?}",
        outcome
    );

    let port = serve_http(200, "hello pulsegrid");
    let mut m = monitor(&format!("http://127.0.0.1:{port}/"), "http");
    m.keyword = Some("missing".to_string());
    let outcome = http_exec::check(&ssrf(), &m).await;
    assert_eq!(outcome.status, "down", "{:?}", outcome);
}

#[tokio::test]
async fn tcp_open_and_closed_ports() {
    let listener = TcpListener::bind("127.0.0.1:0").expect("bind tcp fixture");
    let port = listener.local_addr().expect("local addr").port();
    let m = monitor(&format!("127.0.0.1:{port}"), "tcp");
    let outcome = tcp::check(&ssrf(), &m).await;
    assert_eq!(outcome.status, "up", "{:?}", outcome);
    drop(listener);

    let m = monitor(&format!("127.0.0.1:{port}"), "tcp");
    let outcome = tcp::check(&ssrf(), &m).await;
    assert_eq!(outcome.status, "down", "{:?}", outcome);
}

fn serve_udp(reply: &'static str) -> u16 {
    let socket = UdpSocket::bind("127.0.0.1:0").expect("bind udp fixture");
    let port = socket.local_addr().expect("local addr").port();
    thread::spawn(move || {
        let mut buf = [0_u8; 1024];
        while let Ok((_, addr)) = socket.recv_from(&mut buf) {
            let _ = socket.send_to(reply.as_bytes(), addr);
        }
    });
    port
}

#[tokio::test]
async fn udp_expected_response_match_and_mismatch() {
    let port = serve_udp("pong");
    let mut m = monitor(&format!("127.0.0.1:{port}"), "udp");
    m.udp_payload = Some("ping".to_string());
    m.udp_expected_response = Some("pong".to_string());
    let outcome = udp::check(&ssrf(), &m).await;
    assert_eq!(outcome.status, "up", "{:?}", outcome);

    let mut m = monitor(&format!("127.0.0.1:{port}"), "udp");
    m.udp_payload = Some("ping".to_string());
    m.udp_expected_response = Some("other".to_string());
    let outcome = udp::check(&ssrf(), &m).await;
    assert_eq!(outcome.status, "down", "{:?}", outcome);
    assert_eq!(
        outcome.assertion_error.as_deref(),
        outcome.error_message.as_deref(),
        "UDP mismatch sets assertion_error equal to error_message"
    );
}

async fn grpc_server_with_status(status: &'static str) {
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0")
        .await
        .expect("bind grpc fixture");
    let port = listener.local_addr().expect("local addr").port();
    tokio::spawn(async move {
        if let Ok((stream, _)) = listener.accept().await {
            let _ = stream.set_nodelay(true);
            if let Ok(mut connection) = h2::server::handshake(stream).await {
                loop {
                    let Some(item) = connection.next().await else {
                        break;
                    };
                    let Ok((_request, mut respond)) = item else {
                        break;
                    };
                    let response = Response::builder()
                        .status(StatusCode::OK)
                        .header("content-type", "application/grpc")
                        .body(())
                        .expect("build grpc response");
                    if let Ok(mut send) = respond.send_response(response, false) {
                        let _ = send.send_data(Bytes::from_static(&[0, 0, 0, 0, 0]), false);
                        let mut trailers = HeaderMap::new();
                        trailers.insert("grpc-status", HeaderValue::from_static(status));
                        let _ = send.send_trailers(trailers);
                    }
                }
            }
        }
    });
    // Let the accept loop reach the handshake before the client dials.
    tokio::time::sleep(Duration::from_millis(50)).await;
    let m = monitor_url(&port);
    let outcome = grpc::check(&ssrf(), &m).await;
    if status == "0" {
        assert_eq!(outcome.status, "up", "{:?}", outcome);
        assert_eq!(outcome.status_code, Some(0));
    } else {
        assert_eq!(outcome.status, "down", "{:?}", outcome);
        assert_eq!(
            outcome.status_code,
            Some(14),
            "UNAVAILABLE should map to code 14: {:?}",
            outcome
        );
    }
}

fn monitor_url(port: &u16) -> WorkerMonitor {
    let mut m = monitor(&format!("127.0.0.1:{port}"), "grpc");
    m.grpc_method = Some("greeter/SayHello".to_string());
    m
}

#[tokio::test]
async fn grpc_ok_status_is_up() {
    grpc_server_with_status("0").await;
}

#[tokio::test]
async fn grpc_unavailable_status_is_down() {
    grpc_server_with_status("14").await;
}

#[tokio::test]
async fn grpc_invalid_method_is_down_without_dialing() {
    let m = monitor("127.0.0.1:50051", "grpc");
    let outcome = grpc::check(&ssrf(), &m).await;
    assert_eq!(outcome.status, "down", "{:?}", outcome);
    assert_eq!(outcome.latency_ms, None);
}
