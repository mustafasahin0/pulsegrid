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
  const registration = await navigator.serviceWorker.register("/sw.js");
  await navigator.serviceWorker.ready;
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
