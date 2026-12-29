"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Boxes,
  Check,
  ExternalLink,
  Link2,
  Loader2,
  Pencil,
  Plus,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";

import {
  Modal,
  inputCls,
  labelCls,
  primaryBtnCls,
  secondaryBtnCls,
} from "@/components/modal";
import { isAiFirstUiEnabled } from "@/lib/ai-first-ui";
import { api, errorMessage } from "@/lib/api";
import { safeHttpUrl } from "@/lib/safe-url";
import type {
  AiClusterProposalRead,
  DependencyRelationship,
  MeResponse,
  Monitor,
  Service,
  ServiceGraphEdge,
  ServiceGraphNode,
  ServiceTier,
} from "@/lib/types";

const TIER_CLS: Record<ServiceTier, string> = {
  tier1: "border-rose-500/30 bg-rose-500/10 text-rose-400",
  tier2: "border-amber-500/30 bg-amber-500/10 text-amber-400",
  tier3: "border-zinc-700 bg-zinc-500/10 text-zinc-400",
};

const HEALTH_CLS: Record<string, { label: string; cls: string; dot: string }> = {
  up: {
    label: "UP",
    cls: "border-emerald-500/30 bg-emerald-500/10 text-emerald-400",
    dot: "bg-emerald-400",
  },
  degraded: {
    label: "DEGRADED",
    cls: "border-amber-500/30 bg-amber-500/10 text-amber-400",
    dot: "bg-amber-400",
  },
  down: {
    label: "DOWN",
    cls: "border-rose-500/30 bg-rose-500/10 text-rose-400",
    dot: "bg-rose-400",
  },
  unknown: {
    label: "UNKNOWN",
    cls: "border-zinc-700 bg-zinc-500/10 text-zinc-400",
    dot: "bg-zinc-500",
  },
};

const iconBtnCls =
  "rounded-lg border border-zinc-800 p-1.5 text-zinc-500 transition hover:border-zinc-600 hover:text-zinc-200";
const iconBtnDangerCls =
  "rounded-lg border border-zinc-800 p-1.5 text-zinc-600 transition hover:border-rose-500/40 hover:text-rose-400";

function HealthBadge({ status }: { status: string }) {
  const s = HEALTH_CLS[status] ?? HEALTH_CLS.unknown;
  return (
    <span
      className={`inline-flex shrink-0 items-center gap-1.5 rounded-full border px-2 py-0.5 text-[10px] font-semibold tracking-wide ${s.cls}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${s.dot}`} />
      {s.label}
    </span>
  );
}

function TierBadge({ tier }: { tier: ServiceTier }) {
  return (
    <span
      className={`inline-flex shrink-0 items-center rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${TIER_CLS[tier] ?? TIER_CLS.tier3}`}
    >
      {tier}
    </span>
  );
}

function fmtDateTime(iso: string): string {
  return new Date(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function ServicesPage() {
  const [services, setServices] = useState<Service[]>([]);
  const [nodes, setNodes] = useState<ServiceGraphNode[]>([]);
  const [edges, setEdges] = useState<ServiceGraphEdge[]>([]);
  const [monitors, setMonitors] = useState<Monitor[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [me, setMe] = useState<MeResponse | null>(null);
  // AI clustering proposals — advisory until an owner/admin approves.
  const [clusterProposal, setClusterProposal] =
    useState<AiClusterProposalRead | null>(null);
  const [clusterBusy, setClusterBusy] = useState(false);
  const [clusterError, setClusterError] = useState<string | null>(null);
  // R0: manual create/edit/delete hide behind the effective ai_first_ui
  // flag (mirrors silences/runbooks/escalation-policies/routing); a failed
  // settings fetch fails open and keeps the legacy controls.
  const [deprecated, setDeprecated] = useState(false);
  const isWriter = me?.role === "owner" || me?.role === "admin";

  // Create / edit modal state.
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState<Service | null>(null);
  const [formName, setFormName] = useState("");
  const [formSlug, setFormSlug] = useState("");
  const [formTier, setFormTier] = useState<ServiceTier>("tier2");
  const [formOwner, setFormOwner] = useState("");
  const [formRepo, setFormRepo] = useState("");
  const [formDescription, setFormDescription] = useState("");
  const [saving, setSaving] = useState(false);

  // Link-monitor modal state.
  const [showLink, setShowLink] = useState(false);
  const [linkMonitorId, setLinkMonitorId] = useState<number | "">("");

  // Add-dependency modal state.
  const [showDep, setShowDep] = useState(false);
  const [depTargetId, setDepTargetId] = useState<number | "">("");
  const [depRelationship, setDepRelationship] =
    useState<DependencyRelationship>("hard");

  const load = useCallback(async () => {
    // R0/R1: resolve the deprecation flag before loading rows so the
    // write controls never flash before the notice appears.
    try {
      setDeprecated(isAiFirstUiEnabled(await api.getAiSettings()));
    } catch {
      // Settings fetch failure fails open: keep the legacy controls.
      setDeprecated(false);
    }
    setLoading(true);
    setError(null);
    try {
      const [serviceList, graph, monitorList] = await Promise.all([
        api.listServices(),
        api.getServiceGraph(),
        api.listMonitors(),
      ]);
      setServices(serviceList);
      setNodes(graph.nodes);
      setEdges(graph.edges);
      setMonitors(monitorList);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
    api.me().then(setMe).catch(() => undefined);
  }, [load]);

  async function proposeClusters() {
    setClusterBusy(true);
    setClusterError(null);
    try {
      setClusterProposal(await api.proposeAiClusters());
    } catch (err) {
      setClusterError(errorMessage(err));
    } finally {
      setClusterBusy(false);
    }
  }

  async function approveClusters() {
    if (!clusterProposal) return;
    setClusterBusy(true);
    setClusterError(null);
    try {
      setClusterProposal(await api.approveAiCluster(clusterProposal.id));
      await load();
    } catch (err) {
      setClusterError(errorMessage(err));
    } finally {
      setClusterBusy(false);
    }
  }

  async function discardClusters() {
    if (!clusterProposal) return;
    setClusterBusy(true);
    setClusterError(null);
    try {
      await api.discardAiCluster(clusterProposal.id);
      setClusterProposal(null);
    } catch (err) {
      setClusterError(errorMessage(err));
    } finally {
      setClusterBusy(false);
    }
  }

  const nodesById = new Map(nodes.map((n) => [n.id, n]));
  const selected = selectedId != null ? nodesById.get(selectedId) ?? null : null;
  const selectedService =
    selectedId != null ? services.find((s) => s.id === selectedId) ?? null : null;
  // Defensive: only render the repo link for absolute http(s) URLs (#81).
  const selectedRepoHref = safeHttpUrl(selectedService?.repo_url);

  function openCreate() {
    setEditing(null);
    setFormName("");
    setFormSlug("");
    setFormTier("tier2");
    setFormOwner("");
    setFormRepo("");
    setFormDescription("");
    setShowForm(true);
  }

  function openEdit(service: Service) {
    setEditing(service);
    setFormName(service.name);
    setFormSlug(service.slug);
    setFormTier(service.tier);
    setFormOwner(service.owner_email ?? "");
    setFormRepo(service.repo_url ?? "");
    setFormDescription(service.description ?? "");
    setShowForm(true);
  }

  async function submitForm() {
    const name = formName.trim();
    if (!name) return;
    setSaving(true);
    setError(null);
    try {
      if (editing) {
        // name / slug / tier are not clearable — only send slug when set.
        const payload: {
          name: string;
          tier: ServiceTier;
          slug?: string;
          owner_email?: string | null;
          repo_url?: string | null;
          description?: string | null;
        } = {
          name,
          tier: formTier,
          owner_email: formOwner.trim() || null,
          repo_url: formRepo.trim() || null,
          description: formDescription.trim() || null,
        };
        if (formSlug.trim()) payload.slug = formSlug.trim();
        await api.patchService(editing.id, payload);
      } else {
        await api.createService({
          name,
          slug: formSlug.trim() || null,
          tier: formTier,
          owner_email: formOwner.trim() || null,
          repo_url: formRepo.trim() || null,
          description: formDescription.trim() || null,
        });
      }
      setShowForm(false);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  async function removeService(service: Service) {
    if (
      !window.confirm(
        `Delete service "${service.name}"? Its monitor links and dependency edges will be removed too.`
      )
    ) {
      return;
    }
    setError(null);
    try {
      await api.deleteService(service.id);
      if (selectedId === service.id) setSelectedId(null);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function doLinkMonitor() {
    if (selectedId == null || linkMonitorId === "") return;
    setError(null);
    try {
      await api.linkServiceMonitor(selectedId, linkMonitorId);
      setShowLink(false);
      setLinkMonitorId("");
      await load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function doUnlinkMonitor(monitorId: number) {
    if (selectedId == null) return;
    setError(null);
    try {
      await api.unlinkServiceMonitor(selectedId, monitorId);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function doAddDependency() {
    if (selectedId == null || depTargetId === "") return;
    setError(null);
    try {
      await api.createServiceDependency(selectedId, {
        depends_on_service_id: depTargetId,
        relationship_type: depRelationship,
      });
      setShowDep(false);
      setDepTargetId("");
      setDepRelationship("hard");
      await load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function doRemoveDependency(depId: number) {
    if (selectedId == null) return;
    setError(null);
    try {
      await api.deleteServiceDependency(selectedId, depId);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  const linkedMonitorIds = new Set(
    selected?.health.monitors.map((m) => m.id) ?? []
  );
  const unlinkedMonitors = monitors.filter((m) => !linkedMonitorIds.has(m.id));
  const dependencyTargets = services.filter((s) => s.id !== selectedId);
  const dependsOnEdges = selected
    ? edges.filter((e) => e.service_id === selected.id)
    : [];

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Services</h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            The service catalog: tiers, linked monitors, and the dependency
            graph. Health is computed from each service&apos;s active monitors,
            and failures propagate impact downstream.
          </p>
        </div>
        {!deprecated ? (
          <button onClick={openCreate} className={primaryBtnCls}>
            <Plus className="h-4 w-4" /> New service
          </button>
        ) : null}
      </div>

      {deprecated ? (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-5 py-4 text-sm text-amber-200">
          <p className="font-medium">Manual service writes are deprecated.</p>
          <p className="mt-2 text-amber-100/80">
            Services are now created through the AI copilot — ask it in natural
            language instead of using the form. The service list and detail
            views, the dependency graph, monitor links, and dependency edges
            remain available until the API is removed — no services are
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
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      ) : null}

      {/* AI clustering — advisory only until approved */}
      {isWriter && !loading ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <Sparkles className="h-4 w-4 text-violet-400" />
              <div>
                <p className="text-sm font-medium text-zinc-100">
                  AI clustering suggestions
                </p>
                <p className="text-xs text-zinc-500">
                  Monitors grouped by shared host, tags and dependencies.
                  Nothing is created until you approve.
                </p>
              </div>
            </div>
            <button
              onClick={() => void proposeClusters()}
              disabled={clusterBusy}
              className={primaryBtnCls}
            >
              {clusterBusy ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Sparkles className="h-4 w-4" />
              )}
              Propose clusters
            </button>
          </div>
          {clusterError ? (
            <p className="mt-3 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-400">
              {clusterError}
            </p>
          ) : null}
          {clusterProposal ? (
            <div className="mt-4 space-y-3">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="rounded-full border border-zinc-700 bg-zinc-800/60 px-2 py-0.5 font-semibold text-zinc-300">
                  {clusterProposal.status}
                </span>
                {clusterProposal.fallback ? (
                  <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 font-semibold text-amber-400">
                    deterministic fallback
                  </span>
                ) : null}
              </div>
              {clusterProposal.clusters.length === 0 ? (
                <p className="text-sm text-zinc-500">
                  No cluster suggestions — monitors already share a service,
                  or there are not enough related monitors yet.
                </p>
              ) : (
                clusterProposal.clusters.map((cluster, i) => (
                  <div
                    key={`${cluster.suggested_name}-${i}`}
                    className="rounded-lg border border-zinc-800 bg-zinc-950/60 px-4 py-3"
                  >
                    <p className="text-sm font-medium text-zinc-100">
                      {cluster.suggested_name}
                    </p>
                    <p className="mt-1 text-xs text-zinc-500">
                      {cluster.monitor_names.join(", ")}
                    </p>
                    <p className="mt-1 text-xs text-zinc-500">
                      Evidence: {cluster.evidence.join("; ")}
                    </p>
                  </div>
                ))
              )}
              {clusterProposal.status === "draft" &&
              clusterProposal.clusters.length > 0 ? (
                <div className="flex gap-2">
                  <button
                    onClick={() => void approveClusters()}
                    disabled={clusterBusy}
                    className={primaryBtnCls}
                  >
                    {clusterBusy ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <Check className="h-4 w-4" />
                    )}
                    Approve &amp; create services
                  </button>
                  <button
                    onClick={() => void discardClusters()}
                    disabled={clusterBusy}
                    className={secondaryBtnCls}
                  >
                    Discard
                  </button>
                </div>
              ) : null}
            </div>
          ) : null}
        </div>
      ) : null}

      {loading && services.length === 0 ? (
        <div className="flex justify-center py-16">
          <Loader2 className="h-6 w-6 animate-spin text-emerald-400" />
        </div>
      ) : services.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 py-16 text-center">
          <Boxes className="mx-auto h-8 w-8 text-zinc-700" />
          <p className="mt-3 text-sm text-zinc-400">No services yet.</p>
          <p className="mt-1 text-xs text-zinc-600">
            Group your monitors into logical services, set their tier, and map
            how they depend on each other — so a failure shows you what breaks.
          </p>
          {!deprecated ? (
            <button onClick={openCreate} className={`${primaryBtnCls} mt-4`}>
              <Plus className="h-4 w-4" /> New service
            </button>
          ) : null}
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,20rem)_minmax(0,1fr)]">
          {/* Service list */}
          <div className="space-y-2">
            {services.map((service) => {
              const node = nodesById.get(service.id);
              const health = node?.health.status ?? "unknown";
              const monitorCount = node?.health.monitors.length ?? 0;
              return (
                <button
                  key={service.id}
                  onClick={() =>
                    setSelectedId(service.id === selectedId ? null : service.id)
                  }
                  className={`w-full rounded-xl border p-3 text-left transition ${
                    service.id === selectedId
                      ? "border-emerald-500/40 bg-zinc-900"
                      : "border-zinc-800 bg-zinc-900/60 hover:border-zinc-700"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-sm font-medium text-zinc-100">
                      {service.name}
                    </span>
                    <HealthBadge status={health} />
                  </div>
                  <div className="mt-1.5 flex items-center gap-1.5 text-[11px] text-zinc-600">
                    <TierBadge tier={service.tier} />
                    <span className="truncate">/{service.slug}</span>
                    <span className="ml-auto shrink-0">
                      {monitorCount} monitor{monitorCount === 1 ? "" : "s"}
                    </span>
                  </div>
                </button>
              );
            })}
          </div>

          {/* Detail pane */}
          <div>
            {selected && selectedService ? (
              <div className="space-y-5 rounded-xl border border-zinc-800 bg-zinc-900/60 p-5">
                {/* Header */}
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="truncate text-base font-semibold text-zinc-100">
                        {selectedService.name}
                      </h2>
                      <TierBadge tier={selectedService.tier} />
                      <HealthBadge status={selected.health.status} />
                    </div>
                    <p className="mt-0.5 text-[11px] text-zinc-600">
                      /{selectedService.slug}
                      {selectedService.owner_email
                        ? ` · owner: ${selectedService.owner_email}`
                        : ""}
                      {selectedRepoHref ? (
                        <>
                          {" · "}
                          <a
                            href={selectedRepoHref}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 text-zinc-500 transition hover:text-emerald-400"
                          >
                            repo <ExternalLink className="h-3 w-3" />
                          </a>
                        </>
                      ) : null}
                    </p>
                    {selectedService.description ? (
                      <p className="mt-2 text-xs text-zinc-500">
                        {selectedService.description}
                      </p>
                    ) : null}
                  </div>
                  {!deprecated ? (
                    <div className="flex shrink-0 items-center gap-1.5">
                      <button
                        onClick={() => openEdit(selectedService)}
                        className={iconBtnCls}
                        title="Edit service"
                      >
                        <Pencil className="h-3.5 w-3.5" />
                      </button>
                      <button
                        onClick={() => void removeService(selectedService)}
                        className={iconBtnDangerCls}
                        title="Delete service"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  ) : null}
                </div>

                {/* Impact banner */}
                {selected.impacted_services.length > 0 ? (
                  <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
                    <span className="font-semibold">
                      {selected.health.status === "down" ? "Down" : "Degraded"} —
                      impacting {selected.impacted_services.length} downstream
                      service{selected.impacted_services.length === 1 ? "" : "s"}:
                    </span>{" "}
                    {selected.impacted_services
                      .map((id) => nodesById.get(id)?.name ?? `#${id}`)
                      .join(", ")}
                  </div>
                ) : null}

                {/* Health & monitors */}
                <div className="border-t border-zinc-800 pt-4">
                  <div className="flex items-center justify-between">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
                      Health &amp; monitors
                    </h3>
                    <button
                      onClick={() => {
                        setLinkMonitorId("");
                        setShowLink(true);
                      }}
                      disabled={unlinkedMonitors.length === 0}
                      className={secondaryBtnCls}
                      title={
                        unlinkedMonitors.length === 0
                          ? "All monitors are already linked"
                          : undefined
                      }
                    >
                      <Link2 className="h-3.5 w-3.5" /> Link monitor
                    </button>
                  </div>
                  {selected.health.monitors.length === 0 ? (
                    <p className="mt-3 text-xs text-zinc-600">
                      No monitors linked — health reads as unknown until one is.
                    </p>
                  ) : (
                    <ul className="mt-3 space-y-2">
                      {selected.health.monitors.map((monitor) => (
                        <li
                          key={monitor.id}
                          className="flex items-center gap-3 rounded-lg border border-zinc-800 bg-zinc-950/60 px-3 py-2"
                        >
                          <div className="min-w-0 flex-1">
                            <p className="truncate text-sm text-zinc-200">
                              {monitor.name}
                              {!monitor.is_active ? (
                                <span className="ml-2 rounded-full border border-zinc-700 px-1.5 py-0.5 text-[9px] uppercase tracking-wide text-zinc-500">
                                  inactive
                                </span>
                              ) : null}
                            </p>
                            <p className="truncate text-[11px] text-zinc-600">
                              {monitor.last_checked_at
                                ? `last check ${fmtDateTime(monitor.last_checked_at)}`
                                : "never checked"}
                            </p>
                          </div>
                          <HealthBadge
                            status={monitor.is_active ? monitor.last_status ?? "unknown" : "unknown"}
                          />
                          <button
                            onClick={() => void doUnlinkMonitor(monitor.id)}
                            className={iconBtnDangerCls}
                            title="Unlink monitor"
                          >
                            <X className="h-3.5 w-3.5" />
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                {/* Dependencies */}
                <div className="border-t border-zinc-800 pt-4">
                  <div className="flex items-center justify-between">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
                      Dependencies
                    </h3>
                    <button
                      onClick={() => {
                        setDepTargetId("");
                        setDepRelationship("hard");
                        setShowDep(true);
                      }}
                      disabled={dependencyTargets.length === 0}
                      className={secondaryBtnCls}
                    >
                      <Plus className="h-3.5 w-3.5" /> Add dependency
                    </button>
                  </div>
                  {dependsOnEdges.length === 0 && selected.dependents.length === 0 ? (
                    <p className="mt-3 text-xs text-zinc-600">
                      No dependencies recorded — this service stands alone.
                    </p>
                  ) : (
                    <div className="mt-3 grid gap-4 sm:grid-cols-2">
                      <div>
                        <p className="text-[10px] uppercase tracking-wider text-zinc-600">
                          Depends on
                        </p>
                        {dependsOnEdges.length === 0 ? (
                          <p className="mt-1.5 text-xs text-zinc-700">—</p>
                        ) : (
                          <ul className="mt-1.5 space-y-1.5">
                            {dependsOnEdges.map((edge) => (
                              <li
                                key={edge.id}
                                className="flex items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-950/60 px-2.5 py-1.5"
                              >
                                <span className="min-w-0 flex-1 truncate text-xs text-zinc-300">
                                  {nodesById.get(edge.depends_on_service_id)
                                    ?.name ?? `#${edge.depends_on_service_id}`}
                                </span>
                                <span
                                  className={`shrink-0 rounded-full border px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wide ${
                                    edge.relationship_type === "hard"
                                      ? "border-rose-500/30 text-rose-400"
                                      : "border-zinc-700 text-zinc-500"
                                  }`}
                                >
                                  {edge.relationship_type}
                                </span>
                                <button
                                  onClick={() => void doRemoveDependency(edge.id)}
                                  className="shrink-0 rounded p-0.5 text-zinc-600 transition hover:text-rose-400"
                                  title="Remove dependency"
                                >
                                  <X className="h-3.5 w-3.5" />
                                </button>
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>
                      <div>
                        <p className="text-[10px] uppercase tracking-wider text-zinc-600">
                          Depended on by
                        </p>
                        {selected.dependents.length === 0 ? (
                          <p className="mt-1.5 text-xs text-zinc-700">—</p>
                        ) : (
                          <ul className="mt-1.5 space-y-1.5">
                            {selected.dependents.map((id) => (
                              <li
                                key={id}
                                className="truncate rounded-lg border border-zinc-800 bg-zinc-950/60 px-2.5 py-1.5 text-xs text-zinc-400"
                              >
                                {nodesById.get(id)?.name ?? `#${id}`}
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            ) : (
              <div className="flex h-full min-h-[16rem] items-center justify-center rounded-xl border border-zinc-800 bg-zinc-900/40 p-8 text-center">
                <p className="text-sm text-zinc-600">
                  Select a service to see its health, monitors, and dependency
                  graph.
                </p>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Create / edit service modal */}
      {showForm && !deprecated ? (
        <Modal
          title={editing ? "Edit service" : "New service"}
          onClose={() => setShowForm(false)}
        >
          <div className="space-y-4">
            <div>
              <label className={labelCls}>Name</label>
              <input
                className={inputCls}
                value={formName}
                onChange={(e) => setFormName(e.target.value)}
                maxLength={120}
                placeholder="Checkout API"
              />
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className={labelCls}>
                  Slug {editing ? "" : "(optional)"}
                </label>
                <input
                  className={inputCls}
                  value={formSlug}
                  onChange={(e) => setFormSlug(e.target.value)}
                  maxLength={120}
                  placeholder={
                    editing ? "checkout-api" : "derived from the name"
                  }
                />
              </div>
              <div>
                <label className={labelCls}>Tier</label>
                <select
                  className={inputCls}
                  value={formTier}
                  onChange={(e) => setFormTier(e.target.value as ServiceTier)}
                >
                  <option value="tier1">Tier 1 — business critical</option>
                  <option value="tier2">Tier 2 — important</option>
                  <option value="tier3">Tier 3 — nice to have</option>
                </select>
              </div>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className={labelCls}>Owner email (optional)</label>
                <input
                  className={inputCls}
                  value={formOwner}
                  onChange={(e) => setFormOwner(e.target.value)}
                  maxLength={255}
                  placeholder="platform@company.com"
                />
              </div>
              <div>
                <label className={labelCls}>Repo URL (optional)</label>
                <input
                  className={inputCls}
                  value={formRepo}
                  onChange={(e) => setFormRepo(e.target.value)}
                  maxLength={2048}
                  placeholder="https://github.com/acme/checkout"
                />
              </div>
            </div>
            <div>
              <label className={labelCls}>Description (optional)</label>
              <input
                className={inputCls}
                value={formDescription}
                onChange={(e) => setFormDescription(e.target.value)}
                maxLength={500}
                placeholder="What this service does and who relies on it"
              />
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button onClick={() => setShowForm(false)} className={secondaryBtnCls}>
                Cancel
              </button>
              <button
                onClick={() => void submitForm()}
                disabled={saving || !formName.trim()}
                className={primaryBtnCls}
              >
                {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                {editing ? "Save changes" : "Create service"}
              </button>
            </div>
          </div>
        </Modal>
      ) : null}

      {/* Link monitor modal */}
      {showLink && selected ? (
        <Modal
          title={`Link monitor to ${selected.name}`}
          onClose={() => setShowLink(false)}
        >
          <div className="space-y-4">
            <div>
              <label className={labelCls}>Monitor</label>
              <select
                className={inputCls}
                value={linkMonitorId}
                onChange={(e) =>
                  setLinkMonitorId(e.target.value === "" ? "" : Number(e.target.value))
                }
              >
                <option value="">Select a monitor…</option>
                {unlinkedMonitors.map((monitor) => (
                  <option key={monitor.id} value={monitor.id}>
                    {monitor.name} ({monitor.url})
                  </option>
                ))}
              </select>
              {unlinkedMonitors.length === 0 ? (
                <p className="mt-2 text-xs text-zinc-600">
                  Every monitor is already linked to this service.
                </p>
              ) : null}
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button onClick={() => setShowLink(false)} className={secondaryBtnCls}>
                Cancel
              </button>
              <button
                onClick={() => void doLinkMonitor()}
                disabled={linkMonitorId === ""}
                className={primaryBtnCls}
              >
                <Link2 className="h-4 w-4" /> Link monitor
              </button>
            </div>
          </div>
        </Modal>
      ) : null}

      {/* Add dependency modal */}
      {showDep && selected ? (
        <Modal
          title={`Add dependency for ${selected.name}`}
          onClose={() => setShowDep(false)}
        >
          <div className="space-y-4">
            <p className="text-xs text-zinc-500">
              Record that <span className="text-zinc-300">{selected.name}</span>{" "}
              depends on another service. Cycles and self-dependencies are
              rejected.
            </p>
            <div>
              <label className={labelCls}>Depends on</label>
              <select
                className={inputCls}
                value={depTargetId}
                onChange={(e) =>
                  setDepTargetId(e.target.value === "" ? "" : Number(e.target.value))
                }
              >
                <option value="">Select a service…</option>
                {dependencyTargets.map((service) => (
                  <option key={service.id} value={service.id}>
                    {service.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className={labelCls}>Relationship</label>
              <select
                className={inputCls}
                value={depRelationship}
                onChange={(e) =>
                  setDepRelationship(e.target.value as DependencyRelationship)
                }
              >
                <option value="hard">Hard — failure propagates firmly</option>
                <option value="soft">Soft — degrades gracefully</option>
              </select>
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button onClick={() => setShowDep(false)} className={secondaryBtnCls}>
                Cancel
              </button>
              <button
                onClick={() => void doAddDependency()}
                disabled={depTargetId === ""}
                className={primaryBtnCls}
              >
                <Plus className="h-4 w-4" /> Add dependency
              </button>
            </div>
          </div>
        </Modal>
      ) : null}
    </div>
  );
}