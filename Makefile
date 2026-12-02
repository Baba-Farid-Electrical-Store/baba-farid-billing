# Developer shortcuts. On Windows use WSL or Git Bash, or run the commands from the README directly.
PY ?= python3
VENV := apps/api/.venv
BIN := $(VENV)/bin

.DEFAULT_GOAL := help
.PHONY: help setup api-setup web-setup mobile-setup dev-api dev-web lint test check openapi secrets db-migrate docker-up

help:  ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

setup: api-setup web-setup mobile-setup  ## Install everything

api-setup:  ## Create apps/api/.venv and install API dependencies
	$(PY) -m venv $(VENV)
	$(BIN)/pip install -r apps/api/requirements-dev.txt

web-setup:  ## Install web dependencies
	cd apps/web && npm ci

mobile-setup:  ## Install mobile dependencies
	cd apps/mobile && npm ci

dev-api:  ## Run the API with auto-reload on :8000 (SQLite, docs enabled)
	cd apps/api && .venv/bin/python -m app.cli init-db && .venv/bin/uvicorn app.main:app_factory --factory --reload --port 8000

dev-web:  ## Run the web app on :5173 (proxies /api to :8000)
	cd apps/web && npm run dev

lint:  ## Lint and type-check every app
	cd apps/api && .venv/bin/ruff check .
	cd apps/web && npm run lint && npm run typecheck
	cd apps/mobile && npx tsc --noEmit

test:  ## Run every test suite (API with coverage gate, web)
	cd apps/api && .venv/bin/python -m pytest --cov=app
	cd apps/web && npm test

check: lint test  ## Everything CI runs
	cd apps/web && npm run build
	$(BIN)/python scripts/export_openapi.py --check

openapi:  ## Regenerate docs/openapi.json after changing the API
	$(BIN)/python scripts/export_openapi.py

secrets:  ## Print fresh JWT_SECRET / TUNNEL_SECRET / CRON_SECRET values
	$(PY) scripts/gen_secrets.py

db-migrate:  ## Apply database migrations to DATABASE_URL
	cd apps/api && .venv/bin/alembic upgrade head

docker-up:  ## Start PostgreSQL + API in Docker
	docker compose up --build
