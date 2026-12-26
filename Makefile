PYTHON ?= python3
.PHONY: test contract build
test:
	$(PYTHON) -m pytest -q
contract:
	$(PYTHON) -c 'import json;from backend.main import app;print(json.dumps(app.openapi(),sort_keys=True,indent=2))' > contracts/openapi.json
build:
	docker build -t $(notdir $(CURDIR)):dev .
