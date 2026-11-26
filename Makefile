.PHONY: setup data run test lint format

setup:  ## Create the venv and install dependencies
	uv sync

data:   ## Download and process datasets (from step 2)
	@echo "make data: not implemented yet (steps 2-4)"; exit 1

run:    ## Run the simulation (from step 8)
	@echo "make run: not implemented yet (step 8)"; exit 1

test:   ## Run the test suite
	uv run pytest

lint:   ## Check lint and formatting
	uv run ruff check .
	uv run ruff format --check .

format: ## Auto-format and fix lint
	uv run ruff format .
	uv run ruff check --fix .
