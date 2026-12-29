/**
 * M7 R0/R1 regression guard: manual runbook CRUD is deprecated behind
 * the effective `ai_first_ui` flag (per-org
 * `ai_settings.ai_first_ui` OR the global `AI_FIRST_UI_ENABLED`
 * switch surfaced as `ai_first_ui_global`). When the flag is on, the
 * runbooks page hides the create/edit/delete controls behind an amber
 * deprecation notice linking to the copilot; the read-only list/detail
 * views and the incident attach + run check-off actions stay
 * visible. Backend create/update/delete return 410 (covered by
 * `backend/tests/runbooks_deprecation.rs`). The pure flag helper is
 * executed (transpiled with the repo's typescript devDep); the page
 * wiring is checked at source level.
 *
 * Covered paths:
 *   1. isAiFirstUiEnabled: per-org flag, global flag, neither, null/undefined
 *   2. runbooks page resolves the flag via getAiSettings before
 *      loading rows and fails open
 *   3. runbooks page renders a deprecation notice (copilot pointer)
 *      and gates the New runbook buttons, the per-card edit/delete
 *      controls, and the create/edit modal on it
 *   4. attach and run check-off API methods stay available in both
 *      flag states
 *   5. read-only listing stays for both flag states
 *   6. api.ts runbook methods and types.ts Runbook stay intact
 *   7. nav entry for runbooks is preserved during the deprecation window
 *   8. no dangerouslySetInnerHTML in the deprecation surface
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
const runbooksSrc = read("src/app/dashboard/runbooks/page.tsx");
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

test("runbooks page resolves the flag before loading and fails open", () => {
  assert.match(runbooksSrc, /isAiFirstUiEnabled/);
  assert.match(
    runbooksSrc,
    /isAiFirstUiEnabled\(\s*await api\s*\.\s*getAiSettings\(\)\s*\)/
  );
  assert.match(runbooksSrc, /setDeprecated\(/);
  // The flag is resolved before the runbook list fetch.
  const flagIndex = runbooksSrc.indexOf("isAiFirstUiEnabled(await api.getAiSettings())");
  const listIndex = runbooksSrc.indexOf("api.listRunbooks()");
  assert.ok(flagIndex !== -1 && listIndex !== -1 && flagIndex < listIndex);
  // Fail-open: the settings fetch is wrapped so an error keeps the
  // legacy controls (deprecated stays false).
  assert.match(runbooksSrc, /catch\s*\{[\s\S]*?fails open/s);
});

test("runbooks page renders a deprecation notice and gates write controls", () => {
  assert.match(runbooksSrc, /\{deprecated \? \(/);
  assert.match(runbooksSrc, /Manual runbook writes are deprecated\./);
  assert.match(runbooksSrc, /href="\/dashboard"/);
  assert.match(runbooksSrc, /created through the AI copilot/);
  assert.match(runbooksSrc, /incident attach, and run check-offs remain\s+available/s);
  // Header New runbook button is gated on the deprecated flag.
  assert.match(
    runbooksSrc,
    /\{!deprecated \? \(\s*<button onClick=\{openCreate\}[\s\S]*?New runbook[\s\S]*?<\/button>\s*\) : null\}/
  );
  // Empty-state New runbook button is gated on the deprecated flag.
  assert.match(
    runbooksSrc,
    /\{!deprecated \? \(\s*<button onClick=\{openCreate\} className=\{`\$\{primaryBtnCls\} mt-4`\}[\s\S]*?New runbook[\s\S]*?<\/button>\s*\) : null\}/
  );
  // Per-card edit/delete controls are gated; edit and delete both
  // live inside the gated block.
  assert.match(
    runbooksSrc,
    /\{!deprecated \? \(\s*<div className="flex shrink-0 items-center gap-1\.5">[\s\S]*?onClick=\{\(\) => openEdit\(runbook\)\}[\s\S]*?title="Edit runbook"[\s\S]*?onClick=\{\(\) => void removeRunbook\(runbook\)\}[\s\S]*?title="Delete runbook"[\s\S]*?<\/div>\s*\) : null\}/
  );
  // The create/edit modal is gated on the deprecated flag.
  assert.match(runbooksSrc, /\{showForm && !deprecated \? \(/);
});

test("attach and run check-off API methods stay available in both flag states", () => {
  assert.match(apiSrc, /attachIncidentRunbook:/);
  assert.match(apiSrc, /patchIncidentRunbookRun:/);
  assert.match(apiSrc, /listIncidentRunbooks:/);
});

test("read-only runbook list stays visible in both flag states", () => {
  assert.match(runbooksSrc, /\.listRunbooks\(/);
  assert.match(runbooksSrc, /runbooks\.map\(\(runbook\) =>/);
  assert.doesNotMatch(runbooksSrc, /if \(deprecated\) \{\s*return \(/);
});

test("runbook API methods and types stay intact (R0/R1, not removal)", () => {
  assert.match(apiSrc, /listRunbooks:/);
  assert.match(apiSrc, /createRunbook:/);
  assert.match(apiSrc, /patchRunbook:/);
  assert.match(apiSrc, /deleteRunbook:/);
  assert.match(typesSrc, /export interface Runbook \{/);
});

test("nav entry for runbooks is preserved during the deprecation window", () => {
  assert.match(layoutSrc, /href: "\/dashboard\/runbooks"/);
});

test("deprecation surface introduces no XSS sink", () => {
  assert.doesNotMatch(runbooksSrc, /dangerouslySetInnerHTML/);
});
