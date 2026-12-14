/**
 * Held-out regression test for issue #391 — the anomalies events error banner
 * must be cleared when a page load succeeds.
 *
 * The issue body states the failure precisely:
 *
 *   "A transient failure (500, network blip, offline) on a page navigation sets
 *   `error` and shows the banner. The user clicks Next/Prev again and it
 *   succeeds: the new rows, total and offset commit, but `error` is never
 *   cleared, so the banner keeps showing the old failure message alongside
 *   correct data."
 *
 * `loadEventsPage` (src/app/dashboard/anomalies/page.tsx) wrote the rows, the
 * total and the offset on success and never touched `error`; only its `catch`
 * wrote it. The banner renders whenever `error` is truthy and has no dismiss
 * control, so a superseded failure stayed on screen next to data that had
 * loaded fine, clearing only if the user happened to save/toggle/delete a rule,
 * run an evaluation or acknowledge an event — the five handlers that already
 * follow this file's "a fresh action drops the stale banner" convention.
 *
 * This file EXECUTES the shipped `loadEventsPage` — extracted from the real
 * page.tsx with the repo's own typescript devDep and driven against stubbed
 * React state setters and a stubbed api client. There is no DOM harness: the
 * repo ships no React renderer and no jsdom (the same constraint
 * anomaly-events-pager-rollback, monitor-labels, logo-url-render and
 * invite-accept work within). The banner consequence follows from `error`
 * being read in exactly one place — the `{error ? (...) : null}` block.
 *
 * Assertions are derived from the ISSUE BODY, not from the implementation.
 * They fail on the unfixed head and pass once fixed. Like the #388 test, this
 * one proves the BEHAVIOR, not one implementation: clearing `error` at the top
 * of the function or in the success path both satisfy every assertion here,
 * because what the issue asks for is that a successful load leaves no stale
 * banner behind.
 *
 *   1. a successful page load clears the error a previous failed load left
 *      behind (bug prover — fails on the unfixed head, passes once fixed)
 *   2. a rejected page load still surfaces the error (guards against a "fix"
 *      that simply stops writing `error` in the catch)
 *   3. a clean successful load still commits rows, total and offset (anti-
 *      vacuity, and it re-checks the #389 commit-after-success shape)
 *   4. a retry that fails AGAIN keeps the banner up (the clearing must be
 *      conditional on success, not unconditional)
 *
 * The source is read from the checkout rather than from a `git show` blob,
 * which is what every other test in this directory does and what makes the
 * test useful while a fix is still uncommitted; the extracted function text is
 * asserted to be a verbatim substring of the file so the test can never
 * measure a reconstruction instead of the shipped code.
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
const PAGE_REL = path.join("src", "app", "dashboard", "anomalies", "page.tsx");
const pageSrc = fs.readFileSync(path.join(frontendDir, PAGE_REL), "utf8");

// --- The transpiler must be the one package-lock.json pins -------------------
// `ts.transpileModule` output can differ between compiler releases, so a test
// that silently ran against a different typescript than the repo locks would
// not be measuring the code CI measures. Assert version-exact, not merely that
// typescript is installed.
const lock = JSON.parse(
  fs.readFileSync(path.join(frontendDir, "package-lock.json"), "utf8")
);
const lockedTsVersion =
  lock.packages && lock.packages["node_modules/typescript"]
    ? lock.packages["node_modules/typescript"].version
    : undefined;
assert.ok(
  lockedTsVersion,
  "frontend/package-lock.json pins no node_modules/typescript entry"
);
assert.equal(
  ts.version,
  lockedTsVersion,
  `this test compiles with typescript ${ts.version} but package-lock.json ` +
    `pins ${lockedTsVersion} — run \`npm ci\` so the transpiler matches the ` +
    "repo's lockfile"
);

// --- The page-size constant, read from the real source -----------------------
const pageSizeMatch = /const\s+ANOMALY_EVENT_PAGE_SIZE\s*=\s*(\d+)/.exec(
  pageSrc
);
assert.ok(pageSizeMatch, "ANOMALY_EVENT_PAGE_SIZE constant not found in page.tsx");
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
// The extracted text must BE the shipped text — never a reconstruction.
assert.ok(
  pageSrc.includes(fnText),
  "the extracted loadEventsPage text is not a verbatim substring of page.tsx"
);
assert.ok(
  /setEventsOffset\(/.test(fnText),
  "loadEventsPage no longer writes eventsOffset — there is nothing to page"
);

// --- Compile the extracted function into a harness ---------------------------
// The harness injects every free variable loadEventsPage closes over. Built by
// string concatenation (not a template literal) so the extracted text can
// contain backticks / ${...} without breaking this file.
const tmpDir = fs.mkdtempSync(
  path.join(os.tmpdir(), "pulsegrid-issue391-")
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

// --- Fixtures: TOTAL events paged into chunks of PAGE_SIZE -------------------
const TOTAL = PAGE_SIZE * 2 + 10;
const FAILURE = "simulated 500 from GET /anomalies/events";
const rows = (first, count) =>
  Array.from({ length: count }, (_, i) => ({ id: first + i }));
const pageAt = (offset) =>
  rows(offset + 1, Math.min(PAGE_SIZE, TOTAL - offset));
const idsOf = (list) => list.map((r) => r.id);

/**
 * Build a loadEventsPage bound to a mutable fake-React state cell (last-write
 * wins, the React semantics for state updates separated by an await) and a
 * stubbed api client. `shouldFail(offset, callNumber)` returns true to reject
 * that request with a simulated 500; the call number lets a test fail only the
 * FIRST attempt at an offset and let the retry through.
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
        throw new Error(FAILURE);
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

// --- 1. A successful load clears the stale banner (bug prover) ---------------
test("a successful page load clears the error a previous failed load left behind", async () => {
  const { state, requested, loadEventsPage } = harness({
    // Page 2 rejects on its FIRST request only, so the retry succeeds.
    shouldFail: (offset, n) => offset === PAGE_SIZE && n === 1,
  });

  // First Next click: the fetch for page 2 rejects.
  await loadEventsPage(PAGE_SIZE);

  // The failure is surfaced…
  assert.equal(state.error, FAILURE, "the failed load must set the banner");
  // …and #389 still holds: the offset did not advance past the page on screen.
  assert.equal(
    state.eventsOffset,
    0,
    "#389: a rejected fetch must not advance eventsOffset"
  );

  // Second Next click: the handler re-derives its target from eventsOffset
  // (Next calls loadEventsPage(eventsOffset + PAGE_SIZE)), so it retries the
  // page that failed — and this time it succeeds.
  await loadEventsPage(state.eventsOffset + PAGE_SIZE);

  // The failed page was re-requested, not skipped past…
  assert.deepEqual(
    requested,
    [PAGE_SIZE, PAGE_SIZE],
    "the retry must re-request the page that failed (#388)"
  );
  // …its rows, total and offset committed…
  assert.deepEqual(
    idsOf(state.events),
    idsOf(pageAt(PAGE_SIZE)),
    "the successful retry must swap in its rows"
  );
  assert.equal(state.eventsTotal, TOTAL);
  assert.equal(
    state.eventsOffset,
    PAGE_SIZE,
    "#389: the offset commits only once the page is actually on screen"
  );
  // …and the banner no longer describes the superseded failure.
  assert.equal(
    state.error,
    null,
    `a successful page load must clear the stale error banner, but error is ` +
      `still ${JSON.stringify(state.error)} — the banner would keep showing a ` +
      `failure next to rows that loaded correctly (#391)`
  );
});

// --- 2. A rejected load still surfaces the error -----------------------------
test("a rejected page load still surfaces the error", async () => {
  const { state, loadEventsPage } = harness({
    // Every attempt at this offset rejects.
    shouldFail: (offset) => offset === PAGE_SIZE,
  });

  await loadEventsPage(PAGE_SIZE);

  assert.equal(
    state.error,
    FAILURE,
    "a rejected load must set the banner to the failure message — clearing it " +
      "on success must not come at the cost of reporting real failures"
  );
});

// --- 3. A clean successful load still commits everything (anti-vacuity) ------
test("a clean successful page load commits rows, total and offset", async () => {
  const { state, requested, loadEventsPage } = harness(); // no failures

  await loadEventsPage(PAGE_SIZE);

  assert.deepEqual(requested, [PAGE_SIZE]);
  assert.deepEqual(
    idsOf(state.events),
    idsOf(pageAt(PAGE_SIZE)),
    "a successful load must swap in the requested page's rows"
  );
  assert.equal(state.eventsTotal, TOTAL);
  assert.equal(
    state.eventsOffset,
    PAGE_SIZE,
    "offset must advance on a successful fetch (a fix that stopped writing it " +
      "would pass test 1 but break pagination)"
  );
  assert.equal(state.error, null, "a successful load must not set an error");
});

// --- 4. Clearing is conditional on success -----------------------------------
test("a retry that fails again keeps the error banner up", async () => {
  const { state, requested, loadEventsPage } = harness({
    // Every attempt at this offset rejects — the retry fails too.
    shouldFail: (offset) => offset === PAGE_SIZE,
  });

  await loadEventsPage(PAGE_SIZE);
  assert.ok(state.error, "the first failure is surfaced");

  // The retry hits the same offset (eventsOffset never advanced) and fails too.
  await loadEventsPage(state.eventsOffset + PAGE_SIZE);

  assert.deepEqual(
    requested,
    [PAGE_SIZE, PAGE_SIZE],
    "the retry must re-request the page that failed (#388)"
  );
  assert.equal(
    state.error,
    FAILURE,
    "a second consecutive failure must keep the banner up — the clearing has " +
      "to be conditional on the load succeeding, not unconditional"
  );
  assert.equal(
    state.eventsOffset,
    0,
    "#389: repeated failures must not advance eventsOffset either"
  );
});