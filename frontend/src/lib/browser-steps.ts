/**
 * Pure helpers for the V18 browser-step editor.
 *
 * Kept dependency-free (no React, no fetch) so the node test suite can
 * transpile and execute this module directly, mirroring the backend's
 * `app.core.browser_steps` invariants: at most 10 steps, first step
 * must be `goto`, wait steps take exactly one of selector/ms, and a
 * literal "***" fill value is the masked placeholder, never a value.
 */
import type {
  BrowserStep,
  BrowserStepAction,
} from "./types";

export const MAX_BROWSER_STEPS = 10;
export const FILL_VALUE_MASK = "***";
export const MIN_STEP_TIMEOUT_MS = 100;
export const MAX_STEP_TIMEOUT_MS = 30000;

export const BROWSER_STEP_ACTIONS: BrowserStepAction[] = [
  "goto",
  "click",
  "fill",
  "assert_text",
  "assert_visible",
  "wait",
];

/** Blank step of *action* with the backend's defaults, ready to edit. */
export function emptyStepForAction(action: BrowserStepAction): BrowserStep {
  const base = { name: "", timeout_ms: 10000 } as const;
  switch (action) {
    case "goto":
      return { ...base, action, url: "" };
    case "click":
      return { ...base, action, selector: "" };
    case "fill":
      return { ...base, action, selector: "", value: "" };
    case "assert_text":
      return { ...base, action, selector: null, text: "" };
    case "assert_visible":
      return { ...base, action, selector: "" };
    case "wait":
      return { ...base, action, selector: null, ms: null };
  }
}

function isNonEmptyString(value: unknown): value is string {
  return typeof value === "string" && value.trim().length > 0;
}

/**
 * Client-side mirror of the backend's step validation. Returns a list
 * of human-readable problems (empty when the list is submittable);
 * the backend remains the authority.
 */
export function validateBrowserSteps(
  steps: BrowserStep[],
  timeoutMs: number,
): string[] {
  const problems: string[] = [];
  if (steps.length === 0) {
    problems.push("Add at least one step (the first must be a goto).");
    return problems;
  }
  if (steps.length > MAX_BROWSER_STEPS) {
    problems.push(`At most ${MAX_BROWSER_STEPS} steps are supported.`);
  }
  if (steps[0]?.action !== "goto") {
    problems.push("The first step must be a goto step.");
  }
  steps.forEach((step, index) => {
    const where = `Step ${index + 1} (${step.action})`;
    if (!isNonEmptyString(step.name)) {
      problems.push(`${where}: name is required.`);
    }
    if (
      !Number.isFinite(step.timeout_ms) ||
      step.timeout_ms < MIN_STEP_TIMEOUT_MS ||
      step.timeout_ms > MAX_STEP_TIMEOUT_MS
    ) {
      problems.push(
        `${where}: timeout_ms must be between ${MIN_STEP_TIMEOUT_MS} and ${MAX_STEP_TIMEOUT_MS}.`,
      );
    }
    if (step.timeout_ms > timeoutMs) {
      problems.push(`${where}: timeout_ms must not exceed the monitor timeout.`);
    }
    switch (step.action) {
      case "goto":
        if (!isNonEmptyString(step.url)) problems.push(`${where}: URL is required.`);
        break;
      case "click":
      case "assert_visible":
        if (!isNonEmptyString(step.selector)) problems.push(`${where}: selector is required.`);
        break;
      case "fill":
        if (!isNonEmptyString(step.selector)) problems.push(`${where}: selector is required.`);
        if (!isNonEmptyString(step.value)) problems.push(`${where}: value is required.`);
        else if (step.value === FILL_VALUE_MASK) {
          problems.push(`${where}: value cannot be the masked placeholder "***".`);
        }
        break;
      case "assert_text":
        if (!isNonEmptyString(step.text)) problems.push(`${where}: text is required.`);
        break;
      case "wait":
        if ((step.selector === null) === (step.ms === null)) {
          problems.push(`${where}: set exactly one of selector or ms.`);
        }
        if (step.ms !== null && (step.ms < 100 || step.ms > 30000)) {
          problems.push(`${where}: ms must be between 100 and 30000.`);
        }
        break;
    }
  });
  return problems;
}

/** Return a copy of *steps* with the item at *from* moved to *to*. */
export function moveStep(
  steps: BrowserStep[],
  from: number,
  to: number,
): BrowserStep[] {
  const next = [...steps];
  const [moved] = next.splice(from, 1);
  next.splice(to, 0, moved);
  return next;
}

/** The URL of the first goto step (the monitor's start URL), if any. */
export function firstGotoUrl(steps: BrowserStep[]): string | null {
  const first = steps.find((step) => step.action === "goto");
  return first?.action === "goto" && first.url ? first.url : null;
}
