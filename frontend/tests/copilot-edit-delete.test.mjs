/**
 * Regression guard for the copilot edit/delete intents
 * (`update_monitor`, `delete_monitor`, `update_heartbeat`,
 * `delete_heartbeat`, `patch_maintenance`, `delete_maintenance`).
 * The `describeResult` helper is extracted verbatim from
 * `src/components/copilot-command-bar.tsx`, transpiled with the
 * repo's typescript devDep, and executed; the type/API contract is
 * checked at source level.
 *
 * Covered paths:
 *   1. describeResult renders a named message for all 12 kinds
 *      (updates use the returned row; deletes use deleted_name)
 *   2. describeResult falls back gracefully when rows/names are absent
 *   3. types.ts CopilotDraft / CopilotExecuteResponse cover the six
 *      new kinds, incl. deleted_id/deleted_name and the draft targets
 *   4. api.ts createCopilotCommand still posts {prompt} to
 *      /copilot/commands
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

test("describeResult names updated rows and deleted resources", () => {
  assert.equal(
    describeResult({ kind: "update_monitor", monitor: { name: "api" } }),
    'Monitor "api" updated.'
  );
  assert.equal(
    describeResult({ kind: "delete_monitor", deleted_name: "api" }),
    'Monitor "api" deleted.'
  );
  assert.equal(
    describeResult({ kind: "update_heartbeat", heartbeat: { name: "nightly" } }),
    'Heartbeat "nightly" updated.'
  );
  assert.equal(
    describeResult({ kind: "delete_heartbeat", deleted_name: "nightly" }),
    'Heartbeat "nightly" deleted.'
  );
  assert.equal(
    describeResult({
      kind: "patch_maintenance",
      maintenance_window: { title: "Deploy window" },
    }),
    'Maintenance window "Deploy window" updated.'
  );
  assert.equal(
    describeResult({ kind: "delete_maintenance", deleted_name: "Deploy window" }),
    'Maintenance window "Deploy window" deleted.'
  );
});

test("describeResult falls back when rows and names are absent", () => {
  assert.equal(describeResult({ kind: "update_monitor" }), "Monitor updated.");
  assert.equal(describeResult({ kind: "delete_monitor" }), "Monitor deleted.");
  assert.equal(describeResult({ kind: "update_heartbeat" }), "Heartbeat updated.");
  assert.equal(describeResult({ kind: "delete_heartbeat" }), "Heartbeat deleted.");
  assert.equal(
    describeResult({ kind: "patch_maintenance" }),
    "Maintenance window updated."
  );
  assert.equal(
    describeResult({ kind: "delete_maintenance" }),
    "Maintenance window deleted."
  );
});

test("describeResult still covers the original six kinds", () => {
  assert.equal(
    describeResult({ kind: "monitor", monitor: { name: "api" } }),
    'Monitor "api" created.'
  );
  assert.equal(
    describeResult({ kind: "heartbeat", heartbeat: { name: "nightly" } }),
    'Heartbeat "nightly" created.'
  );
  assert.equal(
    describeResult({
      kind: "maintenance",
      maintenance_window: { title: "Deploy" },
    }),
    'Maintenance window "Deploy" created.'
  );
  assert.equal(
    describeResult({ kind: "silence", silence: { name: "release" } }),
    'Silence "release" created.'
  );
  assert.equal(
    describeResult({ kind: "search", query: "open incidents" }),
    'Search for "open incidents".'
  );
  assert.equal(describeResult({ kind: "navigate" }), "Navigating…");
});

test("types.ts covers the six edit/delete kinds and delete fields", () => {
  for (const kind of [
    "update_monitor",
    "delete_monitor",
    "update_heartbeat",
    "delete_heartbeat",
    "patch_maintenance",
    "delete_maintenance",
  ]) {
    assert.ok(typesSrc.includes(`"${kind}"`), `kind union missing ${kind}`);
  }
  assert.ok(typesSrc.includes("deleted_id?: number | null;"));
  assert.ok(typesSrc.includes("deleted_name?: string | null;"));
  for (const decl of [
    "export interface CopilotUpdateMonitorDraft",
    "export interface CopilotUpdateHeartbeatDraft",
    "export interface CopilotPatchMaintenanceDraft",
    "export type CopilotDeleteDraft",
    "export interface CopilotTargetFields",
  ]) {
    assert.ok(typesSrc.includes(decl), `types.ts missing ${decl}`);
  }
  assert.ok(typesSrc.includes("| CopilotUpdateMonitorDraft"));
  assert.ok(typesSrc.includes("| CopilotUpdateHeartbeatDraft"));
  assert.ok(typesSrc.includes("| CopilotPatchMaintenanceDraft"));
  assert.ok(typesSrc.includes("| CopilotDeleteDraft"));
});

test("api.ts createCopilotCommand posts the prompt unchanged", () => {
  assert.ok(apiSrc.includes('request<CopilotExecuteResponse>("/copilot/commands"'));
  assert.ok(apiSrc.includes('body: JSON.stringify({ prompt })'));
});

test("command bar has no dangerouslySetInnerHTML sink", () => {
  assert.ok(!barSrc.includes("dangerouslySetInnerHTML"));
});
