/**
 * M7 R0/R1 regression guard: scheduled reports are deprecated behind
 * the effective `ai_first_ui` flag (per-org `ai_settings.ai_first_ui`
 * OR the global `AI_FIRST_UI_ENABLED` switch surfaced as
 * `ai_first_ui_global`). When the flag is on, the reports page hides
 * create/edit/delete/run controls behind a deprecation notice linking
 * to the AI briefings surface; the read-only schedule + run-history
 * listing stays visible. Backend writes return 410 (covered by
 * `backend/tests/scheduled_reports_deprecation.rs`). The pure flag
 * helper is executed (transpiled with the repo's typescript
 * devDep); the page wiring is checked at source level.
 *
 * Covered paths:
 *   1. isAiFirstUiEnabled: per-org flag, global flag, neither, null/undefined
 *   2. reports page resolves the flag via getAiSettings and fails open
 *   3. reports page renders a deprecation notice (AI briefings pointer)
 *      and gates the New report / run / edit / pause / delete controls
 *      and the create/edit modal on it
 *   4. read-only listing (listScheduledReports + listReportRuns) stays
 *      for both flag states, as does the M5 AI briefings section
 *   5. api.ts scheduled-report methods and types.ts ScheduledReport /
 *      ReportRun stay intact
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
const reportsSrc = read("src/app/dashboard/reports/page.tsx");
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

test("reports page resolves the flag and fails open", () => {
  assert.match(reportsSrc, /isAiFirstUiEnabled/);
  assert.match(reportsSrc, /api\s*\.\s*getAiSettings\(\)/);
  assert.match(reportsSrc, /isAiFirstUiEnabled\(settings\)/);
  assert.match(reportsSrc, /setDeprecated\(/);
  // Fail-open: the settings fetch is wrapped so an error keeps the
  // legacy controls (deprecated stays false).
  assert.match(reportsSrc, /catch\s*\{[\s\S]*?fails open/s);
});

test("reports page renders a deprecation notice and gates write controls", () => {
  assert.match(reportsSrc, /\{deprecated \? \(/);
  assert.match(reportsSrc, /Scheduled reports are deprecated and read-only/);
  assert.match(reportsSrc, /AI\s+briefings/);
  assert.match(reportsSrc, /href="\/dashboard\/reports#ai-briefings"/);
  assert.match(reportsSrc, /keep\s+firing until the API is removed/);
  // Header New report button is gated on the deprecated flag.
  assert.match(reportsSrc, /isWriter && !loading && !deprecated \? \(\s*<button onClick=\{openCreate\}/);
  // Empty-state New report button is gated too.
  assert.match(reportsSrc, /isWriter && !deprecated \? \(\s*<button onClick=\{openCreate\}/);
  // Per-report Run now / Edit / Pause-Resume / Delete block is gated.
  assert.match(
    reportsSrc,
    /isWriter && !deprecated \? \(\s*<>[\s\S]*?runNow\(report\)[\s\S]*?openEdit\(report\)[\s\S]*?toggleActive\(report\)[\s\S]*?deleteReport\(report\)/
  );
  // The create/edit modal is gated on the deprecated flag.
  assert.match(reportsSrc, /\{reportModal && !deprecated \? \(/);
  // The read-only Runs button stays ungated.
  assert.match(reportsSrc, /onClick=\{\(\) => void toggleRuns\(report\)\}/);
});

test("read-only schedule + run-history listing stays visible in both flag states", () => {
  assert.match(reportsSrc, /\.listScheduledReports\(\)/);
  assert.match(reportsSrc, /\.listReportRuns\(/);
  assert.match(reportsSrc, /reports\.map\(\(report\) =>/);
  assert.doesNotMatch(reportsSrc, /if \(deprecated\) \{\s*return \(/);
});

test("M5 AI briefings section stays intact with its anchor id", () => {
  assert.match(reportsSrc, /<section id="ai-briefings"/);
  assert.match(reportsSrc, /AI briefings/);
  assert.match(reportsSrc, /\.listBriefings\(\)/);
  assert.match(reportsSrc, /\.createBriefing\(/);
  assert.match(reportsSrc, /\.generateBriefing\(/);
});

test("scheduled-report API methods and types stay intact (R0/R1, not removal)", () => {
  assert.match(apiSrc, /listScheduledReports:\s*\(\)/);
  assert.match(apiSrc, /createScheduledReport:/);
  assert.match(apiSrc, /patchScheduledReport:/);
  assert.match(apiSrc, /deleteScheduledReport:/);
  assert.match(apiSrc, /runScheduledReport:/);
  assert.match(apiSrc, /listReportRuns:/);
  assert.match(typesSrc, /export interface ScheduledReport/);
  assert.match(typesSrc, /export interface ReportRun/);
});

test("deprecation surface introduces no XSS sink", () => {
  assert.doesNotMatch(reportsSrc, /dangerouslySetInnerHTML/);
});
