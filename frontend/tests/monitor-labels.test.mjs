/**
 * Held-out regression test for issue #281 — the monitor detail panel must not
 * present a TCP monitor as though it were an HTTP one.
 *
 * The Checks tab in ``src/components/monitor-detail.tsx`` branched only on
 * ``monitor_type === "dns"``, so every TCP monitor fell into the HTTP branch
 * and was rendered with a fabricated HTTP contract:
 *
 *   Target   ``GET db.internal:5432``   (``method`` is an API/schema default)
 *   Expected ``HTTP 200``               (plus inert keyword / JSON-path /
 *                                        degraded suffixes when those columns
 *                                        happen to be populated)
 *
 * ``backend/app/worker.py::_tcp_check`` parses ``host:port``, SSRF-guards the
 * host and opens one connection within the monitor timeout, returning
 * ``status_code=None``. It never reads ``method``, ``expected_status``,
 * ``keyword``, ``json_path_assertion`` or ``degraded_threshold_ms`` — so the
 * panel was advertising an expectation no code path evaluates. An operator
 * who switched a monitor http→tcp saw the stale HTTP assertions keep
 * displaying unchanged, compounding the mislabel.
 *
 * The label logic now lives in the pure module ``src/lib/monitor-labels.ts``
 * so it can be regression-tested without a DOM harness: this repo runs
 * ``node --test tests/`` and installs no React renderer, and
 * ``scripts/e2e-smoke.sh`` drives no browser either.
 *
 * Run from frontend/:  npm test   (node --test, no extra dependencies —
 * src/lib/monitor-labels.ts is compiled with the repo's existing typescript
 * devDep, exactly like logo-url-render.test.mjs and
 * dashboard-session-bootstrap.test.mjs.)
 *
 * Covered paths:
 *   1. TCP target names the protocol and carries no HTTP method (bug prover)
 *   2. TCP expectation states the connect-within-timeout contract and never an
 *      HTTP status, keyword, JSON path or degraded threshold — including the
 *      stale-fields case left behind by an http→tcp PATCH (bug prover)
 *   3. HTTP labels are byte-identical to the JSX they replaced (no regression)
 *   4. DNS labels are byte-identical to the JSX they replaced (no regression)
 *   5. the Checks panel is actually wired to the helpers, and the fabricated
 *      ``{monitor.method} {monitor.url}`` / ``HTTP {monitor.expected_status}``
 *      expressions are gone from the component (bug prover at the render site)
 *   6. every ``MonitorType`` in ``src/lib/types.ts`` is handled, so a future
 *      monitor type cannot silently fall through to the HTTP contract
 */
import { test, after } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import ts from "typescript";

const frontendDir = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  ".."
);

const COMPONENT_REL = path.join("src", "components", "monitor-detail.tsx");
const TYPES_REL = path.join("src", "lib", "types.ts");
const componentSrc = fs.readFileSync(
  path.join(frontendDir, COMPONENT_REL),
  "utf8"
);

// --- Compile the real label module -------------------------------------------
const tmpDir = fs.mkdtempSync(
  path.join(os.tmpdir(), "pulsegrid-issue281-")
);
after(() => fs.rmSync(tmpDir, { recursive: true, force: true }));

const compiled = ts.transpileModule(
  fs.readFileSync(
    path.join(frontendDir, "src", "lib", "monitor-labels.ts"),
    "utf8"
  ),
  {
    fileName: "monitor-labels.ts",
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
    },
  }
);
fs.writeFileSync(path.join(tmpDir, "monitor-labels.js"), compiled.outputText);
const { monitorTargetLabel, monitorExpectedLabel } = createRequire(
  import.meta.url
)(path.join(tmpDir, "monitor-labels.js"));

// --- Fixtures -----------------------------------------------------------------

/** A TCP monitor as the UI form creates it: only name/url/interval/timeout. */
function tcpMonitor(overrides = {}) {
  return {
    monitor_type: "tcp",
    // The API schema default — a TCP monitor never sends a method, so this is
    // exactly the value the unfixed panel fabricated an HTTP contract from.
    method: "GET",
    url: "db.internal:5432",
    expected_status: 200,
    timeout_ms: 5000,
    dns_record_type: "A",
    dns_expected_value: null,
    keyword: null,
    json_path_assertion: null,
    degraded_threshold_ms: null,
    ...overrides,
  };
}

/**
 * The http→tcp PATCH case from the issue: every HTTP-only column still holds
 * its old value, so the unfixed panel kept displaying them verbatim. The
 * sentinel values are chosen so none can collide with a timeout or a status
 * code, which keeps the absence assertions below unambiguous.
 */
function staleTcpMonitor() {
  return tcpMonitor({
    expected_status: 418,
    keyword: "zz-keyword-sentinel",
    json_path_assertion: "zz.path=sen",
    degraded_threshold_ms: 4242,
  });
}

// --- 1. TCP target: no fabricated HTTP method (bug prover) --------------------
test("a TCP monitor's target names TCP and carries no HTTP method", () => {
  const target = monitorTargetLabel(tcpMonitor());

  assert.equal(target, "TCP db.internal:5432");
  // The method column is a schema default on TCP monitors and must never be
  // rendered as though the checker spoke HTTP.
  assert.doesNotMatch(
    target,
    /\b(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\b/,
    `TCP target renders an HTTP method (${target}); _tcp_check has no method`
  );
  // ...and it must still name the host:port the operator configured.
  assert.ok(
    target.includes("db.internal:5432"),
    `TCP target lost the host:port (${target})`
  );
});

// --- 2. TCP expectation: the contract the checker really implements ------------
test("a TCP monitor's expectation is a connect-within-timeout contract", () => {
  const expected = monitorExpectedLabel(tcpMonitor());

  assert.equal(expected, "TCP connect succeeds within 5000ms");
  // _tcp_check returns status_code=None — it never evaluates expected_status.
  assert.doesNotMatch(
    expected,
    /\bHTTP\b/,
    `TCP expectation advertises an HTTP contract (${expected})`
  );
  assert.doesNotMatch(
    expected,
    /\b[1-5][0-9][0-9]\b/,
    `TCP expectation advertises a status code (${expected})`
  );
  // The timeout the checker applies is the one worth stating.
  assert.ok(
    expected.includes("5000ms"),
    `TCP expectation does not state the connect timeout (${expected})`
  );
});

test("a TCP monitor never shows HTTP-only suffixes, even when those columns are stale", () => {
  const monitor = staleTcpMonitor();
  const expected = monitorExpectedLabel(monitor);

  // Guard: the fixture really does carry the inert HTTP-only values, otherwise
  // the assertions below would pass vacuously.
  assert.equal(monitor.expected_status, 418);
  assert.ok(monitor.keyword && monitor.json_path_assertion);
  assert.equal(monitor.degraded_threshold_ms, 4242);

  assert.equal(expected, "TCP connect succeeds within 5000ms");
  for (const inert of [
    "418",
    monitor.keyword,
    monitor.json_path_assertion,
    "4242",
    "degraded",
    "HTTP",
  ]) {
    assert.ok(
      !expected.includes(inert),
      `TCP expectation displays the inert value ${JSON.stringify(inert)} ` +
        `(${expected}); _tcp_check evaluates none of these columns`
    );
  }

  // The Target cell must drop the stale method too.
  assert.doesNotMatch(
    monitorTargetLabel(monitor),
    /\bGET\b/,
    "TCP target still renders the stale HTTP method after an http→tcp PATCH"
  );
});

// --- 3. HTTP labels unchanged (no regression) ----------------------------------
test("HTTP monitors keep the exact target and expectation they had before", () => {
  const minimal = {
    monitor_type: "http",
    method: "GET",
    url: "https://api.example.com/health",
    expected_status: 200,
    timeout_ms: 5000,
    dns_record_type: "A",
    dns_expected_value: null,
    keyword: null,
    json_path_assertion: null,
    degraded_threshold_ms: null,
  };
  // Byte-identical to the pre-fix JSX: `{monitor.method} {monitor.url}` and
  // `HTTP {monitor.expected_status}`.
  assert.equal(
    monitorTargetLabel(minimal),
    "GET https://api.example.com/health"
  );
  assert.equal(monitorExpectedLabel(minimal), "HTTP 200");

  // _http_check DOES evaluate keyword / JSON path / degraded threshold, so all
  // three suffixes must survive for http.
  const full = {
    ...minimal,
    method: "POST",
    expected_status: 201,
    keyword: "ok",
    json_path_assertion: "status=ok",
    degraded_threshold_ms: 500,
  };
  assert.equal(monitorTargetLabel(full), "POST https://api.example.com/health");
  assert.equal(
    monitorExpectedLabel(full),
    'HTTP 201 + "ok" + status=ok · degraded > 500ms'
  );
});

// --- 4. DNS labels unchanged (no regression) -----------------------------------
test("DNS monitors keep the exact target and expectation they had before", () => {
  const minimal = {
    monitor_type: "dns",
    method: "GET",
    url: "dns.example.com",
    expected_status: 200,
    timeout_ms: 5000,
    dns_record_type: "A",
    dns_expected_value: null,
    keyword: null,
    json_path_assertion: null,
    degraded_threshold_ms: null,
  };
  // Byte-identical to the pre-fix JSX branches.
  assert.equal(monitorTargetLabel(minimal), "A dns.example.com");
  assert.equal(monitorExpectedLabel(minimal), "DNS A answer (any answer)");

  const full = {
    ...minimal,
    dns_record_type: "AAAA",
    url: "example.org",
    dns_expected_value: "1.2.3.4",
    degraded_threshold_ms: 800,
  };
  assert.equal(monitorTargetLabel(full), "AAAA example.org");
  assert.equal(
    monitorExpectedLabel(full),
    'DNS AAAA answer containing "1.2.3.4" · degraded > 800ms'
  );
});

// --- 5. V17 grpc/udp labels: the contracts _grpc_check / _udp_check implement -
test("a gRPC monitor's target and expectation name the method, not HTTP", () => {
  const monitor = tcpMonitor({
    monitor_type: "grpc",
    url: "grpc.internal:50051",
    grpc_method: "health.v1.Health/Check",
    degraded_threshold_ms: 900,
  });
  assert.equal(monitorTargetLabel(monitor), "GRPC grpc.internal:50051");
  assert.equal(
    monitorExpectedLabel(monitor),
    "gRPC health.v1.Health/Check call succeeds within 5000ms · degraded > 900ms"
  );
  assert.doesNotMatch(monitorExpectedLabel(monitor), /\bHTTP\b/);
  assert.doesNotMatch(monitorTargetLabel(monitor), /\b(GET|POST)\b/);
});

test("a UDP monitor's expectation states the reply contract and expected substring", () => {
  const withExpected = tcpMonitor({
    monitor_type: "udp",
    url: "dns.example.com:53",
    udp_expected_response: "pong",
    degraded_threshold_ms: 250,
  });
  assert.equal(monitorTargetLabel(withExpected), "UDP dns.example.com:53");
  assert.equal(
    monitorExpectedLabel(withExpected),
    'UDP datagram reply within 5000ms containing "pong" · degraded > 250ms'
  );

  const anyReply = tcpMonitor({
    monitor_type: "udp",
    url: "dns.example.com:53",
    udp_expected_response: null,
  });
  assert.equal(
    monitorExpectedLabel(anyReply),
    "UDP datagram reply within 5000ms (any reply)"
  );
  assert.doesNotMatch(monitorExpectedLabel(anyReply), /\bHTTP\b/);
});

// --- 5b. Browser labels (V18) ----------------------------------------------------
function browserMonitor(overrides = {}) {
  return {
    monitor_type: "browser",
    method: "GET",
    url: "https://shop.example.com",
    expected_status: 200,
    timeout_ms: 10000,
    dns_record_type: "A",
    dns_expected_value: null,
    keyword: null,
    json_path_assertion: null,
    degraded_threshold_ms: null,
    browser_steps: [
      { action: "goto", name: "Load page", timeout_ms: 10000, url: "https://shop.example.com" },
      { action: "assert_text", name: "Welcome", timeout_ms: 10000, selector: null, text: "Welcome" },
      { action: "click", name: "Checkout", timeout_ms: 10000, selector: "#checkout" },
    ],
    ...overrides,
  };
}

test("a browser monitor's labels describe its steps from the first goto URL", () => {
  const monitor = browserMonitor();
  assert.equal(monitorTargetLabel(monitor), "BROWSER https://shop.example.com");
  assert.equal(
    monitorExpectedLabel(monitor),
    "3 steps from https://shop.example.com",
  );
  assert.doesNotMatch(monitorTargetLabel(monitor), /\bGET\b/);
  assert.doesNotMatch(monitorExpectedLabel(monitor), /\bHTTP\b/);
});

test("a single-step browser monitor uses the singular form", () => {
  const monitor = browserMonitor({
    browser_steps: [
      { action: "goto", name: "Load page", timeout_ms: 10000, url: "https://example.com" },
    ],
  });
  assert.equal(monitorExpectedLabel(monitor), "1 step from https://example.com");
});

// --- 6. The Checks panel is wired to the helpers (render-site prover) ----------
test("the Checks panel renders both cells through the label helpers", () => {
  // The panel must pull in the module tested above — a helper that nothing
  // calls would leave the mislabel in place.
  assert.match(
    componentSrc,
    /import\s*\{[^}]*\bmonitorTargetLabel\b[^}]*\}\s*from\s*["']@\/lib\/monitor-labels["']/s,
    "monitor-detail.tsx does not import monitorTargetLabel from @/lib/monitor-labels"
  );
  assert.match(
    componentSrc,
    /import\s*\{[^}]*\bmonitorExpectedLabel\b[^}]*\}\s*from\s*["']@\/lib\/monitor-labels["']/s,
    "monitor-detail.tsx does not import monitorExpectedLabel from @/lib/monitor-labels"
  );

  // Both cells must be fed by the helpers.
  assert.match(
    componentSrc,
    /\{monitorTargetLabel\(monitor\)\}/,
    "the Target cell does not call monitorTargetLabel(monitor)"
  );
  assert.match(
    componentSrc,
    /\{monitorExpectedLabel\(monitor\)\}/,
    "the Expected cell does not call monitorExpectedLabel(monitor)"
  );

  // The fabricated HTTP contract must be gone from the component. These are
  // the two expressions that rendered a TCP monitor as HTTP; they appear
  // nowhere else in this file.
  for (const fabricated of [
    "{monitor.method} {monitor.url}",
    "HTTP {monitor.expected_status}",
  ]) {
    assert.ok(
      !componentSrc.includes(fabricated),
      `monitor-detail.tsx still renders ${fabricated} — a TCP monitor would ` +
        "be presented with an HTTP contract (#281)"
    );
  }

  // ...and no HTTP-only column may be read straight off the monitor any more;
  // all of them now travel through the type-aware helper.
  for (const field of [
    "monitor.method",
    "monitor.expected_status",
    "monitor.keyword",
    "monitor.json_path_assertion",
    "monitor.degraded_threshold_ms",
  ]) {
    assert.ok(
      !componentSrc.includes(field),
      `monitor-detail.tsx still reads ${field} directly instead of through ` +
        "the type-aware label helpers (#281)"
    );
  }
});

// --- 7. Every MonitorType is handled (drift guard) -----------------------------
test("every monitor type in types.ts has its own label branch", () => {
  const typesSrc = fs.readFileSync(path.join(frontendDir, TYPES_REL), "utf8");
  const union = /export type MonitorType\s*=\s*([^;]+);/.exec(typesSrc);
  assert.ok(union, `could not find the MonitorType union in ${TYPES_REL}`);
  const declared = union[1]
    .split("|")
    .map((member) => member.trim().replace(/^"|"$/g, ""))
    .filter(Boolean);

  // A new monitor type must not silently fall through to the HTTP contract —
  // that fall-through is the bug this file exists to prevent.
  const handled = ["http", "tcp", "dns", "grpc", "udp", "browser"];
  assert.deepEqual(
    [...declared].sort(),
    [...handled].sort(),
    `MonitorType gained/lost a member (${declared.join(", ")}); extend ` +
      "src/lib/monitor-labels.ts so every type renders its own contract"
  );

  for (const monitor_type of declared) {
    const fields = tcpMonitor({ monitor_type, url: "target.example:443" });
    const target = monitorTargetLabel(fields);
    const expected = monitorExpectedLabel(fields);
    assert.ok(target.length > 0, `${monitor_type}: empty target label`);
    assert.ok(expected.length > 0, `${monitor_type}: empty expected label`);
    // Only http may advertise a status code; only http/dns/grpc/udp a degraded threshold.
    if (monitor_type !== "http") {
      assert.doesNotMatch(
        expected,
        /\bHTTP\b/,
        `${monitor_type}: expectation advertises HTTP`
      );
    }
    if (monitor_type === "tcp") {
      assert.doesNotMatch(
        expected,
        /degraded/,
        "tcp: expectation advertises a degraded threshold _tcp_check never applies"
      );
    }
  }
});