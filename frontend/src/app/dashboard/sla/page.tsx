"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCheck,
  Gauge,
  Loader2,
  Pencil,
  Plus,
  Timer,
  Trash2,
} from "lucide-react";

import { SeverityBadge } from "@/components/badges";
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
import type {
  IncidentMetrics,
  IncidentSeverity,
  MeResponse,
  SlaPolicy,
} from "@/lib/types";

/** Severities in the order the metrics endpoint returns them. */
const SEVERITIES: IncidentSeverity[] = ["critical", "major", "minor"];

/** Backend defaults for severities without an SLA policy row. */
const DEFAULT_ACK_MINUTES = 15;
const DEFAULT_RESOLVE_MINUTES = 120;

/** "96.7" -> "1h 37m"; sub-hour values stay in minutes. */
function fmtMinutes(value: number | null): string {
  if (value === null) return "—";
  if (value < 60) return `${value} min`;
  const hours = Math.floor(value / 60);
  const mins = Math.round(value % 60);
  return mins === 0 ? `${hours}h` : `${hours}h ${mins}m`;
}

/** Compliance rate coloring: emerald ≥95%, amber ≥80%, rose below. */
function rateCls(rate: number | null): string {
  if (rate === null) return "text-zinc-600";
  if (rate >= 95) return "text-emerald-400";
  if (rate >= 80) return "text-amber-400";
  return "text-rose-400";
}

interface PolicyModalState {
  mode: "create" | "edit";
  /** Set when editing. */
  id?: number;
  severity: IncidentSeverity;
  ack: string;
  resolve: string;
}

export default function SlaPage() {
  const [me, setMe] = useState<MeResponse | null>(null);
  const [metrics, setMetrics] = useState<IncidentMetrics | null>(null);
  const [policies, setPolicies] = useState<SlaPolicy[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [policyModal, setPolicyModal] = useState<PolicyModalState | null>(null);
  // R0: manual policy create/edit/delete hide behind the effective
  // ai_first_ui flag (mirrors runbooks); a failed settings fetch fails
  // open and keeps the legacy controls.
  const [deprecated, setDeprecated] = useState(false);

  // Only owners/admins may manage policies (backend 403s members).
  const isWriter = me?.role === "owner" || me?.role === "admin";

  const refresh = useCallback(async () => {
    const [metricsResp, policyResp] = await Promise.all([
      api.getIncidentMetrics(),
      api.listSlaPolicies(),
    ]);
    setMetrics(metricsResp);
    setPolicies(policyResp);
  }, []);

  useEffect(() => {
    let cancelled = false;
    // R0/R1: resolve the deprecation flag before loading rows so the
    // write controls never flash before the notice appears.
    api
      .getAiSettings()
      .then((settings) => {
        if (!cancelled) setDeprecated(isAiFirstUiEnabled(settings));
      })
      .catch(() => {
        // Settings fetch failure fails open: keep the legacy controls.
        if (!cancelled) setDeprecated(false);
      });
    Promise.all([api.me(), refresh()])
      .then(([meResp]) => {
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
  }, [refresh]);

  function policyFor(severity: IncidentSeverity): SlaPolicy | undefined {
    return policies.find((p) => p.severity === severity);
  }

  function openCreate(severity: IncidentSeverity) {
    setPolicyModal({
      mode: "create",
      severity,
      ack: String(DEFAULT_ACK_MINUTES),
      resolve: String(DEFAULT_RESOLVE_MINUTES),
    });
  }

  function openEdit(policy: SlaPolicy) {
    setPolicyModal({
      mode: "edit",
      id: policy.id,
      severity: policy.severity,
      ack: String(policy.ack_target_minutes),
      resolve: String(policy.resolve_target_minutes),
    });
  }

  /** Create or patch the policy in the modal, then refresh everything. */
  async function savePolicy(e: React.FormEvent) {
    e.preventDefault();
    if (!policyModal) return;
    const ack = Number(policyModal.ack);
    const resolve = Number(policyModal.resolve);
    if (
      !Number.isInteger(ack) ||
      ack < 1 ||
      !Number.isInteger(resolve) ||
      resolve < 1
    ) {
      setError("Targets must be whole minutes of at least 1.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      if (policyModal.mode === "create") {
        await api.createSlaPolicy({
          severity: policyModal.severity,
          ack_target_minutes: ack,
          resolve_target_minutes: resolve,
        });
      } else if (policyModal.id !== undefined) {
        await api.patchSlaPolicy(policyModal.id, {
          ack_target_minutes: ack,
          resolve_target_minutes: resolve,
        });
      }
      await refresh();
      setPolicyModal(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function deletePolicy(policy: SlaPolicy) {
    setBusy(true);
    setError(null);
    try {
      await api.deleteSlaPolicy(policy.id);
      await refresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  const metricCards = [
    {
      label: "MTTA",
      value: fmtMinutes(metrics?.mtta_minutes ?? null),
      hint: "Mean time to acknowledge",
      icon: Timer,
      cls: "border-sky-500/30 bg-sky-500/10 text-sky-400",
    },
    {
      label: "MTTR",
      value: fmtMinutes(metrics?.mttr_minutes ?? null),
      hint: "Mean time to resolve",
      icon: CheckCheck,
      cls: "border-emerald-500/30 bg-emerald-500/10 text-emerald-400",
    },
    {
      label: "Incidents",
      value: metrics ? String(metrics.total_incidents) : "—",
      hint: "Total opened",
      icon: AlertTriangle,
      cls: "border-amber-500/30 bg-amber-500/10 text-amber-400",
    },
    {
      label: "Acknowledged",
      value: metrics ? String(metrics.acknowledged_incidents) : "—",
      hint: "Have an ack timestamp",
      icon: CheckCheck,
      cls: "border-violet-500/30 bg-violet-500/10 text-violet-400",
    },
    {
      label: "Resolved",
      value: metrics ? String(metrics.resolved_incidents) : "—",
      hint: "Have a resolve timestamp",
      icon: Gauge,
      cls: "border-zinc-700 bg-zinc-800/40 text-zinc-300",
    },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">SLA & Metrics</h1>
        <p className="mt-0.5 text-sm text-zinc-500">
          MTTA / MTTR response metrics and per-severity SLA targets.
        </p>
      </div>

      {deprecated ? (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-5 py-4 text-sm text-amber-200">
          <p className="font-medium">Manual SLA policy writes are deprecated.</p>
          <p className="mt-2 text-amber-100/80">
            SLA policies are now created through the AI copilot — ask it in
            natural language instead of using the form. The SLA policy list
            and metrics, including compliance by severity, remain
            available until the API is removed — no SLA policies are
            deleted by this change.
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

      {loading ? (
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading metrics…
        </div>
      ) : (
        <>
          {/* Headline metrics */}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            {metricCards.map((card) => {
              const Icon = card.icon;
              return (
                <div
                  key={card.label}
                  className="rounded-xl border border-zinc-800 bg-zinc-900 p-4"
                >
                  <span
                    className={`inline-flex h-8 w-8 items-center justify-center rounded-lg border ${card.cls}`}
                  >
                    <Icon className="h-4 w-4" />
                  </span>
                  <p className="mt-3 text-2xl font-semibold tracking-tight text-zinc-100">
                    {card.value}
                  </p>
                  <p className="mt-0.5 text-xs font-medium text-zinc-400">
                    {card.label}
                  </p>
                  <p className="text-[11px] text-zinc-600">{card.hint}</p>
                </div>
              );
            })}
          </div>

          {/* Per-severity compliance */}
          <div className="rounded-xl border border-zinc-800 bg-zinc-900">
            <div className="border-b border-zinc-800 px-5 py-4">
              <h2 className="text-sm font-semibold text-zinc-200">
                SLA compliance by severity
              </h2>
              <p className="mt-0.5 text-xs text-zinc-500">
                Only incidents that were acknowledged / resolved count toward
                each rate. Targets come from your SLA policies, or the 15 min
                / 120 min defaults.
              </p>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-zinc-800 text-[11px] uppercase tracking-wide text-zinc-600">
                    <th className="px-5 py-2.5 font-medium">Severity</th>
                    <th className="px-3 py-2.5 font-medium">Incidents</th>
                    <th className="px-3 py-2.5 font-medium">Ack target</th>
                    <th className="px-3 py-2.5 font-medium">Ack compliance</th>
                    <th className="px-3 py-2.5 font-medium">Resolve target</th>
                    <th className="px-5 py-2.5 font-medium">
                      Resolve compliance
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {(metrics?.by_severity ?? []).map((row) => (
                    <tr
                      key={row.severity}
                      className="border-b border-zinc-800/60 last:border-0"
                    >
                      <td className="px-5 py-3">
                        <SeverityBadge severity={row.severity} />
                      </td>
                      <td className="px-3 py-3 text-zinc-300">
                        {row.total_incidents}
                      </td>
                      <td className="px-3 py-3 text-zinc-400">
                        {row.ack_target_minutes} min
                      </td>
                      <td className="px-3 py-3">
                        <span
                          className={`font-medium ${rateCls(row.ack_compliance_rate)}`}
                        >
                          {row.ack_compliance_rate === null
                            ? "—"
                            : `${row.ack_compliance_rate}%`}
                        </span>
                        <span className="ml-2 text-[11px] text-zinc-600">
                          {row.ack_compliant}/{row.ack_compliant + row.ack_violations}{" "}
                          within target
                        </span>
                      </td>
                      <td className="px-3 py-3 text-zinc-400">
                        {row.resolve_target_minutes} min
                      </td>
                      <td className="px-5 py-3">
                        <span
                          className={`font-medium ${rateCls(row.resolve_compliance_rate)}`}
                        >
                          {row.resolve_compliance_rate === null
                            ? "—"
                            : `${row.resolve_compliance_rate}%`}
                        </span>
                        <span className="ml-2 text-[11px] text-zinc-600">
                          {row.resolve_compliant}/
                          {row.resolve_compliant + row.resolve_violations}{" "}
                          within target
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* SLA policies */}
          <div className="rounded-xl border border-zinc-800 bg-zinc-900">
            <div className="flex items-center justify-between border-b border-zinc-800 px-5 py-4">
              <div>
                <h2 className="text-sm font-semibold text-zinc-200">
                  SLA policies
                </h2>
                <p className="mt-0.5 text-xs text-zinc-500">
                  One policy per severity. Severities without a policy fall
                  back to the defaults.
                </p>
              </div>
            </div>
            <div className="divide-y divide-zinc-800/60">
              {SEVERITIES.map((severity) => {
                const policy = policyFor(severity);
                return (
                  <div
                    key={severity}
                    className="flex flex-wrap items-center justify-between gap-3 px-5 py-4"
                  >
                    <div className="flex items-center gap-3">
                      <SeverityBadge severity={severity} />
                      {policy ? (
                        <p className="text-sm text-zinc-300">
                          Ack{" "}
                          <span className="font-medium text-zinc-100">
                            {policy.ack_target_minutes} min
                          </span>{" "}
                          · Resolve{" "}
                          <span className="font-medium text-zinc-100">
                            {policy.resolve_target_minutes} min
                          </span>
                        </p>
                      ) : (
                        <p className="text-sm text-zinc-500">
                          Default — ack {DEFAULT_ACK_MINUTES} min · resolve{" "}
                          {DEFAULT_RESOLVE_MINUTES} min
                        </p>
                      )}
                    </div>
                    {isWriter && !deprecated ? (
                      policy ? (
                        <div className="flex items-center gap-2">
                          <button
                            onClick={() => openEdit(policy)}
                            disabled={busy}
                            className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
                          >
                            <Pencil className="h-3.5 w-3.5" />
                            Edit
                          </button>
                          <button
                            onClick={() => void deletePolicy(policy)}
                            disabled={busy}
                            className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-800 px-2.5 py-1 text-xs font-medium text-zinc-500 transition hover:border-rose-500/40 hover:text-rose-400 disabled:opacity-50"
                            title="Delete the policy — the severity falls back to defaults"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                            Delete
                          </button>
                        </div>
                      ) : (
                        <button
                          onClick={() => openCreate(severity)}
                          disabled={busy}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
                        >
                          <Plus className="h-3.5 w-3.5" />
                          Set policy
                        </button>
                      )
                    ) : null}
                  </div>
                );
              })}
            </div>
          </div>
        </>
      )}

      {/* Create / edit policy modal */}
      {policyModal && !deprecated ? (
        <Modal
          title={
            policyModal.mode === "create"
              ? `SLA policy — ${policyModal.severity}`
              : `Edit SLA policy — ${policyModal.severity}`
          }
          onClose={() => setPolicyModal(null)}
        >
          <form onSubmit={savePolicy} className="space-y-4">
            <div>
              <label className={labelCls} htmlFor="sla-ack">
                Acknowledge within (minutes)
              </label>
              <input
                id="sla-ack"
                type="number"
                min={1}
                required
                value={policyModal.ack}
                onChange={(e) =>
                  setPolicyModal({ ...policyModal, ack: e.target.value })
                }
                className={inputCls}
              />
            </div>
            <div>
              <label className={labelCls} htmlFor="sla-resolve">
                Resolve within (minutes)
              </label>
              <input
                id="sla-resolve"
                type="number"
                min={1}
                required
                value={policyModal.resolve}
                onChange={(e) =>
                  setPolicyModal({ ...policyModal, resolve: e.target.value })
                }
                className={inputCls}
              />
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setPolicyModal(null)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button type="submit" disabled={busy} className={primaryBtnCls}>
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                {policyModal.mode === "create" ? "Create policy" : "Save"}
              </button>
            </div>
          </form>
        </Modal>
      ) : null}
    </div>
  );
}