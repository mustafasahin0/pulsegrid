/**
 * Regression guard for the Web Push / VAPID alert channel.
 *
 * String-level contract checks (no DOM harness in this repo): the
 * TypeScript contract mirrors the backend schemas, the API client
 * exposes the push-subscription endpoints, the push-subscribe helper
 * registers the service worker and stores subscriptions, and the
 * settings page renders the Web Push channel type plus the browser
 * push notifications card. Fails on the pre-feature head and passes
 * once the feature lands.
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

const read = (rel) => fs.readFileSync(path.join(frontendDir, rel), "utf8");

const typesSrc = read(path.join("src", "lib", "types.ts"));
const apiSrc = read(path.join("src", "lib", "api.ts"));
const settingsSrc = read(
  path.join("src", "app", "dashboard", "settings", "page.tsx")
);
const pushSubscribeSrc = read(path.join("src", "lib", "push-subscribe.ts"));
const swSrc = read(path.join("public", "sw.js"));

test("types.ts mirrors webpush channel type and push subscription shapes", () => {
  assert.match(typesSrc, /"webpush"/);
  assert.match(typesSrc, /export interface VapidPublicKey/);
  assert.match(typesSrc, /export interface PushSubscription/);
  // Only the endpoint host is exposed — never the full URL, p256dh, or
  // the auth secret.
  assert.match(typesSrc, /endpoint_host: string/);
  assert.doesNotMatch(typesSrc, /interface PushSubscription[\s\S]*?p256dh/);
});

test("api.ts exposes the push-subscription endpoints", () => {
  assert.match(apiSrc, /getVapidPublicKey:\s*\(\)/);
  assert.match(apiSrc, /\/push-subscriptions\/vapid-public-key/);
  assert.match(apiSrc, /listPushSubscriptions:\s*\(\)/);
  assert.match(apiSrc, /createPushSubscription:\s*\(payload:/);
  assert.match(apiSrc, /deletePushSubscription:\s*\(id: number\)/);
  assert.match(apiSrc, /`\/push-subscriptions\/\$\{id\}`/);
});

test("push-subscribe registers the service worker and stores subscriptions", () => {
  // Registration goes through the shared production-only helper now
  // (also used by the global ServiceWorkerRegister component).
  assert.match(pushSubscribeSrc, /registerPulseGridServiceWorker\(\)/);
  assert.match(pushSubscribeSrc, /from "\.\/register-service-worker"/);
  assert.match(pushSubscribeSrc, /pushManager\.subscribe\(/);
  assert.match(pushSubscribeSrc, /api\.createPushSubscription\(/);
  assert.match(pushSubscribeSrc, /api\.getVapidPublicKey\(\)/);
  assert.match(pushSubscribeSrc, /permission-denied/);
  // Subscription keys never touch localStorage (the doc comment states
  // this; assert no actual storage access).
  assert.doesNotMatch(pushSubscribeSrc, /localStorage\s*\./);
});

test("service worker shows push notifications and focuses the target URL", () => {
  assert.match(swSrc, /self\.addEventListener\("push"/);
  assert.match(swSrc, /registration\.showNotification/);
  assert.match(swSrc, /notificationclick/);
});

test("settings page renders the webpush channel and push card", () => {
  assert.match(settingsSrc, /id: "webpush", label: "Web Push"/);
  assert.match(settingsSrc, /webpush: "Web Push"/);
  assert.match(settingsSrc, /channelType === "webpush"\s*\?\s*\{\}/);
  assert.match(settingsSrc, /Browser push notifications/);
  assert.match(settingsSrc, /from "\@\/lib\/push-subscribe"/);
  assert.match(settingsSrc, /togglePush/);
});
