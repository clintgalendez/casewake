.PHONY: check
check:
	uv sync --locked
	uv run --locked ruff check .
	uv run --locked ruff format --check .
	uv run --locked mypy casewake tests
	uv run --locked pytest -q
	uv build

.PHONY: demo serve
demo:
	uv run --locked python -m casewake.demo

serve: .env
	uv run --locked --env-file .env python -m casewake.demo --serve

.env:
	@umask 077 && uv run --locked python -m casewake.config
