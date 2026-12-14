/**
 * Held-out regression test for issue #388 — the anomalies events pager must not
 * advance `eventsOffset` when a page fetch fails.
 *
 * The issue: `loadEventsPage` (src/app/dashboard/anomalies/page.tsx) wrote the
 * new offset into React state *before* the request and never put it back in the
 * `catch`. The footer range and both pager buttons derive solely from
 * `eventsOffset`/`eventsTotal`, and the Next handler re-derives its own target
 * from that same offset. A rejected page fetch therefore left the offset
 * describing a page whose rows were never loaded: the footer reported a range
 * that was not on screen, Prev became wrongly enabled, and the next Next skipped
 * a whole page of events (never requested, no longer reachable by paging
 * forward).
 *
 * This file EXECUTES the shipped `loadEventsPage` — extracted from the real
 * page.tsx with the repo's own typescript devDep and driven against stubbed
 * React state setters and a stubbed api client. There is no DOM harness: the
 * repo ships no React renderer and no jsdom (same constraint monitor-labels,
 * logo-url-render and invite-accept tests work within). It proves the
 * BEHAVIOR, not one implementation: both fix shapes the issue names — roll the
 * offset back when the fetch rejects, or commit it only after a successful
 * fetch — satisfy every assertion here.
 *
 * Assertions are derived from the ISSUE BODY, not from the implementation:
 *   1. a rejected fetch leaves eventsOffset on the page actually on screen
 *      (bug prover — fails on the unfixed head, passes once fixed)
 *   2. a successful fetch still advances eventsOffset and swaps in the rows
 *      (guards against a "fix" that simply stops writing the offset)
 *   3. after a failed Next, the next navigation retries the failed page instead
 *      of silently skipping it (the user-visible consequence, bug prover)
 *
 * Run from frontend/:  npm test   (node --test, no extra dependencies)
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
const PAGE_REL = path.join(
  "src",
  "app",
  "dashboard",
  "anomalies",
  "page.tsx"
);
const pageSrc = fs.readFileSync(path.join(frontendDir, PAGE_REL), "utf8");

// --- The page-size constant, read from the real source ----------------------
const pageSizeMatch = /const\s+ANOMALY_EVENT_PAGE_SIZE\s*=\s*(\d+)/.exec(
  pageSrc
);
assert.ok(
  pageSizeMatch,
  "ANOMALY_EVENT_PAGE_SIZE constant not found in page.tsx"
);
const PAGE_SIZE = Number(pageSizeMatch[1]);

// --- Extract loadEventsPage's exact source text with the real parser --------
// Using the TypeScript parser (rather than line/brace heuristics) keeps this
// robust to reformatting and extracts whatever the function currently is, so
// the test measures the shipped behavior instead of a hardcoded copy.
const sourceFile = ts.createSourceFile(
  "page.tsx",
  pageSrc,
  ts.ScriptTarget.ES2022,
  true,
  ts.ScriptKind.TSX
);
let fnNode = null;
(function visit(node) {
  if (
    ts.isFunctionDeclaration(node) &&
    node.name &&
    node.name.text === "loadEventsPage"
  ) {
    fnNode = node;
  }
  ts.forEachChild(node, visit);
})(sourceFile);
assert.ok(fnNode, "loadEventsPage function declaration not found in page.tsx");
const fnText = fnNode.getText(sourceFile);
assert.ok(
  /setEventsOffset\(/.test(fnText),
  "loadEventsPage no longer writes eventsOffset — there is nothing to page"
);

// --- Compile the extracted function into a harness --------------------------
// The harness injects every free variable loadEventsPage closes over. Built by
// string concatenation (not a template literal) so the extracted text can
// contain backticks / ${...} without breaking this file.
const tmpDir = fs.mkdtempSync(
  path.join(os.tmpdir(), "pulsegrid-issue388-")
);
after(() => fs.rmSync(tmpDir, { recursive: true, force: true }));

const harnessSrc =
  "function buildLoadEventsPage(deps) {\n" +
  "  const { api, statusFilter, ANOMALY_EVENT_PAGE_SIZE, setEvents, setEventsTotal,\n" +
  "          setEventsOffset, setError, errorMessage } = deps;\n" +
  fnText +
  "\n  return loadEventsPage;\n" +
  "}\n" +
  "module.exports = { buildLoadEventsPage };\n";

const compiled = ts.transpileModule(harnessSrc, {
  fileName: "harness.ts",
  compilerOptions: {
    module: ts.ModuleKind.CommonJS,
    target: ts.ScriptTarget.ES2022,
  },
});
assert.equal(
  (compiled.diagnostics || []).length,
  0,
  "harness failed to transpile: " +
    (compiled.diagnostics || [])
      .map((d) => ts.flattenDiagnosticMessageText(d.messageText, " "))
      .join("; ")
);
fs.writeFileSync(path.join(tmpDir, "harness.js"), compiled.outputText);
const { buildLoadEventsPage } = createRequire(import.meta.url)(
  path.join(tmpDir, "harness.js")
);
assert.equal(typeof buildLoadEventsPage, "function");

// --- Fixtures: TOTAL events paged into chunks of PAGE_SIZE ------------------
// With the shipped PAGE_SIZE (25) this is 60 events across 3 pages, matching
// the issue's scenario; the arithmetic adapts if the constant ever changes.
const TOTAL = PAGE_SIZE * 2 + 10;
const rows = (first, count) =>
  Array.from({ length: count }, (_, i) => ({ id: first + i }));
const pageAt = (offset) =>
  rows(offset + 1, Math.min(PAGE_SIZE, TOTAL - offset));
const idsOf = (list) => list.map((r) => r.id);

/**
 * Build a loadEventsPage bound to a mutable fake-React state cell (last-write
 * wins, the React semantics for state updates separated by an await) and a
 * stubbed api client. `shouldFail(offset, callNumber)` returns true to reject
 * that request with a simulated 500.
 */
function harness({ shouldFail = null, statusFilter = "" } = {}) {
  const state = {
    events: pageAt(0),
    eventsTotal: TOTAL,
    eventsOffset: 0,
    error: null,
  };
  const requested = [];
  let callNumber = 0;
  const api = {
    listAnomalyEvents: async (params) => {
      callNumber += 1;
      requested.push(params.offset);
      if (shouldFail && shouldFail(params.offset, callNumber)) {
        throw new Error("simulated 500 from GET /anomalies/events");
      }
      return {
        items: pageAt(params.offset),
        total: TOTAL,
        limit: params.limit,
        offset: params.offset,
      };
    },
  };
  const loadEventsPage = buildLoadEventsPage({
    api,
    statusFilter,
    ANOMALY_EVENT_PAGE_SIZE: PAGE_SIZE,
    setEvents: (v) => {
      state.events = v;
    },
    setEventsTotal: (v) => {
      state.eventsTotal = v;
    },
    setEventsOffset: (v) => {
      state.eventsOffset = v;
    },
    setError: (v) => {
      state.error = v;
    },
    errorMessage: (e) => String((e && e.message) || e),
  });
  return { state, requested, loadEventsPage };
}

// --- 1. A rejected fetch must not advance the offset (bug prover) -----------
test("a rejected page fetch leaves eventsOffset on the page actually shown", async () => {
  const { state, requested, loadEventsPage } = harness({
    shouldFail: (offset) => offset === PAGE_SIZE,
  });

  // The user is on page 1 (rows 1..PAGE_SIZE, offset 0) and clicks Next.
  await loadEventsPage(PAGE_SIZE);

  // The request for the target page was actually attempted…
  assert.deepEqual(
    requested,
    [PAGE_SIZE],
    "the pager must request the target page"
  );
  // …the failure is surfaced to the user…
  assert.ok(state.error, "a rejected fetch must set the error banner");
  // …but the offset must NOT have advanced past the page still on screen.
  assert.equal(
    state.eventsOffset,
    0,
    `eventsOffset advanced to ${state.eventsOffset} after a rejected fetch; the ` +
      "pager would describe a page whose rows were never loaded (#388)"
  );
  // The displayed rows are unchanged (still page 1)…
  assert.deepEqual(idsOf(state.events), idsOf(pageAt(0)));
  // …so the offset and the first row on screen must agree (the footer range and
  // the Prev/Next disabled flags are both derived from eventsOffset).
  assert.equal(
    state.events[0].id,
    state.eventsOffset + 1,
    `pager offset (${state.eventsOffset}) disagrees with the first row on ` +
      `screen (${state.events[0].id}) — footer/controls describe the wrong page (#388)`
  );
});

// --- 2. A successful fetch must still advance the offset (anti-vacuity) -----
test("a successful page fetch advances eventsOffset and swaps in the rows", async () => {
  const { state, requested, loadEventsPage } = harness(); // no failures

  await loadEventsPage(PAGE_SIZE);

  assert.deepEqual(requested, [PAGE_SIZE]);
  assert.equal(
    state.eventsOffset,
    PAGE_SIZE,
    "offset must advance on a successful fetch (a fix that never writes it " +
      "would pass test 1 but break pagination)"
  );
  assert.deepEqual(idsOf(state.events), idsOf(pageAt(PAGE_SIZE)));
  assert.equal(state.eventsTotal, TOTAL);
  assert.equal(state.error, null, "a successful fetch must not set an error");
});

// --- 3. A failed page is retried, not skipped (consequence prover) ----------
test("after a failed Next, the next navigation retries the failed page", async () => {
  // Page 2 rejects only its FIRST request, then succeeds.
  const { state, requested, loadEventsPage } = harness({
    shouldFail: (offset, n) => offset === PAGE_SIZE && n === 1,
  });

  // First Next click: the fetch for page 2 rejects.
  await loadEventsPage(PAGE_SIZE);
  assert.ok(state.error, "the first failure is surfaced");

  // Second Next click: the button re-derives its target from eventsOffset
  // (the Next handler calls loadEventsPage(eventsOffset + PAGE_SIZE)).
  await loadEventsPage(state.eventsOffset + PAGE_SIZE);

  // The failed page must be re-requested — not skipped past to the next one.
  assert.deepEqual(
    requested,
    [PAGE_SIZE, PAGE_SIZE],
    "the second Next must retry the page that failed, not skip to the page " +
      "after it (#388: a whole page of events would be silently skipped)"
  );
  // Page 2 (rows PAGE_SIZE+1 .. 2*PAGE_SIZE) is now on screen.
  assert.deepEqual(idsOf(state.events), idsOf(pageAt(PAGE_SIZE)));
  assert.equal(state.eventsOffset, PAGE_SIZE);
});