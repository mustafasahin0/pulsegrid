/**
 * Held-out regression test for issue #394 — the anomalies events error banner
 * must be cleared when the STATUS-FILTER reload succeeds.
 *
 * The issue body states the defect precisely:
 *
 *   "Any load fails — e.g. the initial Promise.all([...]) rejects, or a
 *   previous filter change rejected. The banner shows the message. The user
 *   changes the status filter. refreshEvents() succeeds: the rows, total and
 *   offset all update to the new filter. `error` is untouched, so the banner
 *   keeps showing the old failure beside data that loaded fine."
 *
 * `refreshEvents` (src/app/dashboard/anomalies/page.tsx) committed setEvents /
 * setEventsTotal / setEventsOffset and never touched `error`; its only caller
 * outside the two action handlers — the `[statusFilter]` effect — handled
 * only the rejection arm (`refreshEvents().catch(...)`). #391 / PR #392 fixed
 * the sibling PAGER path (`loadEventsPage`); this is the filter-reload
 * residue, and the banner ({error ? ... : null}) has no dismiss control.
 *
 * This file EXECUTES the shipped code — the `[statusFilter]` effect callback,
 * `refreshEvents`, `refreshOpenCount` and `ackEvent` are extracted from the
 * real page.tsx with the repo's own typescript devDep and driven against
 * stubbed React state setters and a stubbed api client. There is no DOM
 * harness: the repo ships no React renderer and no jsdom (the same constraint
 * anomaly-events-error-clear, anomaly-events-pager-rollback, monitor-labels
 * and logo-url-render work within). The banner consequence follows from
 * `error` being read in exactly one place — the `{error ? (...) : null}`
 * block.
 *
 * The safe fix shape (per the issue) is a clear in the EFFECT's success path,
 * NOT inside the shared `refreshEvents` helper: both action handlers run
 * `Promise.all([refreshEvents(), refreshOpenCount()])`, so a late clear in
 * the helper would run after the handler's catch and wipe a genuine
 * badge-refresh failure. Test 5 proves that hazard is not introduced: it
 * drives the REAL ackEvent against a controlled promise pair (the open-count
 * load rejects first, the filtered page resolves later) and asserts the error
 * survives the late success.
 *
 * Assertions are derived from the ISSUE BODY, not from the implementation.
 * They fail on the unfixed head and pass once fixed. Clearing in `.then`,
 * clearing inside a `try` block, or clearing at the top of the effect all
 * satisfy every assertion here, because what the issue asks for is that a
 * successful filter reload leaves no stale banner behind — not that the clear
 * be written in one particular syntactic position.
 *
 *   1. a successful status-filter reload clears the error a previous failed
 *      load left behind (bug prover — fails on the unfixed head)
 *   2. a failed status-filter reload still surfaces the error (guards against
 *      a "fix" that swallows failures or clears unconditionally)
 *   3. a successful reload still commits rows, total and the reset offset,
 *      with the new filter applied to the request (anti-vacuity)
 *   4. a later, failing filter change keeps the banner up (the clear must be
 *      conditional on success, not unconditional)
 *   5. Promise.all hazard: when refreshEvents resolves LATER than a rejected
 *      refreshOpenCount inside ackEvent, the error survives (fails only on a
 *      fix that puts the clear inside the shared refreshEvents helper)
 *
 * The source is read from the checkout rather than from a `git show` blob,
 * which is what every other test in this directory does and what makes the
 * test useful while a fix is still uncommitted; each extracted text is
 * asserted to be a verbatim substring of the file, and every extraction
 * anchor is asserted to occur EXACTLY once, so the test can never measure a
 * reconstruction — or the wrong function — instead of the shipped code.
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
assert.ok(
  pageSizeMatch,
  "ANOMALY_EVENT_PAGE_SIZE constant not found in page.tsx"
);
const PAGE_SIZE = Number(pageSizeMatch[1]);

// --- Parse the shipped file once and collect every extraction anchor ---------
// Using the TypeScript parser (rather than line/brace heuristics) keeps this
// robust to reformatting and extracts whatever the code currently is, so the
// test measures the shipped behavior instead of a hardcoded copy.
const sourceFile = ts.createSourceFile(
  "page.tsx",
  pageSrc,
  ts.ScriptTarget.ES2022,
  true,
  ts.ScriptKind.TSX
);

const varDecls = [];
const fnDecls = [];
const useEffectCalls = [];
(function visit(node) {
  if (ts.isVariableDeclaration(node)) varDecls.push(node);
  if (ts.isFunctionDeclaration(node)) fnDecls.push(node);
  if (
    ts.isCallExpression(node) &&
    ts.isIdentifier(node.expression) &&
    node.expression.text === "useEffect"
  ) {
    useEffectCalls.push(node);
  }
  ts.forEachChild(node, visit);
})(sourceFile);

/** Every anchor this test keys on must occur EXACTLY once — a second match
 * means the extraction is ambiguous and must be re-pinned deliberately. */
function exactlyOne(list, what) {
  assert.equal(
    list.length,
    1,
    `expected exactly one ${what} in page.tsx, found ${list.length} — the ` +
      "extraction anchor moved; re-pin this test deliberately, never silently"
  );
  return list[0];
}

const refreshEventsDecl = exactlyOne(
  varDecls.filter(
    (d) => ts.isIdentifier(d.name) && d.name.text === "refreshEvents"
  ),
  "refreshEvents declaration"
);
const refreshOpenCountDecl = exactlyOne(
  varDecls.filter(
    (d) => ts.isIdentifier(d.name) && d.name.text === "refreshOpenCount"
  ),
  "refreshOpenCount declaration"
);
const ackEventDecl = exactlyOne(
  fnDecls.filter((d) => d.name && d.name.text === "ackEvent"),
  "ackEvent function declaration"
);
// The effect keyed EXACTLY on [statusFilter] — the initial-load effect is
// keyed on [refresh] and must not be mistaken for it.
const statusFilterEffect = exactlyOne(
  useEffectCalls.filter((call) => {
    const deps = call.arguments[1];
    return (
      deps !== undefined &&
      ts.isArrayLiteralExpression(deps) &&
      deps.elements.length === 1 &&
      ts.isIdentifier(deps.elements[0]) &&
      deps.elements[0].text === "statusFilter"
    );
  }),
  "useEffect keyed on [statusFilter]"
);

// The anchors must still be shaped the way the extraction assumes — fail
// loudly if the file is restructured rather than silently extract a stub.
function useCallbackInit(decl, what) {
  const init = decl.initializer;
  assert.ok(
    init !== undefined &&
      ts.isCallExpression(init) &&
      ts.isIdentifier(init.expression) &&
      init.expression.text === "useCallback",
    `${what} is no longer a useCallback(...) call — extraction anchor moved`
  );
  return init.getText(sourceFile);
}

const refreshEventsSrc = useCallbackInit(refreshEventsDecl, "refreshEvents");
const refreshOpenCountSrc = useCallbackInit(
  refreshOpenCountDecl,
  "refreshOpenCount"
);
const effectCallbackSrc = statusFilterEffect.arguments[0].getText(sourceFile);
const ackEventSrc = ackEventDecl.getText(sourceFile);

// The extracted texts must BE the shipped texts — never a reconstruction.
for (const [what, text] of [
  ["refreshEvents", refreshEventsSrc],
  ["refreshOpenCount", refreshOpenCountSrc],
  ["[statusFilter] effect callback", effectCallbackSrc],
  ["ackEvent", ackEventSrc],
]) {
  assert.ok(
    pageSrc.includes(text),
    `the extracted ${what} text is not a verbatim substring of page.tsx`
  );
}
// Sanity: the effect really is the status-filter reload path, and the helper
// it calls really is the one the issue pins. Matched on the CALL, not on an
// empty argument list: issue #397's guard reaches the row commits through an
// OPTIONAL staleness predicate (`refreshEvents(() => cancelled)`), so pinning
// `()` here would assert on the call's signature instead of on the wiring this
// test exists to guard. The relaxed form still fails if the effect stops
// calling the helper at all, and every behavioural guarantee of this file
// (the verbatim-substring block above and the harness below it) is unchanged.
assert.ok(
  /refreshEvents\(/.test(effectCallbackSrc),
  "the [statusFilter] effect no longer calls the refreshEvents helper"
);
assert.ok(
  /listAnomalyEvents/.test(refreshEventsSrc),
  "refreshEvents no longer loads the events page"
);

// --- Compile the extracted code into a harness --------------------------------
// The harness injects every free variable the extracted code closes over.
// Built by string concatenation (not a template literal) so the extracted
// text can contain backticks / ${...} without breaking this file. `useCallback`
// is stubbed as the identity function, so the harness runs the shipped
// declarations verbatim.
const tmpDir = fs.mkdtempSync(
  path.join(os.tmpdir(), "pulsegrid-issue394-")
);
after(() => fs.rmSync(tmpDir, { recursive: true, force: true }));

const harnessSrc =
  "function buildAnomaliesPage(deps) {\n" +
  "  const { api, statusFilter, loading, ANOMALY_EVENT_PAGE_SIZE, useCallback,\n" +
  "          setEvents, setEventsTotal, setEventsOffset, setOpenCount, setError,\n" +
  "          setAckingId, errorMessage } = deps;\n" +
  "  const refreshEvents = " +
  refreshEventsSrc +
  ";\n" +
  "  const refreshOpenCount = " +
  refreshOpenCountSrc +
  ";\n" +
  "  const runFilterEffect = " +
  effectCallbackSrc +
  ";\n" +
  ackEventSrc +
  "\n" +
  "  return { runFilterEffect, ackEvent };\n" +
  "}\n" +
  "module.exports = { buildAnomaliesPage };\n";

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
const { buildAnomaliesPage } = createRequire(import.meta.url)(
  path.join(tmpDir, "harness.js")
);
assert.equal(typeof buildAnomaliesPage, "function");

// --- Fixtures ------------------------------------------------------------------
const FAILURE = "simulated 500 from GET /anomalies/events";
const SEED_ROWS = [{ id: 900 }]; // what is on screen before the filter change
const NEW_ROWS = [{ id: 101 }, { id: 102 }]; // what the new filter loads
const NEW_TOTAL = 42;

/** Drain pending microtasks — every stubbed api promise settles on the queue,
 * so one macrotask turn (two, for safety) runs the whole effect/handler
 * chain to completion without any wall-clock racing. */
const settle = () => new Promise((resolve) => setTimeout(resolve, 0));
const settleTwice = async () => {
  await settle();
  await settle();
};

/**
 * Build the shipped effect + refreshEvents + refreshOpenCount + ackEvent
 * against one mutable fake-React state cell set (last-write wins, the React
 * semantics for state updates separated by an await) and a stubbed api client.
 * `changeFilter(statusFilter)` simulates a React re-render: refreshEvents is
 * recreated with the new value and the effect re-runs with it, exactly as the
 * real component does when the user picks a different status.
 */
function makeHarness() {
  const state = {
    events: SEED_ROWS,
    eventsTotal: 1,
    eventsOffset: 3, // the user had paged; a filter reload resets to page 0
    openCount: 0,
    error: null,
    ackingId: null,
  };
  const requested = [];
  const control = { failEvents: false };
  const api = {
    listAnomalyEvents: async (params) => {
      requested.push(params);
      if (control.failEvents) {
        throw new Error(FAILURE);
      }
      return {
        items: NEW_ROWS,
        total: NEW_TOTAL,
        limit: params.limit,
        offset: params.offset,
      };
    },
    acknowledgeAnomalyEvent: async (id) => ({ id }),
  };
  let current = null;
  const build = (statusFilter) =>
    buildAnomaliesPage({
      api,
      statusFilter,
      loading: false,
      ANOMALY_EVENT_PAGE_SIZE: PAGE_SIZE,
      useCallback: (fn) => fn,
      setEvents: (v) => {
        state.events = v;
      },
      setEventsTotal: (v) => {
        state.eventsTotal = v;
      },
      setEventsOffset: (v) => {
        state.eventsOffset = v;
      },
      setOpenCount: (v) => {
        state.openCount = v;
      },
      setError: (v) => {
        state.error = v;
      },
      setAckingId: (v) => {
        state.ackingId = v;
      },
      errorMessage: (e) => String((e && e.message) || e),
    });
  current = build("");
  return {
    state,
    requested,
    control,
    changeFilter: (statusFilter) => {
      current = build(statusFilter);
    },
    runFilterEffect: () => current.runFilterEffect(),
    ackEvent: (event) => current.ackEvent(event),
  };
}

// --- 1. A successful filter reload clears the stale banner (bug prover) -------
test("a successful status-filter reload clears the error a previous failed load left behind", async () => {
  const h = makeHarness();

  // Phase A — the earlier failure: a filter reload rejects and the banner
  // goes up (the issue's "a previous filter change rejected" scenario).
  h.control.failEvents = true;
  h.changeFilter("open");
  h.runFilterEffect();
  await settleTwice();

  assert.equal(h.state.error, FAILURE, "the failed reload must set the banner");
  assert.deepEqual(
    h.state.events,
    SEED_ROWS,
    "a failed reload must not swap the rows"
  );
  assert.equal(
    h.state.eventsOffset,
    3,
    "a failed reload must not reset the offset"
  );

  // Phase B — the user changes the filter again and this time it succeeds.
  h.control.failEvents = false;
  h.changeFilter("acknowledged");
  h.runFilterEffect();
  await settleTwice();

  // The new filter was applied to the request…
  const lastReq = h.requested[h.requested.length - 1];
  assert.equal(
    lastReq.status,
    "acknowledged",
    "the reload must request the new status filter"
  );
  // …its rows, total and reset offset committed…
  assert.deepEqual(
    h.state.events,
    NEW_ROWS,
    "the successful reload must swap in its rows"
  );
  assert.equal(h.state.eventsTotal, NEW_TOTAL);
  assert.equal(
    h.state.eventsOffset,
    0,
    "a filter reload resets to the first page"
  );
  // …and the banner no longer describes the superseded failure.
  assert.equal(
    h.state.error,
    null,
    `a successful status-filter reload must clear the stale error banner, ` +
      `but error is still ${JSON.stringify(
        h.state.error
      )} — the banner would keep showing an old failure next to rows that ` +
      `loaded correctly (#394)`
  );
});

// --- 2. A rejected filter reload still surfaces the error ----------------------
test("a failed status-filter reload still surfaces the error", async () => {
  const h = makeHarness();
  h.control.failEvents = true;
  h.changeFilter("acknowledged");
  h.runFilterEffect();
  await settleTwice();

  assert.equal(
    h.state.error,
    FAILURE,
    "a rejected filter reload must set the banner to the failure message — " +
      "clearing it on success must not come at the cost of reporting real " +
      "failures"
  );
  assert.deepEqual(
    h.state.events,
    SEED_ROWS,
    "a failed reload must not swap the rows"
  );
});

// --- 3. A successful reload still commits everything (anti-vacuity) -----------
test("a successful status-filter reload commits rows, total and offset with the filter applied", async () => {
  const h = makeHarness();
  h.changeFilter("open");
  h.runFilterEffect();
  await settleTwice();

  assert.deepEqual(
    h.requested.map((p) => [p.status, p.limit, p.offset]),
    [["open", PAGE_SIZE, 0]],
    "the reload must request the filtered first page"
  );
  assert.deepEqual(h.state.events, NEW_ROWS);
  assert.equal(h.state.eventsTotal, NEW_TOTAL);
  assert.equal(
    h.state.eventsOffset,
    0,
    "offset must reset on a successful filter reload (a fix that stopped " +
      "writing it would pass test 1 but break the pager)"
  );
  assert.equal(h.state.error, null, "a clean reload must not set an error");
});

// --- 4. Clearing is conditional on success -------------------------------------
test("a later failing filter change keeps the error banner up", async () => {
  const h = makeHarness();

  // First change succeeds — nothing stale to clear, no error.
  h.changeFilter("open");
  h.runFilterEffect();
  await settleTwice();
  assert.equal(h.state.error, null);

  // Second change fails — the banner must describe THIS failure.
  h.control.failEvents = true;
  h.changeFilter("acknowledged");
  h.runFilterEffect();
  await settleTwice();

  assert.equal(
    h.state.error,
    FAILURE,
    "a failing filter reload must surface its own error — the clear has to " +
      "be conditional on the load succeeding, not unconditional"
  );
  assert.deepEqual(
    h.state.events,
    NEW_ROWS,
    "the rows stay as the last successful load left them"
  );
});

// --- 5. The Promise.all hazard is NOT introduced --------------------------------
test("a late successful refreshEvents does not wipe ackEvent's badge-refresh failure", async () => {
  // Controlled promise pair: the filtered page load stays PENDING until this
  // test resolves it, while the open-count load rejects immediately — the
  // exact interleaving the issue warns about (refreshOpenCount rejects while
  // refreshEvents resolves later). Both the REAL ackEvent and the REAL
  // refreshEvents/refreshOpenCount run; only the api client is stubbed, so a
  // clear placed inside refreshEvents would be caught here.
  let resolveFilteredPage;
  const filteredPage = new Promise((resolve) => {
    resolveFilteredPage = resolve;
  });
  const seenStatuses = [];
  const api = {
    acknowledgeAnomalyEvent: async (id) => ({ id }),
    listAnomalyEvents: (params) => {
      seenStatuses.push(params.status ?? "");
      if (params.status === "open") {
        return Promise.reject(new Error(FAILURE));
      }
      return filteredPage;
    },
  };
  const state = {
    events: SEED_ROWS,
    eventsTotal: 1,
    eventsOffset: 0,
    openCount: 0,
    error: null,
    ackingId: null,
  };
  const page = buildAnomaliesPage({
    api,
    statusFilter: "",
    loading: false,
    ANOMALY_EVENT_PAGE_SIZE: PAGE_SIZE,
    useCallback: (fn) => fn,
    setEvents: (v) => {
      state.events = v;
    },
    setEventsTotal: (v) => {
      state.eventsTotal = v;
    },
    setEventsOffset: (v) => {
      state.eventsOffset = v;
    },
    setOpenCount: (v) => {
      state.openCount = v;
    },
    setError: (v) => {
      state.error = v;
    },
    setAckingId: (v) => {
      state.ackingId = v;
    },
    errorMessage: (e) => String((e && e.message) || e),
  });

  const ackDone = page.ackEvent({ id: 42 });
  // Let the ack handler run to completion: acknowledge resolves, the
  // open-count call rejects, Promise.all rejects, the catch sets the banner,
  // the finally clears ackingId.
  await ackDone;
  await settleTwice();

  assert.equal(
    state.error,
    FAILURE,
    "the ack handler must surface the badge-refresh failure"
  );
  assert.equal(
    state.ackingId,
    null,
    "the ack handler's finally must clear ackingId"
  );
  assert.deepEqual(
    seenStatuses,
    ["", "open"],
    "Promise.all must run the filtered reload and the badge refresh together"
  );

  // Now the late success lands — AFTER the catch already ran.
  resolveFilteredPage({
    items: NEW_ROWS,
    total: NEW_TOTAL,
    limit: PAGE_SIZE,
    offset: 0,
  });
  await settleTwice();

  assert.deepEqual(
    state.events,
    NEW_ROWS,
    "the late successful page still commits its rows"
  );
  assert.equal(
    state.error,
    FAILURE,
    "a late successful refreshEvents must NOT wipe the genuine failure — " +
      "clearing inside the shared refreshEvents helper would race the " +
      "ack/evaluate handlers' Promise.all([refreshEvents(), " +
      "refreshOpenCount()]) and erase a real error (#394)"
  );
});
