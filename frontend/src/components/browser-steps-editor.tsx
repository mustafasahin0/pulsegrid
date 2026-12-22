"use client";

import { useState } from "react";
import { ArrowDown, ArrowUp, Plus, Trash2 } from "lucide-react";

import { inputCls, labelCls, secondaryBtnCls } from "@/components/modal";
import {
  BROWSER_STEP_ACTIONS,
  MAX_BROWSER_STEPS,
  emptyStepForAction,
  moveStep,
  validateBrowserSteps,
} from "@/lib/browser-steps";
import type { BrowserStep, BrowserStepAction } from "@/lib/types";

function parseOptionalInt(raw: string): number | null {
  const trimmed = raw.trim();
  if (trimmed === "") return null;
  const parsed = Number.parseInt(trimmed, 10);
  return Number.isNaN(parsed) ? null : parsed;
}

export function BrowserStepsEditor({
  steps,
  timeoutMs,
  onChange,
}: {
  steps: BrowserStep[];
  /** Monitor timeout (ms); each step timeout must not exceed it. */
  timeoutMs: number;
  onChange: (steps: BrowserStep[]) => void;
}) {
  const [newAction, setNewAction] = useState<BrowserStepAction>("click");
  const problems = validateBrowserSteps(steps, timeoutMs);

  function replaceStep(index: number, step: BrowserStep) {
    onChange(steps.map((s, i) => (i === index ? step : s)));
  }

  function setCommon(
    index: number,
    patch: Partial<Pick<BrowserStep, "name" | "timeout_ms">>,
  ) {
    replaceStep(index, { ...steps[index], ...patch });
  }

  function setAction(index: number, action: BrowserStepAction) {
    if (index === 0) return; // First step is locked to goto.
    const fresh = emptyStepForAction(action);
    replaceStep(index, {
      ...fresh,
      name: steps[index].name,
      timeout_ms: steps[index].timeout_ms,
    });
  }

  function addStep() {
    if (steps.length >= MAX_BROWSER_STEPS) return;
    onChange([...steps, emptyStepForAction(newAction)]);
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className={labelCls}>Browser steps</span>
        <span className="text-xs text-zinc-500">
          {steps.length}/{MAX_BROWSER_STEPS} steps · first step must be a goto
        </span>
      </div>
      {steps.map((step, index) => (
        <div
          key={`${index}-${step.action}`}
          className="space-y-3 rounded-xl border border-zinc-800 bg-zinc-950/60 p-4"
        >
          <div className="flex flex-wrap items-end gap-2">
            <div className="w-40">
              <label className={labelCls} htmlFor={`bs-action-${index}`}>
                Action
              </label>
              <select
                id={`bs-action-${index}`}
                value={step.action}
                disabled={index === 0}
                onChange={(e) => setAction(index, e.target.value as BrowserStepAction)}
                className={`${inputCls} disabled:cursor-not-allowed disabled:opacity-50`}
              >
                {BROWSER_STEP_ACTIONS.map((action) => (
                  <option key={action} value={action}>
                    {action}
                  </option>
                ))}
              </select>
            </div>
            <div className="min-w-40 flex-1">
              <label className={labelCls} htmlFor={`bs-name-${index}`}>
                Name
              </label>
              <input
                id={`bs-name-${index}`}
                value={step.name}
                onChange={(e) => setCommon(index, { name: e.target.value })}
                placeholder="Load page"
                className={inputCls}
              />
            </div>
            <div className="w-32">
              <label className={labelCls} htmlFor={`bs-timeout-${index}`}>
                Timeout (ms)
              </label>
              <input
                id={`bs-timeout-${index}`}
                type="number"
                min={100}
                max={30000}
                value={step.timeout_ms}
                onChange={(e) => setCommon(index, { timeout_ms: Number(e.target.value) })}
                className={inputCls}
              />
            </div>
            <div className="flex gap-1 pb-1">
              <button
                type="button"
                aria-label={`Move step ${index + 1} up`}
                disabled={index <= 1}
                onClick={() => onChange(moveStep(steps, index, index - 1))}
                className="rounded-md border border-zinc-700 p-1.5 text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:cursor-not-allowed disabled:opacity-40"
              >
                <ArrowUp className="h-4 w-4" />
              </button>
              <button
                type="button"
                aria-label={`Move step ${index + 1} down`}
                disabled={index === 0 || index === steps.length - 1}
                onClick={() => onChange(moveStep(steps, index, index + 1))}
                className="rounded-md border border-zinc-700 p-1.5 text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:cursor-not-allowed disabled:opacity-40"
              >
                <ArrowDown className="h-4 w-4" />
              </button>
              <button
                type="button"
                aria-label={`Remove step ${index + 1}`}
                disabled={steps.length <= 1}
                onClick={() => onChange(steps.filter((_, i) => i !== index))}
                className="rounded-md border border-zinc-700 p-1.5 text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:cursor-not-allowed disabled:opacity-40"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
          </div>

          {step.action === "goto" ? (
            <div>
              <label className={labelCls} htmlFor={`bs-url-${index}`}>
                URL
              </label>
              <input
                id={`bs-url-${index}`}
                type="url"
                value={step.url}
                onChange={(e) => replaceStep(index, { ...step, url: e.target.value })}
                placeholder="https://example.com"
                className={inputCls}
              />
            </div>
          ) : null}
          {step.action === "click" || step.action === "assert_visible" ? (
            <div>
              <label className={labelCls} htmlFor={`bs-selector-${index}`}>
                CSS selector
              </label>
              <input
                id={`bs-selector-${index}`}
                value={step.selector}
                onChange={(e) => replaceStep(index, { ...step, selector: e.target.value })}
                placeholder="#submit"
                className={inputCls}
              />
            </div>
          ) : null}
          {step.action === "fill" ? (
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className={labelCls} htmlFor={`bs-selector-${index}`}>
                  CSS selector
                </label>
                <input
                  id={`bs-selector-${index}`}
                  value={step.selector}
                  onChange={(e) => replaceStep(index, { ...step, selector: e.target.value })}
                  placeholder="#email"
                  className={inputCls}
                />
              </div>
              <div>
                <label className={labelCls} htmlFor={`bs-value-${index}`}>
                  Value
                </label>
                <input
                  id={`bs-value-${index}`}
                  type="password"
                  autoComplete="off"
                  value={step.value}
                  onChange={(e) => replaceStep(index, { ...step, value: e.target.value })}
                  placeholder="Text to type into the field"
                  className={inputCls}
                />
              </div>
            </div>
          ) : null}
          {step.action === "assert_text" ? (
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className={labelCls} htmlFor={`bs-selector-${index}`}>
                  CSS selector (optional)
                </label>
                <input
                  id={`bs-selector-${index}`}
                  value={step.selector ?? ""}
                  onChange={(e) =>
                    replaceStep(index, {
                      ...step,
                      selector: e.target.value.trim() === "" ? null : e.target.value,
                    })
                  }
                  placeholder="Whole page when empty"
                  className={inputCls}
                />
              </div>
              <div>
                <label className={labelCls} htmlFor={`bs-text-${index}`}>
                  Expected text
                </label>
                <input
                  id={`bs-text-${index}`}
                  value={step.text}
                  onChange={(e) => replaceStep(index, { ...step, text: e.target.value })}
                  placeholder="Welcome"
                  className={inputCls}
                />
              </div>
            </div>
          ) : null}
          {step.action === "wait" ? (
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className={labelCls} htmlFor={`bs-selector-${index}`}>
                  Wait for selector (optional)
                </label>
                <input
                  id={`bs-selector-${index}`}
                  value={step.selector ?? ""}
                  onChange={(e) =>
                    replaceStep(index, {
                      ...step,
                      selector: e.target.value.trim() === "" ? null : e.target.value,
                      ms: null,
                    })
                  }
                  placeholder="#results"
                  className={inputCls}
                />
              </div>
              <div>
                <label className={labelCls} htmlFor={`bs-ms-${index}`}>
                  Wait (ms) (optional)
                </label>
                <input
                  id={`bs-ms-${index}`}
                  type="number"
                  min={100}
                  max={30000}
                  value={step.ms ?? ""}
                  onChange={(e) =>
                    replaceStep(index, {
                      ...step,
                      ms: parseOptionalInt(e.target.value),
                      selector: null,
                    })
                  }
                  placeholder="1000"
                  className={inputCls}
                />
              </div>
            </div>
          ) : null}
        </div>
      ))}
      <div className="flex flex-wrap items-end gap-2">
        <div className="w-44">
          <label className={labelCls} htmlFor="bs-new-action">
            Add step
          </label>
          <select
            id="bs-new-action"
            value={newAction}
            onChange={(e) => setNewAction(e.target.value as BrowserStepAction)}
            className={inputCls}
          >
            {BROWSER_STEP_ACTIONS.map((action) => (
              <option key={action} value={action}>
                {action}
              </option>
            ))}
          </select>
        </div>
        <button
          type="button"
          onClick={addStep}
          disabled={steps.length >= MAX_BROWSER_STEPS}
          className={`${secondaryBtnCls} disabled:cursor-not-allowed disabled:opacity-50`}
        >
          <Plus className="h-4 w-4" /> Add step
        </button>
      </div>
      {problems.length > 0 ? (
        <ul className="space-y-1 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-300">
          {problems.map((problem) => (
            <li key={problem}>{problem}</li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
