"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  ClipboardList,
  FileText,
  Loader2,
  Pencil,
  Plus,
  Settings2,
  Siren,
  Trash2,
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
import type {
  IncidentSeverity,
  IncidentTemplate,
  MeResponse,
  Monitor,
  Runbook,
} from "@/lib/types";

const SEVERITIES: IncidentSeverity[] = ["critical", "major", "minor"];

const iconBtnCls =
  "rounded-lg border border-zinc-800 p-1.5 text-zinc-500 transition hover:border-zinc-600 hover:text-zinc-200";
const iconBtnDangerCls =
  "rounded-lg border border-zinc-800 p-1.5 text-zinc-600 transition hover:border-rose-500/40 hover:text-rose-400";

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

interface TemplateModalState {
  mode: "create" | "edit";
  /** Set when editing. */
  id?: number;
  name: string;
  slug: string;
  defaultTitle: string;
  defaultSeverity: IncidentSeverity;
  defaultMessage: string;
  isPublic: boolean;
  defaultRunbookId: number | "";
}

interface DeclareModalState {
  template: IncidentTemplate;
  title: string;
  severity: IncidentSeverity;
  message: string;
  isPublic: boolean;
  monitorId: number | "";
}

export default function TemplatesPage() {
  const [me, setMe] = useState<MeResponse | null>(null);
  const [templates, setTemplates] = useState<IncidentTemplate[]>([]);
  const [runbooks, setRunbooks] = useState<Runbook[]>([]);
  const [monitors, setMonitors] = useState<Monitor[]>([]);
  const [loading, setLoading] = useState(true);
  // M7 R0: when the AI-first UI is on, this page shows a deprecation
  // notice instead of the CRUD UI (writes are 410 on the backend).
  const [deprecated, setDeprecated] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [modal, setModal] = useState<TemplateModalState | null>(null);
  // Template whose declare overrides are being tuned (optional modal).
  const [declareModal, setDeclareModal] = useState<DeclareModalState | null>(null);
  // Set after a successful quick-declare (banner with a link to incidents).
  const [declaredId, setDeclaredId] = useState<number | null>(null);

  // Only owners/admins may mutate templates (backend 403s members).
  const isWriter = me?.role === "owner" || me?.role === "admin";

  const refresh = useCallback(async () => {
    const [templateList, runbookList, monitorList] = await Promise.all([
      api.listIncidentTemplates(),
      api.listRunbooks(),
      api.listMonitors(),
    ]);
    setTemplates(templateList);
    setRunbooks(runbookList);
    setMonitors(monitorList);
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      // Resolve the AI-first flag first; when on, render the
      // deprecation notice without fetching templates/runbooks/monitors.
      try {
        const settings = await api.getAiSettings();
        if (cancelled) return;
        if (isAiFirstUiEnabled(settings)) {
          setDeprecated(true);
          setLoading(false);
          return;
        }
      } catch {
        // Settings fetch failure fails open: keep the legacy UI.
      }
      try {
        const meResp = await api.me();
        if (!cancelled) setMe(meResp);
        await refresh();
      } catch (err) {
        if (!cancelled) setError(errorMessage(err));
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [refresh]);

  function openCreate() {
    setModal({
      mode: "create",
      name: "",
      slug: "",
      defaultTitle: "",
      defaultSeverity: "major",
      defaultMessage: "",
      isPublic: true,
      defaultRunbookId: "",
    });
  }

  function openEdit(template: IncidentTemplate) {
    setModal({
      mode: "edit",
      id: template.id,
      name: template.name,
      slug: template.slug,
      defaultTitle: template.default_title,
      defaultSeverity: template.default_severity,
      defaultMessage: template.default_message ?? "",
      isPublic: template.is_public,
      defaultRunbookId: template.default_runbook_id ?? "",
    });
  }

  async function saveTemplate() {
    if (!modal) return;
    setBusy(true);
    setError(null);
    try {
      const base = {
        name: modal.name.trim(),
        default_title: modal.defaultTitle.trim(),
        default_severity: modal.defaultSeverity,
        default_message: modal.defaultMessage.trim() || null,
        is_public: modal.isPublic,
        default_runbook_id: modal.defaultRunbookId === "" ? null : modal.defaultRunbookId,
      };
      if (modal.mode === "create") {
        await api.createIncidentTemplate({
          ...base,
          ...(modal.slug.trim() ? { slug: modal.slug.trim() } : {}),
        });
      } else if (modal.id !== undefined) {
        await api.patchIncidentTemplate(modal.id, {
          ...base,
          ...(modal.slug.trim() ? { slug: modal.slug.trim() } : {}),
        });
      }
      setModal(null);
      await refresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function removeTemplate(template: IncidentTemplate) {
    if (
      !window.confirm(
        `Delete template "${template.name}"? Incidents already declared from it are kept.`
      )
    ) {
      return;
    }
    setError(null);
    try {
      await api.deleteIncidentTemplate(template.id);
      await refresh();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  /** One-click declare: open an incident with the template's defaults. */
  async function declareNow(template: IncidentTemplate) {
    setBusy(true);
    setError(null);
    setDeclaredId(null);
    try {
      const result = await api.declareIncidentFromTemplate(template.id);
      setDeclaredId(result.incident.id);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  function openDeclareModal(template: IncidentTemplate) {
    setDeclareModal({
      template,
      title: template.default_title,
      severity: template.default_severity,
      message: template.default_message ?? "",
      isPublic: template.is_public,
      monitorId: "",
    });
  }

  async function submitDeclare() {
    if (!declareModal) return;
    const { template } = declareModal;
    setBusy(true);
    setError(null);
    setDeclaredId(null);
    try {
      const result = await api.declareIncidentFromTemplate(template.id, {
        title: declareModal.title.trim() || undefined,
        severity: declareModal.severity,
        // An empty message declares without an initial update.
        message: declareModal.message.trim() || null,
        is_public: declareModal.isPublic,
        ...(declareModal.monitorId === "" ? {} : { monitor_id: declareModal.monitorId }),
      });
      setDeclaredId(result.incident.id);
      setDeclareModal(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  function runbookName(runbookId: number | null | undefined): string | null {
    if (runbookId == null) return null;
    return runbooks.find((r) => r.id === runbookId)?.name ?? null;
  }

  if (deprecated) {
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">
            Incident templates
          </h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Incident templates are deprecated.
          </p>
        </div>
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-5 py-4 text-sm text-amber-200">
          <p className="font-medium">Templates have been replaced by the AI Incident Commander.</p>
          <p className="mt-2 text-amber-100/80">
            Incidents are now auto-investigated when they open, so
            hand-authored templates are read-only. Existing templates
            remain readable and exportable through the API until the
            templates API is removed — no data is deleted by this change.
          </p>
          <p className="mt-4 flex flex-wrap gap-3">
            <Link
              href="/dashboard/incidents"
              className="rounded-lg bg-emerald-500 px-4 py-2 font-medium text-zinc-950 transition hover:bg-emerald-400"
            >
              Manage incidents
            </Link>
            <Link
              href="/dashboard/agent-triage"
              className="rounded-lg border border-amber-500/40 px-4 py-2 font-medium text-amber-100 transition hover:bg-amber-500/10"
            >
              Open AI triage
            </Link>
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">
            Incident templates
          </h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Reusable incident declarations. One click opens an incident with
            the template&apos;s title, severity and opening message — and
            starts its default runbook automatically.
          </p>
        </div>
        {isWriter && !loading ? (
          <button onClick={openCreate} className={primaryBtnCls}>
            <Plus className="h-4 w-4" /> New template
          </button>
        ) : null}
      </div>

      {error ? (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      ) : null}

      {declaredId !== null ? (
        <div className="flex items-center justify-between gap-3 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-300">
          <span>
            Incident #{declaredId} declared.{" "}
            <Link
              href="/dashboard/incidents"
              className="font-medium underline underline-offset-2 hover:text-emerald-200"
            >
              View incidents
            </Link>
          </span>
          <button
            onClick={() => setDeclaredId(null)}
            className="text-emerald-400/70 transition hover:text-emerald-200"
            aria-label="Dismiss"
          >
            ✕
          </button>
        </div>
      ) : null}

      {loading && templates.length === 0 ? (
        <div className="flex justify-center py-16">
          <Loader2 className="h-6 w-6 animate-spin text-emerald-400" />
        </div>
      ) : templates.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 py-16 text-center">
          <ClipboardList className="mx-auto h-8 w-8 text-zinc-700" />
          <p className="mt-3 text-sm text-zinc-400">No incident templates yet.</p>
          <p className="mt-1 text-xs text-zinc-600">
            Capture the incident you declare every time — &ldquo;Database
            outage&rdquo;, &ldquo;CDN degradation&rdquo; — and open it in one
            click, runbook attached.
          </p>
          {isWriter ? (
            <button onClick={openCreate} className={`${primaryBtnCls} mt-4`}>
              <Plus className="h-4 w-4" /> New template
            </button>
          ) : null}
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {templates.map((template) => {
            const runbook = runbookName(template.default_runbook_id);
            return (
              <div
                key={template.id}
                className="flex flex-col rounded-xl border border-zinc-800 bg-zinc-900/60 p-4 transition hover:border-zinc-700"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-zinc-100">
                      {template.name}
                    </p>
                    <p className="truncate text-[11px] text-zinc-600">
                      /{template.slug}
                    </p>
                  </div>
                  {isWriter ? (
                    <div className="flex shrink-0 items-center gap-1.5">
                      <button
                        onClick={() => openEdit(template)}
                        className={iconBtnCls}
                        title="Edit template"
                      >
                        <Pencil className="h-3.5 w-3.5" />
                      </button>
                      <button
                        onClick={() => void removeTemplate(template)}
                        className={iconBtnDangerCls}
                        title="Delete template"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  ) : null}
                </div>

                <p className="mt-2 line-clamp-2 text-xs text-zinc-400">
                  {template.default_title}
                </p>
                {template.default_message ? (
                  <p className="mt-1.5 line-clamp-2 text-xs text-zinc-600">
                    {template.default_message}
                  </p>
                ) : null}

                <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-zinc-800 pt-3 text-[10px] uppercase tracking-wider text-zinc-600">
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-medium normal-case tracking-normal ${severityCls(
                      template.default_severity
                    )}`}
                  >
                    {template.default_severity}
                  </span>
                  <span
                    className={`rounded-full px-2 py-0.5 normal-case tracking-normal ${
                      template.is_public
                        ? "border border-emerald-500/30 bg-emerald-500/10 text-emerald-400"
                        : "border border-zinc-800 text-zinc-500"
                    }`}
                  >
                    {template.is_public ? "public update" : "internal"}
                  </span>
                  {runbook ? (
                    <span className="flex items-center gap-1 rounded-full border border-zinc-800 px-2 py-0.5 normal-case tracking-normal text-zinc-500">
                      <FileText className="h-3 w-3" /> {runbook}
                    </span>
                  ) : null}
                </div>

                {isWriter ? (
                  <div className="mt-3 flex items-center gap-2">
                    <button
                      onClick={() => void declareNow(template)}
                      disabled={busy}
                      className="inline-flex flex-1 items-center justify-center gap-2 rounded-lg bg-emerald-500 px-3 py-2 text-sm font-semibold text-zinc-950 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-50"
                      title="Declare an incident with the template defaults"
                    >
                      <Siren className="h-4 w-4" /> Declare
                    </button>
                    <button
                      onClick={() => openDeclareModal(template)}
                      disabled={busy}
                      className={secondaryBtnCls}
                      title="Declare with overrides"
                    >
                      <Settings2 className="h-4 w-4" />
                    </button>
                  </div>
                ) : null}
              </div>
            );
          })}
        </div>
      )}

      {/* Create / edit template modal */}
      {modal ? (
        <Modal
          title={modal.mode === "create" ? "New incident template" : "Edit template"}
          onClose={() => setModal(null)}
        >
          <div className="space-y-4">
            <div>
              <label className={labelCls}>Name</label>
              <input
                className={inputCls}
                value={modal.name}
                onChange={(e) => setModal({ ...modal, name: e.target.value })}
                placeholder="Database outage"
                maxLength={120}
              />
            </div>
            <div>
              <label className={labelCls}>Slug (optional)</label>
              <input
                className={inputCls}
                value={modal.slug}
                onChange={(e) => setModal({ ...modal, slug: e.target.value })}
                placeholder="database-outage"
                maxLength={120}
              />
              <p className="mt-1 text-[11px] text-zinc-600">
                Derived from the name when left empty. Unique within the org.
              </p>
            </div>
            <div>
              <label className={labelCls}>Default incident title</label>
              <input
                className={inputCls}
                value={modal.defaultTitle}
                onChange={(e) =>
                  setModal({ ...modal, defaultTitle: e.target.value })
                }
                placeholder="Database outage — investigating"
                maxLength={255}
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className={labelCls}>Default severity</label>
                <select
                  className={inputCls}
                  value={modal.defaultSeverity}
                  onChange={(e) =>
                    setModal({
                      ...modal,
                      defaultSeverity: e.target.value as IncidentSeverity,
                    })
                  }
                >
                  {SEVERITIES.map((severity) => (
                    <option key={severity} value={severity}>
                      {severity}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className={labelCls}>Default runbook</label>
                <select
                  className={inputCls}
                  value={modal.defaultRunbookId}
                  onChange={(e) =>
                    setModal({
                      ...modal,
                      defaultRunbookId:
                        e.target.value === "" ? "" : Number(e.target.value),
                    })
                  }
                >
                  <option value="">None</option>
                  {runbooks.map((runbook) => (
                    <option key={runbook.id} value={runbook.id}>
                      {runbook.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div>
              <label className={labelCls}>Default message (optional)</label>
              <textarea
                className={`${inputCls} min-h-20`}
                value={modal.defaultMessage}
                onChange={(e) =>
                  setModal({ ...modal, defaultMessage: e.target.value })
                }
                placeholder="Opening message for the incident timeline"
                maxLength={4000}
              />
            </div>
            <label className="flex items-center gap-2 text-sm text-zinc-300">
              <input
                type="checkbox"
                checked={modal.isPublic}
                onChange={(e) =>
                  setModal({ ...modal, isPublic: e.target.checked })
                }
                className="h-4 w-4 rounded border-zinc-700 bg-zinc-950 text-emerald-500"
              />
              Initial update is public (shown on the status page)
            </label>
            <div className="flex justify-end gap-2 pt-2">
              <button
                onClick={() => setModal(null)}
                className={secondaryBtnCls}
                disabled={busy}
              >
                Cancel
              </button>
              <button
                onClick={() => void saveTemplate()}
                className={primaryBtnCls}
                disabled={
                  busy || !modal.name.trim() || !modal.defaultTitle.trim()
                }
              >
                {busy ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Plus className="h-4 w-4" />
                )}
                {modal.mode === "create" ? "Create template" : "Save changes"}
              </button>
            </div>
          </div>
        </Modal>
      ) : null}

      {/* Declare-with-overrides modal */}
      {declareModal ? (
        <Modal
          title={`Declare from "${declareModal.template.name}"`}
          onClose={() => setDeclareModal(null)}
        >
          <div className="space-y-4">
            <div>
              <label className={labelCls}>Incident title</label>
              <input
                className={inputCls}
                value={declareModal.title}
                onChange={(e) =>
                  setDeclareModal({ ...declareModal, title: e.target.value })
                }
                maxLength={255}
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className={labelCls}>Severity</label>
                <select
                  className={inputCls}
                  value={declareModal.severity}
                  onChange={(e) =>
                    setDeclareModal({
                      ...declareModal,
                      severity: e.target.value as IncidentSeverity,
                    })
                  }
                >
                  {SEVERITIES.map((severity) => (
                    <option key={severity} value={severity}>
                      {severity}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className={labelCls}>Monitor (optional)</label>
                <select
                  className={inputCls}
                  value={declareModal.monitorId}
                  onChange={(e) =>
                    setDeclareModal({
                      ...declareModal,
                      monitorId:
                        e.target.value === "" ? "" : Number(e.target.value),
                    })
                  }
                >
                  <option value="">None</option>
                  {monitors.map((monitor) => (
                    <option key={monitor.id} value={monitor.id}>
                      {monitor.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div>
              <label className={labelCls}>Initial message (optional)</label>
              <textarea
                className={`${inputCls} min-h-20`}
                value={declareModal.message}
                onChange={(e) =>
                  setDeclareModal({ ...declareModal, message: e.target.value })
                }
                placeholder="Leave empty to declare without an update"
                maxLength={4000}
              />
            </div>
            <label className="flex items-center gap-2 text-sm text-zinc-300">
              <input
                type="checkbox"
                checked={declareModal.isPublic}
                onChange={(e) =>
                  setDeclareModal({ ...declareModal, isPublic: e.target.checked })
                }
                className="h-4 w-4 rounded border-zinc-700 bg-zinc-950 text-emerald-500"
              />
              Initial update is public (shown on the status page)
            </label>
            <div className="flex justify-end gap-2 pt-2">
              <button
                onClick={() => setDeclareModal(null)}
                className={secondaryBtnCls}
                disabled={busy}
              >
                Cancel
              </button>
              <button
                onClick={() => void submitDeclare()}
                className={primaryBtnCls}
                disabled={busy || !declareModal.title.trim()}
              >
                {busy ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Siren className="h-4 w-4" />
                )}
                Declare incident
              </button>
            </div>
          </div>
        </Modal>
      ) : null}
    </div>
  );
}