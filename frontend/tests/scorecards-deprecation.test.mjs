/**
 * M7 R0 regression guard: scorecards (read-only weekly score grid) is
 * demoted behind the effective `ai_first_ui` flag (per-org
 * `ai_settings.ai_first_ui` OR the global `AI_FIRST_UI_ENABLED`
 * switch surfaced as `ai_first_ui_global`). The API is GET-only —
 * reads and CSV export stay available during the deprecation window,
 * there are no write endpoints to gate with 410, and no migration.
 * The pure flag helper is executed (transpiled with the repo's
 * typescript devDep); the page wiring is checked at source level.
 *
 * Covered paths:
 *   1. isAiFirstUiEnabled: per-org flag, global flag, neither, null/undefined
 *   2. scorecards page resolves the flag before fetching scorecards
 *      and fails open on error
 *   3. scorecards page renders a deprecation notice (M6 SLO / cost
 *      explanation pointer) instead of the card grid when the flag is on
 *   4. api.ts methods and types.ts types stay intact (R0, not removal)
 *   5. no dangerouslySetInnerHTML in the deprecation surface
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
const scorecardsSrc = read("src/app/dashboard/scorecards/page.tsx");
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

test("scorecards page resolves the flag before fetching and fails open", () => {
  assert.match(scorecardsSrc, /isAiFirstUiEnabled/);
  assert.match(scorecardsSrc, /api\s*\.\s*getAiSettings\(\)/);
  assert.match(scorecardsSrc, /isAiFirstUiEnabled\(settings\)/);
  assert.match(scorecardsSrc, /setDeprecated\(true\)/);
  // Flag check must precede the scorecard fetch so a deprecated page
  // does not call getScorecards at all.
  assert.ok(
    scorecardsSrc.search(/api\s*\.\s*getAiSettings\(\)/) <
      scorecardsSrc.indexOf("void load()"),
    "getAiSettings must run before load()"
  );
  assert.match(scorecardsSrc, /api\.getScorecards\(weeks\)/);
  // Fail-open: the settings fetch is wrapped so an error falls
  // through to the legacy load.
  assert.match(scorecardsSrc, /catch\s*\{[^}]*fails open/s);
});

test("scorecards page renders a deprecation notice instead of the card grid", () => {
  assert.match(scorecardsSrc, /if \(deprecated\) \{/);
  assert.match(scorecardsSrc, /Scorecards are deprecated/);
  assert.match(scorecardsSrc, /AI-generated SLO and cost\s*\n?\s*explanations/);
  assert.match(scorecardsSrc, /CSV export\s*\n?\s*remain available through the API/);
  assert.match(scorecardsSrc, /href="\/dashboard\/slos"/);
  assert.match(scorecardsSrc, /href="\/dashboard\/impact"/);
  // Legacy grid + CSV export wiring stays for flag-off.
  assert.match(scorecardsSrc, /api\.downloadScorecardsCsv\(weeks\)/);
  assert.match(scorecardsSrc, /report\.scorecards\.map/);
});

test("scorecards API methods and types stay intact (R0, not removal)", () => {
  assert.match(apiSrc, /getScorecards:\s*\(weeks = 8\)/);
  assert.match(apiSrc, /downloadScorecardsCsv:\s*\(weeks: number\)/);
  assert.match(typesSrc, /export interface ScorecardReport/);
  assert.match(typesSrc, /export interface ServiceScorecard/);
  assert.match(typesSrc, /export interface ScorecardWeek/);
});

test("deprecation surface introduces no XSS sink", () => {
  assert.doesNotMatch(scorecardsSrc, /dangerouslySetInnerHTML/);
});
