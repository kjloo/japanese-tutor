.DEFAULT_GOAL := help

PYTHON ?= python3.13
VENV := $(CURDIR)/.direnv/python-3.13
MLX_VENV := $(CURDIR)/.direnv/mlx
MLX_HOST ?= 127.0.0.1
APP_USER ?= $(shell id -u):$(shell id -g)
UVICORN := "$(VENV)/bin/uvicorn" app.main:app --host 127.0.0.1 --port 8000 --reload --reload-dir app $(if $(wildcard .env),--env-file ../.env)
COMPOSE := docker compose
LOG_DIR := $(CURDIR)/logs

# Stamp files let run/test/lint targets bootstrap their own setup only when
# dependency inputs changed (or the venv/node_modules were removed).
SERVER_STAMP := $(VENV)/.setup-stamp
CLIENT_STAMP := client/node_modules/.setup-stamp
MLX_STAMP := $(MLX_VENV)/.setup-stamp

.PHONY: help setup ensure check-deps check-tools data/setup dev run stop infra/up build docker/build docker/run docker/stop docker/logs
.PHONY: server/setup server/ensure server/check-venv server/run server/test server/test/unit server/test/functional server/test/integration server/lint server/format server/clean
.PHONY: client/setup client/ensure client/run client/test client/lint client/format client/clean
.PHONY: sidecar/setup sidecar/check-venv sidecar/run tts-sidecar/run hooks/install quality format clean

help: ## 📖 Show commands plus the local/Docker quickstart
	@echo ""
	@echo "  Run locally (hot reload):"
	@echo "    1. make setup                install the server venv + client deps"
	@echo "    2. make dev                  MongoDB + API :8000 + UI http://localhost:5173"
	@echo "    Optional, each in its own terminal (Apple Silicon only):"
	@echo "      make sidecar/run          chat LLM on :8080"
	@echo "      make tts-sidecar/run      TTS on :8081"
	@echo ""
	@echo "  Run in Docker (bundled UI + API):"
	@echo "    make docker/run             http://localhost:8000"
	@echo "    make docker/logs            follow logs   make docker/stop   stop"
	@echo ""
	@awk '/^##@/ { printf "\n%s\n", substr($$0, 5); next } /^[a-zA-Z_\/.-]+:.*## / { split($$0, a, "## "); sub(/:.*/, "", a[1]); printf "  %-24s %s\n", a[1], a[2] }' Makefile

##@ 🚀 Getting started

setup: server/setup client/setup ## 📦 Install dependencies for local development

ensure: server/ensure client/ensure

# Exits 0 when the server venv + client deps are current, nonzero when
# `make ensure` would install anything. Used by .envrc to prompt only
# when provisioning is actually needed.
check-deps:
	@$(MAKE) -sq "$(SERVER_STAMP)" "$(CLIENT_STAMP)" || exit 1
	@if [ -f "$(VENV)/bin/pip" ] && ! head -n 1 "$(VENV)/bin/pip" | grep -qF "$(CURDIR)"; then exit 1; fi

# Host binaries the local app needs at runtime (Docker images bundle their own).
check-tools:
	@command -v ffmpeg >/dev/null || { echo "Install ffmpeg before running the app." >&2; exit 1; }

data/setup: ## 📚 Check Git LFS dictionaries and prepare shared input/output
	@for archive in dictionaries/unidic-3.10.zip dictionaries/jmdict_english.zip; do \
		if [ "$$(head -c 2 "$$archive" 2>/dev/null)" != PK ]; then \
			echo "Missing dictionary: $$archive. Run git lfs install && git lfs pull." >&2; \
			exit 1; \
		fi; \
	done
	mkdir -p input output my_dataset
	@test -e .ignorelist.json || printf '[]\n' > .ignorelist.json

dev: ## 🔥 Run the local web stack with hot reload (Ctrl-C to stop the web processes)
	@$(MAKE) -j2 server/run client/run

run: server/check-venv $(SERVER_STAMP) $(CLIENT_STAMP) check-tools data/setup ## 🌙 Run the local web stack in the background (logs in logs/)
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

infra/up: ## 🗄️  Start MongoDB alone and wait for it to be healthy
	$(COMPOSE) up -d --wait --wait-timeout 60 mongodb

build: docker/build ## 🔨 Alias for docker/build

docker/build: ## 🏗️  Build the bundled web image for the current CPU architecture
	$(COMPOSE) build

docker/run: data/setup ## 🐳 Build and start the web app + MongoDB in Docker
	APP_USER="$(APP_USER)" $(COMPOSE) up --build -d --wait --wait-timeout 180

docker/logs: ## 📜 Follow Docker Compose logs
	$(COMPOSE) logs -f

docker/stop: ## ⏹️  Stop Docker Compose (keeps MongoDB data)
	$(COMPOSE) down

##@ 🖥️  Server

server/check-venv:
	@if [ -f "$(VENV)/bin/pip" ] && ! head -n 1 "$(VENV)/bin/pip" | grep -qF "$(CURDIR)"; then \
		echo "Venv scripts point at a different checkout; recreating $(VENV)"; \
		rm -rf "$(VENV)"; \
	fi

$(SERVER_STAMP): requirements.txt
	@$(MAKE) server/setup

server/ensure: server/check-venv $(SERVER_STAMP)

server/setup: server/check-venv ## 🐍 Create the Python 3.13 environment and install server dependencies
	@if [ -d server/input ] && [ ! -L server/input ] && ! [ input -ef server/input ]; then \
		if ! rmdir server/input 2>/dev/null; then \
			if ! rmdir input 2>/dev/null; then \
				echo "Both input/ and legacy server/input/ contain data. Move any media you want to keep into input/, then remove the empty server/input/ directory and rerun make server/setup." >&2; \
				exit 1; \
			fi; \
			ln -s server/input input || exit 1; \
		fi; \
	fi
	$(PYTHON) -m venv "$(VENV)"
	"$(VENV)/bin/pip" install -r requirements.txt
	@for path in input output dictionaries .ignorelist.json; do \
		[ -e "server/$$path" ] || [ -L "server/$$path" ] || ln -s "../$$path" "server/$$path"; \
	done
	@touch "$(SERVER_STAMP)"

server/run: server/check-venv $(SERVER_STAMP) check-tools data/setup infra/up ## ⚡ Run the local API with MongoDB and hot reload on :8000
	cd server && $(UVICORN)

server/test: server/check-venv $(SERVER_STAMP) data/setup ## 🧪 Run all server tests (integration needs Docker); ARGS=... passes pytest args
	cd server && "$(VENV)/bin/pytest" -vv $(ARGS)

server/test/unit: server/check-venv $(SERVER_STAMP) data/setup ## 🧪 Run server unit tests (one test file per app/ file, no Docker)
	cd server && "$(VENV)/bin/pytest" -vv tests/unit $(ARGS)

server/test/functional: server/check-venv $(SERVER_STAMP) data/setup ## 🧪 Run server functional tests (several modules together, no Docker)
	cd server && "$(VENV)/bin/pytest" -vv tests/functional $(ARGS)

server/test/integration: server/check-venv $(SERVER_STAMP) data/setup ## 🧪 Run server integration tests (real MongoDB, needs Docker)
	cd server && "$(VENV)/bin/pytest" -vv tests/integration $(ARGS)

server/lint: server/check-venv $(SERVER_STAMP) ## 🔍 Lint and auto-fix server code (Ruff)
	cd server && PATH="$(VENV)/bin:$$PATH" ruff check . --fix

server/format: server/check-venv $(SERVER_STAMP) ## 🧹 Format server code (Black)
	cd server && "$(VENV)/bin/black" .

server/clean: ## 🗑️  Remove server test caches
	find server/app server/tests -type d -name "__pycache__" -prune -exec rm -rf {} +
	rm -rf server/.pytest_cache server/.ruff_cache

##@ 🎨 Client

$(CLIENT_STAMP): client/package-lock.json
	@$(MAKE) client/setup

client/ensure: $(CLIENT_STAMP)

client/setup: ## 📦 Install locked client dependencies
	cd client && npm ci
	@touch "$(CLIENT_STAMP)"

client/run: $(CLIENT_STAMP) ## ⚡ Run the local Vite client at http://localhost:5173
	cd client && npm run dev

client/test: $(CLIENT_STAMP) ## 🧪 Run client tests
	cd client && npm test

client/lint: $(CLIENT_STAMP) ## 🔍 Lint and auto-fix client code (ESLint)
	cd client && npm run lint

client/format: $(CLIENT_STAMP) ## 🧹 Format client code (Prettier)
	cd client && npm run format

client/clean: ## 🗑️  Remove client dependencies and build output
	rm -rf client/node_modules client/dist

##@ 🧠 MLX sidecars (Apple Silicon only)

sidecar/check-venv:
	@if [ -f "$(MLX_VENV)/bin/pip" ] && ! head -n 1 "$(MLX_VENV)/bin/pip" | grep -qF "$(CURDIR)"; then \
		echo "Venv scripts point at a different checkout; recreating $(MLX_VENV)"; \
		rm -rf "$(MLX_VENV)"; \
	fi

$(MLX_STAMP): requirements-mlx.txt
	@$(MAKE) sidecar/setup

sidecar/setup: sidecar/check-venv ## 🧠 Install optional MLX sidecars (Apple Silicon macOS only)
	@test "$$(uname -s)/$$(uname -m)" = Darwin/arm64 || { echo "MLX sidecars require Apple Silicon macOS." >&2; exit 1; }
	$(PYTHON) -m venv "$(MLX_VENV)"
	"$(MLX_VENV)/bin/pip" install -r requirements-mlx.txt
	@touch "$(MLX_STAMP)"

sidecar/run: sidecar/check-venv $(MLX_STAMP) ## 💬 Run the optional MLX chat sidecar on :8080 (foreground)
	"$(MLX_VENV)/bin/mlx_lm.server" --model mlx-community/Qwen3.5-9B-MLX-4bit --host "$(MLX_HOST)"

tts-sidecar/run: sidecar/check-venv $(MLX_STAMP) ## 🔊 Run the optional MLX speech sidecar on :8081 (foreground)
	"$(MLX_VENV)/bin/mlx_audio.server" --host "$(MLX_HOST)" --port 8081

##@ 🧰 Quality & misc

hooks/install: ## 🪝 Install the Git pre-commit hook after make setup
	pre-commit install

quality: ## ✅ Run all pre-commit linting and formatting hooks
	pre-commit run --all-files

format: server/format client/format ## 🧹 Format server and client code

clean: server/clean client/clean ## 🗑️  Remove test caches, client dependencies and build output
