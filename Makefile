# Choreography demo — 3 A2A agent servers that hand off directly.
SHELL := /bin/bash

.DEFAULT_GOAL := help

.PHONY: install
install: ## Install deps (uv)
	@uv sync

.PHONY: servers
servers: ## Launch the 3 A2A agent servers (intake:8011 risk:8012 decision:8013)
	@echo "Starting 3 A2A agent servers — Ctrl-C stops all."
	@trap 'echo; echo stopping; kill 0' EXIT INT TERM; \
	uv run python -m agents.decision_server 2>&1 | sed -u 's/^/[decision:8013] /' & \
	uv run python -m agents.risk_server     2>&1 | sed -u 's/^/[risk:8012]     /' & \
	uv run python -m agents.intake_server   2>&1 | sed -u 's/^/[intake:8011]   /' & \
	wait

.PHONY: run
run: ## Submit two applications through the running servers (needs `make servers` in another terminal)
	@uv run python client.py

.PHONY: help
help: ## Show targets
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-10s\033[0m %s\n",$$1,$$2}'
