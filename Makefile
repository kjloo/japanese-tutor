.DEFAULT_GOAL := help

# Prefix internal targets with _ and leave them out of the public help.

PYTHON ?= python3.13
VENV := $(CURDIR)/.direnv/python-3.13
MLX_VENV := $(CURDIR)/.direnv/mlx
MLX_HOST ?= 127.0.0.1
LLM_MODEL_NAME ?= $(or $(shell awk '/^[[:space:]]*(export[[:space:]]+)?LLM_MODEL_NAME[[:space:]]*=/ { \
	sub(/^[^=]*=[[:space:]]*/, ""); \
	sub(/[[:space:]]+\043.*$$/, ""); sub(/[[:space:]]+$$/, ""); \
	sub(/^["\047]/, ""); sub(/["\047]$$/, ""); model = $$0 \
	} END { print model }' $(wildcard .env) </dev/null),mlx-community/Qwen3.5-9B-MLX-4bit)
APP_USER ?= $(shell id -u):$(shell id -g)
export DOCKER_TTS_REFERENCE_ROOT ?= $(CURDIR)/data/voices
UVICORN := "$(VENV)/bin/uvicorn" app.main:app --host 127.0.0.1 --port 8000 --reload --reload-dir app $(if $(wildcard .env),--env-file ../.env)
COMPOSE := docker compose
LOG_DIR := $(CURDIR)/logs

# Stamp files let run/test/lint targets bootstrap their own setup only when
# dependency inputs changed (or the venv/node_modules were removed).
SERVER_STAMP := $(VENV)/.setup-stamp
CLIENT_STAMP := client/node_modules/.setup-stamp
MLX_STAMP := $(MLX_VENV)/.setup-stamp

.PHONY: help setup doctor _check-python _check-node _check-tools _data/setup voices/import dev run stop infra/up docker/build docker/run docker/stop docker/logs
.PHONY: server/setup _server/ready _server/ensure _server/prepare _server/serve server/run server/test server/test/unit server/test/functional server/test/integration server/lint server/format server/clean
.PHONY: client/setup _client/ready _client/ensure client/run client/test client/lint client/format client/clean
.PHONY: sidecar/setup _sidecar/ready _sidecar/ensure sidecar/run tts-sidecar/run hooks/install quality format clean

help: ## 📖 Show developer commands
	@printf '%s\n' 'Local: make setup && make dev (http://localhost:5173)' \
		'Docker: make docker/run (http://localhost:8000)' \
		'Not sure where to start? Run make doctor.'
	@awk '/^##@/ { printf "\n%s\n", substr($$0, 5); next } /^[a-zA-Z][a-zA-Z0-9_\/.-]*:.*## / { split($$0, a, "## "); sub(/:.*/, "", a[1]); printf "  %-24s %s\n", a[1], a[2] }' Makefile

##@ 🚀 Getting started

setup: _server/prepare _client/ensure ## 📦 Prepare local data and install server/client dependencies as needed

doctor_make = $(MAKE)
doctor: ## 🩺 Check local and Docker readiness and see how to enable optional features
	@MAKEFLAGS= MFLAGS= MAKEOVERRIDES= bash scripts/doctor.sh "$(doctor_make)" "$(PYTHON)"

_check-python:
	@$(PYTHON) -c 'import sys; sys.exit(sys.version_info[:2] != (3, 13))' 2>/dev/null || { \
		echo 'Install Python 3.13 or set PYTHON=/path/to/python3.13. See make doctor.' >&2; exit 1; }

_check-node:
	@test "$$(node -p 'Number(process.versions.node.split(".")[0]) >= 24' 2>/dev/null)" = true && command -v npm >/dev/null || { \
		echo 'Install Node.js 24 with npm and put both on PATH. See make doctor.' >&2; exit 1; }

# Host binaries the local app needs at runtime (Docker images bundle their own).
_check-tools:
	@command -v ffmpeg >/dev/null || { echo 'Install FFmpeg before running the app. See make doctor.' >&2; exit 1; }

_data/setup:
	@for archive in dictionaries/unidic-3.10.zip dictionaries/jmdict_english.zip; do \
		if [ "$$(head -c 2 "$$archive" 2>/dev/null)" != PK ]; then \
			echo "Missing dictionary: $$archive. Run git lfs install && git lfs pull." >&2; \
			exit 1; \
		fi; \
	done
	mkdir -p input output data/voices
	@test -e .ignorelist.json || printf '[]\n' > .ignorelist.json

voices/import: ## 🎙️  Copy legacy my_dataset/train.jsonl voices into data/voices for cloning (rerunnable; DOCKER=1 or DOCKER=0 picks the mode)
	@test -f my_dataset/train.jsonl || { echo 'No my_dataset/train.jsonl to import.'; exit 0; }; \
	if [ "$(DOCKER)" = 0 ] || { [ -z "$(DOCKER)" ] && { { $(server_ready); } || $(PYTHON) -c 'import sys; sys.exit(sys.version_info[:2] != (3, 13))'; } >/dev/null 2>&1; }; then \
		$(MAKE) --no-print-directory _server/ensure && \
		cd server && "$(VENV)/bin/python" -m app.service.speech.import_legacy_voices $(if $(wildcard .env),--env-file ../.env); \
	else \
		$(MAKE) --no-print-directory _data/setup && \
		APP_USER="$(APP_USER)" $(COMPOSE) run --rm --no-deps --build -v "$(CURDIR)/my_dataset:/server/my_dataset:ro" japanese-freq python -m app.service.speech.import_legacy_voices; \
	fi

dev: setup _check-tools ## 🔥 Run the local web stack with hot reload (Ctrl-C to stop the web processes)
	@$(MAKE) infra/up
	@$(MAKE) -j2 _server/serve client/run

run: setup _check-tools ## 🌙 Run the local web stack in the background (logs in logs/)
	@for pidfile in .direnv/run/server.pid .direnv/run/client.pid; do \
		if [ -f "$$pidfile" ] && kill -0 "$$(cat "$$pidfile")" 2>/dev/null; then \
			echo "The local web stack is already running. Run make stop before restarting it." >&2; \
			exit 1; \
		fi; \
	done
	@$(MAKE) infra/up
	@mkdir -p .direnv/run "$(LOG_DIR)"
	@cd server && { nohup $(UVICORN) > "$(LOG_DIR)/server.log" 2>&1 < /dev/null & echo $$! > ../.direnv/run/server.pid; }
	@cd client && { nohup ./node_modules/.bin/vite > "$(LOG_DIR)/client.log" 2>&1 < /dev/null & echo $$! > ../.direnv/run/client.pid; }
	@echo "Web: http://localhost:5173 (make stop to shut down)"

stop: ## 🛑 Stop background web processes and Compose services
	@for pidfile in .direnv/run/*.pid; do \
		[ -f "$$pidfile" ] || continue; \
		kill "$$(cat "$$pidfile")" 2>/dev/null || true; \
		rm -f "$$pidfile"; \
	done
	$(COMPOSE) down

##@ 🗄️  Infra & Docker

infra/up: ## 🗄️  Start MongoDB with Compose and wait for it to be healthy
	$(COMPOSE) up -d --wait --wait-timeout 60 mongodb

docker/build: ## 🏗️  Build the bundled web image for the current CPU architecture
	$(COMPOSE) build

docker/run: _data/setup ## 🐳 Build and start the web app + MongoDB in Docker
	APP_USER="$(APP_USER)" $(COMPOSE) up --build -d --wait --wait-timeout 180

docker/logs: ## 📜 Follow Docker Compose logs
	$(COMPOSE) logs -f

docker/stop: ## ⏹️  Stop Docker Compose (keeps MongoDB data)
	$(COMPOSE) down

##@ 🖥️  Server

venv_here = test -x "$(1)/bin/pip" && head -n 3 "$(1)/bin/pip" | grep -qF "$(1)/bin/python"

server_ready = $(call venv_here,$(VENV)) && test -x "$(VENV)/bin/python" && test -x "$(VENV)/bin/uvicorn" \
		&& test -x "$(VENV)/bin/pytest" && test -x "$(VENV)/bin/ruff" && test -x "$(VENV)/bin/black" \
		&& test -f "$(SERVER_STAMP)" && ! test requirements.txt -nt "$(SERVER_STAMP)"

_server/ready:
	@$(server_ready)

_server/ensure:
	@{ $(server_ready); } || $(MAKE) server/setup

server/setup: _check-python ## 🐍 Create the Python 3.13 environment and install server dependencies
	@if [ -d "$(VENV)" ] && ! { $(call venv_here,$(VENV)); }; then rm -rf "$(VENV)"; fi
	@rm -f "$(SERVER_STAMP)"
	$(PYTHON) -m venv "$(VENV)"
	"$(VENV)/bin/pip" install -r requirements.txt
	@touch "$(SERVER_STAMP)"

_server/prepare: _server/ensure _data/setup
	@if [ -d server/input ] && [ ! -L server/input ] && ! [ input -ef server/input ]; then \
		if ! rmdir server/input 2>/dev/null; then \
			if ! rmdir input 2>/dev/null; then \
				echo "Both input/ and legacy server/input/ contain data. Consolidate media in input/, remove the empty server/input/, then rerun your original make command." >&2; \
				exit 1; \
			fi; \
			ln -s server/input input || exit 1; \
		fi; \
	fi
	@for path in input output dictionaries .ignorelist.json; do \
		[ -e "server/$$path" ] || [ -L "server/$$path" ] || ln -s "../$$path" "server/$$path" || exit 1; \
	done

server/run: _server/prepare _check-tools ## ⚡ Run the local API with MongoDB and hot reload on :8000
	@$(MAKE) infra/up
	@$(MAKE) _server/serve

_server/serve:
	cd server && $(UVICORN)

server/test: _server/prepare ## 🧪 Run all server tests (integration needs Docker); ARGS=... passes pytest args
	cd server && "$(VENV)/bin/pytest" -vv $(ARGS)

server/test/unit: _server/prepare ## 🧪 Run server unit tests (one test file per app/ file, no Docker)
	cd server && "$(VENV)/bin/pytest" -vv tests/unit $(ARGS)

server/test/functional: _server/prepare ## 🧪 Run server functional tests (several modules together, no Docker)
	cd server && "$(VENV)/bin/pytest" -vv tests/functional $(ARGS)

server/test/integration: _server/prepare ## 🧪 Run server integration tests (real MongoDB, needs Docker)
	cd server && "$(VENV)/bin/pytest" -vv tests/integration $(ARGS)

server/lint: _server/ensure ## 🔍 Lint and auto-fix server code (Ruff)
	cd server && PATH="$(VENV)/bin:$$PATH" ruff check . --fix

server/format: _server/ensure ## 🧹 Format server code (Black)
	cd server && "$(VENV)/bin/black" .

server/clean: ## 🗑️  Remove server test caches
	find server/app server/tests -type d -name "__pycache__" -prune -exec rm -rf {} +
	rm -rf server/.pytest_cache server/.ruff_cache

##@ 🎨 Client

client_ready = test -x client/node_modules/.bin/vite && test -x client/node_modules/.bin/vitest \
		&& test -x client/node_modules/.bin/eslint && test -x client/node_modules/.bin/prettier \
		&& test -f "$(CLIENT_STAMP)" && ! test client/package-lock.json -nt "$(CLIENT_STAMP)" \
		&& ! test client/package.json -nt "$(CLIENT_STAMP)"

_client/ready:
	@$(client_ready)

_client/ensure: _check-node
	@{ $(client_ready); } || $(MAKE) client/setup

client/setup: _check-node ## 📦 Install locked client dependencies
	cd client && npm ci
	@touch "$(CLIENT_STAMP)"

client/run: _client/ensure ## ⚡ Run the local Vite client at http://localhost:5173
	cd client && npm run dev

client/test: _client/ensure ## 🧪 Run client tests
	cd client && npm test

client/lint: _client/ensure ## 🔍 Lint and auto-fix client code (ESLint)
	cd client && npm run lint

client/format: _client/ensure ## 🧹 Format client code (Prettier)
	cd client && npm run format

client/clean: ## 🗑️  Remove client dependencies and build output
	rm -rf client/node_modules client/dist

##@ 🧠 MLX sidecars (Apple Silicon only)

mlx_ready = $(call venv_here,$(MLX_VENV)) && test -x "$(MLX_VENV)/bin/python" && test -x "$(MLX_VENV)/bin/mlx_lm.server" \
		&& test -x "$(MLX_VENV)/bin/mlx_audio.server" && test -f "$(MLX_STAMP)" \
		&& ! test requirements-mlx.txt -nt "$(MLX_STAMP)"

_sidecar/ready:
	@$(mlx_ready)

check_mlx_platform = test "$$(uname -s)/$$(uname -m)" = Darwin/arm64 || { echo "MLX sidecars require an arm64 shell on Apple Silicon macOS. See make doctor." >&2; exit 1; }

_sidecar/ensure:
	@$(check_mlx_platform)
	@{ $(mlx_ready); } || $(MAKE) sidecar/setup

sidecar/setup: ## 🧠 Install optional MLX sidecars (Apple Silicon macOS only)
	@$(check_mlx_platform)
	@$(MAKE) _check-python
	@if [ -d "$(MLX_VENV)" ] && ! { $(call venv_here,$(MLX_VENV)); }; then rm -rf "$(MLX_VENV)"; fi
	@rm -f "$(MLX_STAMP)"
	$(PYTHON) -m venv "$(MLX_VENV)"
	"$(MLX_VENV)/bin/pip" install -r requirements-mlx.txt
	@touch "$(MLX_STAMP)"

sidecar/run: _sidecar/ensure ## 💬 Run the optional MLX chat sidecar on :8080 (foreground)
	"$(MLX_VENV)/bin/mlx_lm.server" --model '$(subst ','"'"',$(LLM_MODEL_NAME))' --host "$(MLX_HOST)"

tts-sidecar/run: _sidecar/ensure ## 🔊 Run the optional MLX speech sidecar on :8081 (foreground)
	"$(MLX_VENV)/bin/mlx_audio.server" --host "$(MLX_HOST)" --port 8081

##@ 🧰 Quality & misc

hooks/install: ## 🪝 Install the Git pre-commit hook after make setup
	pre-commit install

quality: ## ✅ Run all pre-commit linting and formatting hooks
	pre-commit run --all-files

format: server/format client/format ## 🧹 Format server and client code

clean: server/clean client/clean ## 🗑️  Remove test caches, client dependencies and build output
