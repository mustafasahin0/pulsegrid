/**
 * Regression guard for the copilot authoring intents
 * (`create_runbook`, `create_slo`, `create_sla_policy`,
 * `post_incident_comment`). The `describeResult` helper is extracted
 * verbatim from `src/components/copilot-command-bar.tsx`, transpiled
 * with the repo's typescript devDep, and executed; the type/API
 * contract is checked at source level.
 *
 * Covered paths:
 *   1. describeResult renders a named message for all four kinds
 *      (runbook/SLO by name, SLA by severity, comment by incident id)
 *   2. describeResult falls back gracefully when rows are absent
 *   3. types.ts CopilotDraft / CopilotExecuteResponse cover the four
 *      new kinds, incl. runbook/slo/sla_policy/incident_comment
 *   4. api.ts createCopilotCommand still posts {prompt} to
 *      /copilot/commands (prompt-only; drafts stay server-side)
 *   5. no dangerouslySetInnerHTML in the command bar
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

const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "pulsegrid-copilot-"));
after(() => fs.rmSync(tmpDir, { recursive: true, force: true }));

const read = (rel) => fs.readFileSync(path.join(frontendDir, rel), "utf8");
const barSrc = read("src/components/copilot-command-bar.tsx");
const typesSrc = read("src/lib/types.ts");
const apiSrc = read("src/lib/api.ts");

// Extract `function describeResult(...)` verbatim via brace matching
// (template-literal interpolations are balanced brace pairs, so a
// naive depth counter lands on the true closing brace).
const marker = "function describeResult(";
const start = barSrc.indexOf(marker);
assert.notEqual(start, -1, "describeResult not found in command bar");
const open = barSrc.indexOf("{", start);
let depth = 0;
let end = -1;
for (let i = open; i < barSrc.length; i += 1) {
  if (barSrc[i] === "{") depth += 1;
  else if (barSrc[i] === "}") {
    depth -= 1;
    if (depth === 0) {
      end = i + 1;
      break;
    }
  }
}
assert.notEqual(end, -1, "describeResult closing brace not found");
const extracted = barSrc.slice(start, end);
assert.ok(
  barSrc.includes(extracted),
  "extracted describeResult must be a verbatim substring of the component"
);
const compiled = ts.transpileModule(`export ${extracted}`, {
  fileName: "describe-result.ts",
  compilerOptions: {
    module: ts.ModuleKind.CommonJS,
    target: ts.ScriptTarget.ES2022,
  },
});
fs.writeFileSync(path.join(tmpDir, "describe-result.js"), compiled.outputText);
const { describeResult } = createRequire(import.meta.url)(
  path.join(tmpDir, "describe-result.js")
);

test("describeResult names the created authoring resources", () => {
  assert.equal(
    describeResult({ kind: "create_runbook", runbook: { name: "Restart Postgres" } }),
    'Runbook "Restart Postgres" created.'
  );
  assert.equal(
    describeResult({ kind: "create_slo", slo: { name: "Checkout availability" } }),
    'SLO "Checkout availability" created.'
  );
  assert.equal(
    describeResult({ kind: "create_sla_policy", sla_policy: { severity: "critical" } }),
    "SLA policy for critical created."
  );
  assert.equal(
    describeResult({
      kind: "post_incident_comment",
      incident_comment: { incident_id: 42 },
    }),
    "Comment posted on incident #42."
  );
});

test("describeResult falls back when authoring rows are absent", () => {
  assert.equal(describeResult({ kind: "create_runbook" }), "Runbook created.");
  assert.equal(describeResult({ kind: "create_slo" }), "SLO created.");
  assert.equal(describeResult({ kind: "create_sla_policy" }), "SLA policy created.");
  assert.equal(
    describeResult({ kind: "post_incident_comment" }),
    "Comment posted."
  );
});

test("types.ts covers the four authoring kinds and response rows", () => {
  for (const kind of [
    "create_runbook",
    "create_slo",
    "create_sla_policy",
    "post_incident_comment",
  ]) {
    assert.ok(typesSrc.includes(`"${kind}"`), `kind union missing ${kind}`);
  }
  for (const field of [
    "runbook?: Runbook | null;",
    "slo?: SloTarget | null;",
    "sla_policy?: SlaPolicy | null;",
    "incident_comment?: IncidentComment | null;",
  ]) {
    assert.ok(typesSrc.includes(field), `response field missing ${field}`);
  }
  for (const decl of [
    "export interface CopilotCreateRunbookDraft",
    "export interface CopilotCreateSloDraft",
    "export interface CopilotCreateSlaPolicyDraft",
    "export interface CopilotPostIncidentCommentDraft",
  ]) {
    assert.ok(typesSrc.includes(decl), `types.ts missing ${decl}`);
  }
  for (const member of [
    "| CopilotCreateRunbookDraft",
    "| CopilotCreateSloDraft",
    "| CopilotCreateSlaPolicyDraft",
    "| CopilotPostIncidentCommentDraft",
  ]) {
    assert.ok(typesSrc.includes(member), `CopilotDraft union missing ${member}`);
  }
});

test("api.ts createCopilotCommand posts the prompt unchanged", () => {
  assert.ok(apiSrc.includes('request<CopilotExecuteResponse>("/copilot/commands"'));
  assert.ok(apiSrc.includes('body: JSON.stringify({ prompt })'));
});

test("command bar has no dangerouslySetInnerHTML sink", () => {
  assert.ok(!barSrc.includes("dangerouslySetInnerHTML"));
});
