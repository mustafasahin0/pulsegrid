COMPOSE ?= docker compose

.PHONY: help up down build logs test test-cov migrate ps shell-backend shell-db shell-redis clean

help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

up: ## Build (if needed) and start the full stack
	$(COMPOSE) up -d --build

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

migrate: ## Apply pending Alembic migrations
	$(COMPOSE) exec -T backend alembic upgrade head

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