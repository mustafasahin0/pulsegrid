/**
 * Regression tests for the V18 browser-steps pure helpers
 * (src/lib/browser-steps.ts) — the client-side mirror of the backend's
 * step invariants. Compiled with the repo's typescript devDep, like
 * monitor-labels.test.mjs.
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

const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "pulsegrid-browser-steps-"));
after(() => fs.rmSync(tmpDir, { recursive: true, force: true }));

const compiled = ts.transpileModule(
  fs.readFileSync(path.join(frontendDir, "src", "lib", "browser-steps.ts"), "utf8"),
  {
    fileName: "browser-steps.ts",
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
    },
  }
);
fs.writeFileSync(path.join(tmpDir, "browser-steps.js"), compiled.outputText);
const {
  MAX_BROWSER_STEPS,
  emptyStepForAction,
  validateBrowserSteps,
  moveStep,
  firstGotoUrl,
} = createRequire(import.meta.url)(path.join(tmpDir, "browser-steps.js"));

const gotoStep = {
  action: "goto",
  name: "Load page",
  timeout_ms: 10000,
  url: "https://example.com",
};

test("emptyStepForAction returns blank steps with backend defaults", () => {
  assert.deepEqual(emptyStepForAction("goto"), {
    action: "goto",
    name: "",
    timeout_ms: 10000,
    url: "",
  });
  assert.deepEqual(emptyStepForAction("wait"), {
    action: "wait",
    name: "",
    timeout_ms: 10000,
    selector: null,
    ms: null,
  });
  assert.deepEqual(emptyStepForAction("assert_text"), {
    action: "assert_text",
    name: "",
    timeout_ms: 10000,
    selector: null,
    text: "",
  });
});

test("a valid goto + assert_text sequence validates clean", () => {
  const steps = [
    gotoStep,
    { action: "assert_text", name: "Title", timeout_ms: 5000, selector: null, text: "Example" },
  ];
  assert.deepEqual(validateBrowserSteps(steps, 10000), []);
});

test("empty list and non-goto first step are rejected", () => {
  assert.ok(validateBrowserSteps([], 10000).length > 0);
  const clickFirst = [
    { action: "click", name: "C", timeout_ms: 1000, selector: "#x" },
  ];
  assert.ok(
    validateBrowserSteps(clickFirst, 10000).some((p) => p.includes("first step must be a goto")),
  );
});

test("more than MAX_BROWSER_STEPS steps are rejected", () => {
  assert.equal(MAX_BROWSER_STEPS, 10);
  const steps = [gotoStep];
  for (let i = 0; i < MAX_BROWSER_STEPS; i += 1) {
    steps.push({ action: "wait", name: `W${i}`, timeout_ms: 1000, selector: null, ms: 100 });
  }
  assert.ok(
    validateBrowserSteps(steps, 10000).some((p) => p.includes("At most 10")),
  );
});

test("step timeout above the monitor timeout is rejected", () => {
  const steps = [{ ...gotoStep, timeout_ms: 20000 }];
  assert.ok(
    validateBrowserSteps(steps, 10000).some((p) => p.includes("must not exceed")),
  );
});

test("fill value '***' is rejected as the masked placeholder", () => {
  const steps = [
    gotoStep,
    { action: "fill", name: "Email", timeout_ms: 1000, selector: "#email", value: "***" },
  ];
  assert.ok(
    validateBrowserSteps(steps, 10000).some((p) => p.includes('masked placeholder')),
  );
});

test("wait requires exactly one of selector or ms", () => {
  const neither = [
    gotoStep,
    { action: "wait", name: "W", timeout_ms: 1000, selector: null, ms: null },
  ];
  const both = [
    gotoStep,
    { action: "wait", name: "W", timeout_ms: 1000, selector: "#x", ms: 100 },
  ];
  assert.ok(validateBrowserSteps(neither, 10000).length > 0);
  assert.ok(validateBrowserSteps(both, 10000).length > 0);
  const byMs = [
    gotoStep,
    { action: "wait", name: "W", timeout_ms: 1000, selector: null, ms: 500 },
  ];
  assert.deepEqual(validateBrowserSteps(byMs, 10000), []);
});

test("moveStep reorders without mutating the input", () => {
  const steps = [
    gotoStep,
    { action: "click", name: "C", timeout_ms: 1000, selector: "#a" },
    { action: "wait", name: "W", timeout_ms: 1000, selector: null, ms: 100 },
  ];
  const moved = moveStep(steps, 2, 1);
  assert.deepEqual(
    moved.map((s) => s.action),
    ["goto", "wait", "click"],
  );
  assert.deepEqual(
    steps.map((s) => s.action),
    ["goto", "click", "wait"],
  );
});

test("firstGotoUrl returns the first goto URL or null", () => {
  assert.equal(firstGotoUrl([gotoStep]), "https://example.com");
  assert.equal(
    firstGotoUrl([{ action: "click", name: "C", timeout_ms: 1000, selector: "#a" }]),
    null,
  );
});
