COMPOSE ?= docker compose

.PHONY: help up deploy down build logs test test-cov migrate ps shell-backend shell-db shell-redis clean backup restore restore-drill

help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

# Safe deploy order (see CLAUDE.md "Repo & deploy notes"): build images, apply
# pending Alembic migrations via a one-off container BEFORE the stack starts,
# then start the stack, then restart nginx (it caches old container IPs and
# 502s otherwise). The backend runs create_all at startup, so an
# up-then-migrate flow would let startup create the tables a pending
# table-adding migration would create, and alembic would fail with
# DuplicateTableError — this order makes that sequence impossible.
up: ## Build, apply migrations, and start the stack in the safe order
	$(COMPOSE) build
	$(COMPOSE) run --rm backend alembic upgrade head
	$(COMPOSE) up -d
	$(COMPOSE) restart nginx

deploy: up ## Full deploy: build -> migrate -> up -> restart nginx (same as `make up`)

down: ## Stop and remove containers (volumes preserved)
	$(COMPOSE) down

build: ## Rebuild all service images
	$(COMPOSE) build

logs: ## Tail logs from all services
	$(COMPOSE) logs -f --tail=100

test: ## Run backend tests inside the stack
	$(COMPOSE) exec -T backend pytest -q

test-cov: ## Run backend tests with coverage report inside the stack
	$(COMPOSE) exec -T backend pytest --cov=app --cov-report=term-missing --cov-report=html

migrate: ## Apply pending Alembic migrations (one-off container; safe with the stack up or down)
	$(COMPOSE) run --rm backend alembic upgrade head

ps: ## Show service status
	$(COMPOSE) ps

shell-backend: ## Open a shell in the backend container
	$(COMPOSE) exec backend bash

shell-db: ## Open psql in the database container
	$(COMPOSE) exec db psql -U $${POSTGRES_USER:-pulsegrid} $${POSTGRES_DB:-pulsegrid}

shell-redis: ## Open redis-cli in the redis container
	$(COMPOSE) exec redis redis-cli

clean: ## Stop the stack and remove containers + volumes (DESTROYS DATA)
	$(COMPOSE) down -v --remove-orphans

backup: ## Back up Postgres (pg_dump custom format, verified + checksummed)
	bash scripts/postgres-backup.sh

restore: ## Restore Postgres from DUMP=<file> (requires CONFIRM_RESTORE=1)
	@test -n "$(DUMP)" || { echo "error: DUMP is required: make restore DUMP=./backups/<file>.dump CONFIRM_RESTORE=1" >&2; exit 2; }
	bash scripts/postgres-restore.sh --dump "$(DUMP)"

restore-drill: ## Isolated backup->restore drill (never touches the pulsegrid stack)
	bash scripts/postgres-restore-drill.sh drill