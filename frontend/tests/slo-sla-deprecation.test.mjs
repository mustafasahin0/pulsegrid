import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import ts from "typescript";

const require = createRequire(import.meta.url);
const root = join(dirname(fileURLToPath(import.meta.url)), "..");

function read(rel) {
  return readFileSync(join(root, rel), "utf8");
}

// Transpile the flag helper exactly as the app does (repo `typescript`
// devDep) and execute it, so the test pins the real behavior rather
// than a reimplementation.
function loadAiFirstUi() {
  const source = read("src/lib/ai-first-ui.ts");
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
    },
  });
  const module = { exports: {} };
  new Function("module", "exports", "require", outputText)(
    module,
    module.exports,
    require,
  );
  return module.exports;
}

const slosPage = read("src/app/dashboard/slos/page.tsx");
const slaPage = read("src/app/dashboard/sla/page.tsx");
const apiClient = read("src/lib/api.ts");
const types = read("src/lib/types.ts");
const layout = read("src/app/dashboard/layout.tsx");

test("isAiFirstUiEnabled is the OR of the two flags and fails closed on null", () => {
  const { isAiFirstUiEnabled } = loadAiFirstUi();
  assert.equal(isAiFirstUiEnabled({ ai_first_ui: true, ai_first_ui_global: false }), true);
  assert.equal(isAiFirstUiEnabled({ ai_first_ui: false, ai_first_ui_global: true }), true);
  assert.equal(isAiFirstUiEnabled({ ai_first_ui: false, ai_first_ui_global: false }), false);
  assert.equal(isAiFirstUiEnabled({}), false);
  assert.equal(isAiFirstUiEnabled(null), false);
  assert.equal(isAiFirstUiEnabled(undefined), false);
});

test("SLO page resolves the effective flag before the list fetch and fails open", () => {
  assert.match(
    slosPage,
    /isAiFirstUiEnabled\(await api\.getAiSettings\(\)\)/,
    "SLO page must resolve ai_first_ui via getAiSettings",
  );
  assert.match(
    slosPage,
    /setDeprecated\(isAiFirstUiEnabled\(await api\.getAiSettings\(\)\)\)/,
  );
  assert.match(slosPage, /catch \{\s*\/\/ Settings fetch failure fails open/);
  assert.ok(
    slosPage.indexOf("isAiFirstUiEnabled(await api.getAiSettings())") <
      slosPage.indexOf("api.listSlos()"),
    "flag must resolve before the SLO list fetch",
  );
  assert.match(slosPage, /const \[deprecated, setDeprecated\] = useState\(false\)/);
});

test("SLA page resolves the effective flag before the list fetch and fails open", () => {
  assert.match(
    slaPage,
    /\.getAiSettings\(\)\s*\n\s*\.then\(\(settings\) => \{\s*if \(!cancelled\) setDeprecated\(isAiFirstUiEnabled\(settings\)\);/s,
    "SLA page must resolve ai_first_ui via getAiSettings",
  );
  assert.match(slaPage, /\.catch\(\(\) => \{\s*\/\/ Settings fetch failure fails open/);
  assert.match(slaPage, /const \[deprecated, setDeprecated\] = useState\(false\)/);
});

test("both pages show a deprecation notice linking to the copilot", () => {
  for (const [label, source] of [
    ["SLO", slosPage],
    ["SLA", slaPage],
  ]) {
    assert.match(
      source,
      /Manual (SLO|SLA) (policy )?writes are deprecated/,
      `${label} page must show the deprecation notice`,
    );
    assert.match(source, /copilot/i, `${label} notice must point at the copilot`);
    assert.match(
      source,
      /href="\/dashboard"/,
      `${label} notice must link to the copilot dashboard`,
    );
  }
});

test("SLO page hides create/edit/delete controls behind the flag and keeps reads", () => {
  // Header "New SLO" button.
  assert.match(
    slosPage,
    /\{\!deprecated \? \(\s*<button onClick=\{openCreate\}/,
    "header New SLO button must be gated on !deprecated",
  );
  // Empty-state "New SLO" button.
  assert.match(
    slosPage,
    /slos\.length === 0 && monitors\.length > 0 && !deprecated/,
    "empty-state New SLO button must be gated on !deprecated",
  );
  // Per-card Edit/Delete buttons.
  assert.match(
    slosPage,
    /\{\!deprecated \? \(\s*<>/s,
    "per-card Edit/Delete buttons must be gated on !deprecated",
  );
  assert.match(slosPage, /onClick=\{\(\) => openEdit\(slo\)\}/);
  assert.match(slosPage, /onClick=\{\(\) => void remove\(slo\)\}/);
  // Modal only renders when not deprecated.
  assert.match(slosPage, /\{editing && !deprecated \? \(/);
  // Reads stay ungated: list, explanation ("Explain breach risk"), refresh.
  assert.match(slosPage, /api\.listSlos\(\)/);
  assert.match(slosPage, /api\.getSloExplanation\(slo\.id\)/);
  assert.match(slosPage, /Explain breach risk/);
});

test("SLA page hides create/edit/delete controls behind the flag and keeps reads", () => {
  // Per-severity Edit/Delete/"Set policy" controls.
  assert.match(
    slaPage,
    /\{isWriter && !deprecated \? \(/,
    "per-severity controls must require both writer and !deprecated",
  );
  assert.match(slaPage, /onClick=\{\(\) => void deletePolicy\(policy\)\}/);
  // Policy modal only renders when not deprecated.
  assert.match(slaPage, /\{policyModal && !deprecated \? \(/);
  // Reads stay ungated: policy list and incident metrics.
  assert.match(slaPage, /api\.listSlaPolicies\(\)/);
  assert.match(slaPage, /api\.getIncidentMetrics\(\)/);
});

test("API client methods and types stay intact (R1 gates server-side)", () => {
  for (const method of [
    "listSlos",
    "createSlo",
    "patchSlo",
    "deleteSlo",
    "listSlaPolicies",
    "createSlaPolicy",
    "patchSlaPolicy",
    "deleteSlaPolicy",
    "getSloExplanation",
    "getAiSettings",
  ]) {
    assert.match(apiClient, new RegExp(`\\b${method}\\b`), `api.ts must keep ${method}`);
  }
  for (const iface of ["SloTarget", "SlaPolicy", "AiSettings"]) {
    assert.match(types, new RegExp(`interface ${iface}\\b`), `types.ts must keep ${iface}`);
  }
});

test("nav links to the SLO/SLA pages are preserved", () => {
  assert.match(layout, /href: "\/dashboard\/slos", label: "SLOs"/);
  assert.match(layout, /href: "\/dashboard\/sla", label: "SLA"/);
});

test("neither page introduces a dangerouslySetInnerHTML sink", () => {
  assert.doesNotMatch(slosPage, /dangerouslySetInnerHTML/);
  assert.doesNotMatch(slaPage, /dangerouslySetInnerHTML/);
});
