/**
 * M7 R0/R1 regression guard: manual action-item creation is
 * deprecated behind the effective `ai_first_ui` flag (per-org
 * `ai_settings.ai_first_ui` OR the global `AI_FIRST_UI_ENABLED`
 * switch surfaced as `ai_first_ui_global`). When the flag is on, the
 * shared ActionItemsPanel hides the create form behind an amber
 * deprecation notice linking to the AI agent triage surface; the
 * list and the status-advance/complete and delete controls stay
 * visible. Backend manual create returns 410 (covered by
 * `backend/tests/action_items_deprecation.rs`). The pure flag helper
 * is executed (transpiled with the repo's typescript devDep); the
 * panel wiring is checked at source level.
 *
 * Covered paths:
 *   1. isAiFirstUiEnabled: per-org flag, global flag, neither, null/undefined
 *   2. panel resolves the flag via getAiSettings before loading
 *      rows and fails open
 *   3. panel renders a deprecation notice (AI create_action_item
 *      pointer) and gates the create form on it
 *   4. list, status-advance/complete (PATCH) and delete stay
 *      available in both flag states
 *   5. api.ts action-item methods and types.ts ActionItem stay intact
 *   6. incidents page still renders the shared panel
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
const panelSrc = read("src/components/action-items-panel.tsx");
const apiSrc = read("src/lib/api.ts");
const typesSrc = read("src/lib/types.ts");
const incidentsSrc = read("src/app/dashboard/incidents/page.tsx");

test("isAiFirstUiEnabled ORs the per-org and global flags", () => {
  assert.equal(isAiFirstUiEnabled({ ai_first_ui: true, ai_first_ui_global: false }), true);
  assert.equal(isAiFirstUiEnabled({ ai_first_ui: false, ai_first_ui_global: true }), true);
  assert.equal(isAiFirstUiEnabled({ ai_first_ui: true, ai_first_ui_global: true }), true);
  assert.equal(isAiFirstUiEnabled({ ai_first_ui: false, ai_first_ui_global: false }), false);
  assert.equal(isAiFirstUiEnabled(null), false);
  assert.equal(isAiFirstUiEnabled(undefined), false);
});

test("panel resolves the flag before loading rows and fails open", () => {
  assert.match(panelSrc, /isAiFirstUiEnabled/);
  assert.match(
    panelSrc,
    /isAiFirstUiEnabled\(\s*await api\s*\.\s*getAiSettings\(\)\s*\)/
  );
  assert.match(panelSrc, /setDeprecated\(/);
  // The flag is resolved before the incident action-item fetch so
  // the create form never flashes before the notice appears.
  const flagIndex = panelSrc.indexOf("isAiFirstUiEnabled(await api.getAiSettings())");
  const listIndex = panelSrc.indexOf("api.listIncidentActionItems(incidentId)");
  assert.ok(flagIndex !== -1 && listIndex !== -1 && flagIndex < listIndex);
  // Fail-open: the settings fetch is wrapped so an error keeps the
  // legacy form (deprecated stays false).
  assert.match(panelSrc, /catch\s*\{[\s\S]*?fails open/s);
});

test("panel renders a deprecation notice and gates the create form", () => {
  assert.match(panelSrc, /\{canWrite && deprecated \? \(/);
  assert.match(panelSrc, /Action items are deprecated for manual creation/);
  assert.match(panelSrc, /href="\/dashboard\/agent-triage"/);
  assert.match(panelSrc, /Open AI agent triage/);
  assert.match(panelSrc, /can still be\s+advanced or completed until the\s+API is removed/s);
  // The create form is gated on both the writer role and the flag.
  assert.match(panelSrc, /\{canWrite && !deprecated \? \(\s*<form onSubmit=\{addItem\}/);
  // The empty-state copy reflects the flag for writers.
  assert.match(
    panelSrc,
    /canWrite && !deprecated[\s\S]*?add the follow-ups below\.[\s\S]*?canWrite[\s\S]*?the AI agent creates follow-ups during triage\./
  );
});

test("list, status advance/complete and delete stay in both flag states", () => {
  assert.match(panelSrc, /\.listIncidentActionItems\(/);
  assert.match(panelSrc, /async function cycleStatus\(item: ActionItem\)/);
  assert.match(panelSrc, /\.patchActionItem\(item\.id, \{ status: next \}\)/);
  assert.match(panelSrc, /onClick=\{\(\) => void cycleStatus\(item\)\}/);
  assert.match(panelSrc, /\.deleteActionItem\(item\.id\)/);
  assert.doesNotMatch(panelSrc, /if \(deprecated\) \{\s*return \(/);
});

test("action-item API methods and types stay intact (R0/R1, not removal)", () => {
  assert.match(apiSrc, /listActionItems:/);
  assert.match(apiSrc, /getActionItemSummary:/);
  assert.match(apiSrc, /createActionItem:/);
  assert.match(apiSrc, /patchActionItem:/);
  assert.match(apiSrc, /deleteActionItem:/);
  assert.match(apiSrc, /listIncidentActionItems:/);
  assert.match(typesSrc, /export interface ActionItem \{/);
  assert.match(typesSrc, /export interface ActionItemCreatePayload \{/);
});

test("incidents page still renders the shared panel", () => {
  assert.match(incidentsSrc, /import \{ ActionItemsPanel \} from "\@\/components\/action-items-panel"/);
  assert.match(incidentsSrc, /<ActionItemsPanel/);
});

test("deprecation surface introduces no XSS sink", () => {
  assert.doesNotMatch(panelSrc, /dangerouslySetInnerHTML/);
});
