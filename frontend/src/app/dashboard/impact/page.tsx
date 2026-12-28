"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CircleDollarSign,
  Clock,
  Layers,
  Loader2,
  Pencil,
  Plus,
  RefreshCw,
  Sparkles,
  Trash2,
} from "lucide-react";

import { KpiCard } from "@/components/kpi-card";
import {
  Modal,
  inputCls,
  labelCls,
  primaryBtnCls,
  secondaryBtnCls,
} from "@/components/modal";
import { api, errorMessage } from "@/lib/api";
import { parseIso } from "@/lib/time";
import type {
  AiExplanationRead,
  DowntimeImpactReport,
  MeResponse,
  Service,
  ServiceCostProfile,
} from "@/lib/types";

/** Severity → badge classes (report rows are always these three). */
function severityCls(severity: string): string {
  switch (severity) {
    case "critical":
      return "bg-rose-500/10 text-rose-400";
    case "major":
      return "bg-amber-500/10 text-amber-400";
    case "minor":
      return "bg-sky-500/10 text-sky-400";
    default:
      return "bg-zinc-800 text-zinc-400";
  }
}

function fmtUsd(value: number): string {
  return `$${value.toLocaleString("en-US", { maximumFractionDigits: 2 })}`;
}

function fmtMinutes(total: number): string {
  const mins = Math.round(total);
  if (mins < 60) return `${mins}m`;
  const hours = Math.floor(mins / 60);
  const rest = mins % 60;
  return rest ? `${hours}h ${rest}m` : `${hours}h`;
}

function fmtDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  try {
    return parseIso(value).toLocaleString();
  } catch {
    return value;
  }
}

/** The create/edit form state — strings so the inputs stay controlled. */
interface ProfileForm {
  name: string;
  /** "" = org-wide (no service link). */
  serviceId: string;
  costPerMinute: string;
  penaltyPerHour: string;
  affectedUsers: string;
}

const EMPTY_FORM: ProfileForm = {
  name: "",
  serviceId: "",
  costPerMinute: "100",
  penaltyPerHour: "0",
  affectedUsers: "0",
};

export default function ImpactPage() {
  const [me, setMe] = useState<MeResponse | null>(null);
  const [profiles, setProfiles] = useState<ServiceCostProfile[]>([]);
  const [services, setServices] = useState<Service[]>([]);
  const [report, setReport] = useState<DowntimeImpactReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Form modal: null = closed, otherwise the profile being edited
  // (null id = create).
  const [editing, setEditing] = useState<ServiceCostProfile | null>(null);
  const [form, setForm] = useState<ProfileForm>(EMPTY_FORM);
  const [formError, setFormError] = useState<string | null>(null);
  // AI cost explanation for the 30-day window shown by the report.
  const [costExplanation, setCostExplanation] =
    useState<AiExplanationRead | null>(null);
  const [explaining, setExplaining] = useState(false);
  const [explainError, setExplainError] = useState<string | null>(null);

  async function explainCost() {
    setExplaining(true);
    setExplainError(null);
    try {
      setCostExplanation(await api.getCostExplanation(30));
    } catch {
      setExplainError("Cost explanation could not be loaded.");
    } finally {
      setExplaining(false);
    }
  }

  const isWriter = me?.role === "owner" || me?.role === "admin";

  const refresh = useCallback(async () => {
    setError(null);
    try {
      const [profileRows, serviceRows, impactReport] = await Promise.all([
        api.listCostProfiles(),
        api.listServices(),
        api.getDowntimeImpact(30),
      ]);
      setProfiles(profileRows);
      setServices(serviceRows);
      setReport(impactReport);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    api
      .me()
      .then(setMe)
      .catch(() => {
        /* the layout redirects on 401 */
      });
    void refresh();
  }, [refresh]);

  function openCreate() {
    setEditing(null);
    setForm(EMPTY_FORM);
    setFormError(null);
  }

  function openEdit(profile: ServiceCostProfile) {
    setEditing(profile);
    setForm({
      name: profile.name,
      serviceId: profile.service_id === null ? "" : String(profile.service_id),
      costPerMinute: String(profile.cost_per_minute_usd),
      penaltyPerHour: String(profile.sla_penalty_per_hour_usd),
      affectedUsers: String(profile.affected_users_estimate),
    });
    setFormError(null);
  }

  async function saveProfile() {
    const name = form.name.trim();
    if (!name) {
      setFormError("Name is required.");
      return;
    }
    const costPerMinute = Number(form.costPerMinute);
    const penaltyPerHour = Number(form.penaltyPerHour);
    const affectedUsers = Number(form.affectedUsers);
    if (
      !Number.isFinite(costPerMinute) ||
      costPerMinute < 0 ||
      costPerMinute > 1_000_000
    ) {
      setFormError("Cost per minute must be between $0 and $1,000,000.");
      return;
    }
    if (
      !Number.isFinite(penaltyPerHour) ||
      penaltyPerHour < 0 ||
      penaltyPerHour > 1_000_000
    ) {
      setFormError("SLA penalty per hour must be between $0 and $1,000,000.");
      return;
    }
    if (!Number.isInteger(affectedUsers) || affectedUsers < 0) {
      setFormError("Affected users must be a whole number ≥ 0.");
      return;
    }
    const payload = {
      name,
      service_id: form.serviceId === "" ? null : Number(form.serviceId),
      cost_per_minute_usd: costPerMinute,
      sla_penalty_per_hour_usd: penaltyPerHour,
      affected_users_estimate: affectedUsers,
    };
    setBusy(true);
    setFormError(null);
    try {
      if (editing) {
        await api.updateCostProfile(editing.id, payload);
      } else {
        await api.createCostProfile(payload);
      }
      setEditing(null);
      // Pricing changed — the report depends on it too.
      await refresh();
    } catch (err) {
      setFormError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function removeProfile(profile: ServiceCostProfile) {
    setBusy(true);
    setError(null);
    try {
      await api.deleteCostProfile(profile.id);
      await refresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  function serviceName(serviceId: number | null): string {
    if (serviceId === null) return "Org-wide";
    return services.find((s) => s.id === serviceId)?.name ?? `Service #${serviceId}`;
  }

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-100">
            Downtime Impact
          </h1>
          <p className="mt-1 text-sm text-zinc-500">
            What incidents cost — downtime minutes priced by your cost
            profiles, with SLA penalties and a per-severity breakdown.
          </p>
        </div>
        <button
          onClick={() => {
            setLoading(true);
            void refresh();
          }}
          className={secondaryBtnCls}
          disabled={loading}
        >
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {error ? (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      ) : null}

      {loading ? (
        <div className="flex items-center justify-center py-16">
          <Loader2 className="h-6 w-6 animate-spin text-emerald-400" />
        </div>
      ) : (
        <>
          {/* KPI row */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <KpiCard
              label="30-day impact"
              value={report ? fmtUsd(report.total_impact_usd) : "—"}
              sub={
                report && report.total_sla_penalty_usd > 0
                  ? `${fmtUsd(report.total_cost_usd)} cost + ${fmtUsd(report.total_sla_penalty_usd)} penalties`
                  : "downtime cost"
              }
              icon={CircleDollarSign}
            />
            <KpiCard
              label="Downtime"
              value={report ? fmtMinutes(report.total_downtime_minutes) : "—"}
              sub={report ? `${report.incident_count} incidents` : undefined}
              icon={Clock}
              accent="text-sky-400"
            />
            <KpiCard
              label="SLA penalties"
              value={report ? fmtUsd(report.total_sla_penalty_usd) : "—"}
              sub="accrued per downtime hour"
              icon={AlertTriangle}
              accent="text-amber-400"
            />
            <KpiCard
              label="Cost profiles"
              value={String(profiles.length)}
              sub={`${profiles.filter((p) => p.service_id === null).length} org-wide`}
              icon={Layers}
              accent="text-violet-400"
            />
          </div>

          {/* AI cost explanation */}
          <div className="rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2.5">
                <Sparkles className="h-4 w-4 text-violet-400" />
                <div>
                  <p className="text-sm font-medium text-zinc-100">
                    AI cost explanation
                  </p>
                  <p className="text-xs text-zinc-500">
                    Plain-language summary of the last 30 days&apos; impact,
                    scoped to your cost profiles.
                  </p>
                </div>
              </div>
              <button
                onClick={() => void explainCost()}
                disabled={explaining}
                className="inline-flex items-center gap-1.5 rounded-lg border border-violet-500/30 bg-violet-500/10 px-2.5 py-1 text-xs font-medium text-violet-300 transition hover:border-violet-500/60 disabled:opacity-50"
              >
                {explaining ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Sparkles className="h-3.5 w-3.5" />
                )}
                Explain impact
              </button>
            </div>
            {explainError ? (
              <p className="mt-3 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-400">
                {explainError}
              </p>
            ) : null}
            {costExplanation ? (
              <div className="mt-3 rounded-lg border border-zinc-800 bg-zinc-950/60 px-4 py-3">
                <div className="flex flex-wrap items-center gap-2 text-[11px]">
                  {costExplanation.risk ? (
                    <span className="rounded-full border border-zinc-700 bg-zinc-800/60 px-2 py-0.5 font-semibold capitalize text-zinc-300">
                      {costExplanation.risk} risk
                    </span>
                  ) : null}
                  {costExplanation.fallback ? (
                    <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 font-semibold text-amber-400">
                      deterministic fallback
                    </span>
                  ) : null}
                </div>
                <p className="mt-1.5 text-sm leading-relaxed text-zinc-300">
                  {costExplanation.explanation}
                </p>
              </div>
            ) : null}
          </div>

          {/* Severity breakdown */}
          <div className="rounded-xl border border-zinc-800 bg-zinc-900">
            <div className="border-b border-zinc-800 px-5 py-4">
              <h2 className="text-sm font-semibold text-zinc-100">
                Impact by severity — last {report?.days ?? 30} days
              </h2>
              {report ? (
                <p className="mt-1 text-xs text-zinc-500">
                  Incidents started since {fmtDateTime(report.window_start)}.
                  Open incidents accrue up to now.
                </p>
              ) : null}
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-zinc-800 text-xs uppercase tracking-wider text-zinc-500">
                    <th className="px-5 py-3 font-medium">Severity</th>
                    <th className="px-5 py-3 font-medium">Incidents</th>
                    <th className="px-5 py-3 font-medium">Downtime</th>
                    <th className="px-5 py-3 font-medium">Cost</th>
                    <th className="px-5 py-3 font-medium">SLA penalty</th>
                    <th className="px-5 py-3 font-medium">Total</th>
                  </tr>
                </thead>
                <tbody>
                  {(report?.by_severity ?? []).map((row) => (
                    <tr
                      key={row.severity}
                      className="border-b border-zinc-800/60 last:border-0"
                    >
                      <td className="px-5 py-3">
                        <span
                          className={`inline-flex rounded-md px-2 py-0.5 text-xs font-medium capitalize ${severityCls(row.severity)}`}
                        >
                          {row.severity}
                        </span>
                      </td>
                      <td className="px-5 py-3 text-zinc-300">
                        {row.incident_count}
                      </td>
                      <td className="px-5 py-3 text-zinc-300">
                        {fmtMinutes(row.downtime_minutes)}
                      </td>
                      <td className="px-5 py-3 text-zinc-300">
                        {fmtUsd(row.cost_usd)}
                      </td>
                      <td className="px-5 py-3 text-zinc-300">
                        {fmtUsd(row.sla_penalty_usd)}
                      </td>
                      <td className="px-5 py-3 font-medium text-zinc-100">
                        {fmtUsd(row.total_usd)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {report && report.incident_count === 0 ? (
              <p className="px-5 py-4 text-sm text-zinc-500">
                No incidents in the window — nothing to price. Add a cost
                profile below to see what an outage would cost.
              </p>
            ) : null}
          </div>

          {/* Cost profiles */}
          <div className="rounded-xl border border-zinc-800 bg-zinc-900">
            <div className="flex items-center justify-between border-b border-zinc-800 px-5 py-4">
              <div>
                <h2 className="text-sm font-semibold text-zinc-100">
                  Cost profiles
                </h2>
                <p className="mt-1 text-xs text-zinc-500">
                  Service-linked profiles price incidents on that
                  service&apos;s monitors; org-wide profiles are the
                  fallback. Highest rate wins when several match.
                </p>
              </div>
              {isWriter ? (
                <button onClick={openCreate} className={primaryBtnCls}>
                  <Plus className="h-4 w-4" />
                  New profile
                </button>
              ) : null}
            </div>
            {profiles.length === 0 ? (
              <p className="px-5 py-6 text-sm text-zinc-500">
                No cost profiles yet.{" "}
                {isWriter
                  ? "Create one to start pricing downtime."
                  : "An owner or admin can add one."}
              </p>
            ) : (
              <div className="divide-y divide-zinc-800/60">
                {profiles.map((profile) => (
                  <div
                    key={profile.id}
                    className="flex items-center justify-between gap-4 px-5 py-4"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <p className="truncate text-sm font-medium text-zinc-100">
                          {profile.name}
                        </p>
                        <span
                          className={`inline-flex shrink-0 rounded-md px-2 py-0.5 text-[11px] font-medium ${
                            profile.service_id === null
                              ? "bg-zinc-800 text-zinc-400"
                              : "bg-emerald-500/10 text-emerald-400"
                          }`}
                        >
                          {serviceName(profile.service_id)}
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-zinc-500">
                        {fmtUsd(profile.cost_per_minute_usd)}/min ·{" "}
                        {fmtUsd(profile.sla_penalty_per_hour_usd)}/hr SLA
                        penalty · ~
                        {profile.affected_users_estimate.toLocaleString("en-US")}{" "}
                        affected users
                      </p>
                    </div>
                    {isWriter ? (
                      <div className="flex shrink-0 items-center gap-2">
                        <button
                          onClick={() => openEdit(profile)}
                          disabled={busy}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-800 px-2.5 py-1 text-xs font-medium text-zinc-400 transition hover:border-zinc-600 hover:text-zinc-200 disabled:opacity-50"
                        >
                          <Pencil className="h-3.5 w-3.5" />
                          Edit
                        </button>
                        <button
                          onClick={() => void removeProfile(profile)}
                          disabled={busy}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-800 px-2.5 py-1 text-xs font-medium text-zinc-500 transition hover:border-rose-500/40 hover:text-rose-400 disabled:opacity-50"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                          Delete
                        </button>
                      </div>
                    ) : null}
                  </div>
                ))}
              </div>
            )}
          </div>
        </>
      )}

      {/* Create / edit modal — `editing` holds the profile being edited
          (or a placeholder while creating), so it doubles as open/closed. */}
      {editing !== null ? (
        <Modal
          title={editing ? "Edit cost profile" : "New cost profile"}
          onClose={() => setEditing(null)}
        >
          <div className="space-y-4">
            <div>
              <label className={labelCls} htmlFor="profile-name">
                Name
              </label>
              <input
                id="profile-name"
                className={inputCls}
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="e.g. Checkout downtime"
                maxLength={120}
              />
            </div>
            <div>
              <label className={labelCls} htmlFor="profile-service">
                Service
              </label>
              <select
                id="profile-service"
                className={inputCls}
                value={form.serviceId}
                onChange={(e) =>
                  setForm({ ...form, serviceId: e.target.value })
                }
              >
                <option value="">Org-wide (fallback)</option>
                {services.map((service) => (
                  <option key={service.id} value={String(service.id)}>
                    {service.name}
                  </option>
                ))}
              </select>
            </div>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <div>
                <label className={labelCls} htmlFor="profile-cost">
                  $ / minute
                </label>
                <input
                  id="profile-cost"
                  className={inputCls}
                  type="number"
                  min={0}
                  max={1000000}
                  step="0.01"
                  value={form.costPerMinute}
                  onChange={(e) =>
                    setForm({ ...form, costPerMinute: e.target.value })
                  }
                />
              </div>
              <div>
                <label className={labelCls} htmlFor="profile-penalty">
                  $ / hour SLA penalty
                </label>
                <input
                  id="profile-penalty"
                  className={inputCls}
                  type="number"
                  min={0}
                  max={1000000}
                  step="0.01"
                  value={form.penaltyPerHour}
                  onChange={(e) =>
                    setForm({ ...form, penaltyPerHour: e.target.value })
                  }
                />
              </div>
              <div>
                <label className={labelCls} htmlFor="profile-users">
                  Affected users (est.)
                </label>
                <input
                  id="profile-users"
                  className={inputCls}
                  type="number"
                  min={0}
                  step={1}
                  value={form.affectedUsers}
                  onChange={(e) =>
                    setForm({ ...form, affectedUsers: e.target.value })
                  }
                />
              </div>
            </div>
            {formError ? (
              <p className="text-sm text-rose-400">{formError}</p>
            ) : null}
            <div className="flex justify-end gap-2 pt-2">
              <button
                className={secondaryBtnCls}
                onClick={() => setEditing(null)}
                disabled={busy}
              >
                Cancel
              </button>
              <button
                className={primaryBtnCls}
                onClick={() => void saveProfile()}
                disabled={busy}
              >
                {busy ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Plus className="h-4 w-4" />
                )}
                {editing ? "Save changes" : "Create profile"}
              </button>
            </div>
          </div>
        </Modal>
      ) : null}
    </div>
  );
}