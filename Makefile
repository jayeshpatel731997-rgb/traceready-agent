.PHONY: install test run demo

install:
	python -m pip install -r backend/requirements.txt

test:
	python -m pytest

run:
	python -m uvicorn backend.app.main:app --reload

demo:
	python -m seed.seed
