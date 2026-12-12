.PHONY: help install test build check integration
help:
	@echo 'install  test  build  check  test-analyzer  integration (requires Data Gateway)'
install:
	uv sync --locked
test:
	uv run --locked python -m unittest discover -s tests
build:
	uv build --wheel
check: test build
GATEWAY ?= ../data-gateway
integration: build
	$(GATEWAY)/.venv/bin/python -I verification/integration.py dist/application_knowledge_gateway-0.1.0-py3-none-any.whl

.PHONY: test-analyzer
test-analyzer:
	uv run --locked python -m unittest verification.test_analyzer
