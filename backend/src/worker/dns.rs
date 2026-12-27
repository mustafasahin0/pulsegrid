//! DNS record check. Port of `backend/app/worker.py` `_dns_check`:
//! resolve the monitor's hostname for the configured record type,
//! re-assess the answers with `assess_dns_resolution` (issue #96 SSRF),
//! then apply the empty-answer / expected-substring rules. dnspython
//! is replaced by a minimal wire-format client over `std::net::UdpSocket`
//! in `spawn_blocking` (record types A/NS/CNAME/MX/TXT/AAAA, with
//! compression-pointer parsing), mirroring dnspython's answer string
//! shapes. Never raises.

use std::net::{IpAddr, Ipv4Addr, Ipv6Addr, SocketAddr, UdpSocket};
use std::time::{Duration, Instant};

use crate::core::ssrf::{assess_dns_resolution, SsrfConfig};

use super::{elapsed_ms, status_for_latency, CheckOutcome, WorkerMonitor};

/// Extract the hostname to resolve from a DNS monitor target. Port of
/// `_dns_hostname`: a bare hostname by contract, with an optional scheme
/// and one trailing root dot stripped defensively; whitespace, a path,
/// a port, userinfo, or other URL dressing yields `None`.
pub fn dns_hostname(url: &str) -> Option<String> {
    let raw = url.trim();
    if raw.is_empty() || raw.chars().any(char::is_whitespace) {
        return None;
    }
    let host = if raw.contains("://") {
        let parsed = url::Url::parse(raw).ok()?;
        let host = parsed.host_str()?.to_string();
        if parsed.path() != "" && parsed.path() != "/" {
            return None;
        }
        if !parsed.query().is_none() || !parsed.fragment().is_none() {
            return None;
        }
        if parsed.username() != "" || parsed.password().is_some() {
            return None;
        }
        if parsed.port().is_some() {
            return None;
        }
        host
    } else {
        if raw.chars().any(|ch| "/?#@:[]\\".contains(ch)) {
            return None;
        }
        raw.to_string()
    };
    let host = host.strip_suffix('.').unwrap_or(&host).to_string();
    if host.is_empty() {
        None
    } else {
        Some(host)
    }
}

fn record_type_code(record_type: &str) -> Option<u16> {
    match record_type.to_ascii_uppercase().as_str() {
        "A" => Some(1),
        "NS" => Some(2),
        "CNAME" => Some(5),
        "MX" => Some(15),
        "TXT" => Some(16),
        "AAAA" => Some(28),
        _ => None,
    }
}

#[derive(Debug, PartialEq)]
enum DnsError {
    Timeout,
    Nxdomain,
    NoAnswer,
    Dns(String),
}

impl DnsError {
    fn message(&self, hostname: &str, record_type: &str) -> CheckOutcome {
        match self {
            DnsError::Timeout => CheckOutcome::down(
                None,
                format!(
                    "DNS lookup timed out for {hostname} ({record_type}): The DNS query timed out."
                ),
            ),
            DnsError::Nxdomain => CheckOutcome::down(
                None,
                format!(
                    "DNS NXDOMAIN for {hostname} ({record_type}): The DNS query name does not exist."
                ),
            ),
            DnsError::NoAnswer => CheckOutcome::down(
                None,
                format!("No {record_type} answer for {hostname}: No answer from name server"),
            ),
            DnsError::Dns(detail) => CheckOutcome::down(None, format!("DNSException: {detail}")),
        }
    }
}

fn first_nameserver() -> SocketAddr {
    if let Ok(contents) = std::fs::read_to_string("/etc/resolv.conf") {
        for line in contents.lines() {
            let mut parts = line.split_whitespace();
            if parts.next() == Some("nameserver") {
                if let Some(server) = parts.next() {
                    if let Ok(addr) = server.parse::<IpAddr>() {
                        return SocketAddr::new(addr, 53);
                    }
                }
            }
        }
    }
    SocketAddr::from(([127, 0, 0, 1], 53))
}

fn encode_question(hostname: &str) -> Vec<u8> {
    let mut wire = Vec::new();
    for label in hostname.split('.') {
        wire.push(label.len() as u8);
        wire.extend_from_slice(label.as_bytes());
    }
    wire.push(0);
    wire
}

fn read_name(packet: &[u8], mut offset: usize) -> Result<(String, usize), String> {
    let mut labels: Vec<String> = Vec::new();
    let mut next_offset = None;
    // Bound pointer hops independently of label count: following a
    // pointer adds no label, so a self-referencing or cyclic pointer
    // would otherwise spin forever (dnspython guards this the same
    // way). 128 hops is far beyond any legitimate name chain.
    let mut pointer_hops = 0usize;
    loop {
        let Some(&tag) = packet.get(offset) else {
            return Err("truncated DNS name".to_string());
        };
        if tag == 0 {
            next_offset.get_or_insert(offset + 1);
            break;
        }
        if tag & 0xC0 == 0xC0 {
            let Some(&low) = packet.get(offset + 1) else {
                return Err("truncated DNS compression pointer".to_string());
            };
            let target = ((tag & 0x3F) as usize) << 8 | low as usize;
            next_offset.get_or_insert(offset + 2);
            offset = target;
            pointer_hops += 1;
            if pointer_hops > 128 {
                return Err("DNS compression pointer loop".to_string());
            }
        } else {
            let len = tag as usize;
            let Some(end) = offset.checked_add(1 + len) else {
                return Err("truncated DNS label".to_string());
            };
            let Some(raw) = packet.get(offset + 1..end) else {
                return Err("truncated DNS label".to_string());
            };
            labels.push(String::from_utf8_lossy(raw).into_owned());
            offset = end;
        }
    }
    let name = if labels.is_empty() {
        ".".to_string()
    } else {
        format!("{}.", labels.join("."))
    };
    Ok((name, next_offset.unwrap_or(offset + 1)))
}

fn parse_answers(packet: &[u8], query_id: u16) -> Result<Vec<String>, DnsError> {
    if packet.len() < 12 {
        return Err(DnsError::Dns("truncated DNS response".to_string()));
    }
    let response_id = u16::from_be_bytes([packet[0], packet[1]]);
    if response_id != query_id {
        return Err(DnsError::Dns("DNS response id mismatch".to_string()));
    }
    let flags = u16::from_be_bytes([packet[2], packet[3]]);
    if flags & 0x8000 == 0 {
        return Err(DnsError::Dns("DNS response is not a reply".to_string()));
    }
    match flags & 0x000F {
        3 => return Err(DnsError::Nxdomain),
        0 => {}
        other => return Err(DnsError::Dns(format!("DNS server returned rcode {other}"))),
    }
    let qdcount = u16::from_be_bytes([packet[4], packet[5]]) as usize;
    let ancount = u16::from_be_bytes([packet[6], packet[7]]) as usize;
    let mut offset = 12usize;
    for _ in 0..qdcount {
        let (_, next) = read_name(packet, offset).map_err(DnsError::Dns)?;
        offset = next + 4; // QTYPE + QCLASS
    }
    let mut answers = Vec::new();
    for _ in 0..ancount {
        let (_name, next) = read_name(packet, offset).map_err(DnsError::Dns)?;
        offset = next;
        let Some(rdata_end) = offset.checked_add(10) else {
            return Err(DnsError::Dns("truncated DNS record header".to_string()));
        };
        let Some(header) = packet.get(offset..rdata_end) else {
            return Err(DnsError::Dns("truncated DNS record header".to_string()));
        };
        let rtype = u16::from_be_bytes([header[0], header[1]]);
        let rdlen = u16::from_be_bytes([header[8], header[9]]) as usize;
        let rdata_start = offset + 10;
        let Some(rdata) = packet.get(rdata_start..rdata_start + rdlen) else {
            return Err(DnsError::Dns("truncated DNS record data".to_string()));
        };
        let decoded = match rtype {
            1 if rdlen == 4 => {
                Some(Ipv4Addr::from([rdata[0], rdata[1], rdata[2], rdata[3]]).to_string())
            }
            28 if rdlen == 16 => {
                Some(Ipv6Addr::from(<[u8; 16]>::try_from(rdata).unwrap()).to_string())
            }
            2 | 5 => Some(
                read_name(packet, rdata_start)
                    .map(|(name, _)| name)
                    .map_err(DnsError::Dns)?,
            ),
            15 if rdlen >= 3 => {
                let preference = u16::from_be_bytes([rdata[0], rdata[1]]);
                let (exchange, _) = read_name(packet, rdata_start + 2).map_err(DnsError::Dns)?;
                Some(format!("{preference} {exchange}"))
            }
            16 => {
                let mut parts = Vec::new();
                let mut cursor = 0usize;
                while cursor < rdata.len() {
                    let len = rdata[cursor] as usize;
                    cursor += 1;
                    let Some(chunk) = rdata.get(cursor..cursor + len) else {
                        return Err(DnsError::Dns("truncated TXT record".to_string()));
                    };
                    parts.push(format!("\"{}\"", String::from_utf8_lossy(chunk)));
                    cursor += len;
                }
                Some(parts.join(" "))
            }
            _ => None,
        };
        if let Some(text) = decoded {
            answers.push(text);
        }
        offset = rdata_start + rdlen;
    }
    if answers.is_empty() {
        return Err(DnsError::NoAnswer);
    }
    Ok(answers)
}

/// Blocking resolve: one query to the first configured nameserver.
/// Port of `_resolve_dns` (dnspython `resolve(..., lifetime=timeout)`).
fn resolve(hostname: &str, record_type: &str, timeout: Duration) -> Result<Vec<String>, DnsError> {
    let Some(qtype) = record_type_code(record_type) else {
        return Err(DnsError::Dns(format!("Bad record type: {record_type}")));
    };
    let query_id: u16 = 0x42; // fixed id: single outstanding query per check
    let mut packet = Vec::new();
    packet.extend_from_slice(&query_id.to_be_bytes());
    packet.extend_from_slice(&0x0100u16.to_be_bytes()); // RD
    packet.extend_from_slice(&1u16.to_be_bytes()); // QDCOUNT
    packet.extend_from_slice(&0u16.to_be_bytes()); // ANCOUNT
    packet.extend_from_slice(&0u16.to_be_bytes()); // NSCOUNT
    packet.extend_from_slice(&0u16.to_be_bytes()); // ARCOUNT
    packet.extend_from_slice(&encode_question(hostname));
    packet.extend_from_slice(&qtype.to_be_bytes());
    packet.extend_from_slice(&1u16.to_be_bytes()); // QCLASS IN

    // Bind in the nameserver's address family: a v4 socket cannot
    // send to a validated IPv6 nameserver.
    let bind_addr = if first_nameserver().is_ipv6() {
        "[::]:0"
    } else {
        "0.0.0.0:0"
    };
    let socket = UdpSocket::bind(bind_addr).map_err(|err| DnsError::Dns(err.to_string()))?;
    socket
        .set_read_timeout(Some(timeout))
        .map_err(|err| DnsError::Dns(err.to_string()))?;
    socket
        .set_write_timeout(Some(timeout))
        .map_err(|err| DnsError::Dns(err.to_string()))?;
    socket
        .send_to(&packet, first_nameserver())
        .map_err(|err| DnsError::Dns(err.to_string()))?;
    let mut buffer = vec![0u8; 65_535];
    match socket.recv_from(&mut buffer) {
        Ok((len, _)) => parse_answers(&buffer[..len], query_id),
        Err(err)
            if err.kind() == std::io::ErrorKind::WouldBlock
                || err.kind() == std::io::ErrorKind::TimedOut =>
        {
            Err(DnsError::Timeout)
        }
        Err(err) => Err(DnsError::Dns(err.to_string())),
    }
}

pub async fn check(ssrf: &SsrfConfig, monitor: &WorkerMonitor) -> CheckOutcome {
    let started = Instant::now();
    let timeout_secs = monitor.timeout_secs();
    let record_type = monitor.dns_record_type.to_ascii_uppercase();
    let Some(hostname) = dns_hostname(&monitor.url) else {
        return CheckOutcome::down(
            None,
            format!(
                "Invalid DNS target '{}' (expected a hostname, e.g. example.com)",
                monitor.url
            ),
        );
    };
    let hostname_for_task = hostname.clone();
    let record_type_for_task = record_type.clone();
    let resolved = tokio::task::spawn_blocking(move || {
        resolve(
            &hostname_for_task,
            &record_type_for_task,
            Duration::from_secs_f64(timeout_secs),
        )
    })
    .await;
    let answers = match resolved {
        Ok(Ok(answers)) => answers,
        Ok(Err(err)) => {
            let mut outcome = err.message(&hostname, &record_type);
            outcome.latency_ms = Some(elapsed_ms(started));
            return outcome;
        }
        Err(_) => {
            return CheckOutcome::down(Some(elapsed_ms(started)), "DNS probe task failed");
        }
    };
    let latency_ms = elapsed_ms(started);
    if let Err(err) = assess_dns_resolution(ssrf, &hostname, &record_type, &answers) {
        return CheckOutcome {
            status: "down",
            latency_ms: Some(latency_ms),
            status_code: None,
            error_message: Some(format!("SSRFBlocked: {err}")),
            assertion_error: None,
            ssl_expiry_days: None,
        };
    }
    if answers.is_empty() {
        return CheckOutcome::down(
            Some(latency_ms),
            format!("Empty DNS answer for {hostname} ({record_type})"),
        );
    }
    let expected = monitor
        .dns_expected_value
        .as_deref()
        .unwrap_or("")
        .trim()
        .to_string();
    if !expected.is_empty()
        && !answers.iter().any(|answer| {
            answer
                .to_ascii_lowercase()
                .contains(&expected.to_ascii_lowercase())
        })
    {
        let mut shown = answers
            .iter()
            .take(5)
            .cloned()
            .collect::<Vec<_>>()
            .join(", ");
        if shown.chars().count() > 250 {
            shown = format!("{}…", shown.chars().take(247).collect::<String>());
        }
        return CheckOutcome::down(
            Some(latency_ms),
            format!(
                "DNS {record_type} answer for {hostname} did not contain expected value '{expected}' (answers: {shown})"
            ),
        );
    }
    CheckOutcome {
        status: status_for_latency(monitor, latency_ms),
        latency_ms: Some(latency_ms),
        status_code: None,
        error_message: None,
        assertion_error: None,
        ssl_expiry_days: None,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hostname_extraction() {
        assert_eq!(dns_hostname("example.com").as_deref(), Some("example.com"));
        assert_eq!(dns_hostname("example.com.").as_deref(), Some("example.com"));
        assert_eq!(
            dns_hostname("  example.com  ").as_deref(),
            Some("example.com")
        );
        assert_eq!(
            dns_hostname("https://example.com").as_deref(),
            Some("example.com")
        );
        assert_eq!(
            dns_hostname("https://example.com/").as_deref(),
            Some("example.com")
        );
        assert!(dns_hostname("https://example.com/path").is_none());
        assert!(dns_hostname("https://example.com:53").is_none());
        assert!(dns_hostname("https://user@example.com").is_none());
        assert!(dns_hostname("example.com:53").is_none());
        assert!(dns_hostname("example.com/path").is_none());
        assert!(dns_hostname("exa mple.com").is_none());
        assert!(dns_hostname("").is_none());
        assert!(dns_hostname("[::1]").is_none());
    }

    fn response_with_a_record() -> Vec<u8> {
        // id 0x42, flags 0x8180, QD=1, AN=1
        let mut packet = Vec::new();
        packet.extend_from_slice(&0x42u16.to_be_bytes());
        packet.extend_from_slice(&0x8180u16.to_be_bytes());
        packet.extend_from_slice(&1u16.to_be_bytes());
        packet.extend_from_slice(&1u16.to_be_bytes());
        packet.extend_from_slice(&0u16.to_be_bytes());
        packet.extend_from_slice(&0u16.to_be_bytes());
        packet.extend_from_slice(&encode_question("example.com"));
        packet.extend_from_slice(&1u16.to_be_bytes()); // A
        packet.extend_from_slice(&1u16.to_be_bytes()); // IN
                                                       // Answer: compressed name pointer to question, A, IN, TTL 60, len 4
        packet.extend_from_slice(&[0xC0, 0x0C]);
        packet.extend_from_slice(&1u16.to_be_bytes());
        packet.extend_from_slice(&1u16.to_be_bytes());
        packet.extend_from_slice(&60u32.to_be_bytes());
        packet.extend_from_slice(&4u16.to_be_bytes());
        packet.extend_from_slice(&[93, 184, 216, 34]);
        packet
    }

    #[test]
    fn parses_a_record_with_compression() {
        assert_eq!(
            parse_answers(&response_with_a_record(), 0x42),
            Ok(vec!["93.184.216.34".to_string()])
        );
    }

    #[test]
    fn self_referencing_pointer_terminates() {
        // Header (12 bytes) + question section (13-byte name + 4
        // bytes of QTYPE/QCLASS = 17), then an answer whose NAME is a
        // compression pointer to its own offset (29). The pointer
        // adds no label, so only the hop bound stops it.
        let mut packet = Vec::new();
        packet.extend_from_slice(&0x42u16.to_be_bytes());
        packet.extend_from_slice(&0x8180u16.to_be_bytes());
        packet.extend_from_slice(&1u16.to_be_bytes()); // QDCOUNT
        packet.extend_from_slice(&1u16.to_be_bytes()); // ANCOUNT
        packet.extend_from_slice(&0u16.to_be_bytes());
        packet.extend_from_slice(&0u16.to_be_bytes());
        packet.extend_from_slice(&encode_question("example.com"));
        packet.extend_from_slice(&1u16.to_be_bytes()); // QTYPE A
        packet.extend_from_slice(&1u16.to_be_bytes()); // QCLASS IN
        packet.extend_from_slice(&[0xC0, 0x1D]); // NAME pointer to offset 29 (itself)
        packet.extend_from_slice(&1u16.to_be_bytes()); // TYPE A
        packet.extend_from_slice(&1u16.to_be_bytes()); // CLASS IN
        packet.extend_from_slice(&60u32.to_be_bytes());
        packet.extend_from_slice(&4u16.to_be_bytes());
        packet.extend_from_slice(&[93, 184, 216, 34]);
        assert!(matches!(
            parse_answers(&packet, 0x42),
            Err(DnsError::Dns(ref msg)) if msg == "DNS compression pointer loop"
        ));
    }

    #[test]
    fn nxdomain_and_no_answer() {
        let mut packet = response_with_a_record();
        packet[3] = 0x83; // rcode 3
        assert!(matches!(
            parse_answers(&packet, 0x42),
            Err(DnsError::Nxdomain)
        ));
        let mut packet = response_with_a_record();
        packet[6] = 0;
        packet[7] = 0; // ANCOUNT 0
        assert!(matches!(
            parse_answers(&packet, 0x42),
            Err(DnsError::NoAnswer)
        ));
    }
}
