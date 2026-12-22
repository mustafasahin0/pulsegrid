/**
 * Behavioural guard for the rewritten public/sw.js: loads the real
 * worker script into a node:vm context with stubbed `self`, `caches`,
 * `fetch`, and `clients`, then dispatches synthetic lifecycle, fetch,
 * push, and notificationclick events and asserts the shipped
 * behaviour — versioned cache, cache-first only for immutable
 * statics, network-first navigations with the offline fallback, pure
 * passthrough for /api/* and non-GET and authorized requests, and
 * same-origin-only push URLs. No browser, no DOM harness needed.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const frontendDir = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  ".."
);
const swSrc = fs.readFileSync(path.join(frontendDir, "public", "sw.js"), "utf8");
const ORIGIN = "https://example.test";
const STATIC_CACHE = "pulsegrid-pwa-v1-static";

function makeResponse({ status = 200, type = "basic", marker = null } = {}) {
  return {
    status,
    ok: status >= 200 && status < 300,
    type,
    marker,
    clone() {
      return makeResponse({ status, type, marker });
    },
  };
}

function loadWorker({ fetchImpl } = {}) {
  const listeners = new Map();
  const stores = new Map(); // cache name -> Map(url -> response)
  const state = {
    skipWaitingCalls: 0,
    claimCalls: 0,
    deletedCaches: [],
    openedWindows: [],
    navigations: [],
    notifications: [],
    postedMessages: [],
    fetchCalls: [],
  };
  let currentFetch =
    fetchImpl ??
    (async (input) => {
      state.fetchCalls.push(String(input.url ?? input));
      return makeResponse();
    });

  const makeCache = (name) => ({
    async addAll(urls) {
      for (const url of urls) {
        const response = await currentFetch(new URL(url, ORIGIN).href);
        stores.get(name).set(new URL(url, ORIGIN).href, response);
      }
    },
    async match(request) {
      return stores.get(name).get(String(request.url ?? request));
    },
    async put(request, response) {
      stores.get(name).set(String(request.url ?? request), response);
    },
  });

  const cachesApi = {
    async open(name) {
      if (!stores.has(name)) stores.set(name, new Map());
      return makeCache(name);
    },
    async keys() {
      return [...stores.keys()];
    },
    async delete(name) {
      state.deletedCaches.push(name);
      return stores.delete(name);
    },
    async match(request) {
      // The real Cache API resolves relative request URLs against the
      // worker's scope; mirror that when seeding/looking up entries.
      const key = new URL(String(request.url ?? request), ORIGIN).href;
      for (const store of stores.values()) {
        const hit = store.get(key);
        if (hit) return hit;
      }
      return undefined;
    },
  };

  const sandbox = {
    URL: globalThis.URL,
    Response: globalThis.Response,
    console: { log() {}, warn() {}, error() {} },
    fetch: (input) => currentFetch(input),
    caches: cachesApi,
    clients: {
      async matchAll() {
        return [
          {
            focus: async () => "focused",
            navigate: (url) => state.navigations.push(url),
            postMessage: (msg) => state.postedMessages.push(msg),
          },
        ];
      },
      async openWindow(url) {
        state.openedWindows.push(url);
        return null;
      },
      async claim() {
        state.claimCalls += 1;
      },
    },
  };
  sandbox.self = sandbox;
  sandbox.registration = {
    scope: `${ORIGIN}/`,
    async showNotification(title, options) {
      state.notifications.push({ title, options });
    },
  };
  sandbox.addEventListener = (name, handler) => {
    listeners.set(name, handler);
  };
  sandbox.skipWaiting = async () => {
    state.skipWaitingCalls += 1;
  };
  vm.createContext(sandbox);
  vm.runInContext(swSrc, sandbox, { filename: "sw.js" });

  return {
    state,
    stores,
    caches: cachesApi,
    setFetchImpl(next) {
      currentFetch = next;
    },
    async dispatch(name, event) {
      const handler = listeners.get(name);
      assert.ok(handler, `worker must register a ${name} listener`);
      await handler(event);
    },
  };
}

function waitUntilEvent() {
  const waited = [];
  return {
    waited,
    event: {
      waitUntil(promise) {
        waited.push(promise);
      },
    },
    async settle() {
      // allSettled: a failed precache rejects its waitUntil promise by
      // design; state assertions (skipWaitingCalls) cover the outcome.
      await Promise.allSettled(waited);
    },
  };
}

function fetchEvent(request) {
  const responded = [];
  return {
    responded,
    event: {
      request,
      respondWith(promise) {
        responded.push(promise);
      },
    },
    async settle() {
      return Promise.all(responded);
    },
  };
}

function makeRequest(url, { method = "GET", mode = "cors", headers = {} } = {}) {
  const lookup = new Map(
    Object.entries(headers).map(([k, v]) => [k.toLowerCase(), v]),
  );
  return {
    url: url.startsWith("http") ? url : `${ORIGIN}${url}`,
    method,
    mode,
    headers: { get: (name) => lookup.get(name.toLowerCase()) ?? null },
  };
}

async function precache(harness) {
  const { event, settle } = waitUntilEvent();
  await harness.dispatch("install", event);
  await settle();
}

test("install precaches exactly the allowlist and skips waiting only on success", async () => {
  const harness = loadWorker();
  await precache(harness);
  assert.equal(harness.state.skipWaitingCalls, 1);
  const staticStore = harness.stores.get(STATIC_CACHE);
  assert.ok(staticStore);
  assert.deepEqual(
    [...staticStore.keys()].sort(),
    [
      `${ORIGIN}/icons/icon-192.png`,
      `${ORIGIN}/icons/icon-512.png`,
      `${ORIGIN}/manifest.webmanifest`,
      `${ORIGIN}/offline.html`,
    ].sort(),
  );

  const failing = loadWorker({
    fetchImpl: async () => {
      throw new Error("offline");
    },
  });
  const failed = waitUntilEvent();
  await failing.dispatch("install", failed.event);
  await failed.settle();
  assert.equal(failing.state.skipWaitingCalls, 0);
});

test("activate deletes caches outside the allowlist and claims clients", async () => {
  const harness = loadWorker();
  harness.stores.set("pulsegrid-pwa-v0-static", new Map());
  await harness.caches.open(STATIC_CACHE);
  const { event, settle } = waitUntilEvent();
  await harness.dispatch("activate", event);
  await settle();
  assert.ok(harness.state.deletedCaches.includes("pulsegrid-pwa-v0-static"));
  assert.ok(!harness.state.deletedCaches.includes(STATIC_CACHE));
  assert.equal(harness.state.claimCalls, 1);
});

test("fetch never intercepts /api/*, non-GET, or authorized requests", async () => {
  const harness = loadWorker();
  const cases = [
    makeRequest("/api/v1/auth/me"),
    makeRequest("/api/v1/auth/me", {
      headers: { Authorization: "Bearer secret-token" },
    }),
    makeRequest("/api/v1/push-subscriptions", { method: "POST" }),
    makeRequest("/d/capability-token-123", { mode: "cors" }),
    makeRequest("/status/acme", { mode: "cors" }),
    // Even an authorized request to a static path must pass through.
    makeRequest("/icons/icon-192.png", {
      headers: { Authorization: "Bearer secret-token" },
    }),
    makeRequest("/_next/static/chunks/app.js", { method: "POST" }),
  ];
  for (const request of cases) {
    const f = fetchEvent(request);
    await harness.dispatch("fetch", f.event);
    assert.equal(
      f.responded.length,
      0,
      `respondWith must not be called for ${request.method} ${request.url}`,
    );
  }
  assert.equal(harness.stores.size, 0, "no Cache Storage access on passthrough");
  assert.equal(harness.state.fetchCalls.length, 0);
});

test("navigations are network-first and serve the offline page on failure", async () => {
  const harness = loadWorker();
  await precache(harness);
  harness.state.fetchCalls.length = 0;

  // Network success: respond with the network response, cache nothing.
  harness.setFetchImpl(async (input) => {
    harness.state.fetchCalls.push(String(input.url ?? input));
    return makeResponse({ marker: "network" });
  });
  const ok = fetchEvent(makeRequest("/dashboard", { mode: "navigate" }));
  await harness.dispatch("fetch", ok.event);
  assert.equal(ok.responded.length, 1);
  const [networkResponse] = await ok.settle();
  assert.equal(networkResponse.marker, "network");
  assert.equal(harness.stores.get(STATIC_CACHE).size, 4, "no cache write for navigations");

  // Network failure: serve the precached offline page.
  harness.setFetchImpl(async () => {
    throw new Error("offline");
  });
  const offline = fetchEvent(makeRequest("/dashboard", { mode: "navigate" }));
  await harness.dispatch("fetch", offline.event);
  const [fallback] = await offline.settle();
  assert.equal(fallback.ok, true);
  assert.equal(fallback.marker, null, "offline fallback, not the network response");
});

test("immutable statics are cache-first and only ok basic responses are cached", async () => {
  const harness = loadWorker();
  let fetchCount = 0;
  harness.setFetchImpl(async (input) => {
    fetchCount += 1;
    return makeResponse({ marker: `network-${fetchCount}` });
  });

  const first = fetchEvent(makeRequest("/_next/static/chunks/app.js"));
  await harness.dispatch("fetch", first.event);
  const [firstResponse] = await first.settle();
  assert.equal(firstResponse.marker, "network-1");

  const second = fetchEvent(makeRequest("/_next/static/chunks/app.js"));
  await harness.dispatch("fetch", second.event);
  const [secondResponse] = await second.settle();
  assert.equal(secondResponse.marker, "network-1", "second fetch served from cache");
  assert.equal(fetchCount, 1);

  const icon = fetchEvent(makeRequest("/icons/icon-192.png"));
  await harness.dispatch("fetch", icon.event);
  await icon.settle();
  assert.equal(fetchCount, 2);

  // A non-ok response is not cached: the next request hits the network again.
  harness.setFetchImpl(async () => makeResponse({ status: 404, marker: "gone" }));
  const missing = fetchEvent(makeRequest("/_next/static/chunks/missing.js"));
  await harness.dispatch("fetch", missing.event);
  const [missingResponse] = await missing.settle();
  assert.equal(missingResponse.status, 404);
  assert.equal(
    harness.stores.get(STATIC_CACHE).has(`${ORIGIN}/_next/static/chunks/missing.js`),
    false,
  );

  // Opaque (cross-origin) responses are not cached either.
  harness.setFetchImpl(async () => makeResponse({ type: "opaque", marker: "opaque" }));
  const opaque = fetchEvent(makeRequest("/_next/static/chunks/opaque.js"));
  await harness.dispatch("fetch", opaque.event);
  await opaque.settle();
  assert.equal(
    harness.stores.get(STATIC_CACHE).has(`${ORIGIN}/_next/static/chunks/opaque.js`),
    false,
  );
});

async function pushNotification(harness, payload) {
  const { event, settle } = waitUntilEvent();
  event.data = {
    json() {
      return payload;
    },
    text() {
      return JSON.stringify(payload);
    },
  };
  await harness.dispatch("push", event);
  await settle();
  assert.equal(harness.state.notifications.length, 1);
  return harness.state.notifications[0];
}

test("push preserves fallbacks and sanitises hostile URLs", async () => {
  const harness = loadWorker();

  const plain = await pushNotification(harness, {
    title: "PulseGrid",
    body: "API is down",
    url: "/dashboard/incidents?incident=7",
    tag: "pulsegrid-incident-7",
  });
  assert.equal(plain.title, "PulseGrid");
  assert.equal(plain.options.body, "API is down");
  assert.equal(plain.options.data.url, "/dashboard/incidents?incident=7");
  assert.equal(plain.options.tag, "pulsegrid-incident-7");
  assert.equal(plain.options.badge, "/icons/icon-192.png");

  harness.state.notifications.length = 0;
  const absolute = await pushNotification(harness, {
    title: "x",
    body: "y",
    url: "https://evil.example/x",
  });
  assert.equal(absolute.options.data.url, "/dashboard");
  assert.equal(absolute.options.tag, undefined);

  harness.state.notifications.length = 0;
  const protocolRelative = await pushNotification(harness, {
    url: "//evil.example",
  });
  assert.equal(protocolRelative.options.data.url, "/dashboard");
  assert.equal(protocolRelative.options.body, "A new alert was triggered.");
  assert.equal(protocolRelative.title, "PulseGrid");

  harness.state.notifications.length = 0;
  const script = await pushNotification(harness, { url: "javascript:alert(1)" });
  assert.equal(script.options.data.url, "/dashboard");

  harness.state.notifications.length = 0;
  const backslash = await pushNotification(harness, { url: "/\\evil.example" });
  assert.equal(backslash.options.data.url, "/dashboard");
});

test("notificationclick re-sanitises stale URLs before navigating", async () => {
  const harness = loadWorker();
  const { event, settle } = waitUntilEvent();
  event.notification = {
    data: { url: "https://evil.example/x" },
    close() {},
  };
  await harness.dispatch("notificationclick", event);
  await settle();
  assert.equal(harness.state.navigations.length, 1);
  assert.equal(harness.state.navigations[0], "/dashboard");

  const good = waitUntilEvent();
  good.event.notification = {
    data: { url: "/dashboard/incidents?incident=7" },
    close() {},
  };
  await harness.dispatch("notificationclick", good.event);
  await good.settle();
  assert.equal(harness.state.navigations[1], "/dashboard/incidents?incident=7");
});

test("pushsubscriptionchange notifies open clients and retires the old subscription", async () => {
  const harness = loadWorker();
  let unsubscribed = false;
  const { event, settle } = waitUntilEvent();
  event.oldSubscription = {
    async unsubscribe() {
      unsubscribed = true;
    },
  };
  await harness.dispatch("pushsubscriptionchange", event);
  await settle();
  assert.equal(harness.state.postedMessages.length, 1);
  assert.equal(harness.state.postedMessages[0].type, "pulsegrid:push-subscription-changed");
  assert.equal(unsubscribed, true);
});

test("worker never logs request URLs", () => {
  assert.doesNotMatch(swSrc, /console\.[a-z]+\([^)]*(request|event)\.(url|request)/);
  assert.doesNotMatch(swSrc, /console\./);
});
