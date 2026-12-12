.PHONY: help status install test build check integration
help:
	@echo 'local-dev  import-local-config  dky3-bundle  dky3-dev'
	@echo 'status  workbench  install  test  build  check  test-analyzer  integration (requires Data Gateway)'
status:
	@python3 tools/project_status.py
install:
	uv sync --locked
test:
	uv run --locked python -m unittest discover -s tests
build:
	uv build --wheel
check: status test build
GATEWAY ?= ../data-gateway
integration: build
	$(GATEWAY)/.venv/bin/python -I verification/integration.py dist/application_knowledge_gateway-0.1.0-py3-none-any.whl

.PHONY: test-analyzer
test-analyzer:
	uv run --locked python -m unittest verification.test_analyzer

.PHONY: workbench
workbench:
	uv run --locked python -m workbench.server

.PHONY: local-dev dky3-bundle dky3-dev import-local-config
local-dev:
	bash deploy/build.sh local-dev
dky3-bundle:
	bash deploy/build.sh dky3-dev
dky3-dev: dky3-bundle
	bash deploy/publish.sh
CAPSTONE_ROOT ?= ../capstone
import-local-config:
	python3 deploy/import_capstone.py "$${AKG_DIR:-$$HOME/.config/akg/local-dev}/private" --gateway-dir "$(CAPSTONE_ROOT)/.capstone-agent/auth/data-gateway" --llm-env "$(CAPSTONE_ROOT)/deploy/local.env"
