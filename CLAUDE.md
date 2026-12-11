# CLAUDE.md

Guidance for Claude Code sessions working in this repo (PulseGrid — multi-tenant uptime monitoring SaaS).

## Git & PR workflow

- **Never commit or push directly to `main`.** It is protected by a GitHub ruleset: every change lands via a pull request with passing CI checks.
- Always work on a branch named `feature/...`, `fix/...`, or `docs/...`:
  1. `git checkout -b <type>/<short-name>` from an up-to-date `main`
  2. Commit on the branch
  3. `git push -u origin <branch>`
  4. Open a PR against `main` (GitHub MCP or web UI); merge only after CI is green.

## Merge policy (strict-off — do not "fix" the BEHIND state)

- The `Protect main` ruleset intentionally has `strict_required_status_checks_policy: false`. GitHub merge queues are only available on organization-owned repositories, and this repo is personal-account owned — the `merge_queue` ruleset rule returns 422 here. Do not re-enable strict up-to-date checks to simulate a queue. (The `merge_group` trigger in `ci.yml` is retained so a queue can be enabled unchanged if the repo ever moves to an organization.)
- **BEHIND alone is not a blocker.** A PR that is conflict-free with all required checks green on its head merges as-is (squash), even if `main` moved since it branched. Never `update-branch`, merge `main` in, re-run gates, or re-request review solely because `main` advanced — that loop is what this policy removes.
- Integrate `main` before merging only on a real-risk trigger: the PR is conflicted; new `main` commits since the merge-base touch the PR's files or shared contracts (API types, lockfiles, compose, CI, nginx); or a new Alembic migration landed since the merge-base (rechain to keep a single head).
- A sync-only integration (PR's own diff unchanged) carries existing review/verdict markers over with a documented comment; a content-changing head gets a delta re-review. Never bypass branch protection (`gh pr merge --admin`).

## Quality gates (run before pushing)

The three GitHub Actions checks in `.github/workflows/ci.yml` mirror these local commands — run them and get zero errors before pushing:

```bash
cd backend && pytest        # full suite (in-memory SQLite via tests/conftest.py)
cd backend && ruff check .  # lint config: backend/ruff.toml
cd frontend && npm run build
```

The CI `docker` job runs `docker compose config --quiet` and `docker compose build` — run those too whenever compose files or Dockerfiles change.

## Repo & deploy notes

- **Never commit `.env`** (gitignored; only `.env.example` is tracked). For local setup, copy `.env.example` to `.env`.
- **Run Alembic migrations before recreating containers.** The backend runs `Base.metadata.create_all` at startup, so if new-image containers start before migrations run, they create the new tables first and `alembic upgrade head` then fails with `DuplicateTableError` (and rolls back earlier migrations in the same transaction). Safe deploy order:
  1. `docker compose build`
  2. `docker compose run --rm backend alembic upgrade head`
  3. `docker compose up -d`
  4. `docker compose restart nginx` — nginx caches the old container IPs and will 502 otherwise.
- If a migration already collided: verify the extra tables are empty, `DROP TABLE` them, and re-run `alembic upgrade head`. Never `alembic stamp head` over unapplied column migrations.

## Stack

Monorepo: `backend/` (FastAPI, SQLAlchemy async, Alembic, check worker), `frontend/` (Next.js + Tailwind), `nginx/` (reverse proxy), `docker-compose.yml` (db, redis, backend, worker, frontend, nginx).

## Orchestration skills

- Use `hc-local-llm-orchestrator` for greenfield app builds and projects started from scratch.
- Use `hc-pr-milestone-orchestrator` for existing protected-`main` repositories. Work must remain PR-gated, follow this file's quality gates, merge one milestone at a time, and sync `main` before starting the next milestone.

## Bug-fix loop (1..N parallel `bug-fixer` agents)

The `bug-fixer` agent fixes exactly one issue per invocation and runs in two modes:

- **Auto mode** (solo): oldest-first `fixer-claimed` claim; assumes a single run.
- **Assigned mode** (parallel): the launch prompt names the target issue #N. The agent derives its own worktree (`$TMPDIR/pulsegrid-fix-<N>`) and branch (`fix/<N>-<slug>`) from #N and ignores sibling runs' PRs, markers, and worktrees entirely.

To run N bug-fixers concurrently (N = 1..4), the orchestrating session must:

1. Assign each agent a **distinct** open issue with no `fixer-claimed` comment and no open `fix/<N>-*` PR (verify with `gh` immediately before launching; never launch more agents than there are distinct eligible issues).
2. Make each launch prompt self-contained: run mode, target issue number, current `origin/main` SHA, the sibling targets in the same batch, and the instruction to work only its own issue.
3. Watch each run **per run**, keyed to that run's branch prefix `fix/<N>-` (merged-PR detection, open-PR discovery, stall alerts) — never a global "first open `fix/*` PR" or "merged set changed" rule, which misattributes under parallelism.
4. Expect shared-Docker contention: concurrent E2E stacks and image builds slow each other down. Isolation holds (the E2E script picks a unique Compose project per run and randomized free host-port pairs), but throughput does not scale linearly with N.

Never bypass the one-target-per-run rule: parallelism comes from more concurrent runs, not from one run claiming several issues.