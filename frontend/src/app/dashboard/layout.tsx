"use client";

import { useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  AlertTriangle,
  Award,
  BarChart3,
  BellOff,
  Bot,
  Boxes,
  CalendarClock,
  CircleDollarSign,
  ExternalLink,
  FileJson,
  FileText,
  Gauge,
  HeartPulse,
  Inbox,
  Layers,
  LayoutDashboard,
  LayoutGrid,
  ListChecks,
  ListTodo,
  Loader2,
  LogOut,
  Network,
  Newspaper,
  Plug,
  Radar,
  Repeat,
  Rocket,
  Route,
  Search,
  Server,
  Settings,
  ShieldCheck,
  Siren,
  Stethoscope,
  Target,
  UserCheck,
  Users,
  Webhook,
  Workflow,
  Wrench,
  Zap,
} from "lucide-react";

import { InstallPrompt } from "@/components/install-prompt";
import { useOrgEvents } from "@/hooks/useOrgEvents";
import { isAiFirstUiEnabled } from "@/lib/ai-first-ui";
import { api, clearTokens, isAuthenticated, setActiveOrgSlug } from "@/lib/api";
import { syncBrowserPushSubscription } from "@/lib/push-subscribe";
import { bootstrapSession } from "@/lib/session-bootstrap";
import type { MeResponse, UserOrgRead } from "@/lib/types";

const NAV = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/dashboard/incidents", label: "Incidents", icon: AlertTriangle },
  { href: "/dashboard/agent-triage", label: "AI Triage", icon: Bot },
  { href: "/dashboard/action-items", label: "Action Items", icon: ListTodo },
  { href: "/dashboard/recurring-incidents", label: "Recurring", icon: Repeat },
  { href: "/dashboard/sla", label: "SLA", icon: Gauge },
  { href: "/dashboard/scorecards", label: "Scorecards", icon: Award },
  { href: "/dashboard/runbooks", label: "Runbooks", icon: ListChecks },
  { href: "/dashboard/remediation", label: "Remediation", icon: Wrench },
  { href: "/dashboard/services", label: "Services", icon: Boxes },
  { href: "/dashboard/heartbeats", label: "Heartbeats", icon: HeartPulse },
  { href: "/dashboard/workflows", label: "Workflows", icon: Workflow },
  { href: "/dashboard/agents", label: "Probe Agents", icon: Server },
  { href: "/dashboard/slos", label: "SLOs", icon: Target },
  { href: "/dashboard/escalations", label: "Escalations", icon: Siren },
  { href: "/dashboard/webhooks", label: "Webhooks", icon: Webhook },
  { href: "/dashboard/deliveries", label: "Deliveries", icon: Inbox },
  { href: "/dashboard/oncall", label: "On-call", icon: UserCheck },
  { href: "/dashboard/team-health", label: "Team Health", icon: Stethoscope },
  { href: "/dashboard/maintenance", label: "Maintenance", icon: CalendarClock },
  { href: "/dashboard/silences", label: "Silences", icon: BellOff },
  { href: "/dashboard/groups", label: "Groups", icon: Layers },
  { href: "/dashboard/subscribers", label: "Subscribers", icon: Users },
  { href: "/dashboard/views", label: "Views", icon: LayoutGrid },
  { href: "/dashboard/reports", label: "Reports", icon: Newspaper },
  { href: "/dashboard/anomalies", label: "Anomalies", icon: Radar },
  { href: "/dashboard/dependencies", label: "Dependencies", icon: Network },
  { href: "/dashboard/integrations", label: "Integrations", icon: Plug },
  { href: "/dashboard/templates", label: "Templates", icon: FileText },
  { href: "/dashboard/deployments", label: "Deployments", icon: Rocket },
  { href: "/dashboard/certificates", label: "Certificates", icon: ShieldCheck },
  { href: "/dashboard/routing", label: "Routing", icon: Route },
  { href: "/dashboard/usage", label: "Usage", icon: BarChart3 },
  { href: "/dashboard/chaos", label: "Chaos Drills", icon: Zap },
  { href: "/dashboard/config", label: "Config as Code", icon: FileJson },
  { href: "/dashboard/impact", label: "Downtime Impact", icon: CircleDollarSign },
  { href: "/dashboard/search", label: "Search", icon: Search },
  { href: "/dashboard/settings", label: "Settings", icon: Settings },
];

export default function DashboardLayout({
  children,
}: {
  children: ReactNode;
}) {
  const router = useRouter();
  const pathname = usePathname();
  const [me, setMe] = useState<MeResponse | null>(null);
  const [orgs, setOrgs] = useState<UserOrgRead[]>([]);
  // R0 deprecation (M7): when the AI-first UI is on, hide retired
  // surfaces (incident templates) from nav. Non-fatal — a failed
  // settings fetch keeps the legacy nav.
  const [aiFirstUi, setAiFirstUi] = useState(false);
  // #200: a non-401 /auth/me failure is a retryable state, not a session
  // rejection. `meError` carries the message for the error shell; `attempt`
  // re-runs the bootstrap when the user hits "Try again".
  const [meError, setMeError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const { connected } = useOrgEvents();

  useEffect(() => {
    if (!isAuthenticated()) {
      router.replace("/login");
      return;
    }
    // reactStrictMode double-invokes effects in dev: ignore a stale run's
    // callbacks so a superseded bootstrap can't overwrite the retry's state.
    let active = true;
    // Org switcher data (#80): a failure here is non-fatal — the dashboard
    // still works on the default org, just without a switcher.
    api
      .listMyOrgs()
      .then((rows) => {
        if (active) setOrgs(rows);
      })
      .catch(() => {
        if (active) setOrgs([]);
      });
    api
      .getAiSettings()
      .then((settings) => {
        if (active) setAiFirstUi(isAiFirstUiEnabled(settings));
      })
      .catch(() => {
        if (active) setAiFirstUi(false);
      });
    // Any failure clears the previous error first, then classifies (#200):
    // only a 401 signs out; 5xx/network/403 failures keep the session and
    // render the retryable error shell below.
    setMeError(null);
    bootstrapSession(() => router.replace("/login")).then((result) => {
      if (!active) return;
      if (result.kind === "resolved") {
        setMe(result.me);
      } else if (result.kind === "failed") {
        setMeError(result.message);
      }
      // "signed-out": the redirect is in flight; the identity gate below
      // keeps the gated subtree closed until the browser leaves /dashboard.
    });
    return () => {
      active = false;
    };
  }, [router, attempt]);

  // The service worker posts this when the browser rotates push keys;
  // re-POST the fresh subscription while an authenticated tab is open.
  useEffect(() => {
    if (!("serviceWorker" in navigator)) return;
    const onMessage = (event: MessageEvent) => {
      if (
        event.data &&
        event.data.type === "pulsegrid:push-subscription-changed"
      ) {
        void syncBrowserPushSubscription();
      }
    };
    navigator.serviceWorker.addEventListener("message", onMessage);
    return () => {
      navigator.serviceWorker.removeEventListener("message", onMessage);
    };
  }, []);

  if (meError !== null) {
    return (
      <div className="flex min-h-screen items-center justify-center px-4">
        <div className="w-full max-w-md rounded-2xl border border-zinc-800 bg-zinc-900/60 p-8 text-center">
          <span className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-amber-500/15">
            <AlertTriangle className="h-6 w-6 text-amber-400" />
          </span>
          <h1 className="text-lg font-semibold text-zinc-100">
            Couldn&apos;t load your session
          </h1>
          <p className="mt-2 break-words text-sm text-zinc-400">{meError}</p>
          <p className="mt-4 text-sm text-zinc-500">
            Your session is still signed in — this looks like a temporary
            problem reaching the server. Try again, or sign out and back in if
            it keeps happening.
          </p>
          <div className="mt-6 flex items-center justify-center gap-3">
            <button
              onClick={() => setAttempt((a) => a + 1)}
              className="flex items-center gap-2 rounded-lg bg-emerald-500 px-4 py-2 text-sm font-medium text-zinc-950 transition hover:bg-emerald-400"
            >
              <Repeat className="h-4 w-4" />
              Try again
            </button>
            <button
              onClick={logout}
              className="flex items-center gap-2 rounded-lg border border-zinc-700 px-4 py-2 text-sm font-medium text-zinc-300 transition hover:bg-zinc-800 hover:text-zinc-100"
            >
              <LogOut className="h-4 w-4" />
              Sign out
            </button>
          </div>
        </div>
      </div>
    );
  }

  // Gated-subtree mount (#200): render the spinner until the identity has
  // actually resolved — never the moment a failed request settled. This
  // keeps every dashboard child closed while the 401 redirect is in flight
  // or while a retry is pending.
  if (me === null) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <Loader2 className="h-6 w-6 animate-spin text-emerald-400" />
      </div>
    );
  }

  function logout() {
    clearTokens();
    router.replace("/login");
  }

  function switchOrg(slug: string) {
    if (!slug || slug === me?.organization.slug) return;
    setActiveOrgSlug(slug);
    // Full reload: every page's data and the realtime stream are scoped to
    // the selected org, so an in-place refetch would leave stale cross-org
    // data behind.
    window.location.reload();
  }

  return (
    <div className="flex min-h-screen">
      {/* Sidebar */}
      <aside className="fixed inset-y-0 left-0 z-40 flex w-60 flex-col border-r border-zinc-800 bg-zinc-950">
        <div className="flex h-14 items-center gap-2 border-b border-zinc-800 px-4">
          <span className="flex h-7 w-7 items-center justify-center rounded-md bg-emerald-500/15 text-emerald-400">
            <Activity className="h-3.5 w-3.5" />
          </span>
          <span className="text-sm font-semibold tracking-tight">PulseGrid</span>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
          {NAV.filter(
            (item) => !(aiFirstUi && item.href === "/dashboard/templates"),
          ).map((item) => {
            const active =
              item.href === "/dashboard"
                ? pathname === "/dashboard"
                : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition ${
                  active
                    ? "bg-zinc-900 font-medium text-zinc-100"
                    : "text-zinc-400 hover:bg-zinc-900/60 hover:text-zinc-200"
                }`}
              >
                <item.icon className="h-4 w-4" />
                {item.label}
              </Link>
            );
          })}
          {me ? (
            <Link
              href={`/status/${me.organization.slug}`}
              target="_blank"
              className="flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-zinc-400 transition hover:bg-zinc-900/60 hover:text-zinc-200"
            >
              <ExternalLink className="h-4 w-4" />
              Public status page
            </Link>
          ) : null}
        </nav>

        {connected ? (
          <div
            className="mx-3 mb-2 flex items-center gap-1.5 px-3 text-[11px] font-medium text-emerald-400"
            title="Realtime event stream connected"
          >
            <span className="relative flex h-1.5 w-1.5">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-60" />
              <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-emerald-500" />
            </span>
            Live
          </div>
        ) : null}

        <div className="border-t border-zinc-800 p-3">
          {me ? (
            <div className="mb-2 rounded-lg bg-zinc-900/70 px-3 py-2">
              {orgs.length > 1 ? (
                // Issue #80: users with memberships in several orgs can
                // switch context; the selection rides as X-Org-Slug.
                <select
                  value={me.organization.slug}
                  onChange={(e) => switchOrg(e.target.value)}
                  aria-label="Switch organization"
                  title="Switch organization"
                  className="mb-1 w-full rounded-md border border-zinc-700 bg-zinc-800 px-2 py-1 text-xs font-medium text-zinc-200 focus:outline-none focus:ring-1 focus:ring-emerald-500"
                >
                  {orgs.map((row) => (
                    <option key={row.organization.id} value={row.organization.slug}>
                      {row.organization.name} ({row.role})
                    </option>
                  ))}
                </select>
              ) : (
                <p className="truncate text-xs font-medium text-zinc-200">
                  {me.organization.name}
                </p>
              )}
              <p className="truncate text-[11px] text-zinc-500">
                {me.user.email} ·{" "}
                <span className="capitalize">{me.role}</span> ·{" "}
                <span className="uppercase">{me.organization.plan}</span>
              </p>
            </div>
          ) : null}
          <button
            onClick={logout}
            className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-zinc-400 transition hover:bg-zinc-900/60 hover:text-zinc-200"
          >
            <LogOut className="h-4 w-4" />
            Sign out
          </button>
        </div>
      </aside>

      {/* Main */}
      <main className="ml-60 flex-1 px-8 py-8">
        <InstallPrompt />
        {children}
      </main>
    </div>
  );
}