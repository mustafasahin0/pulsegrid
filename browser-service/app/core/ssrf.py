"""SSRF guard for tenant-supplied URLs and hosts (issue #62).

Monitors, webhooks, remediation actions, workflow steps, alert-channel
webhook URLs and status-page subscriber endpoints are all fetched by the
worker from inside the deployment's network, so a tenant must not be able
to point them at loopback/private/link-local/reserved destinations
(cloud metadata at 169.254.169.254, the backend itself, docker service
names such as ``db``/``redis``, ...).

Two enforcement points:

* **Save time** — the ``validate_*`` helpers are called from the request
  schemas. A literal non-public IP (including obfuscated forms such as
  ``2130706433``, ``0x7f000001``, ``0177.0.0.1`` or ``127.1``), a
  localhost/single-label/internal-suffix hostname, a non-HTTP(S) scheme,
  or a hostname that resolves to any non-public address is rejected
  (422). A hostname that does not resolve *yet* is allowed at save time —
  the connect-time check is authoritative and fails closed.
* **Connect time** — ``pin_http_url`` / ``validated_tcp_ip`` resolve the
  host, reject non-public answers, and (for HTTP) rewrite the URL to the
  validated IP while keeping the original ``Host`` header (and TLS SNI
  name), so a DNS-rebinding answer cannot swap the destination between
  validation and connect. Callers re-run this for every redirect hop.

``dns`` monitors are covered by the same guard (issue #96), at both
points, because their target is *resolved* by the worker's resolver
rather than dialed:

* save time — ``validate_dns_hostname`` applies the hostname rules to the
  monitor target (create, PATCH and config import).
* check time — ``assess_dns_resolution`` re-assesses the name *and* the
  answers the resolver actually returned, so a row written before the
  guard existed, or a name that flips to a non-public address after save
  (DNS rebinding), fails closed. A DNS probe has no separate connect
  step, so validating the answers it already holds is both authoritative
  and free: no second lookup, no window between check and use.

Escape hatches for self-hosted deployments whose tenants are trusted to
target internal services:

* ``SSRF_ALLOW_PRIVATE_TARGETS=true`` disables the guard entirely
  (``settings.ssrf_allow_private_targets``).
* ``SSRF_ALLOWED_HOSTS=diag.internal.example.com,...`` allowlists
  individual hostnames (a leading ``*.`` matches subdomains).

Both opt-outs are honoured at save *and* check time for DNS monitors, so
a deployment that deliberately monitors internal names (``database``,
``db.internal``, ...) keeps working once the operator says so — the
exception is explicit configuration, never a silent allowance.
"""
import asyncio
import ipaddress
import re
import socket
from urllib.parse import urlparse

from app.core.config import settings


class SSRFBlocked(ValueError):
    """A tenant-supplied target was rejected by the SSRF guard."""


_BLOCKED_SUFFIXES = (".localhost", ".local", ".internal", ".intranet", ".home.arpa")
_NUMERIC_PART_RE = re.compile(r"^(0[xX][0-9a-fA-F]+|\d+)$")
#: DNS record types whose answers are address literals (issue #96).
_DNS_ADDRESS_RECORD_TYPES = frozenset({"A", "AAAA"})


def _allowed_hosts() -> set[str]:
    raw = getattr(settings, "ssrf_allowed_hosts", "") or ""
    return {part.strip().lower().rstrip(".") for part in raw.split(",") if part.strip()}


def _host_opted_out(host: str) -> bool:
    """True when the operator has exempted this host (or all hosts)."""
    if getattr(settings, "ssrf_allow_private_targets", False):
        return True
    allowed = _allowed_hosts()
    if host in allowed:
        return True
    return any(
        entry.startswith("*.") and host.endswith(entry[1:]) for entry in allowed
    )


def _unwrap(ip: ipaddress.IPv4Address | ipaddress.IPv6Address):
    """Map an IPv4-mapped IPv6 address (::ffff:127.0.0.1) to its v4 form."""
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    return ip


def _parse_numeric_part(part: str) -> int | None:
    """Parse one inet_aton-style component: decimal, 0x-hex or 0-octal."""
    if part[:2].lower() == "0x":
        try:
            return int(part, 16)
        except ValueError:
            return None
    if len(part) > 1 and part.startswith("0") and part.isdigit():
        try:
            return int(part, 8)
        except ValueError:
            return None
    if part.isdigit():
        return int(part, 10)
    return None


def _literal_ip(host: str):
    """Return the IP literal *host* denotes, or None if it is a name.

    Handles canonical v4/v6 literals plus the obfuscated IPv4 forms that
    ``inet_aton`` (and therefore the system resolver / httpx) accepts:
    a single 32-bit integer (``2130706433``, ``0x7f000001``), dotted
    shorthand (``127.1``, ``127.0.1``) and per-part hex/octal
    (``0x7f.0.0.1``, ``0177.0.0.1``). A host made only of numeric parts
    that is out of range raises :class:`SSRFBlocked` instead of falling
    through to DNS.
    """
    try:
        return _unwrap(ipaddress.ip_address(host))
    except ValueError:
        pass
    parts = host.split(".")
    if not all(_NUMERIC_PART_RE.match(p) for p in parts):
        return None
    values = [_parse_numeric_part(p) for p in parts]
    if any(v is None for v in values):
        raise SSRFBlocked(f"SSRF guard: invalid numeric host {host!r}")
    try:
        if len(values) == 1:
            value = values[0]
            if value > 0xFFFFFFFF:
                raise ValueError
            return ipaddress.IPv4Address(value)
        if len(values) == 2:
            a, b = values
            if a > 0xFF or b > 0xFFFFFF:
                raise ValueError
            return ipaddress.IPv4Address((a << 24) | b)
        if len(values) == 3:
            a, b, c = values
            if a > 0xFF or b > 0xFF or c > 0xFFFF:
                raise ValueError
            return ipaddress.IPv4Address((a << 24) | (b << 16) | c)
        if len(values) == 4:
            if any(v > 0xFF for v in values):
                raise ValueError
            return ipaddress.IPv4Address(bytes(values))
    except ValueError:
        raise SSRFBlocked(f"SSRF guard: invalid numeric host {host!r}") from None
    raise SSRFBlocked(f"SSRF guard: invalid numeric host {host!r}")


def _is_public(ip) -> bool:
    """True only for globally routable unicast addresses."""
    return bool(_unwrap(ip).is_global)


def _clean_host(host: str) -> str:
    return host.strip().lower().rstrip(".")


def _syntax_block(host: str) -> str | None:
    """Syntactic (pre-DNS) block reason for a hostname, or None."""
    if not host:
        return "empty host"
    if host == "localhost" or host.endswith(_BLOCKED_SUFFIXES):
        return f"local hostname {host!r} is not allowed"
    if "." not in host:
        # Single-label names (db, redis, printer, ...) resolve via
        # search domains / docker DNS to internal services.
        return f"single-label hostname {host!r} is not allowed"
    return None


def _resolve_ips(host: str, port: int | None) -> list:
    """Resolve *host* to deduped IP addresses (sync; may raise OSError)."""
    infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    ips: list = []
    seen: set[str] = set()
    for info in infos:
        sockaddr = info[4]
        if not sockaddr:
            continue
        ip = _unwrap(ipaddress.ip_address(sockaddr[0]))
        key = str(ip)
        if key not in seen:
            seen.add(key)
            ips.append(ip)
    return ips


def _assess_host(host: str, port: int | None, *, fail_on_dns_error: bool) -> list:
    """Validate *host*; return its public IPs (possibly empty).

    Returns an empty list when the host is opted out or — at save time —
    when DNS currently fails (connect time re-checks and fails closed).
    Raises :class:`SSRFBlocked` for any non-public destination.
    """
    host = _clean_host(host)
    if _host_opted_out(host):
        return []
    literal = _literal_ip(host)
    if literal is not None:
        if not _is_public(literal):
            raise SSRFBlocked(
                f"SSRF guard: target {host!r} is a non-public address"
            )
        return [literal]
    reason = _syntax_block(host)
    if reason:
        raise SSRFBlocked(f"SSRF guard: {reason}")
    try:
        ips = _resolve_ips(host, port)
    except (OSError, UnicodeError) as exc:
        if fail_on_dns_error:
            raise SSRFBlocked(
                f"SSRF guard: cannot resolve host {host!r}"
            ) from exc
        return []
    if not ips:
        if fail_on_dns_error:
            raise SSRFBlocked(f"SSRF guard: cannot resolve host {host!r}")
        return []
    if any(not _is_public(ip) for ip in ips):
        raise SSRFBlocked(
            f"SSRF guard: host {host!r} resolves to a non-public address"
        )
    return ips


def _parse_url(url: str, schemes: tuple[str, ...]):
    try:
        parsed = urlparse(url)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        # Issue #89: never quote *url* in a guard message. A destination
        # URL is a credential — a Slack/Discord/Teams incoming webhook
        # authorises posting by possession alone, a Telegram URL embeds
        # the bot token, and webhook/status-subscriber endpoints carry
        # capability tokens in the path or query — and the delivery
        # callers store ``str(exc)`` verbatim into member-readable error
        # columns and worker logs.
        raise SSRFBlocked(
            "SSRF guard: invalid URL (malformed, or port out of range)"
        ) from exc
    if parsed.scheme.lower() not in schemes:
        # The scheme token is no safer substitute, and this is the branch a
        # *schemeless* destination actually reaches: ``urlparse`` accepts any
        # ``alpha *(alnum | + | - | .)`` run before the first ``:`` as a
        # scheme, so ``hooks.example.com:NOTAPORT/<token>`` puts the host in
        # the scheme position — there is no netloc, so ``.port`` never raises
        # and the branch above does not fire — while ``<token>:hook`` puts
        # the token there, lowercased (``urlparse`` normalises the scheme).
        # Quoting either defeats ``app.core.redact.strip_urls`` too: these
        # messages contain no ``scheme://`` run for it to match.
        raise SSRFBlocked(
            "SSRF guard: URL scheme is not allowed "
            f"(expected {'/'.join(schemes)})"
        )
    if not hostname:
        # Same reasoning: a single-slash destination (``http:/<token>/hook``)
        # parses to a scheme with no host, so quoting it would put the
        # path's token straight into the message.
        raise SSRFBlocked("SSRF guard: URL has no host")
    return parsed, hostname, port


def validate_http_url(url: str, *, schemes: tuple[str, ...] = ("http", "https")) -> None:
    """Save-time SSRF validation for an http(s) URL. Raises SSRFBlocked."""
    if getattr(settings, "ssrf_allow_private_targets", False):
        # Global operator opt-in: preserve legacy acceptance behaviour
        # exactly (the test suite's loopback fixtures rely on this).
        return
    _parsed, host, port = _parse_url(url, schemes)
    _assess_host(host, port, fail_on_dns_error=False)


def validate_host(host: str, port: int | None = None) -> None:
    """Save-time SSRF validation for a bare host. Raises SSRFBlocked."""
    _assess_host(host, port, fail_on_dns_error=False)


def validate_tcp_target(target: str) -> None:
    """Save-time SSRF validation for a ``host:port`` target."""
    if getattr(settings, "ssrf_allow_private_targets", False):
        return
    host, sep, port_str = (target or "").rpartition(":")
    if not sep:
        raise SSRFBlocked(f"SSRF guard: TCP target {target!r} is not host:port")
    try:
        port = int(port_str)
    except ValueError:
        raise SSRFBlocked(
            f"SSRF guard: TCP target {target!r} has an invalid port"
        ) from None
    if not 0 < port <= 65535:
        raise SSRFBlocked(f"SSRF guard: TCP target {target!r} port out of range")
    host = host.strip()
    if host.startswith("[") and host.endswith("]"):
        host = host[1:-1]
    _assess_host(host, port, fail_on_dns_error=False)


def validate_dns_hostname(target: str) -> None:
    """Save-time SSRF validation for a DNS monitor target (issue #96).

    *target* is the monitor's ``url``: a bare hostname, optionally with a
    ``scheme://`` prefix and one trailing root dot (``app.schemas
    ._dns_hostname`` accepts those and the worker strips both). Only the
    hostname is assessed. A target carrying a port, userinfo, query,
    fragment or whitespace is rejected outright. A ``/``-remainder is
    *trimmed* to the hostname rather than rejected, because the schemed
    root-slash form (``http://example.com/``) has to assess as
    ``example.com``; the shape gate that runs before this helper at every
    call site is what rejects a non-root path (``_dns_hostname`` admits a
    root slash only after a scheme), so do not rely on this function to
    catch one.
    """
    if getattr(settings, "ssrf_allow_private_targets", False):
        return
    host = (target or "").strip()
    if "://" in host:
        host = host.split("://", 1)[1]
    host = host.split("/", 1)[0]
    if not host or any(ch in host for ch in "?#@:[]\\") or any(
        ch.isspace() for ch in host
    ):
        raise SSRFBlocked("SSRF guard: DNS target is not a bare hostname")
    _assess_host(host, None, fail_on_dns_error=False)


async def pin_http_url(url: str) -> tuple[str, str | None, str | None]:
    """Connect-time validation + DNS pinning for an http(s) URL.

    Returns ``(url_to_request, host_header, sni_hostname)``. When the
    guard does not opt this host out, the returned URL has its host
    replaced by a validated public IP (callers must send *host_header*
    as the ``Host`` header and, for https, *sni_hostname* as TLS SNI).
    When the host is opted out the original URL is returned unchanged.
    Raises :class:`SSRFBlocked` for non-public destinations and for
    hosts that cannot be resolved (fail closed).
    """
    parsed, host, port = _parse_url(url, ("http", "https"))
    host = _clean_host(host)
    if _host_opted_out(host):
        return url, None, None
    ips = await asyncio.to_thread(_assess_host, host, port, fail_on_dns_error=True)
    pinned_ip = ips[0]
    ip_text = str(pinned_ip)
    netloc_host = f"[{ip_text}]" if pinned_ip.version == 6 else ip_text
    # Preserve any userinfo in front of the host.
    userinfo = ""
    if parsed.username:
        userinfo = parsed.username
        if parsed.password:
            userinfo += f":{parsed.password}"
        userinfo += "@"
    netloc = userinfo + netloc_host
    if port is not None:
        netloc += f":{port}"
    pinned = parsed._replace(netloc=netloc).geturl()
    if ":" in host and not host.startswith("["):
        host_header = f"[{host}]"
    elif ":" in host:
        host_header = host
    else:
        # IDN hostnames go on the wire punycode-encoded (as httpx would).
        try:
            host_header = host.encode("idna").decode("ascii")
        except (UnicodeError, ValueError):
            host_header = host
    default_port = 443 if parsed.scheme.lower() == "https" else 80
    if port is not None and port != default_port:
        host_header += f":{port}"
    sni = host if parsed.scheme.lower() == "https" else None
    return pinned, host_header, sni


async def validated_tcp_ip(host: str, port: int) -> str:
    """Connect-time validation for a TCP target; return the IP to dial."""
    host = host.strip()
    if host.startswith("[") and host.endswith("]"):
        host = host[1:-1]
    cleaned = _clean_host(host)
    if _host_opted_out(cleaned):
        return host
    ips = await asyncio.to_thread(_assess_host, cleaned, port, fail_on_dns_error=True)
    return str(ips[0])


def _parse_answer_address(answer: str):
    """The IP an A/AAAA answer denotes, or None when it is not one."""
    try:
        return _unwrap(ipaddress.ip_address((answer or "").strip()))
    except (ValueError, TypeError, AttributeError):
        return None


def assess_dns_resolution(host: str, record_type: str, answers: list[str]) -> None:
    """Check-time SSRF validation for a DNS monitor lookup (issue #96).

    Re-assesses the *configured name* and the answers the resolver
    actually returned instead of trusting the save-time verdict:

    * the hostname rules (localhost / single-label / internal suffix /
      literal non-public address) fail closed, so a row written before
      the guard existed — or one whose operator opt-in has since been
      turned off — cannot be probed at all;
    * for ``A``/``AAAA`` every answer must be a globally routable
      address, which closes the rebinding window: a name that was public
      at save time and answers loopback / RFC1918 / 169.254.169.254 at
      check time is blocked. An answer that is not an address literal at
      all is blocked too — it cannot be proven public.

    ``CNAME``/``MX``/``TXT``/``NS`` answers are names or text rather than
    addresses, so the name rules above are the whole check-time
    guarantee for those record types. That bound is deliberate: those
    answers are zone data of a name that already passed the public-name
    rules, not a way to reach an internal resolver.

    Raises :class:`SSRFBlocked` — the caller must not echo *answers* when
    it does, and quotes only the configured name (never an answer), so a
    blocked message cannot itself become the oracle. Pure computation:
    the answers are already in hand, so this adds no lookup and no
    latency to the check.
    """
    cleaned = _clean_host(host)
    if _host_opted_out(cleaned):
        return
    literal = _literal_ip(cleaned)
    if literal is not None:
        if not _is_public(literal):
            raise SSRFBlocked(
                f"SSRF guard: DNS target {cleaned!r} is a non-public address"
            )
        return
    reason = _syntax_block(cleaned)
    if reason:
        raise SSRFBlocked(f"SSRF guard: {reason}")
    rtype = (record_type or "").upper()
    if rtype not in _DNS_ADDRESS_RECORD_TYPES:
        return
    for answer in answers or []:
        ip = _parse_answer_address(answer)
        if ip is None:
            raise SSRFBlocked(
                f"SSRF guard: DNS {rtype} answer for {cleaned!r} is not an address"
            )
        if not _is_public(ip):
            raise SSRFBlocked(
                f"SSRF guard: DNS {rtype} answer for {cleaned!r} is a "
                "non-public address"
            )
