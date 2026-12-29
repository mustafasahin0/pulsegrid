/**
 * M7 R0/R1 regression guard: manual silences creation is deprecated
 * behind the effective `ai_first_ui` flag (per-org
 * `ai_settings.ai_first_ui` OR the global `AI_FIRST_UI_ENABLED`
 * switch surfaced as `ai_first_ui_global`). When the flag is on, the
 * silences page hides the create form and delete controls behind an
 * amber deprecation notice linking to the AI agent triage surface;
 * the read-only list/active views and the expire lifecycle action
 * stay visible. Backend create/update/delete return 410 (covered by
 * `backend/tests/silences_deprecation.rs`). The pure flag helper is
 * executed (transpiled with the repo's typescript devDep); the page
 * wiring is checked at source level.
 *
 * Covered paths:
 *   1. isAiFirstUiEnabled: per-org flag, global flag, neither, null/undefined
 *   2. silences page resolves the flag via getAiSettings before
 *      loading rows and fails open
 *   3. silences page renders a deprecation notice (AI-proposed
 *      silences pointer) and gates the New silence button, the
 *      delete controls, and the create modal on it
 *   4. expire control stays available in both flag states
 *   5. read-only listing stays for both flag states
 *   6. api.ts silence methods and types.ts AlertSilence stay intact
 *   7. nav entry for silences is preserved during the deprecation window
 *   8. no dangerouslySetInnerHTML in the deprecation surface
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
const silencesSrc = read("src/app/dashboard/silences/page.tsx");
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

test("silences page resolves the flag before loading and fails open", () => {
  assert.match(silencesSrc, /isAiFirstUiEnabled/);
  assert.match(
    silencesSrc,
    /isAiFirstUiEnabled\(\s*await api\s*\.\s*getAiSettings\(\)\s*\)/
  );
  assert.match(silencesSrc, /setDeprecated\(/);
  // The flag is resolved before the silence list fetch.
  const flagIndex = silencesSrc.indexOf("isAiFirstUiEnabled(await api.getAiSettings())");
  const listIndex = silencesSrc.indexOf("api.listSilences()");
  assert.ok(flagIndex !== -1 && listIndex !== -1 && flagIndex < listIndex);
  // Fail-open: the settings fetch is wrapped so an error keeps the
  // legacy controls (deprecated stays false).
  assert.match(silencesSrc, /catch\s*\{[\s\S]*?fails open/s);
});

test("silences page renders a deprecation notice and gates write controls", () => {
  assert.match(silencesSrc, /\{deprecated \? \(/);
  assert.match(silencesSrc, /Silences are deprecated for manual writes/);
  assert.match(silencesSrc, /href="\/dashboard\/agent-triage"/);
  assert.match(silencesSrc, /proposed by AI with guardrails/);
  assert.match(silencesSrc, /can still be expired until the\s+API is removed/s);
  // Header New silence button is gated on the deprecated flag.
  assert.match(
    silencesSrc,
    /\{!deprecated \? \(\s*<button onClick=\{\(\) => setShowCreate\(true\)\}[\s\S]*?New silence[\s\S]*?<\/button>\s*\) : null\}/
  );
  // Per-row delete control is gated; expire is not part of this block.
  assert.match(
    silencesSrc,
    /\{!deprecated \? \(\s*<button[\s\S]*?onClick=\{\(\) => void deleteSilence\(s\)\}[\s\S]*?title="Delete silence"[\s\S]*?<\/button>\s*\) : null\}/
  );
  // The create modal is gated on the deprecated flag.
  assert.match(silencesSrc, /\{showCreate && !deprecated \? \(/);
});

test("expire lifecycle control stays available in both flag states", () => {
  assert.match(silencesSrc, /onClick=\{\(\) => void expireSilence\(s\)\}/);
  assert.match(silencesSrc, /title="Expire silence"/);
  assert.match(silencesSrc, /\.expireSilence\(s\.id\)/);
});

test("read-only silence list stays visible in both flag states", () => {
  assert.match(silencesSrc, /\.listSilences\(/);
  assert.match(silencesSrc, /silences\.map\(\(s\) =>/);
  assert.doesNotMatch(silencesSrc, /if \(deprecated\) \{\s*return \(/);
});

test("silence API methods and types stay intact (R0/R1, not removal)", () => {
  assert.match(apiSrc, /listSilences:/);
  assert.match(apiSrc, /listActiveSilences:/);
  assert.match(apiSrc, /createSilence:/);
  assert.match(apiSrc, /patchSilence:/);
  assert.match(apiSrc, /expireSilence:/);
  assert.match(apiSrc, /deleteSilence:/);
  assert.match(typesSrc, /export interface AlertSilence \{/);
});

test("nav entry for silences is preserved during the deprecation window", () => {
  assert.match(layoutSrc, /href: "\/dashboard\/silences"/);
});

test("deprecation surface introduces no XSS sink", () => {
  assert.doesNotMatch(silencesSrc, /dangerouslySetInnerHTML/);
});
