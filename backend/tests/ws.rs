//! Integration tests for the `/api/ws` realtime stream (Phase 8a),
//! ported from `backend/tests/test_api.py` (WS section) and
//! `backend/tests/test_issue184_ws_token_revalidation.py`.
//!
//! Gated on `TEST_DATABASE_URL` (postgres://…) like the other Rust
//! integration tests; Redis-dependent cases additionally need
//! `TEST_REDIS_URL`. When unset every test is a no-op pass, so
//! `cargo test` without services stays green.
//!
//! The server is driven over a real WebSocket client so the handshake
//! subprotocol echo and close codes are observed on the wire, not
//! through the HTTP layer.

use std::net::SocketAddr;
use std::sync::Arc;
use std::time::Duration;

use futures_util::StreamExt;
use pulsegrid_rust::app::build_router;
use pulsegrid_rust::config::Config;
use pulsegrid_rust::core::security::create_token;
use pulsegrid_rust::state::AppState;
use sqlx::PgPool;
use tokio::net::TcpListener;
use tokio::sync::Mutex;
use tokio::time::timeout;
use tokio_tungstenite::tungstenite::client::IntoClientRequest;
use tokio_tungstenite::tungstenite::Message as ClientMessage;

const SECRET: &str = "integration-test-secret-at-least-32-chars-long";
const READ_TIMEOUT: Duration = Duration::from_secs(5);

/// Serialize tests: each one truncates and reseeds the same tables,
/// and live streams must not observe another test's reseed.
static LOCK: Mutex<()> = Mutex::const_new(());

const SCHEMA: &str = "
CREATE TABLE IF NOT EXISTS organizations (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    plan TEXT NOT NULL DEFAULT 'free',
    max_monitors INTEGER NOT NULL DEFAULT 3,
    brand_color TEXT,
    logo_url TEXT,
    announcement_banner TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    hashed_password TEXT NOT NULL,
    full_name TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS memberships (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    org_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    role TEXT NOT NULL DEFAULT 'member',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, org_id)
);
";

async fn per_binary_pool() -> Option<PgPool> {
    let base = std::env::var("TEST_DATABASE_URL").ok()?;
    let (head, tail) = base.rsplit_once('/')?;
    let query = match tail.split_once('?') {
        Some((_, q)) => format!("?{q}"),
        None => String::new(),
    };
    let stem = std::env::current_exe()
        .ok()?
        .file_stem()?
        .to_string_lossy()
        .into_owned();
    let safe: String = stem
        .chars()
        .filter(|c| c.is_ascii_alphanumeric() || *c == '_')
        .collect();
    let db_name = format!("pulsegrid_test_{safe}");
    let admin = PgPool::connect(&format!("{head}/postgres{query}"))
        .await
        .ok()?;
    let exists: bool =
        sqlx::query_scalar("SELECT EXISTS(SELECT 1 FROM pg_database WHERE datname = $1)")
            .bind(&db_name)
            .fetch_one(&admin)
            .await
            .unwrap_or(false);
    if !exists {
        sqlx::query(sqlx::AssertSqlSafe(format!(
            "CREATE DATABASE \"{db_name}\""
        )))
        .execute(&admin)
        .await
        .ok()?;
    }
    drop(admin);
    PgPool::connect(&format!("{head}/{db_name}{query}"))
        .await
        .ok()
}

struct Server {
    addr: SocketAddr,
    _handle: tokio::task::JoinHandle<()>,
}

async fn start_server(pool: PgPool, redis_url: Option<String>, revalidate_interval: f64) -> Server {
    let config = Config {
        secret_key: Some(SECRET.to_string()),
        redis_url,
        ws_revalidate_interval_seconds: revalidate_interval,
        ..Config::default()
    };
    let app = build_router(Arc::new(AppState::new(config, Some(pool))));
    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let addr = listener.local_addr().unwrap();
    let handle = tokio::spawn(async move {
        let _ = axum::serve(
            listener,
            app.into_make_service_with_connect_info::<SocketAddr>(),
        )
        .await;
    });
    Server {
        addr,
        _handle: handle,
    }
}

async fn seed(pool: &PgPool) -> (i32, i32) {
    sqlx::raw_sql(SCHEMA).execute(pool).await.unwrap();
    sqlx::query("TRUNCATE organizations, users, memberships RESTART IDENTITY CASCADE")
        .execute(pool)
        .await
        .unwrap();
    let org_id: i32 = sqlx::query_scalar(
        "INSERT INTO organizations (name, slug) VALUES ('Acme', 'acme') RETURNING id",
    )
    .fetch_one(pool)
    .await
    .unwrap();
    let user_id: i32 = sqlx::query_scalar(
        "INSERT INTO users (email, hashed_password) VALUES ('a@example.com', 'x') RETURNING id",
    )
    .fetch_one(pool)
    .await
    .unwrap();
    sqlx::query("INSERT INTO memberships (user_id, org_id) VALUES ($1, $2)")
        .bind(user_id)
        .bind(org_id)
        .execute(pool)
        .await
        .unwrap();
    (org_id, user_id)
}

fn access_token(user_id: i32, delta_seconds: i64) -> String {
    create_token(SECRET, user_id as i64, "access", delta_seconds, None).unwrap()
}

async fn connect(
    addr: SocketAddr,
    path: &str,
    subprotocol: Option<&str>,
) -> Result<
    (
        tokio_tungstenite::WebSocketStream<
            tokio_tungstenite::MaybeTlsStream<tokio::net::TcpStream>,
        >,
        http::Response<Option<Vec<u8>>>,
    ),
    tokio_tungstenite::tungstenite::Error,
> {
    // Build from a Uri so tungstenite generates the required
    // Sec-WebSocket-Key / Host / Upgrade headers; a bare http::Request
    // is passed through untouched and the handshake fails.
    let uri: http::Uri = format!("ws://{addr}{path}").parse().unwrap();
    let mut request = uri.into_client_request().unwrap();
    if let Some(proto) = subprotocol {
        let value = http::HeaderValue::from_str(proto)
            .unwrap_or_else(|_| http::HeaderValue::from_static("invalid-protocol"));
        request
            .headers_mut()
            .insert("sec-websocket-protocol", value);
    }
    tokio_tungstenite::connect_async(request).await
}

async fn next_text_timeout(
    stream: &mut tokio_tungstenite::WebSocketStream<
        tokio_tungstenite::MaybeTlsStream<tokio::net::TcpStream>,
    >,
    wait: Duration,
) -> Option<String> {
    let msg = timeout(wait, stream.next()).await.ok()??;
    match msg {
        Ok(ClientMessage::Text(text)) => Some(text.to_string()),
        _ => None,
    }
}

async fn next_text(
    stream: &mut tokio_tungstenite::WebSocketStream<
        tokio_tungstenite::MaybeTlsStream<tokio::net::TcpStream>,
    >,
) -> Option<String> {
    next_text_timeout(stream, READ_TIMEOUT).await
}

async fn expect_close(
    stream: &mut tokio_tungstenite::WebSocketStream<
        tokio_tungstenite::MaybeTlsStream<tokio::net::TcpStream>,
    >,
    expected: u16,
) {
    let msg = timeout(READ_TIMEOUT, stream.next())
        .await
        .expect("timed out waiting for close frame")
        .expect("stream ended without a frame");
    match msg {
        Ok(ClientMessage::Close(Some(frame))) => {
            assert_eq!(u16::from(frame.code), expected, "unexpected close frame");
        }
        other => panic!("expected close {expected}, got {other:?}"),
    }
}

async fn redis_publish(channel: &str, payload: &str) {
    let url = std::env::var("TEST_REDIS_URL").expect("TEST_REDIS_URL set for publish");
    let client = redis::Client::open(url.as_str()).unwrap();
    let mut conn = client.get_multiplexed_async_connection().await.unwrap();
    use redis::AsyncCommands as _;
    conn.publish::<&str, &str, i64>(channel, payload)
        .await
        .unwrap();
}

#[tokio::test]
async fn valid_subprotocol_token_gets_connected_then_redis_down_closes_1011() {
    let _guard = LOCK.lock().await;
    let Some(pool) = per_binary_pool().await else {
        return;
    };
    let (org_id, user_id) = seed(&pool).await;
    // Dead-port Redis: handshake + `connected` still happen, then the
    // subscribe failure closes 1011 exactly as Python does.
    let server = start_server(pool, Some("redis://127.0.0.1:6390/0".to_string()), 60.0).await;
    let token = access_token(user_id, 1800);
    let (mut stream, response) = connect(server.addr, "/api/ws", Some(&token))
        .await
        .expect("handshake should succeed");
    let echoed = response
        .headers()
        .get("sec-websocket-protocol")
        .and_then(|v| v.to_str().ok())
        .map(str::to_string);
    assert_eq!(
        echoed.as_deref(),
        Some(token.as_str()),
        "subprotocol must be echoed"
    );
    assert_eq!(
        next_text(&mut stream).await.as_deref(),
        Some(format!("{{\"event\":\"connected\",\"org_id\":{org_id}}}").as_str())
    );
    expect_close(&mut stream, 1011).await;
}

#[tokio::test]
async fn query_token_is_rejected_1008() {
    let _guard = LOCK.lock().await;
    let Some(pool) = per_binary_pool().await else {
        return;
    };
    let (_org_id, user_id) = seed(&pool).await;
    let server = start_server(pool, None, 60.0).await;
    let token = access_token(user_id, 1800);
    let (mut stream, _response) = connect(server.addr, &format!("/api/ws?token={token}"), None)
        .await
        .expect("handshake should succeed, then close 1008");
    expect_close(&mut stream, 1008).await;
}

#[tokio::test]
async fn missing_and_invalid_and_refresh_tokens_close_1008() {
    let _guard = LOCK.lock().await;
    let Some(pool) = per_binary_pool().await else {
        return;
    };
    let (_org_id, user_id) = seed(&pool).await;
    let server = start_server(pool, None, 60.0).await;
    // Safe-but-invalid credentials are accepted-then-closed 1008.
    for subprotocol in [None, Some("not-a-jwt")] {
        let (mut stream, _resp) = connect(server.addr, "/api/ws", subprotocol)
            .await
            .expect("handshake");
        expect_close(&mut stream, 1008).await;
    }
    // Unsafe subprotocol offers (empty, contains a space) are never
    // echoed, so no stream opens: the client handshake itself fails
    // because the server selects no subprotocol.
    for proto in ["", "a b"] {
        assert!(
            connect(server.addr, "/api/ws", Some(proto)).await.is_err(),
            "unsafe subprotocol {proto:?} must not open a stream"
        );
    }
    let refresh = create_token(
        SECRET,
        user_id as i64,
        "refresh",
        1800,
        Some("jti-1".into()),
    )
    .unwrap();
    let (mut stream, _resp) = connect(server.addr, "/api/ws", Some(&refresh))
        .await
        .expect("handshake");
    expect_close(&mut stream, 1008).await;
}

#[tokio::test]
async fn already_expired_token_rejected_at_handshake() {
    let _guard = LOCK.lock().await;
    let Some(pool) = per_binary_pool().await else {
        return;
    };
    let (_org_id, user_id) = seed(&pool).await;
    let server = start_server(pool, None, 60.0).await;
    let token = access_token(user_id, -60);
    let (mut stream, _resp) = connect(server.addr, "/api/ws", Some(&token))
        .await
        .expect("handshake");
    expect_close(&mut stream, 1008).await;
}

#[tokio::test]
async fn org_slug_selection_and_non_member_rejection() {
    let _guard = LOCK.lock().await;
    let Some(pool) = per_binary_pool().await else {
        return;
    };
    let (org_id, user_id) = seed(&pool).await;
    let server = start_server(pool, Some("redis://127.0.0.1:6390/0".to_string()), 60.0).await;
    let token = access_token(user_id, 1800);
    // Correct slug: stream opens (then Redis-down 1011).
    let (mut stream, _resp) = connect(server.addr, "/api/ws?org=acme", Some(&token))
        .await
        .expect("handshake");
    assert_eq!(
        next_text(&mut stream).await.as_deref(),
        Some(format!("{{\"event\":\"connected\",\"org_id\":{org_id}}}").as_str())
    );
    expect_close(&mut stream, 1011).await;
    // Slug the caller is not a member of: 1008, never a silent fallback.
    let (mut stream, _resp) = connect(server.addr, "/api/ws?org=other", Some(&token))
        .await
        .expect("handshake");
    expect_close(&mut stream, 1008).await;
}

#[tokio::test]
async fn stream_forwards_published_envelope_verbatim() {
    let _guard = LOCK.lock().await;
    let Some(redis_url) = std::env::var("TEST_REDIS_URL").ok() else {
        return;
    };
    let Some(pool) = per_binary_pool().await else {
        return;
    };
    let (org_id, user_id) = seed(&pool).await;
    let server = start_server(pool, Some(redis_url), 60.0).await;
    let token = access_token(user_id, 1800);
    let (mut stream, _resp) = connect(server.addr, "/api/ws", Some(&token))
        .await
        .expect("handshake");
    assert_eq!(
        next_text(&mut stream).await.as_deref(),
        Some(format!("{{\"event\":\"connected\",\"org_id\":{org_id}}}").as_str())
    );
    let payload = "{\"event\":\"check.completed\",\"monitor\":{\"id\":1,\"name\":\"Website\"},\"status\":\"up\"}";
    // The server sends `connected` before subscribing, so a publish
    // immediately after `connected` can race the subscription.
    // Republish until the frame lands (or the attempts run out).
    let channel = format!("org:{org_id}:events");
    let mut received = None;
    for _ in 0..10 {
        redis_publish(&channel, payload).await;
        received = next_text_timeout(&mut stream, Duration::from_millis(500)).await;
        if received.is_some() {
            break;
        }
    }
    assert_eq!(received.as_deref(), Some(payload));
    let _ = stream.close(None).await;
}

#[tokio::test]
async fn stream_closes_1008_at_token_expiry() {
    let _guard = LOCK.lock().await;
    let Some(redis_url) = std::env::var("TEST_REDIS_URL").ok() else {
        return;
    };
    let Some(pool) = per_binary_pool().await else {
        return;
    };
    let (_org_id, user_id) = seed(&pool).await;
    let server = start_server(pool, Some(redis_url), 60.0).await;
    let token = access_token(user_id, 2);
    let (mut stream, _resp) = connect(server.addr, "/api/ws", Some(&token))
        .await
        .expect("handshake");
    assert!(
        next_text(&mut stream).await.is_some(),
        "connected frame expected"
    );
    // The hard stop fires ~2s after connect, well inside READ_TIMEOUT.
    expect_close(&mut stream, 1008).await;
}

#[tokio::test]
async fn revoked_membership_closes_stream_1008() {
    let _guard = LOCK.lock().await;
    let Some(redis_url) = std::env::var("TEST_REDIS_URL").ok() else {
        return;
    };
    let Some(pool) = per_binary_pool().await else {
        return;
    };
    let (_org_id, _user_id) = seed(&pool).await;
    let server = start_server(pool.clone(), Some(redis_url), 0.1).await;
    let token = access_token(_user_id, 1800);
    let (mut stream, _resp) = connect(server.addr, "/api/ws", Some(&token))
        .await
        .expect("handshake");
    assert!(
        next_text(&mut stream).await.is_some(),
        "connected frame expected"
    );
    sqlx::query("DELETE FROM memberships")
        .execute(&pool)
        .await
        .unwrap();
    expect_close(&mut stream, 1008).await;
}
