.PHONY: help install test lint eval api web up down test-web lint-web build-web e2e check

BACKEND := backend
WEB_PORT ?= 3000
API_PORT ?= 8000

help:
	@echo "make install   install backend (uv) and frontend (npm) dependencies and the AI model"
	@echo "make test      backend tests (pytest, with coverage)"
	@echo "make lint      ruff, ruff format --check, mypy --strict"
	@echo "make eval      regression + metrics over data/eval fixtures"
	@echo "make api       run the API on 127.0.0.1:$(API_PORT) (SQLite, hot reload)"
	@echo "make web       run the frontend dev server on 127.0.0.1:$(WEB_PORT)"
	@echo "make up/down   docker compose up --build / down"
	@echo "make check     lint + test + eval + frontend checks"

install:
	cd $(BACKEND) && uv sync && uv run python -m scripts.download_model
	cd frontend && npm ci

test:
	cd $(BACKEND) && uv run pytest --cov=app --cov-report=term

lint:
	cd $(BACKEND) && uv run ruff check . && uv run ruff format --check . && uv run mypy

eval:
	cd $(BACKEND) && uv run python -m scripts.evaluate

api:
	cd $(BACKEND) && uv run uvicorn app.main:app --host 127.0.0.1 --port $(API_PORT) --reload

web:
	cd frontend && npm run dev -- --hostname 127.0.0.1 --port $(WEB_PORT)

test-web:
	cd frontend && npm test

lint-web:
	cd frontend && npm run lint && npx tsc --noEmit

build-web:
	cd frontend && npm run build

e2e:
	cd e2e && npx playwright test

up:
	docker compose up --build

down:
	docker compose down

check: lint test eval lint-web test-web build-web
