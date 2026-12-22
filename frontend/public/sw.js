/* PulseGrid service worker.
 *
 * Two jobs:
 *
 * 1. Push notifications (shipped behaviour, preserved): show a
 *    notification for each push payload { title, body, url, tag } and
 *    open the payload URL when clicked. Payload URLs are always
 *    re-validated as same-origin relative paths before use.
 *
 * 2. Offline shell: cache ONLY immutable, hashed static assets
 *    (/_next/static/*, /icons/*, the manifest) plus the precached
 *    /offline.html fallback. Navigations are network-first. Every
 *    other request — above all /api/*, the WebSocket, and any
 *    token-bearing path — is a pure passthrough: this worker never
 *    calls respondWith for them, never touches Cache Storage for
 *    them, and never logs request URLs (they can carry capability
 *    tokens). Authenticated data is never cached here.
 */
const CACHE_VERSION = "pulsegrid-pwa-v1";
const STATIC_CACHE = `${CACHE_VERSION}-static`;
const PRECACHE = [
  "/offline.html",
  "/manifest.webmanifest",
  "/icons/icon-192.png",
  "/icons/icon-512.png",
];
const OFFLINE_URL = "/offline.html";
const FALLBACK_URL = "/dashboard";
const ALLOWED_CACHES = new Set([STATIC_CACHE]);

function sanitizePushUrl(value) {
  // Accept only same-origin relative paths: a single leading slash,
  // no protocol-relative "//", no backslashes, no control characters.
  // Anything else (absolute URLs, javascript:, //evil…) falls back.
  if (typeof value !== "string" || !value) return FALLBACK_URL;
  if (value[0] !== "/" || value.startsWith("//")) return FALLBACK_URL;
  if (value.includes("\\")) return FALLBACK_URL;
  for (let i = 0; i < value.length; i += 1) {
    const code = value.charCodeAt(i);
    if (code < 0x20 || code === 0x7f) return FALLBACK_URL;
  }
  try {
    const parsed = new URL(value, self.registration.scope);
    if (parsed.origin !== new URL(self.registration.scope).origin) {
      return FALLBACK_URL;
    }
  } catch {
    return FALLBACK_URL;
  }
  return value;
}

function isImmutableStatic(pathname) {
  return (
    pathname.startsWith("/_next/static/") ||
    pathname.startsWith("/icons/") ||
    pathname === "/manifest.webmanifest"
  );
}

self.addEventListener("install", (event) => {
  // Only skip waiting once the offline shell is actually cached, so a
  // failed precache retries cleanly on the next visit.
  event.waitUntil(
    caches
      .open(STATIC_CACHE)
      .then((cache) => cache.addAll(PRECACHE))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((names) =>
        Promise.all(
          names
            .filter((name) => !ALLOWED_CACHES.has(name))
            .map((name) => caches.delete(name)),
        ),
      )
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  // Non-GET requests are never intercepted (mutations, uploads, and
  // the /api/ws handshake among them).
  if (request.method !== "GET") return;
  // Authorized requests carry a bearer token; never cache or replay
  // an authenticated response, even for a URL shape we might cache.
  if (request.headers.get("Authorization")) return;

  let pathname;
  try {
    pathname = new URL(request.url).pathname;
  } catch {
    return;
  }

  if (request.mode === "navigate") {
    // Network-first: never serve a stale dashboard or status page as
    // if it were fresh. Only a failed navigation gets the offline page.
    event.respondWith(
      fetch(request).catch(async () => {
        const offline = await caches.match(OFFLINE_URL);
        if (offline) return offline;
        return new Response(
          "<!DOCTYPE html><title>You're offline</title>" +
            "<p>PulseGrid couldn't reach the server. " +
            "Check your connection and reload.</p>",
          { status: 200, headers: { "Content-Type": "text/html" } },
        );
      }),
    );
    return;
  }

  if (isImmutableStatic(pathname)) {
    // Cache-first for hashed/immutable assets only. Cache a network
    // response only when it is a successful same-origin response.
    event.respondWith(
      caches.open(STATIC_CACHE).then((cache) =>
        cache.match(request).then(
          (cached) =>
            cached ||
            fetch(request).then((response) => {
              if (response.ok && response.type === "basic") {
                cache.put(request, response.clone()).catch(() => {});
              }
              return response;
            }),
        ),
      ),
    );
    return;
  }

  // Everything else — /api/*, /d/*, /status/* XHRs, downloads — goes
  // straight to the network with no respondWith and no Cache Storage.
});

self.addEventListener("push", (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch (error) {
    data = { body: event.data ? event.data.text() : "" };
  }
  const title = typeof data.title === "string" && data.title ? data.title : "PulseGrid";
  const options = {
    body: typeof data.body === "string" ? data.body : "A new alert was triggered.",
    badge: "/icons/icon-192.png",
    vibrate: [200, 100, 200],
    data: {
      url: sanitizePushUrl(data.url),
    },
  };
  if (typeof data.tag === "string" && data.tag && data.tag.length <= 128) {
    options.tag = data.tag;
  }
  event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const target =
    (event.notification.data && event.notification.data.url) || FALLBACK_URL;
  const url = sanitizePushUrl(target);
  event.waitUntil(
    self.clients
      .matchAll({ type: "window", includeUncontrolled: true })
      .then((clients) => {
        for (const client of clients) {
          if ("focus" in client) {
            client.navigate(url);
            return client.focus();
          }
        }
        return self.clients.openWindow(url);
      }),
  );
});

self.addEventListener("pushsubscriptionchange", (event) => {
  // The browser rotated keys and the server still holds the old ones.
  // The service worker has no token access, so hand off to any open
  // dashboard tab to re-POST the fresh subscription; if no tab is
  // open, the next Settings alerts-tab visit re-syncs instead.
  const notifyClients = self.clients
    .matchAll({ type: "window", includeUncontrolled: true })
    .then((clients) => {
      for (const client of clients) {
        client.postMessage({ type: "pulsegrid:push-subscription-changed" });
      }
    })
    .catch(() => {});
  const retireOld = event.oldSubscription
    ? event.oldSubscription.unsubscribe().catch(() => {})
    : Promise.resolve();
  event.waitUntil(Promise.all([notifyClients, retireOld]));
});
