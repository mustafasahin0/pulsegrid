"use client";

import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  CheckCheck,
  Crown,
  Download,
  FileText,
  ListChecks,
  Loader2,
  Lock,
  Megaphone,
  Plus,
  Send,
  Trash2,
  Wrench,
  X,
} from "lucide-react";

import { ActionItemsPanel } from "@/components/action-items-panel";
import { AgentCommander } from "@/components/agent-commander";
import {
  IncidentStatusBadge,
  SeverityBadge,
  SuppressedBadge,
} from "@/components/badges";
import {
  Modal,
  inputCls,
  labelCls,
  primaryBtnCls,
  secondaryBtnCls,
} from "@/components/modal";
import { useOrgEvents, type OrgEvent } from "@/hooks/useOrgEvents";
import { isAiFirstUiEnabled } from "@/lib/ai-first-ui";
import { api, errorMessage } from "@/lib/api";
import {
  mentionPickerQuery,
  splitCommentBody,
} from "@/lib/comment-mentions";
import type {
  Heartbeat,
  Incident,
  IncidentComment,
  IncidentRole,
  IncidentRoleName,
  IncidentRunbookRun,
  IncidentStatus,
  IncidentUpdate,
  MeResponse,
  Monitor,
  OrgMember,
  Postmortem,
  PostmortemActionItem,
  Runbook,
  RunbookRunStatus,
  SimilarIncident,
  StatusUpdateDraft,
} from "@/lib/types";

const STATUS_FLOW: IncidentStatus[] = [
  "investigating",
  "identified",
  "monitoring",
  "resolved",
];

/** Pill colors for a runbook run's execution status (V7.1). */
const RUN_STATUS_CLS: Record<RunbookRunStatus, string> = {
  in_progress: "border-sky-500/30 bg-sky-500/10 text-sky-400",
  completed: "border-emerald-500/30 bg-emerald-500/10 text-emerald-400",
  abandoned: "border-rose-500/30 bg-rose-500/10 text-rose-400",
};

/** The four incident-command roles (V7.3) — icon, blurb, accent color. */
const ROLE_META: Record<
  IncidentRoleName,
  { label: string; description: string; icon: typeof Crown; cls: string }
> = {
  commander: {
    label: "Commander",
    description: "Leads the response and makes the calls.",
    icon: Crown,
    cls: "border-amber-500/30 bg-amber-500/10 text-amber-400",
  },
  comms: {
    label: "Comms",
    description: "Keeps users and stakeholders in the loop.",
    icon: Megaphone,
    cls: "border-sky-500/30 bg-sky-500/10 text-sky-400",
  },
  scribe: {
    label: "Scribe",
    description: "Takes the notes and keeps the timeline straight.",
    icon: FileText,
    cls: "border-emerald-500/30 bg-emerald-500/10 text-emerald-400",
  },
  responder: {
    label: "Responder",
    description: "Digs into the fix.",
    icon: Wrench,
    cls: "border-violet-500/30 bg-violet-500/10 text-violet-400",
  },
};

const ROLE_NAMES = Object.keys(ROLE_META) as IncidentRoleName[];

function fmtDateTime(iso: string): string {
  return new Date(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** Parse the `?incident=` deep link (push-notification target). Only a
 * positive integer string counts; anything else is ignored silently. */
function parseIncidentDeepLink(raw: string | null): number | null {
  if (raw === null || !/^\d+$/.test(raw)) return null;
  const id = Number.parseInt(raw, 10);
  return Number.isSafeInteger(id) && id > 0 ? id : null;
}

function IncidentsPageInner() {
  const searchParams = useSearchParams();
  // Capture the deep-link id once, on first render: later navigations
  // keep `selectedId` as the source of truth.
  const deepLinkIdRef = useRef<number | null | undefined>(undefined);
  if (deepLinkIdRef.current === undefined) {
    deepLinkIdRef.current = parseIncidentDeepLink(
      searchParams.get("incident"),
    );
  }
  const deepLinkAppliedRef = useRef(false);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [monitors, setMonitors] = useState<Monitor[]>([]);
  const [heartbeats, setHeartbeats] = useState<Heartbeat[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [updates, setUpdates] = useState<IncidentUpdate[]>([]);

  // Internal incident comments (separate from the public Timeline).
  const [comments, setComments] = useState<IncidentComment[]>([]);
  const [commentTotal, setCommentTotal] = useState(0);
  const [commentOffset, setCommentOffset] = useState(0);
  const [commentLoading, setCommentLoading] = useState(false);
  const [newComment, setNewComment] = useState("");
  const [commentBusy, setCommentBusy] = useState(false);
  const [editingCommentId, setEditingCommentId] = useState<number | null>(null);
  const [editBody, setEditBody] = useState("");
  // R0: when the AI-first UI is on, the manual comment composer is
  // hidden behind a deprecation notice linking to the copilot; the
  // comment list and edit/delete correction controls stay visible. A
  // settings fetch failure fails open (composer visible).
  const [commentComposerDeprecated, setCommentComposerDeprecated] =
    useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [showCreate, setShowCreate] = useState(false);
  const [createForm, setCreateForm] = useState({
    monitor_id: "",
    title: "",
    severity: "major",
  });

  const [newUpdate, setNewUpdate] = useState("");
  const [newUpdatePublic, setNewUpdatePublic] = useState(true);

  // V11.2: similar incidents for the selected incident.
  const [similar, setSimilar] = useState<SimilarIncident[]>([]);
  // M7 R0: when the AI-first UI is on, the similar-incidents panel is
  // hidden behind a deprecation notice (the API stays read-only /
  // exportable). A settings fetch failure fails open (panel visible).
  const [similarDeprecated, setSimilarDeprecated] = useState(false);

  // V7.1: runbook checklists attached to the selected incident.
  const [runbooks, setRunbooks] = useState<Runbook[]>([]);
  const [runbookRuns, setRunbookRuns] = useState<IncidentRunbookRun[]>([]);
  const [showAttach, setShowAttach] = useState(false);
  const [runBusy, setRunBusy] = useState(false);

  // V7.3: incident-command role board for the selected incident.
  const [me, setMe] = useState<MeResponse | null>(null);
  const [members, setMembers] = useState<OrgMember[]>([]);
  const [roles, setRoles] = useState<IncidentRole[]>([]);
  const [showRoleModal, setShowRoleModal] = useState(false);
  const [roleForm, setRoleForm] = useState<{
    user_id: string;
    role: IncidentRoleName;
  }>({ user_id: "", role: "commander" });
  const [roleBusy, setRoleBusy] = useState(false);
  // M7 R0: when the AI-first UI is on, role assign/remove controls are
  // hidden (writes are 410 on the backend); the read-only role list
  // stays visible. A settings fetch failure fails open (flag off).
  const [rolesDeprecated, setRolesDeprecated] = useState(false);

  // V4.4: postmortem editor (resolved incidents only).
  const [postmortem, setPostmortem] = useState<Postmortem | null>(null);
  const [pmModal, setPmModal] = useState(false);
  const [pmForm, setPmForm] = useState({
    summary: "",
    root_cause: "",
    impact: "",
    action_items: [] as PostmortemActionItem[],
    is_public: false,
  });

  // M5: AI status-update drafts + AI postmortem drafting/publishing.
  // Drafts never post automatically; approvals require owner/admin.
  const [statusDrafts, setStatusDrafts] = useState<StatusUpdateDraft[]>([]);
  const [draftBusy, setDraftBusy] = useState(false);

  const selected = incidents.find((i) => i.id === selectedId) ?? null;
  // V7.3: only owners/admins may assign or remove roles (backend 403s members).
  const isWriter = me?.role === "owner" || me?.role === "admin";

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [inc, mons, hbs, rbs, meResp, memResp] = await Promise.all([
        api.listIncidents(),
        api.listMonitors(),
        api.listHeartbeats(),
        api.listRunbooks(),
        api.me(),
        api.listMembers(),
      ]);
      setIncidents(inc);
      setMonitors(mons);
      setHeartbeats(hbs);
      setRunbooks(rbs);
      setMe(meResp);
      setMembers(memResp.members);
      setSelectedId((prev) => {
        // First load only: honour `?incident=<id>` when it names an
        // incident in the fetched list; unknown ids fall through to
        // the usual first-incident selection, no error banner.
        if (!deepLinkAppliedRef.current) {
          deepLinkAppliedRef.current = true;
          const deepLinkId = deepLinkIdRef.current;
          if (
            typeof deepLinkId === "number" &&
            inc.some((i) => i.id === deepLinkId)
          ) {
            return deepLinkId;
          }
        }
        return prev !== null && inc.some((i) => i.id === prev)
          ? prev
          : inc[0]?.id ?? null;
      });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  // M7 R0: resolve the AI-first flag for the role board. Fail open on
  // fetch error so the legacy assign/remove controls stay visible.
  useEffect(() => {
    let cancelled = false;
    api
      .getAiSettings()
      .then((settings) => {
        if (!cancelled && isAiFirstUiEnabled(settings)) {
          setRolesDeprecated(true);
        }
      })
      .catch(() => {
        // Settings fetch failure fails open: keep the legacy UI.
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // M7 R0: resolve the AI-first flag for the similar-incidents panel.
  // Fail open on fetch error so the legacy panel stays visible.
  useEffect(() => {
    let cancelled = false;
    api
      .getAiSettings()
      .then((settings) => {
        if (!cancelled && isAiFirstUiEnabled(settings)) {
          setSimilarDeprecated(true);
        }
      })
      .catch(() => {
        // Settings fetch failure fails open: keep the legacy UI.
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // R0: resolve the AI-first flag for the manual comment composer.
  // Fail open on fetch error so the legacy composer stays visible.
  useEffect(() => {
    let cancelled = false;
    api
      .getAiSettings()
      .then((settings) => {
        if (!cancelled && isAiFirstUiEnabled(settings)) {
          setCommentComposerDeprecated(true);
        }
      })
      .catch(() => {
        // Settings fetch failure fails open: keep the legacy UI.
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (selectedId === null) {
      setUpdates([]);
      return;
    }
    let cancelled = false;
    api
      .listIncidentUpdates(selectedId)
      .then((u) => {
        if (!cancelled) setUpdates(u);
      })
      .catch((err) => {
        if (!cancelled) setError(errorMessage(err));
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId, incidents]);

  // Internal comments: reset pagination on selection change.
  useEffect(() => {
    if (selectedId === null) {
      setComments([]);
      setCommentTotal(0);
      setCommentOffset(0);
      return;
    }
    setCommentOffset(0);
    let cancelled = false;
    setCommentLoading(true);
    api
      .listIncidentComments(selectedId, 50, 0)
      .then((resp) => {
        if (!cancelled) {
          setComments(resp.items);
          setCommentTotal(resp.total);
          setCommentOffset(0);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setComments([]);
          setCommentTotal(0);
          setError(errorMessage(err));
        }
      })
      .finally(() => {
        if (!cancelled) setCommentLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  async function loadMoreComments() {
    if (!selected || commentBusy) return;
    const nextOffset = commentOffset + comments.length;
    setCommentBusy(true);
    try {
      const resp = await api.listIncidentComments(selected.id, 50, nextOffset);
      setComments((prev) => [...prev, ...resp.items]);
      setCommentTotal(resp.total);
      setCommentOffset(nextOffset);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setCommentBusy(false);
    }
  }

  async function refreshComments() {
    if (!selected) return;
    const resp = await api.listIncidentComments(selected.id, 50, 0);
    setComments(resp.items);
    setCommentTotal(resp.total);
    setCommentOffset(0);
  }

  async function submitComment(e: React.FormEvent) {
    e.preventDefault();
    if (!selected || !newComment.trim()) return;
    setCommentBusy(true);
    setError(null);
    try {
      await api.createIncidentComment(selected.id, newComment.trim());
      setNewComment("");
      await refreshComments();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setCommentBusy(false);
    }
  }

  async function submitEdit(e: React.FormEvent) {
    e.preventDefault();
    if (!selected || editingCommentId === null || !editBody.trim()) return;
    setCommentBusy(true);
    setError(null);
    try {
      await api.patchIncidentComment(selected.id, editingCommentId, editBody.trim());
      setEditingCommentId(null);
      setEditBody("");
      await refreshComments();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setCommentBusy(false);
    }
  }

  async function removeComment(commentId: number) {
    if (!selected) return;
    setCommentBusy(true);
    setError(null);
    try {
      await api.deleteIncidentComment(selected.id, commentId);
      await refreshComments();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setCommentBusy(false);
    }
  }

  // V11.2: similar-incident panel for the selected incident. Skipped
  // once the M7 R0 deprecation flag is on.
  useEffect(() => {
    if (similarDeprecated || selectedId === null) {
      setSimilar([]);
      return;
    }
    let cancelled = false;
    api
      .similarIncidents(selectedId)
      .then((rows) => {
        if (!cancelled) setSimilar(rows);
      })
      .catch(() => {
        if (!cancelled) setSimilar([]);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId, similarDeprecated]);

  // V7.1: runbook runs attached to the selected incident. Keyed on
  // `incidents` like the timeline effect so runs auto-attached at incident
  // creation (trigger monitors) show up without a manual reload.
  useEffect(() => {
    if (selectedId === null) {
      setRunbookRuns([]);
      return;
    }
    let cancelled = false;
    api
      .listIncidentRunbooks(selectedId)
      .then((runs) => {
        if (!cancelled) setRunbookRuns(runs);
      })
      .catch((err) => {
        if (!cancelled) setError(errorMessage(err));
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId, incidents]);

  // V7.3: role board for the selected incident. Roles only change through
  // this page's own mutations, so `selectedId` alone is the right key.
  useEffect(() => {
    if (selectedId === null) {
      setRoles([]);
      return;
    }
    let cancelled = false;
    api
      .listIncidentRoles(selectedId)
      .then((r) => {
        if (!cancelled) setRoles(r);
      })
      .catch((err) => {
        if (!cancelled) setError(errorMessage(err));
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  // V4.4: load the postmortem when a resolved incident is selected (404 =
  // none written yet — the editor then opens blank).
  useEffect(() => {
    if (selectedId === null) {
      setPostmortem(null);
      return;
    }
    const inc = incidents.find((i) => i.id === selectedId);
    if (!inc || inc.status !== "resolved") {
      setPostmortem(null);
      return;
    }
    let cancelled = false;
    api
      .getPostmortem(selectedId)
      .then((pm) => {
        if (!cancelled) setPostmortem(pm);
      })
      .catch(() => {
        if (!cancelled) setPostmortem(null);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId, incidents]);

  // M5: load AI status-update drafts for the selected incident.
  useEffect(() => {
    if (selectedId === null) {
      setStatusDrafts([]);
      return;
    }
    let cancelled = false;
    api
      .listStatusUpdateDrafts(selectedId)
      .then((drafts) => {
        if (!cancelled) setStatusDrafts(drafts);
      })
      .catch(() => {
        if (!cancelled) setStatusDrafts([]);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  // Realtime updates: incidents opened/resolved by monitors appear and
  // resolve in place; the timeline effect above refetches on incidents
  // change, so auto-resolution notes show up without a reload.
  const orgIdRef = useRef(0);
  const handleEvent = useCallback((event: OrgEvent) => {
    if (event.event === "connected") {
      orgIdRef.current = event.org_id;
      return;
    }
    if (event.event === "incident.opened") {
      const body = event.incident;
      setIncidents((prev) => {
        if (prev.some((i) => i.id === body.id)) return prev;
        const fresh: Incident = {
          id: body.id,
          org_id: orgIdRef.current,
          // V4.1: heartbeat incidents arrive with monitor: null.
          monitor_id: body.monitor?.id ?? null,
          heartbeat_id: body.heartbeat?.id ?? null,
          title: body.title,
          severity: body.severity,
          status: body.status,
          started_at: event.timestamp,
          resolved_at: null,
          acknowledged_at: null,
          acknowledged_by: null,
          created_at: event.timestamp,
        };
        return [fresh, ...prev];
      });
    } else if (event.event === "incident.resolved") {
      const { id } = event.incident;
      setIncidents((prev) =>
        prev.map((i) =>
          i.id === id
            ? {
                ...i,
                status: "resolved" as IncidentStatus,
                resolved_at: event.timestamp,
              }
            : i
        )
      );
    } else if (event.event === "incident.updated") {
      // V3.2: acknowledgement (or another field change) — update in place;
      // the timeline effect refetches because `incidents` changed.
      const { id } = event.incident;
      setIncidents((prev) =>
        prev.map((i) =>
          i.id === id
            ? {
                ...i,
                status: event.incident.status,
                acknowledged_at: event.incident.acknowledged_at,
                acknowledged_by: event.incident.acknowledged_by,
              }
            : i
        )
      );
    }
  }, []);

  useOrgEvents({ onEvent: handleEvent });

  /** "Monitor: X" / "Heartbeat: Y" label for an incident's source (V4.1). */
  function targetLabel(inc: Incident): string {
    if (inc.heartbeat_id !== null) {
      const hb = heartbeats.find((h) => h.id === inc.heartbeat_id);
      return `Heartbeat: ${hb?.name ?? `#${inc.heartbeat_id}`}`;
    }
    const name =
      inc.monitor_id !== null
        ? monitors.find((m) => m.id === inc.monitor_id)?.name ??
          `#${inc.monitor_id}`
        : "?";
    return `Monitor: ${name}`;
  }

  async function acknowledge() {
    if (!selected) return;
    setBusy(true);
    try {
      await api.acknowledgeIncident(selected.id);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function setStatus(status: IncidentStatus) {
    if (!selected || selected.status === status) return;
    setBusy(true);
    try {
      await api.patchIncident(selected.id, { status });
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function addUpdate(e: React.FormEvent) {
    e.preventDefault();
    if (!selected || !newUpdate.trim()) return;
    setBusy(true);
    try {
      await api.addIncidentUpdate(selected.id, newUpdate.trim(), newUpdatePublic);
      setNewUpdate("");
      setNewUpdatePublic(true);
      const u = await api.listIncidentUpdates(selected.id);
      setUpdates(u);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  // --- V7.1: runbook checklists -------------------------------------------------

  /** Check/uncheck a step; the backend auto-completes the run when all are done. */
  async function toggleRunStep(run: IncidentRunbookRun, index: number) {
    if (!selected || runBusy) return;
    const next = run.completed_steps.includes(index)
      ? run.completed_steps.filter((i) => i !== index)
      : [...run.completed_steps, index].sort((a, b) => a - b);
    setRunBusy(true);
    setError(null);
    try {
      const updated = await api.patchIncidentRunbookRun(selected.id, run.id, {
        completed_steps: next,
      });
      setRunbookRuns((prev) => prev.map((r) => (r.id === run.id ? updated : r)));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setRunBusy(false);
    }
  }

  /** Explicitly complete or abandon an in-progress run. */
  async function setRunStatus(run: IncidentRunbookRun, status: RunbookRunStatus) {
    if (!selected) return;
    setRunBusy(true);
    setError(null);
    try {
      const updated = await api.patchIncidentRunbookRun(selected.id, run.id, {
        status,
      });
      setRunbookRuns((prev) => prev.map((r) => (r.id === run.id ? updated : r)));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setRunBusy(false);
    }
  }

  /** Attach an org runbook to the selected incident, then refresh the runs. */
  async function attachRunbook(runbook: Runbook) {
    if (!selected) return;
    setRunBusy(true);
    setError(null);
    try {
      await api.attachIncidentRunbook(selected.id, runbook.id);
      const runs = await api.listIncidentRunbooks(selected.id);
      setRunbookRuns(runs);
      setShowAttach(false);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setRunBusy(false);
    }
  }

  // --- V7.3: incident roles -----------------------------------------------------

  /** Open the assign modal with the first unassigned role preselected. */
  function openRoleModal() {
    if (rolesDeprecated) return;
    const firstFree =
      ROLE_NAMES.find((name) => !roles.some((r) => r.role === name)) ??
      "commander";
    setRoleForm({ user_id: "", role: firstFree });
    setShowRoleModal(true);
  }

  /** Assign a member to a role, then refresh the board. */
  async function assignRole(e: React.FormEvent) {
    e.preventDefault();
    if (rolesDeprecated || !selected || !roleForm.user_id) return;
    setRoleBusy(true);
    setError(null);
    try {
      await api.assignIncidentRole(
        selected.id,
        Number(roleForm.user_id),
        roleForm.role
      );
      setRoles(await api.listIncidentRoles(selected.id));
      setShowRoleModal(false);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setRoleBusy(false);
    }
  }

  /** Unassign a role holder from the selected incident. */
  async function removeRole(role: IncidentRole) {
    if (rolesDeprecated || !selected) return;
    setRoleBusy(true);
    setError(null);
    try {
      await api.removeIncidentRole(selected.id, role.id);
      setRoles((prev) => prev.filter((r) => r.id !== role.id));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setRoleBusy(false);
    }
  }

  /** Open the postmortem editor, prefilled from the stored postmortem (V4.4). */
  function openPostmortem() {
    setPmForm(
      postmortem
        ? {
            summary: postmortem.summary ?? "",
            root_cause: postmortem.root_cause ?? "",
            impact: postmortem.impact ?? "",
            action_items: postmortem.action_items.map((a) => ({ ...a })),
            is_public: postmortem.is_public,
          }
        : {
            summary: "",
            root_cause: "",
            impact: "",
            action_items: [],
            is_public: false,
          }
    );
    setPmModal(true);
  }

  /** PUT the editor form; returns the saved postmortem (null on error). */
  async function savePostmortem(): Promise<Postmortem | null> {
    if (!selected) return null;
    setBusy(true);
    setError(null);
    try {
      const pm = await api.putPostmortem(selected.id, {
        summary: pmForm.summary.trim() || null,
        root_cause: pmForm.root_cause.trim() || null,
        impact: pmForm.impact.trim() || null,
        action_items: pmForm.action_items
          .filter((a) => a.title.trim())
          .map((a) => ({
            title: a.title.trim(),
            owner: a.owner?.trim() || null,
            done: a.done,
          })),
        is_public: pmForm.is_public,
      });
      setPostmortem(pm);
      return pm;
    } catch (err) {
      setError(errorMessage(err));
      return null;
    } finally {
      setBusy(false);
    }
  }

  /** Download Markdown = save first so the file matches the editor (V4.4). */
  async function downloadPostmortemMarkdown() {
    const pm = await savePostmortem();
    if (!pm || !selected) return;
    try {
      await api.downloadPostmortem(selected.id);
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  /** M5: generate an AI status-update draft (stored, never auto-posted). */
  async function generateStatusDraft() {
    if (!selected) return;
    setDraftBusy(true);
    setError(null);
    try {
      const draft = await api.createStatusUpdateDraft(selected.id);
      setStatusDrafts((prev) => [draft, ...prev]);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setDraftBusy(false);
    }
  }

  /** M5: approve/reject a draft; approval posts it to the timeline. */
  async function decideDraft(draft: StatusUpdateDraft, approve: boolean) {
    if (!selected) return;
    setDraftBusy(true);
    setError(null);
    try {
      const updated = approve
        ? await api.approveStatusUpdateDraft(selected.id, draft.id)
        : await api.rejectStatusUpdateDraft(selected.id, draft.id);
      setStatusDrafts((prev) =>
        prev.map((d) => (d.id === draft.id ? updated : d))
      );
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setDraftBusy(false);
    }
  }

  /** M5: generate an unpublished AI postmortem draft for a resolved incident. */
  async function generatePostmortemDraft() {
    if (!selected) return;
    setDraftBusy(true);
    setError(null);
    try {
      const pm = await api.draftPostmortem(selected.id);
      setPostmortem(pm);
      setPmForm({
        summary: pm.summary ?? "",
        root_cause: pm.root_cause ?? "",
        impact: pm.impact ?? "",
        action_items: pm.action_items.map((a) => ({ ...a })),
        is_public: false,
      });
      setPmModal(true);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setDraftBusy(false);
    }
  }

  /** M5: publish the current draft (owner/admin only). */
  async function publishPostmortem() {
    if (!selected) return;
    setDraftBusy(true);
    setError(null);
    try {
      const pm = await api.publishPostmortem(selected.id);
      setPostmortem(pm);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setDraftBusy(false);
    }
  }

  async function createIncident(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const created = await api.createIncident({
        monitor_id: Number(createForm.monitor_id),
        title: createForm.title,
        severity: createForm.severity as "critical" | "major" | "minor",
      });
      setShowCreate(false);
      setCreateForm({ monitor_id: "", title: "", severity: "major" });
      await load();
      setSelectedId(created.id);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Incidents</h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Auto-created on monitor failure — manage the lifecycle here.
          </p>
        </div>
        <button
          onClick={() => setShowCreate(true)}
          className={primaryBtnCls}
          disabled={monitors.length === 0}
        >
          <Plus className="h-4 w-4" />
          Create incident
        </button>
      </div>

      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
          {error}
        </p>
      ) : null}

      {loading && incidents.length === 0 ? (
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading incidents…
        </div>
      ) : incidents.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 py-20 text-center">
          <AlertTriangle className="mx-auto h-6 w-6 text-emerald-400" />
          <p className="mt-3 text-sm text-zinc-300">No incidents.</p>
          <p className="mt-1 text-xs text-zinc-500">
            Incidents open automatically when a monitor goes down or a
            heartbeat misses its check-in.
          </p>
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,380px)_1fr]">
          {/* List */}
          <div className="space-y-2">
            {incidents.map((inc) => (
              <button
                key={inc.id}
                onClick={() => setSelectedId(inc.id)}
                className={`w-full rounded-xl border p-4 text-left transition ${
                  selectedId === inc.id
                    ? "border-emerald-500/40 bg-zinc-900"
                    : "border-zinc-800 bg-zinc-900/60 hover:border-zinc-700"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <p className="text-sm font-medium text-zinc-100">
                    {inc.title}
                  </p>
                  <SeverityBadge severity={inc.severity} />
                </div>
                <p className="mt-1 text-xs text-zinc-500">
                  {targetLabel(inc)}
                </p>
                <div className="mt-2.5 flex items-center justify-between">
                  <span className="flex items-center gap-1.5">
                    <IncidentStatusBadge status={inc.status} />
                    {inc.suppressed_by_dependency ? <SuppressedBadge /> : null}
                  </span>
                  <span className="text-[11px] text-zinc-600">
                    {fmtDateTime(inc.started_at)}
                  </span>
                </div>
              </button>
            ))}
          </div>

          {/* Detail */}
          <div className="rounded-xl border border-zinc-800 bg-zinc-900">
            {selected ? (
              <div className="space-y-6 p-5">
                <div>
                  <div className="flex items-center gap-3">
                    <h2 className="text-base font-semibold tracking-tight">
                      {selected.title}
                    </h2>
                    <SeverityBadge severity={selected.severity} />
                    {selected.suppressed_by_dependency ? <SuppressedBadge /> : null}
                  </div>
                  <p className="mt-1 text-xs text-zinc-500">
                    {targetLabel(selected)} · Started{" "}
                    {fmtDateTime(selected.started_at)}
                    {selected.resolved_at
                      ? ` · Resolved ${fmtDateTime(selected.resolved_at)}`
                      : ""}
                  </p>
                  {/* Acknowledgement (V3.2) — feeds the MTTA dashboard stat. */}
                  {selected.acknowledged_at ? (
                    <p className="mt-2 inline-flex items-center gap-1.5 rounded-full border border-sky-500/30 bg-sky-500/10 px-2.5 py-1 text-[11px] font-medium text-sky-400">
                      <CheckCheck className="h-3 w-3" />
                      Acknowledged {fmtDateTime(selected.acknowledged_at)}
                    </p>
                  ) : selected.status !== "resolved" ? (
                    <button
                      onClick={() => void acknowledge()}
                      disabled={busy}
                      className="mt-2 inline-flex items-center gap-1.5 rounded-lg border border-sky-500/40 bg-sky-500/10 px-3 py-1.5 text-xs font-medium text-sky-400 transition hover:bg-sky-500/20 disabled:opacity-50"
                    >
                      <CheckCheck className="h-3.5 w-3.5" />
                      Acknowledge incident
                    </button>
                  ) : null}
                  {/* V4.4: postmortem for resolved incidents. */}
                  {selected.status === "resolved" ? (
                    <div className="mt-2 flex flex-wrap items-center gap-2">
                      <button
                        onClick={openPostmortem}
                        disabled={busy}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-3 py-1.5 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
                      >
                        <FileText className="h-3.5 w-3.5" />
                        {postmortem ? "Edit postmortem" : "Write postmortem"}
                      </button>
                      {postmortem?.is_public ? (
                        <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 text-[11px] font-medium text-emerald-400">
                          Published
                          {postmortem.published_at
                            ? ` ${fmtDateTime(postmortem.published_at)}`
                            : ""}
                        </span>
                      ) : postmortem ? (
                        <>
                          <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-1 text-[11px] font-medium text-amber-400">
                            AI draft — unpublished
                          </span>
                          {isWriter ? (
                            <button
                              onClick={() => void publishPostmortem()}
                              disabled={draftBusy}
                              className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-1.5 text-xs font-medium text-emerald-400 transition hover:bg-emerald-500/20 disabled:opacity-50"
                            >
                              Publish postmortem
                            </button>
                          ) : null}
                        </>
                      ) : null}
                      <button
                        onClick={() => void generatePostmortemDraft()}
                        disabled={draftBusy || busy}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-3 py-1.5 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
                      >
                        {draftBusy
                          ? "Generating draft…"
                          : "Generate AI postmortem draft"}
                      </button>
                    </div>
                  ) : null}

                  {/* M5: AI status-update drafts. Review/approve before
                      anything posts to the timeline. */}
                  <div className="mt-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="text-xs font-medium uppercase tracking-wider text-zinc-500">
                        AI status-update drafts
                      </p>
                      <button
                        onClick={() => void generateStatusDraft()}
                        disabled={draftBusy || busy}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-3 py-1.5 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
                      >
                        {draftBusy
                          ? "Generating draft…"
                          : "Generate AI status draft"}
                      </button>
                    </div>
                    {statusDrafts.length === 0 ? (
                      <p className="mt-2 text-xs text-zinc-500">
                        No AI drafts yet. Drafts are stored for review and
                        never post automatically.
                      </p>
                    ) : (
                      <ul className="mt-2 space-y-2">
                        {statusDrafts.map((draft) => (
                          <li
                            key={draft.id}
                            className="rounded-lg border border-zinc-800 bg-zinc-900/60 p-3"
                          >
                            <p className="text-xs leading-relaxed text-zinc-200">
                              {draft.message}
                            </p>
                            <div className="mt-2 flex flex-wrap items-center gap-2">
                              <span className="text-[11px] uppercase tracking-wide text-zinc-500">
                                {draft.status} · {draft.source} ·{" "}
                                {fmtDateTime(draft.created_at)}
                              </span>
                              {draft.status === "draft" && isWriter ? (
                                <>
                                  <button
                                    onClick={() =>
                                      void decideDraft(draft, true)
                                    }
                                    disabled={draftBusy}
                                    className="inline-flex items-center rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-2.5 py-1 text-[11px] font-medium text-emerald-400 transition hover:bg-emerald-500/20 disabled:opacity-50"
                                  >
                                    Approve &amp; post
                                  </button>
                                  <button
                                    onClick={() =>
                                      void decideDraft(draft, false)
                                    }
                                    disabled={draftBusy}
                                    className="inline-flex items-center rounded-lg border border-zinc-700 px-2.5 py-1 text-[11px] font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
                                  >
                                    Reject
                                  </button>
                                </>
                              ) : null}
                            </div>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                </div>

                {/* Status pipeline */}
                <div>
                  <p className="mb-2 text-xs font-medium uppercase tracking-wider text-zinc-500">
                    Status
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {STATUS_FLOW.map((s) => (
                      <button
                        key={s}
                        onClick={() => void setStatus(s)}
                        disabled={busy}
                        className={`rounded-lg border px-3 py-1.5 text-xs font-medium capitalize transition disabled:opacity-50 ${
                          selected.status === s
                            ? "border-emerald-500/50 bg-emerald-500/10 text-emerald-400"
                            : "border-zinc-700 text-zinc-400 hover:border-zinc-600 hover:text-zinc-200"
                        }`}
                      >
                        {s}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Similar incidents (V11.2) — same pattern / similar titles.
                    M7 R0: hidden behind a deprecation notice when the
                    AI-first UI flag is on; the API stays read-only. */}
                <div>
                  <p className="mb-2 text-xs font-medium uppercase tracking-wider text-zinc-500">
                    Similar incidents
                  </p>
                  {similarDeprecated ? (
                    <p className="rounded-lg border border-zinc-800 bg-zinc-950/60 px-3 py-2 text-sm text-zinc-400">
                      Similar incidents are deprecated — recurring
                      patterns are now clustered automatically by the{" "}
                      <Link
                        href="/dashboard/agent-triage"
                        className="text-zinc-200 underline underline-offset-2 hover:text-zinc-100"
                      >
                        AI Incident Commander
                      </Link>
                      . Similar-incident lookup stays readable through
                      the API until it is removed.
                    </p>
                  ) : similar.length === 0 ? (
                    <p className="text-sm text-zinc-500">
                      No similar incidents found.
                    </p>
                  ) : (
                    <ul className="space-y-1.5">
                      {similar.map((s) => {
                        const inList = incidents.some(
                          (i) => i.id === s.incident.id
                        );
                        return (
                          <li key={s.incident.id}>
                            <button
                              onClick={() => setSelectedId(s.incident.id)}
                              disabled={!inList}
                              className="flex w-full items-center justify-between gap-2 rounded-lg border border-zinc-800 px-3 py-2 text-left transition hover:border-zinc-700 disabled:cursor-default disabled:opacity-60 disabled:hover:border-zinc-800"
                            >
                              <span className="min-w-0">
                                <span className="block truncate text-sm text-zinc-200">
                                  {s.incident.title}
                                </span>
                                <span className="block text-xs text-zinc-500">
                                  {fmtDateTime(s.incident.started_at)} ·{" "}
                                  <span className="capitalize">
                                    {s.incident.status}
                                  </span>
                                </span>
                              </span>
                              <span className="flex shrink-0 items-center gap-1.5">
                                {s.same_fingerprint ? (
                                  <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[10px] font-semibold text-emerald-400">
                                    Same pattern
                                  </span>
                                ) : null}
                                <span className="rounded-full border border-zinc-700 px-2 py-0.5 text-[10px] font-semibold text-zinc-400">
                                  {Math.round(s.similarity * 100)}% match
                                </span>
                              </span>
                            </button>
                          </li>
                        );
                      })}
                    </ul>
                  )}
                </div>

                {/* V12.4: structured action items linked to this incident. */}
                <div>
                  <ActionItemsPanel
                    incidentId={selected.id}
                    canWrite={isWriter}
                  />
                </div>

                {/* M3: AI commander — latest investigation + pending proposals. */}
                <div>
                  <AgentCommander incidentId={selected.id} canWrite={isWriter} />
                </div>

                {/* Incident roles (V7.3) — who is running the response. */}
                <div>
                  <div className="mb-3 flex items-center justify-between">
                    <p className="text-xs font-medium uppercase tracking-wider text-zinc-500">
                      Incident roles
                    </p>
                    {isWriter && !rolesDeprecated ? (
                      <button
                        onClick={openRoleModal}
                        disabled={roleBusy}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
                      >
                        <Plus className="h-3.5 w-3.5" />
                        Assign role
                      </button>
                    ) : null}
                  </div>
                  {rolesDeprecated ? (
                    <p className="rounded-lg border border-zinc-800 bg-zinc-950/60 px-3 py-2 text-sm text-zinc-400">
                      Incident roles are deprecated — incident command is
                      now handled by the{" "}
                      <Link
                        href="/dashboard/agent-triage"
                        className="text-zinc-200 underline underline-offset-2 hover:text-zinc-100"
                      >
                        AI Incident Commander
                      </Link>
                      . Existing assignments stay visible here until the
                      API is removed.
                    </p>
                  ) : null}
                  {roles.length === 0 ? (
                    <p className="text-sm text-zinc-600">
                      {rolesDeprecated
                        ? "No roles assigned."
                        : "No roles assigned. Assign a commander to get the response organized."}
                    </p>
                  ) : (
                    <div className="grid gap-2 sm:grid-cols-2">
                      {roles.map((role) => {
                        const meta = ROLE_META[role.role];
                        const RoleIcon = meta.icon;
                        return (
                          <div
                            key={role.id}
                            className="flex items-center justify-between gap-2 rounded-lg border border-zinc-800 bg-zinc-950/60 p-3"
                          >
                            <div className="flex min-w-0 items-center gap-2.5">
                              <span
                                className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border ${meta.cls}`}
                              >
                                <RoleIcon className="h-4 w-4" />
                              </span>
                              <div className="min-w-0">
                                <p className="truncate text-sm font-medium text-zinc-200">
                                  {role.user_name}
                                </p>
                                <p className="truncate text-[11px] text-zinc-500">
                                  {meta.label} · {role.user_email}
                                </p>
                              </div>
                            </div>
                            {isWriter && !rolesDeprecated ? (
                              <button
                                onClick={() => void removeRole(role)}
                                disabled={roleBusy}
                                className="shrink-0 rounded-lg border border-zinc-800 p-1.5 text-zinc-500 transition hover:border-rose-500/40 hover:text-rose-400 disabled:opacity-50"
                                title={`Unassign ${meta.label.toLowerCase()}`}
                              >
                                <X className="h-3.5 w-3.5" />
                              </button>
                            ) : null}
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>

                {/* Runbooks (V7.1) — attached checklists with step execution. */}
                <div>
                  <div className="mb-3 flex items-center justify-between">
                    <p className="text-xs font-medium uppercase tracking-wider text-zinc-500">
                      Runbooks
                    </p>
                    <button
                      onClick={() => setShowAttach(true)}
                      disabled={runBusy}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
                    >
                      <Plus className="h-3.5 w-3.5" />
                      Attach runbook
                    </button>
                  </div>
                  {runbookRuns.length === 0 ? (
                    <p className="text-sm text-zinc-600">
                      No runbooks attached. Attach one to walk the incident
                      through a response checklist.
                    </p>
                  ) : (
                    <div className="space-y-3">
                      {runbookRuns.map((run) => (
                        <div
                          key={run.id}
                          className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-3"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <p className="text-sm font-medium text-zinc-200">
                              {run.runbook_name}
                            </p>
                            <div className="flex items-center gap-1.5">
                              {run.status === "in_progress" ? (
                                <>
                                  <button
                                    onClick={() => void setRunStatus(run, "completed")}
                                    disabled={runBusy}
                                    className="rounded border border-emerald-500/30 px-2 py-0.5 text-[10px] font-medium text-emerald-400 transition hover:bg-emerald-500/10 disabled:opacity-50"
                                    title="Mark the run completed"
                                  >
                                    Complete
                                  </button>
                                  <button
                                    onClick={() => void setRunStatus(run, "abandoned")}
                                    disabled={runBusy}
                                    className="rounded border border-rose-500/30 px-2 py-0.5 text-[10px] font-medium text-rose-400 transition hover:bg-rose-500/10 disabled:opacity-50"
                                    title="Abandon the run"
                                  >
                                    Abandon
                                  </button>
                                </>
                              ) : null}
                              <span
                                className={`rounded-full border px-2 py-0.5 text-[10px] font-medium capitalize ${RUN_STATUS_CLS[run.status]}`}
                              >
                                {run.status.replace("_", " ")}
                              </span>
                            </div>
                          </div>
                          <p className="mt-1 text-[11px] text-zinc-600">
                            {run.completed_steps.length}/{run.steps.length} steps ·
                            Started {fmtDateTime(run.started_at)}
                            {run.completed_at
                              ? ` · Completed ${fmtDateTime(run.completed_at)}`
                              : ""}
                          </p>
                          {run.steps.length === 0 ? (
                            <p className="mt-2 text-xs text-zinc-600">
                              This runbook has no checklist steps.
                            </p>
                          ) : (
                            <ol className="mt-2.5 space-y-1.5">
                              {run.steps.map((step, index) => {
                                const done = run.completed_steps.includes(index);
                                return (
                                  <li key={index}>
                                    <label
                                      className={`flex items-start gap-2 text-xs ${
                                        run.status === "in_progress"
                                          ? "cursor-pointer"
                                          : "cursor-not-allowed"
                                      }`}
                                    >
                                      <input
                                        type="checkbox"
                                        checked={done}
                                        disabled={
                                          runBusy || run.status !== "in_progress"
                                        }
                                        onChange={() => void toggleRunStep(run, index)}
                                        className="mt-0.5 h-3.5 w-3.5 shrink-0 accent-emerald-500"
                                      />
                                      <span
                                        className={
                                          done
                                            ? "text-zinc-600 line-through"
                                            : "text-zinc-300"
                                        }
                                      >
                                        {index + 1}. {step.title}
                                        {step.description ? (
                                          <span className="mt-0.5 block text-[11px] text-zinc-600 no-underline">
                                            {step.description}
                                          </span>
                                        ) : null}
                                      </span>
                                    </label>
                                  </li>
                                );
                              })}
                            </ol>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Timeline */}
                <div>
                  <p className="mb-3 text-xs font-medium uppercase tracking-wider text-zinc-500">
                    Timeline
                  </p>
                  <ol className="space-y-3 border-l border-zinc-800 pl-4">
                    {updates.map((u) => (
                      <li key={u.id} className="relative">
                        <span
                          className={`absolute -left-[21px] top-1.5 h-2 w-2 rounded-full ${
                            u.is_public ? "bg-emerald-500/70" : "bg-amber-500/70"
                          }`}
                        />
                        <p className="text-sm text-zinc-200">
                          {u.message}
                          {u.is_public ? null : (
                            <span className="ml-2 inline-flex items-center gap-1 rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 align-middle text-[10px] font-semibold uppercase tracking-wide text-amber-400">
                              <Lock className="h-2.5 w-2.5" />
                              Internal
                            </span>
                          )}
                        </p>
                        <p className="mt-0.5 text-[11px] text-zinc-600">
                          {fmtDateTime(u.created_at)} ·{" "}
                          <span className="capitalize">{u.status}</span>
                        </p>
                      </li>
                    ))}
                    {updates.length === 0 ? (
                      <li className="text-sm text-zinc-600">
                        No updates yet.
                      </li>
                    ) : null}
                  </ol>
                </div>

                {/* Add update */}
                <form onSubmit={addUpdate} className="space-y-2">
                  <input
                    value={newUpdate}
                    onChange={(e) => setNewUpdate(e.target.value)}
                    placeholder="Post a timeline update…"
                    className={inputCls}
                  />
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setNewUpdatePublic((p) => !p)}
                      className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                        newUpdatePublic
                          ? "border-emerald-500/50 bg-emerald-500/10 text-emerald-400"
                          : "border-amber-500/40 bg-amber-500/10 text-amber-400"
                      }`}
                      title={
                        newUpdatePublic
                          ? "Visible on the public status page — click to mark as internal note"
                          : "Internal note — hidden from the public status page"
                      }
                    >
                      {newUpdatePublic ? "Public" : "Internal"}
                    </button>
                    <button
                      type="submit"
                      disabled={busy || !newUpdate.trim()}
                      className={primaryBtnCls}
                    >
                      <Send className="h-4 w-4" />
                      Post
                    </button>
                  </div>
                </form>

                {/* Comments (internal only) */}
                <div>
                  <p className="mb-3 text-xs font-medium uppercase tracking-wider text-zinc-500">
                    Comments
                  </p>
                  {commentLoading ? (
                    <p className="text-sm text-zinc-600">Loading comments…</p>
                  ) : comments.length === 0 ? (
                    <p className="text-sm text-zinc-600">No comments yet.</p>
                  ) : (
                    <ol className="space-y-3 border-l border-zinc-800 pl-4">
                      {comments.map((c) => (
                        <li key={c.id} className="relative">
                          <span className="absolute -left-[21px] top-1.5 h-2 w-2 rounded-full bg-sky-500/70" />
                          {c.is_deleted ? (
                            <p className="text-sm italic text-zinc-600">
                              Comment deleted
                            </p>
                          ) : editingCommentId === c.id ? (
                            <form onSubmit={submitEdit} className="space-y-2">
                              <textarea
                                value={editBody}
                                onChange={(e) => setEditBody(e.target.value)}
                                className={`${inputCls} min-h-[64px]`}
                                aria-label="Edit comment"
                              />
                              <div className="flex gap-2">
                                <button
                                  type="submit"
                                  disabled={commentBusy || !editBody.trim()}
                                  className={primaryBtnCls}
                                >
                                  Save
                                </button>
                                <button
                                  type="button"
                                  onClick={() => {
                                    setEditingCommentId(null);
                                    setEditBody("");
                                  }}
                                  className={secondaryBtnCls}
                                >
                                  Cancel
                                </button>
                              </div>
                            </form>
                          ) : (
                            <p className="text-sm text-zinc-200">
                              {splitCommentBody(c.body).map((seg, i) =>
                                seg.kind === "mention" ? (
                                  <span
                                    key={i}
                                    className="font-medium text-emerald-400"
                                  >
                                    @[
                                    {members.find((m) => m.id === seg.userId)
                                      ? members.find((m) => m.id === seg.userId)!.full_name ||
                                        members.find((m) => m.id === seg.userId)!.email
                                      : seg.name}
                                    ]:{seg.userId}
                                  </span>
                                ) : (
                                  <span key={i}>{seg.text}</span>
                                )
                              )}
                            </p>
                          )}
                          <p className="mt-0.5 text-[11px] text-zinc-600">
                            {c.author_name} · {fmtDateTime(c.created_at)}
                            {c.edited_at ? " · Edited" : ""}
                          </p>
                          {!c.is_deleted && editingCommentId !== c.id && (
                            <div className="mt-1 flex gap-2">
                              {c.author_id === me?.user.id && isWriter && (
                                <button
                                  type="button"
                                  onClick={() => {
                                    setEditingCommentId(c.id);
                                    setEditBody(c.body);
                                  }}
                                  className="text-xs text-zinc-400 hover:text-zinc-200"
                                >
                                  Edit
                                </button>
                              )}
                              {(c.author_id === me?.user.id ||
                                me?.role === "owner") &&
                                isWriter && (
                                  <button
                                    type="button"
                                    disabled={commentBusy}
                                    onClick={() => removeComment(c.id)}
                                    className="text-xs text-zinc-400 hover:text-red-400"
                                  >
                                    Delete
                                  </button>
                                )}
                            </div>
                          )}
                        </li>
                      ))}
                    </ol>
                  )}
                  {commentOffset + comments.length < commentTotal && (
                    <button
                      type="button"
                      onClick={loadMoreComments}
                      disabled={commentBusy}
                      className={`${secondaryBtnCls} mt-3`}
                    >
                      Load more
                    </button>
                  )}
                  {commentComposerDeprecated ? (
                    <p className="mt-4 rounded-lg border border-zinc-800 bg-zinc-950/60 px-3 py-2 text-sm text-zinc-400">
                      Manual comment creation is deprecated — comments are
                      now posted through the{" "}
                      <Link
                        href="/dashboard"
                        className="text-zinc-200 underline underline-offset-2 hover:text-zinc-100"
                      >
                        AI copilot
                      </Link>
                      . Existing comments remain readable, and editing or
                      deleting them still works until the API is removed.
                    </p>
                  ) : (
                    isWriter && (
                    <form onSubmit={submitComment} className="mt-4 space-y-2">
                      <div className="relative">
                        <textarea
                          value={newComment}
                          onChange={(e) => setNewComment(e.target.value)}
                          placeholder="Write an internal comment… type @ to mention a teammate"
                          className={`${inputCls} min-h-[64px]`}
                          aria-label="New comment"
                        />
                        {(() => {
                          const query = mentionPickerQuery(newComment);
                          if (query === null) return null;
                          const candidates = members.filter(
                            (m) =>
                              m.id !== me?.user.id &&
                              `${m.full_name} ${m.email}`
                                .toLowerCase()
                                .includes(query.toLowerCase())
                          );
                          if (candidates.length === 0) return null;
                          return (
                            <ul className="absolute z-10 mt-1 max-h-48 w-full overflow-auto rounded-lg border border-zinc-700 bg-zinc-900 p-1 shadow-lg">
                              {candidates.map((m) => (
                                <li key={m.id}>
                                  <button
                                    type="button"
                                    onClick={() => {
                                      const tail = newComment.slice(
                                        newComment.lastIndexOf(" ") + 1
                                      );
                                      setNewComment(
                                        `${newComment.slice(
                                          0,
                                          newComment.length - tail.length
                                        )}@[${m.full_name || m.email}]:${m.id} `
                                      );
                                    }}
                                    className="block w-full rounded px-2 py-1.5 text-left text-sm text-zinc-200 hover:bg-zinc-800"
                                  >
                                    {m.full_name || m.email}{" "}
                                    <span className="text-xs text-zinc-500">
                                      {m.email}
                                    </span>
                                  </button>
                                </li>
                              ))}
                            </ul>
                          );
                        })()}
                      </div>
                      <button
                        type="submit"
                        disabled={commentBusy || !newComment.trim()}
                        className={primaryBtnCls}
                      >
                        <Send className="h-4 w-4" />
                        Comment
                      </button>
                    </form>
                    )
                  )}
                </div>
              </div>
            ) : (
              <div className="py-20 text-center text-sm text-zinc-500">
                Select an incident to view its timeline.
              </div>
            )}
          </div>
        </div>
      )}

      {/* Create modal */}
      {showCreate ? (
        <Modal title="Create Incident" onClose={() => setShowCreate(false)}>
          <form onSubmit={createIncident} className="space-y-4">
            <div>
              <label className={labelCls} htmlFor="inc-monitor">
                Monitor
              </label>
              <select
                id="inc-monitor"
                required
                value={createForm.monitor_id}
                onChange={(e) =>
                  setCreateForm({ ...createForm, monitor_id: e.target.value })
                }
                className={inputCls}
              >
                <option value="" disabled>
                  Select a monitor…
                </option>
                {monitors.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className={labelCls} htmlFor="inc-title">
                Title
              </label>
              <input
                id="inc-title"
                required
                value={createForm.title}
                onChange={(e) =>
                  setCreateForm({ ...createForm, title: e.target.value })
                }
                placeholder="Elevated error rate on API"
                className={inputCls}
              />
            </div>
            <div>
              <label className={labelCls} htmlFor="inc-severity">
                Severity
              </label>
              <select
                id="inc-severity"
                value={createForm.severity}
                onChange={(e) =>
                  setCreateForm({ ...createForm, severity: e.target.value })
                }
                className={inputCls}
              >
                <option value="critical">Critical</option>
                <option value="major">Major</option>
                <option value="minor">Minor</option>
              </select>
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setShowCreate(false)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button type="submit" disabled={busy} className={primaryBtnCls}>
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                Open incident
              </button>
            </div>
          </form>
        </Modal>
      ) : null}

      {/* Postmortem editor modal (V4.4) */}
      {pmModal && selected ? (
        <Modal title="Postmortem" onClose={() => setPmModal(false)}>
          <div className="space-y-4">
            <div>
              <label className={labelCls} htmlFor="pm-summary">
                Summary
              </label>
              <textarea
                id="pm-summary"
                rows={3}
                value={pmForm.summary}
                onChange={(e) =>
                  setPmForm({ ...pmForm, summary: e.target.value })
                }
                placeholder="What happened, in a few sentences…"
                className={inputCls}
              />
            </div>
            <div>
              <label className={labelCls} htmlFor="pm-root-cause">
                Root cause
              </label>
              <textarea
                id="pm-root-cause"
                rows={3}
                value={pmForm.root_cause}
                onChange={(e) =>
                  setPmForm({ ...pmForm, root_cause: e.target.value })
                }
                placeholder="The underlying cause of the incident…"
                className={inputCls}
              />
            </div>
            <div>
              <label className={labelCls} htmlFor="pm-impact">
                Impact
              </label>
              <textarea
                id="pm-impact"
                rows={2}
                value={pmForm.impact}
                onChange={(e) =>
                  setPmForm({ ...pmForm, impact: e.target.value })
                }
                placeholder="Who/what was affected, for how long…"
                className={inputCls}
              />
            </div>

            {/* Action items — dynamic {title, owner, done} list */}
            <div>
              <p className={labelCls}>Action items</p>
              <div className="space-y-2">
                {pmForm.action_items.map((item, idx) => (
                  <div key={idx} className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={item.done}
                      onChange={(e) =>
                        setPmForm({
                          ...pmForm,
                          action_items: pmForm.action_items.map((a, i) =>
                            i === idx ? { ...a, done: e.target.checked } : a
                          ),
                        })
                      }
                      className="h-4 w-4 shrink-0 rounded border-zinc-700 bg-zinc-950"
                      title="Mark done"
                    />
                    <input
                      value={item.title}
                      onChange={(e) =>
                        setPmForm({
                          ...pmForm,
                          action_items: pmForm.action_items.map((a, i) =>
                            i === idx ? { ...a, title: e.target.value } : a
                          ),
                        })
                      }
                      placeholder="Action item…"
                      className={inputCls}
                    />
                    <input
                      value={item.owner ?? ""}
                      onChange={(e) =>
                        setPmForm({
                          ...pmForm,
                          action_items: pmForm.action_items.map((a, i) =>
                            i === idx ? { ...a, owner: e.target.value } : a
                          ),
                        })
                      }
                      placeholder="Owner"
                      className={`${inputCls} w-32 shrink-0`}
                    />
                    <button
                      type="button"
                      onClick={() =>
                        setPmForm({
                          ...pmForm,
                          action_items: pmForm.action_items.filter(
                            (_, i) => i !== idx
                          ),
                        })
                      }
                      className="shrink-0 rounded-lg border border-zinc-800 p-2 text-zinc-500 transition hover:border-rose-500/40 hover:text-rose-400"
                      title="Remove action item"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
                <button
                  type="button"
                  onClick={() =>
                    setPmForm({
                      ...pmForm,
                      action_items: [
                        ...pmForm.action_items,
                        { title: "", owner: null, done: false },
                      ],
                    })
                  }
                  className={secondaryBtnCls}
                >
                  <Plus className="h-4 w-4" />
                  Add action item
                </button>
              </div>
            </div>

            {/* V12.4: structured action items — the postmortem is 1:1 with
                its incident, so this panel keys off the incident id. */}
            <ActionItemsPanel incidentId={selected.id} canWrite={isWriter} />

            {/* Public toggle — first flip to public stamps published_at. */}
            <button
              type="button"
              onClick={() => setPmForm({ ...pmForm, is_public: !pmForm.is_public })}
              className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                pmForm.is_public
                  ? "border-emerald-500/50 bg-emerald-500/10 text-emerald-400"
                  : "border-amber-500/40 bg-amber-500/10 text-amber-400"
              }`}
              title={
                pmForm.is_public
                  ? "Published on the public status page & RSS feed — click to unpublish"
                  : "Internal only — click to publish on the status page"
              }
            >
              {pmForm.is_public ? "Public" : "Internal"}
            </button>

            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setPmModal(false)}
                className={secondaryBtnCls}
              >
                Close
              </button>
              <button
                type="button"
                onClick={() => void downloadPostmortemMarkdown()}
                disabled={busy}
                className={secondaryBtnCls}
                title="Saves the postmortem, then downloads it as Markdown"
              >
                <Download className="h-4 w-4" />
                Download Markdown
              </button>
              <button
                type="button"
                onClick={async () => {
                  const pm = await savePostmortem();
                  if (pm) setPmModal(false);
                }}
                disabled={busy}
                className={primaryBtnCls}
              >
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                Save
              </button>
            </div>
          </div>
        </Modal>
      ) : null}

      {/* Attach runbook modal (V7.1) */}
      {showAttach && selected ? (
        <Modal title="Attach runbook" onClose={() => setShowAttach(false)}>
          {(() => {
            const attached = new Set(runbookRuns.map((r) => r.runbook_id));
            const available = runbooks.filter((rb) => !attached.has(rb.id));
            if (available.length === 0) {
              return (
                <div className="py-4 text-center">
                  <ListChecks className="mx-auto h-6 w-6 text-zinc-700" />
                  <p className="mt-2 text-sm text-zinc-400">
                    {runbooks.length === 0
                      ? "No runbooks yet."
                      : "All runbooks are already attached to this incident."}
                  </p>
                  <Link
                    href="/dashboard/runbooks"
                    className={`${secondaryBtnCls} mt-3 inline-flex`}
                  >
                    Manage runbooks
                  </Link>
                </div>
              );
            }
            return (
              <div className="space-y-2">
                {available.map((runbook) => (
                  <div
                    key={runbook.id}
                    className="flex items-center justify-between gap-3 rounded-lg border border-zinc-800 bg-zinc-950/60 p-3"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-zinc-200">
                        {runbook.name}
                      </p>
                      <p className="text-[11px] text-zinc-600">
                        {runbook.steps.length} step
                        {runbook.steps.length === 1 ? "" : "s"}
                        {runbook.description ? ` · ${runbook.description}` : ""}
                      </p>
                    </div>
                    <button
                      onClick={() => void attachRunbook(runbook)}
                      disabled={runBusy}
                      className={secondaryBtnCls}
                    >
                      {runBusy ? (
                        <Loader2 className="h-4 w-4 animate-spin" />
                      ) : (
                        <Plus className="h-4 w-4" />
                      )}
                      Attach
                    </button>
                  </div>
                ))}
              </div>
            );
          })()}
        </Modal>
      ) : null}

      {/* Assign incident role modal (V7.3) — hidden when roles are deprecated (M7 R0). */}
      {showRoleModal && selected && !rolesDeprecated ? (
        <Modal title="Assign incident role" onClose={() => setShowRoleModal(false)}>
          <form onSubmit={assignRole} className="space-y-4">
            <div>
              <label className={labelCls} htmlFor="role-user">
                Team member
              </label>
              <select
                id="role-user"
                required
                value={roleForm.user_id}
                onChange={(e) =>
                  setRoleForm({ ...roleForm, user_id: e.target.value })
                }
                className={inputCls}
              >
                <option value="" disabled>
                  Select a member…
                </option>
                {members.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.full_name || m.email} ({m.email})
                  </option>
                ))}
              </select>
              <p className="mt-1 text-[11px] text-zinc-600">
                Only org members can be assigned. The same person may hold
                several roles.
              </p>
            </div>
            <div>
              <p className={labelCls}>Role</p>
              <div className="grid gap-2 sm:grid-cols-2">
                {ROLE_NAMES.map((name) => {
                  const meta = ROLE_META[name];
                  const taken = roles.some((r) => r.role === name);
                  const selectedRole = roleForm.role === name;
                  const RoleIcon = meta.icon;
                  return (
                    <button
                      key={name}
                      type="button"
                      disabled={taken}
                      onClick={() => setRoleForm({ ...roleForm, role: name })}
                      className={`rounded-lg border p-3 text-left transition disabled:cursor-not-allowed disabled:opacity-40 ${
                        selectedRole
                          ? "border-emerald-500/50 bg-emerald-500/5"
                          : "border-zinc-800 hover:border-zinc-700"
                      }`}
                      title={
                        taken
                          ? "Already assigned — remove it first to reassign"
                          : meta.description
                      }
                    >
                      <span className="flex items-center gap-2">
                        <RoleIcon className="h-4 w-4 text-zinc-400" />
                        <span className="text-sm font-medium text-zinc-200">
                          {meta.label}
                        </span>
                        {taken ? (
                          <span className="ml-auto rounded-full border border-zinc-700 px-2 py-0.5 text-[10px] font-medium text-zinc-500">
                            Taken
                          </span>
                        ) : null}
                      </span>
                      <span className="mt-1 block text-[11px] text-zinc-600">
                        {meta.description}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setShowRoleModal(false)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={roleBusy || !roleForm.user_id}
                className={primaryBtnCls}
              >
                {roleBusy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                Assign
              </button>
            </div>
          </form>
        </Modal>
      ) : null}
    </div>
  );
}

export default function IncidentsPage() {
  // useSearchParams requires a Suspense boundary in the App Router.
  return (
    <Suspense
      fallback={
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading incidents…
        </div>
      }
    >
      <IncidentsPageInner />
    </Suspense>
  );
}
