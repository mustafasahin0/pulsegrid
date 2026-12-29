/**
 * R0/R1 regression guard: manual maintenance-window create/cancel are
 * deprecated behind the effective `ai_first_ui` flag (per-org
 * `ai_settings.ai_first_ui` OR the global `AI_FIRST_UI_ENABLED` switch
 * surfaced as `ai_first_ui_global`). When the flag is on, the
 * maintenance dashboard hides the Schedule window button, create
 * modal, and row cancel behind an amber deprecation notice linking
 * to the copilot; the list, occurrence preview, notices, and calendar
 * stay visible. Backend session writes return 410 while API-key
 * writes stay live (covered by `backend/tests/maintenance_deprecation.rs`).
 * The pure flag helper is executed (transpiled with the repo's
 * typescript devDep); the page wiring is checked at source level.
 *
 * Covered paths:
 *   1. isAiFirstUiEnabled: per-org flag, global flag, neither, null/undefined
 *   2. maintenance page resolves the flag via getAiSettings and fails open
 *   3. page renders a deprecation notice and gates the Schedule button,
 *      create modal, and row cancel on it
 *   4. list / occurrences / notices / calendar stay visible in both flag states
 *   5. api.ts maintenance methods and types.ts maintenance interfaces stay intact
 *   6. no dangerouslySetInnerHTML in the deprecation surface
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
const pageSrc = read("src/app/dashboard/maintenance/page.tsx");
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

test("maintenance page resolves the flag via getAiSettings and fails open", () => {
  assert.match(pageSrc, /isAiFirstUiEnabled/);
  assert.match(pageSrc, /api\s*\.\s*getAiSettings\(\)/);
  assert.match(pageSrc, /setDeprecated\(isAiFirstUiEnabled\(settings\)\)/);
  // Fail-open: a settings fetch error keeps the legacy forms.
  assert.match(pageSrc, /\.catch\s*\(\(\)\s*=>\s*\{[\s\S]*?fails open/s);
});

test("maintenance page renders a deprecation notice and gates write controls", () => {
  assert.match(pageSrc, /\{deprecated \? \(/);
  assert.match(pageSrc, /Manual maintenance-window writes are deprecated/);
  assert.match(pageSrc, /href="\/dashboard"/);
  assert.match(pageSrc, /Ask the copilot/);
  assert.match(pageSrc, /no windows are deleted by this change/s);
  // Schedule window button is gated on the deprecated flag.
  assert.match(
    pageSrc,
    /\{!deprecated \? \(\s*<button onClick=\{\(\) => setShowCreate\(true\)\}/
  );
  // Row cancel button is gated on the deprecated flag.
  assert.match(pageSrc, /\{status !== "past" && !deprecated \? \(/);
  assert.match(pageSrc, /void cancelWindow\(w\)/);
  // The create modal is gated on the deprecated flag.
  assert.match(pageSrc, /\{showCreate && !deprecated \? \(/);
});

test("list, occurrences, notices, and calendar stay visible in both flag states", () => {
  assert.match(pageSrc, /\.listMaintenanceWindows\(\)/);
  assert.match(pageSrc, /\.listMaintenanceOccurrences\(/);
  assert.match(pageSrc, /\.listMaintenanceNotices\(/);
  assert.match(pageSrc, /\.getMaintenanceCalendar\(/);
  assert.doesNotMatch(pageSrc, /if \(deprecated\) \{\s*return \(/);
});

test("maintenance API methods and types stay intact (R0/R1, not removal)", () => {
  assert.match(apiSrc, /listMaintenanceWindows:/);
  assert.match(apiSrc, /createMaintenanceWindow:/);
  assert.match(apiSrc, /deleteMaintenanceWindow:/);
  assert.match(apiSrc, /getMaintenanceCalendar:/);
  assert.match(typesSrc, /export interface MaintenanceWindow \{/);
  assert.match(typesSrc, /export interface MaintenanceCalendarEvent \{/);
  assert.match(typesSrc, /export interface MaintenanceNotice \{/);
  assert.match(typesSrc, /export interface MaintenanceOccurrence \{/);
});

test("deprecation surface introduces no XSS sink", () => {
  assert.doesNotMatch(pageSrc, /dangerouslySetInnerHTML/);
});
