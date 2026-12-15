/**
 * Held-out regression test for issue #397 — the anomalies `[statusFilter]`
 * reload effect must guard against OUT-OF-ORDER responses.
 *
 * The issue body states the defect precisely:
 *
 *   "The `[statusFilter]` reload effect has no cancellation guard, so two
 *   filter changes in quick succession can leave the table showing rows for a
 *   filter the user did not select. ... changing the filter A→B→C quickly
 *   leaves three `refreshEvents()` calls in flight, each closing over its own
 *   `statusFilter` and each calling `setEvents` on resolve. WHICHEVER RESOLVES
 *   LAST WINS, regardless of which the user selected. If A resolves after C,
 *   the table shows A's rows while the dropdown reads C."
 *
 * The structural absence is verified at the tip: the initial-load effect
 * (page.tsx) establishes the guard convention in this same file — a local flag,
 * checked before each state commit, set in the effect's cleanup — but the
 * `[statusFilter]` effect has NO cleanup at all, so the previous invocation is
 * left in flight rather than cancelled. The control wires `onChange` straight to
 * `setStatusFilter`, so every change re-fires the effect.
 *
 * This file EXECUTES the shipped code — the `[statusFilter]` effect callback,
 * `refreshEvents`, `refreshOpenCount` and `ackEvent` are extracted from the real
 * page.tsx with the repo's own typescript devDep and driven against stubbed
 * React state setters and a stubbed api client. There is no DOM harness: the
 * repo ships no React renderer and no jsdom (the same constraint
 * anomaly-status-filter-error-clear, anomaly-events-error-clear,
 * anomaly-events-pager-rollback, monitor-labels and logo-url-render work
 * within).
 *
 * Unlike the error-clear harness, this one models the REACT EFFECT LIFECYCLE
 * across filter changes: `changeFilter(next)` runs the PREVIOUS effect's
 * cleanup (exactly as React does before re-running an effect whose deps
 * changed) and then rebuilds the page with the new filter, and `runEffect()`
 * captures whatever cleanup the effect returns. Every `listAnomalyEvents`
 * events-page call is a controlled deferred, so the test can resolve two
 * in-flight invocations in a chosen order — the out-of-order interleaving the
 * issue describes — with no wall-clock racing.
 *
 * The guard must live in the EFFECT, not inside the shared `refreshEvents`
 * helper: `runEvaluation` and `ackEvent` both call it via
 * `Promise.all([refreshEvents(), refreshOpenCount()])`, so a guard (or clear)
 * inside the helper would change THEIR semantics — a filter effect's
 * cancellation must never leak into an ack/evaluate refresh. Tests 5 and 6
 * prove that hazard is not introduced: they drive the REAL ackEvent after (and
 * during) a cancelled filter effect and assert its refresh still commits.
 *
 * Assertions are derived from the ISSUE BODY, not from the implementation.
 * Tests 1 and 2 are the bug provers: they FAIL on the unfixed head (the stale
 * invocation wins) and pass once the effect guards its commits. They are
 * satisfied by any guard shape that stops a superseded invocation from
 * committing — a boolean cancellation flag, a generation counter, an abort
 * check — because what the issue asks for is that the LAST-RESOLVING invocation
 * is not necessarily the one shown, and that a stale one never wins.
 *
 *   1. out-of-order ROWS: the earlier (stale) filter invocation resolving LAST
 *      must not overwrite the newer filter's rows (bug prover — fails on base)
 *   2. out-of-order ERROR: a superseded invocation rejecting LAST must not
 *      raise the banner over a newer successful load (bug prover — fails base)
 *   3. a single fresh reload still commits rows, total and the reset offset
 *      (anti-vacuity — a guard that blocks EVERY commit would fail this)
 *   4. a fresh FAILING reload still surfaces its error (anti-swallow)
 *   5. ackEvent's shared refreshEvents still commits AFTER a filter effect was
 *      cancelled (the guard must not live inside the shared helper)
 *   6. ackEvent's shared refreshEvents still commits when the filter changes
 *      MID-FLIGHT (same hazard, harder interleaving)
 *   7. the #394 clear-on-success behaviour is preserved under the guard
 *      (composition — the fix must not regress #394)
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
// it drives really is the one the issue pins. Matched on the CALL, not on an
// empty argument list: this issue's guard reaches the row commits through an
// OPTIONAL staleness predicate (`refreshEvents(() => cancelled)`), so pinning
// `()` would assert on the call's signature rather than on the wiring. The
// relaxed form still fails if the effect stops calling the helper at all.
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
  path.join(os.tmpdir(), "pulsegrid-issue397-")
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
const SEED_ROWS = [{ id: 900 }]; // what is on screen before the first change
const STALE_ROWS = [{ id: 101 }]; // what the EARLIER filter ("open") loads
const STALE_TOTAL = 1;
const FRESH_ROWS = [{ id: 202 }, { id: 203 }]; // what the LATER filter loads
const FRESH_TOTAL = 2;
const ACK_ROWS = [{ id: 303 }]; // what an ack refresh loads
const ACK_TOTAL = 7;
const STALE_FAILURE = "simulated 500 from the superseded filter reload";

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
 * semantics for state updates separated by an await) and a stubbed api client
 * whose EVENTS-PAGE calls are controlled deferreds.
 *
 * The lifecycle models React faithfully:
 *   - `changeFilter(next)` runs the PREVIOUS effect's cleanup (React runs it
 *     before re-running an effect whose deps changed), then rebuilds the page
 *     so `refreshEvents` closes over the new filter — exactly what happens on
 *     a re-render when the user picks a different status.
 *   - `runEffect()` runs the current effect and CAPTURES its returned cleanup
 *     (undefined on the unfixed head, which has no cleanup at all).
 * Every `listAnomalyEvents` call with `limit === 1` is the open-count badge
 * refresh (auto-resolved); every events-page call is pushed to `calls` as a
 * deferred the test resolves/rejects by index, in whatever order it chooses.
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
  const calls = [];
  const control = { openCountTotal: 5 };
  const api = {
    listAnomalyEvents: (params) => {
      if (params.limit === 1) {
        // refreshOpenCount — the badge refresh; resolve it immediately.
        return Promise.resolve({
          items: [],
          total: control.openCountTotal,
          limit: 1,
          offset: 0,
        });
      }
      // An events-page load (filter reload or ack refresh) — controlled.
      return new Promise((resolve, reject) => {
        calls.push({ params, resolve, reject });
      });
    },
    acknowledgeAnomalyEvent: async (id) => ({ id }),
  };
  let current = null;
  let cleanup = null;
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
    calls,
    control,
    changeFilter: (statusFilter) => {
      // React: run the outgoing effect's cleanup before re-running it.
      if (typeof cleanup === "function") cleanup();
      current = build(statusFilter);
    },
    runEffect: () => {
      const result = current.runFilterEffect();
      cleanup = typeof result === "function" ? result : null;
      return result;
    },
    ackEvent: (event) => current.ackEvent(event),
  };
}

// --- 1. Out-of-order ROWS: the stale invocation must not win (bug prover) -----
test("out-of-order filter reloads: the earlier invocation resolving last must not overwrite the newer filter's rows", async () => {
  const h = makeHarness();

  // The user picks "open" — invocation 1 goes in flight (deferred call[0]).
  h.changeFilter("open");
  h.runEffect();

  // Before it resolves, the user picks "acknowledged" — invocation 2 goes in
  // flight (deferred call[1]). React runs invocation 1's cleanup first.
  h.changeFilter("acknowledged");
  h.runEffect();

  // Two genuinely distinct filter invocations were issued…
  assert.equal(h.calls.length, 2, "both filter changes must fire a reload");
  assert.equal(
    h.calls[0].params.status,
    "open",
    "the first invocation must request the first filter"
  );
  assert.equal(
    h.calls[1].params.status,
    "acknowledged",
    "the second invocation must request the second filter"
  );

  // …the NEWER one resolves FIRST…
  h.calls[1].resolve({
    items: FRESH_ROWS,
    total: FRESH_TOTAL,
    limit: PAGE_SIZE,
    offset: 0,
  });
  await settleTwice();
  assert.deepEqual(
    h.state.events,
    FRESH_ROWS,
    "the newer filter's rows commit when it resolves"
  );

  // …and the STALE one resolves LAST (the out-of-order interleaving).
  h.calls[0].resolve({
    items: STALE_ROWS,
    total: STALE_TOTAL,
    limit: PAGE_SIZE,
    offset: 0,
  });
  await settleTwice();

  assert.deepEqual(
    h.state.events,
    FRESH_ROWS,
    `the table must show the rows for the filter the user LAST selected ` +
      `("acknowledged"), but it shows ${JSON.stringify(
        h.state.events
      )} — a superseded invocation resolved last and overwrote them ` +
      `(#397: the table would show "open" rows while the dropdown reads ` +
      `"acknowledged")`
  );
  assert.equal(
    h.state.eventsTotal,
    FRESH_TOTAL,
    "the stale invocation must not roll the total back either"
  );
  assert.equal(
    h.state.eventsOffset,
    0,
    "the stale invocation must not disturb the reset offset"
  );
});

// --- 2. Out-of-order ERROR: a superseded rejection must not raise the banner --
test("out-of-order filter reloads: a superseded invocation rejecting last must not raise the banner over a newer success", async () => {
  const h = makeHarness();

  h.changeFilter("open");
  h.runEffect(); // call[0] in flight
  h.changeFilter("acknowledged");
  h.runEffect(); // call[1] in flight

  // The newer filter SUCCEEDS…
  h.calls[1].resolve({
    items: FRESH_ROWS,
    total: FRESH_TOTAL,
    limit: PAGE_SIZE,
    offset: 0,
  });
  await settleTwice();
  assert.equal(h.state.error, null, "a clean newer load leaves no banner");

  // …and the superseded invocation REJECTS afterwards.
  h.calls[0].reject(new Error(STALE_FAILURE));
  await settleTwice();

  assert.equal(
    h.state.error,
    null,
    `a superseded invocation's rejection must not raise the banner over a ` +
      `newer successful load, but error is ${JSON.stringify(
        h.state.error
      )} — the stale failure would flash for a filter the user already ` +
      `left (#397)`
  );
  assert.deepEqual(
    h.state.events,
    FRESH_ROWS,
    "the newer filter's rows survive the superseded rejection"
  );
});

// --- 3. Anti-vacuity: a single fresh reload still commits ---------------------
test("a single fresh filter reload still commits rows, total and the reset offset", async () => {
  const h = makeHarness();
  h.changeFilter("open");
  h.runEffect();

  assert.equal(h.calls.length, 1);
  assert.deepEqual(
    [h.calls[0].params.status, h.calls[0].params.limit, h.calls[0].params.offset],
    ["open", PAGE_SIZE, 0],
    "the reload must request the filtered first page"
  );

  h.calls[0].resolve({
    items: FRESH_ROWS,
    total: FRESH_TOTAL,
    limit: PAGE_SIZE,
    offset: 0,
  });
  await settleTwice();

  assert.deepEqual(
    h.state.events,
    FRESH_ROWS,
    "a guard that blocked EVERY commit would fail here — the fresh reload " +
      "must still land its rows"
  );
  assert.equal(h.state.eventsTotal, FRESH_TOTAL);
  assert.equal(
    h.state.eventsOffset,
    0,
    "offset must reset on a successful filter reload"
  );
  assert.equal(h.state.error, null, "a clean reload must not set an error");
});

// --- 4. Anti-swallow: a fresh FAILING reload still surfaces its error ---------
test("a fresh failing filter reload still surfaces the error", async () => {
  const h = makeHarness();
  h.changeFilter("acknowledged");
  h.runEffect();

  h.calls[0].reject(new Error(STALE_FAILURE));
  await settleTwice();

  assert.equal(
    h.state.error,
    STALE_FAILURE,
    "a guard must not come at the cost of reporting the CURRENT load's real " +
      "failures"
  );
  assert.deepEqual(
    h.state.events,
    SEED_ROWS,
    "a failed reload must not swap the rows"
  );
});

// --- 5. Hazard: ackEvent's refresh commits AFTER a filter effect was cancelled
test("ackEvent's shared refreshEvents still commits after a filter effect was cancelled", async () => {
  const h = makeHarness();

  // A filter reload goes in flight, then the user changes the filter again —
  // React runs the first effect's cleanup, cancelling that invocation.
  h.changeFilter("open");
  h.runEffect(); // call[0] in flight (will be left pending)
  h.changeFilter(""); // runs invocation 1's cleanup on a guarded head

  // NOW an ack happens. It calls the SHARED refreshEvents via
  // Promise.all([refreshEvents(), refreshOpenCount()]). That refresh is a
  // brand-new call under the current filter — it is NOT stale, and the filter
  // effect's cancellation must not leak into it.
  const ackPromise = h.ackEvent({ id: 7 });
  await settleTwice(); // let the ack handler reach its Promise.all
  // call[0] = the cancelled filter invocation; call[1] = the ack's refresh.
  const ackCall = h.calls.find((c) => c.params.limit !== 1 && c !== h.calls[0]);
  assert.ok(ackCall, "the ack must issue its own events-page refresh");
  ackCall.resolve({
    items: ACK_ROWS,
    total: ACK_TOTAL,
    limit: PAGE_SIZE,
    offset: 0,
  });
  await ackPromise;
  await settleTwice();

  assert.deepEqual(
    h.state.events,
    ACK_ROWS,
    "ackEvent's refresh must commit — a guard placed inside the shared " +
      "refreshEvents helper (keyed off the filter effect's cancellation) " +
      "would silently skip it (#397 hazard, mirrors the #394 Promise.all note)"
  );
  assert.equal(
    h.state.openCount,
    h.control.openCountTotal,
    "the ack's badge refresh must still commit"
  );
  assert.equal(h.state.ackingId, null, "the ack handler's finally must clear ackingId");
});

// --- 6. Hazard: ackEvent's refresh commits when the filter changes MID-FLIGHT -
test("ackEvent's shared refreshEvents still commits when the filter changes mid-flight", async () => {
  const h = makeHarness();

  h.changeFilter("open");
  h.runEffect(); // call[0] in flight

  // The ack starts under "open"…
  const ackPromise = h.ackEvent({ id: 8 });
  await settleTwice(); // ack reaches Promise.all; call[1] = ack's refresh

  // …and the user changes the filter WHILE the ack is in flight. React runs
  // the filter effect's cleanup. The ack's already-running refresh must still
  // commit — it belongs to the ack, not to the filter effect's lifecycle.
  h.changeFilter("");

  const ackCall = h.calls.find((c) => c.params.limit !== 1 && c !== h.calls[0]);
  assert.ok(ackCall, "the ack must issue its own events-page refresh");
  ackCall.resolve({
    items: ACK_ROWS,
    total: ACK_TOTAL,
    limit: PAGE_SIZE,
    offset: 0,
  });
  await ackPromise;
  await settleTwice();

  assert.deepEqual(
    h.state.events,
    ACK_ROWS,
    "a filter change during an ack must not suppress the ack's own refresh " +
      "commit — the guard must be scoped to the filter effect, not the " +
      "shared helper (#397 hazard)"
  );
});

// --- 7. Composition: the #394 clear-on-success behaviour survives ------------
test("a fresh successful filter reload still clears a stale error banner (#394 composition)", async () => {
  const h = makeHarness();

  // A first reload fails and raises the banner…
  h.changeFilter("open");
  h.runEffect();
  h.calls[0].reject(new Error(STALE_FAILURE));
  await settleTwice();
  assert.equal(h.state.error, STALE_FAILURE, "precondition: the banner is up");

  // …then a fresh reload succeeds and must clear it (the #394 behaviour).
  h.changeFilter("acknowledged"); // runs the failed invocation's cleanup
  h.runEffect();
  const freshCall = h.calls[h.calls.length - 1];
  freshCall.resolve({
    items: FRESH_ROWS,
    total: FRESH_TOTAL,
    limit: PAGE_SIZE,
    offset: 0,
  });
  await settleTwice();

  assert.equal(
    h.state.error,
    null,
    "a successful (non-superseded) filter reload must clear the stale " +
      "banner — the #394 fix must compose with the #397 guard, not be " +
      "regressed by it"
  );
  assert.deepEqual(h.state.events, FRESH_ROWS);
});