.PHONY: setup data run test lint format

setup:  ## Create the venv and install dependencies
	uv sync

data:   ## Download and process datasets (prices, weather, consumption)
	uv run python -m engine.data.octopus
	uv run python -m engine.data.weather
	uv run python -m engine.data.lcl

run:    ## Run the fleet simulation with config defaults (pass ARGS="--homes 50" etc.)
	uv run python -m engine.run $(ARGS)

test:   ## Run the test suite
	uv run pytest

lint:   ## Check lint and formatting
	uv run ruff check .
	uv run ruff format --check .

format: ## Auto-format and fix lint
	uv run ruff format .
	uv run ruff check --fix .
