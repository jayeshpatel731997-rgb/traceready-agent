.PHONY: install test run frontend dev demo

install:
	python -m pip install -r backend/requirements.txt

test:
	python -m pytest

run:
	python -m uvicorn backend.app.main:app --reload

frontend:
	npm --prefix frontend run dev

dev:
	python -m uvicorn backend.app.main:app --reload & npm --prefix frontend run dev

demo:
	python -m seed.seed
