/**
 * Regression guards for the M4 anomaly explanation + suppression surface.
 *
 * Assertions are derived from the M4 plan (.claude/plans/ai-first-pivot.md
 * §4 M4) and the backend contract in backend/src/api/anomalies.rs:
 *   1. types.ts carries the explanation fields on AnomalyEvent and the
 *      AnomalySuppressionProposal envelope.
 *   2. api.ts lists suppression proposals via
 *      GET /anomalies/suppression-proposals.
 *   3. The page renders an explanation sub-row distinguishing AI-generated
 *      explanations (model + confidence) from deterministic fallbacks.
 *   4. The page shows pending suppression proposals with inline approve /
 *      reject, gated to writers (owner/admin) — never auto-executed.
 *
 * Run from frontend/:  npm test   (node --test, no extra dependencies)
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const frontendDir = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  ".."
);

const anomaliesPage = fs.readFileSync(
  path.join(frontendDir, "src/app/dashboard/anomalies/page.tsx"),
  "utf-8"
);
const apiSource = fs.readFileSync(
  path.join(frontendDir, "src/lib/api.ts"),
  "utf-8"
);
const typesSource = fs.readFileSync(
  path.join(frontendDir, "src/lib/types.ts"),
  "utf-8"
);

test("AnomalyEvent type carries the explanation fields", () => {
  const iface = typesSource.match(/export interface AnomalyEvent \{([\s\S]*?)\n\}/);
  assert.ok(iface, "AnomalyEvent interface not found in types.ts");
  const body = iface[1];
  for (const field of [
    "explanation: string | null",
    "explanation_model: string | null",
    "explanation_confidence: number | null",
    'explanation_source: "deterministic" | "llm" | null',
    "explanation_evidence_hash: string | null",
    "explanation_fallback_reason: string | null",
    "explained_at: string | null",
  ]) {
    assert.ok(body.includes(field), `AnomalyEvent is missing "${field}"`);
  }
});

test("AnomalySuppressionProposal types mirror the backend response", () => {
  const proposal = typesSource.match(
    /export interface AnomalySuppressionProposal \{([\s\S]*?)\n\}/
  );
  assert.ok(proposal, "AnomalySuppressionProposal interface not found");
  for (const field of [
    "monitor_id: number | null",
    "rule_id: number | null",
    "payload: Record<string, unknown>",
    "execution_result: string | null",
    "executed_resource_id: number | null",
  ]) {
    assert.ok(
      proposal[1].includes(field),
      `AnomalySuppressionProposal is missing "${field}"`
    );
  }
  const envelope = typesSource.match(
    /export interface AnomalySuppressionProposalListResponse \{([\s\S]*?)\n\}/
  );
  assert.ok(envelope, "AnomalySuppressionProposalListResponse not found");
  for (const field of ["items", "total", "limit", "offset"]) {
    assert.ok(
      envelope[1].includes(field),
      `proposal envelope is missing "${field}"`
    );
  }
});

test("api.ts lists suppression proposals from the backend endpoint", () => {
  assert.ok(
    /listAnomalySuppressionProposals:\s*\(params: \{/.test(apiSource),
    "listAnomalySuppressionProposals helper not found in api.ts"
  );
  assert.ok(
    /request<AnomalySuppressionProposalListResponse>\(\s*`\/anomalies\/suppression-proposals/.test(
      apiSource
    ),
    "proposal helper must hit /anomalies/suppression-proposals"
  );
});

test("page renders explanation rows with an AI / fallback distinction", () => {
  assert.ok(
    anomaliesPage.includes("event.explanation_source === \"llm\""),
    "page must branch on explanation_source"
  );
  assert.ok(
    anomaliesPage.includes("AI explanation"),
    "page must label LLM explanations as AI explanations"
  );
  assert.ok(
    anomaliesPage.includes("Deterministic fallback"),
    "page must label deterministic explanations as fallbacks"
  );
  assert.ok(
    anomaliesPage.includes("explanation_model") &&
      anomaliesPage.includes("explanation_confidence"),
    "LLM explanations must surface model and confidence"
  );
  assert.ok(
    anomaliesPage.includes("explanation_fallback_reason"),
    "fallbacks must surface the reason the LLM was unavailable"
  );
});

test("page shows pending suppression proposals with writer-gated approve/reject", () => {
  assert.ok(
    anomaliesPage.includes("Suppression proposals"),
    "page must render a Suppression proposals section"
  );
  assert.ok(
    /listAnomalySuppressionProposals\(\{\s*status:\s*"pending"/.test(
      anomaliesPage
    ),
    "page must fetch only pending proposals for the approval queue"
  );
  assert.ok(
    anomaliesPage.includes("approveAgentAction") &&
      anomaliesPage.includes("rejectAgentAction"),
    "decisions must reuse the agent-proposed-actions approve/reject flow"
  );
  assert.ok(
    /isWriter[\s\S]{0,400}decideProposal/.test(anomaliesPage),
    "approve/reject controls must be gated behind the writer (owner/admin) check"
  );
  assert.ok(
    anomaliesPage.includes("Owner or admin approval required"),
    "non-writers must see the approval-required notice instead of buttons"
  );
});
