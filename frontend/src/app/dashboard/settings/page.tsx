"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  ExternalLink,
  KeyRound,
  Loader2,
  Plus,
  Send,
  Trash2,
  Webhook,
} from "lucide-react";

import {
  Modal,
  inputCls,
  labelCls,
  primaryBtnCls,
  secondaryBtnCls,
} from "@/components/modal";
import { api, errorMessage } from "@/lib/api";
import type {
  MeResponse,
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

export default function SettingsPage() {
  const [me, setMe] = useState<MeResponse | null>(null);
  const [webhooks, setWebhooks] = useState<WebhookEndpoint[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Org form
  const [orgName, setOrgName] = useState("");
  const [savingOrg, setSavingOrg] = useState(false);

  // Webhook form
  const [showAddWebhook, setShowAddWebhook] = useState(false);
  const [webhookUrl, setWebhookUrl] = useState("");
  const [webhookBusy, setWebhookBusy] = useState(false);
  const [testResults, setTestResults] = useState<
    Record<number, WebhookTestResult>
  >({});
  const [testingId, setTestingId] = useState<number | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [meResp, hooks] = await Promise.all([api.me(), api.listWebhooks()]);
      setMe(meResp);
      setOrgName(meResp.organization.name);
      setWebhooks(hooks);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function saveOrg(e: React.FormEvent) {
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

  async function changePlan(plan: "free" | "pro" | "enterprise") {
    if (!me || me.organization.plan === plan) return;
    const quota = PLANS.find((p) => p.id === plan)!.quota;
    setError(null);
    try {
      const updated = await api.updateOrg({ plan, max_monitors: quota });
      setMe((prev) =>
        prev
          ? { ...prev, organization: { ...prev.organization, ...updated } }
          : prev
      );
      setNotice(`Plan changed to ${plan} (${quota} monitors).`);
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function addWebhook(e: React.FormEvent) {
    e.preventDefault();
    setWebhookBusy(true);
    setError(null);
    try {
      await api.createWebhook(webhookUrl);
      setShowAddWebhook(false);
      setWebhookUrl("");
      setWebhooks(await api.listWebhooks());
      setNotice("Webhook created. Store the secret securely — it is shown once at creation.");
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
          Organization, plan, and integrations.
        </p>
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

      {/* Plan */}
      <section className="rounded-xl border border-zinc-800 bg-zinc-900 p-5">
        <h2 className="text-sm font-semibold">Plan</h2>
        <p className="mt-1 text-xs text-zinc-500">
          Changing your plan updates your monitor quota.
        </p>
        <div className="mt-4 grid gap-3 sm:grid-cols-3">
          {PLANS.map((p) => {
            const active = me?.organization.plan === p.id;
            return (
              <button
                key={p.id}
                onClick={() => void changePlan(p.id)}
                className={`rounded-lg border p-4 text-left transition ${
                  active
                    ? "border-emerald-500/50 bg-emerald-500/5"
                    : "border-zinc-800 hover:border-zinc-700"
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
              </button>
            );
          })}
        </div>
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
    </div>
  );
}