/**
 * M7 R0/R1 regression guard: manual saved-search writes are
 * deprecated behind the effective `ai_first_ui` flag (per-org
 * `ai_settings.ai_first_ui` OR the global `AI_FIRST_UI_ENABLED`
 * switch surfaced as `ai_first_ui_global`). When the flag is on,
 * the search page hides the Save query button, the save modal and
 * the per-row delete controls behind an amber deprecation notice
 * linking to the copilot; the global search itself, the
 * `CopilotCommandBar`, and the saved-queries list/run views stay
 * visible. Backend create/update/delete return 410 (covered by
 * `backend/tests/saved_searches_deprecation.rs`). The pure flag
 * helper is executed (transpiled with the repo's typescript
 * devDep); the page wiring is checked at source level.
 *
 * Covered paths:
 *   1. isAiFirstUiEnabled: per-org flag, global flag, neither, null/undefined
 *   2. search page resolves the flag via getAiSettings before
 *      loading saved rows and fails open
 *   3. search page renders a deprecation notice (copilot pointer)
 *      and gates the Save query button, the delete controls, and
 *      the save modal on it
 *   4. global search, CopilotCommandBar, saved list and Run
 *      controls stay available in both flag states
 *   5. api.ts search methods and types.ts SavedSearch stay intact
 *   6. nav entry for search is preserved during the deprecation window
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
const searchSrc = read("src/app/dashboard/search/page.tsx");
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

test("search page resolves the flag before loading saved rows and fails open", () => {
  assert.match(searchSrc, /isAiFirstUiEnabled/);
  assert.match(
    searchSrc,
    /isAiFirstUiEnabled\(\s*await api\s*\.\s*getAiSettings\(\)\s*\)/
  );
  assert.match(searchSrc, /setDeprecated\(/);
  // The flag is resolved before the saved-queries fetch.
  const flagIndex = searchSrc.indexOf("isAiFirstUiEnabled(await api.getAiSettings())");
  const listIndex = searchSrc.indexOf("api.listSavedSearches()");
  assert.ok(flagIndex !== -1 && listIndex !== -1 && flagIndex < listIndex);
  // Fail-open: the settings fetch is wrapped so an error keeps the
  // legacy controls (deprecated stays false).
  assert.match(searchSrc, /catch\s*\{[\s\S]*?fails open/s);
});

test("search page renders a deprecation notice and gates write controls", () => {
  assert.match(searchSrc, /\{deprecated && \(/);
  assert.match(searchSrc, /Saved searches are deprecated for manual writes/);
  assert.match(searchSrc, /href="\/dashboard"/);
  assert.match(searchSrc, /natural language through the copilot/);
  assert.match(searchSrc, /remain readable and\s+ runnable until the API is removed/s);
  // The Save query button is gated on the deprecated flag.
  assert.match(
    searchSrc,
    /\{!deprecated && \(\s*<button[\s\S]*?title=\{submitted \? "Save the current query" : "Run a search first"\}[\s\S]*?Save query[\s\S]*?<\/button>\s*\)\}/
  );
  // Per-row delete control is gated; the Run control is not part of this block.
  assert.match(
    searchSrc,
    /\{!deprecated && \(\s*<button[\s\S]*?onClick=\{\(\) => void deleteSaved\(s\.id\)\}[\s\S]*?title="Delete this saved query"[\s\S]*?<\/button>\s*\)\}/
  );
  // The save-current-query modal is gated on the deprecated flag.
  assert.match(searchSrc, /\{saveOpen && !deprecated && \(/);
});

test("global search, copilot bar, saved list and Run stay available in both flag states", () => {
  assert.match(searchSrc, /<CopilotCommandBar/);
  assert.match(searchSrc, /\.globalSearch\(/);
  assert.match(searchSrc, /\.listSavedSearches\(/);
  assert.match(searchSrc, /saved\.map\(\(s\) =>/);
  assert.match(searchSrc, /onClick=\{\(\) => runSaved\(s\)\}/);
  assert.doesNotMatch(searchSrc, /if \(deprecated\) \{\s*return \(/);
});

test("search API methods and types stay intact (R0/R1, not removal)", () => {
  assert.match(apiSrc, /globalSearch:/);
  assert.match(apiSrc, /listSavedSearches:/);
  assert.match(apiSrc, /createSavedSearch:/);
  assert.match(apiSrc, /deleteSavedSearch:/);
  assert.match(typesSrc, /export interface SavedSearch \{/);
});

test("nav entry for search is preserved during the deprecation window", () => {
  assert.match(layoutSrc, /href: "\/dashboard\/search"/);
});

test("deprecation surface introduces no XSS sink", () => {
  assert.doesNotMatch(searchSrc, /dangerouslySetInnerHTML/);
});
