/**
 * M7 R0 regression guard: incident role assign/remove controls are
 * hidden behind the effective `ai_first_ui` flag (per-org
 * `ai_settings.ai_first_ui` OR the global `AI_FIRST_UI_ENABLED`
 * switch surfaced as `ai_first_ui_global`). The pure flag helper is
 * executed (transpiled with the repo's typescript devDep); the
 * incidents-page wiring is checked at source level.
 *
 * Covered paths:
 *   1. isAiFirstUiEnabled: per-org flag, global flag, neither, null/undefined
 *   2. incidents page fetches getAiSettings and fails open on error
 *   3. when deprecated, the Assign button, remove buttons, and assign
 *      modal are gated off, a deprecation notice (AI Incident
 *      Commander pointer) renders, and the read-only role list stays
 *   4. no dangerouslySetInnerHTML in the deprecation surface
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
const pageSrc = read("src/app/dashboard/incidents/page.tsx");

test("isAiFirstUiEnabled ORs the per-org and global flags", () => {
  assert.equal(isAiFirstUiEnabled({ ai_first_ui: true, ai_first_ui_global: false }), true);
  assert.equal(isAiFirstUiEnabled({ ai_first_ui: false, ai_first_ui_global: true }), true);
  assert.equal(isAiFirstUiEnabled({ ai_first_ui: true, ai_first_ui_global: true }), true);
  assert.equal(isAiFirstUiEnabled({ ai_first_ui: false, ai_first_ui_global: false }), false);
  assert.equal(isAiFirstUiEnabled(null), false);
  assert.equal(isAiFirstUiEnabled(undefined), false);
});

test("incidents page resolves the flag via getAiSettings and fails open", () => {
  assert.match(pageSrc, /isAiFirstUiEnabled/);
  assert.match(pageSrc, /api\s*\.\s*getAiSettings\(\)/);
  assert.match(pageSrc, /isAiFirstUiEnabled\(settings\)/);
  assert.match(pageSrc, /setRolesDeprecated\(true\)/);
  // The flag fetch must not block the read-only role list: the list
  // effect still calls listIncidentRoles unconditionally.
  assert.match(pageSrc, /\.listIncidentRoles\(selectedId\)/);
});

test("role mutation controls are hidden when deprecated, reads stay", () => {
  assert.match(pageSrc, /isWriter && !rolesDeprecated/);
  assert.match(pageSrc, /showRoleModal && selected && !rolesDeprecated/);
  assert.match(pageSrc, /rolesDeprecated \? \(/);
  assert.match(pageSrc, /Incident roles are deprecated/);
  assert.match(pageSrc, /AI Incident Commander/);
  assert.match(pageSrc, /href="\/dashboard\/agent-triage"/);
  // Handlers guard against a deprecated page even if invoked.
  assert.match(pageSrc, /if \(rolesDeprecated\) return;/);
  assert.match(pageSrc, /if \(rolesDeprecated \|\| !selected/);
});

test("deprecation surface introduces no XSS sink", () => {
  assert.doesNotMatch(pageSrc, /dangerouslySetInnerHTML/);
});
