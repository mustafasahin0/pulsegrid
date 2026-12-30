/**
 * A18 R0 regression guard: manual monitor-dependency edits are
 * deprecated behind the effective `ai_first_ui` flag (per-org
 * `ai_settings.ai_first_ui` OR the global `AI_FIRST_UI_ENABLED`
 * switch surfaced as `ai_first_ui_global`). When the flag is on,
 * `DependenciesPanel` hides the Add form and Remove buttons behind a
 * deprecation notice pointing at the AI copilot; the read-only
 * Depends-on / Used-by lists stay visible in both flag states. The
 * backend POST/DELETE handlers return 410 (covered by
 * `backend/tests/monitor_dependencies_deprecation.rs`).
 *
 * The panel also renders read-only dependency suggestions from
 * `GET /monitor-dependencies/suggestions` (shared-host / shared-
 * service signals only) — display only, no apply action.
 *
 * Covered paths:
 *   1. isAiFirstUiEnabled: per-org flag, global flag, neither, null/undefined
 *   2. DependenciesPanel resolves the flag via getAiSettings and fails open
 *   3. panel renders a deprecation notice and gates Add + Remove on it
 *   4. read-only Depends-on / Used-by lists stay in both flag states
 *   5. suggestions are fetched best-effort and rendered read-only
 *   6. api.ts dependency methods and types.ts shapes stay intact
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
const detailSrc = read("src/components/monitor-detail.tsx");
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

test("DependenciesPanel resolves the flag via getAiSettings and fails open", () => {
  assert.match(detailSrc, /isAiFirstUiEnabled\(settings\)/);
  assert.match(detailSrc, /\.getAiSettings\(\)/);
  assert.match(detailSrc, /setHideManualEdits\(isAiFirstUiEnabled\(settings\)\)/);
  // Fail-open: the settings fetch catches so an error keeps the
  // manual edit controls visible.
  assert.match(detailSrc, /\.catch\(\(\) => \{\s*\/\/ Fail open/s);
  assert.match(detailSrc, /const canEdit = canManage && !hideManualEdits;/);
});

test("panel renders a deprecation notice and gates Add + Remove on the flag", () => {
  assert.match(detailSrc, /\{hideManualEdits \? \(/);
  assert.match(detailSrc, /Dependency changes are made through the AI copilot/);
  assert.match(detailSrc, /Remove this dependency edge/);
  // Remove button is gated on the effective edit permission.
  assert.match(detailSrc, /const removeButton = \(edge: MonitorDependencyEdge\) =>\s*\n\s*canEdit \? \(/);
  // Add form is gated the same way.
  assert.match(detailSrc, /\{canEdit \? \(\s*<div className="mt-2 flex items-center gap-2">/);
});

test("read-only Depends-on / Used-by lists stay in both flag states", () => {
  assert.match(detailSrc, /api\.listMonitorDependencies\(monitor\.id\)/);
  assert.match(detailSrc, /deps\.depends_on\.map\(\(edge\) =>/);
  assert.match(detailSrc, /deps\.used_by\.map\(\(edge\) =>/);
  assert.match(detailSrc, /Depends on \(/);
  assert.match(detailSrc, /Used by \(/);
});

test("suggestions are fetched best-effort and rendered read-only", () => {
  assert.match(detailSrc, /\.getMonitorDependencySuggestions\(\)/);
  assert.match(detailSrc, /rows\.filter\(\(s\) => s\.monitor_id === monitor\.id\)/);
  assert.match(detailSrc, /Suggested dependencies/);
  assert.match(detailSrc, /s\.shared_value/);
  // Suggestions are hints only: no apply/create action is wired to them.
  const suggestionsBlock = detailSrc.slice(
    detailSrc.indexOf("Suggested dependencies"),
    detailSrc.indexOf("Suggested dependencies") + 1200
  );
  assert.doesNotMatch(suggestionsBlock, /createMonitorDependency/);
  assert.doesNotMatch(suggestionsBlock, /onClick=/);
});

test("dependency API methods and types stay intact (R0/R1, not removal)", () => {
  assert.match(apiSrc, /listMonitorDependencies:/);
  assert.match(apiSrc, /createMonitorDependency:/);
  assert.match(apiSrc, /deleteMonitorDependency:/);
  assert.match(apiSrc, /getMonitorDependencyGraph:/);
  assert.match(apiSrc, /getMonitorDependencySuggestions:/);
  assert.match(apiSrc, /"\/monitor-dependencies\/suggestions"/);
  assert.match(typesSrc, /export interface MonitorDependencySuggestion \{/);
  assert.match(typesSrc, /signal: string;/);
  assert.match(typesSrc, /shared_value: string;/);
});

test("deprecation surface introduces no XSS sink", () => {
  assert.doesNotMatch(detailSrc, /dangerouslySetInnerHTML/);
});
