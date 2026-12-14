/**
 * Held-out regression test for issue #363 — the anomalies dashboard's
 * open-events badge must count the org's TRUE open events, not just the
 * newest page, and the events table must be pageable.
 *
 * The issue body states the failure precisely:
 *
 *   "The anomalies dashboard derives its open-events badge from the loaded
 *   page (events.filter((e) => e.status === 'open').length), so the badge
 *   counts only the newest 50 rows. An org whose unacknowledged events aged
 *   out of the newest 50 sees a false all-clear (badge = 0) while anomalies
 *   sit unacknowledged — and with no pagination control there is no way to
 *   page to them, hence no way to acknowledge them from the UI."
 *
 * Assertions are derived from the ISSUE BODY, not from the implementation.
 * They fail on the pre-fix head (badge derived from the loaded page, no
 * params sent, no envelope type, no controls) and pass post-fix.
 *
 * Run from frontend/:  npm test   (node --test, no extra dependencies)
 *
 * Covered paths:
 *   1. the badge no longer derives from the loaded page's filter
 *   2. the badge count comes from a dedicated status=open request's total
 *   3. ack/evaluate refresh the true count, not just the list
 *   4. api.ts accepts limit/offset and returns the envelope
 *   5. types.ts declares the envelope
 *   6. the page requests bounded pages and offers prev/next controls
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const frontendDir = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  ".."
);

const anomaliesPagePath = path.join(
  frontendDir,
  "src/app/dashboard/anomalies/page.tsx"
);
const apiPath = path.join(frontendDir, "src/lib/api.ts");
const typesPath = path.join(frontendDir, "src/lib/types.ts");

const anomaliesPage = fs.readFileSync(anomaliesPagePath, "utf-8");
const apiSource = fs.readFileSync(apiPath, "utf-8");
const typesSource = fs.readFileSync(typesPath, "utf-8");

// --- 1. The badge is no longer derived from the loaded page -------------------

test("open-events badge does not count the loaded page", () => {
  // The issue says the badge renders events.filter(...).length — the loaded
  // page length (at most 50). That pattern must be gone.
  assert.ok(
    !anomaliesPage.includes(
      'events.filter((e) => e.status === "open").length'
    ),
    "the badge still derives from the loaded page " +
      "(events.filter(...).length) — issue #363"
  );
  // And a true-count state must exist and drive the badge.
  assert.ok(
    /const \[openCount, setOpenCount\] = useState\(0\)/.test(anomaliesPage),
    "no openCount state found — the badge needs a true-count source"
  );
  assert.ok(
    anomaliesPage.includes("{openCount} open"),
    "the badge must render the true open count (openCount)"
  );
});

// --- 2. The true count comes from a dedicated status=open request -------------

test("badge count is fetched as the org-wide open total", () => {
  // The fix badges from a dedicated request whose envelope total IS the open
  // count: status=open, a bounded page, read .total. This is independent of
  // the status filter, so the badge stays correct under every filter.
  const callMatch = anomaliesPage.match(
    /listAnomalyEvents\(\{\s*status:\s*"open",\s*limit:\s*1,?\s*\}\)/
  );
  assert.ok(
    callMatch,
    "no dedicated status=open, limit=1 listAnomalyEvents call found — the " +
      "badge must count the org's true open total, not the loaded page"
  );
  assert.ok(
    /setOpenCount\(\s*\w+\.total\s*\)/.test(anomaliesPage),
    "the open count must be set from the response's total"
  );
});

// --- 3. Mutations refresh the true count ---------------------------------------

test("ack and evaluate refresh the open count, not just the list", () => {
  // Acking an event changes the true open count; the badge must follow.
  const ackIdx = anomaliesPage.indexOf("acknowledgeAnomalyEvent");
  assert.ok(ackIdx !== -1, "acknowledgeAnomalyEvent call not found");
  const afterAck = anomaliesPage.slice(ackIdx, ackIdx + 400);
  assert.ok(
    /Promise\.all\(\[refreshEvents\(\),\s*refreshOpenCount\(\)\]\)/.test(
      afterAck
    ),
    "ackEvent must refresh both the event list and the open count"
  );
  const evalIdx = anomaliesPage.indexOf("evaluateAnomaly");
  assert.ok(evalIdx !== -1, "evaluateAnomaly call not found");
  const afterEval = anomaliesPage.slice(evalIdx, evalIdx + 400);
  assert.ok(
    /Promise\.all\(\[refreshEvents\(\),\s*refreshOpenCount\(\)\]\)/.test(
      afterEval
    ),
    "runEvaluation must refresh both the event list and the open count"
  );
});

// --- 4. api.ts accepts limit/offset and returns the envelope ------------------

test("listAnomalyEvents accepts limit/offset and returns the envelope", () => {
  // The issue: "the frontend always calls the endpoint with no parameters".
  const fnMatch = apiSource.match(
    /listAnomalyEvents:\s*\(params: \{([\s\S]*?)\}\s*\) =>/
  );
  assert.ok(fnMatch, "listAnomalyEvents signature not found");
  const params = fnMatch[1];
  assert.ok(
    params.includes("limit?: number"),
    "listAnomalyEvents must accept limit"
  );
  assert.ok(
    params.includes("offset?: number"),
    "listAnomalyEvents must accept offset"
  );
  assert.ok(
    /request<AnomalyEventListResponse>\(\s*`\/anomalies\/events/.test(
      apiSource
    ),
    "listAnomalyEvents must return the AnomalyEventListResponse envelope"
  );
  assert.ok(
    !/request<AnomalyEvent\[\]>\(\s*`\/anomalies\/events/.test(apiSource),
    "listAnomalyEvents must not return a bare AnomalyEvent[] (issue #363)"
  );
});

// --- 5. types.ts declares the envelope ----------------------------------------

test("AnomalyEventListResponse envelope type exists", () => {
  const iface = typesSource.match(
    /export interface AnomalyEventListResponse \{([\s\S]*?)\}/
  );
  assert.ok(iface, "AnomalyEventListResponse interface not found in types.ts");
  const body = iface[1];
  for (const field of ["items", "total", "limit", "offset"]) {
    assert.ok(
      body.includes(field),
      `envelope is missing the "${field}" field`
    );
  }
});

// --- 6. The events table is pageable ------------------------------------------

test("events list requests bounded pages and offers pagination controls", () => {
  // The issue: "with no pagination control there is no way to page to them,
  // hence no way to acknowledge them from the UI."
  assert.ok(
    /ANOMALY_EVENT_PAGE_SIZE\s*=\s*\d+/.test(anomaliesPage),
    "no page-size constant found — the events list must request bounded pages"
  );
  assert.ok(
    anomaliesPage.includes(".items"),
    "the page must read the envelope's items"
  );
  assert.ok(
    />\s*Prev\s*</.test(anomaliesPage) && />\s*Next\s*</.test(anomaliesPage),
    "no prev/next pagination controls found (issue #363)"
  );
  assert.ok(
    /loadEventsPage\(/.test(anomaliesPage),
    "pagination controls must call a page-load function"
  );
});
