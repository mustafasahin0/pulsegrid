/**
 * Regression guard for the copilot routing-rule intents
 * (`create_routing_rule`, `update_routing_rule`). The
 * `describeResult` helper is extracted verbatim from
 * `src/components/copilot-command-bar.tsx`, transpiled with the
 * repo's typescript devDep, and executed; the type contract is
 * checked at source level.
 *
 * Covered paths:
 *   1. describeResult names the created/updated rule
 *   2. describeResult falls back gracefully when the row is absent
 *   3. types.ts CopilotDraft / CopilotExecuteResponse cover both new
 *      kinds, incl. the `routing_rule` response row and the
 *      emails/webhook-only draft shape
 *   4. the routing editor page is untouched by the intent work
 *      (manual channel picker and catch-all creation stay live)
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
const routingSrc = read("src/app/dashboard/routing/page.tsx");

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

test("describeResult names created and updated routing rules", () => {
  assert.equal(
    describeResult({
      kind: "create_routing_rule",
      routing_rule: { name: "Critical email" },
    }),
    'Routing rule "Critical email" created.'
  );
  assert.equal(
    describeResult({
      kind: "update_routing_rule",
      routing_rule: { name: "Critical email" },
    }),
    'Routing rule "Critical email" updated.'
  );
});

test("describeResult falls back when routing_rule rows are absent", () => {
  assert.equal(
    describeResult({ kind: "create_routing_rule" }),
    "Routing rule created."
  );
  assert.equal(
    describeResult({ kind: "update_routing_rule" }),
    "Routing rule updated."
  );
});

test("types.ts covers the routing-rule kinds and response row", () => {
  for (const kind of ["create_routing_rule", "update_routing_rule"]) {
    assert.ok(typesSrc.includes(`"${kind}"`), `kind union missing ${kind}`);
  }
  assert.ok(
    typesSrc.includes("routing_rule?: RoutingRule | null;"),
    "response field missing routing_rule"
  );
  for (const decl of [
    "export interface CopilotCreateRoutingRuleDraft",
    "export interface CopilotUpdateRoutingRuleDraft",
  ]) {
    assert.ok(typesSrc.includes(decl), `types.ts missing ${decl}`);
  }
  for (const member of [
    "| CopilotCreateRoutingRuleDraft",
    "| CopilotUpdateRoutingRuleDraft",
  ]) {
    assert.ok(typesSrc.includes(member), `CopilotDraft union missing ${member}`);
  }
  // Create drafts require a destination channel; update drafts allow
  // explicit null filters to clear them.
  const createDraft = typesSrc.slice(
    typesSrc.indexOf("export interface CopilotCreateRoutingRuleDraft"),
    typesSrc.indexOf("export interface CopilotUpdateRoutingRuleDraft")
  );
  assert.ok(createDraft.includes('target_channel: "email" | "webhook";'));
  const updateDraft = typesSrc.slice(
    typesSrc.indexOf("export interface CopilotUpdateRoutingRuleDraft"),
    typesSrc.indexOf("export type CopilotDraft")
  );
  assert.ok(updateDraft.includes("match_severity?: string | null;"));
  assert.ok(updateDraft.includes("match_tag?: string | null;"));
});

test("routing editor keeps its manual form", () => {
  assert.ok(
    routingSrc.includes("target_config"),
    "manual routing editor was unexpectedly changed"
  );
});

test("command bar has no dangerouslySetInnerHTML sink", () => {
  assert.ok(!barSrc.includes("dangerouslySetInnerHTML"));
});
