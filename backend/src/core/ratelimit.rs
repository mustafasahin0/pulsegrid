//! Redis-backed fixed-window rate limiting, ported from
//! `backend/app/core/ratelimit.py`.
//!
//! Covers the auth surface (`/api/v1/auth*`, key `auth:{client_ip}`)
//! and the issue-#189 ping family (`ping:token:{sha256}` /
//! `ping:ip:{client_ip}`, checked via `check_with_limit`); the
//! status/ingest key families land with their routers. Every Redis error fails open — a Redis blip must never
//! block authentication: while the 30s circuit breaker is open (or when
//! no `REDIS_URL` is configured) checks return `Allowed` without
//! incrementing, exactly like `RedisRateLimiter.hit` returning
//! `(True, 0)`. There is deliberately no in-memory denial fallback —
//! Python's limiter has none either.
//!
//! Client-IP resolution honours `X-Forwarded-For` only from trusted
//! proxies, walking the chain from the right for the first untrusted
//! hop, so a spoofed header cannot mint a fresh rate-limit bucket.

use std::collections::HashMap;
use std::net::IpAddr;
use std::sync::{Mutex, RwLock};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use redis::{AsyncCommands, Client};
use tokio::time::timeout;

use crate::config::Config;

/// How long the fail-open breaker stays open after a Redis failure.
const DOWN_SECONDS: u64 = 30;
/// Per-command timeout so a wedged Redis cannot stall requests.
const REDIS_TIMEOUT: Duration = Duration::from_secs(1);
/// Key prefix shared with the Python limiter, so both stacks count
/// against the same windows when traffic is split.
const KEY_PREFIX: &str = "pulsegrid:ratelimit:";

/// Outcome of a rate-limit check.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum LimitDecision {
    Allowed,
    Denied { retry_after: u64 },
}

fn now_unix() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0)
}

fn window_for(window_seconds: i64, now: u64) -> u64 {
    if window_seconds <= 0 {
        return now;
    }
    now / (window_seconds as u64)
}

fn retry_after(window_seconds: i64, now: u64) -> u64 {
    if window_seconds <= 0 {
        return 1;
    }
    let w = window_seconds as u64;
    w - (now % w)
}

/// Fixed-window counter over an in-memory map, keyed by
/// `{key}:{window}`. Port of `InMemoryRateLimiter`.
#[derive(Debug, Default)]
pub struct InMemoryRateLimiter {
    counts: Mutex<HashMap<String, i64>>,
}

impl InMemoryRateLimiter {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn check(&self, key: &str, limit: i64, window_seconds: i64) -> LimitDecision {
        let now = now_unix();
        let bucket = format!("{key}:{}", window_for(window_seconds, now));
        let mut counts = self.counts.lock().unwrap_or_else(|e| e.into_inner());
        let count = counts.entry(bucket).or_insert(0);
        *count += 1;
        if *count > limit {
            LimitDecision::Denied {
                retry_after: retry_after(window_seconds, now),
            }
        } else {
            LimitDecision::Allowed
        }
    }
}

/// Redis fixed-window limiter with a 30s fail-open circuit breaker.
/// Port of `RedisRateLimiter`.
pub struct RedisRateLimiter {
    url: Option<String>,
    limit: i64,
    window_seconds: i64,
    down_until: RwLock<Option<Instant>>,
}

impl RedisRateLimiter {
    pub fn new(config: &Config) -> Self {
        Self {
            url: config.redis_url.clone(),
            limit: config.rate_limit_auth_per_minute,
            window_seconds: config.rate_limit_window_seconds,
            down_until: RwLock::new(None),
        }
    }

    fn breaker_open(&self) -> bool {
        self.down_until
            .read()
            .map(|g| g.is_some_and(|until| Instant::now() < until))
            .unwrap_or(false)
    }

    fn trip_breaker(&self) {
        if let Ok(mut guard) = self.down_until.write() {
            *guard = Some(Instant::now() + Duration::from_secs(DOWN_SECONDS));
        }
    }

    pub async fn check(&self, key: &str) -> LimitDecision {
        self.check_with_limit(key, self.limit).await
    }

    /// Like [`Self::check`] but with an explicit per-key-family limit,
    /// for the issue-#189 ping buckets (per-token vs per-IP policies).
    pub async fn check_with_limit(&self, key: &str, limit: i64) -> LimitDecision {
        let Some(url) = &self.url else {
            // No Redis configured: fail open, never deny.
            return LimitDecision::Allowed;
        };
        if self.breaker_open() {
            // Breaker open: allow without incrementing (Python returns
            // `(True, 0)` and skips the INCR while down).
            return LimitDecision::Allowed;
        }
        let now = now_unix();
        let redis_key = format!("{KEY_PREFIX}{key}:{}", window_for(self.window_seconds, now));
        let outcome = timeout(REDIS_TIMEOUT, self.increment(url, &redis_key)).await;
        match outcome {
            Ok(Ok(count)) => {
                if count == 1 {
                    let _ = timeout(REDIS_TIMEOUT, self.expire(url, &redis_key)).await;
                }
                if count > limit {
                    LimitDecision::Denied {
                        retry_after: retry_after(self.window_seconds, now),
                    }
                } else {
                    LimitDecision::Allowed
                }
            }
            _ => {
                // Any Redis failure fails open: trip the breaker and
                // allow this (and the next 30s of) request(s).
                self.trip_breaker();
                LimitDecision::Allowed
            }
        }
    }

    async fn increment(&self, url: &str, key: &str) -> redis::RedisResult<i64> {
        let client = Client::open(url)?;
        let mut conn = client.get_multiplexed_async_connection().await?;
        conn.incr::<_, i64, i64>(key, 1).await
    }

    async fn expire(&self, url: &str, key: &str) -> redis::RedisResult<bool> {
        let client = Client::open(url)?;
        let mut conn = client.get_multiplexed_async_connection().await?;
        conn.expire::<_, bool>(key, (self.window_seconds * 2).max(1))
            .await
    }
}

/// Liveness probe mirroring Python's `PING` in `/api/ready`. Any
/// failure (no URL, connect error, timeout) reports down; the caller
/// treats Redis as fail-open (readiness depends only on the database).
pub async fn redis_up(redis_url: Option<&str>) -> bool {
    let Some(url) = redis_url else {
        return false;
    };
    let probe = async {
        let client = Client::open(url).ok()?;
        let mut conn = client.get_multiplexed_async_connection().await.ok()?;
        let pong: String = redis::cmd("PING").query_async(&mut conn).await.ok()?;
        Some(pong.eq_ignore_ascii_case("PONG"))
    };
    timeout(Duration::from_secs(2), probe)
        .await
        .ok()
        .flatten()
        .unwrap_or(false)
}

/// True when `host` is a trusted proxy per `TRUSTED_PROXY_HOSTS`:
/// `*`, an exact string match (hostname entries such as `lb.internal`
/// are matched verbatim, before any IP parsing), or an IP inside a
/// configured CIDR range. Port of `_is_trusted_proxy`.
pub fn is_trusted_proxy(host: &str, trusted: &[String]) -> bool {
    if trusted.iter().any(|entry| entry.trim() == host) {
        return true;
    }
    let Ok(addr) = host.parse::<IpAddr>() else {
        return false;
    };
    trusted.iter().any(|entry| entry_matches(entry, addr))
}

fn entry_matches(entry: &str, addr: IpAddr) -> bool {
    let entry = entry.trim();
    if entry == "*" {
        return true;
    }
    match entry.split_once('/') {
        None => entry.parse::<IpAddr>().map(|a| a == addr).unwrap_or(false),
        Some((network, prefix)) => {
            let Ok(prefix_len) = prefix.parse::<u32>() else {
                return false;
            };
            match (network.parse::<IpAddr>(), addr) {
                (Ok(IpAddr::V4(net)), IpAddr::V4(host)) => {
                    prefix_len <= 32 && cidr_contains(net, prefix_len, host)
                }
                (Ok(IpAddr::V6(net)), IpAddr::V6(host)) => {
                    prefix_len <= 128 && cidr_contains(net, prefix_len, host)
                }
                _ => false,
            }
        }
    }
}

/// Widen a v4/v6 address into a `u128` for CIDR mask comparison.
/// `u128: From<Ipv4Addr>` does not exist in std, so v4 goes through
/// `u32::from` first.
trait AddrU128 {
    fn to_u128(self) -> u128;
}

impl AddrU128 for std::net::Ipv4Addr {
    fn to_u128(self) -> u128 {
        u32::from(self) as u128
    }
}

impl AddrU128 for std::net::Ipv6Addr {
    fn to_u128(self) -> u128 {
        u128::from(self)
    }
}

fn cidr_contains<Addr>(network: Addr, prefix_len: u32, host: Addr) -> bool
where
    Addr: Copy + AddrU128,
{
    let net = network.to_u128();
    let host = host.to_u128();
    if prefix_len == 0 {
        return true;
    }
    let bits = if size_of::<Addr>() == 4 { 32 } else { 128 };
    let mask = u128::MAX << (bits - prefix_len);
    (net & mask) == (host & mask)
}

/// Resolve the client IP for rate limiting, honouring
/// `X-Forwarded-For` only from trusted proxies. Port of `_client_ip`.
pub fn resolve_client_ip(
    peer: Option<IpAddr>,
    forwarded_for: Option<&str>,
    trusted: &[String],
) -> String {
    let Some(peer) = peer else {
        return "unknown".to_string();
    };
    if !is_trusted_proxy(&peer.to_string(), trusted) {
        return peer.to_string();
    }
    let hops: Vec<&str> = forwarded_for
        .unwrap_or_default()
        .split(',')
        .map(str::trim)
        .filter(|p| !p.is_empty())
        .collect();
    for hop in hops.iter().rev() {
        if !is_trusted_proxy(hop, trusted) {
            return hop.to_string();
        }
    }
    hops.first()
        .map(ToString::to_string)
        .unwrap_or_else(|| peer.to_string())
}

#[cfg(test)]
mod tests {
    use std::net::{Ipv4Addr, Ipv6Addr};

    use super::*;

    #[test]
    fn in_memory_limiter_enforces_fixed_window() {
        let limiter = InMemoryRateLimiter::new();
        assert_eq!(limiter.check("auth:1.2.3.4", 2, 60), LimitDecision::Allowed);
        assert_eq!(limiter.check("auth:1.2.3.4", 2, 60), LimitDecision::Allowed);
        match limiter.check("auth:1.2.3.4", 2, 60) {
            LimitDecision::Denied { retry_after } => {
                assert!((1..=60).contains(&retry_after))
            }
            other => panic!("expected denial, got {other:?}"),
        }
        assert_eq!(limiter.check("auth:5.6.7.8", 2, 60), LimitDecision::Allowed);
    }

    #[test]
    fn trusted_proxy_matching() {
        let trusted = vec!["172.16.0.0/12".into(), "10.1.2.3".into()];
        assert!(is_trusted_proxy("172.16.5.4", &trusted));
        assert!(is_trusted_proxy("172.31.255.255", &trusted));
        assert!(!is_trusted_proxy("172.32.0.1", &trusted));
        assert!(is_trusted_proxy("10.1.2.3", &trusted));
        assert!(!is_trusted_proxy("10.1.2.4", &trusted));
        assert!(!is_trusted_proxy("not-an-ip", &trusted));
        assert!(is_trusted_proxy("1.2.3.4", &["*".into()]));
        // Hostname entries match verbatim (Python's `host in trusted`).
        let hosts = vec!["lb.internal".into(), "172.16.0.0/12".into()];
        assert!(is_trusted_proxy("lb.internal", &hosts));
        assert!(!is_trusted_proxy("lb.internal.evil.example", &hosts));
        // IPv6 CIDR
        let v6 = vec!["fd00::/8".into()];
        assert!(is_trusted_proxy("fd12::1", &v6));
        assert!(!is_trusted_proxy("fe80::1", &v6));
    }

    #[test]
    fn client_ip_walks_forwarded_chain_from_right() {
        let trusted = vec!["172.16.0.0/12".into()];
        // Untrusted peer: XFF is client-supplied, ignore it.
        assert_eq!(
            resolve_client_ip(
                Some("203.0.113.9".parse().unwrap()),
                Some("1.1.1.1"),
                &trusted
            ),
            "203.0.113.9"
        );
        // Trusted peer, XFF [spoofed, real, proxy-hop]: first untrusted from the right.
        assert_eq!(
            resolve_client_ip(
                Some("172.16.0.5".parse().unwrap()),
                Some("9.9.9.9, 203.0.113.7, 172.16.0.6"),
                &trusted,
            ),
            "203.0.113.7"
        );
        // All hops trusted: left-most entry.
        assert_eq!(
            resolve_client_ip(
                Some("172.16.0.5".parse().unwrap()),
                Some("172.16.0.6, 172.16.0.7"),
                &trusted,
            ),
            "172.16.0.6"
        );
        // No peer.
        assert_eq!(
            resolve_client_ip(None, Some("1.1.1.1"), &trusted),
            "unknown"
        );
    }

    #[test]
    fn ipv4_ipv6_cidr_helper_smoke() {
        let _ = cidr_contains(Ipv4Addr::new(10, 0, 0, 0), 8, Ipv4Addr::new(10, 9, 9, 9));
        let _ = cidr_contains(Ipv6Addr::LOCALHOST, 128, Ipv6Addr::LOCALHOST);
        assert!(cidr_contains(
            Ipv4Addr::new(10, 0, 0, 0),
            0,
            Ipv4Addr::new(1, 2, 3, 4)
        ));
    }
}
