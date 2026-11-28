.PHONY: setup data train results api web test clean

PYTHON ?= python

setup:
	$(PYTHON) -m pip install -r requirements.lock
	$(PYTHON) -c "from backend.db import init_db; init_db()"

data:
	$(PYTHON) -m backend.seed.demo

train:
	$(PYTHON) -m backend.ml.train

results:
	$(PYTHON) -m backend.ml.evaluate

api:
	$(PYTHON) -m backend.app

web:
	cd frontend && npm install && npm run dev

test:
	$(PYTHON) -m pytest tests/ -v

clean:
	$(PYTHON) -c "import os, glob; [os.remove(f) for f in glob.glob('smartstock.db*') + glob.glob('models_store/*.joblib') + glob.glob('results/tables/*.csv') + glob.glob('results/charts/*.png') if os.path.exists(f)]"
