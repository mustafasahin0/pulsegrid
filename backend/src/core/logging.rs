//! Logging setup and credential-path suppression.
//!
//! Ports the two Python behaviours the Rust service must preserve:
//! `LOG_FORMAT` (`text` | `json`, validated in `config.rs`) and the
//! `CredentialPathFilter` in `backend/app/core/accesslog.py`, which drops
//! log lines whose request target may carry a credential in the path or
//! query string. The request-logging middleware in `main.rs` consults
//! [`is_credential_path`] before emitting a line, so tokens never reach
//! the logs — even when a client URL-encodes the credential segment.

use tracing_subscriber::{fmt, layer::SubscriberExt, util::SubscriberInitExt, EnvFilter};

use crate::config::Config;

/// Percent-decode one level, mirroring Python's `urllib.parse.unquote`
/// (no `+` → space translation). Invalid sequences are left untouched.
fn percent_decode(input: &str) -> String {
    let bytes = input.as_bytes();
    let mut out: Vec<u8> = Vec::with_capacity(bytes.len());
    let mut i = 0;
    while i < bytes.len() {
        if bytes[i] == b'%' && i + 2 < bytes.len() {
            let hex = std::str::from_utf8(&bytes[i + 1..i + 3]).unwrap_or("");
            if let Ok(byte) = u8::from_str_radix(hex, 16) {
                out.push(byte);
                i += 3;
                continue;
            }
        }
        out.push(bytes[i]);
        i += 1;
    }
    String::from_utf8_lossy(&out).into_owned()
}

fn has_prefix(path: &str, prefix: &str) -> bool {
    path.starts_with(prefix)
}

/// True when `path` (optionally including a query string) matches the
/// credential-bearing route shapes in `accesslog.py`'s `_CREDENTIAL_PATH`:
/// `/api/ws`, token prefixes ending in a slash, status subscribe/confirm
/// and unsubscribe shapes, and the OIDC subtree.
pub fn is_credential_path(path: &str) -> bool {
    if matches_credential(path) {
        return true;
    }
    // Match the single-decoded form too: uvicorn/Rust log the raw target
    // while the router matches the decoded one.
    if path.contains('%') && matches_credential(&percent_decode(path)) {
        return true;
    }
    false
}

fn matches_credential(path: &str) -> bool {
    let path_only = path.split('?').next().unwrap_or(path);
    // Python's `/api/ws\b`: the next character after `/api/ws` must
    // not be a word character (`[A-Za-z0-9_]`), so `/api/ws-other`
    // and `/api/ws/` match but `/api/ws2` does not.
    if path_only == "/api/ws"
        || (path_only.starts_with("/api/ws")
            && path_only
                .as_bytes()
                .get(7)
                .is_some_and(|b| !b.is_ascii_alphanumeric() && *b != b'_'))
    {
        return true;
    }
    const TOKEN_PREFIXES: &[&str] = &[
        "/api/v1/ping/",
        "/api/v1/ingest/",
        "/api/v1/oncall/calendar/",
        "/api/v1/public/dashboards/",
        "/api/v1/auth/oidc/",
    ];
    if TOKEN_PREFIXES.iter().any(|p| has_prefix(path_only, p)) {
        return true;
    }
    // /api/v1/status/<slug>/(subscribe/confirm|unsubscribe) — anchored on
    // the literal route shape so /api/v1/status-subscribers and the
    // tokenless subscribe stay logged. A trailing slash still matches
    // (Python's `\b` boundary covers it).
    if let Some(rest) = path_only.strip_prefix("/api/v1/status/") {
        let trimmed = rest.strip_suffix('/').unwrap_or(rest);
        let parts: Vec<&str> = trimmed.split('/').collect();
        // Python's `[^/]+` requires a non-empty slug.
        match parts.as_slice() {
            [slug, "unsubscribe"] | [slug, "subscribe", "confirm"] if !slug.is_empty() => {
                return true;
            }
            _ => {}
        }
    }
    // /api/v1/public/status/<slug>/unsubscribe/ — a token prefix ending
    // in a slash (Python's regex does not require the token itself).
    if let Some(rest) = path_only.strip_prefix("/api/v1/public/status/") {
        if let Some((slug, remainder)) = rest.split_once('/') {
            if !slug.is_empty() && remainder.starts_with("unsubscribe/") {
                return true;
            }
        }
    }
    false
}

/// Initialise the tracing subscriber from `LOG_LEVEL` / `LOG_FORMAT`.
/// `RUST_LOG` (EnvFilter) still wins when set, mirroring the Python
/// `EnvFilter`-style override behaviour.
pub fn init_logging(config: &Config) {
    let filter =
        EnvFilter::try_from_default_env().unwrap_or_else(|_| EnvFilter::new(&config.log_level));
    if config.log_format == "json" {
        tracing_subscriber::registry()
            .with(filter)
            .with(fmt::layer().json())
            .init();
    } else {
        tracing_subscriber::registry()
            .with(filter)
            .with(fmt::layer())
            .init();
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn credential_paths_are_suppressed() {
        for path in [
            "/api/ws",
            "/api/ws?token=abc",
            "/api/ws-other",
            "/api/ws/",
            "/api/v1/ping/secret-token",
            "/api/v1/ingest/secret-token",
            "/api/v1/oncall/calendar/secret-token/ics",
            "/api/v1/public/dashboards/secret-token",
            "/api/v1/status/my-org/unsubscribe?token=abc",
            "/api/v1/status/my-org/unsubscribe/",
            "/api/v1/status/my-org/subscribe/confirm?token=abc",
            "/api/v1/public/status/my-org/unsubscribe/secret-token",
            "/api/v1/public/status/my-org/unsubscribe/",
            "/api/v1/auth/oidc/callback?code=abc",
            "/api/v1/ping/%73ecret-token",
        ] {
            assert!(is_credential_path(path), "{path} must be suppressed");
        }
    }

    #[test]
    fn ordinary_paths_keep_logging() {
        for path in [
            "/api/health",
            "/api/v1/status/my-org",
            "/api/v1/status/my-org/subscribe",
            "/api/v1/status-subscribers",
            "/api/v1/dashboards/123",
            "/api/v1/auth/me",
            "/api/ws2",
            "/api/v1/status//unsubscribe",
            "/api/v1/public/status/my-org/unsubscribe",
        ] {
            assert!(!is_credential_path(path), "{path} must keep logging");
        }
    }
}
