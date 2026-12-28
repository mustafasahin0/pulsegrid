/**
 * M7 R0/R1 regression guard: chaos drills are deprecated behind the
 * effective `ai_first_ui` flag (per-org `ai_settings.ai_first_ui` OR
 * the global `AI_FIRST_UI_ENABLED` switch surfaced as
 * `ai_first_ui_global`). When the flag is on, the chaos page hides
 * create/edit/delete/start/complete controls behind an amber
 * deprecation notice linking to the AI agent triage surface; the
 * read-only drill list + summary stay visible. Backend writes return
 * 410 (covered by `backend/tests/chaos_drills_deprecation.rs`). The
 * pure flag helper is executed (transpiled with the repo's
 * typescript devDep); the page wiring is checked at source level.
 *
 * Covered paths:
 *   1. isAiFirstUiEnabled: per-org flag, global flag, neither, null/undefined
 *   2. chaos page resolves the flag via getAiSettings before
 *      loading rows and fails open
 *   3. chaos page renders a deprecation notice (AI-proposed drills
 *      pointer) and gates the Plan drill / Start / Edit / Complete /
 *      Delete controls and both modals on it
 *   4. read-only listing (listChaosDrills + getChaosDrillSummary) stays
 *      for both flag states
 *   5. api.ts chaos methods and types.ts ChaosDrill / ChaosDrillSummary
 *      stay intact
 *   6. nav entry for chaos is preserved during the deprecation window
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
const chaosSrc = read("src/app/dashboard/chaos/page.tsx");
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

test("chaos page resolves the flag before loading and fails open", () => {
  assert.match(chaosSrc, /isAiFirstUiEnabled/);
  assert.match(
    chaosSrc,
    /isAiFirstUiEnabled\(\s*await api\s*\.\s*getAiSettings\(\)\s*\)/
  );
  assert.match(chaosSrc, /setDeprecated\(/);
  // The flag is resolved before the drill list fetch.
  const flagIndex = chaosSrc.indexOf("isAiFirstUiEnabled(await api.getAiSettings())");
  const listIndex = chaosSrc.indexOf("api.listChaosDrills(");
  assert.ok(flagIndex !== -1 && listIndex !== -1 && flagIndex < listIndex);
  // Fail-open: the settings fetch is wrapped so an error keeps the
  // legacy controls (deprecated stays false).
  assert.match(chaosSrc, /catch\s*\{[\s\S]*?fails open/s);
});

test("chaos page renders a deprecation notice and gates write controls", () => {
  assert.match(chaosSrc, /\{deprecated \? \(/);
  assert.match(chaosSrc, /Chaos drills are deprecated and read-only/);
  assert.match(chaosSrc, /href="\/dashboard\/agent-triage"/);
  assert.match(chaosSrc, /proposed by AI with blast-radius\s+guardrails/s);
  assert.match(chaosSrc, /until the API is removed/s);
  // Header Plan drill button is gated on the deprecated flag, and only
  // renders after the initial load (flag resolution) completes, so the
  // create control never flashes for deprecated orgs.
  assert.match(
    chaosSrc,
    /\{isWriter && !loading && !deprecated \? \(\s*<button onClick=\{openCreate\}/
  );
  // Empty-state Plan drill button is gated too.
  assert.match(chaosSrc, /\{isWriter && !deprecated \? \(\s*<button[\s\S]*?onClick=\{openCreate\}[\s\S]*?Plan drill[\s\S]*?<\/button>/s);
  // Per-row Start / Edit / Complete / Delete block is gated.
  assert.match(
    chaosSrc,
    /\{isWriter && !deprecated \? \(\s*<div className="flex shrink-0 items-center gap-2">[\s\S]*?startDrill\(drill\)[\s\S]*?openEdit\(drill\)[\s\S]*?openComplete\(drill\)[\s\S]*?deleteDrill\(drill\)[\s\S]*?<\/div>\s*\) : null\}/
  );
  // The create/edit modal is gated on the deprecated flag.
  assert.match(chaosSrc, /\{drillModal && !deprecated \? \(/);
  // The complete modal is gated on the deprecated flag.
  assert.match(chaosSrc, /\{completeTarget && !deprecated \? \(/);
});

test("read-only drill list + summary stays visible in both flag states", () => {
  assert.match(chaosSrc, /\.listChaosDrills\(/);
  assert.match(chaosSrc, /\.getChaosDrillSummary\(\)/);
  assert.match(chaosSrc, /drills\.map\(\(drill\) =>/);
  assert.doesNotMatch(chaosSrc, /if \(deprecated\) \{\s*return \(/);
});

test("chaos API methods and types stay intact (R0/R1, not removal)", () => {
  assert.match(apiSrc, /listChaosDrills:/);
  assert.match(apiSrc, /createChaosDrill:/);
  assert.match(apiSrc, /getChaosDrill:/);
  assert.match(apiSrc, /patchChaosDrill:/);
  assert.match(apiSrc, /deleteChaosDrill:/);
  assert.match(apiSrc, /startChaosDrill:/);
  assert.match(apiSrc, /completeChaosDrill:/);
  assert.match(apiSrc, /getChaosDrillSummary:/);
  assert.match(typesSrc, /export interface ChaosDrill \{/);
  assert.match(typesSrc, /export interface ChaosDrillSummary \{/);
});

test("nav entry for chaos drills is preserved during the deprecation window", () => {
  assert.match(layoutSrc, /href: "\/dashboard\/chaos"/);
});

test("deprecation surface introduces no XSS sink", () => {
  assert.doesNotMatch(chaosSrc, /dangerouslySetInnerHTML/);
});
