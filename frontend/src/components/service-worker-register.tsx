"use client";

import { useEffect } from "react";

import { registerPulseGridServiceWorker } from "@/lib/register-service-worker";

/**
 * Registers the PWA service worker once on mount. Renders nothing —
 * mounted in the root layout so the worker covers every route,
 * including the public status pages (whose fetch traffic it only
 * passes through, never caches).
 */
export function ServiceWorkerRegister() {
  useEffect(() => {
    void registerPulseGridServiceWorker();
  }, []);
  return null;
}

export default ServiceWorkerRegister;
