/**
 * Deferred `beforeinstallprompt` handling for the dashboard install
 * banner.
 *
 * The browser fires `beforeinstallprompt` once per page load, before
 * any UI can react; the event must be captured (and `preventDefault`
 * called) to defer the browser's own prompt. A captured prompt is
 * single-use: `promptInstall()` consumes the holder, so the banner
 * can appear at most once per deferred event.
 *
 * Dismissal is non-secret UI state kept in `sessionStorage` only —
 * it resets when the tab session ends, so a later visit can offer
 * the install again.
 */

export const INSTALL_DISMISSED_KEY = "pulsegrid:pwa-install-dismissed";

export interface BeforeInstallPromptEvent extends Event {
  prompt(): Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

let deferredPrompt: BeforeInstallPromptEvent | null = null;

export function captureInstallPrompt(event: BeforeInstallPromptEvent): void {
  deferredPrompt = event;
}

export function getDeferredInstallPrompt(): BeforeInstallPromptEvent | null {
  return deferredPrompt;
}

/** Show the deferred native prompt and report acceptance. Consumes it. */
export async function promptInstall(): Promise<boolean> {
  if (!deferredPrompt) return false;
  const event = deferredPrompt;
  deferredPrompt = null;
  await event.prompt();
  const choice = await event.userChoice;
  return choice.outcome === "accepted";
}

export function dismissInstallPrompt(): void {
  try {
    sessionStorage.setItem(INSTALL_DISMISSED_KEY, "1");
  } catch {
    // Storage unavailable (private mode) — dismissal just won't persist.
  }
}

export function isInstallDismissed(): boolean {
  try {
    return sessionStorage.getItem(INSTALL_DISMISSED_KEY) === "1";
  } catch {
    return false;
  }
}
