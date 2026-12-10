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

import { useOrgEvents } from "@/hooks/useOrgEvents";
import {
  api,
  ApiError,
  clearTokens,
  errorMessage,
  getActiveOrgSlug,
  isAuthenticated,
  setActiveOrgSlug,
} from "@/lib/api";
import type { MeResponse, UserOrgRead } from "@/lib/types";

const NAV = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/dashboard/incidents", label: "Incidents", icon: AlertTriangle },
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
  const [ready, setReady] = useState(false);
  const { connected } = useOrgEvents();

  useEffect(() => {
    if (!isAuthenticated()) {
      router.replace("/login");
      return;
    }
    // Org switcher data (#80): a failure here is non-fatal — the dashboard
    // still works on the default org, just without a switcher.
    api
      .listMyOrgs()
      .then(setOrgs)
      .catch(() => setOrgs([]));
    api
      .me()
      .then(setMe)
      .catch(async (err: unknown) => {
        const status = err instanceof ApiError ? err.status : undefined;
        // A stale selected org (membership since revoked, #80) 403s every
        // request: clear it once and fall back to the default org instead
        // of locking the user out.
        if (status === 403 && getActiveOrgSlug()) {
          setActiveOrgSlug(null);
          try {
            setMe(await api.me());
            return;
          } catch {
            // Retry failed — fall through to the sign-out path below.
          }
        }
        // 401s already redirect via the API client; surface other errors.
        if (!(err instanceof Error) || !("status" in err) || (err as { status?: number }).status !== 401) {
          console.error(errorMessage(err));
        }
        clearTokens();
        router.replace("/login");
      })
      .finally(() => setReady(true));
  }, [router]);

  if (!ready) {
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
          {NAV.map((item) => {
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
      <main className="ml-60 flex-1 px-8 py-8">{children}</main>
    </div>
  );
}