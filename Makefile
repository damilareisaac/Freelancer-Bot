.PHONY: install test compile check dry-run run migrate format lint

install:
	poetry install

test:
	poetry run python -m unittest discover -s tests -t . -v

compile:
	poetry run python -m compileall -q src tests

check:
	poetry run fln-check

dry-run:
	DRY_RUN=true poetry run fln-bot

run:
	poetry run fln-bot

migrate:
	poetry run alembic upgrade head

format:
	poetry run black src tests

lint:
	poetry run ruff check src tests
