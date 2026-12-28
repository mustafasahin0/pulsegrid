/**
 * M7 R0 regression guard: incident templates are hidden behind the
 * effective `ai_first_ui` flag (per-org `ai_settings.ai_first_ui` OR
 * the global `AI_FIRST_UI_ENABLED` switch surfaced as
 * `ai_first_ui_global`). The pure flag helper is executed (transpiled
 * with the repo's typescript devDep, like agent-commander.test.mjs);
 * the layout/page wiring is checked at source level.
 *
 * Covered paths:
 *   1. isAiFirstUiEnabled: per-org flag, global flag, neither, null/undefined
 *   2. layout fetches getAiSettings and filters the Templates nav entry
 *      only when the flag is on
 *   3. templates page resolves the flag before fetching CRUD data and
 *      renders a deprecation notice (AI Incident Commander pointer,
 *      incidents link) instead of the CRUD UI when on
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
const layoutSrc = read("src/app/dashboard/layout.tsx");
const pageSrc = read("src/app/dashboard/templates/page.tsx");

test("isAiFirstUiEnabled ORs the per-org and global flags", () => {
  assert.equal(isAiFirstUiEnabled({ ai_first_ui: true, ai_first_ui_global: false }), true);
  assert.equal(isAiFirstUiEnabled({ ai_first_ui: false, ai_first_ui_global: true }), true);
  assert.equal(isAiFirstUiEnabled({ ai_first_ui: true, ai_first_ui_global: true }), true);
  assert.equal(isAiFirstUiEnabled({ ai_first_ui: false, ai_first_ui_global: false }), false);
  assert.equal(isAiFirstUiEnabled(null), false);
  assert.equal(isAiFirstUiEnabled(undefined), false);
});

test("layout hides the Templates nav entry only when ai_first_ui is on", () => {
  assert.match(layoutSrc, /isAiFirstUiEnabled/);
  assert.match(layoutSrc, /api\s*\.\s*getAiSettings\(\)/);
  assert.match(
    layoutSrc,
    /NAV\.filter\(\s*\(item\) => !\(aiFirstUi && item\.href === "\/dashboard\/templates"\)/
  );
});

test("templates page gates CRUD on the flag and renders a deprecation notice", () => {
  assert.match(pageSrc, /api\s*\.\s*getAiSettings\(\)/);
  assert.match(pageSrc, /isAiFirstUiEnabled\(settings\)/);
  assert.match(pageSrc, /setDeprecated\(true\)/);
  assert.match(pageSrc, /AI Incident Commander/);
  assert.match(pageSrc, /href="\/dashboard\/incidents"/);
  assert.match(pageSrc, /href="\/dashboard\/agent-triage"/);
  // Flag check must precede the CRUD fetch (refresh) so a deprecated
  // page does not fetch templates/runbooks/monitors at all.
  assert.ok(
    pageSrc.search(/api\s*\.\s*getAiSettings\(\)/) <
      pageSrc.indexOf("await refresh()"),
    "getAiSettings must run before refresh()"
  );
});

test("deprecation surface introduces no XSS sink", () => {
  assert.doesNotMatch(pageSrc, /dangerouslySetInnerHTML/);
  assert.doesNotMatch(layoutSrc, /dangerouslySetInnerHTML/);
});
