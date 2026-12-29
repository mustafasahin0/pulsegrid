/**
 * M7 R0/R1 regression guard: manual monitor writes are deprecated
 * behind the effective `ai_first_ui` flag (per-org
 * `ai_settings.ai_first_ui` OR the global `AI_FIRST_UI_ENABLED`
 * switch surfaced as `ai_first_ui_global`). When the flag is on, the
 * dashboard hides the Add Monitor form, bulk toolbar, and row
 * delete behind an amber deprecation notice linking to the AI agent
 * triage surface; the list/detail/check-now surface stays visible.
 * The standalone action-items page likewise hides only its create
 * path (PR #484 follow-up). Backend session writes return 410 while
 * API-key writes stay live (covered by
 * `backend/tests/monitors_deprecation.rs`). The pure flag helper is
 * executed (transpiled with the repo's typescript devDep); the page
 * wiring is checked at source level.
 *
 * Covered paths:
 *   1. isAiFirstUiEnabled: per-org flag, global flag, neither, null/undefined
 *   2. dashboard resolves the flag via getAiSettings before loading
 *      rows and fails open
 *   3. dashboard renders a deprecation notice and gates the Add
 *      Monitor button, bulk toolbar, row delete, and Add modal
 *   4. list/detail/check-now/history/stats stay visible in both flag states
 *   5. action-items standalone page hides only creation (edit stays)
 *   6. api.ts monitor methods and types.ts Monitor stay intact
 *   7. no dangerouslySetInnerHTML in the deprecation surfaces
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

const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "pulsegrid-ai-first-ui-"));
after(() => fs.rmSync(tmpDir, { recursive: true, force: true }));

const compiled = ts.transpileModule(
  fs.readFileSync(path.join(frontendDir, "src", "lib", "ai-first-ui.ts"), "utf8"),
  {
    fileName: "ai-first-ui.ts",
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
    },
  }
);
fs.writeFileSync(path.join(tmpDir, "ai-first-ui.js"), compiled.outputText);
const { isAiFirstUiEnabled } = createRequire(import.meta.url)(
  path.join(tmpDir, "ai-first-ui.js")
);

const read = (rel) => fs.readFileSync(path.join(frontendDir, rel), "utf8");
const dashboardSrc = read("src/app/dashboard/page.tsx");
const actionItemsSrc = read("src/app/dashboard/action-items/page.tsx");
const apiSrc = read("src/lib/api.ts");
const typesSrc = read("src/lib/types.ts");

test("isAiFirstUiEnabled ORs the per-org and global flags", () => {
  assert.equal(isAiFirstUiEnabled({ ai_first_ui: true, ai_first_ui_global: false }), true);
  assert.equal(isAiFirstUiEnabled({ ai_first_ui: false, ai_first_ui_global: true }), true);
  assert.equal(isAiFirstUiEnabled({ ai_first_ui: true, ai_first_ui_global: true }), true);
  assert.equal(isAiFirstUiEnabled({ ai_first_ui: false, ai_first_ui_global: false }), false);
  assert.equal(isAiFirstUiEnabled(null), false);
  assert.equal(isAiFirstUiEnabled(undefined), false);
});

test("dashboard resolves the flag before loading and fails open", () => {
  assert.match(dashboardSrc, /isAiFirstUiEnabled/);
  assert.match(
    dashboardSrc,
    /isAiFirstUiEnabled\(\s*await api\s*\.\s*getAiSettings\(\)\s*\)/
  );
  assert.match(dashboardSrc, /setDeprecated\(/);
  // The flag is resolved before the monitor list fetch.
  const flagIndex = dashboardSrc.indexOf("isAiFirstUiEnabled(await api.getAiSettings())");
  const listIndex = dashboardSrc.indexOf("api.listMonitors()");
  assert.ok(flagIndex !== -1 && listIndex !== -1 && flagIndex < listIndex);
  // Fail-open: the settings fetch is wrapped so an error keeps the
  // legacy controls (deprecated stays false).
  assert.match(dashboardSrc, /catch\s*\{[\s\S]*?fails open/s);
});

test("dashboard renders a deprecation notice and gates write controls", () => {
  assert.match(dashboardSrc, /\{deprecated \? \(/);
  assert.match(dashboardSrc, /Manual monitor writes are deprecated/);
  assert.match(dashboardSrc, /href="\/dashboard\/agent-triage"/);
  assert.match(dashboardSrc, /copilot\s+command bar/s);
  assert.match(dashboardSrc, /no monitors are deleted by this change/s);
  // Add Monitor button is gated on the deprecated flag.
  assert.match(
    dashboardSrc,
    /\{!deprecated \? \(\s*<button\s+onClick=\{\(\) => setShowAdd\(true\)\}/
  );
  // Bulk action toolbar is gated on the deprecated flag.
  assert.match(dashboardSrc, /\{!deprecated && selected\.size > 0 \? \(/);
  // Row delete button is gated on the deprecated flag.
  assert.match(
    dashboardSrc,
    /\{!deprecated \? \(\s*<button\s+onClick=\{\(\) => void deleteMonitor\(m\)\}/
  );
  // The Add monitor modal is gated on the deprecated flag.
  assert.match(dashboardSrc, /\{showAdd && !deprecated \? \(/);
});

test("list/detail/check-now/history/stats stay visible in both flag states", () => {
  assert.match(dashboardSrc, /\.listMonitors\(/);
  assert.match(dashboardSrc, /\.monitorStats\(/);
  assert.match(dashboardSrc, /\.checkNow\(/);
  assert.match(dashboardSrc, /<MonitorDetail/);
  assert.doesNotMatch(dashboardSrc, /if \(deprecated\) \{\s*return \(/);
});

test("action-items page hides only creation, edits stay available", () => {
  assert.match(actionItemsSrc, /isAiFirstUiEnabled/);
  assert.match(actionItemsSrc, /api\s*\.\s*getAiSettings\(\)/);
  assert.match(actionItemsSrc, /setDeprecated\(isAiFirstUiEnabled\(settings\)\)/);
  assert.match(actionItemsSrc, /fails open/);
  // Create button is gated; the notice explains creation moved to triage.
  assert.match(actionItemsSrc, /\{isWriter && !deprecated \? \(\s*<button onClick=\{openCreate\}/);
  assert.match(actionItemsSrc, /\{isWriter && deprecated \? \(\s*<div/);
  assert.match(actionItemsSrc, /Action items are deprecated for manual creation/);
  // Modal: creation hides while deprecated, editing stays available.
  assert.match(actionItemsSrc, /\{modalOpen && \(!deprecated \|\| editing\) \? \(/);
});

test("monitor API methods and types stay intact (R0/R1, not removal)", () => {
  assert.match(apiSrc, /listMonitors:/);
  assert.match(apiSrc, /createMonitor:/);
  assert.match(apiSrc, /updateMonitor:/);
  assert.match(apiSrc, /deleteMonitor:/);
  assert.match(apiSrc, /bulkMonitors:/);
  assert.match(apiSrc, /checkNow:/);
  assert.match(apiSrc, /monitorStats:/);
  assert.match(typesSrc, /export interface Monitor \{/);
});

test("deprecation surfaces introduce no XSS sink", () => {
  assert.doesNotMatch(dashboardSrc, /dangerouslySetInnerHTML/);
  assert.doesNotMatch(actionItemsSrc, /dangerouslySetInnerHTML/);
});
