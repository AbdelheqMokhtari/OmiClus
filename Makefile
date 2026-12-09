.PHONY: dev run start backend frontend install test build docker-up docker-down

PYTHON ?= .venv/bin/python
UVICORN ?= .venv/bin/uvicorn
PYTEST ?= .venv/bin/pytest

## Start both FastAPI backend (:8000) and React frontend (:5173) in one command
dev:
	@echo "Starting Spatial LMGEC Backend (http://127.0.0.1:8000) and Frontend (http://localhost:5173)..."
	@bash -c 'trap "kill 0" EXIT; $(UVICORN) backend.app.main:app --reload --port 8000 & (cd frontend && npm run dev) & wait'

run: dev
start: dev

backend:
	$(UVICORN) backend.app.main:app --reload --port 8000

frontend:
	cd frontend && npm run dev

install:
	.venv/bin/pip install -r backend/requirements.txt
	cd frontend && npm install

test:
	$(PYTEST) -q

build:
	cd frontend && npm run build

docker-up:
	docker compose up --build

docker-down:
	docker compose down
