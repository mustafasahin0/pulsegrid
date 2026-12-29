/**
 * M7 R0/R1 regression guard: manual service-catalog writes are
 * deprecated behind the effective `ai_first_ui` flag (per-org
 * `ai_settings.ai_first_ui` OR the global `AI_FIRST_UI_ENABLED`
 * switch surfaced as `ai_first_ui_global`). When the flag is on, the
 * services page hides the create/edit/delete controls behind an
 * amber deprecation notice linking to the copilot; the read-only
 * service list, detail views, dependency graph, monitor links,
 * dependency edges, and the AI clustering panel stay visible.
 * Backend create/update/delete return 410 (covered by
 * `backend/tests/services_deprecation.rs`). The pure flag helper is
 * executed (transpiled with the repo's typescript devDep); the page
 * wiring is checked at source level.
 *
 * Covered paths:
 *   1. isAiFirstUiEnabled: per-org flag, global flag, neither, null/undefined
 *   2. services page resolves the flag via getAiSettings before
 *      loading rows and fails open
 *   3. services page renders a deprecation notice (copilot pointer)
 *      and gates the New service buttons, the per-service
 *      edit/delete controls, and the create/edit modal on it
 *   4. read-only listing, graph, link/unlink, dependency controls,
 *      and AI clustering stay for both flag states
 *   5. api.ts service methods and types.ts Service stay intact
 *      (R0/R1, not removal)
 *   6. nav entry for services is preserved during the
 *      deprecation window
 *   7. no dangerouslySetInnerHTML in the deprecation surface
 */
import { test, after } from "node:test";
import assert from "node:assert/strict";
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

const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "pulsegrid-ai-first-ui-"));
after(() => fs.rmSync(tmpDir, { recursive: true, force: true }));

const compiled = ts.transpileModule(
  fs.readFileSync(path.join(frontendDir, "src", "lib", "ai-first-ui.ts"), "utf8"),
  {
    fileName: "ai-first-ui.ts",
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
    },
  }
);
fs.writeFileSync(path.join(tmpDir, "ai-first-ui.js"), compiled.outputText);
const { isAiFirstUiEnabled } = createRequire(import.meta.url)(
  path.join(tmpDir, "ai-first-ui.js")
);

const read = (rel) => fs.readFileSync(path.join(frontendDir, rel), "utf8");
const servicesSrc = read("src/app/dashboard/services/page.tsx");
const apiSrc = read("src/lib/api.ts");
const typesSrc = read("src/lib/types.ts");
const layoutSrc = read("src/app/dashboard/layout.tsx");

test("isAiFirstUiEnabled ORs the per-org and global flags", () => {
  assert.equal(isAiFirstUiEnabled({ ai_first_ui: true, ai_first_ui_global: false }), true);
  assert.equal(isAiFirstUiEnabled({ ai_first_ui: false, ai_first_ui_global: true }), true);
  assert.equal(isAiFirstUiEnabled({ ai_first_ui: true, ai_first_ui_global: true }), true);
  assert.equal(isAiFirstUiEnabled({ ai_first_ui: false, ai_first_ui_global: false }), false);
  assert.equal(isAiFirstUiEnabled(null), false);
  assert.equal(isAiFirstUiEnabled(undefined), false);
});

test("services page resolves the flag before loading and fails open", () => {
  assert.match(servicesSrc, /isAiFirstUiEnabled/);
  assert.match(
    servicesSrc,
    /isAiFirstUiEnabled\(\s*await api\s*\.\s*getAiSettings\(\)\s*\)/
  );
  assert.match(servicesSrc, /setDeprecated\(/);
  // The flag is resolved before the service list fetch.
  const flagIndex = servicesSrc.indexOf("isAiFirstUiEnabled(await api.getAiSettings())");
  const listIndex = servicesSrc.indexOf("api.listServices()");
  assert.ok(flagIndex !== -1 && listIndex !== -1 && flagIndex < listIndex);
  // Fail-open: the settings fetch is wrapped so an error keeps the
  // legacy controls (deprecated stays false).
  assert.match(servicesSrc, /catch\s*\{[\s\S]*?fails open/s);
});

test("services page renders a deprecation notice and gates write controls", () => {
  assert.match(servicesSrc, /\{deprecated \? \(/);
  assert.match(servicesSrc, /Manual service writes are deprecated\./);
  assert.match(servicesSrc, /href="\/dashboard"/);
  assert.match(servicesSrc, /created through the AI copilot/);
  assert.match(
    servicesSrc,
    /dependency graph, monitor links, and dependency edges\s+remain available/s
  );
  // Header New service button is gated on the deprecated flag.
  assert.match(
    servicesSrc,
    /\{!deprecated \? \(\s*<button onClick=\{openCreate\} className=\{primaryBtnCls\}[\s\S]*?New service[\s\S]*?<\/button>\s*\) : null\}/
  );
  // Empty-state New service button is gated on the deprecated flag.
  assert.match(
    servicesSrc,
    /\{!deprecated \? \(\s*<button onClick=\{openCreate\} className=\{`\$\{primaryBtnCls\} mt-4`\}/s
  );
  // Per-service edit/delete controls are gated; edit and delete both
  // live inside the gated block.
  assert.match(
    servicesSrc,
    /\{!deprecated \? \(\s*<div className="flex shrink-0 items-center gap-1\.5">[\s\S]*?onClick=\{\(\) => openEdit\(selectedService\)\}[\s\S]*?onClick=\{\(\) => void removeService\(selectedService\)\}[\s\S]*?<\/div>\s*\) : null\}/
  );
  // The create/edit modal is gated on the deprecated flag.
  assert.match(servicesSrc, /\{showForm && !deprecated \? \(/);
});

test("read-only list, graph, links, dependencies, and AI clustering stay visible in both flag states", () => {
  assert.match(servicesSrc, /api\.listServices\(\)/);
  assert.match(servicesSrc, /api\.getServiceGraph\(\)/);
  assert.match(servicesSrc, /services\.map\(\(service\) =>/);
  // Monitor link/unlink and dependency controls stay ungated.
  assert.match(servicesSrc, /showLink/);
  assert.match(servicesSrc, /showDep/);
  assert.match(servicesSrc, /linkServiceMonitor/);
  assert.match(servicesSrc, /unlinkServiceMonitor/);
  assert.match(servicesSrc, /createServiceDependency/);
  assert.match(servicesSrc, /deleteServiceDependency/);
  // AI clustering panel stays (the copilot-adjacent write path).
  assert.match(servicesSrc, /proposeAiClusters/);
  assert.match(servicesSrc, /approveAiCluster/);
  assert.doesNotMatch(servicesSrc, /if \(deprecated\) \{\s*return \(/);
});

test("service API methods and types stay intact (R0/R1, not removal)", () => {
  assert.match(apiSrc, /listServices:/);
  assert.match(apiSrc, /createService:/);
  assert.match(apiSrc, /patchService:/);
  assert.match(apiSrc, /deleteService:/);
  assert.match(apiSrc, /getServiceGraph:/);
  assert.match(apiSrc, /linkServiceMonitor:/);
  assert.match(apiSrc, /unlinkServiceMonitor:/);
  assert.match(apiSrc, /createServiceDependency:/);
  assert.match(apiSrc, /deleteServiceDependency:/);
  assert.match(typesSrc, /export interface Service \{/);
});

test("nav entry for services is preserved during the deprecation window", () => {
  assert.match(layoutSrc, /href: "\/dashboard\/services"/);
});

test("deprecation surface introduces no XSS sink", () => {
  assert.doesNotMatch(servicesSrc, /dangerouslySetInnerHTML/);
});
