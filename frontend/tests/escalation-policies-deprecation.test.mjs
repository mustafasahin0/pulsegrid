/**
 * M7 R0/R1 regression guard: manual escalation-policy writes are
 * deprecated behind the effective `ai_first_ui` flag (per-org
 * `ai_settings.ai_first_ui` OR the global `AI_FIRST_UI_ENABLED`
 * switch surfaced as `ai_first_ui_global`). When the flag is on, the
 * escalations page hides the create/edit/delete controls behind an
 * amber deprecation notice linking to the copilot; the read-only
 * policy list with its steps stays visible and the worker escalation
 * engine keeps firing existing policies. Backend
 * create/update/delete return 410 (covered by
 * `backend/tests/escalation_policies_deprecation.rs`). The pure flag
 * helper is executed (transpiled with the repo's typescript devDep);
 * the page wiring is checked at source level.
 *
 * Covered paths:
 *   1. isAiFirstUiEnabled: per-org flag, global flag, neither, null/undefined
 *   2. escalations page resolves the flag via getAiSettings before
 *      loading rows and fails open
 *   3. escalations page renders a deprecation notice (copilot pointer)
 *      and gates the New policy button, the per-policy edit/delete
 *      controls, and the create/edit modal on it
 *   4. read-only listing stays for both flag states
 *   5. api.ts escalation-policy methods and types.ts EscalationPolicy
 *      stay intact (R0/R1, not removal)
 *   6. nav entry for escalations is preserved during the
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
const escalationsSrc = read("src/app/dashboard/escalations/page.tsx");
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

test("escalations page resolves the flag before loading and fails open", () => {
  assert.match(escalationsSrc, /isAiFirstUiEnabled/);
  assert.match(
    escalationsSrc,
    /isAiFirstUiEnabled\(\s*await api\s*\.\s*getAiSettings\(\)\s*\)/
  );
  assert.match(escalationsSrc, /setDeprecated\(/);
  // The flag is resolved before the policy list fetch.
  const flagIndex = escalationsSrc.indexOf("isAiFirstUiEnabled(await api.getAiSettings())");
  const listIndex = escalationsSrc.indexOf("api.listEscalationPolicies()");
  assert.ok(flagIndex !== -1 && listIndex !== -1 && flagIndex < listIndex);
  // Fail-open: the settings fetch is wrapped so an error keeps the
  // legacy controls (deprecated stays false).
  assert.match(escalationsSrc, /catch\s*\{[\s\S]*?fails open/s);
});

test("escalations page renders a deprecation notice and gates write controls", () => {
  assert.match(escalationsSrc, /\{deprecated \? \(/);
  assert.match(escalationsSrc, /Manual escalation policy writes are deprecated\./);
  assert.match(escalationsSrc, /href="\/dashboard"/);
  assert.match(escalationsSrc, /created through the AI copilot/);
  assert.match(
    escalationsSrc,
    /worker escalation engine that fires existing\s+policies, remain\s+available/s
  );
  // Header New policy button is gated on the deprecated flag.
  assert.match(
    escalationsSrc,
    /\{!deprecated \? \(\s*<button onClick=\{openCreate\} className=\{primaryBtnCls\}[\s\S]*?New policy[\s\S]*?<\/button>\s*\) : null\}/
  );
  // Per-policy edit/delete controls are gated; edit and delete both
  // live inside the gated block.
  assert.match(
    escalationsSrc,
    /\{!deprecated \? \(\s*<>[\s\S]*?onClick=\{\(\) => openEdit\(policy\)\}[\s\S]*?title="Edit policy"[\s\S]*?onClick=\{\(\) => void deletePolicy\(policy\)\}[\s\S]*?title="Delete policy"[\s\S]*?<\/>[\s\S]*?\) : null\}/
  );
  // The create/edit modal is gated on the deprecated flag.
  assert.match(escalationsSrc, /\{showEditor && !deprecated \? \(/);
});

test("read-only policy list stays visible in both flag states", () => {
  assert.match(escalationsSrc, /\.listEscalationPolicies\(/);
  assert.match(escalationsSrc, /policies\.map\(\(policy\) =>/);
  assert.doesNotMatch(escalationsSrc, /if \(deprecated\) \{\s*return \(/);
});

test("escalation-policy API methods and types stay intact (R0/R1, not removal)", () => {
  assert.match(apiSrc, /listEscalationPolicies:/);
  assert.match(apiSrc, /createEscalationPolicy:/);
  assert.match(apiSrc, /patchEscalationPolicy:/);
  assert.match(apiSrc, /deleteEscalationPolicy:/);
  assert.match(typesSrc, /export interface EscalationPolicy \{/);
});

test("nav entry for escalations is preserved during the deprecation window", () => {
  assert.match(layoutSrc, /href: "\/dashboard\/escalations"/);
});

test("deprecation surface introduces no XSS sink", () => {
  assert.doesNotMatch(escalationsSrc, /dangerouslySetInnerHTML/);
});
