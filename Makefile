.PHONY: dev start format lint test install

dev:
	python -m uvicorn main:app --reload --port 8000

start:
	python -m uvicorn main:app --port 8000

format:
	ruff format .

lint:
	ruff check . --fix

test:
	python -m pytest

install:
	pip install -r requirements.txt