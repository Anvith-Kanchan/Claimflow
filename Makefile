.PHONY: backend-install seed api test frontend-install frontend-build up down clean

backend-install:
	cd backend && python -m pip install -r requirements.txt

seed:
	cd backend && python -m app.seed

api:
	cd backend && python run.py

test:
	pytest -q

frontend-install:
	cd frontend && npm install

frontend-build:
	cd frontend && npm run build

up:
	docker compose up --build

down:
	docker compose down

clean:
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
	rm -rf .pytest_cache backend/claimflow.db frontend/dist
