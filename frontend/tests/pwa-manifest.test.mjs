/**
 * Regression guard for the PWA identity surface: static manifest,
 * generated icons, root-layout metadata, the no-cache headers for
 * /sw.js and /manifest.webmanifest, and the offline fallback page.
 * Fails on the pre-PWA head and passes once Phase 1 lands.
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

const manifest = JSON.parse(read(path.join("public", "manifest.webmanifest")));
const layoutSrc = read(path.join("src", "app", "layout.tsx"));
const nextConfigSrc = read("next.config.mjs");
const offlineSrc = read(path.join("public", "offline.html"));

function pngDimensions(rel) {
  const bytes = fs.readFileSync(path.join(frontendDir, rel));
  assert.deepEqual(
    [...bytes.subarray(0, 8)],
    [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a],
    `${rel} must start with the PNG signature`,
  );
  assert.equal(bytes.toString("ascii", 12, 16), "IHDR");
  return {
    width: bytes.readUInt32BE(16),
    height: bytes.readUInt32BE(20),
  };
}

test("manifest declares the PulseGrid standalone app identity", () => {
  assert.equal(manifest.name, "PulseGrid");
  assert.equal(manifest.short_name, "PulseGrid");
  assert.equal(manifest.start_url, "/dashboard");
  assert.equal(manifest.scope, "/");
  assert.equal(manifest.display, "standalone");
  assert.equal(manifest.background_color, "#09090b");
  assert.equal(manifest.theme_color, "#09090b");
  assert.equal(manifest.lang, "en");
  assert.equal(manifest.dir, "ltr");
  assert.equal(manifest.orientation, "portrait-primary");
  assert.equal(typeof manifest.description, "string");
  assert.ok(manifest.description.length > 0);
});

test("manifest icons cover 192/512 any and 512 maskable with matching PNGs", () => {
  const byPurpose = (size) =>
    manifest.icons.filter((icon) => icon.sizes === size);
  assert.ok(byPurpose("192x192").some((i) => i.purpose === "any"));
  assert.ok(byPurpose("512x512").some((i) => i.purpose === "any"));
  assert.ok(byPurpose("512x512").some((i) => i.purpose === "maskable"));
  for (const icon of manifest.icons) {
    assert.equal(icon.type, "image/png");
    const [w, h] = icon.sizes.split("x").map(Number);
    assert.deepEqual(pngDimensions(path.join("public", icon.src)), {
      width: w,
      height: h,
    });
  }
});

test("manifest shortcuts open the dashboard and the incidents list", () => {
  const urls = manifest.shortcuts.map((s) => s.url);
  assert.ok(urls.includes("/dashboard"));
  assert.ok(urls.includes("/dashboard/incidents"));
  for (const shortcut of manifest.shortcuts) {
    assert.ok(shortcut.name);
    assert.equal(shortcut.icons[0].src, "/icons/icon-192.png");
  }
});

test("manifest carries no per-org branding", () => {
  const raw = read(path.join("public", "manifest.webmanifest"));
  assert.doesNotMatch(raw, /brand_color|logo_url|org_id|organization/);
});

test("generated icons include the apple touch icon and favicon", () => {
  assert.deepEqual(pngDimensions("public/icons/apple-touch-icon-180.png"), {
    width: 180,
    height: 180,
  });
  assert.deepEqual(pngDimensions("public/icons/favicon-32.png"), {
    width: 32,
    height: 32,
  });
});

test("root layout declares manifest, theme, apple web app, and icons", () => {
  assert.match(layoutSrc, /manifest:\s*"\/manifest\.webmanifest"/);
  assert.match(layoutSrc, /themeColor:/);
  assert.match(layoutSrc, /#09090b/);
  assert.match(layoutSrc, /appleWebApp:\s*\{[^}]*capable:\s*true/);
  assert.match(layoutSrc, /title:\s*"PulseGrid"/);
  assert.match(layoutSrc, /statusBarStyle:\s*"black-translucent"/);
  assert.match(layoutSrc, /apple:\s*"\/icons\/apple-touch-icon-180\.png"/);
  assert.match(layoutSrc, /favicon-32\.png/);
  assert.match(layoutSrc, /<ServiceWorkerRegister \/>/);
  assert.doesNotMatch(layoutSrc, /brand_color|logo_url/);
});

test("nginx sends no-cache for the worker and the manifest (not next.config)", () => {
  // next.config must stay headers()-free: nginx owns every header, and
  // a second layer duplicates them on the wire (issue #209 invariant).
  assert.doesNotMatch(nextConfigSrc, /\bheaders\s*\(/);
  const nginxSrc = read("../nginx/nginx.conf");
  for (const uri of ["/sw.js", "/manifest.webmanifest"]) {
    const block = new RegExp(
      `location = ${uri.replace(/\./g, "\\.")} \\{([^}]*)\\}`,
      "s"
    ).exec(nginxSrc);
    assert.ok(block, `nginx must declare an exact-match location for ${uri}`);
    // `expires -1;` emits Cache-Control: no-cache; `expires off;` would
    // disable header emission entirely (verified against a live stack).
    assert.match(block[1], /expires -1;/);
    assert.doesNotMatch(block[1], /expires off;/);
    assert.match(block[1], /proxy_pass http:\/\/pulsegrid_frontend;/);
    // No add_header in these locations: it would drop the inherited
    // security headers (the #209 inheritance trap).
    assert.doesNotMatch(block[1], /add_header/);
  }
});

test("offline page is a static dark fallback with no network calls", () => {
  assert.match(offlineSrc, /zinc-950|#09090b/);
  assert.match(offlineSrc, /offline/i);
  assert.match(offlineSrc, /out of date|stale/i);
  assert.doesNotMatch(offlineSrc, /fetch\s*\(/);
  assert.doesNotMatch(offlineSrc, /\bapi\./);
  assert.doesNotMatch(offlineSrc, /XMLHttpRequest|WebSocket/);
  assert.match(offlineSrc, /location\.reload\(\)/);
});
