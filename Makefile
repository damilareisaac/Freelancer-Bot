.PHONY: install test compile check dry-run run migrate format lint

install:
	pip install -r requirements.txt
	pip install --no-deps -e .

test:
	python -m unittest discover -s tests -t . -v

compile:
	python -m compileall -q src tests

check:
	fln-check

dry-run:
	DRY_RUN=true fln-bot

run:
	fln-bot

migrate:
	alembic upgrade head

format:
	black src tests

lint:
	ruff check src tests
