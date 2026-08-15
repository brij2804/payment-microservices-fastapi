SERVICES := payments rewards admin

.PHONY: install seed test run-payments run-rewards run-admin up down clean

## Install the shared lib + all services (editable) into the current env.
install:
	pip install -e libs/common
	pip install -e services/payments[test]
	pip install -e services/rewards[test]
	pip install -e services/admin[test]

## Seed sample data (creates tables too; prints dev bearer tokens for payments).
seed:
	cd services/payments && python -m app.seed
	cd services/rewards  && python -m app.seed
	cd services/admin    && python -m app.seed

## Run the full test suite for every service.
test:
	cd services/payments && python -m pytest
	cd services/rewards  && python -m pytest
	cd services/admin    && python -m pytest

run-payments:
	cd services/payments && uvicorn app.main:app --reload --port 8001

run-rewards:
	cd services/rewards && uvicorn app.main:app --reload --port 8002

run-admin:
	cd services/admin && uvicorn app.main:app --reload --port 8003

## Bring up all services + Postgres via Docker.
up:
	docker compose up --build

down:
	docker compose down -v

clean:
	find . -name '*.db' -delete
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
