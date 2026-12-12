.PHONY: help status install test build check integration
help:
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
