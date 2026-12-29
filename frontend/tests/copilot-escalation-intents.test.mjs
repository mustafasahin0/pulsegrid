/**
 * Regression guard for the copilot escalation-policy intents
 * (`create_escalation_policy`, `update_escalation_policy`). The
 * `describeResult` helper is extracted verbatim from
 * `src/components/copilot-command-bar.tsx`, transpiled with the
 * repo's typescript devDep, and executed; the type contract is
 * checked at source level.
 *
 * Covered paths:
 *   1. describeResult names the created/updated policy (name + step
 *      count for create, name for update)
 *   2. describeResult falls back gracefully when the row is absent
 *   3. types.ts CopilotDraft / CopilotExecuteResponse cover both new
 *      kinds, incl. the `escalation_policy` response row and the
 *      channel-locator step draft shape
 *   4. the escalations editor page is untouched by the intent work
 *      (it keeps its manual channel picker)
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
const escalationsSrc = read("src/app/dashboard/escalations/page.tsx");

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

test("describeResult names created and updated escalation policies", () => {
  assert.equal(
    describeResult({
      kind: "create_escalation_policy",
      escalation_policy: { name: "Primary on-call", steps: [{}, {}, {}] },
    }),
    'Escalation policy "Primary on-call" created with 3 step(s).'
  );
  assert.equal(
    describeResult({
      kind: "update_escalation_policy",
      escalation_policy: { name: "Primary on-call" },
    }),
    'Escalation policy "Primary on-call" updated.'
  );
});

test("describeResult falls back when escalation_policy rows are absent", () => {
  assert.equal(
    describeResult({ kind: "create_escalation_policy" }),
    "Escalation policy created."
  );
  assert.equal(
    describeResult({ kind: "update_escalation_policy" }),
    "Escalation policy updated."
  );
});

test("types.ts covers the escalation-policy kinds and response row", () => {
  for (const kind of ["create_escalation_policy", "update_escalation_policy"]) {
    assert.ok(typesSrc.includes(`"${kind}"`), `kind union missing ${kind}`);
  }
  assert.ok(
    typesSrc.includes("escalation_policy?: EscalationPolicy | null;"),
    "response field missing escalation_policy"
  );
  for (const decl of [
    "export interface CopilotEscalationStepDraft",
    "export interface CopilotCreateEscalationPolicyDraft",
    "export interface CopilotUpdateEscalationPolicyDraft",
  ]) {
    assert.ok(typesSrc.includes(decl), `types.ts missing ${decl}`);
  }
  for (const member of [
    "| CopilotCreateEscalationPolicyDraft",
    "| CopilotUpdateEscalationPolicyDraft",
  ]) {
    assert.ok(typesSrc.includes(member), `CopilotDraft union missing ${member}`);
  }
  // Step drafts carry the channel locator xor pair, not the resolved id
  // only: both locators are part of the draft contract.
  const stepDraft = typesSrc.slice(
    typesSrc.indexOf("export interface CopilotEscalationStepDraft"),
    typesSrc.indexOf("export interface CopilotCreateEscalationPolicyDraft")
  );
  assert.ok(stepDraft.includes("alert_channel_id?: number;"));
  assert.ok(stepDraft.includes("channel_type?: string;"));
  assert.ok(stepDraft.includes("delay_minutes?: number;"));
});

test("escalations editor keeps its manual channel picker", () => {
  assert.ok(
    escalationsSrc.includes("channelTypeLabel"),
    "manual escalations editor was unexpectedly changed"
  );
});

test("command bar has no dangerouslySetInnerHTML sink", () => {
  assert.ok(!barSrc.includes("dangerouslySetInnerHTML"));
});
