/**
 * Pure helpers for the M3 AI commander view. Kept free of React/DOM so
 * the proposal rendering rules are unit-testable with plain node --test
 * (see frontend/tests/agent-commander.test.mjs).
 */

/** Human-readable labels for the proposal types the backend can emit. */
export const ACTION_LABELS: Record<string, string> = {
  acknowledge_incident: "Acknowledge incident",
  post_incident_update: "Post incident update",
  propose_silence: "Silence monitor alerts",
  propose_escalation: "Escalate incident",
  propose_assignment: "Assign incident commander",
  propose_resolution: "Resolve incident",
  create_action_item: "Create action item",
  attach_runbook: "Attach runbook",
};

/** Human-readable payload summary for the proposal types the backend emits. */
export function describeProposalPayload(
  actionType: string,
  payload: Record<string, unknown>
): string {
  const num = (key: string) =>
    typeof payload[key] === "number" ? String(payload[key]) : null;
  switch (actionType) {
    case "propose_silence": {
      const minutes = num("minutes");
      return minutes ? `Silence for ${minutes} minutes` : "Silence monitor alerts";
    }
    case "propose_escalation":
      return num("escalation_policy_id")
        ? `Advance to the next escalation step (policy ${num("escalation_policy_id")})`
        : "Advance to the next escalation step";
    case "propose_assignment":
      return num("user_id")
        ? `Assign user ${num("user_id")} as ${String(payload.role ?? "commander")}`
        : "Assign a commander";
    case "propose_resolution":
      return "Mark the incident resolved";
    case "acknowledge_incident":
      return "Mark the incident acknowledged";
    case "attach_runbook":
      return num("runbook_id") ? `Attach runbook ${num("runbook_id")}` : "Attach a runbook";
    case "create_action_item":
      return typeof payload.title === "string" && payload.title
        ? `Action item: ${payload.title}`
        : "Create a follow-up action item";
    default:
      return ACTION_LABELS[actionType] ?? actionType;
  }
}
