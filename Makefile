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
		|| { echo 'Install uv and bun first. See "Get it running" in the README.' >&2; exit 1; }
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
#
# The two servers then run together and stop together. Left running by itself,
# the app would have no API to call, or the API no app. Each server runs in a
# shell of its own. When a server exits, its shell says so and signals the shell
# that started both. In the recipe, $$$$ is the process id of that outer shell.
# The outer shell then stops the two servers and everything they started, and
# nothing else. It does the same on Ctrl-C, when the terminal closes and when
# make is told to stop.
#
# make dev is not always started from a terminal. Started by a script, an editor
# or a coding agent, it can share its process group with that program and with
# whatever else the program started. So the servers get a process group of their
# own, and only that group is ever signalled. While set -m is on, bash starts a
# background command in a new group. The id of the group is the process id of
# the command, which is $$! in the recipe, and a minus sign before the id tells
# kill to signal the whole group. set +m turns it off again, because while it is
# on bash prints a line of its own when a background command ends.
#
# Now and then, as it starts the group, the bash that macOS ships prints "child
# setpgid (...): Operation not permitted", though the group is made all the
# same. The braces keep that line off the screen. Inside them, anything the
# shell itself prints as an error goes nowhere, and 3 stands for the place that
# errors normally go. The group takes that place back as it starts, so
# everything the servers print is still shown.
#
# The group is sent INT, which is what Ctrl-C in a terminal sends, and then TERM
# for anything that takes no notice of INT. The TERM stops the two inner shells
# before either server has gone, so neither says that one stopped.
#
# The servers are given nothing to read. A terminal stops a group in the
# background as soon as anything in it reads from the terminal, and the app's
# dev server reads its keyboard shortcuts from one. So those shortcuts are off
# under make dev. make dev-web has them.
#
# It works this way, and not with wait -n or setsid, because macOS ships bash
# 3.2, which has no wait -n, and ships no setsid.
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
	@set -m; \
	trap 'trap - EXIT HUP INT QUIT TERM; kill -INT -- -$$! 2>/dev/null; kill -TERM -- -$$! 2>/dev/null; exit 1' EXIT HUP INT QUIT TERM; \
	{ ( \
	    ( cd backend && uv run uvicorn app.main:app --reload --port $(API_PORT); \
	      echo "The API has stopped, so make dev is stopping the app too." >&2; kill $$$$ 2>/dev/null ) & \
	    ( cd frontend && bun run dev; \
	      echo "The app has stopped, so make dev is stopping the API too." >&2; kill $$$$ 2>/dev/null ) & \
	    wait \
	  ) < /dev/null 2>&3 3>&- & \
	} 3>&2 2>/dev/null; \
	set +m; \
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
#
# Both count only when they are given on the command line. make also reads the
# environment of the shell it was run from, and some shells set a variable named
# APP for their own use. One that comes from there is passed over, and one line
# says so.
on_command_line = $(if $(findstring command line,$(origin $(1))),$($(1)))
result_from_shell = $(strip $(foreach name,OUTCOME APP,$(if $(findstring environment,$(origin $(name))),$(name))))
empty :=
space := $(empty) $(empty)
result_note = Ignored $(subst $(space), and ,$(result_from_shell)), set in your shell's environment and not on the command line. Pass OUTCOME and APP on the command line, as in: make result OUTCOME=approved APP=<id>

result: ## Deliver a result now: make result OUTCOME=approved [APP=<id>]
	@$(if $(result_from_shell),echo "$(result_note)" >&2;) \
	cd backend && uv run python scripts/result.py "$(call on_command_line,OUTCOME)" "$(call on_command_line,APP)"

clean: ## Remove the database, caches and installed dependencies
	rm -rf data/*.db data/*.db-journal
	rm -rf backend/.venv backend/.pytest_cache backend/.ruff_cache
	rm -rf frontend/node_modules frontend/dist
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
