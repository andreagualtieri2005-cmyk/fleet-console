.PHONY: setup data run windows notebook test lint format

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

notebook: ## Execute notebooks/v0_results.ipynb in place (needs `make windows` first)
	uv run python notebooks/execute.py notebooks/v0_results.ipynb

test:   ## Run the test suite
	uv run pytest

lint:   ## Check lint and formatting
	uv run ruff check .
	uv run ruff format --check .

format: ## Auto-format and fix lint
	uv run ruff format .
	uv run ruff check --fix .
