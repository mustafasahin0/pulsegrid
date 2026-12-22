"use client";

import { useCallback, useEffect, useState } from "react";
import { Download, X } from "lucide-react";

import {
  captureInstallPrompt,
  dismissInstallPrompt,
  getDeferredInstallPrompt,
  isInstallDismissed,
  promptInstall,
  type BeforeInstallPromptEvent,
} from "@/lib/install-prompt";

/**
 * Dismissible "install PulseGrid" banner. Rendered only inside the
 * authenticated dashboard layout: public status pages and shared
 * views never offer installation.
 *
 * The browser's `beforeinstallprompt` is captured and deferred;
 * the banner appears at most once per session, disappears when the
 * app is installed, and "Not now" dismisses it for the session.
 * Browsers that never fire the event (notably iOS Safari) simply
 * never render it.
 */
export function InstallPrompt() {
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const onBeforeInstallPrompt = (event: Event) => {
      event.preventDefault();
      captureInstallPrompt(event as BeforeInstallPromptEvent);
      if (!isInstallDismissed()) {
        setVisible(true);
      }
    };
    const onAppInstalled = () => {
      setVisible(false);
    };
    window.addEventListener("beforeinstallprompt", onBeforeInstallPrompt);
    window.addEventListener("appinstalled", onAppInstalled);
    if (getDeferredInstallPrompt() && !isInstallDismissed()) {
      setVisible(true);
    }
    return () => {
      window.removeEventListener("beforeinstallprompt", onBeforeInstallPrompt);
      window.removeEventListener("appinstalled", onAppInstalled);
    };
  }, []);

  const install = useCallback(async () => {
    const accepted = await promptInstall();
    setVisible(false);
    if (accepted) {
      // `appinstalled` will also fire; hide immediately either way.
      dismissInstallPrompt();
    }
  }, []);

  const dismiss = useCallback(() => {
    dismissInstallPrompt();
    setVisible(false);
  }, []);

  if (!visible) return null;

  return (
    <div
      role="dialog"
      aria-label="Install PulseGrid"
      className="mb-6 flex flex-wrap items-center gap-3 rounded-lg border border-zinc-800 bg-zinc-900/70 px-4 py-3"
    >
      <Download className="h-4 w-4 shrink-0 text-emerald-400" />
      <p className="flex-1 text-sm text-zinc-200">
        Install PulseGrid for faster access and push notifications when
        you&apos;re away from the browser.
      </p>
      <button
        type="button"
        onClick={install}
        className="rounded-md bg-emerald-500 px-3 py-1.5 text-sm font-medium text-emerald-950 hover:bg-emerald-400 focus:outline-none focus:ring-1 focus:ring-emerald-500"
      >
        Install PulseGrid
      </button>
      <button
        type="button"
        onClick={dismiss}
        className="flex items-center gap-1 rounded-md px-2 py-1.5 text-sm text-zinc-400 hover:bg-zinc-800 hover:text-zinc-200 focus:outline-none focus:ring-1 focus:ring-zinc-600"
      >
        Not now
        <X className="h-3.5 w-3.5" />
      </button>
    </div>
  );
}

export default InstallPrompt;
