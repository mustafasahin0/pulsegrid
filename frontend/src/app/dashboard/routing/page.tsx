"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Loader2,
  Pencil,
  Play,
  Plus,
  Route as RouteIcon,
  Trash2,
} from "lucide-react";

import {
  Modal,
  inputCls,
  labelCls,
  primaryBtnCls,
  secondaryBtnCls,
} from "@/components/modal";
import Link from "next/link";

import { api, errorMessage } from "@/lib/api";
import { isAiFirstUiEnabled } from "@/lib/ai-first-ui";
import { parseIso } from "@/lib/time";
import type { MeResponse, RoutingRule } from "@/lib/types";

function fmtDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  try {
    return parseIso(value).toLocaleString();
  } catch {
    return value;
  }
}

/** Split a comma/newline-separated tag field into a clean list. */
function parseTags(raw: string): string[] {
  return raw
    .split(/[,\n]/)
    .map((tag) => tag.trim())
    .filter(Boolean);
}

/** The rule's match filter as chips — a rule with neither set is the catch-all. */
function matchChips(rule: RoutingRule): string[] {
  const chips: string[] = [];
  if (rule.match_severity) chips.push(`severity = ${rule.match_severity}`);
  if (rule.match_tag) chips.push(`tag = ${rule.match_tag}`);
  if (chips.length === 0) chips.push("catch-all");
  return chips;
}

/** Short preview of the channel-specific config (keys, not values). */
function configPreview(rule: RoutingRule): string | null {
  const keys = Object.keys(rule.target_config ?? {});
  return keys.length > 0 ? keys.join(", ") : null;
}

interface RuleModalState {
  mode: "create" | "edit";
  /** Set when editing. */
  id?: number;
  name: string;
  priority: string;
  matchSeverity: string;
  matchTag: string;
  targetChannel: string;
  /** Raw JSON-object text; "" means the empty config {}. */
  targetConfigText: string;
  isActive: boolean;
}

export default function RoutingPage() {
  const [me, setMe] = useState<MeResponse | null>(null);
  const [rules, setRules] = useState<RoutingRule[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [ruleModal, setRuleModal] = useState<RuleModalState | null>(null);
  // R0: manual create/edit/delete hide behind the effective ai_first_ui
  // flag (mirrors silences/runbooks/escalation-policies); a failed
  // settings fetch fails open and keeps the legacy controls.
  const [deprecated, setDeprecated] = useState(false);

  // Route simulator state.
  const [simSeverity, setSimSeverity] = useState("");
  const [simTags, setSimTags] = useState("");
  const [simRunning, setSimRunning] = useState(false);
  const [simResults, setSimResults] = useState<RoutingRule[] | null>(null);
  const [simError, setSimError] = useState<string | null>(null);

  // Only owners/admins may mutate the routing table (backend 403s members).
  // The simulator is read-only, so every member may run it.
  const isWriter = me?.role === "owner" || me?.role === "admin";

  const refresh = useCallback(async () => {
    // R0/R1: resolve the deprecation flag before loading rows so the
    // write controls never flash before the notice appears.
    try {
      setDeprecated(isAiFirstUiEnabled(await api.getAiSettings()));
    } catch {
      // Settings fetch failure fails open: keep the legacy controls.
      setDeprecated(false);
    }
    const list = await api.listRoutingRules();
    setRules(list);
  }, []);

  useEffect(() => {
    let cancelled = false;
    api
      .me()
      .then((meResp) => {
        if (!cancelled) setMe(meResp);
      })
      .catch((err) => {
        if (!cancelled) setError(errorMessage(err));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (loading) return;
    let cancelled = false;
    refresh().catch((err) => {
      if (!cancelled) setError(errorMessage(err));
    });
    return () => {
      cancelled = true;
    };
  }, [refresh, loading]);

  function openCreate() {
    setRuleModal({
      mode: "create",
      name: "",
      priority: "100",
      matchSeverity: "",
      matchTag: "",
      targetChannel: "email",
      targetConfigText: "",
      isActive: true,
    });
  }

  function openEdit(rule: RoutingRule) {
    setRuleModal({
      mode: "edit",
      id: rule.id,
      name: rule.name,
      priority: String(rule.priority),
      matchSeverity: rule.match_severity ?? "",
      matchTag: rule.match_tag ?? "",
      targetChannel: rule.target_channel,
      targetConfigText:
        Object.keys(rule.target_config ?? {}).length > 0
          ? JSON.stringify(rule.target_config, null, 2)
          : "",
      isActive: rule.is_active,
    });
  }

  /** Create or patch the rule in the modal, then refresh. */
  async function saveRule(e: React.FormEvent) {
    e.preventDefault();
    if (!ruleModal) return;
    const name = ruleModal.name.trim();
    if (!name) {
      setError("Name is required.");
      return;
    }
    const priority = Number(ruleModal.priority || 100);
    if (!Number.isInteger(priority) || priority < 0 || priority > 1000) {
      setError("Priority must be an integer between 0 and 1000.");
      return;
    }
    const targetChannel = ruleModal.targetChannel.trim();
    if (!targetChannel) {
      setError("Target channel is required.");
      return;
    }
    // The config is a JSON object; blank means {}.
    let targetConfig: Record<string, unknown> = {};
    const configText = ruleModal.targetConfigText.trim();
    if (configText) {
      try {
        const parsed: unknown = JSON.parse(configText);
        if (
          typeof parsed !== "object" ||
          parsed === null ||
          Array.isArray(parsed)
        ) {
          setError("Target config must be a JSON object.");
          return;
        }
        targetConfig = parsed as Record<string, unknown>;
      } catch {
        setError("Target config is not valid JSON.");
        return;
      }
    }
    const payload = {
      name,
      priority,
      match_severity: ruleModal.matchSeverity.trim() || null,
      match_tag: ruleModal.matchTag.trim() || null,
      target_channel: targetChannel,
      target_config: targetConfig,
      is_active: ruleModal.isActive,
    };
    setBusy(true);
    setError(null);
    try {
      if (ruleModal.mode === "create") {
        await api.createRoutingRule(payload);
      } else if (ruleModal.id !== undefined) {
        await api.patchRoutingRule(ruleModal.id, payload);
      }
      await refresh();
      setRuleModal(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  /** Flip a rule's active flag without opening the editor. */
  async function toggleActive(rule: RoutingRule) {
    setBusy(true);
    setError(null);
    try {
      await api.patchRoutingRule(rule.id, { is_active: !rule.is_active });
      await refresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function deleteRule(rule: RoutingRule) {
    setBusy(true);
    setError(null);
    try {
      await api.deleteRoutingRule(rule.id);
      await refresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  /** Run the simulator against the entered candidate alert payload. */
  async function runSimulation(e: React.FormEvent) {
    e.preventDefault();
    setSimRunning(true);
    setSimError(null);
    try {
      const results = await api.simulateRouting({
        severity: simSeverity.trim() || null,
        tags: parseTags(simTags),
      });
      setSimResults(results);
    } catch (err) {
      setSimError(errorMessage(err));
    } finally {
      setSimRunning(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Routing</h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            The notification-routing table for this org. Active rules fire in
            priority order; simulate a candidate alert to see which ones would
            fire.
          </p>
        </div>
        {isWriter && !deprecated && !loading ? (
          <button onClick={openCreate} className={primaryBtnCls}>
            <Plus className="h-4 w-4" />
            New rule
          </button>
        ) : null}
      </div>

      {deprecated ? (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-5 py-4 text-sm text-amber-200">
          <p className="font-medium">Manual routing rule writes are deprecated.</p>
          <p className="mt-2 text-amber-100/80">
            Routing rules are now created through the AI copilot — ask it in
            natural language instead of using the form. The rule list and
            detail views, route simulation, and the worker delivery engine
            that fires existing rules remain available until the API is
            removed — no rules are deleted by this change.
          </p>
          <p className="mt-4 flex flex-wrap gap-3">
            <Link
              href="/dashboard"
              className="rounded-lg bg-emerald-500 px-4 py-2 font-medium text-zinc-950 transition hover:bg-emerald-400"
            >
              Ask the copilot
            </Link>
          </p>
        </div>
      ) : null}

      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
          {error}
        </p>
      ) : null}

      {/* Route simulator */}
      <div className="rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4">
        <div className="flex items-center gap-2">
          <Play className="h-4 w-4 text-zinc-400" />
          <h2 className="text-sm font-medium text-zinc-200">Route simulator</h2>
        </div>
        <p className="mt-1 text-xs text-zinc-500">
          Enter a candidate alert payload — the matching rules come back in the
          order a real dispatch would fire them.
        </p>
        <form onSubmit={runSimulation} className="mt-3 flex flex-wrap items-end gap-3">
          <div className="min-w-40 flex-1">
            <label className={labelCls} htmlFor="sim-severity">
              Severity
            </label>
            <input
              id="sim-severity"
              type="text"
              maxLength={20}
              value={simSeverity}
              onChange={(e) => setSimSeverity(e.target.value)}
              placeholder="critical"
              className={`${inputCls} font-mono`}
            />
          </div>
          <div className="min-w-52 flex-[2]">
            <label className={labelCls} htmlFor="sim-tags">
              Tags
            </label>
            <input
              id="sim-tags"
              type="text"
              value={simTags}
              onChange={(e) => setSimTags(e.target.value)}
              placeholder="database, api"
              className={`${inputCls} font-mono`}
            />
          </div>
          <button
            type="submit"
            disabled={simRunning}
            className={primaryBtnCls}
          >
            {simRunning ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Play className="h-4 w-4" />
            )}
            Run
          </button>
        </form>
        {simError ? (
          <p className="mt-3 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-400">
            {simError}
          </p>
        ) : null}
        {simResults ? (
          simResults.length === 0 ? (
            <p className="mt-3 text-xs text-zinc-500">
              No rules would fire for this payload.
            </p>
          ) : (
            <ol className="mt-3 space-y-2">
              {simResults.map((rule, index) => (
                <li
                  key={rule.id}
                  className="flex flex-wrap items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-950/50 px-3 py-2 text-xs"
                >
                  <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-zinc-800 font-mono text-[10px] text-zinc-300">
                    {index + 1}
                  </span>
                  <span className="font-medium text-zinc-200">{rule.name}</span>
                  <span className="rounded-full bg-zinc-800 px-2 py-0.5 font-mono text-[10px] text-zinc-400">
                    p{rule.priority}
                  </span>
                  <span className="rounded-full bg-sky-500/10 px-2 py-0.5 font-mono text-[10px] text-sky-400">
                    {rule.target_channel}
                  </span>
                  <span className="text-zinc-500">
                    {matchChips(rule).join(" · ")}
                  </span>
                </li>
              ))}
            </ol>
          )
        ) : null}
      </div>

      {loading ? (
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading routing rules…
        </div>
      ) : rules.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 px-6 py-16 text-center">
          <RouteIcon className="mx-auto h-8 w-8 text-zinc-700" />
          <p className="mt-3 text-sm font-medium text-zinc-300">
            No routing rules
          </p>
          <p className="mt-1 text-sm text-zinc-500">
            Add rules to decide where alerts go — filter by severity or tag,
            or leave a rule as the catch-all.
          </p>
          {isWriter && !deprecated ? (
            <button onClick={openCreate} className={`${primaryBtnCls} mx-auto mt-4`}>
              <Plus className="h-4 w-4" />
              New rule
            </button>
          ) : null}
        </div>
      ) : (
        <div className="space-y-3">
          {rules.map((rule) => (
            <div
              key={rule.id}
              className="rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <p className="truncate text-sm font-medium text-zinc-100">
                      {rule.name}
                    </p>
                    <span className="rounded-full bg-zinc-800 px-2 py-0.5 font-mono text-[11px] text-zinc-400">
                      p{rule.priority}
                    </span>
                    {matchChips(rule).map((chip) => (
                      <span
                        key={chip}
                        className="rounded-full bg-violet-500/10 px-2 py-0.5 font-mono text-[11px] text-violet-400"
                      >
                        {chip}
                      </span>
                    ))}
                    <span className="rounded-full bg-sky-500/10 px-2 py-0.5 font-mono text-[11px] text-sky-400">
                      → {rule.target_channel}
                    </span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                        rule.is_active
                          ? "bg-emerald-500/10 text-emerald-400"
                          : "bg-zinc-800 text-zinc-500"
                      }`}
                    >
                      {rule.is_active ? "Active" : "Disabled"}
                    </span>
                  </div>
                  <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs text-zinc-500">
                    {configPreview(rule) ? (
                      <span className="truncate">
                        Config:{" "}
                        <span className="font-mono text-zinc-400">
                          {configPreview(rule)}
                        </span>
                      </span>
                    ) : null}
                    <span>Added {fmtDateTime(rule.created_at)}</span>
                  </p>
                </div>
                {isWriter && !deprecated ? (
                  <div className="flex shrink-0 items-center gap-2">
                    <button
                      onClick={() => void toggleActive(rule)}
                      disabled={busy}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
                    >
                      {rule.is_active ? "Disable" : "Enable"}
                    </button>
                    <button
                      onClick={() => openEdit(rule)}
                      disabled={busy}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
                    >
                      <Pencil className="h-3.5 w-3.5" />
                      Edit
                    </button>
                    <button
                      onClick={() => void deleteRule(rule)}
                      disabled={busy}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-800 px-2.5 py-1 text-xs font-medium text-zinc-500 transition hover:border-rose-500/40 hover:text-rose-400 disabled:opacity-50"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Delete
                    </button>
                  </div>
                ) : null}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Create / edit routing-rule modal */}
      {ruleModal && !deprecated ? (
        <Modal
          title={
            ruleModal.mode === "create" ? "New routing rule" : "Edit routing rule"
          }
          onClose={() => setRuleModal(null)}
          wide
        >
          <form onSubmit={saveRule} className="space-y-4">
            <div>
              <label className={labelCls} htmlFor="rule-name">
                Name
              </label>
              <input
                id="rule-name"
                type="text"
                required
                maxLength={120}
                value={ruleModal.name}
                onChange={(e) =>
                  setRuleModal({ ...ruleModal, name: e.target.value })
                }
                placeholder="Critical DB page"
                className={inputCls}
              />
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className={labelCls} htmlFor="rule-priority">
                  Priority
                </label>
                <input
                  id="rule-priority"
                  type="number"
                  min={0}
                  max={1000}
                  required
                  value={ruleModal.priority}
                  onChange={(e) =>
                    setRuleModal({ ...ruleModal, priority: e.target.value })
                  }
                  className={inputCls}
                />
                <p className="mt-1 text-[11px] text-zinc-600">
                  Lower fires first; ties break on creation order.
                </p>
              </div>
              <div>
                <label className={labelCls} htmlFor="rule-channel">
                  Target channel
                </label>
                <input
                  id="rule-channel"
                  type="text"
                  required
                  maxLength={40}
                  value={ruleModal.targetChannel}
                  onChange={(e) =>
                    setRuleModal({ ...ruleModal, targetChannel: e.target.value })
                  }
                  placeholder="email"
                  className={`${inputCls} font-mono`}
                />
              </div>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className={labelCls} htmlFor="rule-severity">
                  Match severity (optional)
                </label>
                <input
                  id="rule-severity"
                  type="text"
                  maxLength={20}
                  value={ruleModal.matchSeverity}
                  onChange={(e) =>
                    setRuleModal({ ...ruleModal, matchSeverity: e.target.value })
                  }
                  placeholder="critical"
                  className={`${inputCls} font-mono`}
                />
              </div>
              <div>
                <label className={labelCls} htmlFor="rule-tag">
                  Match tag (optional)
                </label>
                <input
                  id="rule-tag"
                  type="text"
                  maxLength={120}
                  value={ruleModal.matchTag}
                  onChange={(e) =>
                    setRuleModal({ ...ruleModal, matchTag: e.target.value })
                  }
                  placeholder="database"
                  className={`${inputCls} font-mono`}
                />
              </div>
            </div>
            <p className="text-[11px] text-zinc-600">
              A filter left blank matches anything — with both blank this rule
              is the catch-all.
            </p>
            <div>
              <label className={labelCls} htmlFor="rule-config">
                Target config (JSON object)
              </label>
              <textarea
                id="rule-config"
                rows={4}
                value={ruleModal.targetConfigText}
                onChange={(e) =>
                  setRuleModal({
                    ...ruleModal,
                    targetConfigText: e.target.value,
                  })
                }
                placeholder={'{\n  "webhook_url": "https://hooks.example.com/abc"\n}'}
                className={`${inputCls} font-mono text-xs`}
              />
              <p className="mt-1 text-[11px] text-zinc-600">
                Channel-specific settings, e.g. webhook URLs or recipient
                emails. Blank means <code>{"{}"}</code>.
              </p>
            </div>
            <label className="flex items-center gap-2 text-sm text-zinc-300">
              <input
                type="checkbox"
                checked={ruleModal.isActive}
                onChange={(e) =>
                  setRuleModal({ ...ruleModal, isActive: e.target.checked })
                }
                className="h-4 w-4 rounded border-zinc-700 bg-zinc-800"
              />
              Active — this rule participates in dispatch and simulation
            </label>
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setRuleModal(null)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button type="submit" disabled={busy} className={primaryBtnCls}>
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                {ruleModal.mode === "create" ? "Create rule" : "Save"}
              </button>
            </div>
          </form>
        </Modal>
      ) : null}
    </div>
  );
}