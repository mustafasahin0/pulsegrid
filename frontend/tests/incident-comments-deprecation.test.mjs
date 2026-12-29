/**
 * R0/R1 regression guard: manual incident-comment creation is
 * deprecated behind the effective `ai_first_ui` flag (per-org
 * `ai_settings.ai_first_ui` OR the global `AI_FIRST_UI_ENABLED`
 * switch surfaced as `ai_first_ui_global`). When the flag is on, the
 * incidents page hides the manual comment composer behind a
 * deprecation notice linking to the copilot; the comment list and
 * the edit/delete correction controls stay visible. Backend manual
 * creation returns 410 (covered by
 * `backend/tests/incident_comments_deprecation.rs`). The pure flag
 * helper is executed (transpiled with the repo's typescript devDep);
 * the page wiring is checked at source level.
 *
 * Covered paths:
 *   1. isAiFirstUiEnabled: per-org flag, global flag, neither, null/undefined
 *   2. incidents page resolves the flag via getAiSettings and fails open
 *   3. incidents page renders a deprecation notice (copilot pointer)
 *      and gates only the manual comment composer on it
 *   4. comment list, edit, and delete controls stay available in both
 *      flag states
 *   5. api.ts comment methods and types.ts IncidentComment stay intact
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

test("incidents page resolves the flag and fails open", () => {
  assert.match(incidentsSrc, /isAiFirstUiEnabled/);
  assert.match(incidentsSrc, /setCommentComposerDeprecated\(/);
  assert.match(
    incidentsSrc,
    /isAiFirstUiEnabled\(settings\)[\s\S]*?setCommentComposerDeprecated\(true\)/s
  );
  // Fail-open: the settings fetch is wrapped so an error keeps the
  // legacy composer (commentComposerDeprecated stays false).
  assert.match(
    incidentsSrc,
    /\.catch\(\(\) => \{[\s\S]*?fails open: keep the legacy UI\./s
  );
});

test("incidents page renders a deprecation notice and gates only the composer", () => {
  assert.match(incidentsSrc, /\{commentComposerDeprecated \? \(/);
  assert.match(incidentsSrc, /Manual comment creation is deprecated/);
  assert.match(incidentsSrc, /href="\/dashboard"/);
  assert.match(incidentsSrc, /AI copilot/);
  assert.match(
    incidentsSrc,
    /editing or\s+deleting them still works/s
  );
  // The composer form is nested under the deprecated gate and the
  // isWriter check; it is not rendered unconditionally.
  assert.match(
    incidentsSrc,
    /\{commentComposerDeprecated \? \([\s\S]*?\) : \(\s*isWriter && \([\s\S]*?<form onSubmit=\{submitComment\}/s
  );
});

test("comment list, edit, and delete controls stay available in both flag states", () => {
  assert.match(incidentsSrc, /\.listIncidentComments\(/);
  assert.match(incidentsSrc, /comments\.map\(\(c\) =>/);
  assert.match(incidentsSrc, /submitEdit/);
  assert.match(incidentsSrc, /removeComment\(c\.id\)/);
  assert.match(incidentsSrc, />\s*Edit\s*</);
  assert.match(incidentsSrc, />\s*Delete\s*</);
  // The deprecation gate does not hide the whole comments section.
  assert.doesNotMatch(incidentsSrc, /if \(commentComposerDeprecated\) \{\s*return \(/);
});

test("comment API methods and types stay intact (R0/R1, not removal)", () => {
  assert.match(apiSrc, /listIncidentComments:/);
  assert.match(apiSrc, /createIncidentComment:/);
  assert.match(apiSrc, /patchIncidentComment:/);
  assert.match(apiSrc, /deleteIncidentComment:/);
  assert.match(typesSrc, /export interface IncidentComment \{/);
});

test("deprecation surface introduces no XSS sink", () => {
  assert.doesNotMatch(incidentsSrc, /dangerouslySetInnerHTML/);
});
