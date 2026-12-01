.PHONY: help setup fmt lint typecheck test test-all build clean

help:
	@echo "setup     install runtime + dev deps (uv sync --group dev)"
	@echo "fmt       ruff format + autofix"
	@echo "lint      ruff check"
	@echo "typecheck mypy src"
	@echo "test      pytest (skip slow)"
	@echo "test-all  pytest full"
	@echo "build     uv build"
	@echo "clean     remove caches and build artifacts"

setup:
	uv sync --group dev

fmt:
	uv run ruff format .
	uv run ruff check . --fix

lint:
	uv run ruff check .

typecheck:
	uv run mypy src

test:
	uv run pytest -m "not slow"

test-all:
	uv run pytest

build:
	uv build

clean:
	rm -rf .pytest_cache .ruff_cache .mypy_cache build dist
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
