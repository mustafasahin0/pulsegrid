/**
 * Regression guard for the copilot service-discovery intents
 * (`create_service`, `update_service`). The `describeResult` helper
 * is extracted verbatim from `src/components/copilot-command-bar.tsx`,
 * transpiled with the repo's typescript devDep, and executed; the
 * type contract is checked at source level.
 *
 * Covered paths:
 *   1. describeResult names the created/updated service (incl. slug)
 *   2. describeResult falls back gracefully when the row is absent
 *   3. types.ts CopilotDraft / CopilotExecuteResponse cover both new
 *      kinds, incl. the `service` response row and the clearable
 *      (string | null) update-draft shape
 *   4. the services editor page is untouched by the intent work
 *      (manual create/update forms stay live)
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
const servicesSrc = read("src/app/dashboard/services/page.tsx");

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

test("describeResult names created and updated services", () => {
  assert.equal(
    describeResult({
      kind: "create_service",
      service: { name: "Payments API", slug: "payments-api" },
    }),
    'Created service "Payments API" (slug "payments-api").'
  );
  assert.equal(
    describeResult({
      kind: "update_service",
      service: { name: "Payments Platform" },
    }),
    'Updated service "Payments Platform".'
  );
});

test("describeResult falls back when service rows are absent", () => {
  assert.equal(describeResult({ kind: "create_service" }), "Service created.");
  assert.equal(describeResult({ kind: "update_service" }), "Service updated.");
});

test("types.ts covers the service kinds and response row", () => {
  for (const kind of ["create_service", "update_service"]) {
    assert.ok(typesSrc.includes(`"${kind}"`), `kind union missing ${kind}`);
  }
  assert.ok(
    typesSrc.includes("service?: Service | null;"),
    "response field missing service"
  );
  for (const decl of [
    "export interface CopilotCreateServiceDraft",
    "export interface CopilotUpdateServiceDraft",
  ]) {
    assert.ok(typesSrc.includes(decl), `types.ts missing ${decl}`);
  }
  for (const member of [
    "| CopilotCreateServiceDraft",
    "| CopilotUpdateServiceDraft",
  ]) {
    assert.ok(typesSrc.includes(member), `CopilotDraft union missing ${member}`);
  }
  // Create drafts link monitors; update drafts allow explicit nulls
  // to clear owner_email / repo_url / description.
  const createDraft = typesSrc.slice(
    typesSrc.indexOf("export interface CopilotCreateServiceDraft"),
    typesSrc.indexOf("export interface CopilotUpdateServiceDraft")
  );
  assert.ok(createDraft.includes("monitor_ids?: number[];"));
  assert.ok(createDraft.includes("tier?: ServiceTier;"));
  const updateDraft = typesSrc.slice(
    typesSrc.indexOf("export interface CopilotUpdateServiceDraft"),
    typesSrc.indexOf("export type CopilotDraft")
  );
  assert.ok(updateDraft.includes("owner_email?: string | null;"));
  assert.ok(updateDraft.includes("repo_url?: string | null;"));
  assert.ok(updateDraft.includes("description?: string | null;"));
});

test("services editor keeps its manual forms", () => {
  assert.ok(
    servicesSrc.includes("api.createService"),
    "manual service create form was unexpectedly changed"
  );
  assert.ok(
    servicesSrc.includes("owner_email"),
    "manual service owner form was unexpectedly changed"
  );
});

test("command bar has no dangerouslySetInnerHTML sink", () => {
  assert.ok(!barSrc.includes("dangerouslySetInnerHTML"));
});
