//! Configuration skeleton for the Rust service (Phase 0).
//!
//! Reads the same env keys as `backend/app/core/config.py` for the keys
//! this crate consults today, plus the Rust-only keys documented in
//! `.env.example` (`RUST_BIND`, `RUST_API_PREFIXES`). Full settings parity
//! (all 103 Python keys, `SECRET_KEY` strength validation, wildcard-CORS
//! rejection) lands in Phase 1; nothing here fails startup on a missing
//! optional key, and no secret is ever defaulted to a usable value.

use std::net::SocketAddr;

use crate::core::ssrf::SsrfConfig;

pub const DEFAULT_BIND: &str = "0.0.0.0:8100";

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Config {
    /// Listen address from `RUST_BIND`.
    pub bind: SocketAddr,
    /// Comma-separated nginx prefixes routed to Rust (from
    /// `RUST_API_PREFIXES`). Empty in Phase 0: nothing is routed.
    pub api_prefixes: Vec<String>,
    /// `DATABASE_URL` — consumed by later phases; not dialed in Phase 0.
    pub database_url: Option<String>,
    /// `REDIS_URL` — consumed by later phases; not dialed in Phase 0.
    pub redis_url: Option<String>,
    /// `SECRET_KEY` — shared with the Python stack; never logged.
    pub secret_key: Option<String>,
    /// SSRF guard posture from `SSRF_ALLOW_PRIVATE_TARGETS` /
    /// `SSRF_ALLOWED_HOSTS`, mirroring `app.core.config`.
    pub ssrf: SsrfConfig,
}

impl Default for Config {
    fn default() -> Self {
        Self {
            bind: DEFAULT_BIND
                .parse()
                .expect("DEFAULT_BIND is a valid SocketAddr"),
            api_prefixes: Vec::new(),
            database_url: None,
            redis_url: None,
            secret_key: None,
            ssrf: SsrfConfig::default(),
        }
    }
}

impl Config {
    /// Build from the process environment, falling back to safe defaults.
    pub fn from_env() -> Self {
        let mut cfg = Self::default();
        if let Ok(bind) = std::env::var("RUST_BIND") {
            if let Ok(addr) = bind.trim().parse::<SocketAddr>() {
                cfg.bind = addr;
            }
        }
        if let Ok(raw) = std::env::var("RUST_API_PREFIXES") {
            cfg.api_prefixes = raw
                .split(',')
                .map(str::trim)
                .filter(|p| !p.is_empty())
                .map(ToString::to_string)
                .collect();
        }
        cfg.database_url = std::env::var("DATABASE_URL").ok().filter(|v| !v.is_empty());
        cfg.redis_url = std::env::var("REDIS_URL").ok().filter(|v| !v.is_empty());
        cfg.secret_key = std::env::var("SECRET_KEY").ok().filter(|v| !v.is_empty());
        cfg.ssrf = SsrfConfig::from_env();
        cfg
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn defaults_are_unrouted_and_loopback_safe() {
        let cfg = Config::default();
        assert_eq!(cfg.bind.to_string(), DEFAULT_BIND);
        assert!(cfg.api_prefixes.is_empty());
        assert!(!cfg.ssrf.allow_private_targets);
        assert!(cfg.ssrf.allowed_hosts.is_empty());
    }
}
