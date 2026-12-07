"use client";

import { useCallback, useEffect, useState } from "react";
import { BarChart3, Loader2, Pencil } from "lucide-react";

import {
  Modal,
  inputCls,
  labelCls,
  primaryBtnCls,
  secondaryBtnCls,
} from "@/components/modal";
import { api, errorMessage } from "@/lib/api";
import { parseIso } from "@/lib/time";
import type { MeResponse, UsageSummary } from "@/lib/types";

function fmtDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  try {
    return parseIso(value).toLocaleString();
  } catch {
    return value;
  }
}

/** Human label + hint per metered resource, in the summary's order. */
const RESOURCE_META: Record<string, { label: string; hint: string }> = {
  monitors: { label: "Monitors", hint: "Active check targets" },
  members: { label: "Members", hint: "Users in this org" },
  webhooks: { label: "Webhooks", hint: "Outbound endpoints" },
  status_subscribers: {
    label: "Status subscribers",
    hint: "Active status-page subscribers",
  },
};

/** Bar color by utilization: comfortable, tightening, critical. */
function barColor(pct: number): string {
  if (pct >= 90) return "bg-rose-500";
  if (pct >= 70) return "bg-amber-500";
  return "bg-emerald-500";
}

interface QuotaModalState {
  planTier: string;
  maxMonitors: string;
  maxMembers: string;
  maxWebhooks: string;
  maxStatusSubscribers: string;
}

export default function UsagePage() {
  const [me, setMe] = useState<MeResponse | null>(null);
  const [summary, setSummary] = useState<UsageSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [quotaModal, setQuotaModal] = useState<QuotaModalState | null>(null);

  // Only owners/admins may change the quotas (backend 403s members);
  // everyone can read the usage summary.
  const isWriter = me?.role === "owner" || me?.role === "admin";

  const refresh = useCallback(async () => {
    const resp = await api.getUsageSummary();
    setSummary(resp);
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

  /** Pre-fill the quota editor from the current summary. */
  function openQuotaEditor() {
    if (!summary) return;
    const limit = (name: string): string => {
      const found = summary.resources.find((r) => r.resource === name);
      return found ? String(found.limit) : "";
    };
    setQuotaModal({
      planTier: summary.plan_tier,
      maxMonitors: limit("monitors"),
      maxMembers: limit("members"),
      maxWebhooks: limit("webhooks"),
      maxStatusSubscribers: limit("status_subscribers"),
    });
  }

  /** Validate the form against the backend bounds, then PATCH. */
  async function saveQuotas(e: React.FormEvent) {
    e.preventDefault();
    if (!quotaModal) return;
    const planTier = quotaModal.planTier.trim();
    if (!planTier || planTier.length > 20) {
      setError("Plan tier must be 1–20 characters.");
      return;
    }
    const limits: Array<[string, string, number]> = [
      ["max_monitors", quotaModal.maxMonitors, 100000],
      ["max_members", quotaModal.maxMembers, 100000],
      ["max_webhooks", quotaModal.maxWebhooks, 100000],
      ["max_status_subscribers", quotaModal.maxStatusSubscribers, 1000000],
    ];
    for (const [name, raw, max] of limits) {
      const value = Number(raw);
      if (!Number.isInteger(value) || value < 0 || value > max) {
        setError(`${name} must be an integer between 0 and ${max}.`);
        return;
      }
    }
    setBusy(true);
    setError(null);
    try {
      await api.patchUsageQuotas({
        plan_tier: planTier,
        max_monitors: Number(quotaModal.maxMonitors),
        max_members: Number(quotaModal.maxMembers),
        max_webhooks: Number(quotaModal.maxWebhooks),
        max_status_subscribers: Number(quotaModal.maxStatusSubscribers),
      });
      await refresh();
      setQuotaModal(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Usage &amp; quotas</h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Live resource usage against this org&apos;s plan limits.
          </p>
        </div>
        {isWriter && summary && !loading ? (
          <button onClick={openQuotaEditor} className={primaryBtnCls}>
            <Pencil className="h-4 w-4" />
            Adjust quotas
          </button>
        ) : null}
      </div>

      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
          {error}
        </p>
      ) : null}

      {loading ? (
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading usage…
        </div>
      ) : summary ? (
        <>
          {/* Plan tier + last-updated */}
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4">
            <div className="flex items-center gap-3">
              <BarChart3 className="h-5 w-5 text-zinc-400" />
              <div>
                <p className="text-xs uppercase tracking-wide text-zinc-500">
                  Plan tier
                </p>
                <span className="mt-0.5 inline-block rounded-full bg-violet-500/10 px-2.5 py-0.5 font-mono text-sm text-violet-400">
                  {summary.plan_tier}
                </span>
              </div>
            </div>
            <p className="text-xs text-zinc-500">
              Quotas updated {fmtDateTime(summary.updated_at)}
            </p>
          </div>

          {/* Usage bars */}
          <div className="space-y-4">
            {summary.resources.map((resource) => {
              const meta = RESOURCE_META[resource.resource] ?? {
                label: resource.resource,
                hint: "",
              };
              const pct = resource.utilization_pct;
              return (
                <div
                  key={resource.resource}
                  className="rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4"
                >
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <div>
                      <p className="text-sm font-medium text-zinc-100">
                        {meta.label}
                      </p>
                      {meta.hint ? (
                        <p className="text-[11px] text-zinc-600">{meta.hint}</p>
                      ) : null}
                    </div>
                    <p className="font-mono text-sm text-zinc-300">
                      {resource.used}
                      <span className="text-zinc-600"> / {resource.limit}</span>
                      <span
                        className={`ml-2 text-xs ${
                          pct >= 90
                            ? "text-rose-400"
                            : pct >= 70
                              ? "text-amber-400"
                              : "text-zinc-500"
                        }`}
                      >
                        {pct}%
                      </span>
                    </p>
                  </div>
                  <div className="mt-2.5 h-2 overflow-hidden rounded-full bg-zinc-800">
                    <div
                      className={`h-full rounded-full transition-all ${barColor(pct)}`}
                      style={{ width: `${Math.min(pct, 100)}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </>
      ) : null}

      {/* Quota settings modal (owner/admin) */}
      {quotaModal ? (
        <Modal title="Adjust quotas" onClose={() => setQuotaModal(null)}>
          <form onSubmit={saveQuotas} className="space-y-4">
            <div>
              <label className={labelCls} htmlFor="quota-plan">
                Plan tier
              </label>
              <input
                id="quota-plan"
                type="text"
                required
                maxLength={20}
                value={quotaModal.planTier}
                onChange={(e) =>
                  setQuotaModal({ ...quotaModal, planTier: e.target.value })
                }
                placeholder="pro"
                className={`${inputCls} font-mono`}
              />
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className={labelCls} htmlFor="quota-monitors">
                  Max monitors
                </label>
                <input
                  id="quota-monitors"
                  type="number"
                  min={0}
                  max={100000}
                  required
                  value={quotaModal.maxMonitors}
                  onChange={(e) =>
                    setQuotaModal({ ...quotaModal, maxMonitors: e.target.value })
                  }
                  className={inputCls}
                />
              </div>
              <div>
                <label className={labelCls} htmlFor="quota-members">
                  Max members
                </label>
                <input
                  id="quota-members"
                  type="number"
                  min={0}
                  max={100000}
                  required
                  value={quotaModal.maxMembers}
                  onChange={(e) =>
                    setQuotaModal({ ...quotaModal, maxMembers: e.target.value })
                  }
                  className={inputCls}
                />
              </div>
              <div>
                <label className={labelCls} htmlFor="quota-webhooks">
                  Max webhooks
                </label>
                <input
                  id="quota-webhooks"
                  type="number"
                  min={0}
                  max={100000}
                  required
                  value={quotaModal.maxWebhooks}
                  onChange={(e) =>
                    setQuotaModal({ ...quotaModal, maxWebhooks: e.target.value })
                  }
                  className={inputCls}
                />
              </div>
              <div>
                <label className={labelCls} htmlFor="quota-subscribers">
                  Max status subscribers
                </label>
                <input
                  id="quota-subscribers"
                  type="number"
                  min={0}
                  max={1000000}
                  required
                  value={quotaModal.maxStatusSubscribers}
                  onChange={(e) =>
                    setQuotaModal({
                      ...quotaModal,
                      maxStatusSubscribers: e.target.value,
                    })
                  }
                  className={inputCls}
                />
              </div>
            </div>
            <p className="text-[11px] text-zinc-600">
              Changes are audit-logged. Limits are informational metering —
              lowering one below current usage marks it saturated (100%).
            </p>
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setQuotaModal(null)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button type="submit" disabled={busy} className={primaryBtnCls}>
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                Save quotas
              </button>
            </div>
          </form>
        </Modal>
      ) : null}
    </div>
  );
}