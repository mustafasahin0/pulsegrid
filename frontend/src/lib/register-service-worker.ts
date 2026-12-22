/**
 * Shared service-worker registration for the PWA shell.
 *
 * Registers `/sw.js` at scope `/` in production builds only — dev /
 * HMR stays untouched and the unit-test surface stays pure. PWA
 * support is enhancement-only: registration failures are swallowed
 * so a worker problem can never block the app. Callers that need the
 * activation-ready worker still await
 * `navigator.serviceWorker.ready` themselves (as `enablePush` did
 * before this helper existed).
 */
export async function registerPulseGridServiceWorker(): Promise<
  ServiceWorkerRegistration | undefined
> {
  if (
    typeof window === "undefined" ||
    !("serviceWorker" in navigator) ||
    process.env.NODE_ENV !== "production"
  ) {
    return undefined;
  }
  try {
    return await navigator.serviceWorker.register("/sw.js", { scope: "/" });
  } catch {
    return undefined;
  }
}
