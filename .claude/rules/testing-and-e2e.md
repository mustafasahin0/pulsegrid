# Testing, Live E2E & Agent Verification Rules

## Local Quality Gates (Zero Errors Before Pushing)

```bash
cd backend && pytest
cd backend && ruff check .
cd backend && ruff check --config ruff.toml ../tools
cd frontend && npm test          # if frontend changed
cd frontend && npm run build     # if frontend changed
docker compose config --quiet    # if compose/Dockerfiles changed
docker compose build             # if compose/Dockerfiles changed
```

### Worktree Dependency Rules

- **Python**: Symlink `backend/.venv` from the main checkout if missing, and invoke via the versioned interpreter as a module (`backend/.venv/bin/python3.15 -m pytest` / `-m ruff`) because console scripts in a symlinked venv have stale shebangs.
- **Node**: Run `npm ci` inside the worktree's `frontend/` (with nvm's bin dir on `PATH`). Never symlink `frontend/node_modules`.

## Isolated Live E2E (`scripts/e2e-smoke.sh`)

Before requesting review or merging a `fix/*` or `feature/*` PR, run:

```bash
bash scripts/e2e-smoke.sh <slug> [pytest-args...]
```

- Uses a unique Compose project name and randomized free host ports — **never** touches the default `pulsegrid` project or the user's running stack.
- Executes the safe deploy order: `compose build` -> `alembic upgrade head` (BEFORE `up -d`) -> `compose up -d` -> `restart nginx` -> `/api/health`, `/api/ready` (incl. Redis), `/nginx/healthz`, frontend-via-proxy, register/login/me/monitor-create smoke, optional in-container pytest, and backend/worker traceback scan -> `down -v --remove-orphans`.
- Record `E2E_RESULT=PASS` with the exact head SHA and pytest args in a PR comment (never include tokens/secrets).
- Never weaken or edit `scripts/e2e-smoke.sh` inside a feature/fix PR to force a pass.

## Safe Deploy Order (`Makefile`)

Always deploy in this order (`make up` / `make deploy`):
1. `docker compose build`
2. `docker compose run --rm backend alembic upgrade head`
3. `docker compose up -d`
4. `docker compose restart nginx` (nginx caches container IPs and will 502 otherwise)

## Agent Verification Pipeline

- **`feature-planner`**: Researches a topic on a detached `origin/main` worktree, writes `.claude/plans/<slug>.md`, and hands off to `feature-implementer`.
- **`feature-implementer`** / **`bug-fixer`**: Implements in an isolated worktree, passes local gates + CI + isolated live E2E, then runs:
  1. `code-reviewer` subagent (`CODE-REVIEW:` marker — advisory review, never native GitHub approval).
  2. `bug-hunter` subagent (`VERDICT:` marker + held-out test — the merge gate).
- Never merge without `VERDICT: APPROVED` at the current head SHA (or a documented sync-only carry-over) and green CI.
