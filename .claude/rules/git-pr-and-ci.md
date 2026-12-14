# Git, PR, Merge Policy & CI Rules

## Branching & Protected `main`

- **Never commit or push directly to `main`.** Every change lands via a pull request with green CI.
- **Never bypass branch protection** (`gh pr merge --admin` is forbidden).
- Branch naming:
  - `feature/<slug>` or `feature/<issue>-<slug>`
  - `fix/<issue>-<slug>`
  - `docs/<slug>`
- Always branch from up-to-date `origin/main` in an isolated worktree (`$TMPDIR/pulsegrid-...`) when running as an autonomous agent — never edit, stash, reset, or switch the user's main checkout.

## Strict-Off Merge Policy (`BEHIND` Is Not a Blocker)

- The `Protect main` ruleset intentionally sets `strict_required_status_checks_policy: false` (GitHub merge queues are unavailable on personal-account repositories; `merge_group` is kept in `ci.yml` for future portability).
- **Being `BEHIND` `main` alone is never a reason** to merge `origin/main`, run `gh pr update-branch`, re-run local gates, or re-request review. If the PR is `MERGEABLE`, required checks are green on its head, and required verdicts are approved at that head, squash-merge it as-is.
- **Integrate `origin/main` only on a real-risk trigger**:
  1. The PR is `CONFLICTING` (or merge fails cleanly).
  2. Commits landed on `main` since the merge-base touch files the PR modifies or shared contracts (`frontend/src/lib/types.ts`, lockfiles, `docker-compose.yml`, `.github/workflows/`, `nginx/`).
  3. A new Alembic migration landed on `main` since the merge-base (rechain to keep a single head).
- **Sync-only vs content-changing**:
  - **Sync-only** (no conflict edits, PR's own diff unchanged): push, watch CI green, post one `sync-only carry-over` comment carrying prior E2E/review/verdict markers to the new SHA, and merge without relaunching reviewers or E2E.
  - **Content-changing** (conflict edits, rechained migration, or diff changed): re-run quality gates, push, watch CI, and re-run E2E + `code-reviewer` + `bug-hunter` (delta scope).

## CI Workflows (`.github/workflows/ci.yml`)

- Required/active jobs:
  - `Backend (ruff + pytest)` — Ruff (`backend/` + `tools/`) and Pytest (`--cov-fail-under=70`).
  - `Frontend (build)` — runs `npm test` (`node --test tests/`) AND `npm run build`. **Do NOT rename this job or split `npm test` into a separate job** — its exact name is a required status check in the `Protect main` ruleset.
  - `Docker compose (config + build)` — validates `docker-compose.yml` and builds all images.
  - `Deployability (nginx + migrations + startup)` — runs `nginx -t` and `bash scripts/e2e-smoke.sh ci`.
