//! Realtime WebSocket (`/api/ws`) credential resolution and helpers,
//! ported from `backend/app/api/ws.py` (Phase 8a).
//!
//! Auth mirrors the Python handler exactly: the access JWT rides in the
//! `Sec-WebSocket-Protocol` handshake header (never `?token=`, issue #79)
//! and is echoed back on accept only when it is a safe RFC 6455 token.
//! The stream is bounded by its credential (issue #184): the token's
//! `exp` is a hard deadline, and membership is re-resolved periodically
//! so a revoked membership cannot keep receiving org events.
//!
//! Unlike the HTTP auth deps, resolution here distinguishes a
//! *database failure* (`Err`) from an *invalid credential* (`Ok(None)`):
//! at handshake an `Err` closes 1008 like an invalid credential, while
//! during revalidation an `Err` is logged and skipped (fail-open — the
//! expiry watchdog still bounds the stream), exactly as Python's
//! `_revalidate_membership` does.

use std::time::{Duration, SystemTime, UNIX_EPOCH};

use axum::http::HeaderMap;
use sqlx::PgPool;

use crate::core::security::decode_token;

/// Default re-check interval for an open stream, mirroring Python's
/// `_REVALIDATE_INTERVAL_SECONDS`. Configurable via
/// `WS_REVALIDATE_INTERVAL_SECONDS` for tests.
pub const DEFAULT_REVALIDATE_INTERVAL_SECONDS: f64 = 60.0;

/// Redis pub/sub channel for one organization's realtime event stream,
/// mirroring `events.org_channel`.
pub fn org_channel(org_id: i32) -> String {
    format!("org:{org_id}:events")
}

/// RFC 6455 subprotocol values are tokens: printable ASCII without
/// spaces or separators. Only echo a credential back into the handshake
/// response header when it satisfies this — access JWTs (base64url
/// chars + ".") always do. Mirrors Python's `_SAFE_SUBPROTOCOL`.
pub fn is_safe_subprotocol(value: &str) -> bool {
    !value.is_empty() && value.len() <= 4096 && value.bytes().all(|b| (0x21..=0x7e).contains(&b))
}

/// Return the access JWT offered via `Sec-WebSocket-Protocol`, if any.
///
/// The handshake header may list several comma-separated offers, but
/// this client sends exactly one, so the first entry is the credential.
/// Returns `None` when absent or when the value is not a safe token to
/// echo back — the connection then stays unauthenticated and is closed
/// 1008. Mirrors Python's `_subprotocol_credential`.
pub fn subprotocol_credential(headers: &HeaderMap) -> Option<String> {
    let raw = headers.get("sec-websocket-protocol")?.to_str().ok()?;
    let candidate = raw.split(',').next()?.trim();
    if is_safe_subprotocol(candidate) {
        Some(candidate.to_string())
    } else {
        None
    }
}

/// Normalize the optional `?org=<slug>` query parameter: stripped and
/// empty means "no selection" (Python's `ws.query_params.get("org", "")
/// .strip() or None`). A slug is not a credential, so unlike the JWT it
/// may ride in the URL.
pub fn parse_org_slug(raw: Option<&str>) -> Option<String> {
    raw.map(str::trim)
        .filter(|s| !s.is_empty())
        .map(ToString::to_string)
}

/// The credential facts an open stream is bound to, mirroring Python's
/// `_StreamAuth`. Resolved once at connect and re-derived on every
/// revalidation tick.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct StreamAuth {
    pub org_id: i32,
    pub expires_at_unix: i64,
}

impl StreamAuth {
    /// Seconds until the token's own `exp`, as a sleep duration; `None`
    /// when the deadline has already passed.
    pub fn remaining(&self) -> Option<Duration> {
        let now = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map(|d| d.as_secs() as i64)
            .unwrap_or(0);
        let secs = self.expires_at_unix - now;
        if secs > 0 {
            Some(Duration::from_secs(secs as u64))
        } else {
            None
        }
    }
}

/// Map an access token to its user's org id and expiry; `Ok(None)` when
/// invalid, `Err` when the database itself failed. Mirrors Python's
/// `_resolve_stream_auth`: `type` must be `access`, `sub`/`exp` must be
/// present and numeric (a token with no `exp` is rejected — `Claims.exp`
/// is non-optional, so `decode_token` fails), the user must exist, and
/// the first membership (by id, or the `org_slug` join when a slug is
/// given) must exist. A slug the caller is not a member of resolves to
/// `None` rather than falling back to another org's stream.
pub async fn resolve_stream_auth(
    pool: &PgPool,
    secret: &str,
    token: Option<&str>,
    org_slug: Option<&str>,
) -> Result<Option<StreamAuth>, sqlx::Error> {
    let Some(token) = token else {
        return Ok(None);
    };
    let claims = match decode_token(secret, token) {
        Ok(claims) => claims,
        Err(_) => return Ok(None),
    };
    if claims.kind != "access" {
        return Ok(None);
    }
    let Ok(user_id) = claims.sub.parse::<i32>() else {
        return Ok(None);
    };
    let user_exists: bool = sqlx::query_scalar("SELECT EXISTS(SELECT 1 FROM users WHERE id = $1)")
        .bind(user_id)
        .fetch_one(pool)
        .await?;
    if !user_exists {
        return Ok(None);
    }
    let org_id: Option<i32> = match org_slug {
        Some(slug) => {
            sqlx::query_scalar(
                "SELECT m.org_id FROM memberships m \
                 JOIN organizations o ON o.id = m.org_id \
                 WHERE m.user_id = $1 AND o.slug = $2 \
                 ORDER BY m.id ASC LIMIT 1",
            )
            .bind(user_id)
            .bind(slug)
            .fetch_optional(pool)
            .await?
        }
        None => {
            sqlx::query_scalar(
                "SELECT org_id FROM memberships WHERE user_id = $1 \
                 ORDER BY id ASC LIMIT 1",
            )
            .bind(user_id)
            .fetch_optional(pool)
            .await?
        }
    };
    Ok(org_id.map(|org_id| StreamAuth {
        org_id,
        expires_at_unix: claims.exp,
    }))
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::http::HeaderValue;

    fn headers_with(value: &str) -> HeaderMap {
        let mut headers = HeaderMap::new();
        headers.insert(
            "sec-websocket-protocol",
            HeaderValue::from_str(value).unwrap(),
        );
        return headers;
    }

    #[test]
    fn safe_subprotocol_accepts_jwt_shape() {
        assert!(is_safe_subprotocol(
            "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.sig"
        ));
        assert!(is_safe_subprotocol("a"));
    }

    #[test]
    fn safe_subprotocol_rejects_empty_space_and_control() {
        assert!(!is_safe_subprotocol(""));
        assert!(!is_safe_subprotocol("a b"));
        assert!(!is_safe_subprotocol("a\tb"));
        assert!(!is_safe_subprotocol("a\u{7f}b"));
        assert!(!is_safe_subprotocol(&"a".repeat(4097)));
        assert!(is_safe_subprotocol(&"a".repeat(4096)));
    }

    #[test]
    fn credential_takes_first_offer_only() {
        let headers = headers_with("first, second");
        assert_eq!(subprotocol_credential(&headers).as_deref(), Some("first"));
    }

    #[test]
    fn credential_trims_and_rejects_unsafe_first_offer() {
        let headers = headers_with("  token  , other");
        assert_eq!(subprotocol_credential(&headers).as_deref(), Some("token"));
        // An unsafe first offer is not replaced by a safe second one:
        // Python returns None, so the connection stays unauthenticated.
        let headers = headers_with("bad token, good");
        assert_eq!(subprotocol_credential(&headers), None);
    }

    #[test]
    fn credential_missing_header_is_none() {
        assert_eq!(subprotocol_credential(&HeaderMap::new()), None);
    }

    #[test]
    fn org_slug_normalization() {
        assert_eq!(parse_org_slug(None), None);
        assert_eq!(parse_org_slug(Some("")), None);
        assert_eq!(parse_org_slug(Some("  ")), None);
        assert_eq!(parse_org_slug(Some(" acme ")).as_deref(), Some("acme"));
    }

    #[test]
    fn org_channel_format_matches_python() {
        assert_eq!(org_channel(42), "org:42:events");
    }

    #[test]
    fn remaining_is_none_once_expired() {
        let past = StreamAuth {
            org_id: 1,
            expires_at_unix: 1,
        };
        assert_eq!(past.remaining(), None);
        let future = StreamAuth {
            org_id: 1,
            expires_at_unix: i64::MAX / 2,
        };
        assert!(future.remaining().is_some());
    }
}
