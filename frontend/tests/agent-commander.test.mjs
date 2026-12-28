/**
 * Regression tests for the M3 AI commander view (frontend/src/lib/agent-commander.ts
 * + the component wiring). Pure helpers are compiled with the repo's typescript
 * devDep and executed, like browser-steps.test.mjs; the component/incidents-page
 * wiring is checked at string level (no DOM harness in this repo).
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

const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "pulsegrid-agent-commander-"));
after(() => fs.rmSync(tmpDir, { recursive: true, force: true }));

const compiled = ts.transpileModule(
  fs.readFileSync(path.join(frontendDir, "src", "lib", "agent-commander.ts"), "utf8"),
  {
    fileName: "agent-commander.ts",
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
    },
  }
);
fs.writeFileSync(path.join(tmpDir, "agent-commander.js"), compiled.outputText);
const { ACTION_LABELS, describeProposalPayload } = createRequire(import.meta.url)(
  path.join(tmpDir, "agent-commander.js")
);

const read = (rel) => fs.readFileSync(path.join(frontendDir, rel), "utf8");

test("ACTION_LABELS covers all eight proposal types the backend emits", () => {
  for (const type of [
    "acknowledge_incident",
    "post_incident_update",
    "propose_silence",
    "propose_escalation",
    "propose_assignment",
    "propose_resolution",
    "create_action_item",
    "attach_runbook",
  ]) {
    assert.equal(typeof ACTION_LABELS[type], "string");
    assert.ok(ACTION_LABELS[type].length > 0);
  }
});

test("describeProposalPayload describes silence duration and falls back", () => {
  assert.equal(
    describeProposalPayload("propose_silence", { minutes: 60 }),
    "Silence for 60 minutes"
  );
  assert.equal(
    describeProposalPayload("propose_silence", {}),
    "Silence monitor alerts"
  );
});

test("describeProposalPayload describes escalation policy and assignment role", () => {
  assert.equal(
    describeProposalPayload("propose_escalation", { escalation_policy_id: 7 }),
    "Advance to the next escalation step (policy 7)"
  );
  assert.equal(
    describeProposalPayload("propose_assignment", { user_id: 42, role: "commander" }),
    "Assign user 42 as commander"
  );
  assert.equal(
    describeProposalPayload("propose_assignment", { user_id: 42 }),
    "Assign user 42 as commander"
  );
});

test("describeProposalPayload handles resolution, runbook, action item, and unknown types", () => {
  assert.equal(
    describeProposalPayload("propose_resolution", {}),
    "Mark the incident resolved"
  );
  assert.equal(
    describeProposalPayload("attach_runbook", { runbook_id: 3 }),
    "Attach runbook 3"
  );
  assert.equal(
    describeProposalPayload("create_action_item", { title: "Rotate keys" }),
    "Action item: Rotate keys"
  );
  assert.equal(describeProposalPayload("create_action_item", {}), "Create a follow-up action item");
  assert.equal(describeProposalPayload("post_incident_update", {}), "Post incident update");
  assert.equal(describeProposalPayload("some_future_type", {}), "some_future_type");
});

test("commander component wires list + detail + approve/reject and gates decisions on canWrite", () => {
  const src = read(path.join("src", "components", "agent-commander.tsx"));
  assert.match(src, /api\.listIncidentInvestigations\(incidentId, 1\)/);
  assert.match(src, /api\.getAgentInvestigation\(latest\.id\)/);
  assert.match(src, /api\.approveAgentAction\(action\.id\)/);
  assert.match(src, /api\.rejectAgentAction\(action\.id, reasons\[action\.id\]\)/);
  assert.match(src, /isPending && canWrite/);
  assert.match(src, /REASON_MAX = 500/);
  assert.match(src, /describeProposalPayload\(action\.action_type, action\.payload\)/);
});

test("incidents page mounts the commander view in the selected detail pane", () => {
  const src = read(path.join("src", "app", "dashboard", "incidents", "page.tsx"));
  assert.match(src, /import \{ AgentCommander \} from "\@\/components\/agent-commander";/);
  assert.match(src, /<AgentCommander incidentId=\{selected\.id\} canWrite=\{isWriter\} \/>/);
});
