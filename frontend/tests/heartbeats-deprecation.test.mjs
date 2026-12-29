/**
 * M7 R0/R1 regression guard: manual heartbeat create/delete are
 * deprecated behind the effective `ai_first_ui` flag (per-org
 * `ai_settings.ai_first_ui` OR the global `AI_FIRST_UI_ENABLED`
 * switch surfaced as `ai_first_ui_global`). When the flag is on, the
 * heartbeats dashboard hides the New heartbeat button, create modal,
 * and row delete behind an amber deprecation notice linking to the
 * copilot; the list and ping-URL detail stay visible. Backend
 * session writes return 410 while API-key writes stay live (covered
 * by `backend/tests/heartbeats_deprecation.rs`). The pure flag helper
 * is executed (transpiled with the repo's typescript devDep); the
 * page wiring is checked at source level.
 *
 * Covered paths:
 *   1. isAiFirstUiEnabled: per-org flag, global flag, neither, null/undefined
 *   2. heartbeats page resolves the flag via getAiSettings and fails open
 *   3. page renders a deprecation notice and gates the New button,
 *      create modal, and row delete on it
 *   4. list/ping-URL detail stay visible in both flag states
 *   5. api.ts heartbeat methods and types.ts Heartbeat stay intact
 *   6. no dangerouslySetInnerHTML in the deprecation surface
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
const pageSrc = read("src/app/dashboard/heartbeats/page.tsx");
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

test("heartbeats page resolves the flag via getAiSettings and fails open", () => {
  assert.match(pageSrc, /isAiFirstUiEnabled/);
  assert.match(pageSrc, /api\s*\.\s*getAiSettings\(\)/);
  assert.match(pageSrc, /setDeprecated\(isAiFirstUiEnabled\(settings\)\)/);
  // Fail-open: a settings fetch error keeps the legacy forms.
  assert.match(pageSrc, /\.catch\s*\(\(\)\s*=>\s*\{[\s\S]*?fails open/s);
});

test("heartbeats page renders a deprecation notice and gates write controls", () => {
  assert.match(pageSrc, /\{deprecated \? \(/);
  assert.match(pageSrc, /Manual heartbeat writes are deprecated/);
  assert.match(pageSrc, /href="\/dashboard"/);
  assert.match(pageSrc, /Ask the copilot/);
  assert.match(pageSrc, /no heartbeats are deleted by this change/s);
  // New heartbeat button is gated on the deprecated flag.
  assert.match(
    pageSrc,
    /\{!deprecated \? \(\s*<button onClick=\{\(\) => setShowCreate\(true\)\}/
  );
  // Row delete button is gated on the deprecated flag.
  assert.match(
    pageSrc,
    /\{!deprecated \? \(\s*<button\s+onClick=\{\(\) => void deleteHeartbeat\(hb\)\}/
  );
  // The create modal is gated on the deprecated flag.
  assert.match(pageSrc, /\{showCreate && !deprecated \? \(/);
});

test("list and ping-URL detail stay visible in both flag states", () => {
  assert.match(pageSrc, /\.listHeartbeats\(/);
  assert.match(pageSrc, /pingUrl\(hb\.token\)/);
  assert.doesNotMatch(pageSrc, /if \(deprecated\) \{\s*return \(/);
});

test("heartbeat API methods and types stay intact (R0/R1, not removal)", () => {
  assert.match(apiSrc, /listHeartbeats:/);
  assert.match(apiSrc, /createHeartbeat:/);
  assert.match(apiSrc, /patchHeartbeat:/);
  assert.match(apiSrc, /deleteHeartbeat:/);
  assert.match(typesSrc, /export interface Heartbeat \{/);
});

test("deprecation surface introduces no XSS sink", () => {
  assert.doesNotMatch(pageSrc, /dangerouslySetInnerHTML/);
});
