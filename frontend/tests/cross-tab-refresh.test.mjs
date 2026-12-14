/**
 * Held-out regression test for issue #259 — a single-use refresh rotation must
 * not log out every browser tab when two tabs refresh at the same time.
 *
 * Run from frontend/:  npm test   (node --test, no extra dependencies —
 * src/lib/api.ts is compiled with the repo's existing typescript devDep and
 * driven against a local mock API server.)
 *
 * Unlike the other suites here, this one models TWO TABS. Each "tab" is an
 * independently compiled copy of src/lib/api.ts loaded from its own temp
 * directory, so Node's CommonJS cache hands every tab its own module instance
 * (its own `refreshInFlight`) — exactly like a real second tab, whose JS
 * context shares nothing but the origin. All tabs share ONE localStorage map
 * and ONE mock backend, which enforces the real rotation semantics from
 * backend/app/api/v1/auth.py:
 *
 *   unknown token          -> 401 "Invalid refresh token"
 *   revoked token          -> 401 "Refresh token has been revoked"
 *   already-spent token    -> revoke the WHOLE family, 401 "Refresh token was
 *                              already used; session revoked"
 *   otherwise              -> spend it, mint a replacement in the same family
 *
 * Covered paths:
 *   1. two-tab burst        -> ONE rotation for the whole browser; the losing
 *                             tab adopts the winner's pair instead of
 *                             presenting the token it snapshotted; neither tab
 *                             clears storage or bounces to /login
 *   2. three restored tabs  -> same, at the N-tab scale layout.tsx produces on
 *                             mount
 *   3. the stale-snapshot trap, isolated: the loser's snapshot provably predates
 *                             the winner's write, and the loser still never
 *                             presents it
 *   4. no Web Locks         -> degraded, never worse: both tabs present, the
 *                             family does die, but the loser adopts instead of
 *                             wiping the winner, and the next expiry still
 *                             fails closed
 *   5. a spent-token replay -> NOT read as "safe to retry": the session is
 *                             cleared and the tab bounces (revocation is not
 *                             masked, whatever the backend's detail string says)
 *   6. the adopted pair     -> is what the tab's NEXT refresh presents
 */
import { test, after } from "node:test";
import assert from "node:assert/strict";
import http from "node:http";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import ts from "typescript";

const frontendDir = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  ".."
);

const USER_PAYLOAD = { user: { id: 1, email: "user@example.com" } };

// --- Mock backend: single-use rotation with family revocation ------------------
const backend = {
  refreshCalls: 0,
  meCalls: 0,
  /** Every refresh_token value the server was handed, in arrival order. */
  presented: [],
  /** How many times a spent-token replay forced a whole-family revoke. */
  familyRevocations: 0,
  rotationSeq: 0,
  /** Access tokens the server currently accepts. The seeded one is deliberately
   *  absent, which is what makes /auth/me 401 and start the refresh path. */
  access: new Set(),
  tokens: new Map(),
  families: new Map(),
  successDelayMs: 0,
  replayDelayMs: 0,
  /** When true the FIRST successful rotation waits for releaseRotation() — used
   *  to pin the exact interleaving the stale-snapshot trap needs. One-shot
   *  (see holdFired) so a regression cannot wedge the suite. */
  holdSuccess: false,
  holdFired: false,
};

let releaseRotation = null;
function waitRelease() {
  return new Promise((resolve) => {
    releaseRotation = resolve;
  });
}
function releaseRotationNow() {
  const resolve = releaseRotation;
  releaseRotation = null;
  if (resolve) resolve();
}
function maybeSleep(ms) {
  return ms > 0 ? new Promise((resolve) => setTimeout(resolve, ms)) : Promise.resolve();
}

function sendJson(res, status, obj) {
  const json = JSON.stringify(obj);
  res.writeHead(status, {
    "Content-Type": "application/json",
    "Content-Length": Buffer.byteLength(json),
  });
  res.end(json);
}

const server = http.createServer((req, res) => {
  const url = new URL(req.url, "http://127.0.0.1");
  let body = "";
  req.on("data", (chunk) => (body += chunk));
  req.on("end", () => {
    void (async () => {
      if (req.method === "POST" && url.pathname === "/api/v1/auth/refresh") {
        backend.refreshCalls += 1;
        const parsed = body ? JSON.parse(body) : {};
        const presented = parsed.refresh_token;
        backend.presented.push(presented);

        const row = presented ? backend.tokens.get(presented) : undefined;
        if (!row) {
          await maybeSleep(backend.replayDelayMs);
          sendJson(res, 401, { detail: "Invalid refresh token" });
          return;
        }
        if (row.revoked) {
          await maybeSleep(backend.replayDelayMs);
          sendJson(res, 401, { detail: "Refresh token has been revoked" });
          return;
        }
        if (row.consumed) {
          // A spent token is a replay. auth.py's `spent.rowcount != 1` branch
          // revokes the whole family — including the replacement the legitimate
          // first caller was just handed — so legitimate concurrency that
          // re-presents a spent token kills everyone.
          for (const member of backend.families.get(row.family) || []) {
            const memberRow = backend.tokens.get(member);
            if (memberRow) memberRow.revoked = true;
          }
          backend.familyRevocations += 1;
          await maybeSleep(backend.replayDelayMs);
          sendJson(res, 401, {
            detail: "Refresh token was already used; session revoked",
          });
          return;
        }

        row.consumed = true;
        // One-shot on purpose: the latch exists to pin ONE interleaving. If a
        // regression makes a tab spend a SECOND token, a sticky latch would
        // hold that rotation open forever and the suite would hang instead of
        // failing — which is what mutation-testing #259 caught.
        if (backend.holdSuccess && !backend.holdFired) {
          backend.holdFired = true;
          await waitRelease();
        }
        backend.rotationSeq += 1;
        const nextRefresh = `refresh-${backend.rotationSeq}`;
        const nextAccess = `access-${backend.rotationSeq}`;
        backend.families.get(row.family).add(nextRefresh);
        backend.tokens.set(nextRefresh, {
          family: row.family,
          consumed: false,
          revoked: false,
        });
        backend.access.add(nextAccess);
        await maybeSleep(backend.successDelayMs);
        sendJson(res, 200, {
          access_token: nextAccess,
          refresh_token: nextRefresh,
          token_type: "bearer",
        });
        return;
      }
      if (req.method === "GET" && url.pathname === "/api/v1/auth/me") {
        backend.meCalls += 1;
        const header = req.headers.authorization || "";
        const token = header.startsWith("Bearer ") ? header.slice(7) : null;
        if (token && backend.access.has(token)) {
          sendJson(res, 200, USER_PAYLOAD);
        } else {
          sendJson(res, 401, { detail: "Not authenticated" });
        }
        return;
      }
      sendJson(res, 404, { detail: "not found" });
    })();
  });
});

await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
const port = server.address().port;
after(() => {
  // Release any held rotation and drop open connections first: a test that
  // fails mid-interleaving must never leave the process waiting on a handler.
  releaseRotationNow();
  backend.holdSuccess = false;
  server.closeAllConnections();
  server.close();
});

// --- Browser-environment stubs -------------------------------------------------
// ONE window for every tab: same browser, same origin, same localStorage. The
// shared location stub is deliberate — if ANY tab bounces to /login the
// assertions below see it, which is precisely the reported symptom ("every
// browser tab is logged out").
const store = new Map();
const windowStub = {
  localStorage: {
    getItem: (key) => (store.has(key) ? store.get(key) : null),
    setItem: (key, value) => store.set(key, String(value)),
    removeItem: (key) => store.delete(key),
  },
  location: { pathname: "/dashboard", href: "" },
};
globalThis.window = windowStub;

// --- Fake Web Locks -------------------------------------------------------------
// Installed explicitly rather than relying on the runtime's own
// navigator.locks (absent on the Node CI runs, present on others) so mutual
// exclusion is observable and deterministic: a FIFO promise chain, one holder
// at a time.
let lockRequests = 0;
/** Every lock name the tabs asked for, in order. The chain below serializes
 *  regardless of the name, so without recording it a rename that split the tabs
 *  across two lock names — which in a real browser silently ends mutual
 *  exclusion — would still pass here. */
let lockNames = [];
function defineNavigator(value) {
  Object.defineProperty(globalThis, "navigator", {
    configurable: true,
    writable: true,
    value,
  });
}
function installFakeLocks() {
  lockRequests = 0;
  lockNames = [];
  let chain = Promise.resolve();
  defineNavigator({
    locks: {
      request(name, fn) {
        lockRequests += 1;
        lockNames.push(name);
        const run = chain.then(() => fn());
        chain = run.then(
          () => undefined,
          () => undefined
        );
        return run;
      },
    },
  });
}
/** The degraded platform: no Web Locks at all (non-secure context, older
 *  browser). `withLock` must pass the callback straight through. */
function removeLocks() {
  lockRequests = 0;
  lockNames = [];
  defineNavigator({});
}

// --- Compile one independent "tab" ----------------------------------------------
// Each tab gets its own directory holding api.js (+ session-sync.js when the
// tree has it), so `require("./session-sync")` resolves to a PER-TAB copy and
// Node's module cache cannot share state between tabs — which is what makes two
// of these behave like two real tabs rather than two callers of one module. The
// tests drive src/lib/api.ts only; the coordination policy is exercised through
// the real client, not imported and poked directly.
//
// The sibling is compiled conditionally so this file also runs against the
// PRE-FIX tree, where src/lib/session-sync.ts does not exist and api.ts has no
// reason to import it. That is what keeps the RED reproducible for a reviewer:
// check out 4a2d7b4, run this file, and it fails on the reported behaviour
// rather than on a missing module.
process.env.NEXT_PUBLIC_API_URL = `http://127.0.0.1:${port}/api/v1`;
const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), "pulsegrid-issue259-"));
fs.writeFileSync(path.join(tmpRoot, "package.json"), '{"type":"commonjs"}');
after(() => fs.rmSync(tmpRoot, { recursive: true, force: true }));

function transpile(relativePath) {
  return ts.transpileModule(
    fs.readFileSync(path.join(frontendDir, relativePath), "utf8"),
    {
      fileName: relativePath,
      compilerOptions: {
        module: ts.ModuleKind.CommonJS,
        target: ts.ScriptTarget.ES2022,
      },
    }
  ).outputText;
}

let tabSeq = 0;
function loadTab() {
  const dir = path.join(tmpRoot, `tab-${tabSeq++}`);
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(path.join(dir, "api.js"), transpile("src/lib/api.ts"));
  const syncSrc = path.join(frontendDir, "src/lib/session-sync.ts");
  if (fs.existsSync(syncSrc)) {
    fs.writeFileSync(
      path.join(dir, "session-sync.js"),
      transpile("src/lib/session-sync.ts")
    );
  }
  return createRequire(import.meta.url)(path.join(dir, "api.js"));
}
function loadTabs(count) {
  return Array.from({ length: count }, () => loadTab());
}

// --- Helpers ---------------------------------------------------------------------
/** Seed a signed-in browser whose access token has EXPIRED and whose refresh
 *  token is a fresh, unspent member of family `fam-0`. */
function seedSession({ access = "access-old", refresh = "refresh-0" } = {}) {
  backend.access = new Set();
  backend.tokens = new Map([[refresh, { family: "fam-0", consumed: false, revoked: false }]]);
  backend.families = new Map([["fam-0", new Set([refresh])]]);
  backend.refreshCalls = 0;
  backend.meCalls = 0;
  backend.presented = [];
  backend.familyRevocations = 0;
  backend.rotationSeq = 0;
  backend.successDelayMs = 0;
  backend.replayDelayMs = 0;
  backend.holdSuccess = false;
  backend.holdFired = false;
  releaseRotation = null;
  store.clear();
  store.set("pulsegrid_access", access);
  store.set("pulsegrid_refresh", refresh);
  windowStub.location.pathname = "/dashboard";
  windowStub.location.href = "";
}

function assertNotBounced() {
  assert.equal(windowStub.location.href, "", "no tab bounced to /login");
}

/** Every tab contended on ONE cross-tab lock, and on the name the client
 *  publishes. The name is a literal on purpose: this file drives src/lib/api.ts
 *  and must not import src/lib/session-sync.ts, both because the coordination
 *  is exercised through the real client and because that module does not exist
 *  in the pre-fix tree (see the conditional compile in loadTab) — importing it
 *  here would turn the RED into a load error. A rename that split the tabs
 *  across two names ends mutual exclusion in a real browser while this fake
 *  chain keeps serializing, so the literal is what makes that visible. */
function assertSingleRotationLock() {
  assert.deepEqual(
    [...new Set(lockNames)],
    ["pulsegrid-refresh-rotation"],
    "every tab serialized on the same cross-tab lock"
  );
}

/** Every tab's request, awaited to completion even after one rejects.
 *  `Promise.all` short-circuits on the first rejection and would leave the
 *  losing tab's chain in flight; that chain clears the SHARED storage and
 *  bounces to /login when it finally settles, clobbering the next test's
 *  seeded session. */
function runAcrossTabs(tabs) {
  return Promise.allSettled(tabs.map((tab) => tab.api.me()));
}

function unwrapAll(settled) {
  return settled.map((result) => {
    assert.equal(
      result.status,
      "fulfilled",
      "every tab's request must succeed"
    );
    return result.value;
  });
}

// --- Tests ------------------------------------------------------------------------

test("two tabs sharing one session rotate exactly once and neither is logged out", async () => {
  installFakeLocks();
  seedSession();
  // Widen the window so the losing tab provably snapshots the token BEFORE the
  // winner has written its replacement.
  backend.successDelayMs = 40;
  const [tabA, tabB] = loadTabs(2);

  const results = unwrapAll(await runAcrossTabs([tabA, tabB]));

  assert.deepEqual(results, [USER_PAYLOAD, USER_PAYLOAD], "both tabs' requests succeed");
  assert.equal(
    backend.refreshCalls,
    1,
    "one rotation for the whole browser, not one per tab"
  );
  assert.deepEqual(
    backend.presented,
    ["refresh-0"],
    "the losing tab never re-presented the token it snapshotted before the lock"
  );
  assert.equal(
    backend.familyRevocations,
    0,
    "legitimate concurrency never trips the replay/revocation path"
  );
  assert.equal(lockRequests, 2, "both tabs went through the cross-tab Web Lock");
  assertSingleRotationLock();
  assert.equal(backend.meCalls, 4, "2 original requests + 2 retries");
  assert.equal(store.get("pulsegrid_refresh"), "refresh-1", "storage holds the rotated pair");
  assert.equal(store.get("pulsegrid_access"), "access-1");
  assert.equal(tabA.getAccessToken(), "access-1", "tab A sees the rotation");
  assert.equal(tabB.getAccessToken(), "access-1", "tab B adopted the rotation");
  assertNotBounced();
});

test("three restored tabs produce a single rotation and all survive", async () => {
  installFakeLocks();
  seedSession();
  backend.successDelayMs = 40;
  const tabs = loadTabs(3);

  const results = unwrapAll(await runAcrossTabs(tabs));

  assert.deepEqual(results, [USER_PAYLOAD, USER_PAYLOAD, USER_PAYLOAD]);
  assert.equal(backend.refreshCalls, 1, "the mount burst collapses to one exchange");
  assert.deepEqual(backend.presented, ["refresh-0"]);
  assert.equal(backend.familyRevocations, 0);
  assert.equal(lockRequests, 3);
  assertSingleRotationLock();
  assert.equal(store.get("pulsegrid_refresh"), "refresh-1");
  for (const tab of tabs) {
    assert.equal(tab.getAccessToken(), "access-1");
  }
  assertNotBounced();
});

test("a tab that snapshotted before the lock never presents its stale token", async () => {
  installFakeLocks();
  seedSession();
  // Pin the interleaving instead of racing for it: the winner's rotation is
  // held open until the test releases it, by which time the loser has
  // necessarily read storage and queued on the lock.
  backend.holdSuccess = true;
  const [tabA, tabB] = loadTabs(2);

  const first = tabA.api.me();
  const second = tabB.api.me();
  await new Promise((resolve) => setTimeout(resolve, 50));

  // The mock is holding a rotation open, so every assertion below must run
  // inside a finally that releases it — otherwise a failing assertion leaves
  // the handler (and its open connection) blocked and the process never exits.
  let settled;
  try {
    assert.equal(
      backend.meCalls,
      2,
      "both tabs got their 401 and entered the refresh path"
    );
    assert.equal(
      backend.presented.length,
      1,
      "tab B is queued on the lock and has not presented anything yet"
    );
  } finally {
    releaseRotationNow();
  }

  settled = await Promise.allSettled([first, second]);

  // The mechanism first: these two are what a serialize-only fix gets wrong.
  assert.deepEqual(
    backend.presented,
    ["refresh-0"],
    "tab B re-read inside the lock, saw tab A's pair, and adopted it"
  );
  assert.equal(
    backend.familyRevocations,
    0,
    "no spent token was ever re-presented, so no family was revoked"
  );
  assert.equal(backend.refreshCalls, 1);
  assert.deepEqual(unwrapAll(settled), [USER_PAYLOAD, USER_PAYLOAD]);
  assertSingleRotationLock();
  assertNotBounced();
});

test("without Web Locks the losing tab adopts instead of wiping the winner", async () => {
  removeLocks();
  seedSession();
  backend.successDelayMs = 20;
  // The loser's replay 401 must land well after the winner has written its
  // pair, so the fallback's recovery re-read observes the rotation.
  backend.replayDelayMs = 250;
  const [tabA, tabB] = loadTabs(2);

  const settled = await runAcrossTabs([tabA, tabB]);

  assert.equal(lockRequests, 0, "the fallback really ran without Web Locks");
  assert.equal(
    backend.refreshCalls,
    2,
    "degraded: without mutual exclusion both tabs present, one wins"
  );
  assert.equal(backend.familyRevocations, 1, "and the family does die");
  assert.ok(
    store.get("pulsegrid_refresh"),
    "the winner's pair survives instead of being cleared by the loser"
  );
  assertNotBounced();
  assert.deepEqual(
    unwrapAll(settled),
    [USER_PAYLOAD, USER_PAYLOAD],
    "both tabs still survive this request"
  );

  // Fail closed, not silently broken: the family is genuinely dead, so the next
  // expiry must still clear and bounce rather than pretend to work.
  backend.access.clear();
  await assert.rejects(
    () => tabB.api.me(),
    (err) => {
      assert.equal(err.status, 401);
      return true;
    }
  );
  assert.equal(store.has("pulsegrid_refresh"), false, "a dead session still clears");
  assert.equal(store.has("pulsegrid_access"), false);
  assert.equal(windowStub.location.href, "/login");
});

test("a spent-token replay is not read as safe to retry — the session is cleared", async () => {
  installFakeLocks();
  seedSession();
  // The theft shape: this tab presents a refresh token the server has already
  // spent. auth.py answers with the SAME detail string a concurrent-refresh
  // loser gets, so the client must not treat it as "retry with the stored
  // token" — that would mask a real revocation.
  backend.tokens.get("refresh-0").consumed = true;
  const tab = loadTab();

  await assert.rejects(
    () => tab.api.me(),
    (err) => {
      assert.equal(err.status, 401);
      return true;
    }
  );

  assert.equal(backend.refreshCalls, 1);
  assert.equal(backend.familyRevocations, 1);
  assert.deepEqual(
    backend.presented,
    ["refresh-0"],
    "no second presentation of a spent token"
  );
  assert.equal(store.has("pulsegrid_access"), false, "session cleared");
  assert.equal(store.has("pulsegrid_refresh"), false, "session cleared");
  assert.equal(windowStub.location.href, "/login", "and the tab bounces");
});

test("the pair a tab adopts is the one its next refresh presents", async () => {
  installFakeLocks();
  seedSession();
  backend.successDelayMs = 40;
  const [tabA, tabB] = loadTabs(2);

  const settled = await runAcrossTabs([tabA, tabB]);
  assert.equal(backend.refreshCalls, 1);
  assert.equal(store.get("pulsegrid_refresh"), "refresh-1");
  unwrapAll(settled);

  // Expire the access token again: the next rotation must present the pair the
  // tabs ended up with, never the original.
  backend.access.clear();
  backend.successDelayMs = 0;
  await tabB.api.me();

  assert.equal(backend.refreshCalls, 2);
  assert.deepEqual(
    [...backend.presented].sort(),
    ["refresh-0", "refresh-1"],
    "refresh-0 was spent exactly once and refresh-1 is what the next exchange presented"
  );
  assert.equal(backend.familyRevocations, 0);
  assert.equal(store.get("pulsegrid_refresh"), "refresh-2");
  assertSingleRotationLock();
  assertNotBounced();
});