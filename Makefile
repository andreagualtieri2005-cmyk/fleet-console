.PHONY: setup data run windows policies policies-full seeds notebook sandbox-data scenarios export api web-setup web web-types deploy test lint format

setup:  ## Create the venv and install dependencies
	uv sync

data:   ## Download and process datasets (prices, weather, consumption)
	uv run python -m engine.data.octopus
	uv run python -m engine.data.weather
	uv run python -m engine.data.lcl

run:    ## Run the fleet simulation with config defaults (pass ARGS="--homes 50" etc.)
	uv run python -m engine.run $(ARGS)

windows: ## Run forecast windows 1, 2, 4 and 8 weeks on the same fleet (for the notebook)
	for w in 1 2 4 8; do uv run python -m engine.run --window $$w $(ARGS) || exit 1; done

policies: ## replan every 2 h (the default) on the same fleet, to compare with follow_plan
	uv run python -m engine.run --policy replan --replan-every 4 $(ARGS)

policies-full: ## also replan every 30 min, with and without correction (slow over a full year)
	uv run python -m engine.run --policy replan --replan-every 4 $(ARGS)
	uv run python -m engine.run --policy replan --replan-every 1 $(ARGS)
	uv run python -m engine.run --policy replan --replan-every 1 --no-correction $(ARGS)

SEEDS ?= 42 43 44 45 46
JOBS ?= 6
seeds:  ## Key comparisons on several fleets, JOBS runs in parallel (~1.5 h for the full year)
	{ for s in $(SEEDS); do for w in 4 8; do echo "--seed $$s --policy replan --replan-every 4 --window $$w"; done; done; \
	  for s in $(SEEDS); do for w in 1 4 8; do echo "--seed $$s --window $$w"; done; done; } \
	| xargs -P $(JOBS) -I{} sh -c 'uv run python -m engine.run {} $(ARGS) > /dev/null && echo "done: {}"'

notebook: ## Execute notebooks/v0_results.ipynb in place (needs `make windows` first)
	uv run python notebooks/execute.py notebooks/v0_results.ipynb

sandbox-data: ## Prices + weather for 2025 in one local file, so sandbox runs need no network
	uv run python -m engine.bundle

scenarios: ## Run the scenario grid (battery x solar x policy, full year), JOBS at a time; resumable (~45 min)
	uv run python -m engine.scenarios --jobs $(JOBS)

export: ## Static JSON for the web app in web/public/data (needs the headline runs and `make scenarios`)
	uv run python -m api.export

api:    ## Serve saved runs and the sandbox (local only; the site uses `make export`) at http://localhost:8000 (try endpoints at /docs); FLEET_RESULTS_DIR overrides outputs/
	uv run uvicorn api.main:create_app --factory --reload

web-setup: ## Install the web app's packages (web/node_modules)
	cd web && npm ci

web:    ## Serve the web app at http://localhost:3000 (reads the static export: `make export` first)
	cd web && npm run dev

web-types: ## Regenerate web/src/api/schema.ts from the API (after changing api/models.py)
	uv run python -m api.openapi > web/openapi.json
	cd web && npx openapi-typescript openapi.json -o src/api/schema.ts

deploy: ## Build locally and deploy to Vercel production, data included (needs `make export` and a one-time `npx vercel login` + `vercel link` in web/)
	cd web && npx vercel build --prod --yes && npx vercel deploy --prebuilt --prod

test:   ## Run the test suite
	uv run pytest

lint:   ## Check lint and formatting
	uv run ruff check .
	uv run ruff format --check .

format: ## Auto-format and fix lint
	uv run ruff format .
	uv run ruff check --fix .
