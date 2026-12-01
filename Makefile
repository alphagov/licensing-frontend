format:
	uv run ruff check --fix && uv run ruff format

prepare:
	uv sync
	playwright install

start:
	mise exec -- docker compose build
	mise exec -- docker compose up -d
	AWS_ACCESS_KEY_ID=test \
	AWS_SECRET_ACCESS_KEY=test \
	AWS_DEFAULT_REGION=us-east-1 \
	aws --endpoint-url=http://localhost:4566 s3 mb s3://test-bucket
	nohup mise exec -- docker compose watch > /dev/null 2>&1 &


watch:
	mise exec -- docker compose up --watch


test-ui:start prepare
	pytest citizen_frontend/tests/ui/ --ignore citizen_frontend/tests/ui/e2e

kill:
	-pkill -f "docker compose watch"
	docker compose down && \
	cd licensing_common && docker compose down

remove-image:
	docker image rm licensing-frontend-citizen_frontend

test-ui-ci:
	uv sync
	python -m playwright install --with-deps
	docker compose up -d
	pytest citizen_frontend/tests/ui/ --ignore citizen_frontend/tests/ui/e2e

test-common:
	cd licensing_common && \
	make prepare-tests && \
	pytest


test-unit:
	uv sync
	pytest citizen_frontend/tests --ignore citizen_frontend/tests/ui/ --ignore citizen_frontend/tests/api/end_to_end --ignore licensing_common

test-api:
	uv sync
	pytest citizen_frontend/tests/api --ignore citizen_frontend/tests/api/end_to_end --ignore licensing_common

test-services: prepare
	pytest citizen_frontend/tests/services

test-repo: prepare
	pytest citizen_frontend/tests/repository

test-payment: prepare
	pytest citizen_frontend/tests/payment_providers

test-unit:
	uv sync
	pytest citizen_frontend/tests --ignore citizen_frontend/tests/ui/ --ignore citizen_frontend/tests/api/end_to_end --ignore licensing_common
