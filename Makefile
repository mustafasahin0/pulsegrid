COMPOSE ?= docker compose

.PHONY: help up deploy down build logs test migrate ps shell-rust shell-db shell-redis clean backup restore restore-drill

help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

# Safe deploy order (see CLAUDE.md "Repo & deploy notes"): build images, apply
# pending sqlx migrations via a one-off Rust container BEFORE the stack
# starts, then start the stack, then restart nginx (it caches old container
# IPs and 502s otherwise). The Rust server never runs DDL at startup, so a
# migrate-before-up order keeps the schema and the running code in lockstep.
up: ## Build, apply sqlx migrations, and start the stack in the safe order
	$(COMPOSE) build
	$(COMPOSE) run --rm rust /app/pulsegrid-rust migrate
	$(COMPOSE) up -d
	$(COMPOSE) restart nginx

deploy: up ## Full deploy: build -> migrate -> up -> restart nginx (same as `make up`)

down: ## Stop and remove containers (volumes preserved)
	$(COMPOSE) down

build: ## Rebuild all service images
	$(COMPOSE) build

logs: ## Tail logs from all services
	$(COMPOSE) logs -f --tail=100

test: ## Run the Rust test suite (integration tests need TEST_DATABASE_URL)
	cd backend && cargo test --locked

migrate: ## Apply pending sqlx migrations (one-off container; safe with the stack up or down)
	$(COMPOSE) run --rm rust /app/pulsegrid-rust migrate

ps: ## Show service status
	$(COMPOSE) ps

shell-rust: ## Open a shell in the rust container
	$(COMPOSE) exec rust sh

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
