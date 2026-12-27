//! SSRF guard port of `backend/app/core/ssrf.py` (issue #62 / #96).
//!
//! Behaviour mirrors the Python module: literal IP obfuscation
//! (decimal / hex / octal / shorthand forms), localhost and internal
//! suffixes, single-label hostnames, resolution to any non-public
//! address, and DNS `A`/`AAAA` answer re-assessment. Save-time checks
//! fail open on DNS errors (connect-time checks fail closed); error
//! messages never quote the destination URL or host where the Python
//! module deliberately avoids it (issue #89).
//!
//! Differences from Python, by design: resolution is injected through
//! [`Resolver`] so tests stub DNS exactly like the Python suite stubs
//! `socket.getaddrinfo`; [`SsrfConfig`] is passed explicitly instead of
//! reading a module-level `settings` singleton. `pin_http_url` /
//! `validated_tcp_ip` are async and resolve on a blocking thread.

use std::net::{IpAddr, Ipv4Addr, Ipv6Addr, ToSocketAddrs};
use std::str::FromStr;
use thiserror::Error;

#[derive(Debug, Error, PartialEq, Eq)]
#[error("SSRF guard: {0}")]
pub struct SsrfBlocked(String);

impl SsrfBlocked {
    fn new(msg: impl Into<String>) -> Self {
        Self(msg.into())
    }
}

/// Operator escape hatches, mirroring `SSRF_ALLOW_PRIVATE_TARGETS` and
/// `SSRF_ALLOWED_HOSTS` in `backend/app/core/config.py`.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct SsrfConfig {
    pub allow_private_targets: bool,
    pub allowed_hosts: Vec<String>,
}

impl SsrfConfig {
    pub fn from_env() -> Self {
        let allow = std::env::var("SSRF_ALLOW_PRIVATE_TARGETS")
            .map(|v| {
                matches!(
                    v.trim().to_ascii_lowercase().as_str(),
                    "1" | "t" | "true" | "y" | "yes" | "on"
                )
            })
            .unwrap_or(false);
        let hosts = std::env::var("SSRF_ALLOWED_HOSTS")
            .unwrap_or_default()
            .split(',')
            .map(|p| {
                p.trim()
                    .to_ascii_lowercase()
                    .trim_end_matches('.')
                    .to_string()
            })
            .filter(|p| !p.is_empty())
            .collect();
        Self {
            allow_private_targets: allow,
            allowed_hosts: hosts,
        }
    }

    fn host_opted_out(&self, host: &str) -> bool {
        if self.allow_private_targets {
            return true;
        }
        if self.allowed_hosts.iter().any(|h| h == host) {
            return true;
        }
        self.allowed_hosts
            .iter()
            .any(|entry| entry.starts_with("*.") && host.ends_with(&entry[1..]))
    }
}

/// Resolves a host to IP addresses. Implementations must not return
/// non-IP values; errors represent DNS failure.
pub trait Resolver {
    fn resolve(&self, host: &str, port: Option<u16>) -> Result<Vec<IpAddr>, String>;
}

/// Default resolver backed by the system resolver (`ToSocketAddrs`).
#[derive(Debug, Default, Clone, Copy)]
pub struct SystemResolver;

impl Resolver for SystemResolver {
    fn resolve(&self, host: &str, port: Option<u16>) -> Result<Vec<IpAddr>, String> {
        let addrs = (host, port.unwrap_or(0))
            .to_socket_addrs()
            .map_err(|e| e.to_string())?;
        let mut ips = Vec::new();
        let mut seen = Vec::new();
        for addr in addrs {
            let ip = unwrap(addr.ip());
            if !seen.contains(&ip) {
                seen.push(ip);
                ips.push(ip);
            }
        }
        Ok(ips)
    }
}

const BLOCKED_SUFFIXES: [&str; 5] = [
    ".localhost",
    ".local",
    ".internal",
    ".intranet",
    ".home.arpa",
];

fn unwrap(ip: IpAddr) -> IpAddr {
    if let IpAddr::V6(v6) = ip {
        if let Some(v4) = v6.to_ipv4_mapped() {
            return IpAddr::V4(v4);
        }
    }
    ip
}

fn is_public(ip: IpAddr) -> bool {
    let ip = unwrap(ip);
    match ip {
        IpAddr::V4(v4) => ipv4_is_public(v4),
        IpAddr::V6(v6) => ipv6_is_public(v6),
    }
}

/// Mirror of Python `ipaddress.ip_address(...).is_global` for the IANA
/// special-registry ranges it exercises (CGNAT, documentation ranges,
/// reserved, etc.). Python's quirk that multicast counts as global is
/// preserved; every range the Python tests treat as non-public is
/// blocked here.
fn ipv4_is_public(v4: Ipv4Addr) -> bool {
    let o = v4.octets();
    if o[0] == 0 || o[0] == 10 || o[0] == 127 || o[0] >= 240 {
        return false; // 0/8, 10/8, 127/8, 240/4 (incl. broadcast)
    }
    if o[0] == 100 && (o[1] & 0xC0) == 0x40 {
        return false; // 100.64.0.0/10 CGNAT
    }
    if o[0] == 169 && o[1] == 254 {
        return false; // 169.254.0.0/16 link-local (cloud metadata)
    }
    if o[0] == 172 && (o[1] & 0xF0) == 0x10 {
        return false; // 172.16.0.0/12
    }
    if o[0] == 192 && o[1] == 168 {
        return false; // 192.168.0.0/16 private
    }
    if o[0] == 192 && o[1] == 0 && o[2] == 0 && o[3] != 9 && o[3] != 10 {
        // 192.0.0.0/24 only (192.0.1.0/24 and above are global), except
        // 192.0.0.9 and 192.0.0.10, which Python's is_global reports
        // as global (IANA special-use addresses).
        return false;
    }
    if o[0] == 192 && o[1] == 0 && o[2] == 2 {
        return false; // 192.0.2.0/24 TEST-NET-1
    }
    if o[0] == 198 && (o[1] == 18 || o[1] == 19) {
        return false; // 198.18.0.0/15 benchmarking
    }
    if o[0] == 198 && o[1] == 51 && o[2] == 100 {
        return false; // 198.51.100.0/24 TEST-NET-2
    }
    if o[0] == 203 && o[1] == 0 && o[2] == 113 {
        return false; // 203.0.113.0/24 TEST-NET-3
    }
    true
}

fn ipv6_is_public(v6: Ipv6Addr) -> bool {
    let s = v6.segments();
    if v6.is_loopback() || v6.is_unspecified() || v6.is_unicast_link_local() {
        return false;
    }
    if s[0] & 0xFE00 == 0xFC00 {
        return false; // fc00::/7 unique-local (fc00..=fdff)
    }
    if s[0] == 0x2001 && s[1] == 0x0DB8 {
        return false; // 2001:db8::/32 documentation
    }
    if s[0] == 0x2001 {
        // Empirically probed against Python `ipaddress.is_global`:
        // 2001::/32 (Teredo), 2001:2::/48 (benchmarking),
        // 2001:4::/29 through 2001:1f::/32 and 2001:40::/28 through
        // 2001:1ff::/32 are non-global, as is the whole 2001:1::/48
        // except the PCP anycast addresses ::1 and ::2.
        if s[1] == 0 || s[1] == 0x0002 || (0x0004..=0x001F).contains(&s[1]) {
            return false;
        }
        if s[1] == 0x0001 {
            let middle_zero = s[2..7].iter().all(|seg| *seg == 0);
            if !(middle_zero && (s[7] == 1 || s[7] == 2)) {
                return false;
            }
        }
        if (0x0040..=0x01FF).contains(&s[1]) {
            return false;
        }
    }
    if s[0] == 0x3FFF && s[1] & 0xF000 == 0 {
        return false; // 3fff::/20 documentation
    }
    if s[0] == 0x2002 {
        return false; // 2002::/16 Teredo
    }
    if s[0] == 0x0064 && s[1] == 0xFF9B && s[2] == 0x0001 {
        return false; // 64:ff9b:1::/48 local-use NAT64
    }
    if s[0] == 0x0100 && s[1] == 0 && s[2] == 0 && s[3] == 0 {
        return false; // 100::/64 discard-only (not 100::/16)
    }
    true
}

fn parse_numeric_part(part: &str) -> Option<u64> {
    if let Some(hex) = part.strip_prefix("0x").or_else(|| part.strip_prefix("0X")) {
        if hex.is_empty() || !hex.chars().all(|c| c.is_ascii_hexdigit()) {
            return None;
        }
        return u64::from_str_radix(hex, 16).ok();
    }
    if part.len() > 1 && part.starts_with('0') && part.bytes().all(|b| b.is_ascii_digit()) {
        // Octal; Python rejects digits 8/9 via int(part, 8) ValueError.
        return part.bytes().try_fold(0u64, |acc, b| {
            let d = b - b'0';
            if d > 7 {
                None
            } else {
                Some(acc * 8 + u64::from(d))
            }
        });
    }
    if !part.is_empty() && part.bytes().all(|b| b.is_ascii_digit()) {
        return part.parse::<u64>().ok();
    }
    None
}

fn is_numeric_part(part: &str) -> bool {
    if let Some(hex) = part.strip_prefix("0x").or_else(|| part.strip_prefix("0X")) {
        return !hex.is_empty() && hex.chars().all(|c| c.is_ascii_hexdigit());
    }
    !part.is_empty() && part.bytes().all(|b| b.is_ascii_digit())
}

fn literal_ip(host: &str) -> Result<Option<IpAddr>, SsrfBlocked> {
    // Url::host_str() keeps IPv6 brackets ("[2606:4700::1]"); Python's
    // urlparse().hostname strips them. Unbracket before parsing.
    let host = host.trim_start_matches('[').trim_end_matches(']');
    if let Ok(ip) = IpAddr::from_str(host) {
        return Ok(Some(unwrap(ip)));
    }
    let parts: Vec<&str> = host.split('.').collect();
    if !parts.iter().all(|p| is_numeric_part(p)) {
        return Ok(None);
    }
    let values: Vec<u64> = parts
        .iter()
        .map(|p| parse_numeric_part(p))
        .collect::<Option<Vec<_>>>()
        .ok_or_else(|| SsrfBlocked::new(format!("invalid numeric host {host:?}")))?;
    let invalid = || SsrfBlocked::new(format!("invalid numeric host {host:?}"));
    let v4: u32 = match values.len() {
        1 => {
            if values[0] > 0xFFFF_FFFF {
                return Err(invalid());
            }
            values[0] as u32
        }
        2 => {
            if values[0] > 0xFF || values[1] > 0xFF_FFFF {
                return Err(invalid());
            }
            ((values[0] as u32) << 24) | (values[1] as u32)
        }
        3 => {
            if values[0] > 0xFF || values[1] > 0xFF || values[2] > 0xFFFF {
                return Err(invalid());
            }
            ((values[0] as u32) << 24) | ((values[1] as u32) << 16) | (values[2] as u32)
        }
        4 => {
            if values.iter().any(|v| *v > 0xFF) {
                return Err(invalid());
            }
            ((values[0] as u32) << 24)
                | ((values[1] as u32) << 16)
                | ((values[2] as u32) << 8)
                | (values[3] as u32)
        }
        _ => return Err(invalid()),
    };
    Ok(Some(IpAddr::V4(Ipv4Addr::from(v4))))
}

fn clean_host(host: &str) -> String {
    host.trim()
        .to_ascii_lowercase()
        .trim_end_matches('.')
        .to_string()
}

fn syntax_block(host: &str) -> Option<String> {
    if host.is_empty() {
        return Some("empty host".to_string());
    }
    if host == "localhost" || BLOCKED_SUFFIXES.iter().any(|s| host.ends_with(s)) {
        return Some(format!("local hostname {host:?} is not allowed"));
    }
    if !host.contains('.') {
        return Some(format!("single-label hostname {host:?} is not allowed"));
    }
    None
}

fn assess_host(
    cfg: &SsrfConfig,
    resolver: &dyn Resolver,
    host: &str,
    port: Option<u16>,
    fail_on_dns_error: bool,
) -> Result<Vec<IpAddr>, SsrfBlocked> {
    let host = clean_host(host);
    if cfg.host_opted_out(&host) {
        return Ok(Vec::new());
    }
    if let Some(literal) = literal_ip(&host)? {
        if !is_public(literal) {
            return Err(SsrfBlocked::new(format!(
                "target {host:?} is a non-public address"
            )));
        }
        return Ok(vec![literal]);
    }
    if let Some(reason) = syntax_block(&host) {
        return Err(SsrfBlocked::new(reason));
    }
    let ips = match resolver.resolve(&host, port) {
        Ok(ips) => ips,
        Err(_) if fail_on_dns_error => {
            return Err(SsrfBlocked::new(format!("cannot resolve host {host:?}")))
        }
        // Save time: an unresolvable-yet hostname is allowed; the
        // connect-time check is authoritative. Represented by an
        // empty result, matching Python's `return []`.
        Err(_) => return Ok(Vec::new()),
    };
    if ips.is_empty() {
        if fail_on_dns_error {
            return Err(SsrfBlocked::new(format!("cannot resolve host {host:?}")));
        }
        return Ok(Vec::new());
    }
    if ips.iter().any(|ip| !is_public(*ip)) {
        return Err(SsrfBlocked::new(format!(
            "host {host:?} resolves to a non-public address"
        )));
    }
    Ok(ips)
}

fn parse_url(url: &str, schemes: &[&str]) -> Result<url::Url, SsrfBlocked> {
    // urlparse treats a single-slash destination (http:/<token>/hook) as
    // having no host; WHATWG parsing would instead promote the path
    // segment to a host and leak it into a block reason. Require the
    // scheme:// form up front, mirroring the Python branch that yields
    // the generic "invalid URL" / "no host" messages.
    if !url.split_once("://").is_some_and(|(scheme, _)| {
        !scheme.is_empty()
            && scheme
                .chars()
                .next()
                .is_some_and(|c| c.is_ascii_alphabetic())
            && scheme
                .chars()
                .all(|c| c.is_ascii_alphanumeric() || matches!(c, '+' | '-' | '.'))
    }) {
        return Err(SsrfBlocked::new(
            "invalid URL (malformed, or port out of range)",
        ));
    }
    let parsed = url::Url::parse(url).map_err(|_| {
        // Issue #89: never quote the destination URL in a guard message.
        SsrfBlocked::new("invalid URL (malformed, or port out of range)")
    })?;
    if !schemes
        .iter()
        .any(|s| parsed.scheme().eq_ignore_ascii_case(s))
    {
        return Err(SsrfBlocked::new(format!(
            "URL scheme is not allowed (expected {})",
            schemes.join("/")
        )));
    }
    if parsed.host().is_none() {
        return Err(SsrfBlocked::new("URL has no host"));
    }
    Ok(parsed)
}

/// Save-time SSRF validation for an http(s) URL. Raises [`SsrfBlocked`].
pub fn validate_http_url(
    cfg: &SsrfConfig,
    resolver: &dyn Resolver,
    url: &str,
) -> Result<(), SsrfBlocked> {
    if cfg.allow_private_targets {
        return Ok(());
    }
    let parsed = parse_url(url, &["http", "https"])?;
    let host = parsed.host_str().unwrap_or_default().to_string();
    let port = parsed.port();
    assess_host(cfg, resolver, &host, port, false).map(|_| ())
}

/// Save-time SSRF validation for a bare host.
pub fn validate_host(
    cfg: &SsrfConfig,
    resolver: &dyn Resolver,
    host: &str,
    port: Option<u16>,
) -> Result<(), SsrfBlocked> {
    assess_host(cfg, resolver, host, port, false).map(|_| ())
}

/// Save-time SSRF validation for a `host:port` target.
pub fn validate_tcp_target(
    cfg: &SsrfConfig,
    resolver: &dyn Resolver,
    target: &str,
) -> Result<(), SsrfBlocked> {
    if cfg.allow_private_targets {
        return Ok(());
    }
    let (host, port_str) = target
        .rsplit_once(':')
        .ok_or_else(|| SsrfBlocked::new(format!("TCP target {target:?} is not host:port")))?;
    let port: u16 = port_str
        .parse()
        .map_err(|_| SsrfBlocked::new(format!("TCP target {target:?} has an invalid port")))?;
    if port == 0 {
        return Err(SsrfBlocked::new(format!(
            "TCP target {target:?} port out of range"
        )));
    }
    let host = host.trim().trim_start_matches('[').trim_end_matches(']');
    assess_host(cfg, resolver, host, Some(port), false).map(|_| ())
}

/// Save-time SSRF validation for a DNS monitor target (issue #96).
pub fn validate_dns_hostname(
    cfg: &SsrfConfig,
    resolver: &dyn Resolver,
    target: &str,
) -> Result<(), SsrfBlocked> {
    if cfg.allow_private_targets {
        return Ok(());
    }
    let mut host = target.trim().to_string();
    if let Some((_, rest)) = host.split_once("://") {
        host = rest.to_string();
    }
    host = host.split('/').next().unwrap_or_default().to_string();
    if host.is_empty()
        || host
            .chars()
            .any(|c| "?#@:[]\\".contains(c) || c.is_whitespace())
    {
        return Err(SsrfBlocked::new("DNS target is not a bare hostname"));
    }
    assess_host(cfg, resolver, &host, None, false).map(|_| ())
}

fn bracket_host(host: &str) -> String {
    if host.contains(':') && !host.starts_with('[') {
        format!("[{host}]")
    } else {
        host.to_string()
    }
}

/// Connect-time validation + DNS pinning (async; resolution on a
/// blocking thread). Returns `(url_to_request, host_header, sni)`.
pub async fn pin_http_url(
    cfg: &SsrfConfig,
    url: &str,
) -> Result<(String, Option<String>, Option<String>), SsrfBlocked> {
    let parsed = parse_url(url, &["http", "https"])?;
    let raw_host = parsed.host_str().unwrap_or_default().to_string();
    let host = clean_host(&raw_host);
    if cfg.host_opted_out(&host) {
        return Ok((url.to_string(), None, None));
    }
    let port = parsed.port();
    let cfg_owned = cfg.clone();
    let host_for_resolve = host.clone();
    let ips = tokio::task::spawn_blocking(move || {
        assess_host(&cfg_owned, &SystemResolver, &host_for_resolve, port, true)
    })
    .await
    .map_err(|_| SsrfBlocked::new("cannot resolve host"))??;
    let pinned_ip = ips
        .first()
        .copied()
        .ok_or_else(|| SsrfBlocked::new(format!("cannot resolve host {host:?}")))?;
    let mut pinned = parsed.clone();
    let netloc_host: String = match pinned_ip {
        IpAddr::V6(v6) => format!("[{v6}]"),
        IpAddr::V4(v4) => v4.to_string(),
    };
    pinned
        .set_host(Some(&netloc_host))
        .map_err(|_| SsrfBlocked::new("invalid URL (malformed, or port out of range)"))?;
    // `set_host` preserves userinfo in `pinned`; `url` already
    // IDNA-encodes domain hosts on parse, and bracket_host is the
    // correct wire form for literal IPv6 hosts.
    let mut host_header = bracket_host(&host);
    let default_port = if parsed.scheme() == "https" { 443 } else { 80 };
    if let Some(p) = port {
        if p != default_port {
            host_header.push_str(&format!(":{p}"));
        }
    }
    let sni = if parsed.scheme() == "https" {
        Some(host)
    } else {
        None
    };
    Ok((pinned.to_string(), Some(host_header), sni))
}

/// Connect-time validation for a TCP target; returns the IP to dial.
pub async fn validated_tcp_ip(
    cfg: &SsrfConfig,
    host: &str,
    port: u16,
) -> Result<String, SsrfBlocked> {
    let cleaned = clean_host(host);
    let bare = cleaned
        .trim_start_matches('[')
        .trim_end_matches(']')
        .to_string();
    if cfg.host_opted_out(&bare) {
        return Ok(bare);
    }
    let cfg_owned = cfg.clone();
    let bare_for_resolve = bare.clone();
    let ips = tokio::task::spawn_blocking(move || {
        assess_host(
            &cfg_owned,
            &SystemResolver,
            &bare_for_resolve,
            Some(port),
            true,
        )
    })
    .await
    .map_err(|_| SsrfBlocked::new("cannot resolve host"))??;
    ips.first()
        .map(|ip| ip.to_string())
        .ok_or_else(|| SsrfBlocked::new(format!("cannot resolve host {bare:?}")))
}

/// Check-time SSRF validation for a DNS monitor lookup (issue #96).
/// Pure computation over the answers the resolver already returned.
pub fn assess_dns_resolution(
    cfg: &SsrfConfig,
    host: &str,
    record_type: &str,
    answers: &[String],
) -> Result<(), SsrfBlocked> {
    let cleaned = clean_host(host);
    if cfg.host_opted_out(&cleaned) {
        return Ok(());
    }
    if let Some(literal) = literal_ip(&cleaned)? {
        if !is_public(literal) {
            return Err(SsrfBlocked::new(format!(
                "DNS target {cleaned:?} is a non-public address"
            )));
        }
        return Ok(());
    }
    if let Some(reason) = syntax_block(&cleaned) {
        return Err(SsrfBlocked::new(reason));
    }
    let rtype = record_type.to_ascii_uppercase();
    if !matches!(rtype.as_str(), "A" | "AAAA") {
        return Ok(());
    }
    for answer in answers {
        let ip = answer.trim().parse::<IpAddr>().map(unwrap).map_err(|_| {
            SsrfBlocked::new(format!(
                "DNS {rtype} answer for {cleaned:?} is not an address"
            ))
        })?;
        if !is_public(ip) {
            return Err(SsrfBlocked::new(format!(
                "DNS {rtype} answer for {cleaned:?} is a non-public address"
            )));
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::HashMap;

    fn strict() -> SsrfConfig {
        SsrfConfig::default()
    }

    /// Stub DNS mirroring the Python suite's `_stub_dns` fixture.
    #[derive(Default)]
    struct StubResolver {
        mapping: HashMap<String, Vec<String>>,
    }

    impl Resolver for StubResolver {
        fn resolve(&self, host: &str, _port: Option<u16>) -> Result<Vec<IpAddr>, String> {
            match self.mapping.get(host) {
                Some(ips) => ips
                    .iter()
                    .map(|s| s.parse::<IpAddr>().map_err(|e| e.to_string()))
                    .collect(),
                None => Err(format!("stubbed DNS: no entry for {host:?}")),
            }
        }
    }

    fn stub(entries: &[(&str, &[&str])]) -> StubResolver {
        StubResolver {
            mapping: entries
                .iter()
                .map(|(k, v)| (k.to_string(), v.iter().map(|s| s.to_string()).collect()))
                .collect(),
        }
    }

    const BLOCKED_HTTP_URLS: &[&str] = &[
        "http://127.0.0.1:8000/admin",
        "http://10.0.0.5/health",
        "http://172.16.0.9/",
        "http://192.168.1.1/",
        "http://169.254.169.254/latest/meta-data/",
        "http://192.0.0.1/",
        "http://192.0.0.255/",
        "http://100.64.0.1/",
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",
        "http://0.0.0.0/",
        "http://localhost:8000/",
        "http://api.localhost/",
        "http://db.internal/",
        "http://printer.local/",
        "http://db:5432/",
        "http://2130706433/",
        "http://0x7f000001/",
        "http://0177.0.0.1/",
        "http://127.1/",
        "http://[2001::1]/",
        "http://[2001:2::1]/",
        "http://[2001:10::1]/",
        "http://[2001:1:1::1]/",
        "http://[2001:40::1]/",
        "http://[3fff::1]/",
        "http://[2001:db8::1]/",
        "http://[100::1]/",
        "http://[2002::1]/",
        "http://[2002:0808::1]/",
        "http://[2002:7f00::1]/",
        "http://[2001:1::3]/",
        "http://[2001:1:0:1::1]/",
        "http://[64:ff9b:1::a9fe:a9fe]/",
        // fc00::/7 unique-local spans fc00..=fdff, not just fc00::/9.
        "http://[fc00::1]/",
        "http://[fc40::1]/",
        "http://[fc80::1]/",
        "http://[fd00::1]/",
        "http://[fd3f::1]/",
        "http://[fd40::1]/",
        "http://[fdff:ffff:ffff::1]/",
        "ftp://example.com/file",
    ];

    #[test]
    fn blocked_http_urls() {
        let r = StubResolver::default();
        for url in BLOCKED_HTTP_URLS {
            assert!(
                validate_http_url(&strict(), &r, url).is_err(),
                "{url} should be blocked"
            );
        }
    }

    #[test]
    fn accepts_public_target() {
        let r = stub(&[("example.com", &["93.184.215.14"])]);
        assert!(validate_http_url(&strict(), &r, "https://example.com/health").is_ok());
    }

    #[test]
    fn ipv4_192_0_boundary_matches_python_is_global() {
        // Python `ipaddress.is_global` is False only for 192.0.0.0/24
        // (and 192.0.2.0/24 TEST-NET-1); 192.0.1.0/24 and above are global,
        // as are the 192.0.0.9 / 192.0.0.10 special-use carve-outs.
        let r = StubResolver::default();
        for url in [
            "https://192.0.0.9/",
            "https://192.0.0.10/",
            "https://192.0.1.1/",
            "https://192.0.1.255/",
            "https://192.0.255.255/",
            "https://192.1.0.1/",
            "https://[::ffff:192.0.0.9]/",
        ] {
            assert!(
                validate_http_url(&strict(), &r, url).is_ok(),
                "{url} should be allowed (Python is_global is True)"
            );
        }
    }

    #[test]
    fn fc00_unique_local_is_slash7_on_all_paths() {
        // Python `ipaddress.is_global` is False for the whole fc00::/7
        // (fc00..=fdff); a /9 mask would leak fc40::, fc80::, fd40::,
        // and fdff:: on HTTP, TCP, and DNS-rebinding assessment paths.
        let r = StubResolver::default();
        for target in [
            "[fc40::1]:443",
            "[fc80::1]:443",
            "[fd40::1]:443",
            "[fdff::1]:443",
        ] {
            assert!(
                validate_tcp_target(&strict(), &r, target).is_err(),
                "{target} should be blocked"
            );
        }
        for answer in ["fc40::1", "fdff::1"] {
            assert!(
                assess_dns_resolution(&strict(), "example.com", "AAAA", &[answer.into()]).is_err(),
                "{answer} should be blocked"
            );
        }
    }

    #[test]
    fn accepts_public_ipv6_literals() {
        // Public IPv6 controls for the non-global ranges above.
        let r = StubResolver::default();
        for url in [
            "https://[2606:4700::1]/",
            "https://[2001:20::1]/",
            "https://[2001:1::1]/",
            "https://[2001:1::2]/",
            "https://[3fff:1000::1]/",
            "https://[64:ff9b::a9fe:a9fe]/",
            "https://[64:ff9b:2::1]/",
            // 100::/64 discard-only is exactly /64, not /16.
            "https://[100:1::1]/",
            "https://[100:0:0:1::1]/",
            // fe00::1 sits just above fc00::/7 and is global.
            "https://[fe00::1]/",
        ] {
            assert!(
                validate_http_url(&strict(), &r, url).is_ok(),
                "{url} should be allowed"
            );
        }
    }

    #[test]
    fn rejects_hostname_resolving_private_and_mixed_answers() {
        let r = stub(&[("evil.example.com", &["10.1.2.3"])]);
        assert!(validate_http_url(&strict(), &r, "https://evil.example.com/health").is_err());
        let r = stub(&[("mixed.example.com", &["93.184.215.14", "10.0.0.9"])]);
        assert!(validate_http_url(&strict(), &r, "https://mixed.example.com/health").is_err());
    }

    #[test]
    fn unresolvable_hostname_allowed_at_save_time() {
        let r = StubResolver::default();
        assert!(validate_http_url(&strict(), &r, "https://future.example.com/").is_ok());
    }

    #[test]
    fn allowed_hosts_opt_in_permits_named_private_target() {
        let mut cfg = strict();
        cfg.allowed_hosts = vec!["diag.internal.example.com".to_string()];
        let r = stub(&[("diag.internal.example.com", &["10.1.2.3"])]);
        assert!(validate_http_url(&cfg, &r, "https://diag.internal.example.com/health").is_ok());
        // Wildcard entry matches subdomains.
        let mut cfg = strict();
        cfg.allowed_hosts = vec!["*.internal.example.com".to_string()];
        assert!(validate_http_url(&cfg, &r, "https://diag.internal.example.com/health").is_ok());
    }

    #[test]
    fn allow_private_opt_in_permits_loopback() {
        let mut cfg = strict();
        cfg.allow_private_targets = true;
        let r = StubResolver::default();
        assert!(validate_http_url(&cfg, &r, "http://127.0.0.1:8000/health").is_ok());
        assert!(validate_tcp_target(&cfg, &r, "127.0.0.1:5432").is_ok());
    }

    #[test]
    fn blocked_tcp_targets() {
        let r = StubResolver::default();
        for target in [
            "127.0.0.1:5432",
            "10.0.0.5:22",
            "192.168.1.1:443",
            "169.254.169.254:80",
            "db:5432",
            "redis:6379",
            "localhost:8000",
            "service.internal:9000",
            "not-a-target",
            "example.com:notaport",
            "example.com:0",
            "example.com:65536",
        ] {
            assert!(
                validate_tcp_target(&strict(), &r, target).is_err(),
                "{target}"
            );
        }
    }

    #[test]
    fn accepts_public_tcp_target() {
        let r = stub(&[("example.com", &["93.184.215.14"])]);
        assert!(validate_tcp_target(&strict(), &r, "example.com:443").is_ok());
        assert!(validate_tcp_target(&strict(), &r, "[::1]:443").is_err());
    }

    const BLOCKED_DNS_TARGETS: &[&str] = &[
        "localhost",
        "database",
        "db.internal",
        "printer.local",
        "api.localhost",
        "intranet.home.arpa",
        "127.0.0.1",
        "10.0.0.5",
        "169.254.169.254",
        "2130706433",
        "0x7f000001",
    ];

    #[test]
    fn blocked_dns_targets() {
        let r = StubResolver::default();
        for target in BLOCKED_DNS_TARGETS {
            assert!(
                validate_dns_hostname(&strict(), &r, target).is_err(),
                "{target}"
            );
        }
    }

    #[test]
    fn dns_hostname_shape_gate() {
        let r = stub(&[("example.com", &["93.184.215.14"])]);
        assert!(validate_dns_hostname(&strict(), &r, "http://example.com/").is_ok());
        // Python trims a /-remainder at this layer (the schemed
        // root-slash form must assess as the hostname); the non-root
        // path rejection lives in the call-site shape gate.
        assert!(validate_dns_hostname(&strict(), &r, "example.com/path?x").is_ok());
        for bad in [
            "example.com:443",
            "example.com?x=1",
            "user@example.com",
            "",
            "exam ple.com",
        ] {
            assert!(validate_dns_hostname(&strict(), &r, bad).is_err(), "{bad}");
        }
    }

    #[test]
    fn assess_dns_resolution_blocks_rebound_answers() {
        let cfg = strict();
        assert!(assess_dns_resolution(&cfg, "example.com", "A", &["93.184.215.14".into()]).is_ok());
        assert!(assess_dns_resolution(&cfg, "example.com", "A", &["10.0.0.9".into()]).is_err());
        assert!(
            assess_dns_resolution(&cfg, "example.com", "A", &["169.254.169.254".into()]).is_err()
        );
        assert!(assess_dns_resolution(&cfg, "example.com", "AAAA", &["::1".into()]).is_err());
        assert!(assess_dns_resolution(&cfg, "example.com", "A", &["not-an-ip".into()]).is_err());
        // Non-address record types: name rules only.
        assert!(assess_dns_resolution(&cfg, "example.com", "TXT", &["v=spf1".into()]).is_ok());
        assert!(assess_dns_resolution(&cfg, "localhost", "TXT", &[]).is_err());
        assert!(assess_dns_resolution(&cfg, "10.0.0.5", "A", &[]).is_err());
    }

    #[test]
    fn guard_messages_never_quote_destination() {
        let r = StubResolver::default();
        for url in [
            "//hooks.example.com:NOTAPORT/HOOKEKRIT89",
            "http:/ACTSEKRIT89/restart",
            "https://status.example.com:99999/a'SUBSEKRIT89",
            "hooks.example.com:NOTAPORT/HOOKEKRIT89",
            "ACTSEKRIT89:hook",
            "https://hooks.example.com:NOTAPORT/HOOKSECRET89",
        ] {
            let err = validate_http_url(&strict(), &r, url).unwrap_err();
            let lowered = err.to_string().to_ascii_lowercase();
            assert!(
                !lowered.contains(&url.to_ascii_lowercase()),
                "{url} echoed: {err}"
            );
            for fragment in [
                "hooks.example.com",
                "status.example.com",
                "krit89",
                "hooksecret89",
                "notaport",
                "99999",
            ] {
                assert!(
                    !lowered.contains(fragment),
                    "{url} leaked {fragment}: {err}"
                );
            }
        }
    }

    #[test]
    fn numeric_part_forms() {
        assert_eq!(parse_numeric_part("2130706433"), Some(2_130_706_433));
        assert_eq!(parse_numeric_part("0x7f000001"), Some(2_130_706_433));
        assert_eq!(parse_numeric_part("0177"), Some(127));
        assert_eq!(parse_numeric_part("08"), None);
        assert_eq!(parse_numeric_part(""), None);
    }
}
