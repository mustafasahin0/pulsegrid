/**
 * M7 R0/R1 regression guard: the workflows builder is deprecated
 * behind the effective `ai_first_ui` flag (per-org
 * `ai_settings.ai_first_ui` OR the global `AI_FIRST_UI_ENABLED`
 * switch surfaced as `ai_first_ui_global`). When the flag is on, the
 * workflows page hides create/edit/delete/run-now controls behind a
 * deprecation notice linking to the M6 AI config surface; the
 * read-only workflow + run-history listing stays visible. Backend
 * writes return 410 (covered by
 * `backend/tests/workflows_deprecation.rs`). The pure flag helper is
 * executed (transpiled with the repo's typescript devDep); the page
 * wiring is checked at source level.
 *
 * Covered paths:
 *   1. isAiFirstUiEnabled: per-org flag, global flag, neither, null/undefined
 *   2. workflows page resolves the flag via getAiSettings before
 *      loading rows and fails open
 *   3. workflows page renders a deprecation notice (AI config pointer)
 *      and gates the New workflow / Run now / Edit / Pause-Resume /
 *      Delete controls and the builder modal on it
 *   4. read-only listing (listWorkflows + listWorkflowRuns) stays for
 *      both flag states
 *   5. api.ts workflow methods and types.ts SyntheticWorkflow /
 *      SyntheticRun stay intact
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
const workflowsSrc = read("src/app/dashboard/workflows/page.tsx");
const apiSrc = read("src/lib/api.ts");
const typesSrc = read("src/lib/types.ts");
const layoutSrc = read("src/app/dashboard/layout.tsx");

test("isAiFirstUiEnabled ORs the per-org and global flags", () => {
  assert.equal(isAiFirstUiEnabled({ ai_first_ui: true, ai_first_ui_global: false }), true);
  assert.equal(isAiFirstUiEnabled({ ai_first_ui: false, ai_first_ui_global: true }), true);
  assert.equal(isAiFirstUiEnabled({ ai_first_ui: true, ai_first_ui_global: true }), true);
  assert.equal(isAiFirstUiEnabled({ ai_first_ui: false, ai_first_ui_global: false }), false);
  assert.equal(isAiFirstUiEnabled(null), false);
  assert.equal(isAiFirstUiEnabled(undefined), false);
});

test("workflows page resolves the flag before loading and fails open", () => {
  assert.match(workflowsSrc, /isAiFirstUiEnabled/);
  assert.match(
    workflowsSrc,
    /isAiFirstUiEnabled\(\s*await api\s*\.\s*getAiSettings\(\)\s*\)/
  );
  assert.match(workflowsSrc, /setDeprecated\(/);
  // The flag is resolved before the workflow list fetch.
  const flagIndex = workflowsSrc.indexOf("isAiFirstUiEnabled(await api.getAiSettings())");
  const listIndex = workflowsSrc.indexOf("await api.listWorkflows()");
  assert.ok(flagIndex !== -1 && listIndex !== -1 && flagIndex < listIndex);
  // Fail-open: the settings fetch is wrapped so an error keeps the
  // legacy controls (deprecated stays false).
  assert.match(workflowsSrc, /catch\s*\{[\s\S]*?fails open/s);
});

test("workflows page renders a deprecation notice and gates write controls", () => {
  assert.match(workflowsSrc, /\{deprecated \? \(/);
  assert.match(workflowsSrc, /Workflows are deprecated and read-only/);
  assert.match(workflowsSrc, /href="\/dashboard\/config"/);
  assert.match(workflowsSrc, /keep running on\s+schedule until the API is removed/s);
  // Header New workflow button is gated on the deprecated flag, and only
  // renders after the initial load (flag resolution) completes, so the
  // create control never flashes for deprecated orgs.
  assert.match(
    workflowsSrc,
    /\{!loading && !deprecated \? \(\s*<button onClick=\{openCreate\}/
  );
  // Per-row Run now is gated; run history stays ungated.
  assert.match(
    workflowsSrc,
    /\{deprecated \? null : \(\s*<button[\s\S]*?runNow\(wf\)[\s\S]*?Run now[\s\S]*?<\/button>\s*\)\}/s
  );
  assert.match(workflowsSrc, /onClick=\{\(\) => void openHistory\(wf\)\}/);
  // Per-row Edit / Pause-Resume / Delete block is gated.
  assert.match(
    workflowsSrc,
    /\{deprecated \? null : \(\s*(?:<>\s*)?<button[\s\S]*?openEdit\(wf\)[\s\S]*?toggleActive\(wf\)[\s\S]*?deleteWorkflow\(wf\)[\s\S]*?<\/button>\s*(?:<\/>\s*)?\)\}/s
  );
  // The builder modal is gated on the deprecated flag.
  assert.match(workflowsSrc, /\{builderOpen && !deprecated \? \(/);
});

test("read-only workflow + run-history listing stays visible in both flag states", () => {
  assert.match(workflowsSrc, /\.listWorkflows\(\)/);
  assert.match(workflowsSrc, /\.listWorkflowRuns\(/);
  assert.match(workflowsSrc, /workflows\.map\(\(wf\) =>/);
  assert.doesNotMatch(workflowsSrc, /if \(deprecated\) \{\s*return \(/);
});

test("workflow API methods and types stay intact (R0/R1, not removal)", () => {
  assert.match(apiSrc, /listWorkflows:\s*\(\)/);
  assert.match(apiSrc, /createWorkflow:/);
  assert.match(apiSrc, /patchWorkflow:/);
  assert.match(apiSrc, /deleteWorkflow:/);
  assert.match(apiSrc, /runWorkflow:/);
  assert.match(apiSrc, /listWorkflowRuns:/);
  assert.match(typesSrc, /export interface SyntheticWorkflow/);
  assert.match(typesSrc, /export interface SyntheticRun/);
});

test("nav entry for workflows is preserved during the deprecation window", () => {
  assert.match(layoutSrc, /href: "\/dashboard\/workflows"/);
});

test("deprecation surface introduces no XSS sink", () => {
  assert.doesNotMatch(workflowsSrc, /dangerouslySetInnerHTML/);
});
