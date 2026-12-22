/**
 * String-level contract guards for the PWA Phase 1 wiring: the
 * dashboard-only install prompt (sessionStorage dismissal, single-use
 * deferred prompt), the production-only service-worker registration,
 * the push-subscription re-sync (Settings load + service-worker
 * `pushsubscriptionchange` message), and the `?incident=` deep link on
 * the incidents page. These mirror the alert-channels-push guards —
 * no DOM/React harness exists in this repo; behavioural coverage of
 * sw.js itself lives in pwa-service-worker.test.mjs.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const frontendDir = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  ".."
);
const read = (...parts) =>
  fs.readFileSync(path.join(frontendDir, ...parts), "utf8");

const installPromptLib = read("src", "lib", "install-prompt.ts");
const installPromptComponent = read("src", "components", "install-prompt.tsx");
const registerLib = read("src", "lib", "register-service-worker.ts");
const registerComponent = read("src", "components", "service-worker-register.tsx");
const pushSubscribe = read("src", "lib", "push-subscribe.ts");
const rootLayout = read("src", "app", "layout.tsx");
const dashboardLayout = read("src", "app", "dashboard", "layout.tsx");
const settingsPage = read("src", "app", "dashboard", "settings", "page.tsx");
const incidentsPage = read("src", "app", "dashboard", "incidents", "page.tsx");

test("install prompt defers once, consumes on use, dismisses per session", () => {
  assert.match(installPromptLib, /INSTALL_DISMISSED_KEY = "pulsegrid:pwa-install-dismissed"/);
  assert.match(installPromptLib, /sessionStorage\.setItem\(INSTALL_DISMISSED_KEY/);
  assert.match(installPromptLib, /sessionStorage\.getItem\(INSTALL_DISMISSED_KEY\) === "1"/);
  // Single-consumption: promptInstall clears the holder before awaiting.
  assert.match(installPromptLib, /const event = deferredPrompt;\s*\n\s*deferredPrompt = null;/);
  assert.match(installPromptComponent, /"beforeinstallprompt"/);
  assert.match(installPromptComponent, /event\.preventDefault\(\)/);
  assert.match(installPromptComponent, /captureInstallPrompt\(/);
  assert.match(installPromptComponent, /isInstallDismissed\(\)/);
  assert.match(installPromptComponent, /dismissInstallPrompt\(\)/);
  assert.match(installPromptComponent, /"appinstalled"/);
  // Dismissal state is UI-only: no long-lived storage for prompts.
  assert.doesNotMatch(installPromptLib, /localStorage\s*\./);
});

test("install prompt mounts only in the dashboard layout", () => {
  assert.match(dashboardLayout, /<InstallPrompt\s*\/>/);
  assert.doesNotMatch(rootLayout, /InstallPrompt/);
  assert.match(registerComponent, /registerPulseGridServiceWorker\(\)/);
  assert.match(rootLayout, /<ServiceWorkerRegister\s*\/>/);
});

test("service worker registration is production-only and scoped to root", () => {
  assert.match(registerLib, /process\.env\.NODE_ENV !== "production"/);
  assert.match(registerLib, /navigator\.serviceWorker\.register\("\/sw\.js",\s*\{\s*scope: "\/"\s*\}\)/);
  assert.match(registerLib, /typeof window === "undefined"/);
});

test("push re-sync is gated, idempotent, and never touches localStorage", () => {
  assert.match(pushSubscribe, /export async function syncBrowserPushSubscription\(\)/);
  assert.match(
    pushSubscribe,
    /pushSupport\(\) !== "supported" \|\| Notification\.permission !== "granted"/,
  );
  // Host-only list reads cannot prove this browser is already stored,
  // so sync re-POSTs unconditionally via the endpoint upsert.
  assert.match(pushSubscribe, /getRegistration\("\/sw\.js"\)\)\s*\?\?\s*\n\s*\(await navigator\.serviceWorker\.ready\)/);
  assert.match(pushSubscribe, /pushManager\.getSubscription\(\)/);
  assert.match(pushSubscribe, /api\.createPushSubscription\(\{/);
  assert.doesNotMatch(pushSubscribe, /localStorage\s*\./);
  // Best-effort: failures are swallowed, never surfaced as errors.
  assert.match(pushSubscribe, /catch \{\s*\n\s*\/\/ Never surface a sync failure/);
  // enablePush reuses the shared registration helper.
  assert.match(pushSubscribe, /registerPulseGridServiceWorker\(\)/);
  assert.doesNotMatch(pushSubscribe, /serviceWorker\.register/);
});

test("settings load re-syncs the browser subscription fire-and-forget", () => {
  const loadPushSubscriptions = settingsPage.slice(
    settingsPage.indexOf("loadPushSubscriptions"),
  );
  assert.match(loadPushSubscriptions, /void syncBrowserPushSubscription\(\)/);
  assert.match(settingsPage, /syncBrowserPushSubscription,/);
});

test("pushsubscriptionchange message is handled exactly once in the dashboard", () => {
  assert.match(
    dashboardLayout,
    /event\.data\.type === "pulsegrid:push-subscription-changed"/,
  );
  assert.match(dashboardLayout, /void syncBrowserPushSubscription\(\);/);
  assert.match(dashboardLayout, /navigator\.serviceWorker\.addEventListener\("message"/);
  // Exactly one subscription-message handler: the layout is the only
  // dashboard shell, so a duplicate would double-sync.
  const matches = dashboardLayout.match(
    /event\.data\.type === "pulsegrid:push-subscription-changed"/g,
  );
  assert.equal(matches?.length, 1);
});

test("incidents page honours the ?incident= deep link", () => {
  assert.match(incidentsPage, /from "next\/navigation"/);
  assert.match(incidentsPage, /useSearchParams\(\)/);
  assert.match(incidentsPage, /searchParams\.get\("incident"\)/);
  assert.match(incidentsPage, /parseIncidentDeepLink\(/);
  // First load only, and only when the id exists in the fetched list.
  assert.match(incidentsPage, /if \(!deepLinkAppliedRef\.current\)/);
  assert.match(incidentsPage, /inc\.some\(\(i\) => i\.id === deepLinkId\)/);
  // useSearchParams requires a Suspense boundary in the App Router.
  assert.match(incidentsPage, /<Suspense/);
});
