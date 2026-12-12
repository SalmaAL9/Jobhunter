PYTHON ?= python

.PHONY: scrape etl warehouse seed train api web web-build test run

scrape:
	$(PYTHON) -m scraping.runner --site all --require-real

etl:
	$(PYTHON) -m etl.pipeline --lake-root data_lake --output data_lake/processed/offers_clean.json

warehouse: etl
	$(PYTHON) -m warehouse.mongo_postgres_etl

seed:
	$(PYTHON) -m scraping.generate_candidates --count 1000 --output data_lake/candidates/synthetic_candidates.json

train:
	$(PYTHON) -m ml.train_models --offers data_lake/processed/offers_clean.json --candidates data_lake/candidates/synthetic_candidates.json

api:
	$(PYTHON) -m uvicorn api.main:app --host 127.0.0.1 --port 8001 --reload

web:
	npm --prefix frontend run dev

web-build:
	npm --prefix frontend run build

test:
	$(PYTHON) -m pytest -q tests

run: scrape etl seed train
