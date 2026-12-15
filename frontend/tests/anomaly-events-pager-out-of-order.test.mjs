/**
 * Held-out regression test for issue #406 — the anomalies PAGER path
 * (`loadEventsPage`) must not let a late page fetch overwrite state a newer
 * interaction already committed.
 *
 * The issue body states the defect precisely:
 *
 *   "`loadEventsPage` ... is the last async commit path on the anomalies page
 *   with no staleness guard. ... Changing the status filter does not set
 *   `loading`, so the table and pager stay interactive throughout a filter
 *   reload." ... "Two corroborating measurements: there is no
 *   generation/sequence-counter machinery anywhere in the file ... the pager
 *   buttons are not gated on any in-flight state."
 *
 * Scenario 1 (the issue's timeline): the user is on a page of filter A, clicks
 * Next (a pager fetch goes in flight), changes the filter to B while it is
 * still in flight; the `[statusFilter]` effect reloads page 0 of B and resets
 * the offset; the OLDER A-filter pager response resolves LAST and commits its
 * rows/total/offset over the reload. Result: the dropdown reads B while the
 * table renders A rows, and the pager bounds describe a total that does not
 * describe the rows on screen.
 *
 * Scenario 2: two rapid pager clicks (Next then Prev, or a double-click) issue
 * two fetches with no mutual exclusion; if the first resolves after the
 * second, the page the user asked for LAST is not the page displayed.
 *
 * What this is NOT: the #388 shape is fixed and must not be re-fixed —
 * `setEventsOffset` is committed only after a successful fetch, and this file
 * pins that composition (tests 6 and 7) instead of disturbing it. The three
 * commits stay atomic and in order, with `setError(null)` after them. The
 * #397 `[statusFilter]`-effect guard and the #394 clear-on-success behaviour
 * are likewise untouched (test 8 pins the unpinned adjacent line the issue
 * disclosed and invited a follow-up to cover).
 *
 * This file EXECUTES the shipped code — `loadEventsPage`, the `[statusFilter]`
 * effect callback, `refreshEvents`, `beginPagerRequest`, `changeStatusFilter`,
 * and BOTH pager `onClick` arrows plus the filter select's `onChange` arrow
 * are extracted from the real page.tsx (TypeScript AST, verbatim-substring
 * asserted) and driven against stubbed React state setters and a stubbed api
 * client whose events-page calls are controlled deferreds. There is no DOM
 * harness: the repo ships no React renderer and no jsdom (the same constraint
 * anomaly-status-filter-out-of-order, anomaly-events-pager-rollback and
 * anomaly-events-error-clear work within).
 *
 * DESIGN NOTE — why the invalidation rides on the onChange wrapper
 * (`changeStatusFilter`) rather than inside the `[statusFilter]` effect: the
 * effect callback is extracted and executed AS-IS by the #397 suite against a
 * FIXED dependency-injection list, and that suite's `exactlyOne` anchor
 * forbids a second effect keyed on `[statusFilter]`; a new free variable in
 * the effect body (or a new effect) would break those shipped harnesses with
 * a ReferenceError or an anchor failure. The issue frames the fix direction
 * as "a direction, not a prescription — verify before adopting", and
 * invalidating at the filter-change call site — the only `setStatusFilter`
 * call site in the file — is one tick EARLIER than the effect and covers the
 * same timeline: the counter is bumped before the reload's fetch even starts.
 *
 * The source is read from the checkout rather than from a `git show` blob,
 * which is what every other test in this directory does; each extracted text
 * is asserted to be a verbatim substring of the file, and every extraction
 * anchor is asserted to occur EXACTLY once (the two pager arrows EXACTLY
 * twice, disambiguated by their target-offset expressions), so the test can
 * never measure a reconstruction — or the wrong function — instead of the
 * shipped code.
 *
 * Expected results on the unfixed base (issue body's measurements):
 *   1. wiring/structure pin  — FAILS (no counter, no predicate, no wiring)
 *   2. scenario 1 prover     — FAILS (the stale pager response wins)
 *   3. scenario 2 prover     — FAILS (the older click's page wins)
 *   4. superseded rejection  — FAILS (the stale failure raises the banner)
 *   5-8. anti-vacuity / anti-swallow / optionality / adjacent-gap pins —
 *        pass on BOTH heads by design.
 * On the fixed head all eight pass. The mutation battery (base, fix,
 * cosmetic control, two deliberately-broken variants) is recorded on the PR.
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
const jsxAttrs = [];
(function visit(node) {
  if (ts.isVariableDeclaration(node)) varDecls.push(node);
  if (ts.isFunctionDeclaration(node)) fnDecls.push(node);
  if (ts.isJsxAttribute(node)) jsxAttrs.push(node);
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

const loadEventsPageDecl = exactlyOne(
  fnDecls.filter((d) => d.name && d.name.text === "loadEventsPage"),
  "loadEventsPage function declaration"
);
const refreshEventsDecl = exactlyOne(
  varDecls.filter(
    (d) => ts.isIdentifier(d.name) && d.name.text === "refreshEvents"
  ),
  "refreshEvents declaration"
);
// The effect keyed EXACTLY on [statusFilter] — the initial-load effect is
// keyed on [refresh] and must not be mistaken for it (same anchor as the
// #397 suite; this file must not add a second one — see the design note).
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
// The #406 helpers. On the unfixed base these declarations do NOT exist; this
// file must still LOAD and RUN there so the behavioral provers fail on
// BEHAVIOR (stale commits), not at load time. A stub that throws if ever
// invoked covers the hybrid state where an arrow references a helper that is
// missing — the arrows themselves are extracted verbatim, so on the base they
// reference nothing and the stubs are never called.
const beginPagerRequestDecls = fnDecls.filter(
  (d) => d.name && d.name.text === "beginPagerRequest"
);
const changeStatusFilterDecls = fnDecls.filter(
  (d) => d.name && d.name.text === "changeStatusFilter"
);
assert.ok(
  beginPagerRequestDecls.length <= 1,
  "ambiguous beginPagerRequest declarations — re-pin this test deliberately"
);
assert.ok(
  changeStatusFilterDecls.length <= 1,
  "ambiguous changeStatusFilter declarations — re-pin this test deliberately"
);
const beginPagerRequestFound = beginPagerRequestDecls.length === 1;
const changeStatusFilterFound = changeStatusFilterDecls.length === 1;

/** The text of a JSX attribute's `{…}` initializer expression. */
function attrExprText(attr, what) {
  const init = attr.initializer;
  assert.ok(
    init !== undefined && ts.isJsxExpression(init) && init.expression !== undefined,
    `${what} has no {…} expression initializer — extraction anchor moved`
  );
  return init.expression.getText(sourceFile);
}

// The two pager buttons' onClick arrows — exactly two onClick attributes in
// the file call loadEventsPage; Prev targets `Math.max(0, eventsOffset - …)`,
// Next targets `eventsOffset + ANOMALY_EVENT_PAGE_SIZE`. Regexes tolerate
// reformatting of the multi-line arrow bodies.
const pagerOnClicks = jsxAttrs.filter((a) => {
  return (
    a.name.getText(sourceFile) === "onClick" &&
    /loadEventsPage\(/.test(attrExprText(a, "pager onClick"))
  );
});
assert.equal(
  pagerOnClicks.length,
  2,
  `expected exactly two pager onClick handlers calling loadEventsPage in ` +
    `page.tsx, found ${pagerOnClicks.length} — the extraction anchor moved`
);
const pagerClickTexts = pagerOnClicks.map((a) =>
  attrExprText(a, "pager onClick")
);
const prevClickSrc = exactlyOne(
  pagerClickTexts.filter((t) => /Math\.max\(\s*0\s*,\s*eventsOffset\s*-/.test(t)),
  "Prev pager onClick"
);
const nextClickSrc = exactlyOne(
  pagerClickTexts.filter(
    (t) => /eventsOffset\s*\+\s*ANOMALY_EVENT_PAGE_SIZE/.test(t) && !/Math\.max/.test(t)
  ),
  "Next pager onClick"
);

// The status-filter select's onChange — exactly one onChange attribute in the
// file routes through a *StatusFilter( call (base: setStatusFilter, fixed:
// changeStatusFilter); the eval-panel and rule-modal selects target other
// setters.
const filterOnChange = exactlyOne(
  jsxAttrs.filter(
    (a) =>
      a.name.getText(sourceFile) === "onChange" &&
      /StatusFilter\(/.test(attrExprText(a, "filter onChange"))
  ),
  "status-filter select onChange"
);
const onChangeFilterSrc = attrExprText(filterOnChange, "filter onChange");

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
const effectCallbackSrc = statusFilterEffect.arguments[0].getText(sourceFile);
const loadEventsPageSrc = loadEventsPageDecl.getText(sourceFile);

const STUB_BEGIN_PAGER =
  "function beginPagerRequest() {\n" +
  '  throw new Error("beginPagerRequest declaration not found in page.tsx — ' +
  'the pager must take request ids (issue #406)");\n' +
  "}";
const STUB_CHANGE_STATUS =
  "function changeStatusFilter(_value) {\n" +
  '  throw new Error("changeStatusFilter declaration not found in page.tsx — ' +
  'the filter change must invalidate in-flight pager requests (issue #406)");\n' +
  "}";
const beginPagerRequestSrc = beginPagerRequestFound
  ? beginPagerRequestDecls[0].getText(sourceFile)
  : STUB_BEGIN_PAGER;
const changeStatusFilterSrc = changeStatusFilterFound
  ? changeStatusFilterDecls[0].getText(sourceFile)
  : STUB_CHANGE_STATUS;

// The extracted texts must BE the shipped texts — never a reconstruction.
const extracted = [
  ["refreshEvents", refreshEventsSrc],
  ["[statusFilter] effect callback", effectCallbackSrc],
  ["loadEventsPage", loadEventsPageSrc],
  ["Prev pager onClick", prevClickSrc],
  ["Next pager onClick", nextClickSrc],
  ["status-filter onChange", onChangeFilterSrc],
];
if (beginPagerRequestFound) {
  extracted.push(["beginPagerRequest", beginPagerRequestSrc]);
}
if (changeStatusFilterFound) {
  extracted.push(["changeStatusFilter", changeStatusFilterSrc]);
}
for (const [what, text] of extracted) {
  assert.ok(
    pageSrc.includes(text),
    `the extracted ${what} text is not a verbatim substring of page.tsx`
  );
}
// Sanity: the effect really is the status-filter reload path, the helpers
// really are the loads the issue pins, and the #388 commit shape is intact —
// this file must not pass on a head that regressed #388.
assert.ok(
  /refreshEvents\(/.test(effectCallbackSrc),
  "the [statusFilter] effect no longer calls the refreshEvents helper"
);
assert.ok(
  /listAnomalyEvents/.test(refreshEventsSrc),
  "refreshEvents no longer loads the events page"
);
assert.ok(
  /listAnomalyEvents/.test(loadEventsPageSrc),
  "loadEventsPage no longer loads the events page"
);
assert.ok(
  /setEventsOffset\(/.test(loadEventsPageSrc),
  "loadEventsPage no longer commits the offset — the #388 shape this file " +
    "must not regress"
);

// --- Compile the extracted code into a harness --------------------------------
// The harness injects every free variable the extracted code closes over.
// Built by string concatenation (not a template literal) so the extracted
// text can contain backticks / ${...} without breaking this file. `useCallback`
// is stubbed as the identity function, so the harness runs the shipped
// declarations verbatim. The dependency list is the exact union of the free
// variables of the extracted surface — adding one here that the shipped code
// does not reference would be harmless, but the extracted code must never see
// a variable that is missing (ReferenceError).
const tmpDir = fs.mkdtempSync(
  path.join(os.tmpdir(), "pulsegrid-issue406-")
);
after(() => fs.rmSync(tmpDir, { recursive: true, force: true }));

const harnessSrc =
  "function buildAnomaliesPage(deps) {\n" +
  "  const { api, statusFilter, loading, ANOMALY_EVENT_PAGE_SIZE, useCallback,\n" +
  "          setEvents, setEventsTotal, setEventsOffset, setError, errorMessage,\n" +
  "          eventsReqRef, setStatusFilter, eventsOffset } = deps;\n" +
  "  const refreshEvents = " +
  refreshEventsSrc +
  ";\n" +
  "  const runFilterEffect = " +
  effectCallbackSrc +
  ";\n" +
  loadEventsPageSrc +
  "\n" +
  beginPagerRequestSrc +
  "\n" +
  changeStatusFilterSrc +
  "\n" +
  "  const onClickPrev = " +
  prevClickSrc +
  ";\n" +
  "  const onClickNext = " +
  nextClickSrc +
  ";\n" +
  "  const onChangeFilter = " +
  onChangeFilterSrc +
  ";\n" +
  "  return { runFilterEffect, loadEventsPage, onClickPrev, onClickNext, onChangeFilter };\n" +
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
const SEED_ROWS = [{ id: 900 }]; // what is on screen before the interaction
const OPEN_ROWS = [{ id: 101 }, { id: 102 }]; // what an "open"-filter page loads
const OPEN_TOTAL = 60; // > 2 pages, so the pager renders
const ACK_ROWS = [{ id: 202 }, { id: 203 }]; // what the reload loads
const ACK_TOTAL = 27;
const PAGE1_ROWS = [{ id: 51 }]; // scenario 2: the Prev target (offset 0)
const PAGE_NEXT_ROWS = [{ id: 301 }]; // scenario 2: the Next target (offset 2·PAGE_SIZE)
const PAGER_FAILURE = "simulated 500 from the superseded pager fetch";

/** Drain pending microtasks — every stubbed api promise settles on the queue,
 * so one macrotask turn (two, for safety) runs the whole handler chain to
 * completion without any wall-clock racing. */
const settle = () => new Promise((resolve) => setTimeout(resolve, 0));
const settleTwice = async () => {
  await settle();
  await settle();
};

/**
 * Build the shipped pager surface against one mutable fake-React state cell
 * set (last-write wins, the React semantics for state updates separated by an
 * await), a stubbed api client whose EVERY events-page call is a controlled
 * deferred, and — the crux of this file — ONE `eventsReqRef` cell per harness
 * that PERSISTS across rebuilds, exactly like a real React ref across
 * re-renders. An old build's deferred resolving later runs that build's
 * extracted `loadEventsPage` continuation, which writes the shared state cell
 * and consults its predicate against the shared ref cell: the same wiring the
 * browser runs.
 *
 * The lifecycle models React faithfully:
 *   - `onChangeFilter(e)` runs the SHIPPED select handler, which (on a fixed
 *     head) bumps the request counter and calls `setStatusFilter`; the stub
 *     runs the outgoing effect's cleanup (React runs it before re-running an
 *     effect whose deps changed) and rebuilds the page so the next
 *     `runEffect()` closes over the new filter — the lifecycle the #397
 *     suite models with `changeFilter()`.
 *   - `runEffect()` runs the current effect and CAPTURES its returned cleanup.
 *   - `eventsOffset` is injected per build from the state cell at build time
 *     (what the render that produced the arrow had), and the arrows are the
 *     shipped ones, so the target offsets under test are the shipped math.
 */
function makeHarness({ filter = "", eventsOffset = 0, eventsTotal = OPEN_TOTAL } = {}) {
  const state = {
    events: SEED_ROWS,
    eventsTotal,
    eventsOffset,
    openCount: 0,
    error: null,
  };
  const calls = [];
  // ONE ref cell per harness — persists across rebuilds like a real React ref.
  const eventsReqRef = { current: 0 };
  let appliedFilter = filter;
  const api = {
    listAnomalyEvents: (params) =>
      new Promise((resolve, reject) => {
        calls.push({ params, resolve, reject });
      }),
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
      setError: (v) => {
        state.error = v;
      },
      errorMessage: (e) => String((e && e.message) || e),
      eventsReqRef,
      setStatusFilter: (value) => {
        // React: a setState from the onChange handler schedules the re-render;
        // the outgoing effect's cleanup runs before the next effect invocation.
        // The test drives runEffect() explicitly (as the #397 suite does).
        if (typeof cleanup === "function") cleanup();
        current = build(value);
        appliedFilter = value;
      },
      eventsOffset: state.eventsOffset,
    });
  current = build(filter);
  return {
    state,
    calls,
    eventsReqRef,
    get appliedFilter() {
      return appliedFilter;
    },
    runEffect: () => {
      const result = current.runFilterEffect();
      cleanup = typeof result === "function" ? result : null;
      return result;
    },
    onClickPrev: () => current.onClickPrev(),
    onClickNext: () => current.onClickNext(),
    onChangeFilter: (e) => current.onChangeFilter(e),
    loadEventsPage: (offset, isStale) => current.loadEventsPage(offset, isStale),
  };
}

// --- 1. Wiring / structure pin (fails on the unfixed base) --------------------
test("pager wiring: clicks pass staleness predicates, the filter change invalidates in-flight requests, and the predicate is checked before the commits", () => {
  assert.ok(
    /const eventsReqRef = useRef\(0\)/.test(pageSrc),
    "no monotonic request-counter ref (eventsReqRef) in page.tsx — issue #406"
  );
  assert.ok(
    beginPagerRequestFound,
    "beginPagerRequest declaration not found — both pager clicks must take " +
      "request ids (issue #406)"
  );
  assert.ok(
    changeStatusFilterFound,
    "changeStatusFilter declaration not found — the status-filter change " +
      "must invalidate in-flight pager requests (issue #406 scenario 1)"
  );
  assert.match(
    loadEventsPageSrc,
    /isStale\?: \(\) => boolean/,
    "loadEventsPage must accept the OPTIONAL staleness predicate — optionality " +
      "is load-bearing (#397's mutation battery measured an unconditional " +
      "guard in shared code at 0/12 shipped tests and a never-reset flag at 3/12)"
  );
  const guardIdx = loadEventsPageSrc.indexOf("if (isStale?.()) return;");
  const setEventsIdx = loadEventsPageSrc.indexOf("setEvents(page.items);");
  assert.ok(
    guardIdx >= 0 && setEventsIdx >= 0 && guardIdx < setEventsIdx,
    "loadEventsPage must CHECK its predicate BEFORE the commits — a predicate " +
      "accepted but never consulted (or consulted after setEvents) is the defect"
  );
  assert.ok(
    /beginPagerRequest\(\)/.test(prevClickSrc),
    "the Prev button must pass a staleness predicate to loadEventsPage"
  );
  assert.ok(
    /beginPagerRequest\(\)/.test(nextClickSrc),
    "the Next button must pass a staleness predicate to loadEventsPage"
  );
  assert.ok(
    /changeStatusFilter\(/.test(onChangeFilterSrc),
    "the status select must route through changeStatusFilter so a filter " +
      "change invalidates in-flight pager requests (issue #406 scenario 1)"
  );
});

// --- 2. Scenario 1 prover: pager in flight, filter changes, old resolves last --
test("scenario 1: a pager response that resolves AFTER a filter change must not overwrite the reload's page", async () => {
  const h = makeHarness({
    filter: "open",
    eventsOffset: PAGE_SIZE,
    eventsTotal: OPEN_TOTAL,
  });
  // The user is on page 2 of "open" and clicks Next — call[0] (offset
  // 2·PAGE_SIZE) goes in flight.
  h.onClickNext();
  assert.equal(h.calls.length, 1);
  assert.deepEqual(
    [h.calls[0].params.status, h.calls[0].params.limit, h.calls[0].params.offset],
    ["open", PAGE_SIZE, 2 * PAGE_SIZE],
    "the pager click must request the next page of the current filter"
  );
  // Still in flight, the user changes the filter to "acknowledged" through
  // the SHIPPED select handler; the [statusFilter] effect reloads page 0.
  h.onChangeFilter({ target: { value: "acknowledged" } });
  h.runEffect();
  assert.equal(h.calls.length, 2, "the filter change must fire the reload");
  assert.deepEqual(
    [h.calls[1].params.status, h.calls[1].params.offset],
    ["acknowledged", 0],
    "the reload must request page 0 of the new filter"
  );
  // The NEWER reload resolves first and commits.
  h.calls[1].resolve({
    items: ACK_ROWS,
    total: ACK_TOTAL,
    limit: PAGE_SIZE,
    offset: 0,
  });
  await settleTwice();
  assert.deepEqual(h.state.events, ACK_ROWS, "precondition: the reload's rows committed");
  assert.equal(h.state.eventsOffset, 0, "precondition: the reload reset the offset");
  // The OLDER pager response resolves LAST — the out-of-order interleaving.
  h.calls[0].resolve({
    items: OPEN_ROWS,
    total: OPEN_TOTAL,
    limit: PAGE_SIZE,
    offset: 2 * PAGE_SIZE,
  });
  await settleTwice();
  assert.equal(
    h.appliedFilter,
    "acknowledged",
    "the dropdown reads the filter the user last picked"
  );
  assert.deepEqual(
    h.state.events,
    ACK_ROWS,
    `the table must show the rows for the user's LAST interaction, but it ` +
      `shows ${JSON.stringify(
        h.state.events
      )} — a superseded pager response resolved last and overwrote the ` +
      `filter reload's page (issue #406 scenario 1: the dropdown reads ` +
      `"acknowledged" while the table renders "open" rows)`
  );
  assert.equal(
    h.state.eventsTotal,
    ACK_TOTAL,
    "the pager bounds must describe the rows on screen — the stale total " +
      "must not roll in"
  );
  assert.equal(
    h.state.eventsOffset,
    0,
    "the stale pager response must not move the offset back to its page"
  );
});

// --- 3. Scenario 2 prover: pager vs pager, the LAST click must win -------------
test("scenario 2: pager vs pager — the page the user asked for LAST must be the page displayed", async () => {
  const h = makeHarness({
    filter: "",
    eventsOffset: PAGE_SIZE,
    eventsTotal: OPEN_TOTAL,
  });
  // Two rapid clicks — Next (→ 2·PAGE_SIZE) then Prev (→ 0). No commit happens
  // between them (both fetches are in flight), so both handlers read the same
  // eventsOffset: exactly the rapid-click / double-click interleaving.
  h.onClickNext();
  h.onClickPrev();
  assert.equal(h.calls.length, 2, "both clicks must issue a fetch");
  assert.deepEqual(
    [h.calls[0].params.offset, h.calls[1].params.offset],
    [2 * PAGE_SIZE, 0],
    "Next must target the next page and Prev the previous one"
  );
  // The LAST click's response (Prev → page 1) resolves FIRST and commits…
  h.calls[1].resolve({
    items: PAGE1_ROWS,
    total: OPEN_TOTAL,
    limit: PAGE_SIZE,
    offset: 0,
  });
  await settleTwice();
  assert.deepEqual(
    h.state.events,
    PAGE1_ROWS,
    "precondition: the last click's page committed"
  );
  // …and the FIRST click's older response resolves LAST.
  h.calls[0].resolve({
    items: PAGE_NEXT_ROWS,
    total: OPEN_TOTAL,
    limit: PAGE_SIZE,
    offset: 2 * PAGE_SIZE,
  });
  await settleTwice();
  assert.deepEqual(
    h.state.events,
    PAGE1_ROWS,
    `the displayed page is chosen by network timing, not click order: ` +
      `${JSON.stringify(
        h.state.events
      )} — the older click's response resolved last and overwrote the page ` +
      `the user asked for last (issue #406 scenario 2)`
  );
  assert.equal(
    h.state.eventsOffset,
    0,
    "the offset must describe the page the user asked for last"
  );
});

// --- 4. A superseded REJECTION must not raise the banner over a newer success --
test("a superseded failing pager fetch must not raise the banner over the reload's success", async () => {
  const h = makeHarness({
    filter: "open",
    eventsOffset: 0,
    eventsTotal: OPEN_TOTAL,
  });
  h.onClickNext(); // call[0] in flight (offset PAGE_SIZE)
  h.onChangeFilter({ target: { value: "acknowledged" } });
  h.runEffect(); // call[1] — the reload under the new filter
  // The newer reload SUCCEEDS and leaves no banner…
  h.calls[1].resolve({
    items: ACK_ROWS,
    total: ACK_TOTAL,
    limit: PAGE_SIZE,
    offset: 0,
  });
  await settleTwice();
  assert.equal(h.state.error, null, "precondition: a clean newer load leaves no banner");
  // …and the superseded pager fetch REJECTS afterwards.
  h.calls[0].reject(new Error(PAGER_FAILURE));
  await settleTwice();
  assert.equal(
    h.state.error,
    null,
    `a superseded fetch's rejection must not raise the banner over a newer ` +
      `successful load, but error is ${JSON.stringify(
        h.state.error
      )} — the stale failure would flash next to data that loaded fine ` +
      `(issue #406; same convention as #397's effect guards and #394)`
  );
  assert.deepEqual(
    h.state.events,
    ACK_ROWS,
    "the newer rows survive the superseded rejection"
  );
});

// --- 5. Anti-vacuity: a single fresh pager click still commits ----------------
test("a single fresh pager click still commits rows, total and the advanced offset", async () => {
  const h = makeHarness({
    filter: "open",
    eventsOffset: 0,
    eventsTotal: OPEN_TOTAL,
  });
  h.onClickNext();
  assert.equal(h.calls.length, 1);
  assert.deepEqual(
    [h.calls[0].params.status, h.calls[0].params.limit, h.calls[0].params.offset],
    ["open", PAGE_SIZE, PAGE_SIZE],
    "the pager click must request the next page of the current filter"
  );
  h.calls[0].resolve({
    items: OPEN_ROWS,
    total: OPEN_TOTAL,
    limit: PAGE_SIZE,
    offset: PAGE_SIZE,
  });
  await settleTwice();
  assert.deepEqual(
    h.state.events,
    OPEN_ROWS,
    "a guard that blocked EVERY pager commit would fail here — the fresh " +
      "click must still land its rows"
  );
  assert.equal(h.state.eventsTotal, OPEN_TOTAL);
  assert.equal(
    h.state.eventsOffset,
    PAGE_SIZE,
    "the offset advances only with the committed page (#388 shape preserved)"
  );
  assert.equal(h.state.error, null, "a clean page load must not set an error");
});

// --- 6. Anti-swallow + #388 composition: a fresh FAILURE still surfaces --------
test("a fresh failing pager fetch still surfaces its error and leaves the offset (#388 composition)", async () => {
  const h = makeHarness({
    filter: "open",
    eventsOffset: 0,
    eventsTotal: OPEN_TOTAL,
  });
  h.onClickNext();
  h.calls[0].reject(new Error(PAGER_FAILURE));
  await settleTwice();
  assert.equal(
    h.state.error,
    PAGER_FAILURE,
    "the guard must not come at the cost of reporting the CURRENT fetch's " +
      "real failures"
  );
  assert.deepEqual(h.state.events, SEED_ROWS, "a failed fetch must not swap the rows");
  assert.equal(
    h.state.eventsOffset,
    0,
    "#388: a rejected fetch leaves the pager describing the page still " +
      "shown — the fix must not regress that shape"
  );
});

// --- 7. Optionality pin: a no-predicate call commits unconditionally ----------
test("loadEventsPage stays optional-predicate compatible: a no-predicate call commits unconditionally", async () => {
  // The #388/#391 suites drive loadEventsPage with ONE argument; #397's
  // mutation battery proved optionality is load-bearing for shared code. Pin
  // that a call with no predicate behaves exactly as it did before the guard
  // existed — making the predicate effectively required (or the guard
  // unconditional in a way that skips no-arg calls) would silently break
  // those harness-style callers and any future one.
  const h = makeHarness({
    filter: "open",
    eventsOffset: 0,
    eventsTotal: OPEN_TOTAL,
  });
  const pending = h.loadEventsPage(PAGE_SIZE);
  assert.equal(h.calls.length, 1);
  assert.equal(h.calls[0].params.offset, PAGE_SIZE);
  h.calls[0].resolve({
    items: OPEN_ROWS,
    total: OPEN_TOTAL,
    limit: PAGE_SIZE,
    offset: PAGE_SIZE,
  });
  await pending;
  await settleTwice();
  assert.deepEqual(
    h.state.events,
    OPEN_ROWS,
    "a no-predicate call must commit — the guard must be OPTIONAL"
  );
  assert.equal(h.state.eventsOffset, PAGE_SIZE);
  assert.equal(h.state.error, null);
});

// --- 8. Adjacent-gap pin: a superseded reload's late SUCCESS must not clear a
//       newer error banner. Issue #406 disclosed the `if (!cancelled)
//       setError(null);` line in the [statusFilter] effect's .then arm as
//       unpinned by every shipped suite and invited this file to cover it. ---
test("a superseded reload's late success must not clear a newer error banner (#397's unpinned guard — issue #406's disclosed adjacent gap)", async () => {
  const h = makeHarness({
    filter: "open",
    eventsOffset: 0,
    eventsTotal: OPEN_TOTAL,
  });
  h.runEffect(); // call[0] — reload under "open"
  h.onChangeFilter({ target: { value: "acknowledged" } }); // runs call[0]'s effect cleanup
  h.runEffect(); // call[1] — reload under "acknowledged"
  assert.equal(h.calls.length, 2);
  // The NEWER reload FAILS and raises the banner…
  h.calls[1].reject(new Error(PAGER_FAILURE));
  await settleTwice();
  assert.equal(h.state.error, PAGER_FAILURE, "precondition: the newer failure raised the banner");
  // …and the SUPERSEDED reload's success resolves afterwards. Its effect
  // invocation was cancelled, so neither its rows nor its banner clear may
  // land: the rows are stopped by #397's `isStale` guard inside refreshEvents,
  // and the banner clear is stopped by the `if (!cancelled) setError(null);`
  // guard on the .then arm — the line this test pins.
  h.calls[0].resolve({
    items: OPEN_ROWS,
    total: OPEN_TOTAL,
    limit: PAGE_SIZE,
    offset: 0,
  });
  await settleTwice();
  assert.equal(
    h.state.error,
    PAGER_FAILURE,
    "a superseded invocation's late success must not clear the banner a " +
      "newer failure raised — deleting the `if (!cancelled)` guard on the " +
      ".then arm would leave every shipped suite green; this test pins it " +
      "(issue #406's disclosed adjacent gap)"
  );
  assert.deepEqual(
    h.state.events,
    SEED_ROWS,
    "the superseded reload's rows must not commit either"
  );
});