# CLAUDE.md

Ground-truth guidance for all Claude Code sessions and agents working in **PulseGrid** (multi-tenant uptime monitoring SaaS).

## Ground-Truth Context & Rules (`.claude/context/` & `.claude/rules/`)

Before adding, changing, or fixing any feature, read the relevant files in `.claude/context/` (how PulseGrid works) and `.claude/rules/` (non-negotiable invariants) — together they are the authoritative contract for this repository:

### Context (`.claude/context/`)

| Context File | Scope |
| --- | --- |
| `.claude/context/domain-and-features.md` | PulseGrid domain map across all 45+ `/api/v1` routers and public unauthenticated surfaces |
| `.claude/context/runtime-and-middleware.md` | FastAPI lifespan, middleware order (`RateLimitMiddleware` + `CORSMiddleware`), `/api/ws`, worker, and frontend session runtime |
| `.claude/context/ops-and-environments.md` | Docker Compose topology, unit-test vs E2E vs prod environments, `.env.example` contract, and `Makefile` targets |

### Rules (`.claude/rules/`)

| Rule File | Scope |
| --- | --- |
| `.claude/rules/architecture.md` | Monorepo layout, stack, directory map, and `backend/app/core/` shared utilities |
| `.claude/rules/security-and-tenancy.md` | Multi-tenant org isolation, RBAC, auth/token/secret redaction, SSRF, CSV/XSS safety |
| `.claude/rules/backend-and-migrations.md` | FastAPI/SQLAlchemy async patterns, Redis fail-open, additive single-head Alembic migrations, Ruff/Pytest |
| `.claude/rules/frontend-and-contracts.md` | Next.js/Tailwind conventions, `types.ts`/`api.ts` contract sync, session refresh, `npm test` + `npm run build` |
| `.claude/rules/git-pr-and-ci.md` | Protected `main`, branch naming, strict-off merge policy, freshness triggers, CI jobs |
| `.claude/rules/testing-and-e2e.md` | Quality gates, worktree venv/`npm ci` setup, isolated `scripts/e2e-smoke.sh`, deploy order, verification gates |

## Agent Ecosystem (`.claude/agents/`)

| Agent | Role |
| --- | --- |
| `feature-planner` | Researches a topic on a detached `origin/main` worktree, writes `.claude/plans/<slug>.md`, and hands off to `feature-implementer` |
| `feature-implementer` | Implements one feature per run in an isolated worktree (`feature/*`), runs gates + CI + E2E + `code-reviewer` + `bug-hunter`, squash-merges on `VERDICT: APPROVED` |
| `bug-hunter` | Scans detached `origin/main` for confirmed bugs (files deduplicated `bug:` issues) and verifies PRs with held-out tests (`VERDICT:`) |
| `bug-fixer` | Fixes one `bug:` issue per run in an isolated worktree (`fix/*`), runs gates + CI + E2E + `code-reviewer` + `bug-hunter`, squash-merges on `VERDICT: APPROVED` |
| `code-reviewer` | Reviews open PRs in a detached worktree and posts comment-only `CODE-REVIEW:` verdicts (never native GitHub approvals) |

## Git & PR workflow

- **Never commit or push directly to `main`.** It is protected by a GitHub ruleset: every change lands via a pull request with passing CI checks.
- Always work on a branch named `feature/...`, `fix/...`, or `docs/...`:
  1. `git checkout -b <type>/<short-name>` from an up-to-date `main`
  2. Commit on the branch
  3. `git push -u origin <branch>`
  4. Open a PR against `main` (`gh pr create` or web UI); merge only after CI is green (and required agent verdicts are approved).

## Merge policy (strict-off — do not "fix" the BEHIND state)

- The `Protect main` ruleset intentionally has `strict_required_status_checks_policy: false`. GitHub merge queues are only available on organization-owned repositories, and this repo is personal-account owned — the `merge_queue` ruleset rule returns 422 here. Do not re-enable strict up-to-date checks to simulate a queue. (The `merge_group` trigger in `ci.yml` is retained so a queue can be enabled unchanged if the repo ever moves to an organization.)
- **BEHIND alone is not a blocker.** A PR that is conflict-free with all required checks green on its head merges as-is (squash), even if `main` moved since it branched. Never `update-branch`, merge `main` in, re-run gates, or re-request review solely because `main` advanced — that loop is what this policy removes.
- Integrate `main` before merging only on a real-risk trigger: the PR is conflicted; new `main` commits since the merge-base touch the PR's files or shared contracts (API types, lockfiles, compose, CI, nginx); or a new Alembic migration landed since the merge-base (rechain to keep a single head).
- A sync-only integration (PR's own diff unchanged) carries existing review/verdict markers over with a documented comment; a content-changing head gets a delta re-review. Never bypass branch protection (`gh pr merge --admin`).

## Quality gates (run before pushing)

The GitHub Actions checks in `.github/workflows/ci.yml` mirror these local commands — run them and get zero errors before pushing:

```bash
cd backend && pytest --cov=app --cov-report=term-missing --cov-fail-under=70  # in-memory SQLite + dead-port Redis
cd backend && ruff check .                                                    # lint config: backend/ruff.toml
cd backend && ruff check --config ruff.toml ../tools
cd frontend && npm test                                                       # node --test tests/ regression guards
cd frontend && npm run build
```

The CI `docker` job runs `docker compose config --quiet` and `docker compose build` — run those too whenever compose files or Dockerfiles change. The `deployability` job validates `nginx -t` and runs `bash scripts/e2e-smoke.sh ci`.

## Repo & deploy notes

- **Never commit `.env`** (gitignored; only `.env.example` is tracked). Never read or print `.env` values. For local setup, copy `.env.example` to `.env`.
- **Run Alembic migrations before recreating containers.** The backend runs `Base.metadata.create_all` at startup, so if new-image containers start before migrations run, they create the new tables first and `alembic upgrade head` then fails with `DuplicateTableError` (and rolls back earlier migrations in the same transaction). Safe deploy order (`make up` / `make deploy`):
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

## Parallel agent loops (`bug-fixer` & `feature-implementer`)

Both `bug-fixer` and `feature-implementer` target exactly one issue/feature per invocation and run in two modes:

- **Auto mode** (solo): claims the oldest eligible issue; assumes a single run.
- **Assigned mode** (parallel): the launch prompt names the target issue `#N` (or feature `<slug>` + `.claude/plans/<slug>.md`). The agent derives its own worktree (`$TMPDIR/pulsegrid-fix-<N>` or `$TMPDIR/pulsegrid-feature-<id>`) and branch, and ignores sibling runs' PRs, markers, and worktrees entirely.

To run N agents concurrently (N = 1..4), the orchestrating session must:

1. Assign each agent a **distinct** target with no existing claim comment or open PR (verify with `gh` immediately before launching).
2. Make each launch prompt self-contained: run mode, target issue/spec, current `origin/main` SHA, the sibling targets in the same batch, and the instruction to work only its own target.
3. Watch each run **per run**, keyed to that run's branch prefix (`fix/<N>-` or `feature/<id>-`) — never a global "first open PR" rule.
4. Expect shared-Docker contention: concurrent E2E stacks and image builds slow each other down. Isolation holds (the E2E script picks a unique Compose project per run and randomized free host-port pairs), but throughput does not scale linearly with N.

Never bypass the one-target-per-run rule: parallelism comes from more concurrent runs, not from one run claiming several targets.
