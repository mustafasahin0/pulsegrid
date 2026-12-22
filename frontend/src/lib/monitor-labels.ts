/**
 * Type-appropriate "Target" / "Expected" labels for a monitor's Checks panel
 * (issue #281).
 *
 * The panel used to branch only on `monitor_type === "dns"` and send every TCP
 * monitor down the HTTP path, presenting it with a fabricated HTTP contract:
 * `GET db.internal:5432` as its target and `HTTP 200` as its expectation.
 * Neither value is ever evaluated for a TCP monitor — `worker._tcp_check`
 * parses `host:port` out of `url`, puts the host through the connect-time SSRF
 * guard and opens one connection within the monitor timeout, returning
 * `status_code=None`. The `method`, `expected_status`, `keyword`,
 * `json_path_assertion` and `degraded_threshold_ms` columns carry API/schema
 * defaults (or values stale from an http→tcp PATCH) on every non-HTTP monitor
 * and the checker reads none of them, so an operator verifying "what will this
 * monitor actually check" was shown an expectation no code path evaluates.
 *
 * These are deliberately pure string functions rather than JSX so the labels
 * can be regression-tested without a DOM harness — `frontend/package.json`
 * runs `node --test tests/` and this repo has no React renderer installed.
 * The `http` and `dns` output is byte-identical to the JSX these replace.
 *
 * Scope note: the degraded-latency suffix is rendered for `http`, `dns`,
 * `grpc` and `udp` — the four checkers that evaluate
 * `degraded_threshold_ms` (`_http_check`, `_dns_check`, `_grpc_check` and
 * `_udp_check`). `_tcp_check` does not, so a TCP monitor must never
 * advertise a degraded threshold here. That worker-side gap is tracked
 * separately and is intentionally NOT papered over by this module.
 */
import type { BrowserStep, DnsRecordType, MonitorType } from "./types";

/**
 * The subset of {@link Monitor} the Checks panel labels are derived from.
 * Structural, so a full `Monitor` is assignable without copying fields.
 */
export interface MonitorCheckLabels {
  monitor_type: MonitorType;
  /** HTTP verb; a schema default ("GET") on non-HTTP monitors. */
  method: string;
  /** URL for http, `host:port` for tcp, hostname for dns. */
  url: string;
  /** Schema default (200) on non-HTTP monitors. */
  expected_status: number;
  timeout_ms: number;
  /** "A" on non-DNS monitors; only meaningful for `dns`. */
  dns_record_type: DnsRecordType;
  /** Expected substring in a DNS answer; null = any answer. */
  dns_expected_value: string | null;
  keyword: string | null;
  json_path_assertion: string | null;
  /** V17: "Service/Method" for grpc monitors; null otherwise. */
  grpc_method: string | null;
  /** V17: expected substring in the first UDP reply; null = any reply. */
  udp_expected_response: string | null;
  /** V18: ordered browser steps; null on non-browser monitors. */
  browser_steps: BrowserStep[] | null;
  /** Only evaluated by the http, dns, grpc and udp checkers — see the note above. */
  degraded_threshold_ms: number | null;
}

/** Suffix shared by the checkers that actually apply a degraded threshold. */
function degradedSuffix(fields: MonitorCheckLabels): string {
  return fields.degraded_threshold_ms !== null
    ? ` · degraded > ${fields.degraded_threshold_ms}ms`
    : "";
}

/**
 * The Target cell: names the protocol the checker really speaks.
 *
 * Mirrors the pre-existing DNS convention of prefixing the target with the
 * check's own type token, so a TCP monitor reads `TCP host:port` instead of
 * inventing an HTTP method it does not have.
 */
export function monitorTargetLabel(fields: MonitorCheckLabels): string {
  if (fields.monitor_type === "dns") {
    return `${fields.dns_record_type} ${fields.url}`;
  }
  if (fields.monitor_type === "tcp") {
    return `TCP ${fields.url}`;
  }
  if (fields.monitor_type === "grpc") {
    return `GRPC ${fields.url}`;
  }
  if (fields.monitor_type === "udp") {
    return `UDP ${fields.url}`;
  }
  if (fields.monitor_type === "browser") {
    const firstGoto = fields.browser_steps?.find((s) => s.action === "goto");
    return `BROWSER ${firstGoto?.action === "goto" && firstGoto.url ? firstGoto.url : fields.url}`;
  }
  return `${fields.method} ${fields.url}`;
}

/**
 * The Expected cell: states only what the monitor's checker evaluates.
 *
 * TCP gets the connect-within-timeout contract and nothing else — no status
 * code, no body keyword, no JSON assertion and no degraded threshold, because
 * `_tcp_check` reads none of those columns.
 */
export function monitorExpectedLabel(fields: MonitorCheckLabels): string {
  if (fields.monitor_type === "dns") {
    return (
      `DNS ${fields.dns_record_type} answer` +
      (fields.dns_expected_value
        ? ` containing "${fields.dns_expected_value}"`
        : " (any answer)") +
      degradedSuffix(fields)
    );
  }
  if (fields.monitor_type === "tcp") {
    return `TCP connect succeeds within ${fields.timeout_ms}ms`;
  }
  if (fields.monitor_type === "grpc") {
    return (
      `gRPC ${fields.grpc_method ?? "—"} call succeeds within ` +
      `${fields.timeout_ms}ms` +
      degradedSuffix(fields)
    );
  }
  if (fields.monitor_type === "browser") {
    const steps = fields.browser_steps ?? [];
    const firstGoto = steps.find((s) => s.action === "goto");
    const startUrl = firstGoto?.action === "goto" && firstGoto.url ? firstGoto.url : fields.url;
    return `${steps.length} step${steps.length === 1 ? "" : "s"} from ${startUrl}`;
  }
  if (fields.monitor_type === "udp") {
    return (
      `UDP datagram reply within ${fields.timeout_ms}ms` +
      (fields.udp_expected_response
        ? ` containing "${fields.udp_expected_response}"`
        : " (any reply)") +
      degradedSuffix(fields)
    );
  }
  return (
    `HTTP ${fields.expected_status}` +
    (fields.keyword ? ` + "${fields.keyword}"` : "") +
    (fields.json_path_assertion ? ` + ${fields.json_path_assertion}` : "") +
    degradedSuffix(fields)
  );
}