.PHONY: check
check:
	uv sync --locked
	uv run --locked ruff check .
	uv run --locked ruff format --check .
	uv run --locked mypy casewake tests
	uv run --locked pytest -q
	uv build
