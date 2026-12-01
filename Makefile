SHELL := /bin/bash
.DEFAULT_GOAL := help

# Override either port on the command line: make dev API_PORT=8101 WEB_PORT=5181
API_PORT ?= 8000
WEB_PORT ?= 5173

# Both processes read the ports from the environment. The app's dev server
# proxies /api to the API on API_PORT.
export API_PORT
export WEB_PORT

.PHONY: help setup generate reset dev dev-api dev-web test lint result clean

help: ## Show this help
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

setup: ## Install backend and frontend dependencies
	@command -v uv >/dev/null 2>&1 && command -v bun >/dev/null 2>&1 \
		|| { echo "Install uv and bun first. See Requirements in the README." >&2; exit 1; }
	cd backend && uv sync
	cd frontend && bun install
	@echo ""
	@echo "Setup complete. Next: make generate && make dev"

generate: ## Create data/app.db afresh with the example applications (the same every time)
	cd backend && uv run python scripts/generate.py

reset: generate ## The same as generate

# Before anything starts, dev checks that nothing on this machine is listening
# on either port. If only one of the two could start, the app would be talking to
# the wrong API, or to none. /dev/tcp is bash's own way to open a connection.
# 127.0.0.1 and ::1 are both localhost, and a server can be on either.
dev: ## Run the API (API_PORT, default 8000) and the app (WEB_PORT, default 5173) together
	@taken=""; \
	for port in $(API_PORT) $(WEB_PORT); do \
		if (exec 3<>/dev/tcp/127.0.0.1/$$port) 2>/dev/null || (exec 3<>/dev/tcp/::1/$$port) 2>/dev/null; then \
			echo "Port $$port is taken." >&2; \
			taken=yes; \
		fi; \
	done; \
	if [ -n "$$taken" ]; then \
		echo "Something else on this machine is using a port that make dev needs. Stop that, or run on two other ports, for example: make dev API_PORT=8101 WEB_PORT=5181" >&2; \
		exit 1; \
	fi
	@trap 'kill 0' EXIT INT TERM; \
	( cd backend && uv run uvicorn app.main:app --reload --port $(API_PORT) ) & \
	( cd frontend && bun run dev ) & \
	wait

dev-api: ## Run the API only
	cd backend && uv run uvicorn app.main:app --reload --port $(API_PORT)

dev-web: ## Run the app only
	cd frontend && bun run dev

test: ## Run the backend tests, then the frontend tests
	cd backend && uv run pytest -q
	cd frontend && bun run test

lint: ## Lint the backend, type-check the frontend and check tokens.json is in step with tokens.css
	cd backend && uv run ruff check . && uv run ruff format --check .
	cd frontend && bun run typecheck
	cd frontend && bun run tokens:check

# OUTCOME is approved, declined or more_info_needed. With no APP the result goes
# to the application in review that was submitted most recently. The API does not
# have to be running.
result: ## Deliver a result now: make result OUTCOME=approved [APP=<id>]
	@cd backend && uv run python scripts/result.py "$(OUTCOME)" "$(APP)"

clean: ## Remove the database, caches and installed dependencies
	rm -rf data/*.db data/*.db-journal
	rm -rf backend/.venv backend/.pytest_cache backend/.ruff_cache
	rm -rf frontend/node_modules frontend/dist
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
