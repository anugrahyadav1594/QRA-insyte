.PHONY: help lint format typecheck test check

API_DIR := apps/api

help:
	@echo "Available targets:"
	@echo "  make test       Run pytest suite in $(API_DIR)"
	@echo "  make lint       Run ruff lint and format checks"
	@echo "  make format     Auto-format Python code with ruff"
	@echo "  make typecheck  Run mypy strict type checks"
	@echo "  make check      Run lint, typecheck, and tests"

lint:
	cd $(API_DIR) && ruff check . && ruff format --check .

format:
	cd $(API_DIR) && ruff check --fix . && ruff format .

typecheck:
	cd $(API_DIR) && mypy app tests

test:
	cd $(API_DIR) && pytest

check: lint typecheck test
