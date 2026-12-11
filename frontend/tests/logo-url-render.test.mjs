/**
 * Held-out regression test for issue #132 — the *public* status page must not
 * render a non-http(s) `logo_url`.
 *
 * The issue's suggested fix direction has two clauses, and this file covers the
 * second one:
 *
 *   "Validate an http(s):// allowlist for logo_url in OrgUpdateRequest ...,
 *    and defensively only render http(s) logo URLs in the status page."
 *
 * The first clause (write-side validation, 422 on PATCH) is covered by
 * ``backend/tests/test_issue132_logo_url_scheme_validation.py``. This clause
 * matters on its own because the backend fix is write-side only: a ``logo_url``
 * stored *before* the validation landed keeps being served by
 * ``GET /api/v1/status/{slug}`` — an endpoint that takes no auth dependency —
 * and the status page renders it as ``<img src>`` in every visitor's browser.
 * The defensive render guard is what closes that residual without a data
 * migration and without the 500-on-legacy-rows risk a read-side validator
 * would create.
 *
 * Assertions are derived from the requirement text above, NOT from the
 * implementation. The render-site assertions are the bug provers: they fail on
 * the unfixed page (``src={data.logo_url}`` fed straight from the payload) and
 * pass once the value is guarded. The ``safeHttpUrl`` contract assertions are
 * guards against the shared helper being weakened later, and pin that the
 * frontend's accept set agrees with the backend's on every scheme the issue
 * names.
 *
 * Run from frontend/:  npm test   (node --test, no extra dependencies —
 * src/lib/safe-url.ts is compiled with the repo's existing typescript devDep,
 * exactly like invite-accept.test.mjs and auth-refresh.test.mjs.)
 *
 * Covered paths:
 *   1. the status page imports the guard and never passes logo_url raw to src
 *   2. the logo's fallback (monogram) branch survives, so guarding a bad
 *      value degrades to the monogram instead of blanking the header
 *   3. safeHttpUrl rejects every non-http(s) scheme the issue names
 *   4. safeHttpUrl still accepts plain http(s) (over-rejection guard)
 *   5. the guard is wired to logo_url specifically, not to some other field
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

const PAGE_REL = path.join("src", "app", "status", "[slug]", "page.tsx");
const pageSrc = fs.readFileSync(path.join(frontendDir, PAGE_REL), "utf8");

// --- Compile the real guard module ------------------------------------------
const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "pulsegrid-issue132-"));
after(() => fs.rmSync(tmpDir, { recursive: true, force: true }));

const compiled = ts.transpileModule(
  fs.readFileSync(path.join(frontendDir, "src", "lib", "safe-url.ts"), "utf8"),
  {
    fileName: "safe-url.ts",
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
    },
  }
);
fs.writeFileSync(path.join(tmpDir, "safe-url.js"), compiled.outputText);
const { safeHttpUrl } = createRequire(import.meta.url)(
  path.join(tmpDir, "safe-url.js")
);

/** Every `<img ...>` element's `src={...}` expressions, in source order. */
function imgSrcs(source) {
  return [...source.matchAll(/<img\b[^>]*?\/?>/gs)].map((m) => {
    const tag = m[0];
    const src = /src=\{([^}]*)\}/.exec(tag);
    return src ? src[1].trim() : null;
  });
}

// --- 1. The render site is guarded (bug prover) ------------------------------
test("the status page guards logo_url before rendering it as <img src>", () => {
  // The page must pull in the same helper the dashboard uses for #81.
  assert.match(
    pageSrc,
    /import\s*\{[^}]*\bsafeHttpUrl\b[^}]*\}\s*from\s*["']@\/lib\/safe-url["']/,
    "status page does not import safeHttpUrl — logo_url is rendered unguarded"
  );

  // No raw payload value may reach an <img src>. Both spellings are checked:
  // the unfixed page used `src={data.logo_url}` under a `data?.logo_url ?`
  // test, and a regression could use either.
  for (const raw of ["src={data.logo_url}", "src={data?.logo_url}"]) {
    assert.ok(
      !pageSrc.includes(raw),
      `status page renders ${raw} directly; the public, unauthenticated page ` +
        "must only ever load an absolute http(s) URL (#132)"
    );
  }

  // Every <img src> on the page must be fed by a guarded expression.
  const srcs = imgSrcs(pageSrc).filter((s) => s !== null);
  assert.ok(srcs.length >= 1, "expected at least one <img> on the status page");
  for (const s of srcs) {
    assert.ok(
      /logoHref|safeHttpUrl/.test(s),
      `<img src={${s}}> is not derived from safeHttpUrl — an unguarded logo_url ` +
        "would be fetched by every status-page visitor's browser (#132)"
    );
  }

  // ...and the guard must actually be applied to the logo field.
  assert.match(
    pageSrc,
    /safeHttpUrl\([^)]*logo_url/,
    "safeHttpUrl is imported but never applied to logo_url"
  );
});

// --- 2. Guarding degrades to the monogram, not a blank header ---------------
test("a guarded-out logo falls back to the monogram branch", () => {
  // The ternary's else branch must still render the branded Activity mark;
  // otherwise rejecting a legacy value would blank the page header.
  assert.match(
    pageSrc,
    /\)\s*:\s*\(\s*<span[\s\S]{0,400}?<Activity\b/,
    "the monogram fallback branch is gone — a rejected logo_url would blank " +
      "the status page header"
  );
  assert.match(pageSrc, /backgroundColor:\s*`\$\{brand\}26`/);
});

// --- 3. The guard rejects every scheme the issue names (contract) -----------
test("safeHttpUrl rejects every non-http(s) logo_url the issue names", () => {
  const rejected = [
    // named explicitly in the issue text
    "data:text/html;base64,PHNjcmlwdD5hbGVydCgxKTwvc2NyaXB0Pg==",
    "javascript:alert(1)",
    "//attacker.example/track.gif",
    // same "any scheme / not what actually navigates" class
    "file:///etc/passwd",
    "vbscript:msgbox(1)",
    "https://",
    "DATA:text/html,<b>beacon</b>",
    "java\nscript:alert(1)",
    "  https://example.com/logo.png  ",
  ];
  for (const value of rejected) {
    assert.equal(
      safeHttpUrl(value),
      undefined,
      `safeHttpUrl accepted ${JSON.stringify(value)}; the public status page ` +
        "would load it for every visitor (#132)"
    );
  }
  // Nullish / empty never renders an img.
  for (const value of [null, undefined, ""]) {
    assert.equal(safeHttpUrl(value), undefined);
  }
});

// --- 4. Over-rejection guard ------------------------------------------------
test("safeHttpUrl still accepts plain http(s) logo URLs", () => {
  for (const value of [
    "https://example.com/logo.png",
    "http://example.com/logo.png",
    "HTTPS://EXAMPLE.COM/logo.png",
  ]) {
    assert.equal(
      safeHttpUrl(value),
      value,
      `safeHttpUrl rejected the legitimate logo URL ${value}`
    );
  }
});

// --- 5. The guard is wired to logo_url, not some other field ---------------
test("the guarded value on the status page is the org logo, not another field", () => {
  // Pins that the safeHttpUrl call feeding <img src> is the logo, so a future
  // edit cannot satisfy test 1 by guarding an unrelated field instead.
  const call = /safeHttpUrl\(([^)]*logo_url[^)]*)\)/.exec(pageSrc);
  assert.ok(call, "no safeHttpUrl(...) call references logo_url");
  assert.match(
    call[1],
    /data\??\.logo_url/,
    `safeHttpUrl is applied to ${call[1]}, not to the status-page payload's ` +
      "logo_url field"
  );
  // And the img src must consume that guarded variable rather than the payload.
  assert.match(
    pageSrc,
    /src=\{([A-Za-z_$][\w$]*)\}/,
    "expected the <img src> to consume a guarded variable"
  );
});