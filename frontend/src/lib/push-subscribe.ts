/**
 * Browser push opt-in (Web Push / VAPID).
 *
 * Registers the service worker, fetches the server's VAPID public key,
 * subscribes this browser via `pushManager.subscribe`, and stores the
 * resulting subscription with the API. The subscription keys (p256dh /
 * auth) only ever travel to the server over the authenticated API —
 * they are never written to localStorage or logged.
 *
 * Permission handling: a `denied` permission is never re-prompted (the
 * browser would ignore it anyway); the caller shows instructions
 * instead. `default` only prompts when a user gesture calls
 * `enablePush()` (the settings-page button).
 */
import { api } from "./api";
import { registerPulseGridServiceWorker } from "./register-service-worker";

export type PushSupport =
  | "supported"
  | "unsupported-browser"
  | "permission-denied";

export function pushSupport(): PushSupport {
  if (
    typeof window === "undefined" ||
    !("serviceWorker" in navigator) ||
    !("PushManager" in window) ||
    !("Notification" in window)
  ) {
    return "unsupported-browser";
  }
  if (Notification.permission === "denied") {
    return "permission-denied";
  }
  return "supported";
}

function urlBase64ToUint8Array(base64String: string): Uint8Array {
  const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
  const rawData = window.atob(base64);
  const output = new Uint8Array(rawData.length);
  for (let i = 0; i < rawData.length; i += 1) {
    output[i] = rawData.charCodeAt(i);
  }
  return output;
}

function bufferToBase64Url(buffer: ArrayBuffer | null): string {
  if (!buffer) return "";
  const bytes = new Uint8Array(buffer);
  let binary = "";
  for (let i = 0; i < bytes.length; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  return window
    .btoa(binary)
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/, "");
}

/** Subscribe this browser to push alerts. Throws on any failure. */
export async function enablePush(): Promise<void> {
  const support = pushSupport();
  if (support !== "supported") {
    throw new Error(
      support === "permission-denied"
        ? "Notification permission is blocked in the browser. Re-enable it in your browser site settings, then try again."
        : "This browser does not support push notifications.",
    );
  }
  const { public_key } = await api.getVapidPublicKey();
  if (!public_key) {
    throw new Error(
      "Push notifications are not configured on this server yet.",
    );
  }
  const registration = await registerPulseGridServiceWorker();
  await navigator.serviceWorker.ready;
  if (!registration) {
    throw new Error("This browser does not support push notifications.");
  }
  const subscription = await registration.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: urlBase64ToUint8Array(public_key) as BufferSource,
  });
  await api.createPushSubscription({
    endpoint: subscription.endpoint,
    p256dh: bufferToBase64Url(subscription.getKey("p256dh")),
    auth: bufferToBase64Url(subscription.getKey("auth")),
  });
}

/**
 * Re-sync this browser's current push subscription with the server.
 *
 * Browsers rotate subscription keys (firing `pushsubscriptionchange`
 * on the service worker); until then the server still holds the old
 * `p256dh`/`auth` and deliveries fail until a 410/404 prunes them.
 * Re-POST the browser's current subscription — the existing endpoint
 * upsert refreshes the keys for a matching endpoint (or creates a
 * fresh row) with no new endpoint. Reads are host-only by design
 * (`PushSubscriptionRead` exposes no full endpoint), so there is no
 * client-side way to know whether this browser's endpoint is already
 * stored; re-POSTing unconditionally is the idempotent option and
 * costs one cheap upsert per Settings visit.
 *
 * Best-effort by design: returns silently unless push is supported
 * with permission granted, and swallows every failure (including a
 * 409 for a foreign-owned endpoint) — a sync hiccup must never
 * surface as a Settings error. Keys never leave the authenticated
 * API call below.
 */
export async function syncBrowserPushSubscription(): Promise<void> {
  if (pushSupport() !== "supported" || Notification.permission !== "granted") {
    return;
  }
  try {
    const registration =
      (await navigator.serviceWorker.getRegistration("/sw.js")) ??
      (await navigator.serviceWorker.ready);
    const subscription = await registration.pushManager.getSubscription();
    if (!subscription) return;
    await api.createPushSubscription({
      endpoint: subscription.endpoint,
      p256dh: bufferToBase64Url(subscription.getKey("p256dh")),
      auth: bufferToBase64Url(subscription.getKey("auth")),
    });
  } catch {
    // Never surface a sync failure; the next visit retries.
  }
}

/**
 * Unsubscribe this browser: cancel the browser subscription and delete
 * every server-side subscription owned by the current user. Deleting
 * all (not just the current browser's) keeps the settings status in
 * sync when the browser subscription was already gone.
 */
export async function disablePush(): Promise<void> {
  const registration = await navigator.serviceWorker
    .getRegistration("/sw.js")
    .catch(() => undefined);
  const subscription = await registration?.pushManager.getSubscription();
  await subscription?.unsubscribe().catch(() => undefined);
  const subscriptions = await api.listPushSubscriptions();
  for (const entry of subscriptions) {
    await api.deletePushSubscription(entry.id);
  }
}
