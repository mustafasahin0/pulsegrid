//! Realtime WebSocket endpoint (`/api/ws`), ported from
//! `backend/app/api/ws.py` (Phase 8a). Streams org-scoped events
//! published by the worker and the check-now endpoint to dashboard
//! clients over Redis pub/sub channel `org:{org_id}:events`.
//!
//! Behaviour parity with Python:
//! - Auth is the JWT offered as the single `Sec-WebSocket-Protocol`
//!   subprotocol value, echoed back on accept; `?token=` is never
//!   accepted (issue #79). Missing/invalid credentials are
//!   accepted-then-closed with 1008 so clients always observe the code.
//! - `?org=<slug>` selects one of the caller's orgs (issue #80); a
//!   slug the caller is not a member of closes 1008.
//! - `{"event": "connected", "org_id": ...}` is sent before the Redis
//!   subscription is attempted; a subscribe failure closes 1011
//!   (Python refuses the stream cleanly when Redis is down).
//! - The stream ends at the token's own `exp` (hard stop, pure
//!   arithmetic — no DB/Redis) and when a periodic membership
//!   revalidation no longer resolves to the bound org; both close 1008.
//!   A revalidation *database failure* is logged and skipped
//!   (fail-open), never fatal.
//! - Client disconnect, Redis stream end, and send failures close
//!   1000. Ping frames are answered with Pong.

use std::collections::HashMap;
use std::sync::Arc;
use std::time::Duration;

use axum::{
    extract::{
        ws::{CloseFrame, Message, Utf8Bytes, WebSocket, WebSocketUpgrade},
        Query, State,
    },
    http::HeaderMap,
    response::Response,
};
use futures_util::stream::StreamExt;
use tokio::time::sleep;

use crate::state::AppState;
use crate::ws::{
    org_channel, parse_org_slug, resolve_stream_auth, subprotocol_credential, StreamAuth,
};

const CLOSE_POLICY: u16 = 1008;
const CLOSE_INTERNAL: u16 = 1011;
const CLOSE_NORMAL: u16 = 1000;

/// How long to wait for a Redis pub/sub connection + subscribe,
/// mirroring Python's `socket_connect_timeout=2` / `socket_timeout=2`.
const REDIS_SUBSCRIBE_TIMEOUT: Duration = Duration::from_secs(2);

async fn close_with(socket: &mut WebSocket, code: u16) {
    let _ = socket
        .send(Message::Close(Some(CloseFrame {
            code,
            reason: Utf8Bytes::from_static(""),
        })))
        .await;
    // Give the close frame a brief chance to flush before the socket
    // drops, mirroring Python's explicit `await ws.close(...)` return.
    sleep(Duration::from_millis(10)).await;
}

fn close_code_frame(code: u16) -> Message {
    Message::Close(Some(CloseFrame {
        code,
        reason: Utf8Bytes::from_static(""),
    }))
}

/// Stream org realtime events for the caller's organization.
pub async fn org_events_ws(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    Query(query): Query<HashMap<String, String>>,
    ws: WebSocketUpgrade,
) -> Response {
    let token = subprotocol_credential(&headers);
    let org_slug = parse_org_slug(query.get("org").map(String::as_str));
    // Echo only the charset-verified credential (or no protocol) —
    // exactly what Python passes to `ws.accept(subprotocol=token)`.
    let upgrade = if let Some(credential) = &token {
        ws.protocols([credential.clone()])
    } else {
        ws
    };
    upgrade.on_upgrade(move |socket| handle_socket(state, token, org_slug, socket))
}

async fn handle_socket(
    state: Arc<AppState>,
    token: Option<String>,
    org_slug: Option<String>,
    mut socket: WebSocket,
) {
    let Some(pool) = state.pool.clone() else {
        // No database: no credential can be resolved, so the stream
        // never opens (Python would fail pre-accept; 1008 keeps the
        // close-code contract).
        close_with(&mut socket, CLOSE_POLICY).await;
        return;
    };
    let Some(secret) = state.config.secret_key.as_deref() else {
        close_with(&mut socket, CLOSE_POLICY).await;
        return;
    };
    let auth = resolve_stream_auth(&pool, secret, token.as_deref(), org_slug.as_deref())
        .await
        .unwrap_or(None);
    let Some(auth) = auth else {
        close_with(&mut socket, CLOSE_POLICY).await;
        return;
    };

    if socket
        .send(Message::Text(
            serde_json::json!({"event": "connected", "org_id": auth.org_id})
                .to_string()
                .into(),
        ))
        .await
        .is_err()
    {
        return;
    }

    let channel = org_channel(auth.org_id);
    let Some(mut stream) = subscribe(&state, &channel).await else {
        tracing::warn!(org_id = auth.org_id, "ws: redis unavailable");
        close_with(&mut socket, CLOSE_INTERNAL).await;
        return;
    };

    run_stream(
        &state,
        &pool,
        token.as_deref(),
        org_slug.as_deref(),
        auth.org_id,
        auth.expires_at_unix,
        &mut socket,
        &mut stream,
    )
    .await;
}

async fn subscribe(state: &AppState, channel: &str) -> Option<redis::aio::PubSubStream> {
    let url = state.config.redis_url.as_deref()?;
    let attempt = async {
        let client = redis::Client::open(url)?;
        let pubsub = client.get_async_pubsub().await?;
        let (mut sink, stream) = pubsub.split();
        sink.subscribe(channel).await?;
        Ok::<redis::aio::PubSubStream, redis::RedisError>(stream)
    };
    match tokio::time::timeout(REDIS_SUBSCRIBE_TIMEOUT, attempt).await {
        Ok(Ok(stream)) => Some(stream),
        Ok(Err(err)) => {
            tracing::warn!(%err, "ws: redis subscribe failed");
            None
        }
        Err(_) => {
            tracing::warn!("ws: redis subscribe timed out");
            None
        }
    }
}

#[allow(clippy::too_many_arguments)]
async fn run_stream(
    state: &AppState,
    pool: &sqlx::PgPool,
    token: Option<&str>,
    org_slug: Option<&str>,
    org_id: i32,
    expires_at_unix: i64,
    socket: &mut WebSocket,
    stream: &mut redis::aio::PubSubStream,
) {
    let mut close_code = CLOSE_NORMAL;
    // Hard stop at the token's own `exp` (issue #184): pure arithmetic
    // on the payload decoded at connect, so it holds even while the DB
    // or Redis is unreachable.
    let expiry = match (StreamAuth {
        org_id,
        expires_at_unix,
    })
    .remaining()
    {
        Some(duration) => sleep(duration),
        None => sleep(Duration::ZERO),
    };
    tokio::pin!(expiry);
    let mut revalidate = tokio::time::interval(Duration::from_secs_f64(
        state.config.ws_revalidate_interval_seconds.max(0.01),
    ));
    // Skip the immediate first tick: the credential was just resolved.
    // (No `reset()` — that would defer the first tick by a full
    // interval instead of consuming the immediate one.)
    let _ = revalidate.tick().await;

    loop {
        tokio::select! {
            biased;
            _ = &mut expiry => {
                close_code = CLOSE_POLICY;
                break;
            }
            _ = revalidate.tick() => {
                match resolve_stream_auth(pool, state.config.secret_key.as_deref().unwrap_or(""), token, org_slug).await {
                    Ok(Some(current)) if current.org_id == org_id => {}
                    Ok(_) => {
                        close_code = CLOSE_POLICY;
                        break;
                    }
                    Err(err) => {
                        // Infra blip must not kill a live stream: the
                        // expiry watchdog still bounds it.
                        tracing::warn!(%err, "ws: membership revalidation failed");
                    }
                }
            }
            next = stream.next() => {
                match next {
                    Some(msg) => {
                        let payload: String = msg.get_payload().unwrap_or_default();
                        if socket.send(Message::Text(payload.into())).await.is_err() {
                            break;
                        }
                    }
                    None => break, // pubsub connection closed
                }
            }
            incoming = socket.recv() => {
                match incoming {
                    Some(Ok(Message::Ping(payload))) => {
                        if socket.send(Message::Pong(payload)).await.is_err() {
                            break;
                        }
                    }
                    Some(Ok(Message::Close(_))) | None => break,
                    Some(Ok(_)) => {} // client frames are ignored; only disconnect matters
                    Some(Err(_)) => break,
                }
            }
        }
    }
    let _ = socket.send(close_code_frame(close_code)).await;
    // Brief flush delay before drop so the close frame reaches the peer.
    sleep(Duration::from_millis(10)).await;
}
