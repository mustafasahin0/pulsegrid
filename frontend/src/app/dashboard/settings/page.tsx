"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import {
  Bell,
  Check,
  Copy,
  ExternalLink,
  Hash,
  History,
  KeyRound,
  Loader2,
  Mail,
  MessageSquare,
  Plus,
  RotateCcw,
  Send,
  Trash2,
  UserPlus,
  Users,
  Webhook,
} from "lucide-react";

import {
  Modal,
  inputCls,
  labelCls,
  primaryBtnCls,
  secondaryBtnCls,
} from "@/components/modal";
import MfaSettings from "@/components/mfa-settings";
import OidcProvidersSettings from "@/components/oidc-providers-settings";
import { API_BASE, api, errorMessage } from "@/lib/api";
import { buildInviteAcceptUrl } from "@/lib/invite";
import {
  disablePush,
  enablePush,
  pushSupport,
  syncBrowserPushSubscription,
  type PushSupport,
} from "@/lib/push-subscribe";
import type {
  ActiveHoursWindow,
  BillingPlan,
  BillingSubscription,
  AlertChannel,
  AlertChannelType,
  AiSettings,
  AiUsageSummary,
  ApiKeyCreated,
  AuditLog,
  MeResponse,
  NotificationDelivery,
  OrgInviteCreated,
  OrgMembersResponse,
  OrgRetentionSettingsPatch,
  OrgRetentionSettingsRead,
  PushSubscription,
  WebhookEndpoint,
  WebhookTestResult,
} from "@/lib/types";

const PLANS = [
  { id: "free", label: "Free", quota: 3, blurb: "3 monitors · 60s interval" },
  { id: "pro", label: "Pro", quota: 25, blurb: "25 monitors · 30s interval" },
  {
    id: "enterprise",
    label: "Enterprise",
    quota: 100,
    blurb: "100 monitors · 10s interval",
  },
] as const;

type Tab = "general" | "team" | "keys" | "alerts" | "audit" | "security" | "billing" | "ai";

const TABS: { id: Tab; label: string; writerOnly?: boolean }[] = [
  { id: "general", label: "General" },
  { id: "team", label: "Team" },
  { id: "keys", label: "API Keys" },
  { id: "alerts", label: "Alert Channels" },
  { id: "audit", label: "Audit Log", writerOnly: true },
  { id: "security", label: "Security" },
  { id: "billing", label: "Billing", writerOnly: true },
  { id: "ai", label: "AI", writerOnly: true },
];

// Mirrors AUDIT_ACTIONS in backend/app/api/v1/audit.py.
const AUDIT_ACTIONS = [
  "monitor.create",
  "monitor.delete",
  "invite.create",
  "invite.accept",
  "api_key.create",
  "api_key.revoke",
  "alert_channel.create",
  "alert_channel.update",
  "alert_channel.delete",
  "maintenance_window.create",
  "maintenance_window.delete",
  "org.update",
  "heartbeat.create",
  "heartbeat.update",
  "heartbeat.delete",
  "escalation_policy.create",
  "escalation_policy.update",
  "escalation_policy.delete",
  "service.create",
  "service.update",
  "service.delete",
  "service.monitor.link",
  "service.monitor.unlink",
  "service.dependency.create",
  "service.dependency.delete",
  "incident_role.assign",
  "incident_role.remove",
  "sla_policy.create",
  "sla_policy.update",
  "sla_policy.delete",
  "scheduled_report.create",
  "scheduled_report.update",
  "scheduled_report.delete",
  "scheduled_report.run",
  "probe_agent.create",
  "probe_agent.update",
  "probe_agent.delete",
  "probe_agent.enroll",
  "probe_agent.rotate_signing_key",
  // Issue #216: these five families have no other entries in this
  // partial mirror (their create/delete actions are absent here too);
  // the new update actions are listed so they are filterable.
  "workflow.update",
  "slo.update",
  "webhook.update",
  "oncall.update",
  "remediation.update",
  // Agentic incident triage: a run is triggered by a writer and each
  // proposal decision is a separate audited mutation.
  "agent_investigation.triggered",
  "agent_action.approved",
  "agent_action.rejected",
  "retention.update",
] as const;

// Data retention windows: field, label, bounds (mirrors backend
// OrgRetentionSettingsPatchRequest / WINDOWS in app/core/retention.py).
const RETENTION_FIELDS: {
  field: string;
  label: string;
  min: number;
  max: number;
}[] = [
  { field: "check_results_days", label: "Check results", min: 30, max: 365 },
  { field: "synthetic_runs_days", label: "Synthetic runs", min: 30, max: 365 },
  {
    field: "webhook_deliveries_days",
    label: "Webhook deliveries",
    min: 30,
    max: 365,
  },
  {
    field: "notification_deliveries_days",
    label: "Notification deliveries",
    min: 30,
    max: 365,
  },
  {
    field: "subscriber_notifications_days",
    label: "Subscriber notifications",
    min: 30,
    max: 365,
  },
  { field: "anomaly_events_days", label: "Anomaly events", min: 30, max: 365 },
  { field: "audit_logs_days", label: "Audit logs", min: 90, max: 1825 },
  { field: "report_runs_days", label: "Report runs", min: 30, max: 730 },
  { field: "inbound_events_days", label: "Inbound events", min: 30, max: 365 },
  {
    field: "external_dependency_events_days",
    label: "Dependency events",
    min: 30,
    max: 365,
  },
  { field: "remediation_runs_days", label: "Remediation runs", min: 30, max: 730 },
  {
    field: "agent_investigations_days",
    label: "Agent investigations",
    min: 30,
    max: 365,
  },
  {
    field: "monitor_revisions_days",
    label: "Monitor revisions",
    min: 7,
    max: 365,
  },
];

const AUDIT_PAGE_SIZE = 25;

function fmtDate(value: string | null): string {
  if (!value) return "—";
  try {
    return new Date(value).toLocaleString();
  } catch {
    return value;
  }
}

/** Badge classes per V14.2 notification status (V14.1 vocabulary). */
function notificationStatusCls(status: string): string {
  switch (status) {
    case "delivered":
      return "bg-emerald-500/10 text-emerald-400";
    case "retry_scheduled":
      return "bg-amber-500/10 text-amber-400";
    case "dead":
      return "bg-rose-500/20 text-rose-300";
    default:
      return "bg-rose-500/10 text-rose-400";
  }
}

/** Human label per V14.2 notification status. */
function notificationStatusLabel(status: string): string {
  switch (status) {
    case "delivered":
      return "delivered";
    case "retry_scheduled":
      return "retry scheduled";
    case "dead":
      return "dead";
    default:
      return status || "failed";
  }
}

/** Billing tab (Stripe Checkout, Phase 1). Reads the config-defined
 *  plan catalog and the org's current subscription; checkout starts a
 *  hosted Stripe session and redirects the browser away. Plan changes
 *  only ever take effect via signed webhooks, so a return from
 *  checkout shows a transient notice and refetches the (possibly
 *  still-previous) subscription state. */
function BillingSettings() {
  const [plans, setPlans] = useState<BillingPlan[]>([]);
  const [subscription, setSubscription] = useState<BillingSubscription | null>(
    null
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [pendingPlan, setPendingPlan] = useState<string | null>(null);
  const [portalPending, setPortalPending] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [planList, sub] = await Promise.all([
        api.getBillingPlans(),
        api.getBillingSubscription(),
      ]);
      setPlans(planList);
      setSubscription(sub);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
    // Surface the checkout return (?billing=success|cancelled) once,
    // then drop the marker from the URL so refreshes don't repeat it.
    const marker = new URLSearchParams(window.location.search).get("billing");
    if (marker === "success") {
      setNotice(
        "Payment received — your plan updates shortly once Stripe confirms it."
      );
    } else if (marker === "cancelled") {
      setNotice("Checkout cancelled — no changes were made.");
    } else if (marker === "portal") {
      setNotice(
        "Billing portal — any changes apply via Stripe; plan updates shortly."
      );
    }
    if (marker) {
      const url = new URL(window.location.href);
      url.searchParams.delete("billing");
      window.history.replaceState(null, "", url.toString());
    }
  }, [load]);

  const startCheckout = async (planId: string) => {
    setPendingPlan(planId);
    setError(null);
    try {
      const resp = await api.createCheckout(planId);
      window.location.assign(resp.url);
    } catch (err) {
      setError(errorMessage(err));
      setPendingPlan(null);
    }
  };

  const openPortal = async () => {
    setPortalPending(true);
    setError(null);
    try {
      const resp = await api.createPortalSession();
      window.location.assign(resp.url);
    } catch (err) {
      setError(errorMessage(err));
      setPortalPending(false);
    }
  };

  const currentPlan = subscription?.plan ?? null;

  return (
    <section className="space-y-6">
      <div>
        <h2 className="text-lg font-semibold text-zinc-900 dark:text-zinc-100">
          Billing
        </h2>
        <p className="mt-1 text-sm text-zinc-500 dark:text-zinc-400">
          Plans are managed through Stripe Checkout. Your plan and monitor
          limit update automatically when Stripe confirms a payment — no
          manual refresh needed.
        </p>
      </div>

      {notice ? (
        <p className="rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-200">
          {notice}
        </p>
      ) : null}
      {error ? (
        <p className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800 dark:border-red-900 dark:bg-red-950 dark:text-red-200">
          {error}
        </p>
      ) : null}

      {loading ? (
        <p className="flex items-center gap-2 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading billing…
        </p>
      ) : subscription ? (
        <div className="rounded-lg border border-zinc-200 bg-white p-4 text-sm dark:border-zinc-800 dark:bg-zinc-900">
          <p>
            Current plan:{" "}
            <span className="font-medium capitalize text-zinc-900 dark:text-zinc-100">
              {subscription.plan}
            </span>
            {" · "}
            {subscription.max_monitors} monitor limit
            {subscription.status !== "none" ? (
              <>
                {" · "}
                <span className="font-medium capitalize">
                  {subscription.status.replace(/_/g, " ")}
                </span>
              </>
            ) : null}
          </p>
          {["past_due", "incomplete", "unpaid"].includes(subscription.status) &&
          subscription.plan_tier &&
          subscription.plan_tier !== "free" ? (
            <p className="mt-2 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-200">
              Payment problem — your {subscription.plan} plan stays active{" "}
              {subscription.grace_until
                ? `until ${fmtDate(subscription.grace_until)}`
                : "until the problem is resolved"}
              , then it downgrades to Free. Update your payment method with
              Manage billing.
            </p>
          ) : null}
          {subscription.current_period_end ? (
            <p className="mt-1 text-zinc-500 dark:text-zinc-400">
              Current period ends{" "}
              {fmtDate(subscription.current_period_end)}
              {subscription.cancel_at_period_end
                ? " — cancellation scheduled at period end"
                : ""}
            </p>
          ) : null}
          {subscription.status === "trialing" && subscription.trial_end ? (
            <p className="mt-1 text-zinc-500 dark:text-zinc-400">
              Trial ends {fmtDate(subscription.trial_end)} — billing starts
              then
              {subscription.cancel_at_period_end
                ? " — cancellation scheduled at trial end"
                : ""}
            </p>
          ) : null}
          {subscription.quantity != null ? (
            <p className="mt-1 text-zinc-500 dark:text-zinc-400">
              {subscription.member_count} member
              {subscription.member_count === 1 ? "" : "s"} ·{" "}
              {subscription.quantity} seat
              {subscription.quantity === 1 ? "" : "s"} billed
            </p>
          ) : null}
          {subscription.status !== "none" ? (
            <button
              type="button"
              onClick={() => void openPortal()}
              disabled={portalPending}
              className={`${primaryBtnCls} mt-3`}
            >
              {portalPending ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : null}
              Manage billing
            </button>
          ) : null}
        </div>
      ) : null}

      <div className="grid gap-4 md:grid-cols-3">
        {plans.map((plan) => {
          const isCurrent = plan.plan_id === currentPlan;
          const purchasable =
            plan.plan_id !== "free" && plan.available && !isCurrent;
          return (
            <div
              key={plan.plan_id}
              className={`rounded-lg border p-4 ${
                isCurrent
                  ? "border-emerald-400 bg-emerald-50/50 dark:border-emerald-800 dark:bg-emerald-950/40"
                  : "border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900"
              }`}
            >
              <h3 className="text-base font-semibold capitalize text-zinc-900 dark:text-zinc-100">
                {plan.label}
              </h3>
              <p className="mt-1 text-sm text-zinc-500 dark:text-zinc-400">
                {plan.max_monitors} monitors
                {plan.seat_limit != null ? ` · ${plan.seat_limit} seats` : ""}
                {!isCurrent &&
                plan.plan_id !== "free" &&
                plan.trial_days != null ? (
                  <>
                    {" · "}
                    {plan.trial_days}-day trial
                  </>
                ) : null}
              </p>
              {isCurrent ? (
                <p className="mt-3 text-sm font-medium text-emerald-700 dark:text-emerald-300">
                  Current plan
                </p>
              ) : plan.plan_id === "free" ? (
                <p className="mt-3 text-sm text-zinc-400">
                  Free forever — no card required.
                </p>
              ) : (
                <button
                  type="button"
                  onClick={() => void startCheckout(plan.plan_id)}
                  disabled={!purchasable || pendingPlan !== null}
                  className={`${primaryBtnCls} mt-3 w-full`}
                >
                  {pendingPlan === plan.plan_id ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : null}
                  {!plan.available
                    ? "Unavailable"
                    : plan.plan_id === "enterprise"
                      ? "Contact sales"
                      : "Upgrade"}
                </button>
              )}
            </div>
          );
        })}
      </div>
      {!plans.some((p) => p.available && p.plan_id !== "free") && !loading ? (
        <p className="text-sm text-zinc-500 dark:text-zinc-400">
          Paid plans are not yet available for this workspace. The free plan
          remains fully usable.
        </p>
      ) : null}
    </section>
  );
}

export default function SettingsPage() {
  const [tab, setTab] = useState<Tab>("general");
  const [me, setMe] = useState<MeResponse | null>(null);
  const [webhooks, setWebhooks] = useState<WebhookEndpoint[]>([]);
  const [members, setMembers] = useState<OrgMembersResponse | null>(null);
  const [apiKeys, setApiKeys] = useState<
    { id: number; name: string; key_prefix: string; last_used_at: string | null; created_at: string }[]
  >([]);
  const [channels, setChannels] = useState<AlertChannel[]>([]);
  // V14.2 delivery ledger (per expanded channel)
  const [expandedChannelId, setExpandedChannelId] = useState<number | null>(
    null
  );
  const [channelDeliveries, setChannelDeliveries] = useState<
    Record<number, NotificationDelivery[]>
  >({});
  const [deliveriesLoadingId, setDeliveriesLoadingId] = useState<number | null>(
    null
  );
  const [retryingDeliveryId, setRetryingDeliveryId] = useState<number | null>(
    null
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  // Org form
  const [orgName, setOrgName] = useState("");
  const [savingOrg, setSavingOrg] = useState(false);

  // Status page branding (V3.3)
  const [brandColor, setBrandColor] = useState("#10b981");
  const [logoUrl, setLogoUrl] = useState("");
  const [announcementBanner, setAnnouncementBanner] = useState("");
  const [savingBranding, setSavingBranding] = useState(false);

  // Webhook form
  const [showAddWebhook, setShowAddWebhook] = useState(false);
  const [webhookUrl, setWebhookUrl] = useState("");
  const [webhookBusy, setWebhookBusy] = useState(false);
  const [testResults, setTestResults] = useState<
    Record<number, WebhookTestResult>
  >({});
  const [testingId, setTestingId] = useState<number | null>(null);

  // Team: invite form + copy-once banner
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<"admin" | "member">("member");
  const [inviting, setInviting] = useState(false);
  const [newInvite, setNewInvite] = useState<OrgInviteCreated | null>(null);

  // API keys: create form + copy-once banner
  const [showAddKey, setShowAddKey] = useState(false);
  const [keyName, setKeyName] = useState("");
  const [creatingKey, setCreatingKey] = useState(false);
  const [newKey, setNewKey] = useState<ApiKeyCreated | null>(null);

  // Alert channels: create modal
  const [showAddChannel, setShowAddChannel] = useState(false);
  const [channelType, setChannelType] = useState<AlertChannelType>("slack");
  const [channelWebhookUrl, setChannelWebhookUrl] = useState("");
  const [channelEmails, setChannelEmails] = useState("");
  const [channelBotToken, setChannelBotToken] = useState("");
  const [channelChatId, setChannelChatId] = useState("");
  const [channelRoutingKey, setChannelRoutingKey] = useState("");
  const [channelSource, setChannelSource] = useState("");
  const [channelServiceId, setChannelServiceId] = useState("");
  const [channelApiKey, setChannelApiKey] = useState("");
  const [channelRegion, setChannelRegion] = useState<"us" | "eu">("us");
  const [channelPriority, setChannelPriority] = useState("P3");
  const [channelTeamId, setChannelTeamId] = useState("");
  const [channelAccountSid, setChannelAccountSid] = useState("");
  const [channelAuthToken, setChannelAuthToken] = useState("");
  const [channelFromNumber, setChannelFromNumber] = useState("");
  const [channelRecipients, setChannelRecipients] = useState("");
  const [channelBodyTemplate, setChannelBodyTemplate] = useState("");
  const [channelSmsConsent, setChannelSmsConsent] = useState(false);
  const [testingChannelId, setTestingChannelId] = useState<number | null>(null);
  // V15.3: active-hours windows in the create modal ([] = always).
  const [channelWindows, setChannelWindows] = useState<ActiveHoursWindow[]>([]);
  const [creatingChannel, setCreatingChannel] = useState(false);

  // Browser push notifications (Web Push / VAPID): this browser's own
  // subscriptions and the browser's notification permission state.
  const [pushSubscriptions, setPushSubscriptions] = useState<PushSubscription[]>([]);
  const [pushSupportState, setPushSupportState] =
    useState<PushSupport>("supported");
  const [pushBusy, setPushBusy] = useState(false);
  const [pushError, setPushError] = useState<string | null>(null);

  // Data retention (general tab; writes are owner/admin only)
  const [retention, setRetention] = useState<OrgRetentionSettingsRead | null>(null);
  const [retentionDraft, setRetentionDraft] = useState<Record<string, string>>({});
  const [retentionLoading, setRetentionLoading] = useState(false);
  const [savingRetention, setSavingRetention] = useState(false);
  const [retentionError, setRetentionError] = useState<string | null>(null);

  // Audit log (V3.4 — owner/admin only)
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>([]);
  const [auditTotal, setAuditTotal] = useState(0);
  const [auditOffset, setAuditOffset] = useState(0);
  const [auditAction, setAuditAction] = useState("");
  const [auditLoading, setAuditLoading] = useState(false);

  const isWriter = me?.role === "owner" || me?.role === "admin";

  // Magic-link URL for the copy-once invite banner (issue #130). Resolved
  // against the current origin only on the client (the banner renders after a
  // user action); the token rides in the URL fragment so it is never sent to a
  // server, leaked via Referer, or logged.
  const inviteLink =
    newInvite && typeof window !== "undefined"
      ? buildInviteAcceptUrl(window.location.origin, newInvite.token)
      : "";

  // Absolute badge URL (V3.3). API_BASE may be relative ("/api/v1", proxied
  // by nginx) — in that case resolve against the current origin.
  const badgeUrl = me
    ? API_BASE.startsWith("http")
      ? `${API_BASE}/status/${me.organization.slug}/badge.svg`
      : `${typeof window !== "undefined" ? window.location.origin : ""}${API_BASE}/status/${me.organization.slug}/badge.svg`
    : "";
  const badgeMarkdown = badgeUrl ? `![Status](${badgeUrl})` : "";

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [meResp, hooks, memberResp, keys, channelList] = await Promise.all([
        api.me(),
        api.listWebhooks(),
        api.listMembers(),
        api.listApiKeys(),
        api.listAlertChannels(),
      ]);
      setMe(meResp);
      setOrgName(meResp.organization.name);
      setBrandColor(meResp.organization.brand_color || "#10b981");
      setLogoUrl(meResp.organization.logo_url || "");
      setAnnouncementBanner(meResp.organization.announcement_banner || "");
      setWebhooks(hooks);
      setMembers(memberResp);
      setApiKeys(keys);
      setChannels(channelList);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  // Audit log is loaded lazily, only while its tab is open (V3.4).
  const loadAuditLogs = useCallback(async (offset: number, action: string) => {
    setAuditLoading(true);
    try {
      const resp = await api.listAuditLogs({
        limit: AUDIT_PAGE_SIZE,
        offset,
        action: action || undefined,
      });
      setAuditLogs(resp.items);
      setAuditTotal(resp.total);
      // Commit the offset only once the page is actually on screen (#399).
      setAuditOffset(offset);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setAuditLoading(false);
    }
  }, []);

  useEffect(() => {
    if (tab === "audit" && isWriter) {
      void loadAuditLogs(0, auditAction);
    }
  }, [tab, isWriter, auditAction, loadAuditLogs]);

  // Data retention is loaded lazily with the general tab. Failures are
  // isolated to the retention section so the rest of Settings still loads.
  const loadRetention = useCallback(async () => {
    setRetentionLoading(true);
    setRetentionError(null);
    try {
      const resp = await api.getRetentionSettings();
      setRetention(resp);
      setRetentionDraft(
        Object.fromEntries(
          RETENTION_FIELDS.map((f) => [
            f.field,
            resp[f.field as keyof OrgRetentionSettingsRead] == null
              ? ""
              : String(resp[f.field as keyof OrgRetentionSettingsRead]),
          ])
        )
      );
    } catch (err) {
      setRetentionError(errorMessage(err));
    } finally {
      setRetentionLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadRetention();
  }, [loadRetention]);

  // Push subscriptions load lazily with the alerts tab; permission
  // state is local browser state, refreshed on every visit.
  const loadPushSubscriptions = useCallback(async () => {
    setPushSupportState(pushSupport());
    try {
      setPushSubscriptions(await api.listPushSubscriptions());
    } catch {
      // Keep the card usable even if the list fetch fails; the
      // enable/disable actions surface their own errors.
      setPushSubscriptions([]);
    }
    // Re-POST this browser's current subscription after the list
    // fetch so a key rotation is picked up without a manual toggle.
    // Fire-and-forget: sync swallows its own failures.
    void syncBrowserPushSubscription();
  }, []);

  useEffect(() => {
    if (tab === "alerts") {
      void loadPushSubscriptions();
    }
  }, [tab, loadPushSubscriptions]);

  async function togglePush() {
    setPushBusy(true);
    setPushError(null);
    try {
      if (pushSubscriptions.length > 0) {
        await disablePush();
        setNotice("Browser push notifications disabled.");
      } else {
        await enablePush();
        setNotice("Browser push notifications enabled for this browser.");
      }
      await loadPushSubscriptions();
    } catch (err) {
      setPushError(errorMessage(err));
    } finally {
      setPushBusy(false);
    }
  }

  async function saveRetention(e: FormEvent) {
    e.preventDefault();
    setSavingRetention(true);
    setRetentionError(null);
    try {
      const payload: OrgRetentionSettingsPatch = {};
      for (const f of RETENTION_FIELDS) {
        const raw = retentionDraft[f.field] ?? "";
        const value = raw.trim() === "" ? null : Number.parseInt(raw, 10);
        if (value !== null && (!Number.isInteger(value) || value < f.min || value > f.max)) {
          setRetentionError(
            `${f.label} must be between ${f.min} and ${f.max} days.`
          );
          return;
        }
        (payload as Record<string, number | null>)[f.field] = value;
      }
      const updated = await api.updateRetentionSettings(payload);
      setRetention(updated);
      setRetentionDraft(
        Object.fromEntries(
          RETENTION_FIELDS.map((f) => [
            f.field,
            updated[f.field as keyof OrgRetentionSettingsRead] == null
              ? ""
              : String(updated[f.field as keyof OrgRetentionSettingsRead]),
          ])
        )
      );
      setNotice("Retention settings updated.");
    } catch (err) {
      setRetentionError(errorMessage(err));
    } finally {
      setSavingRetention(false);
    }
  }

  // Map user id -> email so audit rows can show who acted.
  const actorEmails = new Map<number, string>(
    (members?.members ?? []).map((m) => [m.id, m.email])
  );

  async function copyText(text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard unavailable (e.g. insecure origin) — user can copy manually.
    }
  }

  async function saveOrg(e: FormEvent) {
    e.preventDefault();
    setSavingOrg(true);
    setError(null);
    try {
      const updated = await api.updateOrg({ name: orgName });
      setMe((prev) =>
        prev
          ? { ...prev, organization: { ...prev.organization, ...updated } }
          : prev
      );
      setNotice("Organization updated.");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSavingOrg(false);
    }
  }

  async function saveBranding(e: FormEvent) {
    e.preventDefault();
    setSavingBranding(true);
    setError(null);
    try {
      const updated = await api.updateOrg({
        brand_color: brandColor || null,
        logo_url: logoUrl.trim() || null,
        announcement_banner: announcementBanner.trim() || null,
      });
      setMe((prev) =>
        prev
          ? { ...prev, organization: { ...prev.organization, ...updated } }
          : prev
      );
      setNotice("Status page branding updated.");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSavingBranding(false);
    }
  }

  async function addWebhook(e: FormEvent) {
    e.preventDefault();
    setWebhookBusy(true);
    setError(null);
    try {
      await api.createWebhook({ url: webhookUrl });
      setShowAddWebhook(false);
      setWebhookUrl("");
      setWebhooks(await api.listWebhooks());
      setNotice("Webhook created. Manage events, secrets & delivery logs on the Webhooks page.");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setWebhookBusy(false);
    }
  }

  async function toggleWebhook(wh: WebhookEndpoint) {
    try {
      await api.patchWebhook(wh.id, { is_active: !wh.is_active });
      setWebhooks(await api.listWebhooks());
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function removeWebhook(wh: WebhookEndpoint) {
    if (!window.confirm(`Delete webhook for ${wh.url}?`)) return;
    try {
      await api.deleteWebhook(wh.id);
      setWebhooks(await api.listWebhooks());
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function sendTest(wh: WebhookEndpoint) {
    setTestingId(wh.id);
    setTestResults((prev) => {
      const next = { ...prev };
      delete next[wh.id];
      return next;
    });
    try {
      const result = await api.testWebhook(wh.id);
      setTestResults((prev) => ({ ...prev, [wh.id]: result }));
    } catch (err) {
      setTestResults((prev) => ({
        ...prev,
        [wh.id]: { delivered: false, status_code: null, error: errorMessage(err) },
      }));
    } finally {
      setTestingId(null);
    }
  }

  // --- Team -------------------------------------------------------------------------
  async function sendInvite(e: FormEvent) {
    e.preventDefault();
    setInviting(true);
    setError(null);
    setNotice(null);
    try {
      const invite = await api.createInvite(inviteEmail, inviteRole);
      setNewInvite(invite);
      setInviteEmail("");
      setInviteRole("member");
      setMembers(await api.listMembers());
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setInviting(false);
    }
  }

  // --- API keys -----------------------------------------------------------------------
  async function createApiKey(e: FormEvent) {
    e.preventDefault();
    setCreatingKey(true);
    setError(null);
    try {
      const created = await api.createApiKey(keyName);
      setNewKey(created);
      setShowAddKey(false);
      setKeyName("");
      setApiKeys(await api.listApiKeys());
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setCreatingKey(false);
    }
  }

  async function removeApiKey(id: number, name: string) {
    if (!window.confirm(`Delete API key "${name}"?`)) return;
    try {
      await api.deleteApiKey(id);
      setApiKeys(await api.listApiKeys());
      setNotice("API key deleted.");
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  // --- Alert channels -------------------------------------------------------------------
  async function createChannel(e: FormEvent) {
    e.preventDefault();
    setCreatingChannel(true);
    setError(null);
    try {
      const config =
        channelType === "slack" ||
        channelType === "discord" ||
        channelType === "teams"
          ? { webhook_url: channelWebhookUrl }
          : channelType === "telegram"
            ? {
                bot_token: channelBotToken.trim(),
                chat_id: channelChatId.trim(),
              }
            : channelType === "pagerduty"
              ? {
                  routing_key: channelRoutingKey.trim(),
                  ...(channelSource.trim()
                    ? { source: channelSource.trim() }
                    : {}),
                  ...(channelServiceId.trim()
                    ? { service_id: channelServiceId.trim() }
                    : {}),
                }
              : channelType === "opsgenie"
                ? {
                    api_key: channelApiKey.trim(),
                    region: channelRegion,
                    priority: channelPriority,
                    ...(channelTeamId.trim()
                      ? { team_id: channelTeamId.trim() }
                      : {}),
                  }
                : channelType === "sms"
                  ? {
                      account_sid: channelAccountSid.trim(),
                      auth_token: channelAuthToken.trim(),
                      from_number: channelFromNumber.trim(),
                      recipients: channelRecipients
                        .split("\n")
                        .map((s) => s.trim())
                        .filter(Boolean),
                      ...(channelBodyTemplate.trim()
                        ? { body_template: channelBodyTemplate.trim() }
                        : {}),
                      consent_confirmed: channelSmsConsent,
                    }
                  : channelType === "webpush"
                    ? {}
                    : {
                    emails: channelEmails
                      .split(",")
                      .map((s) => s.trim())
                      .filter(Boolean),
                  };
      await api.createAlertChannel(
        channelType,
        config,
        channelWindows.length > 0 ? channelWindows : undefined
      );
      setShowAddChannel(false);
      setChannelWebhookUrl("");
      setChannelEmails("");
      setChannelBotToken("");
      setChannelChatId("");
      setChannelRoutingKey("");
      setChannelSource("");
      setChannelServiceId("");
      setChannelApiKey("");
      setChannelRegion("us");
      setChannelPriority("P3");
      setChannelTeamId("");
      setChannelAccountSid("");
      setChannelAuthToken("");
      setChannelFromNumber("");
      setChannelRecipients("");
      setChannelBodyTemplate("");
      setChannelSmsConsent(false);
      setChannelWindows([]);
      setChannels(await api.listAlertChannels());
      setNotice("Alert channel created.");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setCreatingChannel(false);
    }
  }

  async function toggleChannel(channel: AlertChannel) {
    try {
      await api.patchAlertChannel(channel.id, { is_active: !channel.is_active });
      setChannels(await api.listAlertChannels());
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function removeChannel(channel: AlertChannel) {
    if (!window.confirm("Delete this alert channel?")) return;
    try {
      await api.deleteAlertChannel(channel.id);
      setChannels(await api.listAlertChannels());
      setNotice("Alert channel deleted.");
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function testChannel(channel: AlertChannel) {
    setTestingChannelId(channel.id);
    setError(null);
    setNotice(null);
    try {
      const result = await api.testAlertChannel(channel.id);
      if (result.delivered) {
        setNotice(
          channel.type === "sms"
            ? `Test SMS delivered (HTTP ${result.status_code ?? "?"}) — check every recipient's phone.`
            : channel.type === "webpush"
              ? `Test push delivered (HTTP ${result.status_code ?? "?"}) — check every subscribed browser.`
              : `Test alert delivered to ${channel.type} (HTTP ${result.status_code ?? "?"}) — check your incident system.`
        );
      } else {
        setError(
          `Test alert to ${channel.type} was not delivered${
            result.status_code ? ` (HTTP ${result.status_code})` : ""
          }${result.error ? `: ${result.error}` : ""}.`
        );
      }
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setTestingChannelId(null);
    }
  }

  function channelSummary(channel: AlertChannel): string {
    if (channel.type === "telegram") {
      const chatId = channel.config.chat_id;
      return chatId === undefined || chatId === null
        ? ""
        : `chat ${String(chatId)}`;
    }
    if (channel.type === "email") {
      const emails = channel.config.emails;
      return Array.isArray(emails) ? emails.join(", ") : "";
    }
    if (channel.type === "pagerduty") {
      return channel.config.service_id
        ? `service ${String(channel.config.service_id)}`
        : "";
    }
    if (channel.type === "opsgenie") {
      const region = channel.config.region;
      return region ? `region ${String(region)}` : "";
    }
    if (channel.type === "sms") {
      const recipients = channel.config.recipients;
      const count = Array.isArray(recipients) ? recipients.length : 0;
      const fromNumber = channel.config.from_number;
      return fromNumber
        ? `from ${String(fromNumber)} · ${count} recipient${count === 1 ? "" : "s"}`
        : "";
    }
    if (channel.type === "webpush") {
      return "Browser push subscriptions";
    }
    // slack | discord | teams — the webhook URL identifies the channel.
    return String(channel.config.webhook_url ?? "");
  }

  function channelTypeIcon(channel: AlertChannel) {
    const cls = "h-4 w-4 shrink-0 text-zinc-500";
    switch (channel.type) {
      case "telegram":
        return <Send className={cls} />;
      case "discord":
        return <Hash className={cls} />;
      case "teams":
        return <Users className={cls} />;
      case "email":
        return <Mail className={cls} />;
      case "pagerduty":
      case "opsgenie":
      case "webpush":
        return <Bell className={cls} />;
      case "sms":
        return <MessageSquare className={cls} />;
      default:
        return <MessageSquare className={cls} />;
    }
  }

  // --- V15.3: active-hours schedule editor --------------------------------------
  const WEEKDAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

  function updateChannelWindow(index: number, patch: Partial<ActiveHoursWindow>) {
    setChannelWindows((prev) =>
      prev.map((w, i) => (i === index ? { ...w, ...patch } : w))
    );
  }

  function toggleChannelWindowDay(index: number, day: number) {
    setChannelWindows((prev) =>
      prev.map((w, i) => {
        if (i !== index) return w;
        const days = w.days.includes(day)
          ? w.days.filter((d) => d !== day)
          : [...w.days, day].sort((a, b) => a - b);
        return { ...w, days };
      })
    );
  }

  /** One-line schedule summary for the channel list; "" = always active. */
  function scheduleSummary(channel: AlertChannel): string {
    if (!channel.active_hours || channel.active_hours.length === 0) return "";
    return channel.active_hours
      .map(
        (w) =>
          `${w.days.map((d) => WEEKDAY_LABELS[d] ?? d).join(", ")} ` +
          `${w.start}–${w.end} (${w.timezone})`
      )
      .join(" · ");
  }

  // --- V14.2 delivery ledger -----------------------------------------------------
  async function loadChannelDeliveries(channelId: number) {
    setDeliveriesLoadingId(channelId);
    try {
      const rows = await api.listAlertChannelDeliveries(channelId);
      setChannelDeliveries((prev) => ({ ...prev, [channelId]: rows }));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setDeliveriesLoadingId(null);
    }
  }

  async function toggleChannelDeliveries(channel: AlertChannel) {
    if (expandedChannelId === channel.id) {
      setExpandedChannelId(null);
      return;
    }
    setExpandedChannelId(channel.id);
    await loadChannelDeliveries(channel.id);
  }

  async function retryNotificationDelivery(
    channelId: number,
    delivery: NotificationDelivery
  ) {
    setRetryingDeliveryId(delivery.id);
    setError(null);
    try {
      await api.retryNotificationDelivery(delivery.id);
      setNotice("Notification replayed.");
      await loadChannelDeliveries(channelId);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setRetryingDeliveryId(null);
    }
  }

  if (loading && !me) {
    return (
      <div className="flex items-center justify-center py-24">
        <Loader2 className="h-6 w-6 animate-spin text-emerald-400" />
      </div>
    );
  }

  return (
    <div className="max-w-3xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Settings</h1>
        <p className="mt-0.5 text-sm text-zinc-500">
          Organization, plan, integrations, team and alerting.
        </p>
      </div>

      {/* Tabs (Audit Log is owner/admin only — mirrors the API RBAC) */}
      <div className="flex gap-1 rounded-lg border border-zinc-800 bg-zinc-900 p-1">
        {TABS.filter((t) => !t.writerOnly || isWriter).map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={`flex-1 rounded-md px-3 py-1.5 text-sm font-medium transition ${
              tab === t.id
                ? "bg-zinc-800 text-zinc-100"
                : "text-zinc-500 hover:text-zinc-300"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
          {error}
        </p>
      ) : null}
      {notice ? (
        <p className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-400">
          {notice}
        </p>
      ) : null}

      {tab === "general" ? (
        <>
          {/* Organization */}
          <section className="rounded-xl border border-zinc-800 bg-zinc-900 p-5">
            <h2 className="text-sm font-semibold">Organization</h2>
            <form onSubmit={saveOrg} className="mt-4 space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className={labelCls} htmlFor="org-name">
                    Name
                  </label>
                  <input
                    id="org-name"
                    value={orgName}
                    onChange={(e) => setOrgName(e.target.value)}
                    className={inputCls}
                  />
                </div>
                <div>
                  <label className={labelCls}>Status page</label>
                  {me ? (
                    <Link
                      href={`/status/${me.organization.slug}`}
                      target="_blank"
                      className="mt-2 inline-flex items-center gap-1.5 text-sm text-emerald-400 hover:text-emerald-300"
                    >
                      /status/{me.organization.slug}
                      <ExternalLink className="h-3.5 w-3.5" />
                    </Link>
                  ) : null}
                </div>
              </div>
              <div className="flex justify-end">
                <button type="submit" disabled={savingOrg} className={primaryBtnCls}>
                  {savingOrg ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                  Save
                </button>
              </div>
            </form>
          </section>

          {/* Plan — display-only: plan/quota are billing-owned (#61) and
              cannot be changed from tenant settings. */}
          <section className="rounded-xl border border-zinc-800 bg-zinc-900 p-5">
            <h2 className="text-sm font-semibold">Plan</h2>
            <p className="mt-1 text-xs text-zinc-500">
              Your current plan. Plan changes are handled outside tenant
              settings.
            </p>
            <div className="mt-4 grid gap-3 sm:grid-cols-3">
              {PLANS.map((p) => {
                const active = me?.organization.plan === p.id;
                return (
                  <div
                    key={p.id}
                    className={`rounded-lg border p-4 text-left ${
                      active
                        ? "border-emerald-500/50 bg-emerald-500/5"
                        : "border-zinc-800"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <p className="text-sm font-semibold">{p.label}</p>
                      {active ? (
                        <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-medium uppercase text-emerald-400">
                          current
                        </span>
                      ) : null}
                    </div>
                    <p className="mt-1 text-xs text-zinc-500">{p.blurb}</p>
                    <p className="mt-2 text-xs text-zinc-400">
                      {p.quota} monitors max
                    </p>
                  </div>
                );
              })}
            </div>
          </section>

          {/* Data retention */}
          <section className="rounded-xl border border-zinc-800 bg-zinc-900 p-5">
            <h2 className="text-sm font-semibold">Data retention</h2>
            <p className="mt-1 text-xs text-zinc-500">
              How long PulseGrid keeps monitoring and audit data before the
              purge worker deletes it. Leave a field blank to use the global
              default. Safety rules always apply: in-flight deliveries, open
              incidents, running investigations, pending remediation, and
              your SLO windows are never purged early.
            </p>
            {retentionLoading ? (
              <p className="mt-4 text-sm text-zinc-400">Loading retention settings…</p>
            ) : retentionError ? (
              <div className="mt-4">
                <p className="rounded-lg border border-red-800 bg-red-950 px-3 py-2 text-sm text-red-300">
                  {retentionError}
                </p>
                <button
                  type="button"
                  onClick={() => void loadRetention()}
                  className={`${secondaryBtnCls} mt-3`}
                >
                  Retry
                </button>
              </div>
            ) : retention ? (
              <form onSubmit={saveRetention} className="mt-4">
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  {RETENTION_FIELDS.map((f) => {
                    const effective =
                      retention[`effective_${f.field}` as keyof OrgRetentionSettingsRead];
                    return (
                      <div key={f.field}>
                        <label
                          htmlFor={`retention-${f.field}`}
                          className="block text-xs font-medium text-zinc-400"
                        >
                          {f.label} (days)
                        </label>
                        <input
                          id={`retention-${f.field}`}
                          type="number"
                          min={f.min}
                          max={f.max}
                          value={retentionDraft[f.field] ?? ""}
                          disabled={!isWriter}
                          onChange={(e) =>
                            setRetentionDraft((prev) => ({
                              ...prev,
                              [f.field]: e.target.value,
                            }))
                          }
                          className="mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 disabled:cursor-not-allowed disabled:opacity-60"
                        />
                        <p className="mt-1 text-xs text-zinc-500">
                          Effective: {effective} days
                          {retentionDraft[f.field] === "" ||
                          retentionDraft[f.field] === undefined
                            ? " (global default)"
                            : ""}
                        </p>
                      </div>
                    );
                  })}
                </div>
                {retention.last_purged_at ? (
                  <p className="mt-4 text-xs text-zinc-500">
                    Last purged: {fmtDate(retention.last_purged_at)}
                  </p>
                ) : null}
                {isWriter ? (
                  <button
                    type="submit"
                    disabled={savingRetention}
                    className={`${primaryBtnCls} mt-4`}
                  >
                    {savingRetention ? "Saving…" : "Save retention settings"}
                  </button>
                ) : (
                  <p className="mt-4 text-xs text-zinc-500">
                    Members can view retention settings but only owners and admins
                    can change them.
                  </p>
                )}
              </form>
            ) : null}
          </section>

          {/* Branding & badge embed (V3.3) */}
          <section className="rounded-xl border border-zinc-800 bg-zinc-900 p-5">
            <h2 className="text-sm font-semibold">Status Page Branding</h2>
            <p className="mt-1 text-xs text-zinc-500">
              Customizes your public status page and the embeddable uptime
              badge.
            </p>
            <form onSubmit={saveBranding} className="mt-4 space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className={labelCls} htmlFor="brand-color">
                    Brand color
                  </label>
                  <div className="mt-1 flex items-center gap-2">
                    <input
                      id="brand-color"
                      type="color"
                      value={brandColor}
                      onChange={(e) => setBrandColor(e.target.value)}
                      className="h-9 w-10 cursor-pointer rounded border border-zinc-700 bg-zinc-950"
                    />
                    <input
                      value={brandColor}
                      onChange={(e) => setBrandColor(e.target.value)}
                      pattern="#?[0-9a-fA-F]{6}"
                      placeholder="#10b981"
                      className={inputCls}
                    />
                  </div>
                </div>
                <div>
                  <label className={labelCls} htmlFor="logo-url">
                    Logo URL
                  </label>
                  <input
                    id="logo-url"
                    value={logoUrl}
                    onChange={(e) => setLogoUrl(e.target.value)}
                    placeholder="https://example.com/logo.png"
                    className={`${inputCls} mt-1`}
                  />
                </div>
              </div>
              <div>
                <label className={labelCls} htmlFor="announcement-banner">
                  Announcement banner
                </label>
                <input
                  id="announcement-banner"
                  value={announcementBanner}
                  onChange={(e) => setAnnouncementBanner(e.target.value)}
                  maxLength={280}
                  placeholder="e.g. Scheduled maintenance Sunday 02:00 UTC"
                  className={`${inputCls} mt-1`}
                />
              </div>
              <div className="flex justify-end">
                <button
                  type="submit"
                  disabled={savingBranding}
                  className={primaryBtnCls}
                >
                  {savingBranding ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : null}
                  Save branding
                </button>
              </div>
            </form>

            {/* Badge embed */}
            {me ? (
              <div className="mt-2 border-t border-zinc-800 pt-4">
                <p className="text-xs font-medium text-zinc-400">
                  Uptime badge
                </p>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={`${badgeUrl}`}
                  alt="PulseGrid uptime badge"
                  className="mt-2"
                />
                <p className="mt-3 text-xs font-medium text-zinc-400">
                  Markdown embed
                </p>
                <div className="mt-1 flex items-center gap-2">
                  <code className="min-w-0 flex-1 truncate rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-xs text-zinc-300">
                    {badgeMarkdown}
                  </code>
                  <button
                    type="button"
                    onClick={() => void copyText(badgeMarkdown)}
                    className={secondaryBtnCls}
                  >
                    {copied ? (
                      <Check className="h-3.5 w-3.5 text-emerald-400" />
                    ) : (
                      <Copy className="h-3.5 w-3.5" />
                    )}
                    {copied ? "Copied" : "Copy"}
                  </button>
                </div>
              </div>
            ) : null}
          </section>

          {/* Webhooks */}
          <section className="rounded-xl border border-zinc-800 bg-zinc-900 p-5">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-sm font-semibold">Webhooks</h2>
                <p className="mt-1 text-xs text-zinc-500">
                  Events are signed with HMAC-SHA256 in the{" "}
                  <code className="rounded bg-zinc-800 px-1 py-0.5 text-[11px]">
                    X-PulseGrid-Signature
                  </code>{" "}
                  header.
                </p>
              </div>
              <button
                onClick={() => setShowAddWebhook(true)}
                className={secondaryBtnCls}
              >
                <Plus className="h-4 w-4" />
                Add webhook
              </button>
            </div>

            <div className="mt-4 space-y-2">
              {webhooks.length === 0 ? (
                <p className="py-6 text-center text-sm text-zinc-600">
                  No webhooks configured.
                </p>
              ) : (
                webhooks.map((wh) => (
                  <div
                    key={wh.id}
                    className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-4"
                  >
                    <div className="flex items-center gap-3">
                      <Webhook className="h-4 w-4 shrink-0 text-zinc-500" />
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm text-zinc-200">{wh.url}</p>
                        <p className="mt-0.5 flex items-center gap-1 text-[11px] text-zinc-600">
                          <KeyRound className="h-3 w-3" />
                          secret: {wh.secret_hint}
                        </p>
                      </div>
                      <button
                        onClick={() => void toggleWebhook(wh)}
                        className={`rounded-lg border px-2.5 py-1 text-[11px] font-medium transition ${
                          wh.is_active
                            ? "border-emerald-500/40 text-emerald-400"
                            : "border-zinc-700 text-zinc-500"
                        }`}
                      >
                        {wh.is_active ? "Active" : "Paused"}
                      </button>
                      <button
                        onClick={() => void sendTest(wh)}
                        disabled={testingId === wh.id}
                        className="rounded-lg border border-zinc-700 p-1.5 text-zinc-400 transition hover:border-emerald-500/50 hover:text-emerald-400 disabled:opacity-50"
                        title="Send test event"
                      >
                        {testingId === wh.id ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <Send className="h-3.5 w-3.5" />
                        )}
                      </button>
                      <button
                        onClick={() => void removeWebhook(wh)}
                        className="rounded-lg border border-zinc-800 p-1.5 text-zinc-600 transition hover:border-rose-500/40 hover:text-rose-400"
                        title="Delete webhook"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                    {testResults[wh.id] ? (
                      <p
                        className={`mt-3 rounded-lg px-3 py-2 text-xs ${
                          testResults[wh.id].delivered
                            ? "border border-emerald-500/30 bg-emerald-500/10 text-emerald-400"
                            : "border border-rose-500/30 bg-rose-500/10 text-rose-400"
                        }`}
                      >
                        {testResults[wh.id].delivered
                          ? `Test delivered (HTTP ${testResults[wh.id].status_code}).`
                          : `Test failed: ${testResults[wh.id].error ?? "unknown error"}`}
                      </p>
                    ) : null}
                  </div>
                ))
              )}
            </div>
          </section>
        </>
      ) : null}

      {tab === "team" ? (
        <>
          {/* Members */}
          <section className="rounded-xl border border-zinc-800 bg-zinc-900 p-5">
            <div className="flex items-center gap-2">
              <Users className="h-4 w-4 text-zinc-500" />
              <h2 className="text-sm font-semibold">Members</h2>
            </div>
            <div className="mt-4 space-y-2">
              {(members?.members ?? []).map((m) => (
                <div
                  key={m.id}
                  className="flex items-center gap-3 rounded-lg border border-zinc-800 bg-zinc-950/60 p-3"
                >
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm text-zinc-200">
                      {m.full_name || m.email}
                    </p>
                    <p className="mt-0.5 truncate text-[11px] text-zinc-600">
                      {m.email} · joined {fmtDate(m.joined_at)}
                    </p>
                  </div>
                  <span
                    className={`rounded px-1.5 py-0.5 text-[10px] font-medium uppercase ${
                      m.role === "owner"
                        ? "bg-emerald-500/15 text-emerald-400"
                        : m.role === "admin"
                          ? "bg-sky-500/15 text-sky-400"
                          : "bg-zinc-800 text-zinc-400"
                    }`}
                  >
                    {m.role}
                  </span>
                </div>
              ))}
            </div>
          </section>

          {/* Pending invites */}
          <section className="rounded-xl border border-zinc-800 bg-zinc-900 p-5">
            <div className="flex items-center gap-2">
              <UserPlus className="h-4 w-4 text-zinc-500" />
              <h2 className="text-sm font-semibold">Pending invites</h2>
            </div>
            <div className="mt-4 space-y-2">
              {(members?.pending_invites ?? []).length === 0 ? (
                <p className="py-4 text-center text-sm text-zinc-600">
                  No pending invites.
                </p>
              ) : (
                (members?.pending_invites ?? []).map((inv) => (
                  <div
                    key={inv.id}
                    className="flex items-center gap-3 rounded-lg border border-zinc-800 bg-zinc-950/60 p-3"
                  >
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm text-zinc-200">{inv.email}</p>
                      <p className="mt-0.5 text-[11px] text-zinc-600">
                        expires {fmtDate(inv.expires_at)}
                      </p>
                    </div>
                    <span className="rounded bg-zinc-800 px-1.5 py-0.5 text-[10px] font-medium uppercase text-zinc-400">
                      {inv.role}
                    </span>
                  </div>
                ))
              )}
            </div>

            {isWriter ? (
              <>
                {/* Copy-once invite banner (issue #130): a real magic link the
                    invitee can open — the token rides in the URL fragment so it
                    is never sent to a server — with the raw token kept
                    copy-once beneath it for manual paste. */}
                {newInvite ? (
                  <div className="mt-4 rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-4">
                    <p className="text-sm font-medium text-emerald-300">
                      Invite created for {newInvite.email}
                    </p>
                    <p className="mt-1 text-xs text-zinc-400">
                      Share this invite link — it works like a magic link and
                      expires in 7 days. The token travels in the link&apos;s
                      fragment, so it is never sent to any server.
                    </p>
                    <div className="mt-3 flex items-center gap-2">
                      <code className="min-w-0 flex-1 truncate rounded bg-zinc-950 px-2 py-1.5 text-xs text-zinc-300">
                        {inviteLink}
                      </code>
                      <button
                        type="button"
                        onClick={() => void copyText(inviteLink)}
                        className="rounded-lg border border-emerald-500/40 p-1.5 text-emerald-400 transition hover:bg-emerald-500/10"
                        title="Copy invite link"
                      >
                        {copied ? (
                          <Check className="h-3.5 w-3.5" />
                        ) : (
                          <Copy className="h-3.5 w-3.5" />
                        )}
                      </button>
                    </div>
                    <p className="mt-3 text-[11px] uppercase tracking-wider text-zinc-500">
                      Or copy the raw token
                    </p>
                    <div className="mt-1 flex items-center gap-2">
                      <code className="min-w-0 flex-1 truncate rounded bg-zinc-950 px-2 py-1.5 text-xs text-zinc-300">
                        {newInvite.token}
                      </code>
                      <button
                        type="button"
                        onClick={() => void copyText(newInvite.token)}
                        className="rounded-lg border border-emerald-500/40 p-1.5 text-emerald-400 transition hover:bg-emerald-500/10"
                        title="Copy invite token"
                      >
                        {copied ? (
                          <Check className="h-3.5 w-3.5" />
                        ) : (
                          <Copy className="h-3.5 w-3.5" />
                        )}
                      </button>
                      <button
                        type="button"
                        onClick={() => setNewInvite(null)}
                        className="text-xs text-zinc-500 hover:text-zinc-300"
                      >
                        Dismiss
                      </button>
                    </div>
                  </div>
                ) : null}

                <form onSubmit={sendInvite} className="mt-4 flex flex-wrap items-end gap-3">
                  <div className="min-w-0 flex-1">
                    <label className={labelCls} htmlFor="invite-email">
                      Invite by email
                    </label>
                    <input
                      id="invite-email"
                      required
                      type="email"
                      value={inviteEmail}
                      onChange={(e) => setInviteEmail(e.target.value)}
                      placeholder="teammate@company.com"
                      className={inputCls}
                    />
                  </div>
                  <div>
                    <label className={labelCls} htmlFor="invite-role">
                      Role
                    </label>
                    <select
                      id="invite-role"
                      value={inviteRole}
                      onChange={(e) =>
                        setInviteRole(e.target.value as "admin" | "member")
                      }
                      className={inputCls}
                    >
                      <option value="member">Member</option>
                      <option value="admin">Admin</option>
                    </select>
                  </div>
                  <button type="submit" disabled={inviting} className={primaryBtnCls}>
                    {inviting ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <UserPlus className="h-4 w-4" />
                    )}
                    Invite
                  </button>
                </form>
              </>
            ) : (
              <p className="mt-4 text-xs text-zinc-600">
                Only owners and admins can invite teammates.
              </p>
            )}
          </section>
        </>
      ) : null}

      {tab === "keys" ? (
        <section className="rounded-xl border border-zinc-800 bg-zinc-900 p-5">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold">API Keys</h2>
              <p className="mt-1 text-xs text-zinc-500">
                Authenticate requests with the{" "}
                <code className="rounded bg-zinc-800 px-1 py-0.5 text-[11px]">
                  X-API-Key
                </code>{" "}
                header. Keys are scoped to this organization.
              </p>
            </div>
            {isWriter ? (
              <button
                onClick={() => setShowAddKey(true)}
                className={secondaryBtnCls}
              >
                <Plus className="h-4 w-4" />
                New key
              </button>
            ) : null}
          </div>

          {/* Copy-once banner for a newly created key */}
          {newKey ? (
            <div className="mt-4 rounded-lg border border-amber-500/30 bg-amber-500/10 p-4">
              <p className="text-sm font-medium text-amber-300">
                Key “{newKey.name}” created — copy it now
              </p>
              <p className="mt-1 text-xs text-zinc-400">
                This is the only time the full key is shown. Store it in your
                secret manager.
              </p>
              <div className="mt-3 flex items-center gap-2">
                <code className="min-w-0 flex-1 truncate rounded bg-zinc-950 px-2 py-1.5 text-xs text-zinc-300">
                  {newKey.key}
                </code>
                <button
                  type="button"
                  onClick={() => void copyText(newKey.key)}
                  className="rounded-lg border border-amber-500/40 p-1.5 text-amber-400 transition hover:bg-amber-500/10"
                  title="Copy API key"
                >
                  {copied ? (
                    <Check className="h-3.5 w-3.5" />
                  ) : (
                    <Copy className="h-3.5 w-3.5" />
                  )}
                </button>
                <button
                  type="button"
                  onClick={() => setNewKey(null)}
                  className="text-xs text-zinc-500 hover:text-zinc-300"
                >
                  Dismiss
                </button>
              </div>
            </div>
          ) : null}

          <div className="mt-4 space-y-2">
            {apiKeys.length === 0 ? (
              <p className="py-6 text-center text-sm text-zinc-600">
                No API keys yet.
              </p>
            ) : (
              apiKeys.map((k) => (
                <div
                  key={k.id}
                  className="flex items-center gap-3 rounded-lg border border-zinc-800 bg-zinc-950/60 p-4"
                >
                  <KeyRound className="h-4 w-4 shrink-0 text-zinc-500" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm text-zinc-200">{k.name}</p>
                    <p className="mt-0.5 truncate text-[11px] text-zinc-600">
                      {k.key_prefix}… · created {fmtDate(k.created_at)} · last
                      used {fmtDate(k.last_used_at)}
                    </p>
                  </div>
                  {isWriter ? (
                    <button
                      onClick={() => void removeApiKey(k.id, k.name)}
                      className="rounded-lg border border-zinc-800 p-1.5 text-zinc-600 transition hover:border-rose-500/40 hover:text-rose-400"
                      title="Delete key"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  ) : null}
                </div>
              ))
            )}
          </div>
        </section>
      ) : null}

      {tab === "alerts" ? (
        <>
        <section className="rounded-xl border border-zinc-800 bg-zinc-900 p-5">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold">Alert Channels</h2>
              <p className="mt-1 text-xs text-zinc-500">
                Incident open/resolve notifications are delivered to Slack,
                Discord and Teams webhooks, Telegram chats and email
                recipients.
              </p>
            </div>
            {isWriter ? (
              <button
                onClick={() => setShowAddChannel(true)}
                className={secondaryBtnCls}
              >
                <Plus className="h-4 w-4" />
                Add channel
              </button>
            ) : null}
          </div>

          <div className="mt-4 space-y-2">
            {channels.length === 0 ? (
              <p className="py-6 text-center text-sm text-zinc-600">
                No alert channels configured.
              </p>
            ) : (
              channels.map((ch) => (
                <div
                  key={ch.id}
                  className="rounded-lg border border-zinc-800 bg-zinc-950/60"
                >
                  <div className="flex items-center gap-3 p-4">
                  {channelTypeIcon(ch)}
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm text-zinc-200">
                      {channelSummary(ch) ||
                        ({ slack: "Slack", telegram: "Telegram", discord: "Discord", teams: "Microsoft Teams", email: "Email", pagerduty: "PagerDuty", opsgenie: "Opsgenie", sms: "SMS", webpush: "Web Push" }[ch.type] ?? ch.type)}
                    </p>
                    <p className="mt-0.5 text-[11px] uppercase text-zinc-600">
                      {ch.type}
                    </p>
                    {scheduleSummary(ch) ? (
                      <p
                        className="truncate text-[11px] text-zinc-500"
                        title={scheduleSummary(ch)}
                      >
                        Active hours: {scheduleSummary(ch)}
                      </p>
                    ) : null}
                  </div>
                  <button
                    onClick={() => void toggleChannelDeliveries(ch)}
                    className={secondaryBtnCls}
                  >
                    Deliveries
                  </button>
                  {isWriter &&
                  (ch.type === "pagerduty" ||
                    ch.type === "opsgenie" ||
                    ch.type === "sms" ||
                    ch.type === "webpush") ? (
                    <button
                      onClick={() => void testChannel(ch)}
                      disabled={testingChannelId === ch.id}
                      className={secondaryBtnCls}
                      title={
                        ch.type === "sms"
                          ? "Sends a real SMS to every recipient."
                          : ch.type === "webpush"
                            ? "Sends a real push to every subscription in this organization."
                            : "Fire a real test alert in PagerDuty / Opsgenie"
                      }
                    >
                      {testingChannelId === ch.id ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : null}
                      Test
                    </button>
                  ) : null}
                  {isWriter ? (
                    <>
                      <button
                        onClick={() => void toggleChannel(ch)}
                        className={`rounded-lg border px-2.5 py-1 text-[11px] font-medium transition ${
                          ch.is_active
                            ? "border-emerald-500/40 text-emerald-400"
                            : "border-zinc-700 text-zinc-500"
                        }`}
                      >
                        {ch.is_active ? "Active" : "Paused"}
                      </button>
                      <button
                        onClick={() => void removeChannel(ch)}
                        className="rounded-lg border border-zinc-800 p-1.5 text-zinc-600 transition hover:border-rose-500/40 hover:text-rose-400"
                        title="Delete channel"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </>
                  ) : null}
                  </div>
                  {expandedChannelId === ch.id ? (
                    <div className="border-t border-zinc-800 px-4 py-3">
                      {deliveriesLoadingId === ch.id ? (
                        <p className="text-sm text-zinc-500">
                          Loading deliveries…
                        </p>
                      ) : (channelDeliveries[ch.id]?.length ?? 0) === 0 ? (
                        <p className="text-sm text-zinc-500">
                          No notifications sent yet.
                        </p>
                      ) : (
                        <div className="overflow-x-auto">
                          <table className="w-full text-left text-sm">
                            <thead>
                              <tr className="border-b border-zinc-800 text-[11px] uppercase tracking-wider text-zinc-500">
                                <th className="px-3 py-2 font-medium">Event</th>
                                <th className="px-3 py-2 font-medium">Time</th>
                                <th className="px-3 py-2 font-medium">Attempt</th>
                                <th className="px-3 py-2 font-medium">Status</th>
                                <th className="px-3 py-2 font-medium">Next retry</th>
                                <th className="px-3 py-2 font-medium">Error</th>
                                <th className="px-3 py-2 font-medium">Action</th>
                              </tr>
                            </thead>
                            <tbody>
                              {(channelDeliveries[ch.id] ?? []).map((row) => (
                                <tr
                                  key={row.id}
                                  className="border-b border-zinc-800/60"
                                >
                                  <td className="px-3 py-2 font-mono text-xs text-zinc-300">
                                    {row.event_type}
                                  </td>
                                  <td className="px-3 py-2 text-xs text-zinc-500">
                                    {fmtDate(row.created_at)}
                                  </td>
                                  <td className="px-3 py-2 text-xs text-zinc-400">
                                    #{row.attempt}
                                  </td>
                                  <td className="px-3 py-2">
                                    <span
                                      className={`rounded-full px-2 py-0.5 text-[11px] ${notificationStatusCls(
                                        row.status
                                      )}`}
                                    >
                                      {notificationStatusLabel(row.status)}
                                    </span>
                                  </td>
                                  <td className="px-3 py-2 text-xs text-zinc-500">
                                    {row.next_attempt_at
                                      ? fmtDate(row.next_attempt_at)
                                      : "—"}
                                  </td>
                                  <td className="max-w-48 truncate px-3 py-2 text-xs text-zinc-500">
                                    {row.error_message ??
                                      (row.response_status
                                        ? `HTTP ${row.response_status}`
                                        : "—")}
                                  </td>
                                  <td className="px-3 py-2">
                                    {isWriter &&
                                    (row.status === "failed" ||
                                      row.status === "dead") ? (
                                      <button
                                        onClick={() =>
                                          void retryNotificationDelivery(
                                            ch.id,
                                            row
                                          )
                                        }
                                        disabled={
                                          retryingDeliveryId === row.id
                                        }
                                        className={secondaryBtnCls}
                                        title="Replay this notification as a fresh attempt"
                                      >
                                        {retryingDeliveryId === row.id ? (
                                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                                        ) : (
                                          <RotateCcw className="h-3.5 w-3.5" />
                                        )}
                                        Retry
                                      </button>
                                    ) : (
                                      <span className="text-xs text-zinc-600">
                                        —
                                      </span>
                                    )}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}
                    </div>
                  ) : null}
                </div>
              ))
            )}
          </div>
        </section>

        <section className="rounded-xl border border-zinc-800 bg-zinc-900 p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="flex items-center gap-2 text-sm font-semibold">
                <Bell className="h-4 w-4 text-zinc-500" />
                Browser push notifications
              </h2>
              <p className="mt-1 text-xs text-zinc-500">
                Receive incident alerts as browser push notifications on this
                device. Only browsers you enable here receive pushes.
              </p>
            </div>
            <button
              type="button"
              onClick={() => void togglePush()}
              disabled={pushBusy || pushSupportState !== "supported"}
              className={pushSubscriptions.length > 0 ? secondaryBtnCls : primaryBtnCls}
            >
              {pushBusy
                ? "Working…"
                : pushSubscriptions.length > 0
                  ? "Disable push"
                  : "Enable push"}
            </button>
          </div>
          {pushError ? (
            <p className="mt-3 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
              {pushError}
            </p>
          ) : null}
          {pushSupportState === "unsupported-browser" ? (
            <p className="mt-3 text-xs text-zinc-500">
              This browser does not support Web Push notifications. Try a
              current Chrome, Edge, Firefox, or Safari (macOS 16+ / iOS 16.4+)
              browser.
            </p>
          ) : null}
          {pushSupportState === "permission-denied" ? (
            <p className="mt-3 text-xs text-zinc-500">
              Notifications are blocked for this site in your browser settings.
              Re-enable notifications for PulseGrid there, then return here and
              enable push again — the browser will not ask again until you do.
            </p>
          ) : null}
          {pushSupportState === "supported" && pushSubscriptions.length > 0 ? (
            <ul className="mt-3 space-y-1 text-xs text-zinc-400">
              {pushSubscriptions.map((sub) => (
                <li key={sub.id}>
                  Subscribed via <span className="text-zinc-300">{sub.endpoint_host}</span>
                  {sub.last_used_at ? (
                    <>
                      {" "}· last used{" "}
                      {new Date(sub.last_used_at).toLocaleString()}
                    </>
                  ) : null}
                </li>
              ))}
            </ul>
          ) : null}
        </section>
        </>
      ) : null}

      {tab === "audit" ? (
        <section className="rounded-xl border border-zinc-800 bg-zinc-900 p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="flex items-center gap-2 text-sm font-semibold">
                <History className="h-4 w-4 text-zinc-500" />
                Audit Log
              </h2>
              <p className="mt-1 text-xs text-zinc-500">
                Who changed what, when — monitors, keys, channels, team and org
                settings.
              </p>
            </div>
            <select
              value={auditAction}
              onChange={(e) => {
                setAuditAction(e.target.value);
              }}
              className="rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-1.5 text-sm text-zinc-300 focus:border-zinc-600 focus:outline-none"
              aria-label="Filter by action"
            >
              <option value="">All actions</option>
              {AUDIT_ACTIONS.map((a) => (
                <option key={a} value={a}>
                  {a}
                </option>
              ))}
            </select>
          </div>

          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-zinc-800 text-[11px] uppercase tracking-wide text-zinc-600">
                  <th className="py-2 pr-3 font-medium">Action</th>
                  <th className="py-2 pr-3 font-medium">Resource</th>
                  <th className="py-2 pr-3 font-medium">Actor</th>
                  <th className="py-2 pr-3 font-medium">IP</th>
                  <th className="py-2 font-medium">When</th>
                </tr>
              </thead>
              <tbody>
                {auditLoading ? (
                  <tr>
                    <td colSpan={5} className="py-8 text-center text-zinc-600">
                      <Loader2 className="mx-auto h-4 w-4 animate-spin" />
                    </td>
                  </tr>
                ) : auditLogs.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="py-8 text-center text-zinc-600">
                      No audit entries yet.
                    </td>
                  </tr>
                ) : (
                  auditLogs.map((log) => (
                    <tr
                      key={log.id}
                      className="border-b border-zinc-800/60 last:border-0"
                    >
                      <td className="py-2.5 pr-3">
                        <span
                          className="rounded bg-zinc-800 px-1.5 py-0.5 font-mono text-[11px] text-zinc-300"
                          title={
                            log.metadata
                              ? JSON.stringify(log.metadata)
                              : undefined
                          }
                        >
                          {log.action}
                        </span>
                      </td>
                      <td className="py-2.5 pr-3 text-zinc-400">
                        {log.resource_type}
                        {log.resource_id ? ` #${log.resource_id}` : ""}
                      </td>
                      <td className="py-2.5 pr-3 text-zinc-400">
                        {log.actor_user_id
                          ? actorEmails.get(log.actor_user_id) ??
                            `user ${log.actor_user_id}`
                          : "system"}
                      </td>
                      <td className="py-2.5 pr-3 text-zinc-500">
                        {log.ip_address || "—"}
                      </td>
                      <td className="py-2.5 text-zinc-500">
                        {fmtDate(log.created_at)}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          <div className="mt-4 flex items-center justify-between">
            <p className="text-xs text-zinc-600">
              {auditTotal} {auditTotal === 1 ? "entry" : "entries"}
            </p>
            <div className="flex gap-2">
              <button
                disabled={auditLoading || auditOffset === 0}
                onClick={() =>
                  void loadAuditLogs(
                    Math.max(0, auditOffset - AUDIT_PAGE_SIZE),
                    auditAction
                  )
                }
                className={`${secondaryBtnCls} disabled:cursor-not-allowed disabled:opacity-50`}
              >
                Prev
              </button>
              <button
                disabled={
                  auditLoading || auditOffset + AUDIT_PAGE_SIZE >= auditTotal
                }
                onClick={() =>
                  void loadAuditLogs(auditOffset + AUDIT_PAGE_SIZE, auditAction)
                }
                className={`${secondaryBtnCls} disabled:cursor-not-allowed disabled:opacity-50`}
              >
                Next
              </button>
            </div>
          </div>
        </section>
      ) : null}

      {tab === "security" ? (
        <>
          <MfaSettings />
          <div className="mt-8">
            <OidcProvidersSettings isWriter={isWriter} />
          </div>
        </>
      ) : null}

      {tab === "billing" ? <BillingSettings /> : null}

      {tab === "ai" ? <AiSettingsSection isWriter={isWriter} /> : null}

      {/* Add webhook modal */}
      {showAddWebhook ? (
        <Modal title="Add Webhook" onClose={() => setShowAddWebhook(false)}>
          <form onSubmit={addWebhook} className="space-y-4">
            <div>
              <label className={labelCls} htmlFor="wh-url">
                Payload URL
              </label>
              <input
                id="wh-url"
                required
                type="url"
                value={webhookUrl}
                onChange={(e) => setWebhookUrl(e.target.value)}
                placeholder="https://hooks.example.com/pulsegrid"
                className={inputCls}
              />
            </div>
            <p className="text-xs text-zinc-500">
              Events: check.status_changed, incident.opened, incident.resolved.
              The signing secret is returned once on creation.
            </p>
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setShowAddWebhook(false)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button type="submit" disabled={webhookBusy} className={primaryBtnCls}>
                {webhookBusy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                Create webhook
              </button>
            </div>
          </form>
        </Modal>
      ) : null}

      {/* New API key modal */}
      {showAddKey ? (
        <Modal title="New API Key" onClose={() => setShowAddKey(false)}>
          <form onSubmit={createApiKey} className="space-y-4">
            <div>
              <label className={labelCls} htmlFor="key-name">
                Key name
              </label>
              <input
                id="key-name"
                required
                value={keyName}
                onChange={(e) => setKeyName(e.target.value)}
                placeholder="CI pipeline"
                className={inputCls}
              />
            </div>
            <p className="text-xs text-zinc-500">
              The raw key is shown exactly once. Only its SHA-256 hash is stored.
            </p>
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setShowAddKey(false)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button type="submit" disabled={creatingKey} className={primaryBtnCls}>
                {creatingKey ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : null}
                Generate key
              </button>
            </div>
          </form>
        </Modal>
      ) : null}

      {/* New alert channel modal */}
      {showAddChannel ? (
        <Modal
          title="Add Alert Channel"
          onClose={() => setShowAddChannel(false)}
        >
          <form onSubmit={createChannel} className="space-y-4">
            <div>
              <label className={labelCls}>Type</label>
              <div className="mt-1 grid grid-cols-3 gap-2 sm:grid-cols-5">
                {(
                  [
                    { id: "slack", label: "Slack", Icon: MessageSquare },
                    { id: "email", label: "Email", Icon: Mail },
                    { id: "telegram", label: "Telegram", Icon: Send },
                    { id: "discord", label: "Discord", Icon: Hash },
                    { id: "teams", label: "Teams", Icon: Users },
                    { id: "pagerduty", label: "PagerDuty", Icon: Bell },
                    { id: "opsgenie", label: "Opsgenie", Icon: Bell },
                    { id: "sms", label: "SMS", Icon: MessageSquare },
                    { id: "webpush", label: "Web Push", Icon: Bell },
                  ] as const
                ).map(({ id, label, Icon }) => (
                  <button
                    key={id}
                    type="button"
                    onClick={() => setChannelType(id)}
                    className={`flex items-center justify-center gap-2 rounded-lg border px-3 py-2 text-sm font-medium transition ${
                      channelType === id
                        ? "border-emerald-500/50 bg-emerald-500/10 text-emerald-400"
                        : "border-zinc-800 text-zinc-400 hover:border-zinc-700"
                    }`}
                  >
                    <Icon className="h-4 w-4" />
                    {label}
                  </button>
                ))}
              </div>
            </div>

            {channelType === "slack" ||
            channelType === "discord" ||
            channelType === "teams" ? (
              <div>
                <label className={labelCls} htmlFor="ch-webhook">
                  Incoming webhook URL
                </label>
                <input
                  id="ch-webhook"
                  required
                  type="url"
                  value={channelWebhookUrl}
                  onChange={(e) => setChannelWebhookUrl(e.target.value)}
                  placeholder={
                    channelType === "slack"
                      ? "https://hooks.slack.com/services/…"
                      : channelType === "discord"
                        ? "https://discord.com/api/webhooks/…"
                        : "https://…webhook.office.com/…"
                  }
                  className={inputCls}
                />
              </div>
            ) : channelType === "telegram" ? (
              <div className="space-y-4">
                <div>
                  <label className={labelCls} htmlFor="ch-bot-token">
                    Bot token
                  </label>
                  <input
                    id="ch-bot-token"
                    required
                    type="password"
                    autoComplete="off"
                    value={channelBotToken}
                    onChange={(e) => setChannelBotToken(e.target.value)}
                    placeholder="123456789:AA…"
                    className={inputCls}
                  />
                </div>
                <div>
                  <label className={labelCls} htmlFor="ch-chat-id">
                    Chat ID
                  </label>
                  <input
                    id="ch-chat-id"
                    required
                    value={channelChatId}
                    onChange={(e) => setChannelChatId(e.target.value)}
                    placeholder="-1001234567890 or @channelname"
                    className={inputCls}
                  />
                </div>
              </div>
            ) : channelType === "pagerduty" ? (
              <div className="space-y-4">
                <div>
                  <label className={labelCls} htmlFor="ch-routing-key">
                    Routing key (Events API v2)
                  </label>
                  <input
                    id="ch-routing-key"
                    required
                    type="password"
                    autoComplete="off"
                    value={channelRoutingKey}
                    onChange={(e) => setChannelRoutingKey(e.target.value)}
                    placeholder="PagerDuty Events API routing key"
                    className={inputCls}
                  />
                  <p className="mt-1 text-[11px] text-zinc-600">
                    Stored encrypted, never shown again.
                  </p>
                </div>
                <div>
                  <label className={labelCls} htmlFor="ch-source">
                    Source (optional)
                  </label>
                  <input
                    id="ch-source"
                    value={channelSource}
                    onChange={(e) => setChannelSource(e.target.value)}
                    placeholder="PulseGrid"
                    className={inputCls}
                  />
                </div>
                <div>
                  <label className={labelCls} htmlFor="ch-service-id">
                    Service ID (optional)
                  </label>
                  <input
                    id="ch-service-id"
                    value={channelServiceId}
                    onChange={(e) => setChannelServiceId(e.target.value)}
                    placeholder="PagerDuty service UUID"
                    className={inputCls}
                  />
                </div>
                <p className="text-[11px] text-zinc-600">
                  Testing this channel fires a real PagerDuty incident.
                </p>
              </div>
            ) : channelType === "opsgenie" ? (
              <div className="space-y-4">
                <div>
                  <label className={labelCls} htmlFor="ch-api-key">
                    API key
                  </label>
                  <input
                    id="ch-api-key"
                    required
                    type="password"
                    autoComplete="off"
                    value={channelApiKey}
                    onChange={(e) => setChannelApiKey(e.target.value)}
                    placeholder="Opsgenie API key"
                    className={inputCls}
                  />
                  <p className="mt-1 text-[11px] text-zinc-600">
                    Stored encrypted, never shown again.
                  </p>
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className={labelCls} htmlFor="ch-region">
                      Region
                    </label>
                    <select
                      id="ch-region"
                      value={channelRegion}
                      onChange={(e) =>
                        setChannelRegion(e.target.value as "us" | "eu")
                      }
                      className={inputCls}
                    >
                      <option value="us">US (api.opsgenie.com)</option>
                      <option value="eu">EU (api.eu.opsgenie.com)</option>
                    </select>
                  </div>
                  <div>
                    <label className={labelCls} htmlFor="ch-priority">
                      Priority
                    </label>
                    <select
                      id="ch-priority"
                      value={channelPriority}
                      onChange={(e) => setChannelPriority(e.target.value)}
                      className={inputCls}
                    >
                      {["P1", "P2", "P3", "P4", "P5"].map((p) => (
                        <option key={p} value={p}>
                          {p}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
                <div>
                  <label className={labelCls} htmlFor="ch-team-id">
                    Team ID (optional)
                  </label>
                  <input
                    id="ch-team-id"
                    value={channelTeamId}
                    onChange={(e) => setChannelTeamId(e.target.value)}
                    placeholder="Opsgenie team ID"
                    className={inputCls}
                  />
                </div>
                <p className="text-[11px] text-zinc-600">
                  Testing this channel fires a real Opsgenie alert.
                </p>
              </div>
            ) : channelType === "sms" ? (
              <div className="space-y-4">
                <div>
                  <label className={labelCls} htmlFor="ch-account-sid">
                    Account SID (Twilio-compatible)
                  </label>
                  <input
                    id="ch-account-sid"
                    required
                    value={channelAccountSid}
                    onChange={(e) => setChannelAccountSid(e.target.value)}
                    placeholder="AC…"
                    className={inputCls}
                  />
                  <p className="mt-1 text-[11px] text-zinc-600">
                    Stored encrypted, never shown again.
                  </p>
                </div>
                <div>
                  <label className={labelCls} htmlFor="ch-auth-token">
                    Auth token
                  </label>
                  <input
                    id="ch-auth-token"
                    required
                    type="password"
                    autoComplete="off"
                    value={channelAuthToken}
                    onChange={(e) => setChannelAuthToken(e.target.value)}
                    placeholder="Twilio auth token"
                    className={inputCls}
                  />
                  <p className="mt-1 text-[11px] text-zinc-600">
                    Stored encrypted, never shown again.
                  </p>
                </div>
                <div>
                  <label className={labelCls} htmlFor="ch-from-number">
                    From number (E.164)
                  </label>
                  <input
                    id="ch-from-number"
                    required
                    type="tel"
                    value={channelFromNumber}
                    onChange={(e) => setChannelFromNumber(e.target.value)}
                    placeholder="+15551234567"
                    className={inputCls}
                  />
                </div>
                <div>
                  <label className={labelCls} htmlFor="ch-recipients">
                    Recipients (one E.164 number per line)
                  </label>
                  <textarea
                    id="ch-recipients"
                    required
                    rows={3}
                    value={channelRecipients}
                    onChange={(e) => setChannelRecipients(e.target.value)}
                    placeholder="+15551234567&#10;+442071234567"
                    className={inputCls}
                  />
                </div>
                <div>
                  <label className={labelCls} htmlFor="ch-body-template">
                    Message template (optional)
                  </label>
                  <input
                    id="ch-body-template"
                    value={channelBodyTemplate}
                    onChange={(e) => setChannelBodyTemplate(e.target.value)}
                    placeholder="{monitor_name} is {severity}: {text}"
                    className={inputCls}
                  />
                  <p className="mt-1 text-[11px] text-zinc-600">
                    Placeholders: {"{text}"}, {"{severity}"}, {"{monitor_name}"}.
                    Default: {"{monitor_name} is {severity}: {text}"}.
                  </p>
                </div>
                <label className="flex items-start gap-2 text-sm text-zinc-300">
                  <input
                    required
                    type="checkbox"
                    checked={channelSmsConsent}
                    onChange={(e) => setChannelSmsConsent(e.target.checked)}
                    className="mt-0.5"
                  />
                  Every recipient has consented to incident SMS alerts.
                </label>
                <p className="text-[11px] text-zinc-600">
                  Testing this channel sends a real SMS to every recipient.
                </p>
              </div>
            ) : channelType === "webpush" ? (
              <div className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-4">
                <p className="text-sm text-zinc-300">
                  Sends to members who have enabled browser push. No credentials
                  to configure — enable push from the Browser push notifications
                  card below, then use Test to send a real push.
                </p>
              </div>
            ) : (
              <div>
                <label className={labelCls} htmlFor="ch-emails">
                  Recipient emails (comma-separated)
                </label>
                <input
                  id="ch-emails"
                  required
                  value={channelEmails}
                  onChange={(e) => setChannelEmails(e.target.value)}
                  placeholder="oncall@company.com, sahs@company.com"
                  className={inputCls}
                />
              </div>
            )}

            {/* V15.3: optional active-hours schedule (empty = always) */}
            <div>
              <div className="flex items-center justify-between">
                <span className={labelCls}>Active hours (optional)</span>
                <button
                  type="button"
                  onClick={() =>
                    setChannelWindows((prev) => [
                      ...prev,
                      {
                        days: [0, 1, 2, 3, 4],
                        start: "09:00",
                        end: "17:00",
                        timezone: "UTC",
                      },
                    ])
                  }
                  className="inline-flex items-center gap-1 text-xs text-zinc-400 transition hover:text-zinc-200"
                >
                  <Plus className="h-3.5 w-3.5" /> Add window
                </button>
              </div>
              <datalist id="ch-timezones">
                {[
                  "UTC",
                  "Europe/London",
                  "Europe/Berlin",
                  "America/New_York",
                  "America/Chicago",
                  "America/Los_Angeles",
                  "Asia/Tokyo",
                  "Australia/Sydney",
                ].map((tz) => (
                  <option key={tz} value={tz} />
                ))}
              </datalist>
              {channelWindows.length === 0 ? (
                <p className="mt-1 text-[11px] text-zinc-600">
                  No schedule — this channel receives alerts at any time.
                </p>
              ) : null}
              <div className="mt-2 space-y-2">
                {channelWindows.map((w, i) => (
                  <div
                    key={i}
                    className="space-y-3 rounded-lg border border-zinc-800 bg-zinc-900/40 p-3"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-medium text-zinc-400">
                        Window {i + 1}
                      </span>
                      <button
                        type="button"
                        onClick={() =>
                          setChannelWindows((prev) =>
                            prev.filter((_, j) => j !== i)
                          )
                        }
                        className="rounded p-1 text-zinc-500 transition hover:text-rose-400"
                        title="Remove window"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {WEEKDAY_LABELS.map((label, day) => {
                        const active = w.days.includes(day);
                        return (
                          <button
                            key={label}
                            type="button"
                            onClick={() => toggleChannelWindowDay(i, day)}
                            className={`rounded-lg border px-2 py-1 text-[11px] font-medium transition ${
                              active
                                ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                                : "border-zinc-800 bg-zinc-900 text-zinc-500 hover:text-zinc-300"
                            }`}
                          >
                            {label}
                          </button>
                        );
                      })}
                    </div>
                    <div className="grid gap-3 sm:grid-cols-3">
                      <div>
                        <label className={labelCls} htmlFor={`ch-win-start-${i}`}>
                          Start
                        </label>
                        <input
                          id={`ch-win-start-${i}`}
                          required
                          type="time"
                          value={w.start}
                          onChange={(e) =>
                            updateChannelWindow(i, { start: e.target.value })
                          }
                          className={inputCls}
                        />
                      </div>
                      <div>
                        <label className={labelCls} htmlFor={`ch-win-end-${i}`}>
                          End
                        </label>
                        <input
                          id={`ch-win-end-${i}`}
                          required
                          type="time"
                          value={w.end}
                          onChange={(e) =>
                            updateChannelWindow(i, { end: e.target.value })
                          }
                          title="End at or before start means the window crosses midnight."
                          className={inputCls}
                        />
                      </div>
                      <div>
                        <label className={labelCls} htmlFor={`ch-win-tz-${i}`}>
                          Timezone
                        </label>
                        <input
                          id={`ch-win-tz-${i}`}
                          required
                          list="ch-timezones"
                          value={w.timezone}
                          onChange={(e) =>
                            updateChannelWindow(i, {
                              timezone: e.target.value,
                            })
                          }
                          placeholder="Europe/Berlin"
                          className={inputCls}
                        />
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <p className="text-xs text-zinc-500">
              <Bell className="mr-1 inline h-3 w-3" />
              Sent when an incident is opened or resolved. Email delivery falls
              back to server logs until SMTP is configured.
            </p>
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setShowAddChannel(false)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={creatingChannel}
                className={primaryBtnCls}
              >
                {creatingChannel ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : null}
                Create channel
              </button>
            </div>
          </form>
        </Modal>
      ) : null}
    </div>
  );
}
// AI platform core (M1): per-org AI settings + BYOK + metering rollup.
// The BYOK key is held only in transient component state — never stored
// in localStorage/sessionStorage and never rendered back after saving.
function AiSettingsSection({ isWriter }: { isWriter: boolean }) {
  const [settings, setSettings] = useState<AiSettings | null>(null);
  const [usage, setUsage] = useState<AiUsageSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [byokKey, setByokKey] = useState("");
  const [byokPending, setByokPending] = useState(false);
  const [byokNotice, setByokNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [resp, usageResp] = await Promise.all([
        api.getAiSettings(),
        api.getAiUsageSummary(),
      ]);
      setSettings(resp);
      setUsage(usageResp);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const save = async (e: FormEvent) => {
    e.preventDefault();
    if (!settings) return;
    setSaving(true);
    setSaveError(null);
    try {
      const updated = await api.patchAiSettings({
        enabled: settings.enabled,
        ai_first_ui: settings.ai_first_ui,
        model: settings.model,
        base_url: settings.base_url ?? "",
        autonomy: settings.autonomy,
      });
      setSettings(updated);
    } catch (err) {
      setSaveError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  const setByok = async (e: FormEvent) => {
    e.preventDefault();
    if (!byokKey.trim()) return;
    setByokPending(true);
    setByokNotice(null);
    try {
      await api.setAiByokKey(byokKey.trim());
      setByokKey("");
      setByokNotice(
        "BYOK key stored. It is kept only as a hash and will never be displayed again."
      );
      await load();
    } catch (err) {
      setByokNotice(null);
      setError(errorMessage(err));
    } finally {
      setByokPending(false);
    }
  };

  const clearByok = async () => {
    setByokPending(true);
    try {
      await api.clearAiByokKey();
      setByokNotice("BYOK key removed. The platform key will be used instead.");
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setByokPending(false);
    }
  };

  if (loading) {
    return <p className="text-sm text-zinc-400">Loading AI settings…</p>;
  }
  if (error) {
    return (
      <div>
        <p className="rounded-lg border border-red-800 bg-red-950 px-3 py-2 text-sm text-red-300">
          {error}
        </p>
        <button type="button" onClick={() => void load()} className={`${secondaryBtnCls} mt-3`}>
          Retry
        </button>
      </div>
    );
  }
  if (!settings) return null;

  const update = <K extends keyof AiSettings>(key: K, value: AiSettings[K]) =>
    setSettings((prev) => (prev ? { ...prev, [key]: value } : prev));

  return (
    <div className="space-y-6">
      <section className="rounded-xl border border-zinc-800 bg-zinc-900 p-5">
        <h2 className="text-sm font-semibold">AI settings</h2>
        <p className="mt-1 text-xs text-zinc-500">
          Configure LLM-assisted incident triage for this organization. When
          no LLM key is configured, triage uses the deterministic heuristic
          engine and monitoring is unaffected. {settings.configured
            ? "An LLM credential is configured."
            : "No LLM credential is configured yet."}
        </p>
        <form onSubmit={save} className="mt-4 space-y-4">
          <label className="flex items-center gap-2 text-sm text-zinc-200">
            <input
              type="checkbox"
              checked={settings.enabled}
              disabled={!isWriter}
              onChange={(e) => update("enabled", e.target.checked)}
            />
            Enable AI-assisted triage
          </label>
          <label className="flex items-center gap-2 text-sm text-zinc-200">
            <input
              type="checkbox"
              checked={settings.ai_first_ui}
              disabled={!isWriter}
              onChange={(e) => update("ai_first_ui", e.target.checked)}
            />
            AI-first dashboard layout
            {!settings.ai_first_ui_global
              ? " (globally disabled by the operator)"
              : ""}
          </label>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="ai-model" className="block text-xs font-medium text-zinc-400">
                Model
              </label>
              <input
                id="ai-model"
                type="text"
                value={settings.model}
                disabled={!isWriter}
                onChange={(e) => update("model", e.target.value)}
                placeholder="gpt-4o-mini"
                className="mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 disabled:cursor-not-allowed disabled:opacity-60"
              />
            </div>
            <div>
              <label htmlFor="ai-base-url" className="block text-xs font-medium text-zinc-400">
                Base URL (optional override)
              </label>
              <input
                id="ai-base-url"
                type="url"
                value={settings.base_url ?? ""}
                disabled={!isWriter}
                onChange={(e) => update("base_url", e.target.value || null)}
                placeholder="https://api.openai.com/v1"
                className="mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 disabled:cursor-not-allowed disabled:opacity-60"
              />
            </div>
          </div>
          <div>
            <label htmlFor="ai-autonomy" className="block text-xs font-medium text-zinc-400">
              Autonomy
            </label>
            <select
              id="ai-autonomy"
              value={settings.autonomy}
              disabled={!isWriter}
              onChange={(e) =>
                update("autonomy", e.target.value as AiSettings["autonomy"])
              }
              className="mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 disabled:cursor-not-allowed disabled:opacity-60"
            >
              <option value="low_risk_auto">Low-risk auto — safe actions run automatically</option>
              <option value="always_approve">Always approve — every action needs a human</option>
            </select>
          </div>
          {saveError ? (
            <p className="rounded-lg border border-red-800 bg-red-950 px-3 py-2 text-sm text-red-300">
              {saveError}
            </p>
          ) : null}
          {isWriter ? (
            <button type="submit" disabled={saving} className={primaryBtnCls}>
              {saving ? "Saving…" : "Save AI settings"}
            </button>
          ) : (
            <p className="text-xs text-zinc-500">
              Members can view AI settings but only owners and admins can change them.
            </p>
          )}
        </form>
      </section>

      <section className="rounded-xl border border-zinc-800 bg-zinc-900 p-5">
        <h2 className="text-sm font-semibold">Bring your own key (BYOK)</h2>
        <p className="mt-1 text-xs text-zinc-500">
          {settings.platform_configured
            ? "A platform LLM key is configured as the default."
            : "No platform LLM key is configured. A BYOK key is recorded for this org, but triage dispatch currently uses the platform key only."}{" "}
          Your key is stored only as a hash and will never be displayed again
          after you save it.
        </p>
        <p className="mt-3 text-sm text-zinc-300">
          Status: {settings.has_byok_key ? "BYOK key set" : "No BYOK key set"}
        </p>
        {byokNotice ? (
          <p className="mt-3 rounded-lg border border-emerald-800 bg-emerald-950 px-3 py-2 text-sm text-emerald-300">
            {byokNotice}
          </p>
        ) : null}
        {isWriter ? (
          settings.has_byok_key ? (
            <button
              type="button"
              onClick={() => void clearByok()}
              disabled={byokPending}
              className={`${secondaryBtnCls} mt-4`}
            >
              {byokPending ? "Removing…" : "Remove BYOK key"}
            </button>
          ) : (
            <form onSubmit={setByok} className="mt-4 space-y-3">
              <div>
                <label htmlFor="ai-byok-key" className="block text-xs font-medium text-zinc-400">
                  API key
                </label>
                <input
                  id="ai-byok-key"
                  type="password"
                  autoComplete="new-password"
                  value={byokKey}
                  onChange={(e) => setByokKey(e.target.value)}
                  placeholder="sk-…"
                  className="mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm text-zinc-100"
                />
              </div>
              <button type="submit" disabled={byokPending || !byokKey.trim()} className={primaryBtnCls}>
                {byokPending ? "Saving…" : "Save BYOK key"}
              </button>
            </form>
          )
        ) : null}
      </section>

      <section className="rounded-xl border border-zinc-800 bg-zinc-900 p-5">
        <h2 className="text-sm font-semibold">AI usage</h2>
        {usage ? (
          <dl className="mt-3 grid gap-4 sm:grid-cols-2 lg:grid-cols-4 text-sm">
            <div>
              <dt className="text-xs font-medium text-zinc-400">Total runs</dt>
              <dd className="mt-1 text-zinc-100">{usage.total_runs}</dd>
            </div>
            <div>
              <dt className="text-xs font-medium text-zinc-400">Tokens</dt>
              <dd className="mt-1 text-zinc-100">
                {usage.total_tokens} ({usage.total_prompt_tokens} prompt /{" "}
                {usage.total_completion_tokens} completion)
              </dd>
            </div>
            <div>
              <dt className="text-xs font-medium text-zinc-400">Estimated cost</dt>
              <dd className="mt-1 text-zinc-100">
                {usage.total_cost_estimate == null
                  ? "—"
                  : `$${usage.total_cost_estimate.toFixed(4)}`}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-medium text-zinc-400">Fallback runs</dt>
              <dd className="mt-1 text-zinc-100">{usage.fallback_runs}</dd>
            </div>
          </dl>
        ) : (
          <p className="mt-3 text-sm text-zinc-400">No AI usage yet.</p>
        )}
      </section>
    </div>
  );
}
