/**
 * M7 R0/R1 regression guard: manual routing-rule writes are
 * deprecated behind the effective `ai_first_ui` flag (per-org
 * `ai_settings.ai_first_ui` OR the global `AI_FIRST_UI_ENABLED`
 * switch surfaced as `ai_first_ui_global`). When the flag is on, the
 * routing page hides the create/edit/delete controls behind an
 * amber deprecation notice linking to the copilot; the read-only
 * rule list, detail views, and route simulator stay visible and the
 * worker delivery engine keeps firing existing rules. Backend
 * create/update/delete return 410 (covered by
 * `backend/tests/routing_rules_deprecation.rs`). The pure flag
 * helper is executed (transpiled with the repo's typescript devDep);
 * the page wiring is checked at source level.
 *
 * Covered paths:
 *   1. isAiFirstUiEnabled: per-org flag, global flag, neither, null/undefined
 *   2. routing page resolves the flag via getAiSettings before
 *      loading rows and fails open
 *   3. routing page renders a deprecation notice (copilot pointer)
 *      and gates the New rule buttons, the per-rule
 *      disable/edit/delete controls, and the create/edit modal on it
 *   4. read-only listing and the route simulator stay for both flag states
 *   5. api.ts routing-rule methods and types.ts RoutingRule
 *      stay intact (R0/R1, not removal)
 *   6. nav entry for routing is preserved during the
 *      deprecation window
 *   7. no dangerouslySetInnerHTML in the deprecation surface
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
const routingSrc = read("src/app/dashboard/routing/page.tsx");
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

test("routing page resolves the flag before loading and fails open", () => {
  assert.match(routingSrc, /isAiFirstUiEnabled/);
  assert.match(
    routingSrc,
    /isAiFirstUiEnabled\(\s*await api\s*\.\s*getAiSettings\(\)\s*\)/
  );
  assert.match(routingSrc, /setDeprecated\(/);
  // The flag is resolved before the rule list fetch.
  const flagIndex = routingSrc.indexOf("isAiFirstUiEnabled(await api.getAiSettings())");
  const listIndex = routingSrc.indexOf("api.listRoutingRules()");
  assert.ok(flagIndex !== -1 && listIndex !== -1 && flagIndex < listIndex);
  // Fail-open: the settings fetch is wrapped so an error keeps the
  // legacy controls (deprecated stays false).
  assert.match(routingSrc, /catch\s*\{[\s\S]*?fails open/s);
});

test("routing page renders a deprecation notice and gates write controls", () => {
  assert.match(routingSrc, /\{deprecated \? \(/);
  assert.match(routingSrc, /Manual routing rule writes are deprecated\./);
  assert.match(routingSrc, /href="\/dashboard"/);
  assert.match(routingSrc, /created through the AI copilot/);
  assert.match(
    routingSrc,
    /worker delivery engine\s+that fires existing rules remain\s+available/s
  );
  // Header New rule button is gated on the deprecated flag.
  assert.match(
    routingSrc,
    /\{isWriter && !deprecated && !loading \? \(\s*<button onClick=\{openCreate\} className=\{primaryBtnCls\}[\s\S]*?New rule[\s\S]*?<\/button>\s*\) : null\}/
  );
  // Empty-state New rule button is gated on the deprecated flag.
  assert.match(
    routingSrc,
    /\{isWriter && !deprecated \? \(\s*<button onClick=\{openCreate\} className=\{`\$\{primaryBtnCls\} mx-auto mt-4`\}/s
  );
  // Per-rule disable/edit/delete controls are gated; toggle, edit and
  // delete all live inside the gated block.
  assert.match(
    routingSrc,
    /\{isWriter && !deprecated \? \(\s*<div className="flex shrink-0 items-center gap-2">[\s\S]*?onClick=\{\(\) => void toggleActive\(rule\)\}[\s\S]*?onClick=\{\(\) => openEdit\(rule\)\}[\s\S]*?onClick=\{\(\) => void deleteRule\(rule\)\}[\s\S]*?<\/div>\s*\) : null\}/
  );
  // The create/edit modal is gated on the deprecated flag.
  assert.match(routingSrc, /\{ruleModal && !deprecated \? \(/);
});

test("read-only rule list and route simulator stay visible in both flag states", () => {
  assert.match(routingSrc, /\.listRoutingRules\(/);
  assert.match(routingSrc, /rules\.map\(\(rule\) =>/);
  assert.match(routingSrc, /api\.simulateRouting\(/);
  assert.match(routingSrc, /Route simulator/);
  assert.doesNotMatch(routingSrc, /if \(deprecated\) \{\s*return \(/);
});

test("routing-rule API methods and types stay intact (R0/R1, not removal)", () => {
  assert.match(apiSrc, /listRoutingRules:/);
  assert.match(apiSrc, /createRoutingRule:/);
  assert.match(apiSrc, /patchRoutingRule:/);
  assert.match(apiSrc, /deleteRoutingRule:/);
  assert.match(apiSrc, /simulateRouting:/);
  assert.match(typesSrc, /export interface RoutingRule \{/);
});

test("nav entry for routing is preserved during the deprecation window", () => {
  assert.match(layoutSrc, /href: "\/dashboard\/routing"/);
});

test("deprecation surface introduces no XSS sink", () => {
  assert.doesNotMatch(routingSrc, /dangerouslySetInnerHTML/);
});
