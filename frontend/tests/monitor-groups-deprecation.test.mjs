/**
 * M7 R0/R1 regression guard: monitor groups are deprecated behind
 * the effective `ai_first_ui` flag (per-org `ai_settings.ai_first_ui`
 * OR the global `AI_FIRST_UI_ENABLED` switch surfaced as
 * `ai_first_ui_global`). When the flag is on, the groups page hides
 * create/edit/delete controls behind a deprecation notice linking
 * to the AI clustering surface on the Services page; the read-only
 * group listing stays visible. Backend writes return 410 (covered
 * by `backend/tests/monitor_groups_deprecation.rs`). The pure flag
 * helper is executed (transpiled with the repo's typescript
 * devDep); the page wiring is checked at source level.
 *
 * Covered paths:
 *   1. isAiFirstUiEnabled: per-org flag, global flag, neither, null/undefined
 *   2. groups page resolves the flag via getAiSettings and fails open
 *   3. groups page renders a deprecation notice (AI clustering pointer)
 *      and gates the New group / edit / delete controls and modal on it
 *   4. read-only listing (listMonitorGroups) stays for both flag states
 *   5. api.ts group methods and types.ts MonitorGroup stay intact
 *   6. dashboard home keeps monitor-side group consumers (filter,
 *      bulk assign_group, create-form group select) untouched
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
const groupsSrc = read("src/app/dashboard/groups/page.tsx");
const dashboardSrc = read("src/app/dashboard/page.tsx");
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

test("groups page resolves the flag and fails open", () => {
  assert.match(groupsSrc, /isAiFirstUiEnabled/);
  assert.match(groupsSrc, /api\s*\.\s*getAiSettings\(\)/);
  assert.match(groupsSrc, /isAiFirstUiEnabled\(settings\)/);
  assert.match(groupsSrc, /setDeprecated\(/);
  // Fail-open: the settings fetch is wrapped so an error keeps the
  // legacy controls (deprecated stays false).
  assert.match(groupsSrc, /catch\s*\{[^}]*fails open/s);
});

test("groups page renders a deprecation notice and gates write controls", () => {
  assert.match(groupsSrc, /\{deprecated \? \(/);
  assert.match(groupsSrc, /Monitor groups are deprecated and read-only/);
  assert.match(groupsSrc, /AI\s+clustering/);
  assert.match(groupsSrc, /href="\/dashboard\/services"/);
  assert.match(groupsSrc, /readable and\s*\n?\s*exportable through the API/);
  // The New group button, edit/delete buttons, and the create/edit
  // modal are all gated on the deprecated flag.
  assert.match(groupsSrc, /\{deprecated \? null : \(\s*<button onClick=\{openCreate\}/);
  assert.match(groupsSrc, /\{deprecated \? null : \(\s*<>[\s\S]*?openEdit\(g\)[\s\S]*?deleteGroup\(g\)/);
  assert.match(groupsSrc, /\{showForm && !deprecated \? \(/);
});

test("read-only group listing stays visible in both flag states", () => {
  assert.match(groupsSrc, /\.listMonitorGroups\(\)/);
  assert.match(groupsSrc, /\.listMonitors\(\)/);
  // The list rendering is not wrapped in a deprecated-only early
  // return: groups.map still renders alongside the notice.
  assert.match(groupsSrc, /groups\.map\(\(g\) =>/);
  assert.doesNotMatch(groupsSrc, /if \(deprecated\) \{\s*return \(/);
});

test("group API methods and types stay intact (R0/R1, not removal)", () => {
  assert.match(apiSrc, /listMonitorGroups:\s*\(\)/);
  assert.match(apiSrc, /createMonitorGroup:/);
  assert.match(apiSrc, /patchMonitorGroup:/);
  assert.match(apiSrc, /deleteMonitorGroup:/);
  assert.match(typesSrc, /export interface MonitorGroup/);
});

test("dashboard home keeps monitor-side group consumers live", () => {
  // Group filter, bulk assign_group, and the monitor create-form
  // group select are monitor writes, not group management, and must
  // not be demoted by the groups deprecation.
  assert.match(dashboardSrc, /filterGroup/);
  assert.match(dashboardSrc, /"assign_group"/);
  assert.match(dashboardSrc, /htmlFor="m-group"/);
  assert.match(dashboardSrc, /\.listMonitorGroups\(\)/);
});

test("deprecation surface introduces no XSS sink", () => {
  assert.doesNotMatch(groupsSrc, /dangerouslySetInnerHTML/);
});
