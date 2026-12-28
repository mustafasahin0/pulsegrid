/**
 * M7 R0 regression guard: incident recurrence (recurring-incidents
 * page + similar-incidents panel) is demoted behind the effective
 * `ai_first_ui` flag (per-org `ai_settings.ai_first_ui` OR the global
 * `AI_FIRST_UI_ENABLED` switch surfaced as `ai_first_ui_global`).
 * The API stays read-only/exportable and the `incident_clusters`
 * table is kept (triage writes it), so there are no write gates and
 * no migration. The pure flag helper is executed (transpiled with
 * the repo's typescript devDep); the page wiring is checked at
 * source level.
 *
 * Covered paths:
 *   1. isAiFirstUiEnabled: per-org flag, global flag, neither, null/undefined
 *   2. recurring-incidents page resolves the flag before fetching
 *      clusters and fails open on error
 *   3. recurring-incidents page renders a deprecation notice
 *      (AI Incident Commander pointer) instead of the list/detail
 *      when the flag is on
 *   4. incidents page hides the similar-incidents panel behind the
 *      same notice/link when the flag is on, and skips the fetch
 *   5. api.ts methods and types.ts types stay intact (R0, not removal)
 *   6. no dangerouslySetInnerHTML in either deprecation surface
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
const recurringSrc = read("src/app/dashboard/recurring-incidents/page.tsx");
const incidentsSrc = read("src/app/dashboard/incidents/page.tsx");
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

test("recurring-incidents page resolves the flag before fetching clusters and fails open", () => {
  assert.match(recurringSrc, /isAiFirstUiEnabled/);
  assert.match(recurringSrc, /api\s*\.\s*getAiSettings\(\)/);
  assert.match(recurringSrc, /isAiFirstUiEnabled\(settings\)/);
  assert.match(recurringSrc, /setDeprecated\(true\)/);
  // Flag check must precede the cluster fetch so a deprecated page
  // does not call listIncidentClusters at all.
  assert.ok(
    recurringSrc.search(/api\s*\.\s*getAiSettings\(\)/) <
      recurringSrc.indexOf("void load()"),
    "getAiSettings must run before load()"
  );
  // Fail-open: the settings fetch is wrapped so an error falls
  // through to the legacy load.
  assert.match(recurringSrc, /catch\s*\{[^}]*fails open/s);
});

test("recurring-incidents page renders a deprecation notice instead of the list/detail", () => {
  assert.match(recurringSrc, /if \(deprecated\) \{/);
  assert.match(recurringSrc, /Recurring-incident patterns are deprecated/);
  assert.match(recurringSrc, /AI Incident\s+Commander/);
  assert.match(recurringSrc, /href="\/dashboard\/agent-triage"/);
  assert.match(recurringSrc, /readable and\s*\n?\s*exportable through the API/);
  // Legacy list/detail wiring stays for flag-off.
  assert.match(recurringSrc, /\.listIncidentClusters\(days\)/);
  assert.match(recurringSrc, /openCluster/);
});

test("incidents page hides the similar-incidents panel when deprecated", () => {
  assert.match(incidentsSrc, /setSimilarDeprecated\(true\)/);
  assert.match(incidentsSrc, /isAiFirstUiEnabled\(settings\)/);
  assert.match(incidentsSrc, /similarDeprecated \? \(/);
  assert.match(incidentsSrc, /Similar incidents are deprecated/);
  assert.match(incidentsSrc, /AI Incident\s+Commander/);
  assert.match(incidentsSrc, /href="\/dashboard\/agent-triage"/);
  // The fetch is skipped once deprecated and stays for flag-off.
  assert.match(incidentsSrc, /if \(similarDeprecated \|\| selectedId === null\)/);
  assert.match(incidentsSrc, /\.similarIncidents\(selectedId\)/);
  assert.match(incidentsSrc, /\}, \[selectedId, similarDeprecated\]\)/);
});

test("recurrence API methods and types stay intact (R0, not removal)", () => {
  assert.match(apiSrc, /similarIncidents:\s*\(id: number\)/);
  assert.match(apiSrc, /listIncidentClusters:\s*\(days = 90\)/);
  assert.match(apiSrc, /getIncidentCluster:\s*\(id: number\)/);
  assert.match(typesSrc, /export interface IncidentCluster/);
  assert.match(typesSrc, /export interface SimilarIncident/);
});

test("deprecation surfaces introduce no XSS sink", () => {
  assert.doesNotMatch(recurringSrc, /dangerouslySetInnerHTML/);
  assert.doesNotMatch(incidentsSrc, /dangerouslySetInnerHTML/);
});
