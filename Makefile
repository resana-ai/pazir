# The same interface in every Resana repository (handbook §5). `make help` lists the targets.
.DEFAULT_GOAL := help
.PHONY: help install dev down seed-demo token lint format test test-unit test-integration e2e \
        openapi api-types events chart images diagrams media docs config-table clean

MIRROR ?= docker.io
export MIRROR

help: ## list the targets
	@grep -hE '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

install: ## install Python and JavaScript dependencies from the lockfiles
	uv sync --locked --all-packages
	pnpm install --frozen-lockfile

dev: ## run the full stack locally (http://localhost:3000, API on :8000, Grafana on :3001)
	docker compose up --build --watch

down: ## stop the stack and drop its volumes
	docker compose down --volumes --remove-orphans

seed-demo: ## sign the demo people up in Resana Core and load the story of the product doc through the API
	uv run --locked --package pazira-api python scripts/seed_demo.py

token: ## print TOKEN= and ORG= for a seeded person (owner, sara, karimi, ceo, lawyer, niloofar…): make token WHO=sara
	@uv run --locked --package pazira-api python scripts/seed_demo.py --env $(or $(WHO),sara)

lint: ## lint and type-check everything
	uv run ruff check . && uv run ruff format --check . && uv run mypy apps packages scripts
	pnpm format:check && pnpm -r lint && pnpm -r typecheck

format: ## format Python and TypeScript
	uv run ruff check --fix . && uv run ruff format .
	pnpm format

test: ## unit + integration + contract tests (needs Docker for Testcontainers)
	uv run pytest --cov
	pnpm -r test

test-unit: ## fast tests only, no Docker
	uv run pytest -m "not integration and not contract"
	pnpm -r test

test-integration: ## API tests against a real PostgreSQL 18
	uv run pytest -m integration

e2e: ## end-to-end, accessibility and Lighthouse against the compose stack with the demo story
	docker compose up --build --detach --wait
	$(MAKE) seed-demo
	pnpm --filter web e2e --project=desktop-fa --project=mobile-fa --project=desktop-en

openapi: ## export the OpenAPI document and regenerate the typed web client
	uv run python -m pazira_api.export_openapi > apps/api/openapi.json
	$(MAKE) api-types

api-types:
	pnpm --filter web api:types && pnpm exec prettier --write apps/web/src/lib/api/schema.d.ts

events: ## export the JSON Schema of every published event into contracts/events/
	uv run python -m pazira_api.events.catalog contracts/events

chart: ## lint and validate the Helm chart
	helm dependency build deploy/helm/pazira
	helm lint deploy/helm/pazira --strict
	helm template pazira deploy/helm/pazira | kubeconform -strict -summary -kubernetes-version 1.37.0 \
	  -schema-location default \
	  -schema-location 'https://raw.githubusercontent.com/datreeio/CRDs-catalog/main/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json'

images: ## build every image for the local platform
	docker buildx bake --set '*.platform=' --load

diagrams: ## render docs/diagrams/*.py into docs/media/
	uv run --group docs python docs/diagrams/render.py

media: ## screenshots and GIFs from the Playwright demo spec (stack must be running with demo data)
	pnpm --filter web exec playwright test --project=demo && pnpm --filter portal exec playwright test --project=demo && ./docs/make-gifs.sh

config-table: ## regenerate the DEVELOPMENT.md configuration table from Settings
	uv run python scripts/config_table.py --write

docs: diagrams media config-table ## all generated documentation

clean: ## remove build output and caches
	rm -rf .pytest_cache .mypy_cache .ruff_cache .hypothesis .coverage coverage.xml \
	  apps/*/.next apps/*/coverage apps/*/playwright-report apps/*/test-results deploy/helm/*/charts
